"""北交所报告中的合并资产核对、季度累计和单季、期末普通股股数。"""

from decimal import Decimal, ROUND_HALF_UP
import re

from .bse_tables import NUMBER, STATEMENT

EXTRACT_VERSION = 3


def needs_refresh(extract):
    version = extract.get("bse_extract_version", 0)
    return version < 2 or version == 2 and not extract.get("currency_proof")
VALUE = re.compile(rf"(?<![\d,.])({NUMBER})(%?)(?![\d,.])")
TABLE_CHANGE = re.compile(
    r"(?m)^.*(?:单位[：:]\s*(?!(?:人民币)?元(?:\s|$))\S|"
    r"(?:口径|编制范围)[：:]\s*母公司|母公司(?:利润表|现金流量表)).*$"
)
SUMMARY = {
    "营业收入": ("营业收入", "元"),
    "归属于上市公司股东的净利润": ("归母净利润", "元"),
    "归属于上市公司股东的扣除非经常性损益后的净利润": ("扣非归母净利润", "元"),
    "经营活动产生的现金流量净额": ("经营活动现金流量净额", "元"),
    "基本每股收益（元/股）": ("基本每股收益", "元/股"),
    "基本每股收益": ("基本每股收益", "元/股"),
    "加权平均净资产收益率%（依据归属于上市公司股东的净利润计算）": ("加权平均净资产收益率", "%"),
}


def needed_pages(pages):
    indices = {i for i,p in enumerate(pages) if "合并财务报表项目注释" in p and
               "金额单位为人民币元" in "".join(p.split())}
    for i, text in enumerate(pages):
        if i > 6 and re.search(r"[（(][六七八][）)]\s*母公司现金流量表", text):
            indices.add(i)
            break
        if re.search(
            r"合并(?:利润表|现金流量表|资产负债表)|母公司(?:利润表|资产负债表)|"
            r"营业总收入|净利润（净亏损以|资产总计|负债合计|经营活动产生的现金|"
            r"主要财务数据|盈利能力|加权平均净资产收益率|有限售股份总数|总股本|人民币元、(?:人民币)?万元",
            text,
        ):
            indices.update(range(max(0, i - 1), min(len(pages), i + 2)))
    return indices


def currency_declaration(pages):
    """报告列报币种优先，释义必须明确元与人民币元的对应关系。"""
    currency = "".join("".join(pages).split())
    declared = re.findall(
        r"(?:合并财务报表|财务报表|合并报表)(?:均)?(?:以|采用)"
        r"([^。；，]{1,10}?)(?:列[示报]|呈列|为列报货币)",
        currency,
    )
    declared += re.findall(
        r"(?:编制(?:本)?财务报表(?:时)?(?:所)?采用的货币|合并财务报表的列报货币)(?:均)?(?:为|是)([^。；，,]{1,10})[。；，,]",
        currency,
    )
    for block in pages:
        for line in block.splitlines():
            declared += re.findall(
                r"(?:列报(?:币种|货币)|报表(?:的)?编报货币)(?:[：:]|为|是)"
                r"([^。；，,;（）()]{1,18})(?:[。；，,;（）()]|$)",
                "".join(line.split()),
            )
    rmb_presentation = r"人民币(?:百万元|千元|万元|亿元|元)?(?:为单位)?"
    if any(v not in ("CNY", "RMB", "持续经营为基础") and not re.fullmatch(rmb_presentation,v) for v in declared):
        return False, None
    for i, block in enumerate(pages, 1):
        compact = "".join(block.split())
        if any(re.fullmatch(r"\s*元\s+指\s+人民币元\s*", line) for line in block.splitlines()):
            return True, i
        if re.search(
            r"元、万元(?:、亿元)?指人民币元、(?:人民币)?万元|元[:：]人民币元[,，]中国之法定货币单位|"
            r"编制(?:本)?财务报表(?:时)?(?:所)?采用的货币(?:均)?为人民币|财务报表以"+rmb_presentation+r"(?:列[示报]|呈列)|"
            r"本报告所用记账本位币均?为人民币|"
            r"财务报表附注[（(]除特别说明外[，,]金额单位为人民币元[）)]",
            compact,
        ):
            return True, i
        if re.search(r"财务报表附注20\d{2}年度金额单位[:：]人民币元", compact):
            return True, i
        if ("本公司以人民币为记账本位币" in currency and
                re.search(r"将以外币表示的财务报表折算为人民币金额表示的财务报表", compact)):
            return True, i
        if (re.search(r"本公司(?:采用|以)人民币(?:作)?为记账本位币", compact)
                and re.search(r"(?:本公司|本集团)(?:下属)?子公司[^。；;]{0,50}记账本位币[,，]"
                              r"在编制(?:合并)?财务报表时[^。；;]{0,80}外币报表折算"
                              r"[^。；;]{0,30}折算为人民币[。；;]", compact)):
            return True, i
    return None, None


