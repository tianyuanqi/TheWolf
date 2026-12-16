"""显式手动运行美债更新；无定时任务，不读取日常私有运行配置。"""
from __future__ import annotations

import argparse
from datetime import date, datetime
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from uuid import uuid4
from zoneinfo import ZoneInfo

from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage.database import location, CommitUncertain
from pmi.market_data.storage.integrity import Integrity
from pmi.market_data.storage.validation import check_all
from .download import Downloads, fred_api_url, private_key, treasury_url
from .model import START, SourceFile, YieldError, day, earliest, months_since
from .parsing import fred_api
from .store import TreasuryStore


def sources(downloads: Downloads, records: list[dict]) -> list[SourceFile]:
    """读取已下载且指纹一致的完整财政部原件。"""
    return [SourceFile(downloads.raw(r), r['url'], r['started_at'], r['retrieved_at'], r['period'], r['format']) for r in records]


def save(path: Path, value: dict | list, pending: Path) -> None:
    """本地报告写入指定位置，拒绝覆盖旧验收依据。"""
    with pending.open('w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush(); os.fsync(stream.fileno())
    os.link(pending, path)
    pending.unlink()
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _backup_tool():
    path = Path(__file__).resolve().parents[5] / 'tools/migrations/backup_sqlite.py'
    spec = importlib.util.spec_from_file_location('treasury_existing_backup', path)
    if spec is None or spec.loader is None:
        raise YieldError('找不到现有备份工具')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def protected_ingest(store: TreasuryStore, material: list[SourceFile], start: str, end: str,
                     mode: str, parent: Path, preview: dict, decisions: list[dict] | None = None) -> dict:
    """任何有变化的手动写入先备份、实际恢复并核验，失败保留工作库。"""
    if preview['new_records'] == 0:
        return {**preview, 'status': 'no_new_data'}
    location(parent, directory=True)
    backup_tool = _backup_tool()
    token = uuid4().hex
    backup_root, restored_root = parent / ('treasury-backup-' + token), parent / ('treasury-restored-' + token)
    baseline = backup_tool.backup(store.database.root, backup_root)
    restored = backup_tool.backup(backup_root, restored_root)
    restored_db = Database(restored_root)
    Integrity(restored_db).run('full', semantic_check=lambda c: check_all(restored_db, c))
    # 不用旧副本替换工作库；备份之后其他领域变化也先停止并重新核对。
    with store.database.writer() as connection:
        if backup_tool.logical_fingerprints(connection) != baseline['tables']:
            raise YieldError('备份后工作库发生变化，本次未写入；请重新核对并备份')
        result = store.ingest(material, start, end, mode=mode, decisions=decisions, expected=preview['base_publication'])
    return {**result, 'backup': str(backup_root), 'restore_check': str(restored_root),
            'backup_verified': baseline['passed'] and restored['passed']}


def main(argv: list[str] | None = None) -> int:
    """所有网络、写入及根目录均显式给出；失败只输出可读错误。"""
    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0].startswith('daily-'):
        from .daily_cli import main as daily_main
        return daily_main(arguments)
    parser = argparse.ArgumentParser(description='10年／30年美债手动接入。下载顺序执行，旧值差异只报告。')
    parser.add_argument('command', choices=('update', 'import', 'fred-check'))
    parser.add_argument('--downloads', required=True, type=Path)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--files', type=Path)
    parser.add_argument('--end', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--apply', action='store_true', help='显式写入；默认仅下载与列出候选')
    parser.add_argument('--backup-parent', type=Path)
    parser.add_argument('--acceptance', type=Path, help='首次回补须具备完整历史验收通过的报告')
    parser.add_argument('--decisions', type=Path, help='本人逐条批准的旧值修订；仅本地import使用')
    parser.add_argument('--fred-config', type=Path)
    args = parser.parse_args(argv)
    pending = None
    committed = False
    try:
        day(args.end)
        today = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
        if not START <= args.end <= today:
            raise YieldError('截止日超出1990-01-02至美国今天的范围')
        # 本地历史原件的审计/修订保留其原有口径，新出站任务才使用当前取数配置。
        first = START if args.command == 'import' else earliest(args.end)
        if args.output.exists():
            raise YieldError('报告文件已存在，请指定新的报告文件名')
        if args.root is not None and (args.output.resolve() == args.root.resolve() or args.root.resolve() in args.output.resolve().parents):
            raise YieldError('报告必须保存在事实库目录之外')
        if not args.output.is_absolute() or args.output.resolve() != args.output:
            raise YieldError('报告位置必须是规范绝对路径')
        location(args.output.parent, directory=True)
        # 在取数和任何事实写入前确认报告可写；后续磁盘故障另明确提交状态。
        descriptor, temporary = tempfile.mkstemp(prefix='.treasury-report-', dir=args.output.parent)
        pending = Path(temporary)
        os.fsync(descriptor); os.close(descriptor)
        if args.apply and (args.backup_parent is None or args.command == 'fred-check'):
            raise YieldError('写入须提供备份目录；FRED只能核对')
        if args.command != 'import' and args.decisions:
            raise YieldError('增量不能自动采纳旧值修订')
        downloads = Downloads(args.downloads)
        if args.command == 'fred-check':
            if args.fred_config is None:
                raise YieldError('请指定FRED私有配置文件，密钥不能写在命令行')
            key = private_key(args.fred_config)
            records = []
            for series in ('DGS10', 'DGS30'):
                receipt = downloads.fetch(fred_api_url(series, first, args.end), 'fred-' + series, fred_key=key)
                values = fred_api(downloads.raw(receipt), series, first, args.end)
                records.append({**receipt, 'series': series, 'format': 'fred-json', 'rows': len(values)})
            result = {'files': records, 'start': first, 'end': args.end, 'status': 'downloaded_for_audit'}
        else:
            if args.root is None:
                raise YieldError('请明确指定数据根目录，不自动选择工作库')
            store = TreasuryStore(Database(args.root))
            if args.command == 'update':
                # 即使本月空表，也获取末条所在月，核对旧行并取得跨月遗漏的新行。
                records = []
                for period in months_since(store.last_dates(), args.end):
                    receipt = downloads.fetch(treasury_url(period), 'treasury-' + period, refresh=True)
                    records.append({**receipt, 'period': period, 'format': 'xml'})
                mode, decisions = 'incremental', None
            else:
                if args.files is None:
                    raise YieldError('本地导入须指定已下载文件清单')
                records = json.loads(args.files.read_text())
                decisions = json.loads(args.decisions.read_text()) if args.decisions else None
                mode = 'revision' if decisions else 'backfill'
            material = sources(downloads, records)
            preview = store.preview(material, first, args.end, mode=mode, decisions=decisions)
            result = {**preview, 'files': records, 'status': 'preview', 'mode': mode}
            if args.apply:
                if mode == 'backfill':
                    if args.acceptance is None:
                        raise YieldError('首次回补未提供完整验收报告，工作库未写入')
                    acceptance = json.loads(args.acceptance.read_text())
                    if (acceptance.get('passed') is not True or acceptance.get('start') != START
                            or acceptance.get('end') != args.end or acceptance.get('source_hashes') != sorted({s.sha256 for s in material})
                            or not all(acceptance.get(k) is True for k in ('samples_passed', 'fred_passed', 'calendar_passed', 'independent_review_passed'))):
                        raise YieldError('验收尚有缺口或原件不匹配，工作库未写入')
                result.update(protected_ingest(store, material, first, args.end, mode, args.backup_parent, preview, decisions))
                committed = result.get('status') == 'published'
        result['requests_used'] = downloads.read()['prior_document_queries'] + len(downloads.read()['attempts'])
        save(args.output, result, pending)
        print(json.dumps({k: result[k] for k in ('status','new_records','requests_used') if k in result}, ensure_ascii=False))
        return 0
    except (StorageError, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as error:
        if committed:
            message = '事实已整批提交，但报告未能保存；请核对当前发布并补存报告，不要把此次操作当作未写入'
            print(json.dumps({'status': 'committed_report_failed', 'publication': result.get('publication'),
                              'backup': result.get('backup'), 'restore_check': result.get('restore_check'),
                              'report': str(args.output)}, ensure_ascii=False), file=sys.stderr)
        elif isinstance(error, CommitUncertain):
            message = '提交结果暂不确定，请保留现场核对发布版本；不能据报错断言没有写入'
        else:
            message = str(error) if isinstance(error, YieldError) else '本地文件、输入或存储检查失败；请保留已有资料并检查配置和报告'
        print('美债操作提示：' + message, file=sys.stderr)
        return 1
    finally:
        if pending is not None and pending.exists():
            pending.unlink()


if __name__ == '__main__':
    raise SystemExit(main())
