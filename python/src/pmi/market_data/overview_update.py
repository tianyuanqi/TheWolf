"""总览一次显式补数。固定点击时已收盘日，依次核对价格、配套量额及三市成交额。"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import uuid4

from . import run_log
from .activity.model import ActivityError, MARKET
from .after_close import update_index_daily
from .index_catalog import get_index, OVERVIEW_IDS
from .index_history_calendar import SHANGHAI, from_manifest_window, overview_window
from .index_series_fetch import PriceDatesPending
from .index_series_update import failure_reason


# 只用于手动单已收到合规回复、但尚缺收盘日的情形。传输失败仍走原来的短退避。
_RECHECK_SECONDS = (10, 30, 120, 300, 900, 1800)


def _wait_for_close(coordinator, until: datetime, day: str, round_no: int, kind: str, progress) -> None:
    """当前批次已结算并放锁。等待仍属于本次点击，服务停止时立即退出。"""
    now = coordinator.budget.clock().astimezone(SHANGHAI)
    delay = min(_RECHECK_SECONDS[min(round_no, len(_RECHECK_SECONDS) - 1)], (until - now).total_seconds())
    if delay <= 0:
        return
    next_at = now + timedelta(seconds=delay)
    label = '行情' if kind == 'prices' else '量额'
    progress(f'等待来源发布 {day} {label}，{next_at:%H:%M:%S} 复查')
    run_log.event('overview.wait', kind=kind, last=day, attempt=round_no+1, wait_ms=round(delay*1000))
    if coordinator.stop.wait(delay):
        coordinator._check()


def _activity(market, coordinator, series, window, config_id, instance, progress):
    runtime, budget = market._activity_runtime, coordinator.budget
    target, key = window.anchor_date, 'anchor_date'
    if window.years and runtime.complete_window(series, window):
        return 'no_new_data', '已覆盖至 ' + window.end
    price = None
    if series != MARKET:
        saved = market.read_daily(series)
        if not saved or saved['format'] != 'v2':
            raise ActivityError('price_binding_unverifiable')
        price = saved['snapshot']
        target, key = price['snapshot_id'], 'price_snapshot_id'
        bound = from_manifest_window(price)
        if bound.end != window.end:
            raise ActivityError('price_binding_unverifiable')
        window = bound
    current = runtime.current(series, target)
    if current and not current['missing_dates'] and current['coverage_end'] == window.end and (
            not window.years or current['coverage_start'] == window.start):
        return 'no_new_data', '已覆盖至 ' + window.end
    plan = runtime.network_plan(series, window, refresh_missing=True, price=price,
                                first_day=window.natural_start if window.years else budget.options.manual.first_day)
    lease = budget.begin(plan, target='manual-overview:activity:' + series, automatic=False, cancel=coordinator.stop)
    reason = 'periodic_unresolved_batch'
    try:
        result = runtime.start(series, uuid4().hex, {key: target,
            'expected_activity_id': current['activity_id'] if current else None}, config_id, instance,
            lease=lease, overview_window=window, progress=progress)
        reason = None if result['state'] == 'completed' else 'periodic_update_failed'
    except ActivityError:
        reason = 'periodic_update_failed'
        raise
    finally:
        lease.finish(reason)
    if reason:
        raise ActivityError(result['reason'] or reason)
    saved = runtime.current(series, target)
    if not saved or saved['activity_id'] != result['activity_id'] or saved['coverage_end'] != window.end:
        run_log.event("activity.unconfirmed", stage="save", asset=series)
        return 'failed', '暂时无法确认保存结果，请重新读取本地数据。'
    if saved['missing_dates']:
        gaps = saved['missing_dates']
        run_log.event("activity.incomplete", asset=series, first=gaps[0], last=gaps[-1], count=len(gaps))
        # 多日回复先按价格原件逐行核验并保存。只在确有末日缺行时继续，不重发已齐的日期。
        if (not window.years and gaps == [window.end] and series != MARKET and get_index(series).provider == 'cnindex'
                and runtime.network_plan(series, window, refresh_missing=True, first_day=window.natural_start if window.years else budget.options.manual.first_day)):
            raise ActivityError('close_not_ready')
        return 'failed', f'仍缺 {len(gaps)} 个交易日，最近缺少 {gaps[-1]}。'
    return 'success', '已更新至 ' + saved['coverage_end']


def run(market, coordinator, config_id, instance, progress):
    """冻结点击日。等候收盘数据时先完成互不依赖的项目，只对尚缺的部分再立出站计划。"""
    budget = coordinator.budget
    now = budget.clock()
    window = overview_window(now)
    # 这是一次手动任务的等待终点，不假定来源在固定时刻发布。
    until = datetime.fromisoformat(window.end + 'T10:00:00').replace(tzinfo=SHANGHAI) + timedelta(days=1)

    def check_activity(series: str) -> bool:
        name = '沪深北三市成交额' if series == MARKET else get_index(series).name + '量额'
        progress('正在核对' + name)
        coordinator._check()
        run_log.event("activity.start", asset=series, first=window.start, last=window.end)
        try:
            state, message = _activity(market, coordinator, series, window, config_id, instance, progress)
        except (ValueError, OSError) as error:
            if isinstance(error, ActivityError) and error.code == 'close_not_ready' and budget.clock() < until:
                return False
            run_log.event("activity.failed", asset=series, error=error)
            state, message = 'failed', failure_reason(error)
        run_log.event("activity.end", asset=series, state=state, last=window.end)
        progress(name, state, message, [])
        return True

    market_done = False
    round_no = 0
    while True:
        coordinator._check()
        progress('正在核对四指数行情')
        defer = window.end if budget.clock() < until else None
        try:
            price = update_index_daily(market._root, OVERVIEW_IDS, clock=lambda: now,
                budget=replace(market._series_budget, defer_close=defer),
                periodic_budget=budget, stop=coordinator.stop, guard=market.check_write_paths, history=window)
            break
        except PriceDatesPending:
            if not market_done:
                market_done = check_activity(MARKET)
            _wait_for_close(coordinator, until, window.end, round_no, 'prices', progress)
            round_no += 1

    dates = price['updated_dates']
    message = price['failure_reason'] or (f'补齐 {len(dates)} 个交易日，{dates[0]} 至 {dates[-1]}'
                                          if dates else '已覆盖至 ' + window.end)
    progress('四指数行情', price['result'], message, dates)
    remaining = list(OVERVIEW_IDS) if price['result'] != 'failed' else []
    if not market_done:
        remaining.append(MARKET)
    round_no = 0
    while remaining:
        remaining = [series for series in remaining if not check_activity(series)]
        if remaining:
            _wait_for_close(coordinator, until, window.end, round_no, 'volume', progress)
            round_no += 1
