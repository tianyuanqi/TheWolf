"""按证券和报告期保存 F10 的收入原值，供经营分析离线读取。"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from gzip import GzipFile
from hashlib import sha256
from io import BytesIO
from urllib.parse import urlencode

from pmi.market_data.storage.database import digest
from .f10_source import HOST as THS_HOST
from .mairui_finance import iso_day
from .sources import SHANGHAI, STOCK_ID, StockError, day, decode, invalid, source_number
from .sse_reports import latest_editions

EM_HOST = "emweb.securities.eastmoney.com"
THS = "同花顺F10"
EM = "东方财富F10"
TYPES = ("product", "industry", "region")
BANK_SEGMENT = "business_segment"
REPORT_ENDINGS = {"q1": "-03-31", "interim": "-06-30", "q3": "-09-30", "annual": "-12-31"}
LIMIT = 2 * 1024 * 1024


def decimal_text(value, *, shift=0):
    """保留原有效位数。只限制可展示的数字长度，防止科学记数法展开成巨串。"""
    number = source_number(value)
    if number is None:
        return None
    sign, digits, exponent = number.as_tuple()
    if exponent < -128:
        return None
    return format(Decimal((sign, digits, exponent + shift)), "f")


def ths_url(sid, period):
    code, exchange = sid.split(".")
    query = urlencode(dict(code=code, market={"SH": 17, "SZ": 33, "BJ": 151}[exchange],
                          type="stock", account=1, timeField="date", analysisTypes="product,area,industry",
                          sortIndex="income", currency="CNY", level=1, expands="product_introduction",
                          locale="zh_CN", date=period), safe=",")
    return f"https://{THS_HOST}/basicapi/operate/index/v1/product_index_query/?{query}"


def em_url(sid):
    code, exchange = sid.split(".")
    return f"https://{EM_HOST}/PC_HSF10/BusinessAnalysis/PageAjax?code={exchange}{code}"


def response(source, url):
    raw = source.read_url(url, LIMIT, total_timeout_seconds=15)
    try:
        if raw.startswith(b"\x1f\x8b"):
            with GzipFile(fileobj=BytesIO(raw)) as stream:
                payload = stream.read(LIMIT + 1)
        else:
            payload = raw
        if len(payload) > LIMIT:
            raise invalid("F10 响应过大")
        data = decode(payload, parse_float=Decimal)
        if url.startswith(f"https://{THS_HOST}/"):
            if str(data.get("status_code")) != "0" or not isinstance(data.get("data"), list):
                raise invalid("同花顺 F10 没有返回经营分析")
        elif not isinstance(data.get("zygcfx"), list):
            raise invalid("东方财富 F10 没有返回经营分析")
        return data, payload.decode("utf-8-sig"), sha256(payload).hexdigest()
    except (OSError, EOFError) as exc:
        raise invalid("F10 响应无法读取") from exc


def _row(name, value, ratio):
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 200:
        return None
    value = decimal_text(value)
    if value is None:
        return None
    return [name.strip(), value, decimal_text(ratio)]


def _income(values):
    if isinstance(values, list):
        return next((v for v in values if isinstance(v, dict) and v.get("index_id") == "income"), {})
    return {}


def receipt(provider, sid, period, url, raw_hash, payload, observed):
    """从已保存的响应读取所选证券、期间的一级收入行，单个空值只影响本项。"""
    if not STOCK_ID.fullmatch(sid) or not period.endswith(tuple(REPORT_ENDINGS.values())):
        raise invalid("F10 证券或报告期无效")
    groups = {}
    if provider == THS and url == ths_url(sid, period):
        if str(payload.get("status_code")) != "0" or not isinstance(payload.get("data"), list):
            raise invalid("同花顺 F10 没有返回经营分析")
        for group in payload["data"]:
            if not isinstance(group, dict):
                continue
            dim = {"product": "product", "industry": "industry", "area": "region"}.get(group.get("analysis_type"))
            frames = group.get("time_operate_index_item_list")
            if dim is None or not isinstance(frames, list):
                continue
            for frame in frames:
                if not isinstance(frame, dict) or iso_day(frame.get("time")) != period:
                    continue
                bucket = groups.setdefault(dim, dict(rows=[], total=None))
                total = _income(frame.get("index_total_list"))
                total_shift = {"元": 0, "万元": 4, "亿元": 8}.get(total.get("index_unit", "元"))
                if total_shift is not None and total.get("index_currency", "CNY") in ("CNY", "人民币"):
                    value = decimal_text(total.get("index_total"), shift=total_shift)
                    if value is not None:
                        bucket["total"] = value
                items = frame.get("product_index_item_list")
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict) or str(item.get("level")) != "1":
                        continue
                    income = _income(item.get("index_analysis_list"))
                    shift = {"元": 0, "万元": 4, "亿元": 8}.get(income.get("index_unit"))
                    if shift is None or income.get("index_currency") not in ("CNY", "人民币"):
                        continue
                    amount = decimal_text(income.get("index_value"), shift=shift)
                    row = _row(item.get("product_name"), amount, income.get("account"))
                    if row:
                        bucket["rows"].append(row)
    elif provider == EM and url == em_url(sid) and isinstance(payload, list):
        for item in payload:
            if (not isinstance(item, dict) or iso_day(item.get("REPORT_DATE")) != period
                    or (item.get("SECUCODE"), item.get("SECURITY_CODE")) != (sid, sid[:6])):
                continue
            dim = {"1": "industry", "2": "product", "3": "region"}.get(str(item.get("MAINOP_TYPE")))
            row = _row(item.get("ITEM_NAME"), item.get("MAIN_BUSINESS_INCOME"), item.get("MBI_RATIO"))
            if dim and row:
                groups.setdefault(dim, dict(rows=[], total=None))["rows"].append(row)
    else:
        raise invalid("F10 来源与请求不匹配")
    return dict(source=provider, url=url, stock_id=sid, period=period, original_sha256=raw_hash,
                observed=observed, currency="CNY", unit="元", groups=groups)


def _segment(rows):
    labels = ("零售", "批发", "公司银行", "个人银行", "公司金融", "个人金融", "企业金融", "资金业务",
              "金融市场", "对公", "同业金融", "分部")
    return any(name.startswith(labels) for name, _, _ in rows)


def _group_dimension(dim, rows, bank):
    if bank and dim != "region" and _segment(rows):
        return BANK_SEGMENT
    return dim


def source_report(sid, kind, period, receipts, bank):
    """每个维度优先用同花顺本次返回的一整组。原始占比是小数，页面单位是百分数。"""
    lines, totals, sources, totals_only = [], {}, {}, {}
    # 当前取得的主、备来源在前。保留的旧回执只补本轮没有返回的维度。
    for provider, record in receipts.items():
        for raw_dim, group in record["groups"].items():
            rows = group["rows"]
            dim = _group_dimension(raw_dim, rows, bank)
            if not rows:
                if group["total"] is not None:
                    totals_only.setdefault(dim, (provider, group["total"]))
                continue
            if dim in sources:
                continue
            sources[dim] = provider
            if group["total"] is not None:
                totals[dim] = group["total"]
            for name, value, fraction in rows:
                pct = None
                if "抵销" not in name and "抵消" not in name:
                    pct = decimal_text(fraction, shift=2)
                lines.append(dict(dimension=dim, name=name, amount=value, pct=pct))
    for dim, (provider, value) in totals_only.items():
        if dim not in sources:
            sources[dim], totals[dim] = provider, value
    notes = {dim: sources.get(dim, "") for dim in TYPES}
    basis = [sid, period, {key: r["original_sha256"] for key, r in receipts.items()}]
    if list(receipts) != [key for key in (THS, EM) if key in receipts]:
        basis.append(list(receipts))
    version = digest(basis)
    source = "、".join(dict.fromkeys(sources.values()))
    report = dict(kind=kind, period=period, published="", version=version, source=source,
                  profile="", profile_page=None, total=None, source_totals=totals, lines=lines, notes=notes)
    return dict(format="f10-direct", receipts=receipts, sources=sources, report=report)


def latest_business_links(links):
    latest = {}
    for link in latest_editions(links):
        if link["kind"] in REPORT_ENDINGS and link["period_end"].endswith(REPORT_ENDINGS[link["kind"]]):
            latest[link["kind"]] = link
    return latest


def matches(record, link):
    reference = record["reference"]
    return (not link.get("issue") and reference["period"] == link["period_end"] and
            reference["published"] == link["published_at"] and link["evidence"] in
            [reference["filing"], *reference.get("equivalent_filings", [])])


def collect(source, sid, name, links, cached, cutoff, *, fetch, issues):
    """四类报告分别请求同花顺，东方财富各期共用一次响应。财务表与公告均可缺失。"""
    known = latest_business_links([r for r in links if r["published_at"] <= cutoff])
    observed = datetime.now(SHANGHAI).isoformat()
    current_year = day(cutoff).year
    periods = {kind: f"{current_year if cutoff[4:] >= suffix else current_year - 1}{suffix}"
               for kind, suffix in REPORT_ENDINGS.items()}
    em_rows, em_hash, em_periods = [], "", set()
    errors = (StockError, OSError, KeyError, TypeError, ValueError, InvalidOperation)

    def try_source(provider, period, read):
        try:
            return read()
        except errors as exc:
            detail = exc.message if isinstance(exc, StockError) else "响应未能读取"
            issues.append(f"{period} {provider} · {detail}")
            return None

    def primary(period):
        url = ths_url(sid, period)
        payload, fingerprint = fetch(url)
        return receipt(THS, sid, period, url, fingerprint, payload, observed)

    def alternate():
        payload, fingerprint = fetch(em_url(sid))
        return payload["zygcfx"], fingerprint

    def period_record(kind, period, fresh):
        if EM_HOST in source.hosts and period in em_periods:
            fresh[EM] = try_source(EM, period, lambda: receipt(
                EM, sid, period, em_url(sid), em_hash, em_rows, observed))
        fresh = {provider: r for provider, r in fresh.items()
                 if r and any(group["rows"] or group["total"] is not None for group in r["groups"].values())}
        if not fresh:
            return None
        old = cached.get(kind, {})
        for provider, prior in old.get("receipts", {}).items():
            if (provider not in fresh and prior.get("stock_id") == sid and prior.get("period") == period
                    and prior.get("currency") == "CNY" and prior.get("unit") == "元"):
                fresh[provider] = prior
        record = source_report(sid, kind, period, fresh, name.endswith("银行"))
        if old.get("profile_evidence"):
            record["profile_evidence"] = old["profile_evidence"]
        elif old.get("reference") and old["report"].get("profile"):
            record["profile_evidence"] = dict(reference=old["reference"], report={
                **old["report"], "total": None, "lines": []})
        return record

    for index, (kind, period) in enumerate(sorted(periods.items(), key=lambda item: item[1], reverse=True)):
        fresh = {THS: try_source(THS, period, lambda: primary(period))} if THS_HOST in source.hosts else {}
        if index == 0 and EM_HOST in source.hosts:
            answer = try_source(EM, "", alternate)
            if answer:
                em_rows, em_hash = answer
                em_periods = {iso_day(row.get("REPORT_DATE")) for row in em_rows
                              if isinstance(row, dict) and row.get("SECUCODE") == sid}
        old_report = cached.get(kind, {}).get("report", {})
        old_period = old_report.get("period", "")
        if old_period > period:
            continue
        record = period_record(kind, period, fresh)
        if record and record["report"]["lines"]:
            yield kind, record
            continue

        # 本期尚无分项时，请求同类最近一期，避免新季度刚结束就丢失上份可读的资料。
        if old_period == period:
            if record and not old_report.get("lines"):
                yield kind, record
            continue
        earlier = [old_period, known.get(kind, {}).get("period_end", ""), *em_periods]
        previous = max((p for p in earlier if p < period and p.endswith(REPORT_ENDINGS[kind])), default="")
        if not previous and fresh.get(THS) is not None:
            previous = f"{int(period[:4]) - 1}{REPORT_ENDINGS[kind]}"
        if previous:
            fresh = {THS: try_source(THS, previous, lambda: primary(previous))} if THS_HOST in source.hosts else {}
            earlier_record = period_record(kind, previous, fresh)
            if earlier_record and earlier_record["report"]["lines"]:
                yield kind, earlier_record
                continue
            record = record or earlier_record
        if record and not old_report.get("lines"):
            yield kind, record


def read_business(cached, baseline, links, reports):
    latest = latest_business_links(links)
    result = []
    profiles = {r["period"]: r for r in baseline if r.get("profile") and r["period"] in reports
                and reports[r["period"]].version == r["version"]}
    period_links = {r["period_end"]: r for r in latest_editions(links)}
    for kind in REPORT_ENDINGS:
        link = latest.get(kind)
        base = next((r for r in baseline if r["kind"] == kind and link and r["period"] == link["period_end"]
                     and r["period"] in reports and reports[r["period"]].version == r["version"]), None)
        record = cached.get(kind)
        if record and record.get("format") == "f10-direct":
            report = dict(record["report"])
            period = report["period"]
            evidence = record.get("profile_evidence")
            if evidence:
                previous_profile = evidence["report"]
                old_link = period_links.get(previous_profile["period"])
                if (old_link and matches(evidence, old_link) or
                        not old_link and evidence["reference"]["proof"]["source"] == "正式披露"):
                    profiles.setdefault(previous_profile["period"], previous_profile)
            filings = {(r["published_at"], r["evidence"]) for r in links if r["period_end"] == period}
            if len(filings) == 1 and link and link["period_end"] == period and not link.get("issue"):
                report["published"] = link["published_at"]
            if base and base["period"] == period:
                report["total"] = base["total"]
                if base.get("net_income_breakdown"):
                    net = [dict(row, dimension="net_income") for row in base["lines"]]
                    report["lines"] = [*report["lines"], *net]
            if BANK_SEGMENT in record["sources"]:
                report["source"] = record["sources"][BANK_SEGMENT]
            result.append(report)
        elif record and (matches(record, link) if link else record["reference"]["proof"]["source"] == "正式披露"):
            # 旧库已有按财报版本发布的报告；下次成功请求时自然切换到接口原值。
            report = record["report"]
            if base and not report["lines"]:
                result.append(base)
                continue
            if base and base.get("net_income_breakdown") and not any(r["dimension"] == "net_income" for r in report["lines"]):
                net = [dict(row, dimension="net_income") for row in base["lines"]]
                report = dict(report, lines=[*report["lines"], *net])
            sources = record.get("sources", {})
            if sources:
                report = dict(report, notes={dim: "、".join(sources.get(dim, ())) for dim in TYPES},
                              source="、".join(sources.get(BANK_SEGMENT, ())) or report["source"])
            result.append(report)
        elif base:
            result.append(base)
    for period, profile in profiles.items():
        matching = next((r for r in result if r["period"] == period and r["published"] == profile["published"]), None)
        if matching is not None:
            matching.update(profile=profile["profile"], profile_page=profile.get("profile_page"))
        else:
            result.append(dict(profile, total=None, lines=[]))
    return result
