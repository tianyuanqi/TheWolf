"""从北交所定期报告本身逐项核对普通股权益及年报的分季表。"""

from decimal import Decimal
import re

from .bse_tables import NUMBER, STATEMENT


def ordinary_equity(pages, period):
    year, month, last = map(int, period.split("-"))
    header = f"{year}年{month}月{last}日{year-1}年12月31日"
    components = ("股本", "资本公积", "减：库存股", "其他综合收益", "专项储备", "盈余公积", "未分配利润")
    parent, minority, total = "归属于母公司所有者权益合计", "少数股东权益", "所有者权益（或股东权益）合计"
    other = ("其他权益工具", "其中：优先股", "永续债", "一般风险准备")
    rows, found = {}, []
    section = dated = yuan = equity = False
    for page, block in enumerate(pages, 1):
        for line in block.splitlines():
            compact = "".join(line.split())
            heading = STATEMENT.fullmatch(compact)
            if heading:
                section = (heading[1], heading[2]) == ("合并", "资产负债表")
                dated = yuan = equity = False
                rows = {}
            if not section:
                continue
            if compact.startswith(("单位", "币种", "金额单位")):
                yuan = compact in ("单位：元", "单位：人民币元")
            if compact.startswith("项目"):
                dated = compact.removeprefix("项目").removeprefix("附注") == header
            if compact == "所有者权益（或股东权益）：":
                equity = dated and yuan
            if not (equity and dated and yuan):
                continue
            if compact in other:
                rows[compact] = None
                continue
            pair = re.fullmatch(rf"(.+?)\s+({NUMBER})\s+({NUMBER})", line.strip())
            if not pair:
                continue
            label = "".join(pair[1].split())
            if label in (*components, *other, parent, minority, total):
                if label in rows:
                    return None
                rows[label] = tuple(Decimal(v.replace(",", "")) for v in pair.groups()[1:])
            if label != total or not set((*components, *other, parent, minority, total)) <= rows.keys():
                continue
            if any(rows[k] is not None for k in other):
                continue
            if all(
                sum((-1 if k == "减：库存股" else 1) * rows[k][i] for k in components) == rows[parent][i]
                and rows[parent][i] + rows[minority][i] == rows[total][i]
                for i in (0, 1)
            ):
                found.append(
                    dict(
                        label="普通股股东净资产",
                        unit="元",
                        value=str(rows[parent][0]),
                        page=page,
                        source_label="合并归母权益，两期普通股权益组成与少数股东权益逐项核平",
                    )
                )
    return found[0] if len(found) == 1 else None


def annual_quarters(pages, period, cells, verified_headers=None):
    if not period.endswith("12-31"):
        return []
    labels = (("营业收入", "营业收入", "sales"), ("归属于上市公司股东的净利润", "归母净利润", "parent"))
    matches = []
    for page, block in enumerate(pages, 1):
        if page not in (verified_headers or ()):
            continue
        section = re.search(
            period[:4] + r"\s*年分季度主要财务数据\s*\n单位[：:]\s*元\s*\n(.+?)"
            r"\n季度数据与已披露定期报告数据差异说明[：:]\s*□适用\s*√不适用",
            block,
            re.S,
        )
        if not section:
            continue
        head, start, rest = section[1].partition("营业收入")
        if (
            not start
            or any(head.count("第" + q + "季度") != 1 for q in "一二三四")
            or not all(span in "".join(head.split()) for span in ("1-3月", "4-6月", "7-9月", "10-12月"))
        ):
            continue
        data = []
        for printed, label, key in labels:
            pattern = r"\s*".join(map(re.escape, printed)) + (rf"\s+({NUMBER})" * 4) + r"(?=\n|$)"
            lines = list(re.finditer(r"(?:^|\n)" + pattern, start + rest))
            if label not in cells or len(lines) != 1:
                continue
            amounts = [Decimal(s.replace(",", "")) for s in lines[0].groups()]
            if sum(amounts) == Decimal(cells[label][0]["value"]):
                data.extend(
                    dict(key=key, quarter=n, value=str(value), proof=f"{period} p.{page} {printed} 第{n}季度")
                    for n, value in enumerate(amounts, 1)
                )
        matches.append(data)
    return matches[0] if len(matches) == 1 else []
