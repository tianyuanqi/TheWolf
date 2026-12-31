"""单 SQL 缓存盘点、证书余量与更新记录。读取不创建任务、账本或目录。"""

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from sqlite3 import Connection

from pmi.sources import exchange
from pmi.sources.mairui import FINANCE, NAV_SOURCE
from pmi.store import quota
from pmi.store.database import beijing

from .catalog import AVAILABILITY, CATALOG
from .common import days, due_quarters, history_start
from .runner import Receipt, receipt

INVENTORY = f"""
WITH facts(kind,market,code,part,stamp,fetched) AS (
    SELECT 'stock',market,code,'price',as_of_date,fetched_at FROM stock_daily_price
        WHERE sf=1 OR close IS NOT NULL
    UNION ALL SELECT 'stock',market,code,'capital',as_of_date,fetched_at FROM stock_capital
    UNION ALL SELECT 'stock',market,code,kind,as_of_date,fetched_at FROM stock_finance_fact
    UNION ALL SELECT 'stock',market,code,kind,as_of_date,fetched_at FROM stock_supplement
    UNION ALL SELECT 'etf',market,code,kind,as_of_date,fetched_at FROM etf_daily_fact
        WHERE kind!='nav' OR unit_nav IS NOT NULL
    UNION ALL SELECT 'etf',market,code,'cumulative_nav',as_of_date,fetched_at FROM etf_daily_fact
        WHERE kind='nav' AND cumulative_nav IS NOT NULL
    UNION ALL SELECT 'etf',market,code,kind,as_of_date,fetched_at FROM etf_report_fact
), coverage AS (
    SELECT kind,market,code,part,min(stamp) AS first,max(stamp) AS last,max(fetched) AS fetched,
           json_group_array(DISTINCT stamp) AS dates FROM facts GROUP BY kind,market,code,part
), catalog AS ({CATALOG}), availability AS ({AVAILABILITY}), universe AS (
    SELECT kind,market,code FROM catalog UNION SELECT kind,market,code FROM coverage
), requests AS (
    SELECT job_id,target,kind,status,reason,
           json_remove(scope,'$.pages','$.archive_date','$.available_from','$.notice_total','$.split_total') AS scope
    FROM jobs WHERE kind<>'update' AND (parent_id IS NOT NULL OR status IN ('succeeded','no_change')) AND json_valid(scope)
), attempts AS (
    SELECT job_id,target,kind,scope,status,reason,
           row_number() OVER (PARTITION BY target,kind,scope ORDER BY job_id DESC) AS rn,
           max(CASE WHEN status IN ('succeeded','no_change') THEN json_extract(scope,'$.end') END)
               OVER (PARTITION BY target,kind ORDER BY job_id DESC ROWS BETWEEN UNBOUNDED PRECEDING
                     AND 1 PRECEDING) AS newer_end
    FROM requests
), pending AS (
    SELECT target, json_group_array(json_object('source',kind,'scope',scope,'status',status,'reason',reason)) AS items
    FROM attempts a WHERE rn=1 AND status NOT IN ('succeeded','no_change')
    AND (kind NOT IN ('mairui.hsstock.financial.capital','mairui.hscp.jnfh','mairui.jj.jjgk')
         OR newer_end IS NULL OR newer_end < json_extract(scope,'$.end'))
    AND (kind NOT IN ('sh.notices','sz.notices') OR NOT EXISTS (
        SELECT 1 FROM requests r WHERE r.target=a.target AND r.kind=a.kind AND r.job_id>a.job_id
        AND r.status IN ('succeeded','no_change')
        AND json_extract(r.scope,'$.page')=json_extract(a.scope,'$.page')
        AND json_extract(r.scope,'$.start')<=json_extract(a.scope,'$.start')
        AND json_extract(r.scope,'$.end')>=json_extract(a.scope,'$.end')))
    GROUP BY target
)
SELECT u.kind,u.code||'.'||u.market AS sid,c.name,coalesce(c.listed_on,a.first) AS available_from,
       EXISTS(SELECT 1 FROM flow_pool_members m WHERE m.market=u.market AND m.code=u.code) AS in_pool,
       v.part,v.first,v.last,v.fetched,v.dates,
       p.items,(SELECT value_json FROM user_prefs WHERE name='history_years') AS years
FROM universe u LEFT JOIN catalog c USING(kind,market,code)
LEFT JOIN coverage v USING(kind,market,code)
LEFT JOIN availability a ON a.target=u.code||'.'||u.market
LEFT JOIN pending p ON p.target=u.code||'.'||u.market ORDER BY u.kind,u.code,u.market
"""

