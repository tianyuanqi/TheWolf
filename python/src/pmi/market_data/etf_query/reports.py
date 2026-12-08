"""按正式基金定期报告原表提取可定位的数据；无完整分母时保留缺项。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re

import pdfplumber

NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")
PROFILE = {
    "基金名称": "full_name",
    "基金简称": "name",
    "基金管理人": "manager",
    "基金合同生效日": "established",
    "上市日期": "listed",
    "基金上市日期": "listed",
    "标的指数": "tracking_index",
    "业绩比较基准": "benchmark_name",
    "基金类型": "fund_type",
    "计价币种": "currency",
    "计价货币": "currency",
}


def numeric(text: str) -> Decimal | None:
    value = text.strip().replace(",", "").rstrip("%")
    if not NUMBER.fullmatch(value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def iso_date(value: str) -> str | None:
    found = re.fullmatch(r"(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})日?", value.strip())
    if found:
        try:
            return date(*map(int, found.groups())).isoformat()
        except ValueError:
            pass
    return None


def report_period(title: str) -> str | None:
    title = "".join(title.split())
    match = re.search(r"(20\d{2})年(?:第?([一二三四1234])季度|半年度|中期|年度)报告", title)
    if not match or any(t in title for t in ("提示性", "摘要", "关于")):
        return None
    quarter = match.group(2)
    if quarter:
        return match[1] + dict(zip("一二三四1234", ("-03-31", "-06-30", "-09-30", "-12-31") * 2))[quarter]
    return match[1] + ("-06-30" if any(i in match[0] for i in ("半年度", "中期")) else "-12-31")


def group_label(heading: str) -> str:
    words = [t for t in ("指数投资", "积极投资", "境内", "港股通", "境外") if t in heading]
    return " · ".join(words) if words else "基金股票投资"


def _holder_table(rows: list[list[str]], total: Decimal | None, sid: str, page: int) -> dict:
    headers = "".join(c for row in rows[:8] for c in row)
    if (
        not total
        or total <= 0
        or "个人投资者" not in headers
        or "机构投资者" not in headers
        or headers.index("机构投资者") > headers.index("个人投资者")
    ):
        return {}
    for row in rows:
        if len(row) not in (6, 8) or not all(numeric(v) is not None for v in row[:2]):
            continue
        values = [numeric(v) for v in row]
        inst, inst_pct, person, personal_pct = values[2:6]

        def agrees(amount, ratio):
            return (
                amount is not None
                and ratio is not None
                and 0 <= amount <= total
                and 0 <= ratio <= 100
                and abs(amount / total * 100 - ratio) <= Decimal("0.011")
            )

        result = dict(scope=sid + ":上市份额", page=page, total_shares=str(total))
        if agrees(person, personal_pct):
            result.update(personal=str(personal_pct), personal_shares=str(person))
        if agrees(inst, inst_pct):
            result.update(reported_institution=str(inst_pct), reported_institution_shares=str(inst))
            if len(values) == 6 and "联接基金" not in headers:
                result.update(institution_shares=str(inst), institution=str(inst * 100 / total))
            elif len(values) == 8 and "联接基金" in headers:
                feeder, feeder_pct = values[6:8]
                if agrees(feeder, feeder_pct):
                    result.update(feeder_shares=str(feeder), reported_feeder=str(feeder_pct))
                    if person is not None and inst + person + feeder == total:
                        result.update(
                            institution_shares=str(inst + feeder),
                            institution=str((inst + feeder) * 100 / total),
                        )
                    elif person is not None and inst + person == total and feeder <= inst:
                        result.update(institution_shares=str(inst), institution=str(inst * 100 / total))
        if "personal" in result or "reported_institution" in result:
            return result
    return {}


def period_columns(row, period):
    """识别表头连续的多个绝对期末，保存从右侧起的列号以跨过可选附注列。"""
    dates = []
    for cell in reversed(row):
        val = iso_date(cell)
        if not val and re.fullmatch(r"20\d{2}年末", cell):
            val = cell[:4] + "-12-31"
        if not val:
            break
        dates.insert(0, val)
    if dates.count(period) == 1 and len(dates) > 1:
        return (len(dates), dates.index(period) - len(dates))
    return None


def period_value(row, periods):
    if len(row) == 2:
        return numeric(row[-1])
    if not periods or len(row) < 1 + periods[0]:
        return None
    if any(numeric(cell) is None and cell not in ("-", "—") for cell in row[-periods[0] :]):
        return None
    return numeric(row[periods[1]])


def nav_unit(label, before_table):
    """仅核对净值字段自己的单位，或紧邻该净值表的明确表单位。"""
    own = re.search(r"[（(]([^()（）]+)[)）]$", label)
    header = re.search(r"(?:金额单位|单位)[:：]([^\s:：，。；]+)\s*$",before_table)
    value = (own or header)[1] if own or header else ""
    value = value.removesuffix("/份")
    return {"人民币元":"CNY", "人民币":"CNY", "美元":"USD", "港元":"HKD",
            "港币":"HKD", "日元":"JPY", "欧元":"EUR", "英镑":"GBP"}.get(value)


def extract_report(raw: bytes, sid: str, period: str, published: str, url: str) -> list[dict]:
    """先核对基金主代码及封面期末。分组持仓保留披露范围，比例使用同期净资产。"""
    code = sid[:6]
    profile, asset_rows, industries, positions, holder = {}, [], [], [], {}
    period_nav = net_assets = total = None
    nav_currency = None
    first_page = {}
    explicit_code = False
    no_stocks = False
    active_group = None
    complete_sections = {}
    from .events import ReportEvents

    evidence = ReportEvents()
    periods = None
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 360:
            raise ValueError("定期报告页数超出可解析范围")
        cover = re.sub(r"\s+", "", pdf.pages[0].extract_text() or "")
        printed_dates = {iso_date(t) for t in re.findall(r"20\d{2}年\d{1,2}月\d{1,2}日", cover)}
        if period not in printed_dates:
            # 季报封面有的只写报告期，不印期末日期。
            if report_period(cover) != period:
                raise ValueError("封面报告期与公告不符")
        for i, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ""
            evidence.observe(i, page, text)
            compact = re.sub(r"\s+", "", text)
            if ".." in compact and ("目录" in compact or compact.count("...") > 5):
                page.close()
                continue
            if re.search(r"本基金(?:本)?报告期末未持有股票[。；]", compact):
                no_stocks = True
            if (
                i > 14
                and not active_group
                and not periods
                and not any(
                    w in compact
                    for w in (
                        "投资组合",
                        "股票代码",
                        "占基金",
                        "基金份额持有人",
                        "持有份额",
                        "持有人结构",
                        "资产负债表",
                        "净资产合计",
                    )
                )
            ):
                page.close()
                continue
            previous_bottom = 0
            for table in page.find_tables():
                left, top, right, bottom = table.bbox
                if top <= 1:
                    before = ""
                else:
                    before = (
                        page.crop((0, min(previous_bottom, top - 0.01), page.width, top)).extract_text() or ""
                    )
                previous_bottom = bottom
                headings = re.findall(r"(?m)^\s*\d+(?:\.\d+)+[ \t]+([^\n]+)", before)
                title = re.sub(r"\s+", "", headings[-1]) if headings else ""
                rows = [[re.sub(r"\s+", "", v) for v in row if v and v.strip()] for row in table.extract()]
                headers = "".join(s for row in rows[:3] for s in row)
                # 跨页表格的首行可直接是数据。遇新章节且没有同表头则解除上一表的期末列。
                if title:
                    periods = None
                quarter_table = any(len(r)==2 and r[0]=="主要财务指标" and r[1].startswith("报告期") and
                                    [iso_date(d) for d in re.findall(r"20\d{2}年\d{1,2}月\d{1,2}日",r[1])][-1:] == [period]
                                    for r in rows[:2])
                for row in rows:
                    dated = period_columns(row, period)
                    if dated:
                        periods = dated
                    if len(row) == 2 and row[0] in ("基金主代码", "交易代码", "基金代码"):
                        if row[1] == code:
                            explicit_code = True
                    if len(row) == 2 and row[0] in PROFILE:
                        key = PROFILE[row[0]]
                        value = row[1]
                        if key in ("established", "listed"):
                            value = iso_date(value)
                        if value:
                            profile[key] = value
                            first_page.setdefault("profile", i)
                    if len(row) == 2 and row[0] in ("报告期末基金份额总额", "期末基金份额总额"):
                        total = numeric(row[1].removesuffix("份"))
                    if row and row[0] in ("期末基金资产净值", "报告期末基金资产净值", "净资产合计"):
                        value = period_value(row, periods)
                        if value is not None:
                            net_assets = value
                    nav_label = row[0] if row else ""
                    if quarter_table:
                        nav_label = re.sub(r"^\d{1,2}[.．、]", "", nav_label)
                    if re.fullmatch(r"(?:报告)?期末基金份额净值(?:[（(][^()（）]+[）)])?",nav_label):
                        value = period_value(row, periods)
                        if value is not None:
                            period_nav = value
                            nav_currency = nav_unit(row[0], before)
                            first_page.setdefault("daily", i)
                if "机构投资者" in headers or any("机构投资者" in r for r in rows[:2]):
                    holder.update(_holder_table(rows, total, sid, i))
                if "占基金总资产" in headers and "金额" in headers:
                    first_page.setdefault("portfolio", i)
                    for r in rows:
                        if len(r) == 4 and r[0].isdigit() and r[1] != "合计":
                            amount = numeric(r[-2])
                            weight = numeric(r[-1])
                            if amount is not None:
                                asset_rows.append(
                                    dict(
                                        name=r[1],
                                        amount=str(amount),
                                        raw_weight=str(weight) if weight is not None else None,
                                        page=i,
                                    )
                                )
                        elif (
                            len(r) == 3
                            and r[0] in ("其中：股票", "其中:股票", "其中：债券", "其中:债券")
                            and asset_rows
                        ):
                            if numeric(r[-2]) == numeric(asset_rows[-1]["amount"]):
                                asset_rows[-1]["name"] = r[0][-2:]
                    active_group = None
                if "行业类别" in headers and "公允价值" in headers:
                    active_group = ("industry", group_label(title))
                elif (
                    "股票代" in headers
                    and "股票名称" in headers
                    and "公允价值" in headers
                    and not any(w in title[-95:] for w in ("流通受限", "买入", "卖出"))
                ):
                    active_group = ("stock", group_label(title))
                    complete_sections[active_group[1]] = "所有股票" in title or "全部股票" in title
                elif active_group and rows:
                    first = rows[0]
                    continuation = (
                        len(first) == 4 and re.fullmatch(r"[A-S]", first[0])
                        if active_group[0] == "industry"
                        else len(first) == 6 and first[0].isdigit() and re.fullmatch(r"\d{5,6}", first[1])
                    )
                    if not continuation:
                        active_group = None
                if not active_group:
                    continue
                kind, group = active_group
                for r in rows:
                    if (
                        kind == "industry"
                        and len(r) == 4
                        and re.fullmatch(r"[A-S]", r[0])
                        and numeric(r[3]) is not None
                    ):
                        industries.append(
                            dict(
                                name=r[1],
                                group=group,
                                amount=r[2].replace(",", ""),
                                weight=r[3].rstrip("%"),
                                page=i,
                            )
                        )
                    if (
                        kind == "stock"
                        and len(r) == 6
                        and r[0].isdigit()
                        and re.fullmatch(r"\d{5,6}", r[1])
                        and numeric(r[-1]) is not None
                        and numeric(r[-2]) is not None
                    ):
                        positions.append(
                            dict(
                                code=r[1],
                                name=r[2],
                                group=group,
                                rank=int(r[0]),
                                amount=r[-2].replace(",", ""),
                                weight=r[-1].rstrip("%"),
                                page=i,
                            )
                        )
            page.close()
    if not explicit_code:
        raise ValueError("报告未核实所选基金交易代码")
    for item in asset_rows:
        if net_assets and net_assets > 0:
            item["weight"] = str(Decimal(item["amount"]) * 100 / net_assets)
    facts = []

    def add(kind, data, page):
        facts.append(dict(kind=kind, date=period, public=published, source=url + f"#page={page}", data=data))

    if profile:
        add("profile", profile, first_page.get("profile", 1))
    if period_nav and period_nav > 0:
        fields = {"nav":str(period_nav)}
        if nav_currency:
            fields["nav_currency"] = nav_currency
        add("daily", fields, first_page["daily"])
    if positions or asset_rows or industries or no_stocks:
        keys = [(x["group"], x["rank"]) for x in positions]
        if len(keys) != len(set(keys)):
            positions = []  # 无法确认续页是否串入另一表时保留有效的其他分项。
        stock_value = next((numeric(r["amount"]) for r in asset_rows if r["name"] == "股票"), None)
        by_group = defaultdict(list)
        for p in positions:
            by_group[p["group"]].append(p)
        complete = all(
            complete_sections.get(group)
            and [p["rank"] for p in group_rows] == list(range(1, len(group_rows) + 1))
            and len({p["code"] for p in group_rows}) == len(group_rows)
            for group, group_rows in by_group.items()
        )
        full_rows = (
            positions
            and complete
            and stock_value
            and net_assets
            and sum(Decimal(p["amount"]) for p in positions) == stock_value
        )
        if full_rows:
            securities = {}
            for p in positions:
                key = (p["code"], p["name"])
                if key not in securities:
                    securities[key] = dict(p, group="全基金", amount="0")
                securities[key]["amount"] = str(Decimal(securities[key]["amount"]) + Decimal(p["amount"]))
            positions = sorted(securities.values(), key=lambda p: (-Decimal(p["amount"]), p["code"]))[:10]
            for rank, p in enumerate(positions, 1):
                p.update(rank=rank, weight=str(Decimal(p["amount"]) * 100 / net_assets))
        else:
            positions = [p for p in positions if p["rank"] <= 10]
        rank_ok = bool(
            full_rows
            or positions
            and all(x["group"] == "基金股票投资" for x in positions)
            and [x["rank"] for x in positions] == list(range(1, len(positions) + 1))
        )
        add(
            "portfolio",
            dict(
                positions=positions,
                assets=asset_rows,
                industries=industries,
                no_stocks=no_stocks,
                rank_verified=rank_ok,
            ),
            first_page.get("portfolio", 1),
        )
    if holder:
        add("holders", holder, holder["page"])
    facts.extend(evidence.rows(period, published, url))
    facts.extend(evidence.share_review(period, published, url))
    return facts
