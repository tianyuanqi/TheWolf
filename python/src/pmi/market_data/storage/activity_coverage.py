"""补数前只看已验证发布的日期、价格绑定和量额缺失标记。"""
from __future__ import annotations

from sqlite3 import Connection

from .. import SnapshotError
from ..activity.model import ActivityError, MARKET
from ..index_history_calendar import FrozenWindow, from_manifest_window
from ..overview_policy import ACTIVITY_POLICY, BSE_OPEN, FIRST_SESSION, PRICE_POLICY
from .ranges import Ranges


def price_binding(reader: Ranges, series: str, window: FrozenWindow) -> tuple[str, tuple[str, ...]] | None:
    """仅复用校验已通过、观察属于当前版本且日历可完整重建的官方价格。"""
    head = reader.publications.head('price-v2', series)
    if not head:
        return None
    publication, observed = head[:2]
    member = reader.connection.execute("""SELECT observation_id,first_observation FROM publication_observation
        WHERE publication_id=? AND (observation_id=? OR first_observation=1) ORDER BY first_observation DESC""",
        (publication, observed)).fetchall()
    if not member or not member[0][1] or observed not in {row[0] for row in member}:
        raise SnapshotError('observation_membership_mismatch')
    receipt = reader.documents.get(member[0][0])
    if receipt['index_id'] != series or receipt['snapshot_id'] != publication:
        raise SnapshotError('observation_identity_mismatch')
    header = reader.header(publication, 'price-v2', series)
    if header['source_policy_version'] != PRICE_POLICY:
        return None
    dates = reader.dates(publication, 'price', series)
    bound = from_manifest_window({**header, 'calendar_dates': list(dates)})
    expected = tuple(day for day in window.dates if day >= FIRST_SESSION.get(series, ''))
    if bound.years != window.years or dates != expected:
        return None
    return publication, dates


# 当前行只引用发布时已重放过的逐日文档。按其实际指标投影查空值，不能跨版本按日期取值。
_ROW = """ FROM current_row r
    JOIN document d ON d.id=r.projection_id AND d.kind='activity-row'
    JOIN node_edge f ON f.parent=d.root """
_METRIC = """
    LEFT JOIN metric_projection p ON p.id=n.atom AND p.instrument_id=r.instrument_id AND p.trade_date=r.trade_date
    LEFT JOIN daily_metric m ON m.id=p.row_id AND m.metric=p.metric
    WHERE r.domain_id='activity' AND r.subject=? AND r.binding=? AND r.row_kind='activity'
        AND r.instrument_id=r.subject AND r.metric='' """


def all_present(connection: Connection, series: str, target: str, dates: tuple[str, ...]) -> bool:
    """核对逐交易日的两个指数指标或各市场所有分项。缺一项即回到完整补缺流程。"""
    if series != MARKET:
        query = """SELECT r.trade_date, count(m.value), count(DISTINCT p.metric)""" + _ROW + """
            LEFT JOIN node n ON n.id=f.child AND n.kind='metric'""" + _METRIC + """
            AND f.name IN ('volume','amount') AND p.metric=f.name
            GROUP BY r.trade_date ORDER BY r.trade_date"""
        rows = connection.execute(query, (series, target))
        return tuple(day for day, count, fields in rows if count == fields == 2) == dates
    query = """SELECT r.trade_date,market.name,items.atom,count(m.value)""" + _ROW + """
        JOIN node_edge market ON market.parent=f.child
        JOIN node items ON items.id=market.child AND items.kind='list'
        LEFT JOIN node_edge part ON part.parent=items.id
        LEFT JOIN node_edge item ON item.parent=part.child
        LEFT JOIN node n ON n.id=item.child AND n.kind='metric'""" + _METRIC + """
        AND f.name='components'
        GROUP BY r.trade_date,market.name,items.id ORDER BY r.trade_date,market.name"""
    actual = []
    for day, name, expected, count in connection.execute(query, (series, target)):
        if not count or count != int(expected):
            return False
        actual.append((day, name))
    return actual == [(day, name) for day in dates for name in ('bse', 'sse', 'szse')
                      if name != 'bse' or day >= BSE_OPEN]


def complete_header(reader: Ranges, series: str, target: str, pointer: dict, dates: tuple[str, ...]) -> dict | None:
    """先检查当前版本、观察归属和来源策略。只对整个窗口都齐全的版本走快速路径。"""
    from ..activity.three_market import HISTORY_MARKET_CALENDAR, POLICY
    identity = pointer['activity_id']
    head = reader.publications.head('activity', series, target)
    if not head or tuple(head[:2]) != (identity, pointer['observation_id']):
        raise ActivityError('activity_identity_mismatch')
    header = reader.header(identity, 'activity', series, for_view=True)
    if series == MARKET:
        if header['source_policy_version'] != POLICY or header['calendar_version'] != HISTORY_MARKET_CALENDAR:
            return None
    elif header['source_policy_version'] != ACTIVITY_POLICY:
        return None
    if reader.dates(identity, 'activity', series) != dates or not all_present(reader.connection, series, target, dates):
        return None
    return {**header, 'activity_id': identity, 'calendar_dates': dates}
