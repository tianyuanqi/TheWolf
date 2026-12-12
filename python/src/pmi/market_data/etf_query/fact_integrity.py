"""重放单只 ETF 事实版本。首版仅覆盖内容链，新版同时绑定基金、原件与取得时刻。"""

from datetime import date, datetime
from hashlib import sha256
import json

from ..storage.database import StorageError
from ..stock_lookup.sources import STOCK_ID
from .daily import kline_matches
from .history import PRICE_FIELDS
from .manager import locator_ok
from .official import benchmark_index, official_url
from .pcf import file_matches

KINDS = {"pcf", "daily", "manager_nav", "exchange_nav", "kline", "portfolio", "holders", "notice", "profile", "event", "share_review"}


def validate(record: dict, sid: str, cutoff: str, original_id: str | None, *, prior=()) -> None:
    """按基金和资料类别核对来源、日期与所需原件。增量基准字段只能继承本序列的前版。"""
    if not STOCK_ID.fullmatch(sid) or not sid.endswith((".SH", ".SZ")):
        raise ValueError("基金代码与交易所不符")
    kind, as_of, public, source = (record[k] for k in ("kind", "date", "public", "source"))
    if date.fromisoformat(public).isoformat() != public:
        raise ValueError("披露日期无效")
    index = benchmark_index(source)
    valid_source = official_url(source,sid)
    if kind == "share_review":
        from .share_review import valid_receipt
        valid_source = valid_source and valid_receipt(record["data"], sid, as_of, public, source, original_id)
    elif kind == "kline":
        valid_source = (sid.endswith(".SH") and kline_matches(source, sid, as_of)
                        and set(record["data"]) == set(PRICE_FIELDS) | {"trade_currency"})
    elif kind == "pcf":
        valid_source = file_matches(source,sid) and source.lower().endswith(as_of.replace("-","")+".txt")
    elif kind == "manager_nav":
        valid_source = locator_ok(source,sid) and set(record["data"]) <= {"nav","cumulative_nav","nav_currency"}
    elif kind == "exchange_nav":
        from urllib.parse import parse_qs, urlsplit
        q = parse_qs(urlsplit(source).query)
        valid_source = (valid_source and sid.endswith(".SZ") and q.get("CATALOGID") == ["1833"]
                        and q.get("txtDmorjc") == [sid[:6]] and set(record["data"]) <= {"nav","nav_currency"})
    if index and isinstance(record["data"],dict):
        fields = dict(record["data"])
        for old_day, _, _, old_fields in sorted(prior, reverse=True):
            if old_day <= public:
                for key in ("benchmark_id", "benchmark_currency"):
                    if key in old_fields:
                        fields.setdefault(key, old_fields[key])
        valid_source = (kind=="daily" and fields.keys()=={"benchmark","benchmark_id","benchmark_currency"}
                        and fields.get("benchmark_id")==index and fields.get("benchmark_currency")=="CNY")
    if (
        kind not in KINDS
        or not valid_source
        or date.fromisoformat(public) > date.fromisoformat(cutoff)
        or date.fromisoformat(as_of).isoformat() != as_of
        or not isinstance(record["data"], dict)
        or not record["data"]
    ):
        raise ValueError("所选基金的来源、日期或字段无法核对")


def fingerprint(kind: str, as_of: str, public: str, source: str, payload: str, ancestor: str | None, *,
                binding: list | None = None) -> str:
    """按原始序列化内容重建版本链。有绑定信息时将基金、原件和取得时间一并签入。"""
    values = [kind, as_of, public, source, payload, ancestor]
    if binding is not None:
        values.append(binding)
    raw = json.dumps(values, ensure_ascii=False).encode()
    return ("v2:" if binding is not None else "") + sha256(raw).hexdigest()


def series_key(kind, fields):
    if kind == "share_review":
        return fields["basis"], fields.get("page", 1)
    if kind == "event":
        return fields.get("id") or fields.get("type")
    return None


def precise_acquisition(value: str | None) -> bool:
    """仅有日期的旧回执可作证据，不能当作已核实的取得时刻。"""
    if value is None or (len(value) == 10 and date.fromisoformat(value).isoformat() == value):
        return False
    if datetime.fromisoformat(value).utcoffset() is None:
        raise ValueError("取得时刻缺少时区")
    return True


def fact_rows(c, where, args):
    """一次取得版本、原件登记与取得时刻，单只查询可在关闭读事务后校验。"""
    acquired = c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_acquisition'").fetchone()
    stamp = "a.fetched_at" if acquired else "NULL"
    join = "LEFT JOIN etf_query_acquisition a USING(ordinal)" if acquired else ""
    sql = f"""SELECT f.ordinal,fund,kind,as_of,public_day,source,payload,fingerprint,original_id,
        {stamp},o.id FROM etf_query_fact f {join} LEFT JOIN original_object o ON o.id=f.original_id
        WHERE {where} ORDER BY fund,f.ordinal"""
    return c.execute(sql, args)


def verified_rows(rows, counts=None):
    """按入库顺序找当时可见的前版。旧指纹不证明身份和取得时刻，分开计数。"""
    versions = {}
    previous_fund = None
    for n, sid, k, d, p, u, v, fp, doc, at, found in rows:
        try:
            if sid != previous_fund:
                versions.clear()
                previous_fund = sid
            data = json.loads(v)
            if doc and not found:
                raise StorageError("storage_etf_query_original_missing")
            precise = precise_acquisition(at)
            prior = versions.setdefault((k, d, series_key(k, data)), [])
            validate(dict(kind=k, date=d, public=p, source=u, data=data), sid, p, doc, prior=prior)
            ancestor = None
            if k != "notice" and prior:
                ancestor = max((row for row in prior if row[0] <= p), default=(None, None, None))[2]
            binding = [sid, doc, at] if fp.startswith("v2:") else None
            if fingerprint(k, d, p, u, v, ancestor, binding=binding) != fp:
                raise StorageError("storage_etf_query_version_conflict")
            if counts is not None:
                counts["etf_query_verified" if binding and precise else "etf_query_limited_evidence"] += 1
            prior.append((p, n, fp, data))
            yield n, k, d, p, u, data, doc
        except StorageError:
            raise
        except (TypeError, KeyError, ValueError, AttributeError) as exc:
            raise StorageError("storage_etf_query_invalid") from exc


def check_query(c) -> dict[str, int]:
    """离线重放全部单只 ETF 事实。遇到冲突中止，旧证据不足单独计数。"""
    counts = dict(etf_query_verified=0, etf_query_limited_evidence=0)
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='etf_query_fact'").fetchone():
        for _ in verified_rows(fact_rows(c, "1", ()), counts):
            pass
    return counts
