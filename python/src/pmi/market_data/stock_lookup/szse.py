"""深交所公告检索、报告原件和官网个股日 K。"""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from pmi.market_data.storage.database import canonical
from .sources import SHANGHAI, StockError, day, decode, invalid, price_start
from .sse_reports import INDEX_LIMIT, RejectedPage, SseReports, filings_for_title

HOST = "www.szse.cn"
PDF_HOST = "disc.static.szse.cn"
ANNOUNCEMENTS = "https://" + HOST + "/api/disc/announcement/annList"
DAY_K = "https://" + HOST + "/api/market/ssjjhq/getHistoryData"
DAY_K_BASIS = "szse_day_k"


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


def price_url(sid):
    return DAY_K + "?" + urlencode(dict(cycleType=32, marketId=1, code=sid[:6]))


def price_rows(raw, sid, first, last):
    payload = decode(raw, parse_float=Decimal).get("data")
    if not isinstance(payload, dict) or payload.get("code") != sid[:6] or not isinstance(payload.get("picupdata"), list):
        raise invalid("深交所日 K 返回的证券或数据结构不符")
    rows = []
    previous = None
    for bar in payload["picupdata"]:
        if not isinstance(bar, list) or len(bar) != 9:
            raise invalid("深交所日 K 的字段数不符")
        stamp = day(bar[0])
        if previous is not None and stamp <= previous:
            raise invalid("深交所日 K 日期重复或倒序")
        previous = stamp
        if not first <= stamp <= last:
            continue
        if (any(not isinstance(value, str) for value in bar[1:5])
                or type(bar[7]) is not int or type(bar[8]) not in (int, Decimal)):
            raise invalid("深交所日 K 缺少价格或成交量额")
        try:
            opened, closed, low, high = map(Decimal, bar[1:5])
            amount = Decimal(bar[8])
        except InvalidOperation as exc:
            raise invalid("深交所日 K 价格格式不符") from exc
        if (not all(value.is_finite() for value in (opened, closed, low, high, amount))
                or not 0 < low <= min(opened, closed) <= max(opened, closed) <= high
                or bar[7] < 0 or amount < 0):
            raise invalid("深交所日 K 的四价或成交量额无效")
        rows.append(dict(date=str(stamp), open=format(opened, "f"), close=format(closed, "f"),
                         low=format(low, "f"), high=format(high, "f"),
                         volume=str(bar[7] * 100), amount=format(amount, "f")))
    if not rows:
        raise invalid("深交所日 K 没有目标窗口内的行情")
    return rows


def read_szse_prices(inputs, sid, last, material):
    first = price_start(last)
    if material.spec.get("listed_on"):
        first = max(first, day(material.spec["listed_on"]))
    if first > last:
        raise invalid("截至所选收盘日该股尚未上市交易")
    url = price_url(sid)
    attempts = 2 if inputs.plan.get("structured") else 1
    for attempt in range(attempts):
        raw = inputs.fetch("prices", url, INDEX_LIMIT)
        try:
            rows = price_rows(raw, sid, first, last)
            start = day(rows[0]["date"])
            inputs.source.check_price_dates(sid, start, last, [row["date"] for row in rows], material.spec)
        except StockError:
            if attempt + 1 == attempts:
                raise
        else:
            break
    refs = inputs.save("prices", url, [(url, raw)], "application/json", reusable=False)
    material.retained.add(refs[0]["object_id"])
    material.spec["source_url"] = url
    return canonical(dict(stock_id=sid, kind="prices", price_type="不复权", currency="CNY", turnover_basis=DAY_K_BASIS,
                          volume_unit="股", amount_unit="元", coverage_start=str(start), coverage_end=str(last), rows=rows))
