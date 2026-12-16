"""保存各交易所直接公布的股数合计，按实际收盘日和原始单位取值。"""

from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
import json
import re
from urllib.parse import urlencode

from pmi.market_data.storage import StorageError

from .exchanges import LIMIT
from .research_finance import Figure, missing
from .sources import SHANGHAI, StockError, decode, invalid, source_number


METHOD = "exchange-reported-total-v1"
LEGACY_METHOD = "exchange-issued-ordinary-v2"
SZ_CURRENT_SNAPSHOT_ONLY = "深交所当前股本快照不能用作历史收盘日股本"


def number(value):
    n = source_number(value)
    if n is not None and n >= 0:
        return n
    raise invalid("交易所股本或行情数值格式无效")


def integer_shares(n):
    if n <= 0 or n != n.to_integral_value():
        raise invalid("交易所股本数量未精确到整数股")
    return int(n)


def checked_capital(record, sid, target):
    if (not record or record.get("method") not in (METHOD, LEGACY_METHOD) or not record.get("sources")
            or record.get("stock_id") != sid or record.get("date") != target):
        return False
    if type(record.get("shares")) is int and record["shares"] > 0 and record.get("proof"):
        return True
    return bool(sid.endswith((".SZ", ".SH")) and type(record.get("a_shares")) is int and record["a_shares"] > 0
                and "shares" not in record and (record.get("a_proof") or sid.endswith(".SZ") and record.get("issue")))


def issued_figure(record: dict | None, sid: str, target: str | None, reason: str = "",
                  *, read_original: Callable[[str], bytes] | None = None) -> Figure:
    """读取同日交易所原值。旧单只保存了分类股数时，从其绑定的同日交易所回执取合计。"""
    if not checked_capital(record, sid, target):
        return missing(reason or "缺少收盘日的交易所总股数")
    if record["method"] == METHOD or sid.endswith(".BJ"):
        if type(record.get("shares")) is int and record["shares"] > 0 and record.get("proof"):
            return Figure(Decimal(record["shares"]), record["proof"])
        return missing("交易所记录缺少总股数")
    code, market = sid.split(".")
    try:
        if market == "SH" and "a_reported_wan" in record:
            reported = number(record["a_reported_wan"])
            count = integer_shares(reported * 10000)
            return Figure(Decimal(count), f"上交所 {target} 境内上市股票合计（TOTAL_DOMESTIC_VOL）{reported} 万股")
        url_for, parse = MARKET_TOTAL[market]
        url = url_for(code)
        refs = {ref["object_id"] for ref in record["sources"] if ref.get("url") == url}
        if len(refs) == 1 and read_original is not None:
            raw = read_original(refs.pop())
            total = parse(raw, code, target)
            return Figure(Decimal(total["shares"]), total["proof"])
    except (OSError, StorageError, StockError, ValueError):
        return missing(f"旧回执中 {target} 的交易所总股数无法读取")
    return missing(f"旧回执缺少 {target} 的交易所总股数")


def a_share_figure(record, sid, target, reason=""):
    if checked_capital(record, sid, target):
        shares = record.get("a_shares")
        if type(shares) is int and shares > 0 and (record.get("a_proof") or sid.endswith(".SZ")):
            return Figure(Decimal(shares), record.get("a_proof") or "深交所股票列表 A 股总股本（股）")
        # v2 沪市完整凭据已核实仅有 A 股；旧北市总股本没有股份分类。
        if sid.endswith(".BJ"):
            return missing(record.get("a_issue") or "北交所证券信息仅列总股本，缺少该收盘日的 A 股分类股数")
        if sid.endswith(".SH") and record["method"] == LEGACY_METHOD and "shares" in record:
            return Figure(Decimal(record["shares"]), record["proof"])
    if reason == SZ_CURRENT_SNAPSHOT_ONLY:
        reason = f"缺少 {target} 收盘日的 A 股股本，当前深交所接口只提供最新股本快照"
    return missing(reason or "缺少收盘日有效的交易所 A 股总股本")


SH_STRUCTURE = "COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GBJG_C"


def shanghai_url(code: str) -> str:
    params = dict(sqlId=SH_STRUCTURE, isPagination="false", COMPANY_CODE=code)
    return "https://query.sse.com.cn/commonQuery.do?" + urlencode(params)


def shanghai(raw: bytes, code: str, target: str) -> dict:
    """直接读取当日境内上市股票合计（万股），按交易所公布的精度换算。"""
    response = decode(raw, parse_float=Decimal)
    if (not isinstance(response, dict) or response.get("sqlId", SH_STRUCTURE) != SH_STRUCTURE
            or response.get("actionErrors") or response.get("fieldErrors")):
        raise invalid("上交所未返回所查询的股本结构")
    rows = response.get("result")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise invalid("上交所未返回该公司的唯一记录")
    row = rows[0]
    if row.get("TRADE_DATE") != target.replace("-", ""):
        raise invalid(f"上交所股本结构的实际日期与收盘日 {target} 不一致")
    if any(row.get(key, code) != code for key in ("COMPANY_CODE", "A_STOCK_CODE")):
        raise invalid("上交所股本结构的证券代码不匹配")
    reported = number(row.get("TOTAL_DOMESTIC_VOL"))
    shares = integer_shares(reported * 10000)
    facts = dict(shares=shares, proof=f"上交所 {target} 境内上市股票合计（TOTAL_DOMESTIC_VOL）{reported} 万股")
    # 旧版客户端单独读取 A 股市值。仅在本行已明确给出两项零值时附带该小计。
    if row.get("B_VOL") in ("0", "0.00", 0) and row.get("CDR_VOL") in ("0", "0.00", 0):
        facts.update(a_shares=shares, a_proof="上交所境内上市股票合计，所列 B 股和存托凭证均为零")
    return facts


