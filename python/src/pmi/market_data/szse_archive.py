"""深交所证券历史行情分表。股票栏与基金栏分别保存官网分界及原件引用。"""
from datetime import date, timedelta
import json
from urllib.parse import parse_qs, urlsplit

from .storage.database import StorageError
from .storage.originals import Originals

HISTORY = "https://www.szse.cn/api/report/ShowReport/data"
ARCHIVE = "1815_stock"
CURRENT = "1815_stock_snapshot"
CURRENT_QUERY_DAYS = 5
# 没有本栏原件时仅用作首个请求的提示，不能据此认定另一张表的数据无效。
INITIAL_ROUTE = date(2025, 10, 31)


class ReportRouteMismatch(ValueError):
    """同一资料栏和查询条件明确指向另一张行情表。"""


def boundary_date(conditions):
    reported = {conditions[k] for k in ("txtHistoryMaxDate", "archiveDate") if conditions.get(k)}
    values = {date.fromisoformat(value) for value in reported}
    if {on.isoformat() for on in values} != reported:
        raise ValueError("深交所归档日期格式无效")
    if len(values) > 1:
        raise ValueError("深交所报表归档日期相互冲突")
    return next(iter(values), None)


def declared_boundary(meta, catalog, tab, code, first, last, *, rejected=False):
    """只有本栏回显了同一股票或基金、同一日期时，才能用元数据决定路由。"""
    if meta.get("tabkey") != tab:
        return None
    conditions = meta.get("conditions") or []
    echoed = {v["name"]: v.get("defaultValue") for v in conditions}
    if len(echoed) != len(conditions):
        raise ValueError("深交所查询条件重复")
    if echoed.get("txtDMorJC") != code or echoed.get("txtBeginDate") != first:
        return None
    if meta.get("catalogid") != catalog:
        if meta.get("catalogid") in (ARCHIVE, CURRENT):
            raise ReportRouteMismatch("深交所回显了另一张行情表")
        return None
    if catalog == CURRENT and echoed.get("txtEndDate") != last:
        return None
    boundary = boundary_date(echoed)
    if rejected and boundary and ((catalog == CURRENT and first <= str(boundary))
                                  or (catalog == ARCHIVE and first > str(boundary))):
        raise ReportRouteMismatch("深交所回显的分界将查询日期划入另一张行情表")
    return boundary


