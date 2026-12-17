"""份额折算的公告原件、分页与区间证据。与现金分红的收益计算独立。"""
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import re
import unicodedata

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from ..stock_lookup.sources import StockError
from ..storage.database import Database
from ..storage.originals import Originals, RegisteredOriginal
from .reports import report_period

CN_DATE = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
SPLIT = re.compile(r"折算|拆分|分拆|份额合并|合并份额|份额转换|份额(?:缩减|面值(?:变更|调整))|基金合并|净值归一")
CASH = re.compile(r"收益分配|利润分配|分红|收益结转|收益集中支付")
LOT = re.compile(r"(?:最小申购[、和]?赎回单位|最小申赎单位)")
PRODUCT_UPDATE = re.compile(r"[\w（）()· -]+证券投资基金(?:基金)?(?:产品资料概要|招募说明书)"
                            r"(?:更新|（(?:\d{4}年\d{1,2}月)?更新）|\((?:\d{4}年\d{1,2}月)?更新\))")
UNDERWRITING = re.compile(r"[\w（）()· -]+基金管理(?:股份)?有限公司关于旗下基金投资关联方承销(?:"
                          r"(?:期内承销)?证券的公告|可转换公司债券的关联交易公告)")
FUND_TITLE = r"(?:关于)?([^，。；：、:]+?证券投资基金)"
UNIT_ACTION = r"(?:基金)?份额(拆分|折算|合并)"
MIN_LOT = r"调整最小申购[、和]?赎回单位"
SPLIT_RESULT = re.compile(FUND_TITLE + UNIT_ACTION + r"结果(?:及恢复交易和申购、赎回)?的公告")
SPLIT_PLAN = re.compile(FUND_TITLE + "实施" + UNIT_ACTION + "(?:(?:并|及)" + MIN_LOT
                        + r"(?:及?相关业务安排)?)?的(第[一二三四五六七八九十\d]+次提示性)?公告")
SPLIT_CANCEL = re.compile(FUND_TITLE + "(?:" + MIN_LOT + "及)?(?:取消|终止)" + UNIT_ACTION + "的公告")


def _date(text, label):
    matches = set(re.findall(label + r"(?:为|是|[:：])?" + CN_DATE, text))
    if len(matches) == 1:
        return date(*map(int, matches.pop())).isoformat()


def _effective_date(text):
    label = r"(?:份额(?:折算基准日|折算日|拆分日|合并日)|(?:折算|合并|拆分)生效日|折算基准日)"
    after = re.findall(label + r"[（(]?(?:为|是|[:：])?" + CN_DATE, text)
    before = re.findall(CN_DATE + r"为(?:本基金的?)?(?:基金)?" + label, text)
    dates = set(after + before)
    if len(dates) == 1:
        try:
            return date(*map(int, dates.pop())).isoformat()
        except ValueError:
            return None


