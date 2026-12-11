"""盘后更新的返回值与同库更新记录。"""
from __future__ import annotations

from collections.abc import Iterable
import json
import sqlite3
from typing import Literal, TypedDict

from .storage.database import now
from .storage.schema import UPDATE_RECORD_SCHEMA


class UpdateResult(TypedDict):
    updated_dates: list[str]
    result: Literal["success", "no_new_data", "failed"]
    failure_reason: str | None


def price_download_summary(target: str | None, recent: str, missing: Iterable[str] | None) -> str:
    """只描述该单目标日和目标日之前已核对的行情，不把缓存计为本次新增。"""
    if not target:
        return "近期行情 · 这笔记录未注明目标收盘日\n历史行情 · 覆盖待核实"
    history = "覆盖待核实"
    if missing is not None:
        gaps = sorted({on for on in missing if on < target})
        if gaps:
            span = gaps[0] if len(gaps) == 1 else f"{gaps[0]} 至 {gaps[-1]}"
            history = f"待补 {len(gaps)} 个交易日（{span}）"
        else:
            history = "已核对区间内无缺日"
    return f"近期行情 · 目标收盘日 {target} {recent}\n历史行情 · {history}"


def update_result(days: Iterable[str] = (), reason: str | None = None) -> UpdateResult:
    dates = sorted(set(days))
    return {"updated_dates": dates, "result": "failed" if reason else "success" if dates else "no_new_data",
            "failure_reason": reason}


def record_update(connection: sqlite3.Connection, run_id: str, module: str, subjects: Iterable[str], result: UpdateResult) -> None:
    # 旧工作库只在显式更新时增加此表，普通页面读取不改库。
    connection.execute(UPDATE_RECORD_SCHEMA)
    connection.execute("INSERT INTO data_update_record VALUES(?,?,?,?,?,?,?)",
                       (run_id, module, json.dumps(list(subjects)), now(), json.dumps(result["updated_dates"]),
                        result["result"], result["failure_reason"]))


def etf_failure_reason(error: Exception) -> str:
    code = getattr(error, "code", str(error))
    if code in {"etf_update_disabled", "etf_disabled"}:
        return "当前配置没有开放 ETF 份额更新。"
    if code in {"etf_budget_exhausted", "etf_request_not_authorized", "etf_grant_expired", "etf_grant_not_initialized"}:
        return "这次补份额的日期、基金或请求数超出了现有取数授权。"
    if code == "etf_source_day_missing":
        return "上交所没有返回应有日期的份额，请核对上市日和来源覆盖。"
    if code in {"etf_source_identity_mismatch", "etf_source_date_mismatch"}:
        return "上交所返回的基金代码或份额日期与本次请求对不上。"
    if code == "etf_listing_conflict":
        return "这只基金的上市资料与已有记录对不上，请核对上市日。"
    if code == "etf_listing_missing":
        return "本地资料还不能确定基金的上市日，已保留原份额。"
    if code in {"etf_busy", "etf_unresolved_operation", "periodic_busy"}:
        return "本地还有一笔更新没结束。"
    return "ETF 份额未能从来源核实或保存到本地库。"