def filing_currency(pages, layout):
    raw, p = currency_declaration(pages)
    visual, q = currency_declaration(layout)
    if raw is False or visual is False:
        return False, None
    return (raw, p) if raw is not None else (visual, q)


def balance_anchor(pages, period):
    from .filing_layout import SCALE, compact as normalize_line

    year, month, end = map(int, period.split("-"))
    headers = {f"{year}年{month}月{end}日{year-1}年12月31日"}
    if period.endswith("12-31"):
        headers.add(f"{year}年12月31日{year}年1月1日")
    section = dated = date_on_title = False
    scale = None
    rows = {}
    for i, text in enumerate(pages, 1):
        lines = [normalize_line(s) for s in text.splitlines()]
        report_label = {3:"第一季度", 6:"半年度", 9:"第三季度", 12:"年度"}[month]
        dated_page = any(s.endswith(f"{year}年{report_label}报告") for s in lines[:3])
        if not text:
            section = False
        for n, line in enumerate(text.splitlines()):
            compact = lines[n]
            heading = STATEMENT.fullmatch(re.sub(r"-续$", "(续)", re.sub(r"^\d+[、.]", "", compact)))
            if heading:
                section = heading[1] == "合并" and heading[2] == "资产负债表"
                scale, dated = None, False
                date_on_title = dated_page or f"{year}年{month}月{end}日" in lines[max(0,n-2):n]
            if not section:
                continue
            if re.fullmatch(rf"{year}年0?{month}月0?{end}日", compact):
                date_on_title = True
            if compact.startswith(("单位", "金额单位", "币种", "编制单位")):
                match = re.fullmatch(r"(?:编制单位:[^:]{1,70}?)?(?:金额)?单位:(?:人民币)?(百万元|亿元|万元|千元|元)(?:,?币种:人民币)?", compact)
                scale = SCALE[match[1]] if match else None
            if compact.startswith("项目"):
                header = compact.removeprefix("项目").removeprefix("附注")
                annual_header = month == 12 and header in ("本年年末余额上年年末余额", "本年年末余额上年年末余额(已重述)")
                dated = header in headers or (date_on_title and (header == "期末余额期初余额" or annual_header))
            if scale and dated:
                row = re.fullmatch(rf"(资产总计|负债合计)\s+({NUMBER})\s+({NUMBER})", line.strip())
                if row:
                    if row[1] in rows:
                        return {}
                    rows[row[1]] = ([format(Decimal(v.replace(",", ""))*scale, "f") for v in row.groups()[1:]], i)
    return rows if len(rows) == 2 else {}


def currency_basis(pages, layout, filing, annual):
    declared, page = filing_currency(pages, layout)
    if declared is False:
        return None, {}
    anchors = balance_anchor(layout, filing["period_end"])
    if declared is not None:
        return (
            dict(version=filing["sha256"], page=page, basis="本报告列报币种") if declared else None
        ), anchors
    if filing["kind"] == "annual":
        return audited_currency(pages, filing) or note_currency(layout, filing), anchors
    return matching_currency(filing, anchors, annual), anchors