def notice_event(text, code, title):
    """只取指明基金代码、事件类型、实施日期和单位的公告。含歧义的文本留待核对。"""
    title = _title(title)
    text = "".join(unicodedata.normalize("NFKC", text).split())
    if set(re.findall(r"(?:交易代码|基金主代码|基金代码|证券代码)[:：]?(\d{6})", text)) != {code}:
        raise ValueError("正文基金代码待核")
    if CASH.search(title) and not SPLIT.search(title):
        revision = "更正" in title
        old_date = None
        if revision:
            parts = re.split(r"更正后[:：]", text)
            if len(parts) != 2:
                raise ValueError("分红更正缺明确的更正后条款")
            old_date, text = _date(parts[0], "除息日"), parts[1]
        on = _date(text, "除息日") or old_date
        amounts = set(re.findall(r"本次分红方案[（(]单位[:：](?:人民币)?元/10份基金份额[）)](\d+(?:\.\d+)?)", text))
        if on and not SPLIT.search(text):
            event = dict(type="dividend")
            if revision:
                event["correction"] = True
                if old_date and old_date != on:
                    event["replaces_date"] = old_date
            if len(amounts) == 1:
                event["per_unit"] = str(Decimal(amounts.pop()) / 10)
                if "人民币元/10份" in text:
                    event["currency"] = "CNY"
            if re.search(r"(?:场内(?:基金)?份额|本基金全部份额)(?:的)?红利再投资(?:份额)?(?:按|按照|以)除息日(?:的)?基金份额净值(?:计算|折算)", text):
                event["reinvest_at_ex_nav"] = True
            return on, event
        raise ValueError("现金分红原件的方式、日期或每份金额待核")
    plan = SPLIT_PLAN.fullmatch(title)
    cancelled = SPLIT_CANCEL.fullmatch(title)
    correction = "结果" in title and "更正" in title and SPLIT.search(title)
    if not SPLIT.search(title) or (not (plan or cancelled or correction)
            and any(word in title for word in ("提示", "拟", "议案", "预案", "更正", "终止", "取消"))):
        raise ValueError("份额折算实施情况待核")
    old_date = None
    if correction:
        parts = re.split(r"更正后[:：]", text)
        if len(parts) != 2:
            raise ValueError("折算更正缺明确的更正后条款")
        old_date = _effective_date(parts[0])
        on = _effective_date(parts[1]) or old_date
        text = parts[1]
    else:
        on = _effective_date(text)
    if not on:
        raise ValueError("份额折算生效日待核")
    if cancelled:
        if not re.search(r"(?:取消|终止)(?:本次|原定的?)?(?:基金)?份额" + cancelled[2], text):
            raise ValueError("原件未确认取消该次份额变动")
        return on, dict(type="split_cancel")
    if plan:
        # 实施安排给出预定日期。只有结果公告才能证实当日的实际转换比例。
        return on, dict(type="split_plan")
    if LOT.search(title):
        raise ValueError("申赎单位调整与份额折算需分别核对")
    factors = set(re.findall(r"基金份额(?:折算|拆分|合并)比例(?:为|[:：])(\d+(?:\.\d+)?)(?![\d.比:：/%％])", text))
    # “每一份原份额折算为 N 份”的方向明确。未给方向的比例对不作推断。
    factors.update(re.findall(r"每(?:一|1)份(?:原基金份额|原份额|基金份额)折算为(\d+(?:\.\d+)?)份", text))
    edition = {"correction": True} if correction else {}
    if old_date and old_date != on:
        edition["replaces_date"] = old_date
    if len(factors) != 1:
        return on, dict(type="split", factor=None, **edition)
    factor = Decimal(factors.pop())
    if factor <= 0:
        raise ValueError("份额折算比例无效")
    return on, dict(type="split", factor=str(factor), **edition)


def _title(title):
    compact = "".join(unicodedata.normalize("NFKC", title).split()).strip("。")
    prefix, marker, body = compact.partition(":")
    return body if marker and "ETF" in prefix.upper() and body.startswith("关于") else compact


def _classify(title):
    title = _title(title)
    if SPLIT.search(title) or CASH.search(title):
        return "read"
    if re.search(r"(?:聘任|解聘|增聘).{0,8}(?:基金经理|高级管理人员)|关联交易(?:的)?公告$|流动性服务商", title):
        return "other"
    if re.search(r"(?:董事|监事|高级管理人员|基金经理)(?:会成员)?(?:变更|变动|任免|离任|任职)(?:情况)?(?:的)?公告$", title):
        return "other"
    if UNDERWRITING.fullmatch(title) or (PRODUCT_UPDATE.fullmatch(title)
            and not any(word in title for word in ("关于", "公告", "更正", "暨", "分红", "收益分配"))):
        return "other"
    if (report_period(title) or LOT.search(title)
            or any(term in title for term in ("投资关联方承销证券", "风险提示公告", "流动性服务商", "申购赎回代办证券公司",
                                               "做市服务", "基金经理变更", "更新基金产品资料概要"))):
        return "other"
    return "unknown"


@lru_cache(maxsize=256)
def _notice_rows(sid: str, original: RegisteredOriginal) -> frozenset[tuple[str, str, str]]:
    """按原件指纹缓存核过身份的公告行，不把跨月原件当成某月完整分页。"""
    from .official import stored_notice_entries

    rows = stored_notice_entries(sid, original.read())
    if len({url for _, _, url in rows}) != len(rows):
        raise ValueError("公告链接重复")
    return frozenset(rows)


@lru_cache(maxsize=128)
def _dividend_date(sid: str, public: str, title: str, url: str, original: RegisteredOriginal) -> str:
    """用已存公告正文复核分红身份和除息日，不发起请求。"""
    event = read_event(lambda _: original.read(), sid, public, title, url)[0]
    if event["data"]["type"] != "dividend":
        raise ValueError("分红公告与已存事件不符")
    return event["date"]


