"""份额折算的公告原件、分页与区间证据。与现金分红的收益计算独立。"""
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import re

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from ..stock_lookup.sources import StockError
from .reports import report_period

CN_DATE = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
SPLIT = re.compile(r"折算|拆分|分拆|份额合并|合并份额|份额转换")
CASH = re.compile(r"(?:收益分配|利润分配|分红)公告$")
LOT = re.compile(r"(?:最小申购[、和]?赎回单位|最小申赎单位)")
PRODUCT_UPDATE = re.compile(r"[\w（）()· -]+证券投资基金(?:基金)?(?:产品资料概要|招募说明书)"
                            r"(?:更新|（(?:\d{4}年\d{1,2}月)?更新）|\((?:\d{4}年\d{1,2}月)?更新\))")
UNDERWRITING = re.compile(r"[\w（）()· -]+基金管理(?:股份)?有限公司关于旗下基金投资关联方承销(?:"
                          r"(?:期内承销)?证券的公告|可转换公司债券的关联交易公告)")
FUND_TITLE = r"关于([^，。；：、]+?证券投资基金)"
UNIT_ACTION = r"(?:基金)?份额(拆分|折算|合并)"
MIN_LOT = r"调整最小申购[、和]?赎回单位"
SPLIT_RESULT = re.compile(FUND_TITLE + UNIT_ACTION + r"结果(?:及恢复交易和申购、赎回)?的公告")
SPLIT_PLAN = re.compile(FUND_TITLE + "实施" + UNIT_ACTION + "(?:(?:并|及)" + MIN_LOT
                        + r"(?:及?相关业务安排)?)?的(第[一二三四五六七八九十\d]+次提示性)?公告")
SPLIT_CANCEL = re.compile(FUND_TITLE + "(?:" + MIN_LOT + "及)?取消" + UNIT_ACTION + "的公告")


def _date(text, label):
    matches = set(re.findall(label + r"(?:为|是|[:：])?" + CN_DATE, text))
    if len(matches) == 1:
        return date(*map(int, matches.pop())).isoformat()


def _effective_date(text):
    label = r"(?:份额(?:折算基准日|折算日|拆分日|合并日)|折算生效日|折算基准日)"
    after = re.findall(label + r"[（(]?(?:为|是|[:：])?" + CN_DATE, text)
    before = re.findall(CN_DATE + r"为(?:本基金的?)?(?:基金)?" + label, text)
    dates = set(after + before)
    if len(dates) == 1:
        return date(*map(int, dates.pop())).isoformat()


def notice_event(text, code, title):
    """只取指明基金代码、事件类型、实施日期和单位的公告。含歧义的文本留待核对。"""
    text = "".join(text.split())
    if set(re.findall(r"(?:交易代码|基金主代码|基金代码|证券代码)[:：]?(\d{6})", text)) != {code}:
        raise ValueError("正文基金代码待核")
    if CASH.search(title) and not SPLIT.search(title):
        on = _date(text, "除息日")
        amounts = set(re.findall(r"本次分红方案[（(]单位[:：](?:人民币)?元/10份基金份额[）)](\d+(?:\.\d+)?)", text))
        if on and len(amounts) == 1 and "现金方式" in text and not SPLIT.search(text):
            return on, dict(type="dividend", per_unit=str(Decimal(amounts.pop()) / 10))
        raise ValueError("现金分红原件的方式、日期或每份金额待核")
    plan = SPLIT_PLAN.fullmatch(title)
    if not SPLIT.search(title) or (not plan and any(word in title for word in ("提示", "拟", "议案", "预案", "更正", "终止", "取消"))):
        raise ValueError("份额折算实施情况待核")
    on = _effective_date(text)
    if not on:
        raise ValueError("份额折算生效日待核")
    if plan:
        # 实施安排给出预定日期。只有结果公告才能证实当日的实际转换比例。
        return on, dict(type="split_plan")
    if LOT.search(title):
        raise ValueError("申赎单位调整与份额折算需分别核对")
    factors = set(re.findall(r"基金份额(?:折算|拆分|合并)比例(?:为|[:：])(\d+(?:\.\d+)?)(?![\d.比:：/%％])", text))
    # “每一份原份额折算为 N 份”的方向明确。未给方向的比例对不作推断。
    factors.update(re.findall(r"每(?:一|1)份(?:原基金份额|原份额|基金份额)折算为(\d+(?:\.\d+)?)份", text))
    if len(factors) != 1:
        return on, dict(type="split", factor=None)
    factor = Decimal(factors.pop())
    if factor <= 0:
        raise ValueError("份额折算比例无效")
    return on, dict(type="split", factor=str(factor))


