"""深交所公告检索、报告原件和证券历史行情股票报表。"""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from ..storage.database import StorageError
from .price_segments import PriceWindow
from .sources import SHANGHAI, StockError, day, decode, invalid, validate_price_row
from .sse_reports import INDEX_LIMIT, RejectedPage, SseReports, filings_for_title

HOST = "www.szse.cn"
PDF_HOST = "disc.static.szse.cn"
ANNOUNCEMENTS = "https://" + HOST + "/api/disc/announcement/annList"
HISTORY = "https://" + HOST + "/api/report/ShowReport/data"
ARCHIVE = "1815_stock"
CURRENT = "1815_stock_snapshot"
CURRENT_QUERY_DAYS = 5  # 现行报表一次最多五个自然日，含起止两日。
# 已核实的归档日仅用于首次路由；响应中的官网分界覆盖这个值。
ARCHIVE_END = date(2025, 10, 31)
REPORT_BASIS = "szse_history_all_trades"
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


def report_table(raw, sid, catalog, begin, end):
    data = json.loads(raw, parse_float=Decimal)
    if not isinstance(data, list):
        raise invalid("深交所历史行情未返回报表")
    tables = [t for t in data if isinstance(t, dict) and isinstance(t.get("metadata"), dict)
              and t["metadata"].get("tabkey") == "tab1"]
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
    if not isinstance(cols, dict) or any(
            re.sub(r"\s|<br\s*/?>", "", str(cols.get(k, ""))).replace("（", "(").replace("）", ")") != label
            for k, label in headers.items()):
        raise invalid("深交所历史行情的列名或量额单位与登记不符")
    conditions = meta.get("conditions")
    if not isinstance(conditions, list) or any(not isinstance(v, dict) for v in conditions):
        raise invalid("深交所历史行情缺少股票和日期的查询条件")
    cond = {v["name"]: v.get("defaultValue") for v in conditions}
    if len(cond) != len(conditions):
        raise invalid("深交所历史行情的查询条件重复")
    if (cond.get("txtDMorJC") != sid[:6] or cond.get("txtBeginDate") != str(begin)
            or catalog == "1815_stock_snapshot" and cond.get("txtEndDate") != str(end)):
        raise invalid("深交所历史行情返回了其他股票或日期的查询结果")
    footer = re.sub(r"<[^>]+>|\s", "", str(meta.get("footer", "")))
    if "所有交易方式汇总" not in footer and "所有交易方式合计" not in footer:
        raise invalid("深交所报表缺少所有交易方式的量额口径")
    cutoff = cond.get("txtHistoryMaxDate") or cond.get("archiveDate")
    return rows, day(cutoff) if cutoff else None


def price_row(row, sid, begin, end, catalog, boundary):
    if not isinstance(row, dict):
        raise invalid("深交所历史行情返回了无法核实的记录")
    stamp = day(row["jyrq"])
    if row.get("zqdm") != sid[:6] or not begin <= stamp <= end:
        raise invalid("深交所历史行情个股或交易日不符")
    if boundary and (stamp <= boundary) != (catalog == ARCHIVE):
        raise invalid("深交所返回的交易日与官网归档分界不符")
    try:
        values = [Decimal(str(row[key]).replace(",", "")) for key in ("ks", "zg", "zd", "ss", "cjgs", "cjje")]
    except (InvalidOperation, KeyError):
        raise invalid("深交所历史行情缺少开高低收或成交量额") from None
    if not all(v.is_finite() for v in values):
        raise invalid("深交所返回无效的行情数值")
    if any(v.as_tuple().exponent < -2 for v in values[4:]):
        raise invalid("深交所报表的量额精度与登记不符")
    values[4:] = [v * 10000 for v in values[4:]]
    fields = ("open", "high", "low", "close", "volume", "amount")
    return {"date": stamp.isoformat(), **{key: format(v, "f") for key, v in zip(fields, values)}}


def report_prices(raw, sid, catalog, begin, end):
    records, boundary = report_table(raw, sid, catalog, begin, end)
    rows = [price_row(r, sid, begin, end, catalog, boundary) for r in records]
    if len({r['date'] for r in rows}) != len(rows):
        raise invalid('深交所报表返回了重复的交易日')
    return rows, boundary


