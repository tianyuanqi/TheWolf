"""深交所公告检索、报告原件和证券历史行情股票报表。"""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import partial
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .. import run_log
from ..index_history_calendar import TradingRange, missing_ranges
from ..storage.database import StorageError, now
from ..szse_archive import (ARCHIVE, CURRENT, HISTORY, INITIAL_ROUTE, ArchiveRoute, ReportRouteMismatch,
                            boundary_date, declared_boundary)
from .price_segments import PriceWindow
from .sources import SHANGHAI, StockError, day, decode, invalid, report_connection, validate_price_row
from .sse_reports import INDEX_LIMIT, RejectedPage, SseReports, filings_for_title

HOST = "www.szse.cn"
PDF_HOST = "disc.static.szse.cn"
ANNOUNCEMENTS = "https://" + HOST + "/api/disc/announcement/annList"
REPORT_BASIS = "szse_history_all_trades"
DAY_K_BASIS = "szse_day_k"


def announcement_pdf_url(path):
    if not isinstance(path, str) or not re.fullmatch(
            r"/+(?:download/)?disc/(?:disk\d+/)?finalpage/\d{4}-\d\d-\d\d/[\w-]+\.(?i:pdf)", path):
        raise invalid("深交所报告原件地址无法核对")
    return "https://" + PDF_HOST + "/" + path.lstrip("/")


class SzseReports(SseReports):
    page_size = 50

    @staticmethod
    def index_url(sid, begin, end, page):
        # 片段标识同一 POST 地址下的股票、日期和页码，仅用于关联原始响应。
        return ANNOUNCEMENTS + "#" + urlencode(dict(stock=sid[:6], begin=begin, end=end, page=page))

    def fetch_index(self, kind, locator):
        fields = parse_qs(urlsplit(locator).fragment)
        body = dict(stock=[self.sid[:6]], seDate=[fields["begin"][0], fields["end"][0]],
                    channelCode=["listedNotice_disc"], pageSize=self.page_size, pageNum=int(fields["page"][0]))
        return self.inputs.fetch(kind, ANNOUNCEMENTS, INDEX_LIMIT, json_body=body)

    def cached_pagination(self, first_page):
        # 本地已核实的完整目录按整批回读。旧页长只适用于旧回执，不混入新请求。
        data = decode(first_page)
        rows = data.get("data")
        if data.get("pageSize") == 100 or isinstance(rows, list) and len(rows) > self.page_size:
            return 100, partial(self.index_page, size=100)
        return super().cached_pagination(first_page)

    def split_locator(self, begin, end):
        # 旧版每页请求 100 条时产生的拆段线索不能使新版继续递归拆分。
        return self.index_url(self.sid, begin, end, 1) + f"&pageSize={self.page_size}"

    def _window(self, kind, begin, end, cached_pages=None, *, depth=0):
        """总数可读但列表被截短时按不重叠日期拆段，合计回到原总数才使用。"""
        locator = self.split_locator(begin, end)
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
    def index_page(cls, raw, page, *, size=None):
        size = cls.page_size if size is None else size
        data = decode(raw)
        if any(key in data and (type(data[key]) is not int or data[key] != expected)
               for key, expected in (("pageNum", page), ("pageSize", size))):
            raise invalid("深交所返回页号或页长与查询不符")
        rows, total = data.get("data"), data.get("announceCount")
        remaining = total - (page - 1) * size if type(total) is int else -1
        if (not isinstance(rows, list) or remaining < 0 or page > 1 and remaining == 0
                or len(rows) != min(remaining, size)):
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
    if table.get("error") or meta.get("catalogid") != catalog:
        declared_boundary(meta, catalog, "tab1", sid[:6], str(begin), str(end), rejected=True)
        if table.get("error") and catalog == meta.get("catalogid") == CURRENT:
            echo = {item["name"]: item.get("defaultValue") for item in meta.get("conditions") or []}
            if (echo.get("txtDMorJC") == sid[:6] and echo.get("txtBeginDate") == str(begin)
                    and echo.get("txtEndDate") == str(end)):
                raise StockError("szse_range_rejected", "深交所现行股票表未接受该日期区间")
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
    return rows, boundary_date(cond)


def price_row(row, sid, begin, end, catalog, boundary):
    if not isinstance(row, dict):
        raise invalid("深交所历史行情返回了无法核实的记录")
    stamp = day(row["jyrq"])
    if row.get("zqdm") != sid[:6] or not begin <= stamp <= end:
        raise invalid("深交所历史行情个股或交易日不符")
    if boundary and (stamp <= boundary) != (catalog == ARCHIVE):
        raise ReportRouteMismatch("深交所返回的交易日与官网归档分界不符")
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