def note_currency(pages, filing):
    """币种仅写在合并附注时，以两项资产的期初和期末共四个金额核对同年合并表。"""
    from .filing_layout import compact

    year = int(filing["period_end"][:4])
    assets = ("货币资金","应收票据","应收账款","存货")
    values = {}
    for n,p in enumerate(pages,1):
        text = compact(p)
        if not ("合并资产负债表" in text and "单位:元" in text and
                f"{year}年12月31日{year-1}年12月31日" in text and "母公司资产负债表" not in text):
            continue
        for row in p.splitlines():
            cells = row.split()
            if len(cells)>=3 and cells[0] in assets and all(re.fullmatch(NUMBER,v) for v in cells[-2:]):
                values[cells[0]]=tuple(Decimal(v.replace(",","")) for v in cells[-2:]),n
    for n,p in enumerate(pages,1):
        body=compact(p)
        if not ("合并财务报表项目注释" in body and f"期末系指{year}年12月31日" in body and
                f"上年系指{year-1}年度。金额单位为人民币元" in body):
            continue
        matched = set()
        section,dated = None,False
        for line in p.splitlines():
            s=compact(line)
            if m:=re.fullmatch(r"\([一二三四五六七八九十]+\)(.+)",s):
                section,dated=m[1],False
            elif s in ("项目期末数期初数","种类期末数期初数"):
                dated=True
            elif section in values and dated and (m:=re.fullmatch(rf"合计\s+({NUMBER})\s+({NUMBER})",line.strip())):
                if tuple(Decimal(v.replace(",","")) for v in m.groups())==values[section][0]:
                    matched.add(section)
                dated=False
        if len(matched)>=2:
            return dict(version=filing["sha256"],page=n,basis="合并附注明示人民币，两项资产期末和期初均与合并表一致",
                        statement_pages=sorted({values[k][1] for k in matched}))
    return None


def audited_currency(pages, filing):
    """用审计报告明示人民币的年度收入、年末资产账面值核对两张合并表。"""
    from .filing_layout import SCALE, compact

    year = filing["period_end"][:4]
    blocks = [compact(s) for s in pages]
    if not any(re.search(r"本公司(?:及境内子公司)?采用人民币(?:作)?为记账本位币", s) for s in blocks):
        return None
    starts = [i for i, s in enumerate(blocks) if "关键审计事项" in s and
              any("审计报告" in page for page in blocks[max(0, i-1):i+1])]
    audit_pages = {j for i in starts for j in range(i, min(i + 3, len(pages)))}
    rules = (
        ("合并资产负债表", rf"截至{year}年12月31日[,，][^。,，；]{{0,24}}?货币资金余额为人民币", "货币资金"),
        ("合并资产负债表", rf"截至{year}年12月31日[,，][^。,，；]{{0,24}}?应收账款账面余额为人民币"
                       r"[\d,.]+亿元[,，]坏账准备为人民币[\d,.]+亿元[,，]账面价值为人民币", "应收账款"),
        ("合并利润表", rf"{year}年度(?:[,，]财务报表所示营业收入发生额|[\u4e00-\u9fff]{{2,15}}公司营业收入金额)为人民币",
                     "(?:其中[：:])?营业收入"),
    )
    evidence = []
    matched_titles = set()
    for title, prefix, label in rules:
        quoted = [(i, m) for i in audit_pages for m in re.finditer(
            prefix + rf"({NUMBER})(亿元|万元|百万元|元)", blocks[i])]
        if not quoted:
            continue
        rows = []
        for i, page in enumerate(pages):
            lines = page.splitlines()
            for n, line in enumerate(lines):
                if not re.fullmatch(r"(?:\d+[、.]|[（(][一二三四五六七八九十]+[）)])?" + title, compact(line)):
                    continue
                tail = (lines[n+1:] + (pages[i+1].splitlines() if i+1 < len(pages) else []))[:25]
                stop = next((j for j, l in enumerate(tail) if re.fullmatch(
                    r"(?:\d+[、.]|[（(][一二三四五六七八九十]+[）)])?(?:母公司|合并)(?:资产负债表|利润表|现金流量表)", compact(l))), len(tail))
                tail = tail[:stop]
                headers = [compact(s) for s in tail[:7]]
                balance_dates = f"项目{year}年12月31日{int(year)-1}年12月31日"
                dated = (f"项目{year}年度{int(year)-1}年度" in headers if title == "合并利润表" else
                         balance_dates in headers or f"{year}年12月31日" in headers and "项目期末余额期初余额" in headers)
                if not dated or "单位:元" not in headers:
                    continue
                rows.extend((i + (n+1+j >= len(lines)), Decimal(m[1].replace(",", ""))) for j, s in enumerate(tail)
                            if (m := re.fullmatch(label + rf"\s+({NUMBER})\s+{NUMBER}", s.strip())))
        if len(quoted) != 1 or len(rows) != 1:
            return None
        audit_page, match = quoted[0]
        printed = Decimal(match[1].replace(",", ""))
        exact = rows[0][1] / SCALE[match[2]]
        if exact.quantize(printed, rounding=ROUND_HALF_UP) != printed:
            return None
        evidence.append((audit_page+1, rows[0][0]+1))
        matched_titles.add(title)
    if matched_titles != {"合并资产负债表", "合并利润表"}:
        return None
    return dict(version=filing["sha256"], page=evidence[0][0], basis="审计报告明确人民币的两项金额与同年合并表勾稽",
                audit_pages=[i for i,_ in evidence], statement_pages=[j for _,j in evidence])


