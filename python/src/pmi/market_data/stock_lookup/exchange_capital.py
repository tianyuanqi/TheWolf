"""按交易日保存交易所普通股总股本，数量单位为股。"""

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import json
import re
from urllib.parse import urlencode

from .exchanges import LIMIT, SZ_API, excel_rows
from .peer_quotes import latest_closed
from .research_finance import Figure, missing
from .sources import SHANGHAI, StockError, decode, invalid


METHOD = "exchange-issued-ordinary-v2"


def number(value):
    try:
        n = Decimal(str(value).replace(",", ""))
        if n.is_finite() and n >= 0:
            return n
    except InvalidOperation:
        pass
    raise invalid("交易所股本或行情数值格式无效")


def integer_shares(n):
    if n <= 0 or n != n.to_integral_value():
        raise invalid("交易所股本数量未精确到整数股")
    return int(n)


def checked_capital(record, sid, target):
    if (not record or record.get("method") != METHOD or not record.get("sources")
            or record.get("stock_id") != sid or record.get("date") != target):
        return False
    if type(record.get("shares")) is int and record["shares"] > 0 and record.get("proof"):
        return True
    return bool(sid.endswith((".SZ", ".SH")) and type(record.get("a_shares")) is int and record["a_shares"] > 0
                and "shares" not in record and record.get("issue"))


def issued_figure(record, sid, target, reason=""):
    if checked_capital(record, sid, target):
        if "shares" in record:
            return Figure(Decimal(record["shares"]), record["proof"])
        reason = record["issue"]
    return missing(reason or "缺少该收盘日交易所普通股总股本")


def a_share_figure(record, sid, target, reason=""):
    if checked_capital(record, sid, target):
        shares = record.get("a_shares")
        if type(shares) is int and shares > 0 and (record.get("a_proof") or sid.endswith(".SZ")):
            return Figure(Decimal(shares), record.get("a_proof") or "深交所股票列表 A 股总股本（股）")
        # v2 沪市完整凭据已核实仅有 A 股；旧北市总股本没有股份分类。
        if sid.endswith(".BJ"):
            return missing(record.get("a_issue") or "北交所证券信息仅列总股本，缺少该收盘日的 A 股分类股数")
        if sid.endswith(".SH") and "shares" in record:
            return Figure(Decimal(record["shares"]), record["proof"])
    return missing(reason or "缺少收盘日有效的交易所 A 股总股本")