def saved_boundary(store, tab):
    """新单先读已登记证据。旧库从本栏已入库记录关联的原件中找最近的有效分界。"""
    with store.db.read() as c:
        rule = store.read(c, "szse-archive:" + tab)
        if rule:
            return date.fromisoformat(rule["date"])
        if tab == "tab1":
            candidates = list(c.execute("""SELECT u.atom,o.atom,NULL FROM state s JOIN document d ON d.id=s.revision
                JOIN node_edge f ON f.parent=d.root AND f.name='files' JOIN node_edge ch ON ch.parent=f.child
                JOIN node_edge i ON i.parent=ch.child JOIN node_edge l ON l.parent=i.child AND l.name='url'
                JOIN node u ON u.id=l.child JOIN node_edge r ON r.parent=i.child AND r.name='object_id'
                JOIN node o ON o.id=r.child JOIN document_original link ON link.document_id=d.id AND link.original_id=o.atom
                JOIN original_object obj ON obj.id=o.atom
                WHERE s.domain_id='stock-lookup-v1'
                AND (s.key GLOB 'price-segment:*.SZ:szse_history_all_trades:*' OR s.key GLOB 'report-input:*')
                AND u.atom LIKE 'https://www.szse.cn/api/report/ShowReport/data?%CATALOGID=1815_stock%'
                GROUP BY u.atom,o.atom ORDER BY max(obj.rowid) DESC"""))
        elif c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
            candidates = list(c.execute("""SELECT source,original_id,
                count(DISTINCT CASE WHEN json_extract(payload,'$.close') IS NOT NULL THEN as_of END)
                FROM etf_query_fact WHERE kind='daily'
                AND fund GLOB '*.SZ' AND source LIKE ? AND original_id IS NOT NULL
                GROUP BY source,original_id ORDER BY max(ordinal) DESC""", (HISTORY + "?%CATALOGID=1815_stock%",)))
        else:
            return None
    from .stock_lookup.sources import StockError
    originals = Originals(store.db)
    for url, ref, price_days in candidates:
        query = parse_qs(urlsplit(url).query)
        if (url.split("?", 1)[0] != HISTORY or query.get("TABKEY") != [tab]
                or query.get("CATALOGID") not in ([ARCHIVE], [CURRENT])):
            continue
        try:
            catalog = query["CATALOGID"][0]
            code = query["txtDMorJC"][0]
            first = query["txtBeginDate"][0]
            last = query.get("txtEndDate", [first])[0]
            raw = originals.get(ref)
            tables = json.loads(raw)
            table, = [t for t in tables if t.get("metadata", {}).get("tabkey") == tab]
            if table.get("error"):
                continue
            found = declared_boundary(table["metadata"], catalog, tab, code, first, last)
            if found is not None:
                if tab == "tab1":
                    # 老 report-input 中也有未通过核对的原件，按原件自己的分界验证再用。
                    from .stock_lookup.szse import report_prices
                    from .stock_lookup.sources import validate_price_row
                    rows, _ = report_prices(raw, code + ".SZ", catalog,
                                            date.fromisoformat(first), date.fromisoformat(last))
                    for row in rows:
                        validate_price_row(row)
                elif price_days != len(table["data"]):
                    # 基金旧事实可能只保存了量额，只有本页每个日期的收盘都核实后才采用分界。
                    continue
                return found
        except StorageError as exc:
            if str(exc) not in ("storage_original_not_found", "storage_original_missing", "storage_original_corrupt",
                                "storage_original_too_large"):
                raise
        except (ValueError, KeyError, TypeError, AttributeError, StockError):
            continue
    return None


def save_boundary(store, c, tab, cutoff, url, original, observed):
    key = "szse-archive:" + tab
    previous = store.read(c, key)
    if previous and previous["observed"] > observed:
        return
    rev = store.write(c, key, dict(date=str(cutoff), source=url, original=original, observed=observed))
    c.execute("INSERT OR IGNORE INTO document_original VALUES (?,?)", (rev, original))


class ArchiveRoute:
    def __init__(self, cutoff):
        self.cutoff = cutoff
        self.probed = False

    def catalog(self, on):
        return ARCHIVE if date.fromisoformat(on) <= (self.cutoff or INITIAL_ROUTE) else CURRENT

    def groups(self, dates):
        """由近及远。每次产出后重新判断分界，以便立即采用刚取得的官网元数据。"""
        stop = len(dates)
        while stop:
            pos = stop - 1
            end = date.fromisoformat(dates[pos])
            catalog = self.catalog(dates[pos])
            if catalog == CURRENT:
                while (pos and self.catalog(dates[pos-1]) == CURRENT
                       and (end - date.fromisoformat(dates[pos-1])).days < CURRENT_QUERY_DAYS):
                    pos -= 1
            yield catalog, dates[pos:stop]
            stop = pos

    def alternate(self, catalog, requested, missing, *, mismatch=False):
        """明确跨界的缺日直接改查。分界附近缺行时只允许一段探测，成功后再按证据补齐。"""
        if not missing:
            return
        other = ARCHIVE if catalog == CURRENT else CURRENT
        first = missing[0]
        near = abs(date.fromisoformat(first) - (self.cutoff or INITIAL_ROUTE)) <= timedelta(days=35)
        # 现行表起点附近只返回后半段，是日期分界移动的可核对线索。普通空表保留缺日。
        prefix_missing = (catalog == CURRENT and len(missing) < len(requested)
                          and tuple(missing) == tuple(requested[:len(missing)]))
        if self.catalog(first) == catalog and (mismatch or near and prefix_missing) and not self.probed:
            self.probed = True
            yield other, (first,)
            missing = missing[1:]
        for route, dates in self.groups([on for on in missing if self.catalog(on) == other]):
            if route == other:
                yield route, dates