def matching_currency(filing, anchors, annual):
    if not annual or not anchors or filing["kind"] not in ("q1", "q3", "interim"):
        return None
    if (
        annual["stock_id"] != filing["stock_id"]
        or annual["period_end"] != f"{int(filing['period_end'][:4])-1}-12-31"
        or annual["published_at"] > filing["published_at"]
        or not annual.get("currency_proof")
        or annual["currency_proof"]["version"] != annual["sha256"]
    ):
        return None
    old = annual.get("balance_anchor", {})
    if set(old) != set(anchors) or any(Decimal(old[k][0][0]) != Decimal(v[0][1]) for k, v in anchors.items()):
        return None
    proof = dict(
        version=annual["sha256"],
        page=annual["currency_proof"]["page"],
        period=annual["period_end"],
        basis="本期合并资产、负债期初数与人民币年报期末数逐项一致",
        opening_pages=[v[1] for v in anchors.values()],
        closing_pages=[old[k][1] for k in anchors],
    )
    return proof


def summary_rows(body, page, *, annual=False):
    """行名被折行或与数字并排时，以相邻指标的完整边界还原行名；保留金额列和百分比列。"""
    rows = {}
    body = TABLE_CHANGE.split(body, maxsplit=1)[0]
    starts = []
    for m in re.finditer(
        r"(?m)^(?:营业收入|扣除的?与主营业务无关的|毛利率|归属于(?:上市|挂牌)公司|经营活动产生|基本每股收益|加权平均)", body
    ):
        if starts and m[0].startswith("归属于"):
            before = body[starts[-1] : m.start()]
            if before.startswith("加权平均") and before.count("（") > before.count("）"):
                continue
        starts.append(m.start())
    for start, end in zip(starts, [*starts[1:], len(body)]):
        chunk = body[start:end]
        chunk = re.split(
            r"\n(?:[一二三四五六七八九十]+、|[（(][一二三四五六七八九十]+[）)]|财务数据重大变动原因|\d{1,3}\s*$)",
            chunk,
        )[0]
        entries = list(VALUE.finditer(chunk))
        label = "".join(VALUE.sub("", chunk).split()).replace("-", "").replace("—", "")
        match = SUMMARY.get(label.replace("挂牌公司", "上市公司"))
        if not match or len(entries) < 2 or match[0] in rows:
            continue
        name, unit = match
        # 金额行必须同时含本期、上期、增减幅度（年报还含第三年）。
        # 单独的横杠可能是本期缺值，不能把右边两列左移。
        if unit != "%" and (len(entries) != (4 if annual else 3) or entries[2][2] != "%"):
            continue
        if unit == "%" and (len(entries) != (3 if annual else 2) or any(m[2] != "%" for m in entries)):
            continue
        if any((v[2] == "%") != (unit == "%") for v in entries[:2]):
            continue
        rows[name] = tuple(
            dict(
                label=name,
                unit=unit,
                source_label=label,
                page=page + body[: start + m.start()].count("\f"),
                value=m[1].replace(",", ""),
            )
            for m in entries[:2]
        )
    return rows


