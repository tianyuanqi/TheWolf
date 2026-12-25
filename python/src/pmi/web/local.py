"""固定单机入口。导入模块、导出契约时均不访问本机配置或数据库。"""

import json
import re
from datetime import date, timedelta
from pathlib import Path

from pmi.services import Services
from pmi.sources.core import HttpsSender
from pmi.sources.fields import Invalid
from pmi.store.quota import Certificate

LOCAL = Path(__file__).resolve().parents[4] / ".local-data"
DATABASE = LOCAL / "thewolf-v1"
MATERIALS = LOCAL / "stock-materials"


def _date(entry: dict, name: str) -> date | None:
    return date.fromisoformat(entry[name]) if entry.get(name) is not None else None


def _valid_until(entry: dict) -> date | None:
    """账本按北京日判断，统一存最后一个可用日。"""
    until, before = _date(entry, "valid_until"), _date(entry, "valid_before")
    if before is None:
        return until
    last = before - timedelta(days=1)
    if until is not None and until != last:
        raise Invalid("valid_until 与 valid_before 不一致")
    return last


def local_services(root: Path, materials: Path) -> Services:
    """启动只加载别名、限额等元数据。未配置时仍可读库，额度页面显示空清单。"""
    files: dict[str, Path] = {}
    accounts = {}
    certificates = []
    error = None
    config = materials / "mairui-certificates.json"
    try:
        if config.is_file():
            if config.is_symlink():
                raise ValueError
            settings = json.loads(config.read_text(encoding="utf-8"))
            entries = settings["certificates"]
            current = settings.get("current")
            if "current" in settings and not any(item["file"] == current for item in entries):
                raise Invalid("current 未匹配到任何证书文件")
            for item in sorted(entries, key=lambda e: e["file"] != current):
                alias, name, limit = item["alias"].strip(), item["file"], item["limit"]
                if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.licence", name)
                        or alias in files or materials / name in files.values()
                        or type(limit) is not int or not 1 <= limit <= 1_000_000):
                    raise ValueError
                certificates.append(Certificate(alias, limit, _date(item, "valid_from"), _valid_until(item)))
                files[alias] = materials / name
                accounts[alias] = item["account"].strip()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        # 拒绝使用半份清单，保留本地读取和其他来源的手动操作。
        files.clear()
        accounts.clear()
        certificates.clear()
        reason = f"中 {exc}" if isinstance(exc, Invalid) else "格式或权限有误"
        error = f"麦蕊证书清单{reason}，未发送，请检查本机配置并重启"

    def credential(alias: str) -> str:
        path = files[alias]
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
                raise ValueError
            key = path.read_text(encoding="ascii").strip()
            if not re.fullmatch(r"[A-Za-z0-9-]{16,80}", key):
                raise ValueError
            return key
        except (OSError, ValueError):
            raise Invalid("麦蕊证书文件缺失、格式错误或权限不符，未发送") from None

    return Services(root, HttpsSender(credential, error), certificates, accounts=accounts)
