"""用本基金已保存的定期报告限定未读分红公告的影响时间，不推算除息日或再投资价格。"""
from bisect import bisect_right
from functools import lru_cache
from io import BytesIO
import re

import pdfplumber
from pdfminer.pdfdocument import PDFNoOutlines
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from ..storage.originals import Originals
from .events import _on
from .reports import report_period
from .share_review import CASH, SPLIT, _title

DECLARATION = re.compile(r"(?:收益分配|利润分配|分红)(?:的)?公告$")
REPORT_SECTIONS = ("基金利润分配情况的说明", "资产负债表日后事项")
DAY = r"20\d{2}年\d{1,2}月\d{1,2}日"


def _statement(text):
    """登记日仅用于匹配同次分配。已执行次数仅用于同一报告期内唯一的正式公告。"""
    if re.search(r"[A-IZ]类(?:基金)?份额|下属分级基金", text):
        return False, set()
    single = bool(re.search(r"本基金本报告期(?:内)?(?:实施|进行)(?:了)?(?:利润|收益)分配[1一]次", text))
    anchors = set()
    for pattern in (r"于(" + DAY + r")(?:进行(?:了)?(?:收益|利润)?分配|派发(?:了)?现金红利)",
                    r"权益登记日(?:为)?(" + DAY + r")[，,][^。]{0,30}每10份基金份额分红数",
                    r"已发布的本基金分红公告[，,]向截至(" + DAY + r")止登记在册的全体基金份额持有人[，,]按每10份基金份额派发红利"):
        for match in re.finditer(pattern, text):
            on = _on(match[1])
            context = text[max(0,match.start()-240):match.start()+3]
            if on and ("本基金" in context or "本基金" in match[0]) and not any(
                    w in context[-9:] for w in ("计划", "预计", "拟", "将")):
                anchors.add(on.isoformat())
    return single, anchors


@lru_cache(maxsize=128)
def _report(database, original):
    """复用已核过基金身份的原件。只读利润分配、日后事项及目录定位的管理人报告。"""
    return report_evidence(Originals(database).get(original))


def report_evidence(raw):
    with pdfplumber.open(BytesIO(raw)) as pdf:
        pages = set()
        page_ids = {p.page_obj.pageid:i for i,p in enumerate(pdf.pages)}
        try:
            for _, title, dest, action, _ in pdf.doc.get_outlines():
                if not any(term in title.replace(" ", "") for term in REPORT_SECTIONS):
                    continue
                dest = dest or (action or {}).get("D")
                key = getattr(dest[0], "objid", None) if isinstance(dest, list) and dest else None
                if key in page_ids:
                    pages.update((page_ids[key], page_ids[key]+1))
        except PDFNoOutlines:
            pass
        if not pages:
            contents = "\n".join((p.extract_text() or "").replace(" ", "") for p in pdf.pages[:5])
            sections = dict((name, int(page)) for name, page in re.findall(
                r"(管理人报告|托管人报告|基金利润分配情况的说明|资产负债表日后事项)[.．…]+(\d+)", contents))
            for name in REPORT_SECTIONS:
                if name in sections:
                    pages.update(range(sections[name]-1, sections[name]+2))
            if "管理人报告" in sections and "托管人报告" in sections:
                left, right = sections["管理人报告"], sections["托管人报告"]
                pages.update(range(left-1, min(right+2, left+12)))
        single, anchors = False, set()
        for index in sorted(pages):
            if 0 <= index < len(pdf.pages):
                content = "".join((pdf.pages[index].extract_text() or "").split())
                once, dates = _statement(content)
                single |= once
                anchors.update(dates)
        return single, tuple(sorted(anchors))


def payout_bounds(facts, *, documents=None, database=None):
    notices = sorted({(r["public"], r["source"], _title(r["data"]["title"])) for r in facts
                      if r["kind"] == "notice" and CASH.search(_title(r["data"]["title"]))
                      and not SPLIT.search(_title(r["data"]["title"]))})
    events = {r["source"]:r["date"] for r in facts if r["kind"] == "event" and r["data"].get("type") == "dividend"}
    declared_dates = [d for d, _, _ in notices]
    bound_by_notice = {events[url] for _,url,_ in notices if url in events}
    paid = sorted({on for source,on in events.items() if "#page=" in source} - bound_by_notice)
    bounds = {}
    pending = []
    for public, url, title in notices:
        if url in events or not DECLARATION.search(title) or re.search(r"计划|延期|更正|提示|拟|取消", title):
            continue
        following = bisect_right(declared_dates, public)
        next_notice = declared_dates[following] if following < len(notices) else "9999"
        if declared_dates.count(public) != 1:
            continue
        matches = [on for on in paid if public <= on < next_notice]
        if len(matches) == 1:
            bounds[url] = (matches[0], True)
        else:
            pending.append((public, url, next_notice))
    if not pending or not documents:
        return bounds
    reports = {(r["date"],r["public"],r["source"]) for r in facts if r["kind"]=="notice"
               and r["source"] in documents and report_period(r["data"]["title"]) == r["date"]
               and re.search(r"年度报告|中期报告", _title(r["data"]["title"]))}
    for period, published, source in sorted(reports, key=lambda r:r[1]):
        year = period[:4] + "-01-01"
        candidates = [(d,u,end) for d,u,end in pending if u not in bounds and year <= d <= published]
        if not candidates:
            continue
        try:
            evidence = documents[source]
            single, anchors = _report(database, evidence) if isinstance(evidence, str) else evidence
        except (KeyError, ValueError, TypeError, OSError, PSException, PdfminerException):
            continue
        in_period = [d for d in declared_dates if year <= d <= period]
        for d, url, end in candidates:
            observed = [on for on in anchors if d <= on < end and on <= published]
            if len(observed) == 1:
                bounds[url] = (period if observed[0] <= period else published, False)
            elif single and in_period == [d]:
                bounds[url] = (period, False)
    return bounds