_PARTS = {
    "mairui.hsstock.history": "price", "sse.yunhq": "price", exchange.SZ_CURRENT: "price",
    exchange.SZ_ARCHIVE: "price", "sse.JJGM_SEARCH_L": "shares", exchange.SZ_SHARES: "shares",
    NAV_SOURCE: "nav", **{"mairui.hsstock.financial." + key: key for key in FINANCE},
}


@dataclass(frozen=True)
class Gap:
    part: str
    dates: tuple[date, ...]
    reason: str
    status: str


@dataclass(frozen=True)
class Cache:
    sid: str
    kind: str
    name: str | None
    can_update: bool
    coverage: dict[str, tuple[date, date]]
    last_saved: str | None
    gaps: list[Gap]


@dataclass(frozen=True)
class Inventory:
    items: list[Cache]
    stocks: int
    etfs: int
    catalog_only: int
    pending: int
    size_bytes: int
    soft_limit_bytes: int = 150_000_000_000


def inventory(db: Connection, root: Path, last: date, *, query: str = "",
              kind: str | None = None, pending_only: bool = False) -> Inventory:
    """在一个快照内汇总事实、已知缺日、报告期和任务原因。纯目录行不展开多年日历。"""
    entries = defaultdict(list)
    for row in db.execute(INVENTORY):
        entries[row["sid"]].append(row)
    items = []
    stocks = etfs = catalog_only = pending = 0
    for sid, rows in entries.items():
        top = rows[0]
        cache = {r["part"]: (date.fromisoformat(r["first"]), date.fromisoformat(r["last"]))
                 for r in rows if r["part"]}
        latest = max((r["fetched"] for r in rows if r["fetched"]), default=None)
        stock = top["kind"] == "stock"
        gaps = []
        first = history_start(last, int(top["years"]))
        if top["available_from"]:
            first = max(first, date.fromisoformat(top["available_from"]))
        dates = {r["part"]: set(json.loads(r["dates"])) for r in rows if r["part"]}
        if not cache:
            catalog_only += 1
        else:
            stocks += int(stock)
            etfs += int(not stock)
            parts = ("price",) if stock else ("price", "shares", "nav", "cumulative_nav")
            for part in parts:
                saved = dates.get(part, set())
                missing = tuple(d for d in days(first, last) if d.isoformat() not in saved)
                if missing:
                    gaps.append(Gap(part, missing, "缺交易日数据", "incomplete"))
            if stock and "capital" not in dates:
                gaps.append(Gap("capital", (), "缺股本变动表", "incomplete"))
            if stock and dates.keys() & FINANCE.keys():
                for table in FINANCE:
                    missing = tuple(d for d in due_quarters(first, last) if d.isoformat() not in dates.get(table, set()))
                    if missing:
                        gaps.append(Gap(table, missing, "缺报告期数据", "incomplete"))
        for item in json.loads(top["items"] or "[]"):
            scope = json.loads(item["scope"])
            stamps = tuple(date.fromisoformat(scope[k]) for k in ("period", "date", "start", "end") if k in scope)
            source = item["source"]
            part = _PARTS.get(source)
            if part and stamps:
                # 跨窗口的后续下载可能已分段补齐。失败留在记录中，只展示仍缺的日期。
                expected = due_quarters(first, last) if part in FINANCE else days(first, last)
                saved = dates.get(part, set())
                stamps = tuple(d for d in expected if stamps[0] <= d <= stamps[-1] and d.isoformat() not in saved)
                if not stamps:
                    continue
            if source.endswith(".nav") and scope.get("date") and all(
                    scope["date"] in dates.get(k, set()) for k in ("nav", "cumulative_nav")):
                continue
            gaps.append(Gap(source, stamps, item["reason"] or "任务未完成", item["status"]))
        pending += int(bool(gaps))
        if kind and top["kind"] != kind or pending_only and not gaps:
            continue
        if query.strip().casefold() in (sid + (top["name"] or "")).casefold():
            can_update = bool(top["name"] or top["in_pool"])
            items.append(Cache(sid, top["kind"], top["name"], can_update, cache, latest, gaps))
    size = sum(path.stat().st_size for path in root.rglob("*") if path.is_file() and not path.is_symlink())
    return Inventory(items, stocks, etfs, catalog_only, pending, size)