def verify_notice_rows(database: Database, sid: str, notices: list[tuple[dict, str]],
                       dividends: list[tuple[dict, str]]) -> None:
    """只在内存标识能排除折算的行。旧指纹本身不证明证券身份。"""
    payouts = {(r["public"], r["source"]): (r["date"], doc) for r, doc in dividends}
    originals = Originals(database).registered(doc for _, doc in notices + dividends)
    for fact, doc in notices:
        public, url, title = fact["public"], fact["source"], fact["data"]["title"]
        try:
            if (public, title, url) not in _notice_rows(sid, originals[doc]):
                continue
            name = _title(title)
            if _classify(name) == "other":
                fact["ordinary_notice"] = True
            elif CASH.search(name) and not SPLIT.search(name) and (public, url) in payouts:
                effective, document = payouts[public, url]
                fact["ordinary_notice"] = effective == _dividend_date(sid, public, title, url, originals[document])
        except (StockError, ValueError, KeyError, IndexError, TypeError, AttributeError, OSError,
                PSException, PdfminerException):
            continue


def ordinary_period(first: str, last: str, urls: list[str], notices: dict, verified: set) -> bool:
    """完整回执和原件逐条相符才能排除折算。明确返回零条的区间同样有效。"""
    rows = [key for key in notices if first <= key[0] <= last]
    return (len(rows) == len(urls) == len(set(urls))
            and {url for _, url, _ in rows} == set(urls) and verified.issuperset(rows))


@lru_cache(maxsize=512)
def _saved_titles(sid, first, last, originals):
    from .official import complete_notice_pages

    documents = iter(originals)
    def read_page(*_):
        doc = next(documents, None)
        if not doc:
            raise ValueError("缺公告索引原件")
        return doc.read()
    pages = complete_notice_pages(read_page, sid, first, last)
    if len(pages) != len(originals):
        raise ValueError("公告页数与原件不符")
    return tuple((day, title) for _, _, notices, _ in pages for day, title, _ in notices)


def _pending_end(first, pending, indexes):
    """实施、同一事项的提示、结果或取消须依次出现。标题只给出待核的上界，不提供倍率。"""
    identity = previous = None
    completed = None
    while segment := indexes(first):
        last, titles = segment
        actions = sorted((day, _title(title)) for day, title in titles if SPLIT.search(_title(title)))
        if identity is None and not any(day == pending for day, _ in actions):
            return None
        for day, title in actions:
            plan = SPLIT_PLAN.fullmatch(title)
            terminal = SPLIT_RESULT.fullmatch(title) or SPLIT_CANCEL.fullmatch(title)
            match = plan or terminal
            if not match or completed or previous == day:
                return None
            action = match[1], match[2]
            if identity and (identity != action or (plan and not plan[3])):
                return None
            identity, previous = action, day
            if terminal:
                completed = day
        if completed:
            return completed
        first = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
    return None


def _editions(records):
    """按原发布顺序归集同一版的页。失败和中断的版本也保留以说明未覆盖日期。"""
    groups = {}
    for data, original in records:
        versions = groups.setdefault((data["basis"], data["start"]), {})
        key = (data.get("version"), data["end"], data["status"])
        pages = versions.pop(key, {})
        pages[data.get("page", 1)] = data, original
        versions[key] = pages
    return groups


def _complete(entries):
    data = next(iter(entries.values()))[0]
    return (data["status"] in ("checked", "unresolved")
            and set(entries) == set(range(1, data.get("pages", 1) + 1)))