def beijing_url(code: str) -> str:
    return "https://www.bse.cn/nqxxController/nqxxInfo.do?" + urlencode(
        {"xxzqdm": code, "xxfcbj[]": "2", "callback": "wolfInfo"})


def beijing(raw: bytes, code: str, target: str) -> dict:
    """直接读取北交所同一证券和交易日的总股本，单位为股。"""
    body = raw.decode("utf-8-sig").strip()
    wrapped = re.fullmatch(r"wolfInfo\((.*)\);?", body, re.DOTALL)
    if not wrapped:
        raise invalid("北交所证券信息未返回指定回调")
    rows = json.loads(wrapped[1], parse_float=Decimal)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise invalid("北交所证券信息未返回记录")
    # 官网在证券行之后可附一条是否存在旧代码的元数据。
    securities = [row for row in rows if set(row) != {"isExistOldCode"}]
    if (len(securities) != 1 or securities[0].get("xxzqdm") != code
            or str(securities[0].get("xxjsrq")) != target.replace("-", "")):
        raise invalid("北交所证券信息的证券代码或数据日期与收盘不一致")
    return dict(shares=integer_shares(number(securities[0].get("xxzgb"))),
                proof=f"北交所 {target} 证券信息总股本（xxzgb，股）")


def shenzhen_url(code: str) -> str:
    return "https://www.szse.cn/api/report/index/stockKeyIndexGeneralization?" + urlencode({"secCode": code})


class PublicationPending(StockError):
    """身份与字段核实后，来源仍停留在早于目标日的快照。不能拿旧值代替。"""

    def __init__(self, actual: str, target: str):
        super().__init__("stock_input_invalid", f"深交所总股本日期 {actual} 与收盘日 {target} 不一致")
        self.reported = actual


# 仅数据控制台批次等候股本发布。每只股票最多五次实发，网络重试同样占用。
PUBLICATION_WAITS = (300, 900, 1800, 3600)


def may_recheck(target: str, delay: int = 0) -> bool:
    now = datetime.now(SHANGHAI)
    return now.hour >= 15 and now.date().isoformat() == target == (now + timedelta(seconds=delay)).date().isoformat()


def shenzhen(raw: bytes, code: str, target: str) -> dict:
    """直接读取请求证券当日的总股本（亿股），不使用市值或其他股本反推。"""
    source = decode(raw, parse_float=Decimal)
    if not isinstance(source, dict) or str(source.get("code", "0")) != "0":
        raise invalid("深交所未返回所请求的个股指标")
    actual = str(source.get("lastDate") or "")[:10]
    rows = source.get("data")
    candidates = [row for row in rows if isinstance(row, dict) and "now_zgb" in row] if isinstance(rows, list) else []
    if len(candidates) != 1:
        raise invalid("深交所个股指标缺少唯一的当日总股本")
    row = candidates[0]
    if any(str(obj.get("secCode", code)) != code for obj in (source, row)):
        raise invalid("深交所总股本的证券代码不匹配")
    reported = number(row["now_zgb"])
    shares = integer_shares(reported * 100000000)
    if actual != target:
        try:
            earlier = datetime.strptime(actual, "%Y-%m-%d").date().isoformat() == actual and actual < target
        except ValueError:
            earlier = False
        if earlier:
            raise PublicationPending(actual, target)
        raise invalid(f"深交所总股本日期 {actual or '未提供'} 与收盘日 {target} 不一致")
    return dict(shares=shares,
                proof=f"深交所 {target} 个股指标总股本（now_zgb）{reported} 亿股")


MARKET_TOTAL = {"SH": (shanghai_url, shanghai), "SZ": (shenzhen_url, shenzhen), "BJ": (beijing_url, beijing)}


def capital_acquired(record: dict) -> str | None:
    """只使用实际保存的时间。旧凭据没有时间时保持空值。"""
    if "acquired" in record:
        return record["acquired"]
    return next((ref["retrieved_at"] for ref in record.get("sources", ()) if ref.get("retrieved_at")), None)


def read_total_shares(inputs, target: str, *, prior: dict | None = None) -> dict:
    """请求同一证券和交易日的交易所股数，保存计算使用的原始响应。"""
    sid = inputs.plan["stock_id"]
    code, market = sid.split(".")
    url_for, parse = MARKET_TOTAL[market]
    url = url_for(code)
    raw = inputs.fetch("capital", url, LIMIT, closing_shares=True)
    total = parse(raw, code, target)
    sources = inputs.save("capital", url, [(url, raw)], "application/json")
    result = dict(stock_id=sid, date=target, sources=sources, method=METHOD, **total)
    # 同日主动重新核对，凭据仍按本次取得时间保存。股数未变时保留首次实际补入时间。
    if (prior and checked_capital(prior, sid, target) and prior["method"] == METHOD
            and prior.get("shares") == total["shares"]):
        result["acquired"] = capital_acquired(prior)
    return result