@dataclass(frozen=True)
class Balance:
    alias: str
    account: str | None
    daily_limit: int
    used: int
    adjustment: int
    reserved: int
    remaining: int
    status: str


def balances(db: Connection, certificates: Sequence[quota.Certificate], accounts: Mapping[str, str],
             at: datetime) -> tuple[Balance, ...]:
    """空账本从零开始，按实际发送顺序标记当前可用证书。"""
    result = []
    active = False
    day = beijing(at).date()
    for cert in certificates:
        usage = quota.preview(db, cert, at=at)
        if cert.valid_until and cert.valid_until < day:
            status = "已到期"
        elif cert.valid_from and cert.valid_from > day:
            status = "未生效"
        elif not usage.remaining:
            status = "额度用尽"
        else:
            status = "备用" if active else "当前"
            active = True
        result.append(Balance(cert.alias, accounts.get(cert.alias), cert.daily_limit, usage.used,
                              usage.adjustment, usage.reserved, usage.remaining, status))
    return tuple(result)


_CHECKPOINT_KINDS = (
    "sh.notices", "sz.notices",
    "mairui.hsstock.financial.capital", "mairui.hscp.jnfh", "mairui.jj.jjgk",
    "ths.business", "eastmoney.business", "ths.industry", "ths.peers", "harvest.product",
    "chinaamc.nav", "harvest.nav", "huatai.nav", "southern.nav",
    "sh.etf.report", "sz.etf.report", "sh.etf.conversion", "sz.etf.conversion",
    exchange.SZ_CURRENT, exchange.SZ_ARCHIVE, exchange.SZ_SHARES,
)
_INDEX_NAMES = {
    "000001.SH": "上证指数",
    "399001.SZ": "深证成指",
    "399006.SZ": "创业板指",
    "000688.SH": "科创50",
}
_ACTIVE_STATUSES = frozenset({"queued", "running", "cancelling"})
_ATTENTION_STATUSES = frozenset({"partial", "failed", "quota_paused", "incomplete", "unconfirmed"})


@dataclass(frozen=True)
class UpdateRecord:
    job_id: int
    status: str
    completed: int
    total: int
    estimated_requests: int
    sent_requests: int
    reason: str | None
    retryable: bool
    target: str
    created_at: str
    updated_at: str
    title: str
    targets: tuple[str, ...]
    target_names: dict[str, str]
    cert_aliases: tuple[str, ...]
    matched_targets: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeleteResult:
    deleted_ids: tuple[int, ...]
    skipped_active_ids: tuple[int, ...] = ()


_STATUS_LABELS = {
    "queued": "排队中", "running": "更新中", "cancelling": "取消中",
    "succeeded": "已补入", "no_change": "无新增", "partial": "部分完成",
    "failed": "失败", "quota_paused": "额度暂停", "not_published": "尚未发布",
    "incomplete": "未完成", "cancelled": "已取消", "unconfirmed": "结果待确认",
}


def _is_security_sid(value: str) -> bool:
    return len(value) == 9 and value[:6].isdigit() and value[6:] in (".SH", ".SZ", ".BJ")


def _catalog_lookup(db: Connection) -> dict[str, tuple[str, str, str, str]]:
    """一次读取最新沪深目录的简称、拼音与别名，仅用于展示和按代码/名称检索记录。"""
    meta = {sid: (name, "", "", "") for sid, name in _INDEX_NAMES.items()}
    for row in db.execute(f"SELECT sid, name, pinyin, short_name, extended_name FROM ({CATALOG})"):
        meta[row["sid"]] = (
            row["name"] or "",
            row["pinyin"] or "",
            row["short_name"] or "",
            row["extended_name"] or "",
        )
    return meta