def read_szse_prices(inputs, sid, last, material, previous=None):
    window = PriceWindow(inputs, sid, last, material, previous, REPORT_BASIS)
    route = None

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
    attempted = {ARCHIVE: set(), CURRENT: set()}
    rejected = set()
    failed_windows = []
    probed = set()
    confirmed = False

    def read(catalog, dates):
        nonlocal confirmed
        attempted[catalog].update(dates)
        begin, end = day(dates[0]), day(dates[-1])
        url = url_for(catalog, begin, end)
        attempt = dict(source=catalog, first=dates[0], last=dates[-1])
        stage = "request"
        try:
            raw = window.fetch_prices(url, INDEX_LIMIT, dates,
                                      lambda data: not report_table(data, sid, catalog, begin, end)[0])
            observed = now()
            stage = "parse"
            rows, boundary = report_prices(raw, sid, catalog, begin, end)
            valid = window.accept(rows, dates, url, raw, 'application/json',
                                  archive_evidence=(boundary, observed) if boundary is not None else None)
            if valid and boundary is not None:
                if not confirmed or route.cutoff != boundary:
                    run_log.event("szse.boundary", asset=sid, kind="prices", reported=str(boundary),
                                  first=dates[0], last=dates[-1])
                route.cutoff = boundary
                confirmed = True
        except ReportRouteMismatch as exc:
            window.failed_ranges.append(dict(attempt, code="szse_archive_route", stage="parse", reason=str(exc)))
            mismatch = True
        except InterruptedError:
            raise
        except StorageError as exc:
            exc.price_range = dict(attempt, code="save_failed", stage="save", reason=str(exc))
            raise
        except (StockError, ValueError, TypeError, KeyError, OSError) as exc:
            code = exc.code if isinstance(exc, StockError) else stage + "_failed"
            reason = exc.message if isinstance(exc, StockError) else type(exc).__name__
            if isinstance(exc, StockError) and code == "stock_input_invalid" and exc.upstream_status is not None:
                stage = "parse"
            window.failed_ranges.append(dict(attempt, code=code, stage=stage, reason=reason))
            if code == "szse_range_rejected":
                rejected.update(dates)
            # 额度、权限、任务变更继续停止整单的行情请求。
            if isinstance(exc, StockError) and (stage == "request" and code != "stock_material_unavailable"
                                                or exc.stops_source):
                raise
            mismatch = False
        else:
            if valid:
                failures[catalog] = 0
                return [on for on in dates if on not in window.rows], False
            window.failed_ranges.append(dict(attempt, code="stock_input_invalid", stage="parse", reason=window.invalid_row))
            mismatch = False
        failures[catalog] += 1
        issue = window.failed_ranges[-1]
        if catalog == CURRENT and len(dates) > 1 and issue["stage"] == "parse":
            failed_windows.append(dates)
        run_log.event("segment.failed", asset=sid, kind="prices", stage=issue["stage"], code=issue["code"],
                      first=dates[0], last=dates[-1])
        if failures[catalog] == 3:
            window.failed_ranges[-1]["paused"] = True
        return (dates if mismatch else ()), mismatch

    def ordered(gaps):
        """先核最新收盘。新表未给分界时，提前读取本来就缺的最近一份归档日报。"""
        nonlocal route
        if not gaps:
            return
        route = ArchiveRoute(inputs.archive_cutoff())
        catalog, newest = next(route.groups(gaps[-1].dates))
        if catalog == ARCHIVE:
            yield from reversed(gaps)
            return
        yield TradingRange(newest)
        if not confirmed:
            archived = next((on for span in reversed(gaps) for on in reversed(span.dates)
                             if route.catalog(on) == ARCHIVE), None)
            if archived:
                yield TradingRange((archived,))
        yield from reversed(window.gaps(defer=attempted[ARCHIVE] | attempted[CURRENT]))

    def fetch(span, *, resuming=False):
        for catalog, dates in route.groups(span.dates):
            # 上一组的原件可能又推进了分界。错误与重试按具体报表和交易日去重。
            if attempted[catalog].intersection(dates):
                for remainder in reversed(missing_ranges(TradingRange(dates), attempted[catalog])):
                    fetch(remainder, resuming=resuming)
                continue
            # 与 ETF 的分段读取一致，连续三段失败暂停该报表，另一报表独立补缺。
            if failures[catalog] >= 3:
                if not resuming:
                    continue
                if catalog in probed:
                    continue
                probed.add(catalog)
            missing, mismatch = read(catalog, dates)
            for other, pending in route.alternate(catalog, dates, missing, mismatch=mismatch):
                if failures[other] >= 3:
                    break
                for remainder in missing_ranges(TradingRange(pending), attempted[other]):
                    read(other, remainder.dates)

    def resume():
        if route is None:
            return
        # 只缺分界附近的一周时，范围内可能没有旧表日报可供提前核对。
        # 只对回显本股、原起止日并明确报错的区间试查一日。空表、错码及坏行不会触发。
        if not confirmed and not route.probed and not attempted[ARCHIVE] and rejected:
            on = min(rejected)
            if timedelta(0) < day(on) - (route.cutoff or INITIAL_ROUTE) <= timedelta(days=35):
                route.probed = True
                read(ARCHIVE, (on,))
        if confirmed:
            # 整段因跨界被拒时，分界后的子区间还没有单独查过。只重排这一段，不重发原请求。
            for dates in failed_windows:
                if dates[0] <= str(route.cutoff) < dates[-1]:
                    attempted[CURRENT].difference_update(on for on in dates if on > str(route.cutoff))
        # 仅略过已向当前正确报表请求的日期。旧路由上曾经失败和被暂缓的日期均可在本单补齐。
        skip = {on for on in window.allowed if on in attempted[route.catalog(on)]}
        for span in reversed(window.gaps(defer=skip)):
            fetch(span, resuming=True)
        pending = window.allowed - window.rows.keys()
        window.failed_ranges[:] = [issue for issue in window.failed_ranges
                                   if any(issue["first"] <= on <= issue["last"] for on in pending)]

    with report_connection(HISTORY):
        return window.collect(fetch, recover=recover_reports, order_gaps=ordered, resume=resume)
