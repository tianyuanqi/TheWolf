"""退役深交所旧走势图在工作库中的可变入口，历史证据维持可回放。"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from time import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python/src"))

from pmi.managed_config import parse
from pmi.market_data.stock_lookup.price_update import price_status
from pmi.market_data.stock_lookup.repository import DOMAIN
from pmi.market_data.stock_lookup.sources import RETIRED_SZSE_CHART_PATH
from pmi.market_data.stock_lookup.szse import DAY_K_BASIS, REPORT_BASIS
from pmi.market_data.storage.database import StorageError, canonical, digest, fsync_directory, location
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals

SOURCE = "深交所证券历史行情（股票，所有交易方式合计）"
RETIRED_NOTE = "旧版个股走势图已停用，请手动下载深交所股票历史行情"
QUOTE = "api-prices:"
JOB = "api-job:"
INPUT = "report-input:"


def retired_quote(value):
    return value.get("data", {}).get("turnover_basis") == DAY_K_BASIS


def retired_url(value):
    if not isinstance(value, str):
        return False
    url = urlsplit(value)
    return url.scheme == "https" and url.hostname == "www.szse.cn" and url.path == RETIRED_SZSE_CHART_PATH


def candidates(store, c):
    """只从有明确口径标记或精确旧接口地址的活动引用生成清理清单。"""
    revisions = {}
    changes = {}
    quotes = {}
    old_objects = set()
    subject = {}
    for key, revision in c.execute("SELECT key,revision FROM state WHERE domain_id=? AND key GLOB 'api-prices:*'", (DOMAIN,)):
        value = Documents(c).get(revision)
        sid = key.removeprefix(QUOTE)
        if retired_quote(value):
            if value["data"].get("stock_id") != sid or value["data"].get("kind") != "prices" or not sid.endswith(".SZ"):
                raise StorageError("retired_chart_quote_identity_invalid")
            revisions[key] = revision
            changes[key] = None
            dates = [row["date"] for row in value["data"]["rows"]]
            subject[sid] = [min(dates), max(dates), len(dates)]
            old_objects.add(value["version"])
        else:
            quotes[sid] = value
    doc_ids = c.execute(
        """SELECT DISTINCT doc.id FROM node value
        JOIN node_edge basis ON basis.child=value.id AND basis.name='turnover_basis'
        JOIN node_edge data ON data.child=basis.parent AND data.name='data'
        JOIN document doc ON doc.root=data.parent WHERE value.atom=?""", (DAY_K_BASIS,))
    versions = {}
    for (doc_id,) in doc_ids:
        value = Documents(c).get(doc_id)
        sid, version = value["data"]["stock_id"], value["version"]
        if not sid.endswith(".SZ") or not retired_quote(value):
            raise StorageError("retired_chart_quote_identity_invalid")
        versions[version] = sid
    old_objects.update(versions)

    for key, revision in c.execute("SELECT key,revision FROM state WHERE domain_id=? AND key GLOB 'api-job:*'", (DOMAIN,)):
        value = Documents(c).get(revision)
        sid = key.removeprefix(JOB)
        for index, item in enumerate(value.get("materials", ())):
            if item["kind"] != "prices" or versions.get(item.get("object_id")) != sid:
                continue
            if value.get("lease", 0) > time():
                raise StorageError("retired_chart_stock_job_active")
            quote = quotes.get(sid, {})
            current = price_status(quote, None, value.get("price_day", "")) if quote else {}
            part = dict(item)
            part.update(current or dict(state="missing", coverage="partial", count=0, object_id=None,
                                        values=[], note=RETIRED_NOTE, period="现行报表待下载"))
            part["source"] = quote.get("source", SOURCE)
            updated = deepcopy(value)
            updated["materials"][index] = part
            if not current:
                updated.update(page_complete=False, summary=RETIRED_NOTE)
            revisions[key] = revision
            changes[key] = updated
            break

    for key, revision in c.execute("SELECT key,revision FROM state WHERE domain_id=? AND key GLOB 'price-gap:*'", (DOMAIN,)):
        sid = key.removeprefix("price-gap:")
        value = Documents(c).get(revision)
        if value["data"].get("turnover_basis") == DAY_K_BASIS:
            revisions[key] = revision
            changes[key] = None
        elif QUOTE + sid in changes and versions.get(value.get("base")) == sid:
            if value["data"].get("turnover_basis") != REPORT_BASIS:
                raise StorageError("retired_chart_progress_source_unknown")
            revisions[key] = revision
            changes[key] = dict(value, base=None)

    # 只遍历包含精确退役 URL 的文档树，避免扫描深交所正常行情报表的全部回执。
    active_inputs = c.execute(
        """WITH RECURSIVE related(id) AS (
           SELECT id FROM node WHERE kind='str' AND (atom=? OR atom GLOB ?)
           UNION SELECT node_edge.parent FROM node_edge JOIN related ON related.id=node_edge.child
        ) SELECT state.key, state.revision FROM state JOIN document ON document.id=state.revision
          JOIN related ON related.id=document.root WHERE state.domain_id=? AND state.key GLOB 'report-input:*'""",
        ("https://www.szse.cn" + RETIRED_SZSE_CHART_PATH,
         "https://www.szse.cn" + RETIRED_SZSE_CHART_PATH + "?*", DOMAIN))
    for key, revision in active_inputs:
        value = Documents(c).get(revision)
        files = value.get("files", ())
        retired = [ref for ref in files if retired_url(ref.get("url"))]
        if not retired:
            continue
        if len(retired) != len(files):
            raise StorageError("retired_chart_mixed_sources")
        revisions[key] = revision
        changes[key] = None
        old_objects.update(ref["object_id"] for ref in retired)
    assert set(revisions) == set(changes)
    store_id = c.execute("SELECT store_id FROM store_identity WHERE singleton=1").fetchone()[0]
    return dict(store_id=store_id, before=revisions, changes=changes, originals=sorted(old_objects), current_old=subject)


def summary(plan):
    counts = {
        "active_quotes_removed": sum(key.startswith(QUOTE) for key in plan["changes"]),
        "active_orders_rebound": sum(key.startswith(JOB) for key in plan["changes"]),
        "retired_source_receipts_removed": sum(key.startswith(INPUT) for key in plan["changes"]),
        "other_price_progress_changes": sum(key.startswith("price-gap:") for key in plan["changes"]),
        "immutable_originals_retained": len(plan["originals"]),
    }
    return {"fingerprint": digest(plan), **counts, "current_old": plan["current_old"]}


def apply(store, expected, recovery):
    """同一写事务重核对，恢复点耐久落盘后才提交。"""
    original_pool = Originals(store.db)
    with store.transaction() as c:
        plan = candidates(store, c)
        if digest(plan) != expected or not plan["before"]:
            raise StorageError("retired_chart_plan_changed")
        for oid in plan["originals"]:
            original_pool.get(oid)
        after = {}
        for key, value in sorted(plan["changes"].items()):
            if value is None:
                c.execute("DELETE FROM state WHERE domain_id=? AND key=? AND revision=?", (DOMAIN, key, plan["before"][key]))
                after[key] = None
            else:
                after[key] = store.write(c, key, value)
        if c.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise StorageError("retired_chart_existing_foreign_key_violation")
        manifest = {"store_id": plan["store_id"], "before": plan["before"], "after": after,
                    "originals": plan["originals"], "fingerprint": expected}
        directory = recovery.parent
        location(directory, directory=True)
        fd = os.open(recovery, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(canonical(manifest))
            out.flush()
            os.fsync(out.fileno())
        fsync_directory(directory)
    return summary(plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--apply", metavar="FINGERPRINT")
    parser.add_argument("--recovery", type=Path)
    args = parser.parse_args()
    if bool(args.apply) != bool(args.recovery):
        parser.error("--apply 与 --recovery 必须同时提供")
    _, config, _ = parse(args.config.read_text(), ROOT, fixed_ports=True)
    lookup = config.market_data._stock_lookup
    try:
        if args.apply:
            result = apply(lookup.store, args.apply, args.recovery)
        else:
            with lookup.store.db.read() as c:
                result = summary(candidates(lookup.store, c))
        print(json.dumps(result, ensure_ascii=False))
    finally:
        lookup.close()


if __name__ == "__main__":
    main()