def review_saved_indexes(database, sid, records):
    """复用最新完整原件，即使随后一次检查失败或缺页。"""
    pages = {}
    for (_, first), versions in _editions(records).items():
        for entries in reversed(versions.values()):
            if _complete(entries):
                pages[first] = entries
                break

    if not any(1 in entries and entries[1][0]["status"] == "unresolved" for entries in pages.values()):
        return

    # 一次核对该基金的索引登记。拆分可能在后续月份才有结果，仍须逐页核对绑定原件。
    registered = Originals(database).registered(
        doc for entries in pages.values() for _, doc in entries.values() if isinstance(doc, str)
    )

    def index_at(first):
        entries = pages.get(first)
        if not entries or 1 not in entries:
            return None
        data = entries[1][0]
        if data["status"] not in ("unresolved", "checked") or set(entries) != set(range(1, data["pages"] + 1)):
            return None
        try:
            originals = tuple(registered[entries[i][1]] for i in sorted(entries))
            notices = _saved_titles(sid, first, data["end"], originals)
        except (StockError, KeyError, ValueError, TypeError, OSError):
            return None
        if len(notices) == data.get("total"):
            return data["end"], notices
        return None

    for first, entries in pages.items():
        if 1 not in entries or entries[1][0]["status"] != "unresolved":
            continue
        data = entries[1][0]
        if pending := data.get("pending_from"):
            if end := _pending_end(first, pending, index_at):
                for item, _ in entries.values():
                    item["pending_until"] = end
        elif segment := index_at(first):
            titles = segment[1]
            if any(_classify(title) == "read" for _, title in titles):
                continue
            days = sorted({on for on, title in titles if _classify(title) == "unknown"})
            for item, _ in entries.values():
                if days:
                    item["unclassified_dates"] = days
                else:
                    item["status"] = "checked"
                    item.pop("detail", None)
                    item.pop("unclassified_dates", None)


def read_event(get, sid, public, title, url):
    from .receipts import Batch, fact
    raw = get(url)
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 40:
            raise ValueError("公告页数待核")
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    on, event = notice_event(text, sid[:6], title)
    if event["type"] == "split" and SPLIT_RESULT.fullmatch(_title(title)) and on > public:
        raise ValueError("拆分结果的生效日晚于公告披露日")
    if event["type"] in ("split", "split_plan", "split_cancel"):
        event["id"] = url
    return Batch([fact("event", on, public, url, event)], raw)


def index_reviews(get, sid, first, last, checked, pages, *, saved_events=None):
    """全部页及相关原件核对后发布。每份索引原件独立绑定；少一页的发布不能证明覆盖。"""
    from .receipts import Batch, fact

    issues, evidence, pending, errors = [], [], [], []
    unclassified, income_pending = set(), []
    for _, _, rows, _ in pages:
        for public, title, url in rows:
            category = _classify(title)
            if category == "other":
                continue
            if category == "unknown":
                unclassified.add(public)
                issues.append(public + " " + title)
                continue
            if saved_events and (digest := saved_events.get((url, public, title))):
                evidence.append((url, digest))
                continue
            try:
                batch = read_event(get, sid, public, title, url)
                evidence.append((url, sha256(batch.raw).hexdigest()))
                yield batch
            except InterruptedError:
                raise
            except (StockError, ValueError, KeyError, OSError, PSException, PdfminerException) as exc:
                reason = str(exc) if isinstance(exc, ValueError) else "公告原件请求或读取失败"
                detail = public + " " + title + "（" + reason[:100] + "）"
                errors.append((public, detail, exc))
                if CASH.search(_title(title)):
                    income_pending.append([public, url, title])
                if SPLIT.search(_title(title)):
                    issues.append(detail)
                    pending.append(public)
    digests = [sha256(raw).hexdigest() for _, raw, _, _ in pages]
    version = sha256(json.dumps([digests, evidence, issues], ensure_ascii=False).encode()).hexdigest()
    for i, (url, raw, _, count) in enumerate(pages, 1):
        data = dict(fund=sid, start=first, end=last, basis="notices", status="unresolved" if issues else "checked",
                    page=i, pages=len(pages), total=count, version=version,
                    income_reviewed=not errors and not issues)
        if issues:
            data["detail"] = "、".join(issues)
        if pending:
            data["pending_from"] = min(pending)
        elif unclassified:
            data["unclassified_dates"] = sorted(unclassified)
        if income_pending:
            data["income_pending"] = income_pending
        batch = Batch([fact("share_review", first, checked, url, data)], raw)
        if i == 1:
            for public, detail, exc in errors:
                batch.problem("event", "交易所公告原件", public, public, detail, error=exc)
        yield batch


