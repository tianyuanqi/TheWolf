"""观察池仅保存成员关系。写入由调用方放在一个短事务内。"""

from collections import defaultdict
from dataclasses import dataclass
from sqlite3 import Connection

from pmi.sources.fields import symbol

from .etf import DEFAULT_CORE_ETFS


@dataclass(frozen=True)
class FlowPool:
    pool_id: int
    name: str
    is_home: bool
    members: tuple[str, ...]


def pools(db: Connection) -> list[FlowPool]:
    """按展示顺序读取全部池，包括尚未添加成员的空池。"""
    members = defaultdict(list)
    for row in db.execute("SELECT pool_id, code||'.'||market FROM flow_pool_members ORDER BY pool_id,market,code"):
        members[row[0]].append(row[1])
    return [FlowPool(r[0], r[1], bool(r[2]), tuple(members[r[0]])) for r in db.execute(
        "SELECT pool_id,name,is_home FROM flow_pools ORDER BY sort_order,pool_id")]


def select(items: list[FlowPool], pool_id: int | None) -> FlowPool:
    for pool in items:
        if (pool.is_home if pool_id is None else pool.pool_id == pool_id):
            return pool
    raise ValueError("观察池不存在")


def targets(db: Connection, pool_id: int | None) -> tuple[str, ...]:
    members = select(pools(db), pool_id).members
    if not members:
        raise ValueError("当前观察池暂无成员")
    return members


def in_any_pool(db: Connection, sid: str) -> bool:
    """默认种子和当前任一池成员均可在没有目录时按代码查询或更新。"""
    code, market = symbol(sid)
    return sid in DEFAULT_CORE_ETFS or db.execute(
        "SELECT 1 FROM flow_pool_members WHERE market=? AND code=? LIMIT 1", (market, code)).fetchone() is not None


def pools_for_security(db: Connection, sid: str) -> list[FlowPool]:
    """按证券反查所属观察池（复用 flow_pool_members_security 索引）。"""
    code, market = symbol(sid)
    ids = {r[0] for r in db.execute(
        "SELECT pool_id FROM flow_pool_members WHERE market=? AND code=?", (market, code))}
    if not ids:
        return []
    return [pool for pool in pools(db) if pool.pool_id in ids]


def _name(items: list[FlowPool], name: str, pool_id: int | None = None) -> str:
    name = name.strip()
    if not name:
        raise ValueError("观察池名称不能为空")
    if any(p.name == name and p.pool_id != pool_id for p in items):
        raise ValueError("观察池名称已存在")
    return name


def _members(db: Connection, pool_id: int, before: tuple[str, ...], members: list[str], now: str) -> None:
    """仅增删变动的关系，保留未移出成员的原加入时间。"""
    previous, current = set(before), set(members)
    for sid in current - previous:
        code, market = symbol(sid)
        if db.execute("SELECT 1 FROM stock_catalog WHERE market=? AND code=?", (market, code)).fetchone():
            raise ValueError("观察池仅支持 ETF")
        db.execute("INSERT INTO flow_pool_members VALUES (?,?,?,?)", (pool_id, market, code, now))
    for sid in previous - current:
        db.execute("DELETE FROM flow_pool_members WHERE pool_id=? AND code=? AND market=?", (pool_id, *symbol(sid)))


def create(db: Connection, now: str, name: str, members: list[str]) -> FlowPool:
    """新池排在末尾，不改变首页绑定。"""
    name = _name(pools(db), name)
    pool_id = db.execute("""INSERT INTO flow_pools(name,sort_order,created_at,updated_at)
                            SELECT ?,coalesce(max(sort_order),-1)+1,?,? FROM flow_pools""", (name, now, now)).lastrowid
    _members(db, pool_id, (), members, now)
    return select(pools(db), pool_id)


def update(db: Connection, now: str, pool_id: int, *, name: str | None = None,
           members: list[str] | None = None) -> FlowPool:
    items = pools(db)
    pool = select(items, pool_id)
    name = pool.name if name is None else _name(items, name, pool_id)
    if members is not None:
        _members(db, pool_id, pool.members, members, now)
    db.execute("UPDATE flow_pools SET name=?,updated_at=? WHERE pool_id=?", (name, now, pool_id))
    return select(pools(db), pool_id)


def set_home(db: Connection, now: str, pool_id: int) -> list[FlowPool]:
    """确认目标存在后先解除旧绑定，再指定新首页。"""
    items = pools(db)
    if select(items, pool_id).is_home:
        return items
    db.execute("UPDATE flow_pools SET is_home=0,updated_at=? WHERE is_home=1", (now,))
    db.execute("UPDATE flow_pools SET is_home=1,updated_at=? WHERE pool_id=?", (now, pool_id))
    return pools(db)


def delete(db: Connection, now: str, pool_id: int) -> list[FlowPool]:
    """只级联成员关系，删除绑定池时在同一事务内回退到首个剩余池。"""
    items = pools(db)
    pool = select(items, pool_id)
    if len(items) == 1:
        raise ValueError("至少保留一个观察池")
    db.execute("DELETE FROM flow_pools WHERE pool_id=?", (pool_id,))
    if pool.is_home:
        first = next(p for p in items if p.pool_id != pool_id)
        db.execute("UPDATE flow_pools SET is_home=1,updated_at=? WHERE pool_id=?", (now, first.pool_id))
    return pools(db)
