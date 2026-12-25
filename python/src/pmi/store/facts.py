"""八类事实共用的追加与回看。按来源分别取版本，来源选择由调用方负责。"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import get_type_hints

from .database import beijing
from .originals import Original


@dataclass(frozen=True)
class FactKey:
    """所属日指交易日、报告期末或事件生效日。按表补齐标的和分项。"""

    market: str
    as_of_date: date
    code: str | None = None
    kind: str | None = None
    item: str | None = None
    metric: str | None = None


@dataclass(frozen=True, kw_only=True)
class Prices:
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    amount_yuan: Decimal | None = None


@dataclass(frozen=True, kw_only=True)
class StockPrice(Prices):
    previous_close: Decimal | None = None
    volume_lots: Decimal | None = None
    sf: int | None = None


@dataclass(frozen=True, kw_only=True)
class StockCapital:
    total_shares: Decimal | None = None
    tradable_a_shares: Decimal | None = None
    restricted_shares: Decimal | None = None


@dataclass(frozen=True, kw_only=True)
class StockFinance:
    value: Decimal | None = None
    unit: str | None = None
    text_value: str | None = None
    disclosure_url: str | None = None


@dataclass(frozen=True, kw_only=True)
class StockSupplement:
    value: Decimal | None
    unit: str | None
    batch_id: str | None = None
    report_date: date | None = None


@dataclass(frozen=True, kw_only=True)
class EtfDaily(Prices):
    reference_price: Decimal | None = None
    volume_shares: Decimal | None = None
    total_shares: Decimal | None = None
    unit_nav: Decimal | None = None
    cumulative_nav: Decimal | None = None
    assets_yuan: Decimal | None = None
    conversion_ratio: Decimal | None = None
    dividend_per_share: Decimal | None = None
    currency: str | None = None


@dataclass(frozen=True, kw_only=True)
class EtfReport:
    value: Decimal | None = None
    unit: str | None = None
    text_value: str | None = None
    disclosure_url: str | None = None


@dataclass(frozen=True, kw_only=True)
class IndexPrice(Prices):
    volume: Decimal | None = None
    volume_unit: str | None = None


@dataclass(frozen=True, kw_only=True)
class MarketTurnover:
    amount_yuan: Decimal


Fact = (
    StockPrice | StockCapital | StockFinance | StockSupplement
    | EtfDaily | EtfReport | IndexPrice | MarketTurnover
)

# SQL 表名和列名只来自本模块，外部输入一律绑定为参数。
_TABLES = {
    StockPrice: ("stock_daily_price", ("code",)),
    StockCapital: ("stock_capital", ("code",)),
    StockFinance: ("stock_finance_fact", ("code", "kind", "item")),
    StockSupplement: ("stock_supplement", ("code", "kind", "item", "metric")),
    EtfDaily: ("etf_daily_fact", ("code", "kind")),
    EtfReport: ("etf_report_fact", ("code", "kind", "item", "metric")),
    IndexPrice: ("index_daily_price", ("code",)),
    MarketTurnover: ("market_turnover", ()),
}
_FIELD_TYPES = {model: get_type_hints(model) for model in _TABLES}


def _identity(model: type[Fact], key: FactKey, source: str) -> tuple[str, str, dict[str, str]]:
    """限制到一条事实的完整身份，避免同日不同指标相互覆盖。"""
    table, expected = _TABLES[model]
    if type(key.as_of_date) is not date:
        raise ValueError("所属日必须是日期")
    parts = {"market": key.market, "source": source, "as_of_date": key.as_of_date.isoformat()}
    for name in ("code", "kind", "item", "metric"):
        value = getattr(key, name)
        if name in expected:
            parts[name] = value
        elif value is not None:
            raise ValueError(f"该表不按 {name} 区分事实")
    if any(not isinstance(v, str) or not v.strip() for v in parts.values()):
        raise ValueError("事实身份不完整")
    where = " AND ".join(f"{name} = :{name}" for name in parts)
    return table, where, parts


def _values(fact: Fact) -> dict[str, str | int | None]:
    """Decimal 直接转文本，禁止浮点、非有限数和以零填空。"""
    values = {}
    for name, field_type in _FIELD_TYPES[type(fact)].items():
        value = getattr(fact, name)
        if value is not None and field_type in (Decimal, Decimal | None):
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError(f"{name} 必须是有限 Decimal")
            value = format(value, "f")
        elif isinstance(value, date):
            value = value.isoformat()
        values[name] = value
    return values


def latest(
    db: sqlite3.Connection,
    model: type[Fact],
    key: FactKey,
    *,
    source: str,
    cutoff: date | datetime | None = None,
) -> sqlite3.Row | None:
    """取指定来源的最新版本。日期按北京日终，精确时刻按实际披露时间。

    先按披露时间选版，同一时刻按版本号选。全部未知时仅无截止查询取最大版本。
    未知披露时间不进入历史回看。只有日期的披露到当日收盘后才可见。
    """
    table, where, params = _identity(model, key, source)
    if isinstance(cutoff, datetime):
        local = beijing(cutoff)
        where += " AND published_at <= :cutoff"
        params["cutoff"] = local.isoformat(timespec="microseconds")
        if local.time() <= time(15):
            where += " AND published_at <> :today"
            params["today"] = local.date().isoformat()
    elif cutoff is not None:
        where += " AND substr(published_at, 1, 10) <= :cutoff"
        params["cutoff"] = cutoff.isoformat()
    return db.execute(
        f"""SELECT * FROM {table} WHERE {where}
            ORDER BY published_at DESC NULLS LAST, version DESC LIMIT 1""",
        params,
    ).fetchone()


def append(
    db: sqlite3.Connection,
    key: FactKey,
    fact: Fact,
    *,
    original: Original,
    published_at: date | datetime | None,
) -> int:
    """在写事务内追加更正。相同披露与数值重放时复用已有版本。"""
    table, where, identity = _identity(type(fact), key, original.source)
    values = _values(fact)
    if isinstance(published_at, datetime):
        values["published_at"] = beijing(published_at).isoformat(timespec="microseconds")
    else:
        values["published_at"] = published_at.isoformat() if published_at else None
    # 重启后重放旧原件不能把已经更正的值再切回旧版。
    version = 1
    for previous in db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY version DESC", identity):
        if version == 1 or previous["original_id"] == original.original_id:
            if all(previous[k] == v for k, v in values.items()):
                return previous["version"]
        version = max(version, previous["version"] + 1)
    row = {
        **identity, **values,
        "version": version, "original_id": original.original_id,
        "fetched_at": beijing(original.fetched_at).isoformat(),
    }
    names = ", ".join(row)
    parameters = ", ".join(f":{name}" for name in row)
    db.execute(f"INSERT INTO {table} ({names}) VALUES ({parameters})", row)
    return version