def valid_receipt(data, sid, first, public, source, original):
    """持久保存的有效区间必须绑定该基金的完整原件及日期。"""
    from urllib.parse import parse_qs, urlsplit
    from .official import ANN, ANNOUNCEMENTS

    if (not isinstance(data, dict) or data.get("start") != first or not first <= data.get("end", "") <= public
            or date.fromisoformat(data["end"]).isoformat() != data["end"]):
        return False
    link = urlsplit(source)
    if data.get("basis") == "report":
        reviewed = data.get("status") == "checked" or (data.get("status") == "unresolved" and data.get("split_change") is True)
        return bool(original and reviewed and link.path.lower().endswith(".pdf")
                    and re.fullmatch(r"page=\d+", link.fragment))
    if data.get("basis") != "notices" or data.get("fund") != sid:
        return False
    if sid.endswith(".SH"):
        params = parse_qs(link.query)
        if (params.get("sqlId") != [ANN] or params.get("SECURITY_CODE") != [sid[:6]]
                or params.get("START_DATE") != [first] or not params.get("END_DATE")
                or params["END_DATE"][0] < data["end"]):
            return False
    elif source != ANNOUNCEMENTS:
        return False
    if data.get("status") == "failed":
        return True
    return bool(original and data.get("status") in ("unresolved", "checked")
                and isinstance(data.get("pages"), int) and isinstance(data.get("page"), int)
                and 1 <= data["page"] <= data["pages"] and re.fullmatch("[0-9a-f]{64}", data.get("version", "")))


def review_ranges(reviews):
    """完整新证据替换重叠日期。失败或半版仅解释仍无完整证据的尾段。"""
    rows = sorted(reviews, key=lambda r: r["public"])
    result = []
    for (_, first), versions in _editions((r["data"], None) for r in rows).items():
        next_day = first
        for entries in sorted(reversed(versions.values()), key=_complete, reverse=True):
            data = next(iter(entries.values()))[0]
            if data["end"] < next_day:
                continue
            status = data["status"] if _complete(entries) or data["status"] == "failed" else "partial"
            result.append(dict(data, start=next_day, status=status))
            next_day = (date.fromisoformat(data["end"]) + timedelta(days=1)).isoformat()
    return result


def event_ranges(reviews, notices, dated_sources, cutoff, payout_limits):
    """把当时可见的标题和已读原件对齐。计划、提示及结果用同一产品和动作配对。"""
    ranges = review_ranges(reviews)
    plans, risks, resolved = {}, [], {}
    titles = set(notices)
    def result_start(public):
        ends = [r["end"] for r in ranges if r["basis"] == "report" and r["status"] == "checked" and r["end"] < public]
        return (date.fromisoformat(max(ends)) + timedelta(days=1)).isoformat() if ends else date.min.isoformat()

    for r in ranges:
        titles.update(tuple(n) for n in r.get("income_pending", ()))
    for public, source, title in sorted(titles):
        title = _title(title)
        if _classify(title) != "read":
            continue
        dated = dated_sources.get(source)
        if CASH.search(title) and not SPLIT.search(title):
            bound, has_ex_date = payout_limits.get(source, (cutoff, False))
            if not dated and not has_ex_date:
                risks.append(dict(risk="income", start=public, end=bound))
            continue
        plan = SPLIT_PLAN.fullmatch(title)
        result = SPLIT_RESULT.fullmatch(title)
        cancel = SPLIT_CANCEL.fullmatch(title)
        action = plan or result or cancel
        if action:
            key = action[1], action[2]
            if plan:
                plans.setdefault(key, []).append((public, dated))
                continue
            pending = plans.pop(key, [])
            start = min((d for d, _ in pending), default=_effective_date(title) or public)
            possible = {on for _, on in pending if on}
            if cancel and len(possible) == 1 and public <= min(possible):
                risks.append(dict(cancelled_plan=True, start=min(possible), end=min(possible)))
            if not dated and not cancel:
                # 已知计划或明确生效日会进一步缩小可能区间。
                if len(possible) == 1:
                    start = end = possible.pop()
                else:
                    end = public
                    if not pending and not _effective_date(title):
                        start = result_start(public)
                risks.append(dict(risk="split", start=start, end=end))
            for d, _ in [*pending, (public, dated)]:
                resolved[d] = public
        elif dated:
            resolved[public] = public
        else:
            effective = _effective_date(title)
            result = "结果" in title
            risks.append(dict(risk="split", start=effective or (result_start(public) if result else public),
                              end=effective or (public if result else cutoff)))
    for entries in plans.values():
        for public, dated in entries:
            if not dated:
                risks.append(dict(risk="split", start=public, end=cutoff))
    for r in ranges:
        pending = r.get("pending_from")
        if pending in resolved:
            # 标题绑定的疑点已由上面的事件或可能区间表示。其他事项仍各自保留。
            r.pop("pending_from")
            r["unclassified_dates"] = sorted(set(r.get("unclassified_dates", [])) | {pending})
    return [*ranges, *(dict(r, basis="notice", status="risk") for r in risks)]


