"""深交所公告检索、报告原件，以及证券历史行情的归档表和现行表。"""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from pmi.market_data.storage.database import canonical
from .sources import SHANGHAI, day, decode, exchange_sessions, invalid, price_start
from .sse_reports import INDEX_LIMIT, RejectedPage, SseReports, filings_for_title

HOST = "www.szse.cn"
PDF_HOST = "disc.static.szse.cn"
ANNOUNCEMENTS = "https://" + HOST + "/api/disc/announcement/annList"
HISTORY = "https://" + HOST + "/api/report/ShowReport/data"
# 深交所归档表元数据 txtHistoryMaxDate，含切换日。
ARCHIVE_END = date(2025, 10, 31)


def announcement_pdf_url(path):
    if not isinstance(path, str) or not re.fullmatch(
            r"/+(?:download/)?disc/(?:disk\d+/)?finalpage/\d{4}-\d\d-\d\d/[\w-]+\.(?i:pdf)", path):
        raise invalid("深交所报告原件地址无法核对")
    return "https://" + PDF_HOST + "/" + path.lstrip("/")


class SzseReports(SseReports):
    page_size = 100

    @staticmethod
    def index_url(sid, begin, end, page):
        # 片段标识同一 POST 地址下的股票、日期和页码，仅用于关联原始响应。
        return ANNOUNCEMENTS + "#" + urlencode(dict(stock=sid[:6], begin=begin, end=end, page=page))

    def fetch_index(self, kind, locator):
        fields = parse_qs(urlsplit(locator).fragment)
        body = dict(stock=[self.sid[:6]], seDate=[fields["begin"][0], fields["end"][0]],
                    channelCode=["listedNotice_disc"], pageSize=self.page_size, pageNum=int(fields["page"][0]))
        return self.inputs.fetch(kind, ANNOUNCEMENTS, INDEX_LIMIT, json_body=body)

    def _window(self, kind, begin, end, cached_pages=None, *, depth=0):
        """总数可读但列表被截短时按不重叠日期拆段，合计回到原总数才使用。"""
        locator = self.index_url(self.sid, begin, end, 1)
        saved_total = self.inputs.split_total(locator) if cached_pages is None else None
        total = None if self.review_periods and end >= min(self.review_periods) else saved_total
        if total is None:
            try:
                reports = super()._window(kind, begin, end, cached_pages, allow_empty=depth > 0)
                if saved_total is not None and cached_pages is None:
                    self.inputs.remember_split(kind, locator, None)
                return reports
            except RejectedPage as exc:
                counts = exc.details
                if (counts["reason"] != "深交所公告总数和本页行数无法核对" or depth >= 5 or begin >= end
                        or not counts["valid_total"] or counts["received"] is None
                        or counts["previous_total"] not in (None, counts["declared"])
                        or not 0 <= counts["received"] < counts["expected"]):
                    raise
                total = counts["declared"]
                self.inputs.remember_split(kind, locator, total)
        first, last = day(begin), day(end)
        middle = first + (last - first) // 2
        intervals = [(begin, str(middle)), (str(middle + timedelta(days=1)), end)]
        reports = []
        for left, right in intervals:
            reports.extend(self._window(kind, left, right, depth=depth+1))
        if sum(self.window_counts[pair] for pair in intervals) != total:
            for left, right in intervals:
                self.inputs.recheck(kind, self.index_url(self.sid, left, right, 1))
            self.inputs.remember_split(kind, locator, None)
            raise invalid(f"深交所 {begin} 至 {end} 拆段公告合计与原声明总数 {total} 不符")
        self.window_counts[begin, end] = total
        return reports

    @classmethod
    def index_page(cls, raw, page):
        data = decode(raw)
        if any(key in data and (type(data[key]) is not int or data[key] != expected)
               for key, expected in (("pageNum", page), ("pageSize", cls.page_size))):
            raise invalid("深交所返回页号或页长与查询不符")
        rows, total = data.get("data"), data.get("announceCount")
        remaining = total - (page - 1) * cls.page_size if type(total) is int else -1
        if (not isinstance(rows, list) or remaining < 0 or page > 1 and remaining == 0
                or len(rows) != min(remaining, cls.page_size)):
            raise invalid("深交所公告总数和本页行数无法核对")
        return total, rows

    def entries(self, kind, row, begin, end):
        codes, names = row.get("secCode"), row.get("secName")
        if (not isinstance(codes, list) or not isinstance(names, list) or len(codes) != len(names)
                or codes.count(self.sid[:6]) != 1):
            raise invalid("深交所公告证券代码与本次查询不符")
        issuer = names[codes.index(self.sid[:6])]
        stamp, title = row.get("publishTime"), row.get("title")
        if (not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d(?: \d\d:\d\d:\d\d)?", stamp)
                or not isinstance(issuer, str) or not issuer.strip() or not isinstance(title, str) or not title.strip()):
            raise invalid("深交所公告缺少发行人、标题或披露日期")
        public = day(stamp[:10]).isoformat()
        if not begin <= public <= end:
            raise invalid("深交所披露日超出本次公告窗口")

        def original():
            return announcement_pdf_url(row.get("attachPath"))

        filings = filings_for_title(self.sid, public, issuer, title, original)
        clicked = self.inputs.plan.get("first_click_at")
        if clicked and len(stamp) > 10 and stamp[11:] != "00:00:00":
            published = datetime.fromisoformat(stamp).replace(tzinfo=SHANGHAI)
            if published > datetime.fromisoformat(clicked):
                filings = []
            for filing in filings:
                filing["published_time"] = published.isoformat()
        return filings, (row.get("annId"), title, stamp)