def _record_title(ticket: Receipt, work_items: list[dict], sids: tuple[str, ...], names: dict[str, str]) -> str:
    kinds = [w.get("kind") for w in work_items if isinstance(w, dict)]
    if "overview" in kinds:
        return "行情总览 · 指数/三市/绑定池"
    if kinds and all(k == "catalog" for k in kinds):
        targets = {w.get("target") for w in work_items}
        if targets == {"stock"}:
            return "沪深 A 股目录同步"
        if targets == {"etf"}:
            return "沪深 ETF 目录同步"
        return "沪深全市场目录同步"
    if kinds and all(k == "reports" for k in kinds):
        if len(work_items) == 1:
            t = str(work_items[0].get("target") or ticket.target)
            return f"定期报告加载 · {names.get(t, t)}"
        return f"观察池定期报告 · {len(work_items)} 只 ETF"
    if len(work_items) == 1:
        w = work_items[0]
        t = str(w.get("target") or ticket.target)
        label = names.get(t, t)
        if w.get("daily"):
            return f"单只更新 · {label}"
        if w.get("finance") or w.get("business") or w.get("peers"):
            return f"单只下载/补缺 · {label}"
        return f"单只更新 · {label}"
    if work_items and any(w.get("batch") for w in work_items):
        prefix = "批量日常更新" if all(w.get("daily") for w in work_items) else "批量历史补缺"
        return f"{prefix} · {len(sids) or len(work_items)} 只标的"
    if kinds and all(k == "etf" for k in kinds) and len(work_items) > 1:
        return f"观察池更新 · {len(sids) or len(work_items)} 只 ETF"
    return f"更新任务 · {names.get(ticket.target, ticket.target)}"


def records(db: Connection, *, query: str = "", status: str | None = None) -> list[UpdateRecord]:
    meta = _catalog_lookup(db)
    parents = db.execute(
        "SELECT job_id, scope FROM jobs WHERE kind='update' AND parent_id IS NULL ORDER BY job_id DESC"
    ).fetchall()
    if not parents:
        return []
    children: dict[int, list] = defaultdict(list)
    for row in db.execute(
        "SELECT parent_id, target, kind, status, reason, cert_alias FROM jobs WHERE parent_id IS NOT NULL ORDER BY job_id"
    ):
        children[row["parent_id"]].append(row)

    term = query.strip().casefold()
    clean_id = term[1:] if term.startswith("#") else term
    output: list[UpdateRecord] = []
    for parent_row in parents:
        pid = parent_row["job_id"]
        ticket = receipt(db, pid)
        if status == "active":
            if ticket.status not in _ACTIVE_STATUSES:
                continue
        elif status == "attention":
            if ticket.status not in _ATTENTION_STATUSES:
                continue
        elif status and ticket.status != status:
            continue

        work_items: list[dict] = []
        try:
            parsed = json.loads(parent_row["scope"])
            if isinstance(parsed, list):
                work_items = [w for w in parsed if isinstance(w, dict)]
        except ValueError:
            pass

        kids = children.get(pid, ())
        raw_targets: list[str] = []
        for w in work_items:
            t = w.get("target")
            if isinstance(t, str) and t:
                raw_targets.append(t)
        for c in kids:
            t = c["target"]
            if isinstance(t, str) and t:
                raw_targets.append(t)
        if _is_security_sid(ticket.target):
            raw_targets.insert(0, ticket.target)
        sids = tuple(dict.fromkeys(t for t in raw_targets if _is_security_sid(t)))
        names = {sid: meta[sid][0] for sid in sids if sid in meta and meta[sid][0]}
        certs = tuple(dict.fromkeys(c["cert_alias"] for c in kids if c["cert_alias"]))
        title = _record_title(ticket, work_items, sids, names)

        matched: tuple[str, ...] = ()
        if term:
            matched_list: list[str] = []
            for sid in sids:
                info = meta.get(sid, ("", "", "", ""))
                haystack = f"{sid} {sid[:6]} {' '.join(info)}".casefold()
                if term in haystack:
                    matched_list.append(sid)
            for c in kids:
                ct = c["target"] or ""
                if _is_security_sid(ct) and ct not in matched_list:
                    child_text = f"{ct} {c['kind'] or ''} {c['reason'] or ''} {c['cert_alias'] or ''}".casefold()
                    if term in child_text:
                        matched_list.append(ct)
            matched = tuple(matched_list)
            parent_text = " ".join((
                f"#{ticket.job_id}", str(ticket.job_id), ticket.target, title,
                _STATUS_LABELS.get(ticket.status, ticket.status),
                ticket.reason or "", " ".join(certs),
                " ".join(f"{c['target'] or ''} {c['kind'] or ''} {c['reason'] or ''}" for c in kids),
            )).casefold()
            if not matched and term not in parent_text and clean_id != str(ticket.job_id):
                continue

        output.append(UpdateRecord(
            job_id=ticket.job_id,
            status=ticket.status,
            completed=ticket.completed,
            total=ticket.total,
            estimated_requests=ticket.estimated_requests,
            sent_requests=ticket.sent_requests,
            reason=ticket.reason,
            retryable=ticket.retryable,
            target=ticket.target,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            title=title,
            targets=sids,
            target_names=names,
            cert_aliases=certs,
            matched_targets=matched,
        ))
    return output


