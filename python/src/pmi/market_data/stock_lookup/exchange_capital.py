"""按交易日保存交易所普通股总股本，数量单位为股。"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import urlencode
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from zlib import error as ZlibError

from .exchanges import LIMIT, SZ_API, excel_rows
from .peer_quotes import latest_closed
from .research_finance import Figure, missing
from .sources import SHANGHAI, StockError, decode, invalid


METHOD = "exchange-issued-ordinary-v2"
SZ_CURRENT_SNAPSHOT_ONLY = "深交所当前股本快照不能用作历史收盘日股本"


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
                and "shares" not in record and (record.get("a_proof") or sid.endswith(".SZ") and record.get("issue")))


def issued_figure(record, sid, target, reason=""):
    if checked_capital(record, sid, target):
        if "shares" in record:
            return Figure(Decimal(record["shares"]), record["proof"])
        reason = record.get("issue") or reason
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
    if reason == SZ_CURRENT_SNAPSHOT_ONLY:
        reason = f"缺少 {target} 收盘日的 A 股股本，当前深交所接口只提供最新股本快照"
    return missing(reason or "缺少收盘日有效的交易所 A 股总股本")


def shanghai(get, code, target):
    def query(sql):
        params = dict(sqlId=sql, isPagination="false", COMPANY_CODE=code)
        raw = get("https://query.sse.com.cn/commonQuery.do?" + urlencode(params))
        try:
            response = json.loads(raw, parse_float=Decimal)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise invalid("上交所未返回有效的公司数据") from exc
        if (not isinstance(response, dict) or response.get("sqlId", sql) != sql
                or response.get("actionErrors") or response.get("fieldErrors")):
            raise invalid("上交所未返回所查询的公司数据")
        rows = response.get("result")
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise invalid("上交所未返回该公司的唯一记录")
        return rows[0]

    row = query("COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GBJG_C")
    if row.get("TRADE_DATE") != target.replace("-", ""):
        raise invalid(f"上交所股本结构的实际日期与收盘日 {target} 不一致")
    if any(row.get(key, code) != code for key in ("COMPANY_CODE", "A_STOCK_CODE")):
        raise invalid("上交所股本结构的证券代码不匹配")
    scope_issue = f"上交所 {target} 的境内上市股票合计无法单列该股的 A 股总股本"
    try:
        b_shares, cdr = number(row.get("B_VOL")), number(row.get("CDR_VOL"))
    except StockError as exc:
        raise invalid(scope_issue) from exc
    if b_shares or cdr:
        raise invalid(scope_issue)
    # 境内只有 A 股时直接采用交易所公布的合计值，保留其万股原值和精度。
    try:
        reported = number(row.get("TOTAL_DOMESTIC_VOL"))
        total = integer_shares(reported * 10000)
    except StockError as exc:
        raise invalid(f"上交所 {target} 的 A 股总股本合计缺失或无效") from exc
    facts = dict(a_shares=total, a_reported_wan=str(reported),
                 a_proof=f"上交所 {target} 境内上市股票合计（TOTAL_DOMESTIC_VOL）{reported} 万股，境内均为 A 股")

    # 当前公司概况另供估值倍数识别境外股份。历史收盘日只使用有日期的股本记录。
    if latest_closed("SH", datetime.now(SHANGHAI)) == target:
        try:
            profile = query("COMMON_SSE_CP_GPJCTPZ_GPLB_GPGK_GSGK_C")
            if profile.get("COMPANY_CODE") != code or profile.get("A_STOCK_CODE") != code:
                raise invalid("上交所公司概况的证券代码不匹配")
        except StockError as exc:
            return dict(facts, issue=exc.message, retry_company=True)
        if re.fullmatch(r"[0-9]{6}", str(profile.get("B_STOCK_CODE", ""))):
            raise invalid(scope_issue)
        flag = profile.get("FOREIGN_LISTING_DESC")
        address = str(profile.get("FOREIGN_LISTING_ADDRESS") or "").strip()
        if flag == "是" or "香港" in address:
            facts["other_ordinary"] = True
        elif flag == "否" and address in ("", "-", "无"):
            facts["other_ordinary"] = False
        else:
            return dict(facts, issue="上交所公司概况的境外上市情况待核", retry_company=True)
    return facts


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


def shenzhen_share_export(raw, code, name):
    required = ("A股代码", "A股简称", "A股总股本")
    fields = (*required, "B股代码", "H股代码")
    try:
        sheet = iter(excel_rows(raw))
        header = {}
        for column, cell in next(sheet, {}).items():
            label = cell[0]
            if label in fields:
                if label in header:
                    raise invalid(f"深交所股票列表导出有重复的「{label}」列")
                header[label] = column
        for label in required:
            if label not in header:
                raise invalid(f"深交所股票列表导出缺少「{label}」列")
        rows = [r for r in sheet if r.get(header["A股代码"], ("",))[0] == code
                and r.get(header["A股简称"], ("",))[0] == name]
    except (BadZipFile, ParseError, LookupError, TypeError, ValueError, RuntimeError, EOFError, ZlibError) as exc:
        raise invalid("深交所股票列表导出文件无法解析为有效的 XLSX 表格") from exc
    if len(rows) != 1:
        raise invalid(f"深交所按公司导出的股本行匹配 {len(rows)} 条，需要 1 条")
    row = rows[0]
    a_shares = integer_shares(number(row.get(header["A股总股本"], ("",))[0]))
    other_ordinary = any(re.fullmatch(r"[0-9]{5}" if label == "H股代码" else r"[0-9]{6}",
                                     row.get(header.get(label), ("",))[0])
                         for label in ("B股代码", "H股代码"))
    return a_shares, other_ordinary


def check_shenzhen_previous_close(indicators, target, a_shares, close):
    indicator_date = str(indicators.get("lastDate") or "")[:10] or "未提供"
    rows = indicators.get("data")
    if not isinstance(rows, list):
        raise invalid(f"深交所个股指标日期 {indicator_date}，缺少核对 {target} 股本所需的指标列表")
    current = [row for row in rows if isinstance(row, dict) and "now_zgb" in row and "now_sjzz" in row]
    if indicator_date != target or len(current) != 1:
        raise invalid(f"深交所跨日核对需要 {target} 的一条股本和市值记录，指标日期 {indicator_date}，匹配 {len(current)} 条")
    index = current[0]
    if (abs(number(index["now_sjzz"]) * 100000000 - a_shares * close) > 500000
            or abs(number(index["now_zgb"]) * 100000000 - a_shares) > 500000):
        raise invalid(f"深交所 {target} 盘后指标与导出的 A 股股本或按收盘价计算的市值不一致")


def shenzhen(get, code, name, target, close):
    if latest_closed("SZ", datetime.now(SHANGHAI)) != target:
        raise invalid(SZ_CURRENT_SNAPSHOT_ONLY)
    root = "https://www.szse.cn/api/"
    tick = decode(get(root + "market/ssjjhq/getTimeData?marketId=1&code=" + code))["data"]
    tick_received = datetime.now(SHANGHAI)
    stamp = datetime.fromisoformat(tick["marketTime"])
    stamp = stamp.replace(tzinfo=SHANGHAI) if stamp.tzinfo is None else stamp.astimezone(SHANGHAI)
    if stamp > tick_received:
        raise invalid(f"深交所快照行情时间 {stamp:%Y-%m-%d %H:%M:%S} 晚于获取时间 {tick_received:%Y-%m-%d %H:%M:%S}（北京时间）")
    if (tick["code"] != code or tick["name"] != name or str(stamp.date()) != target
            or stamp.hour < 15 or number(tick["now"]) != close or tick.get("isCDR") is not False):
        raise invalid("深交所快照的证券、收盘时点或价格不一致")
    url = SZ_API + "?" + urlencode(dict(CATALOGID="1110", TABKEY="tab1", SHOWTYPE="xlsx", txtDMorJC=code))
    a_shares, other_ordinary = shenzhen_share_export(get(url), code, name)
    proof = f"深交所股票列表 A 股总股本（股），已核对收盘行情 {stamp:%Y-%m-%d %H:%M:%S}（北京时间）"
    if str(datetime.now(SHANGHAI).date()) != target:
        # 跨自然日取得的列表没有股本日期，用带日期的指标核实上一收盘日。
        indicators = decode(get(root + "report/index/stockKeyIndexGeneralization?secCode=" + code))
        check_shenzhen_previous_close(indicators, target, a_shares, close)
        proof += "，并与该交易日个股指标核对"
    if latest_closed("SZ", datetime.now(SHANGHAI)) != target:
        raise invalid(SZ_CURRENT_SNAPSHOT_ONLY)
    return dict(a_shares=a_shares, a_proof=proof,
                other_ordinary=other_ordinary,
                issue=f"深交所 {target} 的 A 股为 {a_shares:,} 股；尚缺覆盖全公司普通股的当日依据")


def read_total_shares(inputs, bar, issuer):
    sid, target = inputs.plan["stock_id"], bar["date"]
    code, market = sid.split(".")
    received = {}

    def get(url):
        if url not in received:
            received[url] = inputs.fetch("capital", url, LIMIT)
        return received[url]

    if market == "BJ":
        total, proof = beijing(get, code, target)
        facts = dict(shares=total, proof=proof)
    elif market == "SH":
        facts = shanghai(get, code, target)
    else:
        facts = shenzhen(get, code, issuer, target, number(bar["close"]))
    sources = []
    for url, raw in received.items():
        media = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                 if raw.startswith(b"PK") else "application/json")
        sources.extend(inputs.save("capital", url, [(url, raw)], media))
    return dict(stock_id=sid, date=target, sources=sources, method=METHOD, **facts)
