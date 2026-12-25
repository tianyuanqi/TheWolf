"""交易所披露索引。股票财报只留链接，ETF 按需核对定期报告和折算原文。"""

import json
import re
from datetime import date
from io import BytesIO
from urllib.parse import urlencode, urljoin, urlsplit

import pdfplumber

from pmi.store.facts import EtfDaily, EtfReport, FactKey, StockFinance

from .core import Point, Request
from .etf_reports import extract_report
from .exchange import REFERERS, SH
from .fields import Invalid, ShortPage, check, day, decode, missing, number, publication, records, symbol, text, window

SZ_ANN = "https://www.szse.cn/api/disc/announcement/annList"
SH_ANN = "COMMON_PL_JJXX_JJGG_L"
SZ_PAGE_SIZE = 50
MAX_SPLIT_DEPTH = 5


def _official(market, value, etf):
    value = text(value, "披露链接")
    check(".." not in value and "\\" not in value, "交易所披露路径异常")
    if market == "SH":
        url = urlsplit(urljoin(REFERERS["SH"], value))
        folder = "fund" if etf else "listedinfo"
        allowed = url.netloc in ("www.sse.com.cn", "static.sse.com.cn") and re.fullmatch(
            rf"/disclosure/{folder}/announcement/[\w./-]+\.pdf", url.path, re.I)
    else:
        url = urlsplit(urljoin("https://disc.static.szse.cn/", value))
        allowed = url.netloc == "disc.static.szse.cn" and re.fullmatch(
            r"/(?:download/)?disc/(?:disk\d+/)?finalpage/\d{4}-\d\d-\d\d/[\w-]+\.pdf", url.path, re.I)
    check(allowed and url.scheme in ("https", "http") and not url.query and not url.fragment, "非交易所正式披露链接")
    return url._replace(scheme="https").geturl()


_REPORT = re.compile(r"(20\d\d)年(?:年度|度|第?([一二三四1234])季度|半年度|中期)报告")


def is_report(title: str) -> bool:
    """定期报告正本才可作为财报链接或进入 PDF 解析。其他公告仍保留在索引。"""
    title = re.sub(r"\s", "", title)
    return bool(_REPORT.search(title)) and not any(
        word in title for word in ("提示", "更正", "补充", "说明", "公告", "摘要", "英文版"))


def _period(title, published):
    match = _REPORT.search(re.sub(r"\s", "", title))
    if not match:
        return published
    q = match[2]
    if q:
        quarter = "一二三四".index(q) + 1 if q in "一二三四" else int(q)
        month = quarter * 3
    else:
        month = 6 if "半年度" in match[0] or "中期" in match[0] else 12
    period = date(int(match[1]), month, 30 if month in (6, 9) else 31)
    check(period <= published, "报告期晚于披露日")
    return period


def notices(sid: str, first: date, last: date, *, etf: bool, page=1, depth=0,
            expected_total: int | None = None, parent_total: int | None = None) -> Request:
    """解析指定页公告，区分报告期、披露时点和正式链接。"""
    code, market = symbol(sid)
    params = dict(window(first, last), page=page, kind="etf" if etf else "stock")
    size = 100 if market == "SH" else SZ_PAGE_SIZE
    check(page > 0, "公告页次无效")
    body = None
    if market == "SH":
        paging = {"isPagination": "true", "pageHelp.pageNo": page, "pageHelp.pageSize": size,
                  "pageHelp.beginPage": page, "pageHelp.endPage": page, "pageHelp.cacheSize": 1}
        if etf:
            url = SH + urlencode(dict(paging, sqlId=SH_ANN, SECURITY_CODE=code, START_DATE=first,
                                      END_DATE=last, type="inParams", TITLE="", ORG_BULLETIN_TYPE="", OTHER_TYPE=""))
        else:
            url = "https://query.sse.com.cn/security/stock/queryCompanyBulletin.do?" + urlencode(dict(
                paging, productId=code, securityType="0101,120100,020100,020200,120200", keyWord="",
                beginDate=first, endDate=last, reportType="ALL", reportType2="ALL", jsonCallBack="wolfStockReports"))
    else:
        url = SZ_ANN
        params["page_size"] = size
        body = json.dumps(dict(stock=[code], channelCode=["etfNotice_disc" if etf else "listedNotice_disc"],
                               seDate=[first.isoformat(), last.isoformat()], pageNum=page, pageSize=size)).encode()

    def content(raw):
        raw = raw.strip()
        if market == "SH" and raw.startswith(b"wolfStockReports("):
            check(raw.rstrip(b";").endswith(b")"), "上交所公告响应截断")
            raw = raw.rstrip(b";")[len(b"wolfStockReports("):-1]
        return decode(raw)

    def pagination(raw):
        doc = content(raw)
        count = int(doc["pageHelp"]["total"] if market == "SH" else doc["announceCount"])
        return (count + size - 1) // size, count if market == "SZ" else None

    def parse(raw, at):
        doc = content(raw)
        if market == "SH":
            check(not doc.get("actionErrors") and (not etf or doc.get("sqlId") == SH_ANN), "上交所公告报表不符")
            meta, rows = doc["pageHelp"], records(doc.get("result"))
            total = int(meta["total"])
            check(int(meta["pageNo"]) == page and int(meta["pageSize"]) == size, "上交所公告页次不符")
        else:
            total, rows = doc.get("announceCount"), records(doc.get("data"))
            check(type(total) is int and total >= 0, "深交所公告总数无效")
            check(all(type(doc.get(k, v)) is int and doc.get(k, v) == v
                      for k, v in (("pageNum", page), ("pageSize", size))), "深交所公告页次不符")
            check((expected_total is None or total == expected_total)
                  and (parent_total is None or total <= parent_total), "深交所公告分页或拆段总数不符")
        remaining = total - (page - 1) * size
        check(remaining >= 0 and (page == 1 or remaining > 0), "交易所公告页次超出总数")
        expected = min(size, remaining)
        if market == "SZ" and len(rows) < expected and first < last and depth < MAX_SPLIT_DEPTH:
            raise ShortPage(total)
        check(len(rows) == expected, "交易所公告分页不完整")
        for row in rows:
            if market == "SH":
                check(row.get("SECURITY_CODE") == code, "公告证券代码不符")
                stamp, title, path = row["SSEDATE"], row["TITLE"], row["URL"]
            else:
                check(isinstance(row.get("secCode"), list) and row["secCode"].count(code) == 1, "公告证券代码不符")
                stamp, title, path = row["publishTime"], row["title"], row["attachPath"]
            on = day(stamp, "公告日期")
            check(first <= on <= min(at.date(), last), "公告披露日期超出范围")
            public = publication(stamp, at)
            link = _official(market, path, etf)
            title = text(title, "公告标题")
            period = _period(title, on)
            if etf:
                yield Point(FactKey(market, period, code, "notice", link, "title"),
                            EtfReport(text_value=title, disclosure_url=link), public)
            else:
                yield Point(FactKey(market, period, code, "notice", link),
                            StockFinance(text_value=title, disclosure_url=link), public)

    return Request(market.lower() + ".notices", sid, url, params, parse, body, "application/json",
                   REFERERS[market], pagination=pagination, empty_is_complete=True)


