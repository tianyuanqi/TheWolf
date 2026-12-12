"""一次手动运行的盘后补数，各类行情共用原来的取数及本地库。"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from threading import Event
from uuid import uuid4

from . import index_series_update as series
from .close_results import UpdateResult, record_update, update_result
from .index_catalog import get_index
from .index_history_calendar import closed_window, missing_ranges
from .index_series_contract import source_url
from .index_series_fetch import FetchInterrupted, MAX_RESPONSE_BYTES, NetworkBudget
from .periodic_budget import Budget
from .storage import index_store
from .storage.database import CommitUncertain, Database, now
from .storage.tasks import task_writer


def update_index_daily(root: Path, codes: Sequence[str], *, clock: Callable[[], datetime], budget: NetworkBudget,
                       periodic_budget: Budget | None, stop: Event, guard: Callable[[], None]) -> UpdateResult:
    """所有获准指数都通过后，在同一事务发布行情和一条模块结果。"""
    database = Database(root)
    run_id = uuid4().hex
    indices = [get_index(code) for code in codes]

    def check() -> None:
        guard()
        if stop.is_set():
            raise FetchInterrupted("update_interrupted")

    check()
    with task_writer(root):
        lease = None
        current_name = ""
        try:
            window = closed_window(clock())
            gaps = {i.index_id: missing_ranges(window, index_store.published_dates(root, i)) for i in indices}
            if periodic_budget is not None:
                plan = []
                for index in indices:
                    for gap in gaps[index.index_id]:
                        plan.extend((source_url(index, source, gap), MAX_RESPONSE_BYTES) for source in index.sources)
                if plan:
                    lease = periodic_budget.begin(plan, target="index-daily:" + window.anchor_date, automatic=False)
                    budget = replace(budget, lease=lease)
            prepared, days = [], set()
            for index in indices:
                current_name = index.name
                check()
                if not gaps[index.index_id]:
                    continue
                saved = index_store.read_snapshot(root, index)
                state = {**index_store.idle_state(index), "job_id": uuid4().hex, "trigger": "manual", "started_at": now(),
                         "target_start": window.start, "target_end": window.end,
                         "previous_snapshot_id": saved["snapshot_id"] if saved else None}
                manifest, originals = series.candidate(root, index, window, saved, state, incremental=True,
                    fetch=series.fetch_bounded, budget=budget, stop=stop, guard=check, stage=None)
                prepared.append((index, state, manifest, originals))
                days.update(state["added_dates"])
            result = update_result(days)
            with database.transaction() as conn:
                for index, state, manifest, originals in prepared:
                    current_name = index.name
                    check()
                    completed = index_store.publish(root, index, window, manifest, originals, state, incremental=True)
                    index_store.save_status(root, index, completed)
                check()
                record_update(conn, run_id, "index_daily", codes, result)
        except CommitUncertain:
            if lease:
                lease.finish("periodic_unresolved_batch")
            raise
        except Exception as exc:
            reason = (current_name + "更新失败，" if current_name else "") + series.failure_reason(exc)
            result = update_result(reason=reason)
            try:
                guard()
                with database.transaction() as conn:
                    record_update(conn, run_id, "index_daily", codes, result)
            finally:
                if lease:
                    lease.finish("periodic_update_failed")
            return result
        if lease:
            lease.finish()
        return result


def run_after_close(market, module: str = "all") -> dict[str, UpdateResult]:
    """依次运行每种数据，一种失败时继续下一种。"""
    methods = {"index_daily": market.update_index_daily, "etf_shares": market.update_etf_shares,
               "stock_daily": market.update_stock_daily}
    selected = methods if module == "all" else {module: methods[module]}
    results = {}
    for name, update in selected.items():
        try:
            results[name] = update()
        except Exception:
            results[name] = update_result(reason="更新中断，本地未能确认这次的结果。")
    return results


def _command(configuration) -> int:
    parser = argparse.ArgumentParser(description="按本地配置手动补齐盘后行情")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--module", choices=("index_daily", "etf_shares", "stock_daily", "all"), default="index_daily")
    args = parser.parse_args()

    try:
        config = configuration(args.config)
        results = run_after_close(config.market_data, args.module)
        result = results if args.module == "all" else results[args.module]
        failed = any(item["result"] == "failed" for item in results.values())
    except (ValueError, OSError) as exc:
        result = update_result(reason=series.failure_reason(exc))
        failed = True
    print(json.dumps(result, ensure_ascii=False))
    return int(failed)


def main() -> int:
    from pmi.market_commands import configuration
    return _command(configuration)


if __name__ == "__main__":
    raise SystemExit(main())