def read_szse_prices(inputs, sid, last, material, previous=None, *, prior_gap=None):
    window = PriceWindow(inputs, sid, last, material, previous, REPORT_BASIS)
    cutoff = ARCHIVE_END
    checked_boundary = False

    def url_for(catalog, begin=None, end=None):
        params = dict(SHOWTYPE='JSON', CATALOGID=catalog, TABKEY='tab1', txtDMorJC=sid[:6])
        if begin is None:
            return HISTORY + '?' + urlencode(params) + '&txtBeginDate='
        params['txtBeginDate'] = str(begin)
        if catalog == CURRENT:
            params['txtEndDate'] = str(end)
        return HISTORY + '?' + urlencode(params)

    def recover_reports():
        # 旧单的报表可能比今天所缺的区间更长。核对旧原件后只接续其中所缺的交易日。
        missing = {on for span in window.gaps() for on in span.dates}
        if not missing or previous and previous.get('turnover_basis') == REPORT_BASIS:
            return
        found, disputed, batches = {}, set(), []
        for catalog in (ARCHIVE, CURRENT):
            for url, version in inputs.prior_price_files(url_for(catalog)):
                params = parse_qs(urlsplit(url).query)
                try:
                    start = day(params['txtBeginDate'][0])
                    end = day(params['txtEndDate'][0]) if catalog == CURRENT else start
                except (StockError, ValueError, KeyError, IndexError):
                    continue
                wanted = {on for on in missing if str(start) <= on <= str(end)}
                if not wanted or url != url_for(catalog, start, end):
                    continue
                raw = inputs.originals.get(version, limit=INDEX_LIMIT)
                try:
                    records, boundary = report_table(raw, sid, catalog, start, end)
                except (StockError, ValueError, TypeError, KeyError):
                    continue  # 旧订单可能保存了未通过整表核对的响应。
                picked, seen = [], set()
                for record in records:
                    on = record.get('jyrq') if isinstance(record, dict) else None
                    if not isinstance(on, str) or on not in wanted:
                        continue
                    try:
                        row = price_row(record, sid, start, end, catalog, boundary)
                        validate_price_row(row)
                    except (StockError, ValueError, TypeError, KeyError):
                        disputed.add(on)
                        continue
                    if on in seen or on in found and row != found[on]:
                        disputed.add(on)
                    seen.add(on)
                    if on not in found:
                        found[on] = row
                        picked.append(row)
                if picked:
                    batches.append((picked, wanted, url, raw))
        for picked, wanted, url, raw in batches:
            window.accept([r for r in picked if r['date'] not in disputed], wanted, url, raw, 'application/json', cached=True)

    failures = {ARCHIVE: 0, CURRENT: 0}
    deferred = []

    def read(catalog, dates):
        nonlocal cutoff, checked_boundary
        begin, end = day(dates[0]), day(dates[-1])
        url = url_for(catalog, begin, end)
        attempt = dict(source=catalog, first=dates[0], last=dates[-1])
        stage = "request"
        try:
            raw = inputs.fetch('prices', url, INDEX_LIMIT)
            stage = "parse"
            rows, boundary = report_prices(raw, sid, catalog, begin, end)
            if boundary is not None:
                cutoff, checked_boundary = boundary, True
            window.accept(rows, dates, url, raw, 'application/json')
        except InterruptedError:
            raise
        except StorageError as exc:
            exc.price_range = dict(attempt, code="save_failed", stage="save", reason=str(exc))
            raise
        except (StockError, ValueError, TypeError, KeyError, OSError) as exc:
            code = exc.code if isinstance(exc, StockError) else stage + "_failed"
            reason = exc.message if isinstance(exc, StockError) else type(exc).__name__
            window.failed_ranges.append(dict(attempt, code=code, stage=stage, reason=reason))
            # 额度、权限、任务变更继续停止整单的行情请求。
            if isinstance(exc, StockError) and (stage == "request" and code != "stock_material_unavailable"
                                                or exc.upstream_status in (401, 403, 429)):
                raise
            failures[catalog] += 1
            if failures[catalog] == 3:
                window.failed_ranges[-1]["paused"] = True
            return False
        failures[catalog] = 0
        return True

    def fetch(span, *, resuming=False):
        stop = len(span.dates)
        while stop:
            position = stop - 1
            end = day(span.dates[position])
            catalog = ARCHIVE if end <= cutoff else CURRENT
            if catalog == CURRENT:
                while position and day(span.dates[position-1]) > cutoff and (end - day(span.dates[position-1])).days < CURRENT_QUERY_DAYS:
                    position -= 1
            dates = span.dates[position:stop]
            stop = position
            # 与 ETF 的分段读取一致，连续三段失败暂停该报表，另一报表独立补缺。
            if failures[catalog] >= 3:
                if not resuming:
                    deferred.append(dates)
                continue
            if not read(catalog, dates):
                continue
            absent = [on for on in dates if on not in window.rows]
            if absent and catalog == CURRENT and failures[ARCHIVE] < 3:
                if not checked_boundary:
                    read(ARCHIVE, [absent.pop(0)])
                for on in absent:
                    if on not in window.rows and day(on) <= cutoff and failures[ARCHIVE] < 3:
                        read(ARCHIVE, [on])
            elif absent and catalog == ARCHIVE and end > cutoff and failures[CURRENT] < 3:
                read(CURRENT, dates)

    def order_gaps(gaps):
        # 续单仍先查新增日。上次连续失败而暂停的报表先向前补其余缺日，再回查已尝试段。
        prior = prior_gap or {}
        pauses = {r["source"]: r["first"] for r in prior.get("failed_ranges", ()) if r.get("paused")}
        through = prior.get("target") or ""
        if not pauses or through > str(last):
            return reversed(gaps)
        pending = {on for span in gaps for on in span.dates}
        delayed = set()
        for on in pending:
            catalog = ARCHIVE if on <= str(cutoff) else CURRENT
            if catalog in pauses and pauses[catalog] <= on <= through:
                delayed.add(on)
        return [*reversed(window.gaps(delayed)), *reversed(window.gaps(pending - delayed))]

    def resume():
        from ..index_history_calendar import TradingRange
        failures.update({ARCHIVE: 0, CURRENT: 0})
        for dates in deferred:
            pending = tuple(on for on in dates if on not in window.rows)
            if pending:
                fetch(TradingRange(pending), resuming=True)

    return window.collect(fetch, recover=recover_reports, order_gaps=order_gaps, resume=resume)
