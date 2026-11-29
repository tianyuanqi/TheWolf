"""美债单份原件保留；事实和来源身份不改写，释放记录留在现有不可变账本。"""
from __future__ import annotations

from pathlib import Path
import sqlite3

from pmi.market_data.storage import Database
from pmi.market_data.storage.database import digest, identifier, now, fsync_directory
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.journals import Journals
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.observations import observation
from .model import DOMAIN, SourceFile, YieldError

KEY = digest('treasury-single-original-v1')


def owned(connection: sqlite3.Connection) -> set[str]:
    """只识别仅被美债来源使用的对象；共享价格、事件或其他文档的对象不得释放。"""
    return {r[0] for r in connection.execute('''SELECT DISTINCT s.object_id FROM source_observation s
        WHERE s.domain_id=? AND s.source='US Treasury'
        AND NOT EXISTS(SELECT 1 FROM source_observation x WHERE x.object_id=s.object_id AND x.domain_id<>?)
        AND NOT EXISTS(SELECT 1 FROM source_price_binding x WHERE x.object_id=s.object_id)
        AND NOT EXISTS(SELECT 1 FROM event x WHERE x.source_id=s.object_id)
        AND NOT EXISTS(SELECT 1 FROM document_original x WHERE x.original_id=s.object_id
            AND NOT EXISTS(SELECT 1 FROM source_observation y WHERE y.domain_id=? AND y.metadata=x.document_id))''',
        (DOMAIN, DOMAIN, DOMAIN))}


def read(connection: sqlite3.Connection) -> dict:
    """返回已获策略释放的对象；空策略继续要求所有原件存在，损坏记录绝不豁免。"""
    _, value = Journals(connection, DOMAIN).read(KEY)
    if value is None:
        return {'policy': 'treasury-single-original-v1', 'latest': None, 'released': {}}
    if (value.get('policy') != 'treasury-single-original-v1' or not isinstance(value.get('released'), dict)
            or not set(value['released']) <= owned(connection)):
        raise YieldError('美债原件保留记录不合法')
    if value.get('latest') is not None:
        identifier(value['latest'])
        if value['latest'] not in owned(connection) or value['latest'] in value['released']:
            raise YieldError('美债最新原件身份不合法')
    for identity, record in value['released'].items():
        identifier(identity)
        if record.get('reason') not in ('replaced', 'not_backed_up') or not record.get('at'):
            raise YieldError('美债原件释放原因缺失')
    return value


def write(connection: sqlite3.Connection, value: dict) -> None:
    """租约和事务由调用者持有；保留完整旧策略，不删除来源引用。"""
    journals = Journals(connection, DOMAIN)
    previous, old = journals.read(KEY)
    if value != old:
        journals.write(KEY, value, previous)


def omit_from_backup(database: Database) -> set[str]:
    """仅修改新建备份副本，明示美债原件未备份；其他领域不能进入豁免。"""
    with database.writer(), database.transaction() as connection:
        identities = owned(connection)
        if not identities:
            return set()
        value = read(connection)
        value['latest'] = None
        for identity in identities:
            value['released'][identity] = {'reason': 'not_backed_up', 'at': now()}
        write(connection, value)
    return identities


def rotate(database: Database, source: SourceFile, *, allowed_release: set[str] | None = None) -> dict:
    """新文件必须已经通过本轮校验；事务登记后才清理同库美债旧对象，失败可续跑。"""
    with database.writer() as connection:
        if allowed_release is not None and owned(connection) - {source.sha256} != allowed_release:
            raise YieldError('首次清理对象已变化，未超出确认清单执行')
        with database.transaction():
            identity = Originals(database).put(source.raw, 'application/xml' if source.format == 'xml' else 'text/csv')
            meta = source.metadata()
            doc = Documents(connection).put(meta)
            connection.execute('INSERT OR IGNORE INTO document_original VALUES(?,?)', (doc, identity))
            observation(connection, DOMAIN, doc, meta)
            if identity not in owned(connection):
                raise YieldError('最新原件与其他领域共享，不能执行美债单文件轮替')
            value = read(connection)
            value['latest'] = identity
            value['released'].pop(identity, None)
            for old in owned(connection) - {identity}:
                if old not in value['released']:
                    # 只核原字节身份，不把旧金融值再与最新文件比较。
                    Originals(database).get(old)
                    value['released'][old] = {'reason': 'replaced', 'at': now()}
            write(connection, value)
        removed = []
        for old in value['released']:
            path = database.root / 'objects' / old
            if path.exists():
                Originals(database).get(old)
                path.unlink()
                removed.append(old)
        fsync_directory(database.root / 'objects')
        return {'latest': identity, 'removed': removed, 'historical_replay_available': False}