def price_windows(first, last):
    sessions = exchange_sessions("SZ", first, last)
    if sessions is None:
        raise invalid("该日期尚缺深交所交易日历")
    days = [day(s) for s in sessions]
    i = 0
    while i < len(days):
        begin = end = days[i]
        i += 1
        catalog = "1815_stock" if begin <= ARCHIVE_END else "1815_stock_snapshot"
        if begin > ARCHIVE_END:
            while i < len(days) and days[i] <= begin + timedelta(days=4):
                end = days[i]
                i += 1
        yield catalog, begin, end


def price_rows(raw, sid, catalog, begin, end):
    data = json.loads(raw)
    if not isinstance(data, list):
        raise invalid("深交所历史行情未返回报表")
    tables = [t for t in data if isinstance(t, dict) and t.get("metadata", {}).get("tabkey") == "tab1"]
    if len(tables) != 1:
        raise invalid("深交所历史行情缺少唯一的股票行情表")
    table = tables[0]
    meta, rows = table["metadata"], table.get("data")
    if (table.get("error") or meta.get("catalogid") != catalog or not isinstance(rows, list)
            or meta.get("recordcount") != len(rows) or meta.get("pageno") != 1
            or meta.get("pagecount") not in ((1,) if rows else (0, 1))):
        raise invalid("深交所历史行情的资料表或返回条数无法核对")
    headers = {"jyrq": "交易日期", "zqdm": "证券代码", "ks": "开盘", "zg": "最高", "zd": "最低", "ss": "今收",
               "cjgs": "成交量(万股)", "cjje": "成交金额(万元)"}
    cols = meta.get("cols", {})
    if any(re.sub(r"\s|<br\s*/?>", "", str(cols.get(k, ""))).replace("（", "(").replace("）", ")") != label
           for k, label in headers.items()):
        raise invalid("深交所历史行情的列名或量额单位与登记不符")
    cond = {v["name"]: v.get("defaultValue") for v in meta["conditions"]}
    if (cond.get("txtDMorJC") != sid[:6] or cond.get("txtBeginDate") != str(begin)
            or catalog == "1815_stock_snapshot" and cond.get("txtEndDate") != str(end)):
        raise invalid("深交所历史行情返回了其他股票或日期的查询结果")
    result = []
    for row in rows:
        stamp = day(row["jyrq"])
        if row.get("zqdm") != sid[:6] or not begin <= stamp <= end:
            raise invalid("深交所历史行情个股或交易日不符")
        try:
            values = [Decimal(str(row[key]).replace(",", "")) for key in ("ks", "zg", "zd", "ss", "cjgs", "cjje")]
        except (InvalidOperation, KeyError):
            raise invalid("深交所历史行情缺少开高低收或成交量额") from None
        if not all(v.is_finite() for v in values):
            raise invalid("深交所返回无效的行情数值")
        values[4:] = [v * 10000 for v in values[4:]]  # 万股、万元转换为股、元，保留来源精度。
        fields = ("open", "high", "low", "close", "volume", "amount")
        result.append({"date": stamp.isoformat(), **{key: format(v, "f") for key, v in zip(fields, values)}})
    return result


def read_szse_prices(inputs, sid, last, material):
    first = price_start(last)
    start = max(first, day(material.spec["listed_on"])) if material.spec.get("listed_on") else first
    if start > last:
        raise invalid("截至所选收盘日该股尚未上市交易")
    rows = []
    for catalog, begin, end in price_windows(start, last):
        params = dict(SHOWTYPE="JSON", CATALOGID=catalog, TABKEY="tab1", txtDMorJC=sid[:6], txtBeginDate=str(begin))
        if catalog == "1815_stock_snapshot":
            params["txtEndDate"] = str(end)
        url = HISTORY + "?" + urlencode(params)
        refs = inputs.stored(url)
        if refs is None and inputs.plan.get("structured"):
            refs = inputs.historical(url, end.isoformat())
        if refs is not None and (len(refs) != 1 or refs[0]["url"] != url):
            raise invalid("已存深交所行情原件与查询窗口不符")
        raw = inputs.originals.get(refs[0]["object_id"], limit=INDEX_LIMIT) if refs else inputs.fetch("prices", url, INDEX_LIMIT)
        batch = price_rows(raw, sid, catalog, begin, end)
        if refs is None:
            sessions = exchange_sessions("SZ", begin, end)
            complete = sorted(row["date"] for row in batch) == sessions
            refs = inputs.save("prices", url, [(url, raw)], "application/json", reusable=complete and end < last)
        material.retained.add(refs[0]["object_id"])
        rows.extend(batch)
    rows.sort(key=lambda r: r["date"])
    inputs.source.check_price_dates(sid, first, last, [r["date"] for r in rows], material.spec)
    material.spec["source_url"] = "https://www.szse.cn/market/trend/index.html?code=" + sid[:6]
    return canonical(dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", volume_unit="股",
                          amount_unit="元", coverage_start=str(first), coverage_end=str(last), rows=rows))