def report(sid: str, period: date, published: date, url: str) -> Request:
    """从 ETF 正式报告解析持仓、资产、行业与持有人并保留页码。"""
    code, market = symbol(sid)
    link = _official(market, url, True)

    def parse(raw, at):
        check(raw.startswith(b"%PDF-") and period <= published <= at.date(), "基金报告格式或日期不符")
        try:
            rows = extract_report(raw, sid, period.isoformat(), published.isoformat(), link)
        except ValueError:
            raise Invalid("基金报告交易代码、封面报告期或表格无法核对") from None

        def point(kind, item, metric, value, unit, source):
            fact = (EtfReport(value=number(value, metric, signed=True), unit=unit, disclosure_url=source)
                    if unit else EtfReport(text_value=str(value), disclosure_url=source))
            return Point(FactKey(market, period, code, kind, item, metric), fact, published)

        for row in rows:
            fields, source = row["data"], row["source"]
            if row["kind"] == "portfolio":
                for kind in ("positions", "assets", "industries"):
                    for entry in fields[kind]:
                        item = entry["name"] if kind != "positions" else f"{entry['group']}/{entry['code']}"
                        for metric, unit in (("amount", "元"), ("weight", "%"), ("rank", "名"), ("name", None)):
                            if not missing(entry.get(metric)):
                                yield point(kind, item, metric, entry[metric], unit, source)
                for flag in ("rank_verified", "no_stocks"):
                    yield point("portfolio", flag, "status", fields[flag], None, source)
            elif row["kind"] == "holders":
                for metric, value in fields.items():
                    if metric not in ("page", "scope") and not missing(value):
                        unit = "份" if metric.endswith("_shares") else "%"
                        yield point("holders", fields["scope"], metric, value, unit, source)
            elif row["kind"] == "profile":
                for field, value in fields.items():
                    yield point("profile", field, "text", value, None, source)

    return Request(market.lower() + ".etf.report", sid, link,
                   {"period": period.isoformat(), "date": published.isoformat(), "url": link}, parse)


def conversion(sid: str, published: date, url: str) -> Request:
    """仅采用原文中代码、折算日和倍率均明确的记录。"""
    code, market = symbol(sid)
    link = _official(market, url, True)

    def parse(raw, at):
        check(raw.startswith(b"%PDF-") and published <= at.date(), "折算原文格式或披露日不符")
        with pdfplumber.open(BytesIO(raw)) as pdf:
            content = re.sub(r"\s+", "", "\n".join(p.extract_text() or "" for p in pdf.pages))
        codes = set(re.findall(r"(?:基金|交易|场内|证券)(?:主)?代码[：:]?(\d{6})(?!\d)", content))
        check(codes == {code}, "折算原文未唯一核实交易代码")
        dates = set(re.findall(r"折算(?:基准日|生效日|日)(?:为|是|[：:])?(\d{4})年(\d{1,2})月(\d{1,2})日", content))
        ratios = set(re.findall(r"折算(?:比例|比率|系数)(?:为|是|[：:])?(\d+(?:\.\d+)?)(?![\d.%％:：])", content))
        check(len(dates) == len(ratios) == 1, "折算生效日或倍率缺失、冲突，保留缺口")
        effective = date(*map(int, dates.pop()))
        ratio = number(ratios.pop(), "折算倍率", positive=True)
        yield Point(FactKey(market, effective, code, "conversion"), EtfDaily(conversion_ratio=ratio), published)
        yield Point(FactKey(market, effective, code, "conversion", "ratio", "evidence"),
                    EtfReport(value=ratio, unit="倍", disclosure_url=link), published)

    return Request(market.lower() + ".etf.conversion", sid, link, {"date": published.isoformat(), "url": link}, parse)
