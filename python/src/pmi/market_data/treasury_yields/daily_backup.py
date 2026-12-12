"""日备份、周恢复验证；仅返回超额清单，不自动删除历史备份。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
from typing import Callable
from uuid import uuid4

from pmi.market_data.storage import Database
from pmi.market_data.storage.database import digest, location
from pmi.market_data.storage.integrity import Integrity
from pmi.market_data.storage.validation import check_all
from .cli import _backup_tool
from .daily_state import State, SHANGHAI, week_slot, atomic_json
from .model import YieldError


def fingerprints(database: Database) -> dict:
    """读取当前库指纹，防备份后其他工作改变基线；不写维护记录。"""
    with database.read() as connection:
        return _backup_tool().logical_fingerprints(connection)


def rotation_candidates(records: list[dict]) -> list[str]:
    """保留最近7个备份日及最近4个有备份周的首份；只列候选、不删除。"""
    good = sorted((r for r in records if r.get('passed')), key=lambda r: r['created_at'])
    days, weeks = {}, {}
    for record in good:
        days[record['day']] = record['path']
        weeks.setdefault(record['week'], record['path'])
    keep = {days[k] for k in sorted(days)[-7:]} | {weeks[k] for k in sorted(weeks)[-4:]}
    return [r['path'] for r in good if r['path'] not in keep]


class Protection:
    """备份和恢复都使用既有SQLite工具；失败不写事实、不清理原件。"""

    def __init__(self, state: State, parent: Path, clock: Callable[[], datetime]):
        location(parent, directory=True)
        for other in (state.root, state.database.root):
            if parent == other or parent in other.parents or other in parent.parents:
                raise YieldError('备份父目录必须与工作库和运行目录互相独立')
        self.state, self.parent, self.clock = state, parent, clock
        self.covered = False
        for record in state.value['backups']:
            if Path(record['path']).parent != parent:
                raise YieldError('备份父目录改变，先核对已有备份')

    def ensure(self, *, changing: bool) -> dict:
        """首个新增前日备份；同日仅复用本任务自己的基线，周恢复逾期先补。"""
        point = self.clock()
        if self.state.value.get('restore_pending') or self.state.value.get('backup_pending'):
            raise YieldError('上次备份／恢复检查未完成，先核对保留的临时目录')
        day = point.astimezone(SHANGHAI).date().isoformat()
        records = self.state.value['backups']
        baseline = fingerprints(self.state.database)
        reuse = (records and records[-1]['day'] == day
                 and self.state.value.get('own_fingerprint') == digest(baseline))
        self.covered = bool(reuse)
        if (changing or not records) and not reuse:
            target = self.parent / ('treasury-daily-backup-' + uuid4().hex)
            self.state.value['backup_pending'] = str(target); self.state.save()
            report = _backup_tool().backup(self.state.database.root, target, omit_treasury=True)
            atomic_json(target / 'daily-runtime.json', self.state.value)
            record = {'path': str(target), 'day': day, 'week': week_slot(point), 'created_at': point.isoformat(),
                      'passed': report['passed'], 'store_id': self.state.value['binding']['store_id'],
                      'tables': report['tables'], 'source_tables': report['source_tables'],
                      'omitted_treasury_originals': report['omitted_treasury_originals']}
            records.append(record)
            self.state.value.pop('backup_pending', None)
            self.covered = True
            self.state.value['own_fingerprint'] = digest(report['source_tables'])
            self.state.save()
            baseline = report['source_tables']
        if not records:
            return baseline
        if self.state.value.get('restore_week') != week_slot(point):
            self.restore_check(records[-1])
            self.state.value['restore_week'] = week_slot(point)
            self.state.save()
        return baseline

    def restore_check(self, record: dict) -> None:
        """新目录实际恢复并检查；只在成功后清理本次自有恢复副本，失败位置留记录。"""
        source = Path(record['path'])
        location(source, directory=True)
        with Database(source).read() as connection:
            if _backup_tool().logical_fingerprints(connection) != record['tables']:
                raise YieldError('备份内容改变，停止恢复与美债写入')
        target = self.parent / ('treasury-daily-restore-' + uuid4().hex)
        self.state.value['restore_pending'] = str(target); self.state.save()
        _backup_tool().backup(source, target)
        restored = Database(target)
        Integrity(restored).run('full', semantic_check=lambda c: check_all(restored, c, include_query=False))
        shutil.rmtree(target)
        self.state.value.pop('restore_pending', None)
        self.state.value['last_restore'] = {'backup': str(source), 'at': self.clock().isoformat(), 'passed': True}
        self.state.save()

    def remember_own_change(self) -> None:
        """必须仍持有这次写租约；未受备份覆盖的外部修改不得被本任务认领。"""
        if not self.state.database.is_writer:
            raise YieldError('只能在当前写租约内登记本任务基线')
        self.state.value['own_fingerprint'] = digest(fingerprints(self.state.database)) if self.covered else None
        self.state.save()
