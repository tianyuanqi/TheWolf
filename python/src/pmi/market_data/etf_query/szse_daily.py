"""深交所 ETF 分段读取与已保存前收证据复用。"""
from collections import defaultdict, deque
from html import unescape
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .. import run_log
from ..szse_archive import ARCHIVE, CURRENT, HISTORY as SZ, ReportRouteMismatch, declared_boundary
from ..storage.originals import Originals
from ..storage.database import now
from .history import PRICE_FIELDS
from .reports import numeric
from .performance import currency_code, number
from .receipts import Batch, SOURCE_ERRORS, fact, _amount, _date

_CLOSE_LABELS = ("收盘价(元)", "今收(元)", "收盘(元)", "今收")


def _clean(text):
    return unescape(re.sub(r"<[^>]+>|\s+", "", str(text))).replace("（", "(").replace("）", ")")


def _sz_rows(raw, code, catalog, page, *, query_period=None):
    tables = json.loads(raw)
    tab = "tab2" if catalog in (ARCHIVE, CURRENT) else "tab1"
    matching = [t for t in tables if t.get("metadata", {}).get("tabkey") == tab]
    if len(matching) != 1:
        raise ValueError("深交所返回表不唯一")
    table = matching[0]
    meta = table["metadata"]
    boundary = None
    if query_period is not None:
        boundary = declared_boundary(meta, catalog, tab, code, *query_period, rejected=bool(table.get("error")))
    if meta.get("catalogid") != catalog or table.get("error"):
        raise ValueError("深交所报表不符或返回错误")
    rows = table["data"]
    pagination = (meta["pageno"], meta["recordcount"], meta["pagecount"])
    reported_page, n, pages = map(int, pagination)
    if n < 0 or pages > 400 or not isinstance(rows, list) or (not rows and n):
        raise ValueError("深交所记录数不一致")
    # 基金净值首屏可返回实际明细而三项分页统计均为零。只处理本次返回的行。
    if catalog == "fund_jjjz" and page == 1 and all(str(value) == "0" for value in pagination):
        n, pages = len(rows), 1
    elif reported_page != page or pages < 0 or (n and not pages):
        raise ValueError("深交所报表或页码不符")
    elif "pagesize" in meta:
        size = int(meta["pagesize"])
        if size <= 0 or (n and pages != (n + size - 1)//size) or len(rows) != min(size, max(0, n-(page-1)*size)):
            raise ValueError("深交所分页不完整")
    elif n == 0 and rows:
        raise ValueError("深交所报表或页码不符")
    cols = {k: _clean(re.split(r'<span[^>]+class=[\'"]?tip', v, maxsplit=1, flags=re.I)[0]) for k, v in meta["cols"].items()}
    if boundary is not None:
        labels = set(cols.values())
        if (not labels.intersection(("交易日期", "交易日", "日期")) or
                not labels.intersection(("基金代码", "证券代码", "交易代码", "代码")) or
                not labels.intersection(_CLOSE_LABELS)):
            raise ValueError("深交所基金行情归档分界缺少对应行情表头")
    return cols, rows, n, pages, boundary


def _sz_items(row, cols, code):
    items = {label: _clean(row.get(k, "")) for k, label in cols.items()}
    codes = [v for k, v in items.items() if k in ("基金代码", "证券代码", "交易代码", "代码")]
    if codes != [code]:
        raise ValueError("深交所记录与所选基金不符")
    dates = [v for k, v in items.items()
             if k in ("净值日期", "净值归属日期", "估值日期", "交易日期", "交易日", "日期", "统计日期")]
    if len(dates) != 1:
        raise ValueError("日期字段待核")
    return _date(dates[0]), items


def _sz_price_reference(items):
    for label in ("前收", "前收(元)", "前收盘价", "前收盘价(元)"):
        if label in items:
            return _amount(items[label], positive=True)
    return None


def _saved_price_page(store, sid: str, url: str, doc: str):
    """只重放对应基金的深交所行情页，按归属日期唯一定位原行。"""
    query = parse_qs(urlsplit(url).query)
    if (not url.startswith(SZ + "?") or query.get("CATALOGID") not in ([CURRENT], [ARCHIVE])
            or query.get("TABKEY") != ["tab2"] or query.get("txtDMorJC") != [sid[:6]]):
        return None, {}
    raw = Originals(store.db).get(doc)
    cols, rows, _, _, _ = _sz_rows(raw, sid[:6], query["CATALOGID"][0], int(query["PAGENO"][0]))
    by_day = {}
    for row in rows:
        on, items = _sz_items(row, cols, sid[:6])
        if on in by_day:
            raise ValueError("深交所基金行情同页日期重复")
        by_day[on] = items
    return raw, by_day


def _valid_price_range(opening: str | None, high: str | None, low: str | None, close: str | None) -> bool:
    """下载与补读共用同一规则，开高低收齐全时检查开盘和收盘是否落在高低价之间。"""
    if None in (opening, high, low, close):
        return True
    op, hi, lo, end = map(numeric, (opening, high, low, close))
    return lo <= min(op, end) <= max(op, end) <= hi


def _matching_reference(items, close):
    """当前展示和手动补缺都须对得上原表收盘，不能只凭日期补前收。"""
    closes = [_amount(items[label], positive=True) for label in _CLOSE_LABELS if label in items]
    if len(closes) != 1 or closes[0] is None or number(closes[0]) != number(close):
        return None
    opening, high, low = (_amount(items.get(label), positive=True) for label in ("开盘", "最高", "最低"))
    if not _valid_price_range(opening, high, low, closes[0]):
        return None
    return _sz_price_reference(items)


def restore_sz_price_references(store, sid: str, prices: list[tuple[int, dict, str | None]], *,
                                restore_missing: bool = True) -> set[int]:
    """按可知日、入库顺序核对前收，返回不可参与去重的旧补写序号。

    展示可从原件补读。更新只剔除错配的前收，保留缺口供本地补写，不改动旧记录。
    """
    closes, pages = {}, defaultdict(list)
    rejected = set()
    for ordinal, row, doc in sorted(prices, key=lambda item: item[1]["public"]):
        on, data = row["date"], row["data"]
        if "close" in data:
            closes[on] = data["close"]
            if "price_reference" in data or not restore_missing:
                continue
        if not doc:
            continue
        # 旧补写可能在同日更正之后才追加。先移出，原表与更正后的收盘匹配再采用。
        expected = data.pop("price_reference", None)
        if expected is not None:
            rejected.add(ordinal)
        if on in closes:
            pages[row["source"], doc].append((ordinal, row, closes[on], expected))
    for (url, doc), facts in pages.items():
        try:
            _, by_day = _saved_price_page(store, sid, url, doc)
        except SOURCE_ERRORS as error:
            run_log.event("validation.failed", kind="price_reference", asset=sid, error=error)
            continue
        for ordinal, row, close, expected in facts:
            reference = _matching_reference(by_day.get(row["date"], {}), close)
            if reference is not None and (expected is None or number(expected) == number(reference)):
                row["data"]["price_reference"] = reference
                rejected.discard(ordinal)
    return rejected


def saved_sz_price_references(store, sid, missing, *, cutoff="9999-12-31"):
    """先确定每个交易日可见的最新收盘，再只从该版本的原件补漏读的前收。"""
    if not missing:
        return
    pages = defaultdict(deque)
    closes = {}
    pending = set(missing)
    with store.db.read() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
            return
        for on, public, url, doc, payload in c.execute("""SELECT as_of,public_day,source,original_id,payload FROM etf_query_fact
                WHERE fund=? AND kind='daily' AND as_of BETWEEN ? AND ? AND public_day<=?
                ORDER BY public_day DESC,ordinal DESC""", (sid, min(missing), max(missing), cutoff)):
            if on not in pending:
                continue
            data = json.loads(payload)
            # 旧版也可能把更正原页去重到只剩成交量等字段。只收集最新收盘及其后的行情原件。
            if doc and url.startswith(SZ + "?") and "price_reference" not in data and data.keys() & PRICE_FIELDS:
                pages[on].append((url, doc, public))
            # missing 已排除有效前收。旧版单独补写的错配行不能挡住当前收盘原件。
            if "close" not in data:
                continue
            # 即使新收盘没有可重放的原件，也不能继续向前借用旧页。
            pending.remove(on)
            if "price_reference" not in data:
                closes[on] = data["close"]
            if not pending:
                break
    # 每天从新到旧核对，合并同页日期。命中后即停止，使用提供前收的那份原表的可知日。
    while closes:
        originals = defaultdict(dict)
        for on in list(closes):
            if not pages[on]:
                del closes[on]
                continue
            url, doc, public = pages[on].popleft()
            originals[url, doc][on] = public
        for (url, doc), dates in originals.items():
            try:
                raw, by_day = _saved_price_page(store, sid, url, doc)
                recovered = Batch([], raw)
                for on, public in dates.items():
                    if (value := _matching_reference(by_day.get(on, {}), closes[on])) is not None:
                        recovered.append(fact("daily", on, public, url, {"price_reference": value}))
                        del closes[on]
                if recovered:
                    yield recovered, ""
            except SOURCE_ERRORS as error:
                yield Batch([], None).problem("price", url, min(dates), max(dates), "已存深交所行情前收待核", error=error, stage="parse")


def _sz_records(get, fund, catalog, start, end, clicked, *, route=None):
    """只按返回表头识别日期、基金代码、单位和币种；缺少单位的列不入库。"""
    code = fund["code"]
    count = None
    seen = set()
    fetched = 0
    valid_pages = True
    for page in range(1, 401):
        args = dict(SHOWTYPE="JSON", CATALOGID=catalog, PAGENO=page)
        if catalog in (ARCHIVE, CURRENT):
            args.update(TABKEY="tab2",txtDMorJC=code,txtBeginDate=start)
            if catalog == CURRENT:
                args["txtEndDate"] = end
        elif catalog == "1833":
            args.update(TABKEY="tab1", txtDmorjc=code, txtKsrq=start, txtZzrq=end)
        elif catalog == "scsj_fund_jjgm":
            args.update(TABKEY="tab1",jjlb="ETF",txtDm=code,txtStart=start,txtEnd=end)
        else:
            args.update(TABKEY="tab1", txtDm=code)
        url = SZ + "?" + urlencode(args)
        try:
            raw = get(url)
            observed = now()
            period = (start, end) if route is not None else None
            cols, rows, n, pages, boundary = _sz_rows(raw, code, catalog, page, query_period=period)
        except SOURCE_ERRORS as error:
            error.requested_period = (url, start, end)
            raise
        if count not in (None, n):
            raise ValueError("深交所总数变化")
        count = n
        out = Batch([], raw)
        for row in rows:
            on, items = _sz_items(row, cols, code)
            if boundary and (on <= str(boundary)) != (catalog == ARCHIVE):
                raise ReportRouteMismatch("深交所基金栏交易日与本页归档分界不符")
            if on in seen:
                raise ValueError("深交所分页重叠")
            seen.add(on)
            fetched += 1
            if not start <= on <= end:
                if catalog != "fund_jjjz":
                    raise ValueError("深交所明细日期超出请求区间")
                continue
            data = {}
            for label, value in items.items():
                key = factor = None
                if label in (
                    "单位净值(元)",
                    "单位基金净值(元)",
                    "单位净值(元/份)",
                    "基金份额净值(元)",
                    "基金单位净值(元)",
                    "基金份额净值(元/份)",
                ):
                    key, factor = "nav", 1
                if catalog in (ARCHIVE, CURRENT) and label in ("开盘", "最高", "最低"):
                    key, factor = {"开盘":"open", "最高":"high", "最低":"low"}[label], 1
                if label in _CLOSE_LABELS and (label != "今收" or catalog in (ARCHIVE, CURRENT)):
                    key, factor = "close", 1
                if label in ("基金份额(万份)", "总份额(万份)", "基金总份额(万份)", "期末份额(万份)", "份额(万份)", "规模(万份)", "基金规模(万份)"):
                    key, factor = "shares", 10000
                if label in ("基金份额(份)", "基金总份额(份)", "总份额(份)"):
                    key, factor = "shares", 1
                if label in ("成交量(份)", "成交量(万份)"):
                    key, factor = "volume", 10000 if "万" in label else 1
                if label in ("成交额(元)", "成交金额(元)", "成交额(万元)", "成交金额(万元)"):
                    key, factor = "amount", 10000 if "万" in label else 1
                if key:
                    v = _amount(value, factor, positive=key in ("open", "high", "low", "close", "nav"))
                    if v is not None:
                        data[key] = v
            if not _valid_price_range(data.get("open"), data.get("high"), data.get("low"), data.get("close")):
                for field in ("open", "high", "low", "close"):
                    del data[field]
                out.problem("price", catalog, on, on, "深交所行情高低价不符")
            if catalog in (ARCHIVE, CURRENT) and "close" in data:
                if (value := _sz_price_reference(items)) is not None:
                    data["price_reference"] = value
            if "close" in data or "amount" in data:
                data["trade_currency"] = currency_code(items.get("交易币种") or items.get("交易货币")) or "CNY"
            if "nav" in data:
                if unit := currency_code(items.get("净值币种") or items.get("净值计价币种")):
                    data["nav_currency"] = unit
            if not data:
                out.problem("nav" if catalog in ("1833", "fund_jjjz") else catalog,
                            catalog, on, on, "报表字段或单位待核")
                continue
            pub = next((items[k] for k in ("披露日期", "公告日期", "公布日期") if items.get(k)), None)
            public = _date(pub) if pub else clicked
            if on <= public <= clicked:
                record = fact("exchange_nav" if catalog=="1833" else "daily", on, public, url, data, first_seen=not pub)
                record["check_revision"] = bool(pub)
                out.append(record)
            else:
                out.problem(catalog, url, on, on, "披露日与资料日期或观察日不符")
        valid_pages = valid_pages and not out.issues
        if page >= pages and fetched != count:
            raise ValueError("深交所记录不完整")
        if boundary is not None and page >= pages and valid_pages:
            route.cutoff = boundary
            out.archive_evidence = (boundary, url, observed)
        yield out, ""
        if page >= pages:
            break
