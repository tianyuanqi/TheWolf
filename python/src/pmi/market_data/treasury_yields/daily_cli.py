"""日常美债的显式CLI与可审阅launchd配置生成；不安装、不加载系统任务。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import plistlib
import sys

from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage.database import location
from .daily import Daily
from .daily_backup import Protection, rotation_candidates
from .daily_state import State, read_json
from .inventory import build, apply
from .model import YieldError


def output(path: Path, value: dict | bytes) -> None:
    """只创建新报告；不允许覆盖既有配置或证据。"""
    location(path.parent, directory=True)
    if not path.is_absolute() or path.resolve() != path:
        raise YieldError('报告路径必须是规范绝对路径')
    with path.open('xb') as stream:
        stream.write(value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, indent=2).encode())


def main(argv: list[str]) -> int:
    """读取/清单默认无副作用；每种写入和联网均须显式启用。"""
    parser = argparse.ArgumentParser(description='美债日常更新：默认不联网、不启写、不启用系统调度。')
    parser.add_argument('command', choices=('daily-prepare', 'daily-status', 'daily-run', 'daily-inventory', 'daily-cleanup', 'daily-launchd'))
    parser.add_argument('--root', type=Path)
    parser.add_argument('--state', type=Path)
    parser.add_argument('--backup-parent', type=Path)
    parser.add_argument('--calendar', type=Path)
    parser.add_argument('--downloads', type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--inventory', type=Path)
    parser.add_argument('--confirm-sha256')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.output is not None:
            location(args.output.parent, directory=True)
            if args.output.exists() or args.output.is_symlink():
                raise YieldError('报告已存在，不覆盖')
        if args.command == 'daily-inventory':
            if not args.root or not args.downloads or not args.output:
                raise YieldError('清单需要工作库、旧下载目录和新报告路径')
            if args.root == args.output or args.root in args.output.parents or args.downloads in args.output.parents:
                raise YieldError('清单报告须在工作库及旧下载目录外')
            value = build(Database(args.root), args.downloads)
        elif args.command == 'daily-prepare':
            if not all((args.root, args.state, args.backup_parent, args.calendar, args.output, args.apply)):
                raise YieldError('初始化须显式指定路径及--apply；配置默认禁用')
            read_json(args.calendar)
            db = Database(args.root)
            state = State.prepare(db, args.state)
            Protection(state, args.backup_parent, lambda: datetime.now(timezone.utc))
            value = {'format': 'treasury-daily-config-v1', 'enabled': False, 'root': str(args.root),
                     'state': str(args.state), 'backup_parent': str(args.backup_parent), 'calendar': str(args.calendar)}
        else:
            if not args.config:
                raise YieldError('请明确指定日常配置文件')
            config = read_json(args.config)
            if config.get('format') != 'treasury-daily-config-v1' or type(config.get('enabled')) is not bool:
                raise YieldError('日常配置格式不正确')
            if args.command == 'daily-launchd':
                if not args.output:
                    raise YieldError('请指定尚不存在的plist输出路径')
                value = plistlib.dumps({'Label': 'local.thewolf.treasury-daily', 'RunAtLoad': True,
                    'StartInterval': 60, 'ProgramArguments': [str(Path(sys.executable).resolve()), '-B', '-m',
                    'pmi.market_data.treasury_yields.cli', 'daily-run', '--config', str(args.config), '--apply'],
                    'EnvironmentVariables': {'PYTHONPATH': str(Path(__file__).resolve().parents[3])},
                    'StandardOutPath': str(Path(config['state']) / 'launchd.out.log'),
                    'StandardErrorPath': str(Path(config['state']) / 'launchd.error.log')})
            else:
                db = Database(Path(config['root']))
                state = State(db, Path(config['state']))
                if args.command == 'daily-status':
                    value = {**state.value, 'enabled': config['enabled'],
                             'backup_cleanup_candidates': rotation_candidates(state.value['backups'])}
                elif args.command == 'daily-cleanup':
                    if not args.apply or not args.inventory or not args.confirm_sha256:
                        raise YieldError('清理须--apply及具体清单和确认指纹')
                    with state.lock():
                        protection = Protection(state, Path(config['backup_parent']), lambda: datetime.now(timezone.utc))
                        value = apply(state, read_json(args.inventory), args.confirm_sha256, protection)
                else:
                    if not args.apply or not config['enabled']:
                        value = {'status': 'disabled', 'network_requests': 0}
                    else:
                        value = Daily(state, Path(config['backup_parent']), Path(config['calendar'])).tick()
        if args.output:
            output(args.output, value)
        idle = (args.command == 'daily-run' and value.get('daily', {}).get('status') == 'not_due'
                and value.get('fred', {}).get('status') == 'not_due' and 'recovery' not in value) if isinstance(value, dict) else False
        # launchd每分钟只判断到期；普通空轮询不逐条累积日志。
        if not isinstance(value, bytes) and not idle:
            print(json.dumps(value, ensure_ascii=False))
        return 0
    except (OSError, StorageError, KeyError, TypeError) as error:
        print(json.dumps({'status': 'failed', 'error': str(error) if isinstance(error, YieldError) else type(error).__name__}, ensure_ascii=False), file=sys.stderr)
        return 1