def shanghai(get, code, target, close, *, a_only=False):
    def query(sql, **params):
        url = "https://query.sse.com.cn/commonQuery.do?" + urlencode(dict(sqlId=sql, **params))
        response = json.loads(get(url), parse_float=Decimal)
        if response.get("actionErrors") or not isinstance(response.get("result"), list):
            raise invalid("上交所股本查询未返回有效记录")
        return response["result"]

    stamp = target.replace("-", "")
    shares = query("COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GBJG_C", isPagination="false", COMPANY_CODE=code)
    if len(shares) != 1 or shares[0].get("TRADE_DATE") != stamp:
        raise invalid("上交所股本结构的实际日期与收盘日不一致")
    if a_only:
        values = [shares[0].get(k) for k in ("A_LIMIT_VOL", "A_UNLIMIT_VOL")]
        # 该表单位为万股；只有来源本身精确到股才可逐项相加。
        if not all(isinstance(v, str) and re.fullmatch(r"[0-9]+\.[0-9]{4,}", v) for v in values):
            raise invalid("上交所限售及无限售 A 股栏位未精确到股")
        counts = [number(v) * 10000 for v in values]
        if any(n != n.to_integral_value() for n in counts):
            raise invalid("上交所限售及无限售 A 股栏位出现非整数股")
        total = integer_shares(sum(counts))
        return total, "上交所同日限售及无限售 A 股数量合计（万股换算至股）"
    market = query("COMMON_SSE_CP_GPJCTPZ_GPLB_CJGK_MRGK_C", isPagination="false", SEC_CODE=code,
                   TX_DATE=stamp, TX_DATE_MON="", TX_DATE_YEAR="")
    rows = [r for r in market if r.get("SEC_CODE") == code and r.get("TX_DATE") == stamp]
    if len(rows) != 1 or number(rows[0]["CLOSE_PRICE"]) != close or close <= 0:
        raise invalid("上交所当日市值表与本地不复权收盘价不一致")
    # 该报表单位为万元，发布精度最多两位小数，JSON 可能省略末尾的零。
    reported = number(rows[0]["TOTAL_VALUE"])
    interval = max(Decimal("0.01"), Decimal(1).scaleb(reported.as_tuple().exponent)) * 5000
    center = reported * 10000
    low = ((center - interval) / close).to_integral_value(rounding=ROUND_CEILING)
    high = ((center + interval) / close).to_integral_value(rounding=ROUND_FLOOR)
    if latest_closed("SH", datetime.now(SHANGHAI)) != target:
        raise invalid("上交所当前公司概况不能确认历史收盘日的股份范围")
    profile = query("COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GSGK_C", isPagination="false", COMPANY_CODE=code)
    if (len(profile) != 1 or profile[0].get("COMPANY_CODE") != code or profile[0].get("A_STOCK_CODE") != code
            or profile[0].get("FOREIGN_LISTING_DESC") != "否" or profile[0].get("B_STOCK_CODE") != "-"
            or shares[0].get("SPECIAL_VOL") not in ("-", "0.00")
            or number(shares[0]["B_VOL"]) != 0 or number(shares[0]["CDR_VOL"]) != 0):
        raise invalid("上交所只列境内股数，尚缺可核实的全公司普通股合计")
    dividends = query("COMMON_SSE_CP_GPJCTPZ_GPLB_LRFP_FH_L", isPagination="true", COMPANY_CODE=code,
                      IS_STAR=str(int(code.startswith("688"))), CONDITION_ZBA="1", CONDITION_ZBB="",
                      **{"pageHelp." + k: v for k, v in dict(pageSize=5, pageNo=1, beginPage=1, endPage=1, cacheSize=1).items()})
    recent = max((r for r in dividends if r.get("COMPANY_CODE") == r.get("A_STOCK_CODE") == code
                  and re.fullmatch(r"[0-9]{8}", str(r.get("A_REG_DATE", ""))) and r["A_REG_DATE"] <= stamp),
                 key=lambda r: r["A_REG_DATE"], default=None)
    if not recent or recent.get("ISSUE_VOL") in (None, "", "-"):
        raise invalid("上交所缺少可与收盘日核对的发行总股本")
    total = integer_shares(number(recent["ISSUE_VOL"]) * 10000)
    domestic = number(shares[0]["TOTAL_DOMESTIC_VOL"]) * 10000
    if low != high or low != total or abs(total - domestic) > 50:
        raise invalid("上交所当日市值精度或股份范围不足以确认发行总股本到股")
    return total, "上交所公司概况确认仅境内 A 股，发行股本 ISSUE_VOL（万股）、股本结构及同日成交概况核对到股"


def beijing(get, code, target):
    url = "https://www.bse.cn/nqxxController/nqxxInfo.do?" + urlencode(
        {"xxzqdm": code, "xxfcbj[]": "2", "callback": "wolfInfo"})
    body = get(url).decode("utf-8-sig").strip()
    wrapped = re.fullmatch(r"wolfInfo\((.*)\);?", body, re.DOTALL)
    if not wrapped:
        raise invalid("北交所证券信息未返回指定回调")
    rows = json.loads(wrapped[1])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise invalid("北交所证券信息未返回记录")
    # 官网在证券行之后可附一条是否存在旧代码的元数据。
    securities = [row for row in rows if set(row) != {"isExistOldCode"}]
    if (len(securities) != 1 or securities[0].get("xxzqdm") != code
            or str(securities[0].get("xxjsrq")) != target.replace("-", "")):
        raise invalid("北交所证券信息的证券代码或数据日期与收盘不一致")
    return integer_shares(number(securities[0]["xxzgb"])), "北交所证券信息 xxzgb（股），按 xxzqdm、xxjsrq 匹配"