def conversion(on, item, events, ranges, previous_day=None, *, estimates=False, anomaly=False,
               applicable=None, exceptions=None):
    """只在相邻份额之间应用实际事件。未核实的普通日可按一估算，疑似折算仍留空。"""
    from .performance import number
    by_day = {}
    planned = set()
    for e in events:
        if e.get("type") == "split_plan":
            planned.add(e.get("effective", on))
        if e.get("type") == "split":
            by_day.setdefault(e.get("effective", on), set()).add(number(e.get("factor"), positive=True))
    if exceptions is None:
        exceptions = ranges
    if estimates:
        planned.difference_update(r["start"] for r in exceptions if r.get("cancelled_plan"))
    if planned - by_day.keys():
        return None, "uncertain", "份额拆分安排尚缺生效日的结果公告"
    multiplier = Decimal(1)
    for factors in by_day.values():
        factors = factors - {None}
        if len(factors) != 1:
            return None, "uncertain", "同日份额折算比例缺失或冲突"
        multiplier *= next(iter(factors))
    legacy = number(item.get("share_factor"), positive=True)
    if item.get("share_factor") is not None and legacy is None and not by_day:
        return None, "uncertain", "已存折算比例无效"
    if by_day:
        if legacy not in (None, 1, multiplier):
            return None, "uncertain", "同日份额折算比例冲突"
        return multiplier, "verified", ""
    if legacy is not None and legacy != 1:
        return legacy, "verified", ""
    if applicable is None:
        applicable = [r for r in ranges if r["start"] <= on <= r["end"]]
    if not estimates and not anomaly and any(r["status"] == "checked" and r["basis"] == "report" for r in applicable):
        return Decimal(1), "verified", ""
    first = (date.fromisoformat(previous_day) + timedelta(days=1)).isoformat() if previous_day else on
    pending = next((r for r in exceptions if r.get("pending_from", "9999") <= on
                    and first <= r.get("pending_until", "9999")), None)
    if pending:
        return None, "uncertain", "份额折算公告待核：" + pending.get("detail", "缺生效日期或比例")
    if estimates and any(r.get("risk") == "split" and r["start"] <= on and first <= r["end"] for r in exceptions):
        return None, "uncertain", "份额事件的生效日或转换比例待核"
    if estimates and any(r.get("split_change") and not r.get("located") for r in applicable):
        return None, "uncertain", "报告期内发生份额变动，折算生效日待核"
    if anomaly:
        return None, "uncertain", "净值和份额同时出现反向跳变，折算待核"
    if item.get("events_verified") is True and all(e.get("type") in ("dividend", "split") for e in events):
        return Decimal(1), "verified", ""
    if any(r["status"] == "checked" or r["status"] == "unresolved" and r.get("unclassified_dates")
           and not any(first <= d <= on for d in r["unclassified_dates"]) for r in applicable):
        return Decimal(1), "verified", ""
    # 详情、回执和观察池的普通依据（含旧版倍率 1）只补缺口，不能覆盖异常、未决事项或漏页。
    ordinary = legacy == 1 or item.get("pool_ordinary") is True or any(r["status"] == "ordinary" for r in applicable)
    if ordinary and not any(r["status"] in ("partial", "unresolved", "failed") for r in applicable):
        return Decimal(1), "verified", ""
    if estimates:
        if any(r["status"] == "unresolved" and not (r.get("unclassified_dates") or r.get("pending_from") or r.get("located"))
               for r in applicable):
            return None, "uncertain", "份额折算事项的日期或比例待核"
        return Decimal(1), "estimated", ""
    if applicable:
        reason = {"failed":"公告请求失败或分页校验失败", "partial":"公告分页不完整", "unresolved":"公告内容待核"}
        r = applicable[-1]
        return None, "uncertain", reason.get(r["status"], "区间待核") + ("：" + r["detail"] if r.get("detail") else "")
    return None, "uncertain", "已有折算核验区间未覆盖该日" if ranges else "尚未采集份额折算核验资料"


def share_factor(on, item, events, ranges, previous_day=None):
    factor, _, issue = conversion(on, item, events, ranges, previous_day)
    return factor, issue
