"""从银行报告已核对的合并表、地区分部和分季表读取补充数据。"""

from decimal import Decimal
import re

from .bank_statement import SIGNED, UNIT, number


def parent_basis_page(pages: list[str], period: str) -> int | None:
    """仅识别报告对该期间集团归母利润及境内外会计准则的明确披露。"""
    year, month, day = map(int, period.split("-"))
    if month == 12:
        note = (f"本集团分别根据境内外会计准则计算的{year}年度归属于本行股东的净利润和截至"
                f"{year}年末归属于本行股东的净资产无差异")
    else:
        note = (f"本集团按中国会计准则和按国际财务报告会计准则编制的财务报表中，截至{year}年{month}月"
                f"{day}日止报告期归属于本行股东的净利润和报告期末归属于本行股东权益均无差异")
    compact = ["".join(text.split()) for text in pages]
    if any(re.search(r"重述|追溯调整|不可比|无法比较|口径发生变更", text) for text in compact):
        return None
    matches = [i for i, text in enumerate(compact[:40], 1) if note in text]
    return matches[0] if len(matches) == 1 else None


def ordinary_equity(pages: list[str], period: str) -> list[dict]:
    """核对归母权益、少数权益及其他权益工具的两期勾稽，只发表本期普通股权益。"""
    year, month, day = map(int, period.split("-"))
    dates = f"项目{year}年{month}月{day}日{year-1}年12月31日"
    headers = {unit + dates for unit in (UNIT, "单位：人民币百万元")}
    titles = ("未经审计合并资产负债表（续）", "合并资产负债表（续）")
    required = ("其他权益工具", "其中：优先股", "永续债", "归属于本行股东权益合计", "少数股东权益", "股东权益合计")
    matches = []
    for page, text in enumerate(pages, 1):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        titles_at = [i for i, line in enumerate(lines) if line in titles]
        if len(titles_at) != 1 or lines.count("负债") != 1 or lines.count("股东权益") != 1:
            continue
        start = lines.index("负债")
        if "".join("".join(lines[titles_at[0]+1:start]).split()) not in headers:
            continue
        values = {}
        for label in required:
            # 横杠仅在优先股、永续债明细行参与两期合计核对。
            amount = rf"(?:{SIGNED}|[–—-])" if label in required[1:3] else SIGNED
            rows = [m for line in lines[lines.index("股东权益")+1:]
                    if (m := re.fullmatch(re.escape(label) + rf"\s*({amount})\s+({amount})", line))]
            if len(rows) != 1:
                break
            values[label] = [Decimal(0) if v in ("–", "—", "-") else number(v) for v in rows[0].groups()]
        if len(values) != len(required):
            continue
        other, preferred, perpetual, parent, minority, total = (values[k] for k in required)
        if all(other[i] == preferred[i] + perpetual[i] and total[i] == parent[i] + minority[i] for i in (0, 1)):
            matches.append(dict(label="普通股股东净资产", value=str((parent[0]-other[0])*1000000), unit="元", page=page,
                                source_label="归属于本行股东权益合计扣除其他权益工具（优先股、永续债）"))
    return matches if len(matches) == 1 else []


def region_income(pages: list[str], period: str, totals: tuple) -> list[dict]:
    """地区表十列须按原次序列示，两年各地区营业收入须同时与合并表总额一致。"""
    year = int(period[:4])
    annual = period.endswith("12-31")
    date_pair = f"{year}年{'12月31日' if annual else '6月30日'}{year-1}年12月31日"
    period_pair = (f"{year}年{year-1}年" if annual else
                   f"截至{year}年6月30日止6个月期间截至{year-1}年6月30日止6个月期间")
    header = "总资产总负债非流动性资产营业收入税前利润"
    note_period = f"{year}年12月31日止年度" if annual else f"截至{year}年6月30日止6个月期间"
    note = "财务报表附注" + note_period + UNIT + "1.集团简介"
    notes = [p for p, t in enumerate(pages, 1) if note in "".join(t.split())]
    if len(notes) != 1:
        return []
    matches = []
    for page, text in enumerate(pages, 1):
        if page < notes[0] or "地区分部（续）" not in text or "经营分部" not in text:
            continue
        # 这里仅处理继承附注单位的版式。出现新的币种或金额单位声明时不套用百万元。
        if re.search(r"单位|币种|列报货币|人民币|美元|港元|万元|亿元", text):
            continue
        lines = [s.strip() for s in text.splitlines() if s.strip()]
        heads = [i for i, s in enumerate(lines) if "".join(s.split()) == header]
        starts = [i for i, s in enumerate(lines) if s.startswith("总行 ")]
        ends = [i for i, s in enumerate(lines) if s.startswith("合计 ")]
        if len(heads) != 1 or len(starts) != 1 or len(ends) != 1 or not heads[0] < starts[0] < ends[0]:
            continue
        dates = "".join("".join(lines[heads[0]+1:starts[0]]).split()).removeprefix("地区信息")
        if dates != date_pair * 3 + period_pair * 2:
            continue
        rows = {}
        for line in lines[starts[0]:ends[0]+1]:
            cells = line.split()
            if len(cells) != 11 or cells[0] in rows or not all(re.fullmatch(SIGNED, v) for v in cells[1:]):
                break
            rows[cells[0]] = (number(cells[7]), number(cells[8]))
        if rows.pop("合计", None) != totals or not all(sum(v[i] for v in rows.values()) == totals[i] for i in (0, 1)):
            continue
        matches.append([dict(dimension="region", name=k, amount=str(v[0]*1000000), source_amount=str(v[0]),
                             page=page) for k, v in rows.items()])
    return matches[0] if len(matches) == 1 else []


def annual_quarters(pages: list[str], year: int, fields: list[dict]) -> list[dict]:
    """逐指标核对年报的四个季度合计与同一版本的全年合并金额。"""
    labels = {"归属于本行股东的净利润": ("归母净利润", "parent"),
              "扣除非经常性损益后归属于本行股东的净利润": ("扣非归母净利润", "adjusted"),
              "经营活动产生的现金流量净额": ("经营活动现金流量净额", "cash")}
    totals = {v["label"]: Decimal(v["value"]) for v in fields if v["unit"] == "元"}
    heading = "".join(f"{year}年第{q}季度" for q in "一二三四")
    matches = []
    for page, text in enumerate(pages, 1):
        before, marker, body = text.partition("按季度披露的经营业绩指标")
        if not marker or not "".join(before.split()).endswith("（人民币百万元）" + heading):
            continue
        block = re.split(r"\n注[：:]", body, maxsplit=1)[0]
        items = []
        for label, (name, key) in labels.items():
            rows = re.findall(rf"(?m)^{label}\s+({SIGNED})\s+({SIGNED})\s+({SIGNED})\s+({SIGNED})[ \t]*$", block)
            if len(rows) != 1:
                continue
            values = [number(v)*1000000 for v in rows[0]]
            if sum(values) == totals.get(name):
                items.extend(dict(key=key, label=name, source_label=label, page=page, quarter=i, value=str(v),
                                  proof=f"{year}年报 p.{page} {label}（第{i}季度）")
                             for i, v in enumerate(values, 1))
        matches.append(items)
    return matches[0] if len(matches) == 1 else []
