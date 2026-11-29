"""将定期报告的发行人、报告期和全文身份绑定到封面及发行人证券信息栏。"""

import re
from unicodedata import normalize

from .sources import invalid

PERIODS = {
    "年度": ("annual", "12-31"), "半年度": ("interim", "06-30"), "中期": ("interim", "06-30"),
    "第一季度": ("q1", "03-31"), "第三季度": ("q3", "09-30"),
    "一季度": ("q1", "03-31"), "三季度": ("q3", "09-30"),
}
TITLE = re.compile(r"(20[0-9]{2})年?(半年度|中期|年度|第?[一三]季度)报告")
FORM = str.maketrans("證券碼報號簡稱銀", "证券码报号简称银")
CODE = re.compile(r"(?:证券|股票|公司|A股)代码[:：]?([0-9]{6})(?![0-9])")
SECURITY_LINE = re.compile(r"^(?:[AB]股|证券(?:代码|简称)|公司(?:代码|简称)|股票(?:代码|简称))")
PROFILE = re.compile(r"股票种类|(?:股票)?上市(?:证券)?交易所|变更前(?:的)?股票简称|股票简称|股票代码")
EXCHANGE = {"SH": "上海证券交易所", "SZ": "深圳证券交易所", "BJ": "北京证券交易所"}


def profile_rows(lines, market):
    for i, line in enumerate(lines):
        axis = line.split()
        if axis[:1] == ["股票种类"] and "A股" in axis[1:] and len(set(axis)) == len(axis):
            labels = {}
            for other in lines[i+1:i+4]:
                fields = other.split()
                if len(fields) != len(axis):
                    break
                labels[fields[0]] = fields[axis.index("A股")]
            exchange = labels.get("股票上市交易所")
            short_exchange = {"SH": "上交所", "SZ": "深交所", "BJ": "北交所"}
            if (exchange in (EXCHANGE.get(market), short_exchange.get(market)) and exchange
                    and labels.get("股票简称") and re.fullmatch(r"\d{6}", labels.get("股票代码", ""))):
                yield labels["股票简称"], labels["股票代码"]
            elif {"股票上市交易所", "股票简称", "股票代码"} == labels.keys():
                raise invalid("公司股票简况中 A 股的交易所或代码不符")
        columns = PROFILE.findall("".join(line.split()))
        if ("股票种类" not in columns or "股票代码" not in columns or "股票简称" not in columns
                or len(columns) != len(set(columns)) or not any("交易所" in s for s in columns)):
            continue
        for row in lines[i+1:i+5]:
            cells = re.split(r"\s+", row.strip())
            if len(cells) != len(columns):
                break
            data = dict(zip(columns, cells))
            exchange = next(data[k] for k in columns if "交易所" in k)
            if data["股票种类"] in ("A股", "人民币普通股", "普通A股") and exchange == EXCHANGE.get(market):
                yield data["股票简称"], data["股票代码"]


def paired_securities(line):
    pair = re.fullmatch(r"(?:股票|证券)简称:?(.+?)(?:股票|证券)代码:?(.+)", line)
    if not pair or not re.search(r"[,、;]", pair[1]):
        return None
    names, codes = (re.split(r"[,、;]", value) for value in pair.groups())
    qualified = [re.fullmatch(r"([^()]+)\(([AH])股\)", s) for s in names]
    if (len(qualified)==2 and all(qualified) and {m[2] for m in qualified}=={"A","H"}
            and len(codes)>=2 and len(set(codes))==len(codes)):
        apos = 0 if qualified[0][2]=="A" else -1
        mainland = codes[apos]
        if re.fullmatch(r"\d{6}",mainland) and all(re.fullmatch(r"\d{5}",n) for n in codes if n!=mainland):
            return [(qualified[apos][1],mainland)]
    if len(names)==len(codes)==2 and all(re.fullmatch(r"\d{6}",n) for n in codes):
        b = [i for i,s in enumerate(names) if s.endswith("B") and codes[i].startswith(("200","900"))]
        if len(b)==1:
            a = 1-b[0]
            if not names[a].endswith(("B","H")) and not codes[a].startswith(("200","900")):
                return [(names[a], codes[a])]
    return []