def delete_records(db: Connection, job_ids: Sequence[int]) -> DeleteResult:
    """删除已结束的更新日志，保留增量查缺所需检查点，不删除业务事实与额度账本。"""
    unique_ids: list[int] = []
    for raw in job_ids:
        if type(raw) is not int or raw <= 0 or raw > 2**63 - 1:
            raise ValueError("任务编号必须为有效正整数")
        if raw not in unique_ids:
            unique_ids.append(raw)
    if not unique_ids:
        raise ValueError("请至少选择一条更新记录")

    placeholders = ",".join("?" for _ in _CHECKPOINT_KINDS)
    deleted: list[int] = []
    skipped_active: list[int] = []
    for pid in unique_ids:
        row = db.execute(
            "SELECT status FROM jobs WHERE job_id=? AND kind='update' AND parent_id IS NULL",
            (pid,),
        ).fetchone()
        if row is None:
            continue
        has_active_child = db.execute(
            """SELECT 1 FROM jobs WHERE parent_id=?
               AND (status IN ('queued','running') OR reserved_cert IS NOT NULL) LIMIT 1""",
            (pid,),
        ).fetchone()
        if row["status"] in ("queued", "running") or has_active_child:
            skipped_active.append(pid)
            continue

        # 保留目录覆盖起点、深交所归档分界与已成功核对的公告/股本/分红/档案/报告检查点，
        # 避免删除日志后触发重复拉取或产生上市前假缺口；剥离父单关系与可重试标记使其不再出现在日志与待补异常中。
        db.execute(
            f"""UPDATE jobs SET parent_id=NULL, retry_of=NULL, retryable=0
                WHERE parent_id=? AND json_valid(scope) AND (
                    scope LIKE '%"available_from"%'
                    OR scope LIKE '%"archive_date"%'
                    OR (status IN ('succeeded','no_change') AND kind IN ({placeholders}))
                )""",
            (pid, *_CHECKPOINT_KINDS),
        )
        db.execute("UPDATE jobs SET retry_of=NULL WHERE parent_id=?", (pid,))
        db.execute("DELETE FROM jobs WHERE parent_id=?", (pid,))
        db.execute("DELETE FROM jobs WHERE job_id=? AND kind='update' AND parent_id IS NULL", (pid,))
        deleted.append(pid)

    if not deleted:
        if skipped_active:
            raise ValueError("排队中或运行中的任务不可删除，请先取消")
        raise ValueError("未找到可删除的更新记录")
    return DeleteResult(tuple(deleted), tuple(skipped_active))


def details(db: Connection, parent: int) -> list[dict]:
    meta = _catalog_lookup(db)
    rows = []
    for row in db.execute("""SELECT job_id,kind,target,scope,status,reason,completed,total,
        estimated_requests,sent_requests,cert_alias,retry_of,retryable,bypass_failure_cache,created_at,updated_at
        FROM jobs WHERE parent_id=? ORDER BY job_id""", (parent,)):
        item = dict(row)
        info = meta.get(item["target"])
        item["target_name"] = info[0] if info and info[0] else None
        rows.append(item)
    return rows