def beijing_class_evidence(inputs, record):
    """已有按交易所公告核准的分类股数须覆盖收盘日，并与当日股本勾稽。"""
    from .share_capital import saved_check

    sid, target = record["stock_id"], record["date"]
    with inputs.store.db.read() as c:
        try:
            checked = saved_check(inputs.store.read(c, "share-verification:" + sid) or [], target)
        except StockError as exc:
            return dict(record, a_issue=exc.message)
    if not checked:
        return record
    ref = checked["object_id"]
    proof = decode(inputs.originals.get(ref))
    if proof.get("stock_id") != sid or any(proof.get(k) != checked[k] for k in ("start", "end", "record")):
        return record
    basis = proof["record"]
    groups = basis.get("classes") or []
    if (not proof.get("sources") or not basis.get("proof") or not groups
            or not basis.get("known_by", "9999") <= target
            or not basis.get("effective", "9999") <= target <= basis.get("verified_through", "")
            or any(not g.get("market") or not str(g.get("issued", "")).isdigit() for g in groups)
            or sum(int(g["issued"]) for g in groups) != record["shares"]):
        return record
    a_shares = sum(int(g["issued"]) for g in groups if g["market"] == "A")
    if not a_shares:
        return record
    return dict(record, a_shares=a_shares, a_proof=basis["proof"], class_evidence=ref)


def shenzhen(get, code, name, target, close):
    # 导出和个股指标都只提供当前快照。取同次盘后快照，用带日期的日行情校验。
    if latest_closed("SZ", datetime.now(SHANGHAI)) != target:
        raise invalid("深交所当前股本快照不能用作历史收盘日股本")
    root = "https://www.szse.cn/api/"
    tick = decode(get(root + "market/ssjjhq/getTimeData?marketId=1&code=" + code))["data"]
    stamp = datetime.fromisoformat(tick["marketTime"])
    if (tick["code"] != code or tick["name"] != name or str(stamp.date()) != target
            or stamp.hour < 15 or number(tick["now"]) != close or tick.get("isCDR") is not False):
        raise invalid("深交所快照的证券、收盘时点或价格不一致")
    url = SZ_API + "?" + urlencode(dict(CATALOGID="1110", TABKEY="tab1", SHOWTYPE="xlsx", txtDMorJC=code))
    sheet = iter(excel_rows(get(url)))
    header = {v[0]: k for k, v in next(sheet, {}).items()}
    rows = [r for r in sheet if r.get(header["A股代码"], ("",))[0] == code
            and r.get(header["A股简称"], ("",))[0] == name]
    if len(rows) != 1:
        raise invalid("深交所按公司导出的股本行不唯一")
    row = rows[0]
    a_shares = integer_shares(number(row[header["A股总股本"]][0]))
    indicators = decode(get(root + "report/index/stockKeyIndexGeneralization?secCode=" + code))
    current = [item for item in indicators["data"] if "now_zgb" in item and "now_sjzz" in item]
    if str(indicators.get("lastDate", ""))[:10] != target or len(current) != 1:
        raise invalid("深交所个股股本和市值指标的实际数据日与收盘日不符")
    index = current[0]
    if (abs(number(index["now_sjzz"]) * 100000000 - a_shares * close) > 500000
            or abs(number(index["now_zgb"]) * 100000000 - a_shares) > 500000):
        raise invalid("深交所盘后指标与导出的 A 股数不一致，尚缺同日可核实的 A 股股数")
    return {"a_shares": a_shares, "a_proof": "深交所股票列表 A 股总股本（股）与同日盘后指标核对", "issue": f"深交所 {target} 的 A 股为 {a_shares:,} 股；尚缺覆盖全公司普通股的当日依据"}


def read_total_shares(inputs, bar, issuer):
    sid, target = inputs.plan["stock_id"], bar["date"]
    code, market = sid.split(".")
    received = {}

    def get(url):
        if url not in received:
            received[url] = inputs.fetch("capital", url, LIMIT)
        return received[url]

    close = number(bar["close"])
    if market == "BJ":
        total, proof = beijing(get, code, target)
        facts = dict(shares=total, proof=proof)
    elif market == "SH":
        try:
            total, proof = shanghai(get, code, target, close)
            facts = dict(shares=total, proof=proof)
        except StockError as exc:
            a_total, a_proof = shanghai(get, code, target, close, a_only=True)
            facts = dict(a_shares=a_total, a_proof=a_proof, issue=exc.message,
                         retry_company=exc.code != "stock_input_invalid")
    else:
        facts = shenzhen(get, code, issuer, target, close)
    sources = []
    for url, raw in received.items():
        media = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                 if raw.startswith(b"PK") else "application/json")
        sources.extend(inputs.save("capital", url, [(url, raw)], media))
    return dict(stock_id=sid, date=target, sources=sources, method=METHOD, **facts)
