"""按正式基金定期报告原表提取可定位的数据；无完整分母时保留缺项。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
import unicodedata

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
    value = unicodedata.normalize("NFKC", text).strip().removesuffix("%")
    if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", value):
        value = value.replace(",", "")
    if not NUMBER.fullmatch(value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def amount_value(text):
    return None if "%" in text or "％" in text else numeric(text)


def shares_reconcile(total, *parts):
    """整数份额按原数核对，小数份额允许各披露项末位的舍入差。"""
    tolerance = sum(Decimal(1).scaleb(n.as_tuple().exponent) / 2
                    for n in (total, *parts) if n.as_tuple().exponent < 0)
    return abs(total - sum(parts)) <= tolerance


def iso_date(value: str) -> str | None:
    found = re.fullmatch(r"(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})日?", value.strip())
    if found:
        try:
            return date(*map(int, found.groups())).isoformat()
        except ValueError:
            pass
    return None


def report_period(title: str) -> str | None:
    title = "".join(unicodedata.normalize("NFKC", title).split())
    match = re.search(r"(20\d{2})年(?:度?第?([一二三四1234])季(?:度)?|半年度?|中期|年?度)报告", title)
    if not match or any(t in title for t in ("提示性", "摘要", "关于")):
        return None
    quarter = match.group(2)
    if quarter:
        return match[1] + dict(zip("一二三四1234", ("-03-31", "-06-30", "-09-30", "-12-31") * 2))[quarter]
    return match[1] + ("-06-30" if any(i in match[0] for i in ("半年", "中期")) else "-12-31")


def group_label(heading: str) -> str:
    words = [t for t in ("指数投资", "积极投资", "境内", "港股通", "境外") if t in heading]
    return " · ".join(words) if words else "基金股票投资"


def _holder_table(rows: list[list[str]], total: Decimal | None, sid: str, page: int) -> dict:
    headers = "".join(c for row in rows[:8] for c in row)
    if (
        total is not None and total <= 0
        or "个人投资者" not in headers
        or "机构投资者" not in headers
    ):
        return {}
    # 多份额类别的 A/C/合计不可当作挂牌份额。只采用有明确交易代码的类别行。
    candidates = [r for r in rows if len(r) >= 6 and any(numeric(v) is not None for v in r[-4:])]
    if any("份额级别" in v or "份额类别" in v for r in rows[:4] for v in r) or len(candidates) > 1:
        candidates = [r[1:] for r in candidates if r[0] == sid[:6]]
        total = None  # 报告首页的全基金总额不能作单个份额类别的分母。
    if len(candidates) != 1:
        return {}
    reversed_groups = headers.index("机构投资者") > headers.index("个人投资者")
    for row in candidates:
        if len(row) not in (6, 8):
            continue
        values = [numeric(v) for v in row]
        inst, inst_pct, person, personal_pct = values[2:6]
        if reversed_groups:
            inst, inst_pct, person, personal_pct = person, personal_pct, inst, inst_pct

        def agrees(amount, ratio):
            return (
                amount is not None
                and ratio is not None
                and total is not None
                and 0 <= amount <= total
                and 0 <= ratio <= 100
                and abs(amount / total * 100 - ratio) <= max(Decimal("0.011"), Decimal(1).scaleb(ratio.as_tuple().exponent) / 2)
            )

        result = dict(scope=sid + ":上市份额", page=page)
        if total is not None:
            result["total_shares"] = str(total)
        if inst_pct is not None and 0 <= inst_pct <= 100:
            result["reported_institution"] = str(inst_pct)
        if inst is not None and inst >= 0 and (total is None or inst <= total):
            result["reported_institution_shares"] = str(inst)
        if person is not None and person >= 0 and (total is None or person <= total):
            result["personal_shares"] = str(person)
        if agrees(person, personal_pct):
            result.update(personal=str(personal_pct), personal_shares=str(person))
        elif personal_pct is not None and 0 <= personal_pct <= 100 and (person is None or total is None):
            result["personal"] = str(personal_pct)
        if agrees(inst, inst_pct):
            if len(values) == 6 and "联接基金" not in headers:
                result.update(institution_shares=str(inst), institution=str(inst * 100 / total))
            elif len(values) == 8 and "联接基金" in headers:
                feeder, feeder_pct = values[6:8]
                if agrees(feeder, feeder_pct):
                    result.update(feeder_shares=str(feeder), reported_feeder=str(feeder_pct))
                    separate = person is not None and shares_reconcile(total, inst, person, feeder)
                    included = person is not None and feeder <= inst and shares_reconcile(total, inst, person)
                    if separate and (not included or feeder == 0):
                        result.update(
                            institution_shares=str(inst + feeder),
                            institution=str((inst + feeder) * 100 / total),
                        )
                    elif included and not separate:
                        result.update(institution_shares=str(inst), institution=str(inst * 100 / total))
        elif len(values) == 6 and "联接基金" not in headers and (inst is None or total is None or inst_pct is None):
            if "reported_institution" in result:
                result["institution"] = result["reported_institution"]
            if "reported_institution_shares" in result:
                result["institution_shares"] = result["reported_institution_shares"]
        if any(k in result for k in ("personal", "personal_shares", "reported_institution", "reported_institution_shares")):
            return result
    return {}


def period_columns(row, period):
    """保留原表列号，某一期或附注留空时其他期次仍对准自己的表头。"""
    dates = []
    end = len(row)
    while end and not row[end - 1]:
        end -= 1
    for cell in reversed(row[:end]):
        val = iso_date(cell)
        if not val and re.fullmatch(r"20\d{2}年末", cell):
            val = cell[:4] + "-12-31"
        if not val:
            break
        dates.insert(0, val)
    if dates.count(period) == 1 and len(dates) > 1:
        return len(row), end - len(dates) + dates.index(period)
    return None


def period_value(row, periods):
    if periods:
        return amount_value(row[periods[1]]) if len(row) == periods[0] else None
    values = [v for v in row if v]
    return amount_value(values[-1]) if len(values) == 2 else None


def quarter_metrics(layout, period):
    """两列季报表头可能被 PDF 切成几行，先按原列拼回报告期。"""
    header = []
    for cells in layout:
        if len(cells) != 2 or cells[0] not in ("", "主要财务指标"):
            break
        header.append(cells)
    label = "".join(row[0] for row in header)
    span = "".join(row[1] for row in header)
    dates = re.findall(r"20\d{2}年\d{1,2}月\d{1,2}日", span)
    return label == "主要财务指标" and span.startswith("报告期") and bool(dates) and iso_date(dates[-1]) == period


def nav_unit(label, before_table):
    """仅核对净值字段自己的单位，或紧邻该净值表的明确表单位。"""
    own = re.search(r"[（(]([^()（）]+)[)）]$", label)
    header = re.search(r"(?:金额单位|单位)[:：]([^\s:：，。；]+)\s*$",before_table)
    value = (own or header)[1] if own or header else ""
    value = value.removesuffix("/份")
    return {"人民币元":"CNY", "人民币":"CNY", "美元":"USD", "港元":"HKD",
            "港币":"HKD", "日元":"JPY", "欧元":"EUR", "英镑":"GBP"}.get(value)


def amount_scale(label, before_table):
    """金额列自己的单位优先，其次用紧邻表头的金额单位。"""
    explicit = re.search(r"[（(]([^()（）]+)[)）]", label)
    if not explicit:
        explicit = re.search(r"(?:金额单位|单位)[:：]\s*([^\s，。；]+)\s*$", before_table)
    if not explicit:
        return 1
    unit = explicit[1].removeprefix("人民币")
    return {"元": 1, "千元": 1000, "万元": 10000, "百万元": 1000000, "亿元": 100000000}.get(unit)


def scaled_amount(value, scale):
    return value * scale if value is not None and scale is not None else None


def holding_columns(layout, title):
    """按列名定位，保留原列号，让数量、行业代码等辅助列可有可无。"""
    for cells in layout[:3]:
        columns = {}
        for i, label in enumerate(cells):
            if label.startswith(("序号", "排名")):
                columns["rank"] = i
            elif label in ("证券代码", "股票代码"):
                columns["code"] = i
            elif label in ("证券名称", "股票名称"):
                columns["name"] = i
            elif label in ("行业类别", "行业名称", "行业分类"):
                columns["industry"] = i
            elif label in ("行业代码", "代码"):
                columns["industry_code"] = i
            elif label.startswith("公允价值"):
                columns["amount"] = i
            elif "占" in label and ("净值" in label or "净资产" in label):
                columns["weight"] = i
        if "weight" not in columns:
            continue
        if "industry" in columns:
            return "industry", columns
        labels = title + "".join(cells)
        if {"rank", "code", "name"} <= columns.keys() and "股票" in labels and not any(
            word in labels for word in ("流通受限", "买入", "卖出", "债券", "资产支持证券")
        ):
            return "stock", columns
    return None


def holding_row(cells, kind, columns, scale, group, page):
    if len(cells) <= max(columns.values()):
        return None
    values = {k: cells[i] for k, i in columns.items()}
    weight = numeric(values["weight"])
    if weight is None or weight < 0:
        return None
    amount = scaled_amount(amount_value(values.get("amount", "")), scale)
    item = dict(group=group, weight=str(weight), amount=str(amount) if amount is not None and amount >= 0 else None, page=page)
    if kind == "industry":
        name = values["industry"]
        if "industry_code" in values and not re.fullmatch(r"[A-Za-z0-9.]+", values["industry_code"]):
            return None
        if not name or name in ("合计", "总计") or any(v in ("合计", "总计") for v in cells[:2]):
            return None
        return dict(item, name=name)
    if (not values["rank"].isdigit() or int(values["rank"]) < 1 or not values["name"]
            or not re.fullmatch(r"(?:\d{4,6}(?:\.[A-Z]{1,3})?|[A-Z][A-Z0-9.\-]{0,14})", values["code"])):
        return None
    return dict(item, name=values["name"], code=values["code"], rank=int(values["rank"]))


def extract_report(raw: bytes, sid: str, period: str, published: str, url: str) -> list[dict]:
    """先核对基金主代码及封面期末。分组持仓保留披露范围，比例使用同期净资产。"""
    code = sid[:6]
    profile, asset_rows, industries, positions, holder = {}, [], [], [], {}
    period_nav = net_assets = total = None
    nav_currency = None
    first_page = {}
    explicit_code = False
    main_codes, traded_codes = set(), set()
    no_stocks = False
    skipped_positions = False
    active_group = None
    asset_continuation = None
    complete_sections = {}
    from .events import ReportEvents

    evidence = ReportEvents()
    periods = None
    quarter_page = 0
    quarter_unit = None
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
            if re.search(r"本基金(?:在|于)?(?:本)?报告期末(?:未持有|未投资)(?:任何)?股票[。；;]", compact):
                no_stocks = True
            if (
                i > 14
                and not active_group and not asset_continuation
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
                layout = [["".join(unicodedata.normalize("NFKC", v or "").split()) for v in row]
                          for row in table.extract()]
                rows = [[v for v in row if v] for row in layout]
                headers = "".join(s for row in rows[:3] for s in row)
                # 跨页表格的首行可直接是数据。遇新章节且没有同表头则解除上一表的期末列。
                if title:
                    periods = None
                quarter_header = quarter_metrics(layout, period)
                continuation = (quarter_page == i-1 and quarter_page > 0 and not title and rows and
                                all(len(r) == 2 and re.fullmatch(r"[1-5][.、](?:本期已实现收益|本期利润|加权平均基金份额本期利润|期末基金资产净值|期末基金份额净值)", r[0])
                                    for r in rows if r))
                quarter_table = quarter_header or continuation
                quarter_page = i if quarter_table else 0
                if quarter_header:
                    quarter_unit = nav_unit("", before)
                if quarter_table:
                    periods = None
                for row, cells in zip(rows, layout):
                    dated = period_columns(cells, period)
                    if dated:
                        periods = dated
                    if len(row) == 2 and row[0].rstrip(":") in ("基金主代码", "交易代码", "基金代码", "场内交易代码"):
                        if row[0].rstrip(":") == "基金主代码":
                            main_codes.add(row[1])
                        if row[0].rstrip(":") in ("交易代码", "场内交易代码"):
                            traded_codes.add(row[1])
                        if row[1] == code:
                            explicit_code = True
                    if len(row) == 2 and row[0].rstrip(":") in PROFILE:
                        key = PROFILE[row[0].rstrip(":")]
                        value = row[1]
                        if key in ("established", "listed"):
                            value = iso_date(value)
                        if value:
                            profile[key] = value
                            first_page.setdefault("profile", i)
                    if len(row) == 2 and row[0] in ("报告期末基金份额总额", "期末基金份额总额"):
                        unit = re.fullmatch(r"([\d,.]+)(万?份)?", row[1])
                        if unit:
                            total = scaled_amount(numeric(unit[1]), 10000 if unit[2] == "万份" else 1)
                    nav_label = row[0] if row else ""
                    if quarter_table:
                        nav_label = re.sub(r"^\d{1,2}[.、]", "", nav_label)
                    if re.fullmatch(r"(?:(?:报告)?期末基金资产净值|净资产合计)(?:\([^)]+\))?", nav_label):
                        value = scaled_amount(period_value(cells, periods), amount_scale(nav_label, before))
                        if value is not None:
                            net_assets = value
                    if re.fullmatch(r"(?:报告)?期末基金份额净值(?:[（(][^()（）]+[）)])?",nav_label):
                        value = period_value(cells, periods)
                        if value is not None:
                            period_nav = value
                            nav_currency = nav_unit(row[0], before) or (quarter_unit if quarter_table else None)
                            first_page.setdefault("daily", i)
                if "机构投资者" in headers or any("机构投资者" in r for r in rows[:2]):
                    holder.update(_holder_table(layout, total, sid, i) or _holder_table(rows, total, sid, i))
                asset_header = "占基金总资产" in headers and "金额" in headers
                if asset_header:
                    label = next(cell for r in rows[:3] for cell in r if "金额" in cell)
                    asset_continuation = (amount_scale(label, before), 1)
                elif asset_continuation:
                    next_row = next((r for r in rows if r), [])
                    if (title or not next_row or not (next_row[0].startswith("其中:")
                            or len(next_row) == 4 and next_row[0] == str(asset_continuation[1]))):
                        asset_continuation = None
                if asset_continuation:
                    first_page.setdefault("portfolio", i)
                    for r in rows:
                        if len(r) == 4 and r[0].isdigit() and r[1] != "合计":
                            scale = asset_continuation[0]
                            asset_continuation = (scale, int(r[0]) + 1)
                            amount = scaled_amount(amount_value(r[-2]), scale)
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
                            if scaled_amount(numeric(r[-2]), asset_continuation[0]) == numeric(asset_rows[-1]["amount"]):
                                asset_rows[-1]["name"] = r[0][-2:]
                    active_group = None
                heading = holding_columns(layout, title)
                if heading:
                    kind, columns = heading
                    group = group_label(title)
                    amount_label = next((r[columns["amount"]] for r in layout[:3]
                                         if "amount" in columns and len(r) > columns["amount"]
                                         and r[columns["amount"]].startswith("公允价值")), "")
                    scale = amount_scale(amount_label, before)
                    active_group = kind, columns, scale, group
                    if kind == "stock":
                        complete_sections[group] = "所有股票" in title or "全部股票" in title
                elif active_group and (title or not layout or not holding_row(layout[0], *active_group, i)):
                    active_group = None
                if active_group:
                    kind, columns, scale, group = active_group
                    for cells in layout:
                        item = holding_row(cells, kind, columns, scale, group, i)
                        if item:
                            (positions if kind == "stock" else industries).append(item)
                            first_page.setdefault("portfolio", i)
                        elif kind == "stock" and len(cells) > columns["rank"] and cells[columns["rank"]].isdigit():
                            skipped_positions = True
            page.close()
    if not explicit_code or len(main_codes) > 1 or main_codes and code not in main_codes | traded_codes:
        raise ValueError("报告未核实所选基金交易代码")
    if positions or any(Decimal(item["weight"]) > 0 for item in industries):
        no_stocks = False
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
        seen, ambiguous = set(), set()
        for item in positions:
            key = item["group"], item["rank"]
            if key in seen:
                ambiguous.add(item["group"])
            seen.add(key)
        if ambiguous:
            positions = [p for p in positions if p["group"] not in ambiguous]
            skipped_positions = True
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
            and complete and not skipped_positions
            and stock_value
            and net_assets
            and all(p["amount"] is not None for p in positions)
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
            or positions and not skipped_positions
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