def verify_filing_pages(pages: list[str], filing: dict, issuer: str | None, *, local=False, code=None) -> None:
    sid, period = filing["stock_id"], filing["period_end"]
    # 长年报的目录、风险提示可占十余页，只从目录之后有实际字段的公司信息页扩展身份区。
    identity_pages = [*pages[:12], *(p for p in pages[12:32] if
                      ("股票种类" in p and "股票代码" in p) or
                      (re.search(r"(?m)^\s*(?:股票|证券)简称\s*[:：]?\s*\S", p) and
                       re.search(r"(?:股票|证券)代码\s*[:：]?\s*\d{6}", p)))]
    lines = [normalize("NFKC", line).translate(FORM).strip() for p in identity_pages for line in p.splitlines()]
    covers = [normalize("NFKC", p).translate(FORM) for p in pages[:3]]
    cover = "".join("".join(covers).split())[:1500]
    numerals = str.maketrans("〇○零一二三四五六七八九", "000123456789")
    cover = re.sub(r"二[〇○零][〇○零一二三四五六七八九]{2}(?=年)", lambda m: m[0].translate(numerals), cover)
    title = TITLE.search(cover)
    if sid.endswith(".BJ") and code:
        # 北交所年报、中报的封面将年份印在独立的报告名称下方。
        first = [clean for line in covers[0].splitlines()
                 if (clean := "".join(line.replace("\ufffc", "").split())) and clean != "(如有)"]
        reversed_title = [(name[:-2], first[i+1]) for i, name in enumerate(first[:-1])
                          if name in ("年度报告", "半年度报告") and re.fullmatch("20[0-9]{2}", first[i+1])]
        if reversed_title:
            label, year = reversed_title[0]
            if (len(reversed_title) != 1 or "摘要" in covers[0] or "英文" in covers[0]
                    or year != period[:4] or PERIODS[label][0] != filing["kind"]):
                raise invalid("报告封面的年份与公告期间不一致")
            title = TITLE.fullmatch(year + "年" + label + "报告")
    # 已有本地单页来源直接在首行列出市场身份、期末及披露日；有正式标题时仍须核对全文。
    if local and issuer and not title and lines:
        if lines[0] == f"{issuer} {sid} 期末 {period} 披露 {filing['published_at']}":
            return
    if (not title or (title[1], PERIODS[title[2]][0]) != (period[:4], filing["kind"])
            or re.match(r"[(（]?(?:摘要|英文)", title.string[title.end():])):
        raise invalid("报告封面不能确认为该报告期的中文全文")
    issuer = "".join(normalize("NFKC", issuer or "").translate(FORM).split())
    bound = set(profile_rows(lines, sid[-2:]))
    codes, names = set(), set()
    for line in lines:
        compact = "".join(line.split())
        if not SECURITY_LINE.match(compact):
            continue
        pairs = paired_securities(compact)
        if pairs is not None:
            if not pairs:
                raise invalid("证券简况中的股别、简称与代码无法逐列对应")
            bound.update(pairs)
            continue
        for share_class in re.split(r"(?=[ABH]股(?!票))", compact):
            if share_class.startswith(("B股", "H股")):
                continue
            codes.update(CODE.findall(share_class))
            name = re.search(r"(?:证券|股票|公司)简称[:：]?([^，,;；、。()]+?)(?=公告编号|(?:证券|股票|公司)代码|[，,;；、。()]|$)", share_class)
            if name:
                names.add(name[1])
    if bound:
        if bound != {(issuer, code or sid[:6])}:
            raise invalid("公司股票简况中的 A 股身份不一致")
        codes.add(code or sid[:6])
        names.add(issuer)
    on_cover = False
    for page in covers:
        for line in page.splitlines()[:9]:
            heading = "".join(line.split())
            prefix = TITLE.split(heading, maxsplit=1)[0]
            if (issuer and issuer in prefix and len(prefix) <= 60
                    and (prefix == issuer or re.fullmatch(r"[\w＊*]+(?:股份有限公司|有限公司|银行|集团)", prefix))):
                on_cover = True
    if codes != {code or sid[:6]} or not (on_cover or issuer and issuer in names):
        raise invalid("报告封面或发行人证券信息栏的公司、证券代码与所选股票不一致")
