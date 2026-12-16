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

from . import index_series_update as series, run_log
from .close_results import UpdateResult, record_update, update_result
from .index_catalog import IndexDefinition, get_index
from .index_history_calendar import overview_window
from .overview_klines import price_plan
from .index_series_contract import Original, source_url
from .index_series_fetch import FetchInterrupted, MAX_RESPONSE_BYTES, NetworkBudget, PriceDatesPending
from .periodic_budget import Budget, ManualGrant
from .storage import index_store
from .storage.database import CommitUncertain, Database, now
from .storage.tasks import task_writer


def _price_plan(root: Path, indices: list[IndexDefinition], plans, grant: ManualGrant | None, *, dayk: bool):
    """已校验的原件和同一轮的滚动请求只需一份。旧授权仍按原始范围检查。"""
    retained, urls = {}, {}
    for index in indices:
        pairs = plans[index.index_id]
        if grant:
            spans = [span for span, _ in pairs]
            if not dayk and any(span.start < grant.first_day for span in spans):
                raise ValueError("manual_date_outside_grant")
            retained.update(index_store.unpublished_pairs(root, index, spans, dayk_plan=pairs if dayk else None))
        for span, sources in pairs:
            for source in sources:
                url = source_url(index, source, span)
                if url not in retained:
                    urls[url] = MAX_RESPONSE_BYTES
    return list(urls.items()), retained


def update_index_daily(root: Path, codes: Sequence[str], *, clock: Callable[[], datetime], budget: NetworkBudget,
                       periodic_budget: Budget | None, stop: Event, guard: Callable[[], None],
                       history=None) -> UpdateResult:
    """所有获准指数都通过后在同一事务发布。收盘日迟发时放锁，由手动总览稍后复查。"""
    database = Database(root)
    run_id = uuid4().hex
    indices = [get_index(code) for code in codes]

    def check() -> None:
        guard()
        if stop.is_set():
            raise FetchInterrupted("update_interrupted")

    check()
    grant = periodic_budget.options.manual if periodic_budget is not None else None
    with task_writer(root, cancel=stop if grant else None):
        lease = None
        current_name = ""
        asset = None
        stage = "plan"
        try:
            clicked = clock()
            window = history or overview_window(clicked)
            windows = {i.index_id: (overview_window(clicked, i.index_id, years=window.years) if window.years else window)
                       for i in indices}
            covered = {i.index_id: index_store.covered_dates(root, i, windows[i.index_id]) for i in indices}
            plans = {i.index_id: price_plan(i, windows[i.index_id], covered[i.index_id]) for i in indices}
            retained = {}
            if periodic_budget is not None:
                plan, retained = _price_plan(root, indices, plans, grant, dayk=bool(window.years))
                if plan or retained:
                    prefix = "manual-overview:index:" if grant else "index-daily:"
                    lease = periodic_budget.begin(plan, target=prefix + window.anchor_date, automatic=False)
                    budget = replace(budget, lease=lease)
            prepared, days = [], set()
            pending = None
            for index in indices:
                current_name, asset = index.name, index.index_id
                stage = "prices"
                check()
                window = windows[asset]
                gaps = [span for span, _ in plans[asset]]
                if not gaps and (not window.years or index_store.published_dates(root, index) == window.dates):
                    continue
                saved = index_store.read_snapshot(root, index)
                state = {**index_store.idle_state(index), "job_id": uuid4().hex, "trigger": "manual", "started_at": now(),
                         "target_start": window.start, "target_end": window.end,
                         "previous_snapshot_id": saved["snapshot_id"] if saved else None}
                run_log.event("prices.start", asset=asset, count=len(gaps),
                              first=gaps[0].start if gaps else window.start, last=gaps[-1].end if gaps else window.end)
                try:
                    manifest, originals = series.candidate(root, index, window, saved, state, incremental=True,
                        fetch=series.fetch_bounded, budget=budget, stop=stop, guard=check, stage=None, retained=retained)
                except PriceDatesPending as exc:
                    if not exc.defer(budget):
                        raise
                    # 其他指数的已取原件可先保留，但本轮不能切换任何一条价格。
                    pending = exc
                    run_log.event("prices.pending", asset=asset, last=window.end, error=exc)
                    continue
                run_log.event("validation.passed", asset=asset, kind="prices", count=len(state["added_dates"]))
                prepared.append((index, window, state, manifest, originals))
                days.update(state["added_dates"])
            if pending:
                raise pending
            result = update_result(days)
            stage = "save"
            with database.transaction() as conn:
                for index, window, state, manifest, originals in prepared:
                    current_name, asset = index.name, index.index_id
                    check()
                    completed = index_store.publish(root, index, window, manifest, originals, state, incremental=True)
                    index_store.save_status(root, index, completed)
                check()
                record_update(conn, run_id, "index_daily", codes, result)
            run_log.event("prices.saved", count=len(prepared), saved=len(days))
        except CommitUncertain as exc:
            run_log.event("prices.unconfirmed", stage=stage, asset=asset, error=exc)
            if lease:
                lease.finish("periodic_unresolved_batch")
            raise
        except Exception as exc:
            if isinstance(exc, PriceDatesPending) and exc.defer(budget):
                lease.finish("source_not_ready")
                raise
            run_log.event("prices.failed", stage=stage, asset=asset, error=exc)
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