def quarterly_summary(pages, period, sales):
    year, month = int(period[:4]), int(period[5:7])
    sections = {}
    if month not in (3, 9) or not sales:
        return sections
    for i, text in enumerate(pages[:12], 1):
        if not re.search(r"单位[：:]\s*元\b", text) or "主要财务数据" not in "".join(text.split()):
            continue
        if i < len(pages) and not re.search(r"(?m)^财务数据重大变动原因", text):
            more = pages[i]
            # 只续接同一数据表。重复的文号和页脚不属于指标行。
            if re.search(
                r"^(?:公告编号[^\n]*\n)?(?:归属于|经营活动产生|基本每股收益|加权平均|性损益|上年同期\s+本报告期比上年|项目\s+本报告期)",
                more,
            ):
                tail = re.sub(r"^公告编号[^\n]*\n", "", more)
                text = re.sub(r"\n\d{1,3}\s*$", "", text) + "\n\f\n" + tail
        text = TABLE_CHANGE.split(text, maxsplit=1)[0]
        start = list(re.finditer(r"(?m)^营业收入\s+[-\d]", text))
        for j, m in enumerate(start):
            prev = text[start[j - 1].start() : m.start()] if j else text[: m.start()]
            heading = "\n".join(prev.splitlines()[-10:])
            heading = re.split(r"(?m)^资产负债率[^\n]*\n", heading)[-1]
            compact = "".join(heading.split())
            if "母公司" in re.sub(r"资产负债率%[（(]母公司[）)]", "", compact) or any(
                unit not in ("元", "人民币元")
                for unit in re.findall(
                    r"(?:单位|币种)[：:]((?:人民币)?[万千亿]?元|[万千亿]?(?:美元|港元|欧元))", compact
                )
            ):
                continue
            spans = re.findall(r"(20\d{2})年(\d{1,2})[-－—至](\d{1,2})", compact)
            if len(spans) != 2:
                years = re.findall(r"(?:[（(])(20\d{2})", compact)
                months = re.findall(r"年(\d{1,2})[-－—至](\d{1,2})月", compact)
                if years != [str(year), str(year - 1)] or len(months) != 2 or months[0] != months[1]:
                    continue
                spans = [(y, *m) for y, m in zip(years, months)]
            first = spans[0][1]
            if spans != [(str(year), first, str(month)), (str(year - 1), first, str(month))]:
                continue
            mode = "cumulative" if first == "1" else "quarter" if first == "7" and month == 9 else None
            if not mode or mode in sections or "年化" in compact:
                continue
            body = text[m.start() : start[j + 1].start() if j + 1 < len(start) else len(text)]
            body = re.split(r"(?m)^本报告期(?:\s+上年同期)?\s*$|^财务数据重大变动原因", body)[0]
            fields = summary_rows(body, i + text[: m.start()].count("\f"))
            if "年化" in re.sub(r"(?:未|非)年化", "", "".join(text.split())):
                fields.pop("加权平均净资产收益率", None)
            sections[mode] = fields
    current = sections.get("cumulative", {}).get("营业收入")
    if not current or any(Decimal(a["value"]) != Decimal(b["value"]) for a, b in zip(current, sales)):
        return {}
    return sections


def ending_shares(pages, period):
    for i, text in enumerate(pages):
        if "普通股股本结构" not in "".join(text.split()):
            continue
        block = text + "\n" + (pages[i + 1] if i + 1 < len(pages) else "")
        start = re.search(r"(?:股份性质\s+期初\s+本期变动\s+期末\s+数量\s+比例%|"
                          r"期初\s+期末\s+股份性质\s+本期变动\s+数量\s+比例%|"
                          r"期末\s+股份性质\s+期初\s+(?:本期\s+数量\s+比例%\s+变动|"
                          r"本期变\s+数量\s+比例%\s+动))\s+数量\s+比例%", block)
        if not start or not re.search(r"单位[：:]\s*股", block[: start.start()]):
            continue
        body = block[start.end() :]
        parts = []
        for name in ("无限售股份总数", "有限售股份总数"):
            m = re.search(rf"(?:^|\s){name}\s+([\d,]+)\s+{NUMBER}%\s+(-?[\d,]+)\s+([\d,]+)\s+{NUMBER}%", body)
            if m:
                a, b, c = (int(v.replace(",", "")) for v in m.groups())
                if a + b == c:
                    parts.append((a, b, c))
        total = re.search(r"(?:^|\n)\s*总股本\s+([\d,]+)\s+-\s+(-?[\d,]+)(?:\.0+)?\s+([\d,]+)\s+-", body)
        if total and len(parts) == 2:
            counts = tuple(int(v.replace(",", "")) for v in total.groups())
            subtotals = tuple(map(sum,zip(*parts)))
            opening, closing = counts[0], counts[2]
            verified = counts==subtotals and opening+counts[1]==closing
            registrar = False
            if not verified and (opening,closing)==(subtotals[0],subtotals[2]):
                year,month,day = map(int,period.split("-"))
                note = re.search(rf"根据中国证券登记结算有限责任公司数据[,，]截至{year}年{month}月{day}日[,，]"
                                 r"公司总股本为([\d,]+)股","".join(block.split()))
                registrar = note is not None and int(note[1].replace(",",""))==closing
            if closing>0 and (verified or registrar):
                return dict(
                    label="期末普通股总股数",
                    unit="股",
                    source_label="普通股股本结构 · 总股本期末数量"+("（登记结算期末数核对）" if registrar else ""),
                    value=str(counts[2]),
                    page=i + 1 + (start.end() + total.start() >= len(text)),
                )