def _classify(title):
    if SPLIT.search(title) or CASH.search(title):
        return "read"
    if UNDERWRITING.fullmatch(title) or (PRODUCT_UPDATE.fullmatch(title)
            and not any(word in title for word in ("关于", "公告", "更正", "暨", "分红", "收益分配"))):
        return "other"
    if (report_period(title) or LOT.search(title)
            or any(term in title for term in ("投资关联方承销证券", "风险提示公告", "流动性服务商", "申购赎回代办证券公司"))):
        return "other"
    return "unknown"


@lru_cache(maxsize=512)
def _saved_titles(database, sid, first, last, originals):
    from ..storage.originals import Originals
    from .official import complete_notice_pages

    source = Originals(database)
    documents = iter(originals)
    def read_page(*_):
        doc = next(documents, None)
        if not doc:
            raise ValueError("缺公告索引原件")
        return source.get(doc)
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
        actions = sorted((day, title) for day, title in titles if SPLIT.search(title))
        if not actions or (identity is None and not any(day == pending for day, _ in actions)):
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


def review_saved_indexes(database, sid, records):
    """只重读同一基金各区间最后一版完整官方索引。缺页、失败或不同事项不能用来关闭待核。"""
    versions, pages = {}, {}
    for data, original in records:
        first = data["start"]
        version = data.get("version"), data["end"], data["status"]
        if versions.get(first) != version:
            versions[first], pages[first] = version, {}
        pages[first][data.get("page", 1)] = data, original

    def index_at(first):
        entries = pages.get(first)
        if not entries or 1 not in entries:
            return None
        data = entries[1][0]
        if data["status"] not in ("unresolved", "checked") or set(entries) != set(range(1, data["pages"] + 1)):
            return None
        originals = tuple(entries[i][1] for i in sorted(entries))
        try:
            notices = _saved_titles(database, sid, first, data["end"], originals)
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
        elif (segment := index_at(first)) and all(_classify(title) == "other" for _, title in segment[1]):
            for item, _ in entries.values():
                item["status"] = "checked"
                item.pop("detail", None)


def index_reviews(get, sid, first, last, checked, pages):
    """全部页及相关原件核对后发布。每份索引原件独立绑定；少一页的发布不能证明覆盖。"""
    from .official import Batch, fact

    issues, evidence, documents, pending = [], [], [], []
    for _, _, rows, _ in pages:
        for public, title, url in rows:
            category = _classify(title)
            if category == "other":
                continue
            if category == "unknown":
                issues.append(public + " " + title)
                continue
            try:
                raw = get(url)
                with pdfplumber.open(BytesIO(raw)) as pdf:
                    if not 1 <= len(pdf.pages) <= 40:
                        raise ValueError("公告页数待核")
                    text = "\n".join(p.extract_text() or "" for p in pdf.pages)
                on, event = notice_event(text, sid[:6], title)
                if event["type"] == "split" and SPLIT_RESULT.fullmatch(title) and on > public:
                    raise ValueError("拆分结果的生效日晚于公告披露日")
                if event["type"] in ("split", "split_plan"):
                    event["id"] = url
                documents.append(Batch([fact("event", on, public, url, event)], raw))
                evidence.append((url, sha256(raw).hexdigest()))
            except InterruptedError:
                raise
            except (StockError, ValueError, KeyError, OSError, PSException, PdfminerException) as exc:
                reason = str(exc) if isinstance(exc, ValueError) else "公告原件请求或读取失败"
                issues.append(public + " " + title + "（" + reason[:100] + "）")
                if SPLIT.search(title):
                    pending.append(public)
    yield from documents
    digests = [sha256(raw).hexdigest() for _, raw, _, _ in pages]
    version = sha256(json.dumps([digests, evidence, issues], ensure_ascii=False).encode()).hexdigest()
    for i, (url, raw, _, count) in enumerate(pages, 1):
        data = dict(fund=sid, start=first, end=last, basis="notices", status="unresolved" if issues else "checked",
                    page=i, pages=len(pages), total=count, version=version)
        if issues:
            data["detail"] = "、".join(issues)
        if pending:
            data["pending_from"] = min(pending)
        yield Batch([fact("share_review", first, checked, url, data)], raw)


