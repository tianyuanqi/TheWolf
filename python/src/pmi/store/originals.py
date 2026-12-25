"""合格响应原件池。调用方须先校验响应，剔除异常、残缺及回显凭据的响应。"""

import hashlib
import json
import re
import sqlite3
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from .database import beijing

# 只留可公开的查询条件，不接收请求地址、请求头或配置原文。
_PUBLIC_PARAMS = {"market", "code", "date", "start", "end", "st", "et", "period", "page", "lt", "kind", "tab"}


@dataclass(frozen=True)
class Original:
    """原件按字节共用，本次取得的来源与时间仍独立。"""

    original_id: int
    source: str
    fetched_at: datetime


def save_original(
    db: sqlite3.Connection,
    *,
    source: str,
    fetched_at: datetime,
    body: bytes,
    params: Mapping[str, str | int] | None = None,
) -> Original:
    """保存已校验的非空原始字节，重复内容只追加取得记录。"""
    if not body.strip():
        raise ValueError("空响应不能作为原件")
    if not re.fullmatch(r"[\w.-]+", source):
        raise ValueError("来源请使用不含地址与参数的标识")
    public = {k: v for k, v in (params or {}).items() if k in _PUBLIC_PARAMS}
    params_json = json.dumps(public, ensure_ascii=False, sort_keys=True)
    fetched_at = beijing(fetched_at)
    stamp = fetched_at.isoformat()
    digest = hashlib.sha256(body).hexdigest()
    row = db.execute("SELECT original_id FROM original_object WHERE sha256 = ?", (digest,)).fetchone()
    if row:
        original_id = row["original_id"]
        db.execute(
            """UPDATE original_object SET other_fetches = json_insert(
                   other_fetches, '$[#]', json_object('source', ?, 'params', json(?), 'fetched_at', ?)
               ) WHERE original_id = ?""",
            (source, params_json, stamp, original_id),
        )
    else:
        original_id = db.execute(
            """INSERT INTO original_object (sha256, body_zlib, source, params_json, fetched_at)
               VALUES (?, ?, ?, ?, ?) RETURNING original_id""",
            (digest, zlib.compress(body), source, params_json, stamp),
        ).fetchone()[0]
    return Original(original_id, source, fetched_at)


def read_original(db: sqlite3.Connection, original_id: int) -> bytes:
    """按引用取回原始字节，并核对内容指纹。"""
    row = db.execute(
        "SELECT sha256, body_zlib FROM original_object WHERE original_id = ?", (original_id,)
    ).fetchone()
    if not row:
        raise LookupError("原件不存在")
    body = zlib.decompress(row["body_zlib"])
    if hashlib.sha256(body).hexdigest() != row["sha256"]:
        raise ValueError("原件指纹不一致")
    return body