def valid_receipt(data, sid, first, public, source, original):
    """持久保存的有效区间必须绑定该基金的完整原件及日期。"""
    from urllib.parse import parse_qs, urlsplit
    from .official import ANN, ANNOUNCEMENTS

    if (not isinstance(data, dict) or data.get("start") != first or not first <= data.get("end", "") <= public
            or date.fromisoformat(data["end"]).isoformat() != data["end"]):
        return False
    link = urlsplit(source)
    if data.get("basis") == "report":
        return bool(original and data.get("status") == "checked" and link.path.lower().endswith(".pdf")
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
    """每个报告及每次完整索引只在自身覆盖期内有效。相同区间的更正按可知顺序处理。"""
    latest, received = {}, {}
    for record in sorted(reviews, key=lambda r: r["public"]):
        data = record["data"]
        first, last = data["start"], data["end"]
        key = (data["basis"], first, record["source"].split("#")[0] if data["basis"] == "report" else "")
        version = (data.get("version"), last, data["status"])
        received.setdefault((key, version), set()).add(data.get("page", 1))
        latest[key] = (version, data)
    result = []
    for key, (version, data) in latest.items():
        status = data["status"]
        if received[key, version] != set(range(1, data.get("pages", 1)+1)):
            status = "partial"
        result.append(dict(data, status=status))
    return result


def share_factor(on, item, events, ranges, previous_day=None):
    """份额事件按生效日使用一次；一般交易日只在已核对的资料范围内采用倍率一。"""
    from .performance import number
    by_day = {}
    planned = set()
    for e in events:
        if e.get("type") == "split_plan":
            planned.add(e.get("effective", on))
        if e.get("type") == "split":
            by_day.setdefault(e.get("effective", on), set()).add(number(e.get("factor"), positive=True))
    if planned - by_day.keys():
        return None, "份额拆分安排尚缺生效日的结果公告"
    multiplier = Decimal(1)
    for factors in by_day.values():
        if len(factors) != 1 or None in factors:
            return None, "同日份额折算比例缺失或冲突"
        multiplier *= next(iter(factors))
    legacy = number(item.get("share_factor"), positive=True)
    if by_day:
        if legacy not in (None, 1, multiplier):
            return None, "同日份额折算比例冲突"
        return multiplier, ""
    if legacy is not None and legacy != 1:
        return legacy, ""
    applicable = [r for r in ranges if r["start"] <= on <= r["end"]]
    if any(r["status"] == "checked" and r["basis"] == "report" for r in applicable):
        return Decimal(1), ""
    first = (date.fromisoformat(previous_day) + timedelta(days=1)).isoformat() if previous_day else on
    pending = next((r for r in ranges if r.get("pending_from", "9999") <= on
                    and first <= r.get("pending_until", "9999")), None)
    if pending:
        return None, "份额折算公告待核：" + pending["detail"]
    if legacy == 1 or (item.get("events_verified") is True and
                       all(e.get("type") in ("dividend", "split") for e in events)):
        return Decimal(1), ""
    if any(r["status"] == "checked" for r in applicable):
        return Decimal(1), ""
    if applicable:
        reason = {"failed":"公告请求失败或分页校验失败", "partial":"公告分页不完整", "unresolved":"公告内容待核"}
        r = applicable[-1]
        return None, reason.get(r["status"], "区间待核") + ("：" + r["detail"] if r.get("detail") else "")
    return None, "已有折算核验区间未覆盖该日" if ranges else "尚未采集份额折算核验资料"
