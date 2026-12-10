"""从同份定期报告核对期间、利润分配及份额拆分，保留每一项证据的公开时间。"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

from .history import trading_dates
from .reports import shares_reconcile
from pmi.market_data.etf_flow.model import FlowError


def _compact(value: str | None) -> str:
    return "".join((value or "").split())


_DATE = re.compile(r"(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日")
_RANGE = re.compile(r"本报告期(?:自|为)(20\d{2}年\d{1,2}月\d{1,2}日)起?至((?:20\d{2}年)?\d{1,2}月\d{1,2}日)止")
_NONE = re.compile(r"(?:本基金(?:在)?本报告期(?:内)?|本报告期内[，,]?本基金)(?:未(?:进行|实施|发生)?(?:利润分配|收益分配|分红)|未向基金份额持有人分配利润)")
_EX_NAV = re.compile(r"(?:场内(?:基金)?份额|本基金全部份额)(?:的|[，,])?红利再投资(?:的)?(?:份额|金额)?"
                     r"(?:按照|按|以)除息日(?:的)?(?:基金份额|本基金份额|本基金的基金份额)净值(?:计算|折算|转换)")
_DIVIDEND_RMB = re.compile(r"利润分配情况(?:[—－-]{1,3}[\u4e00-\u9fff]{1,32})?(?:金额)?单位[:：]人民币元")
_AMOUNT = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def _on(text: str, year: int | None = None) -> date | None:
    m = _DATE.fullmatch(text)
    if m and (m[1] or year):
        try:
            return date(int(m[1] or year), int(m[2]), int(m[3]))
        except ValueError:
            pass
    return None


def _value(raw: str) -> Decimal | None:
    return Decimal(raw.replace(",", "")) if _AMOUNT.fullmatch(raw) else None


def _split_proof(text: str) -> bool:
    """本期变动表的无拆分栏和期初、申购、赎回、期末份额须能同时对上。"""
    if "开放式基金份额变动" not in text:
        return False
    # 季报用“报告期期间”，中报常用“本报告期”。只对这张表的行名归一。
    lines = [re.sub(r"^(减[:：])?(?:本)?报告期(?:期间)?", r"\1本报告期", _compact(line))
             for line in text.splitlines()]
    if not any(re.fullmatch(r"本报告期基金拆分变动份额(?:[（(][^）)]{1,30}[）)])?(?:[-—]|0(?:\.0+)?)", line) for line in lines):
        return False
    labels = ("本报告期期初基金份额总额", "本报告期基金总申购份额",
              "本报告期基金总赎回份额", "本报告期期末基金份额总额")
    amounts = []
    for label in labels:
        results = [line.split(label)[1] for line in lines if re.fullmatch(r"(?:减[:：])?" + label + r"[\d,.]+", line)]
        if len(results) != 1 or (amount := _value(results[0])) is None:
            return False
        amounts.append(amount)
    first, purchases, redemptions, final = amounts
    return shares_reconcile(final, first, purchases, -redemptions)


class ReportEvents:
    """按页接收已核对身份的报告；只有完整、可加总的本期分红表才能证明其他日期无分红。"""

    def __init__(self) -> None:
        self.periods: set[tuple[date, date]] = set()
        self.split_pages: list[int] = []
        self.no_dividend_pages: list[int] = []
        self.reinvest_page: int | None = None
        self.table_page: int | None = None
        self.awaiting: int | None = None
        self.distributions: list[tuple[date, Decimal, int]] = []
        self.total: Decimal | None = None
        self.invalid_table = False
        self.split_change_page: int | None = None

    def observe(self, page_no: int, page: Any, text: str) -> None:
        """复用 PDF 的文本层，仅读取利润分配表及其续页。"""
        compact = _compact(text)
        if page_no <= 5:
            for match in _RANGE.finditer(compact):
                start = _on(match[1])
                finish = _on(match[2], start.year) if start else None
                if start and finish and start <= finish:
                    self.periods.add((start, finish))
        if _split_proof(text):
            self.split_pages.append(page_no)
        if "开放式基金份额变动" in compact:
            for line in text.splitlines():
                change = re.search(r"拆分变动份额(?:[（(][^）)]*[）)])?([-−]?[\d,.]+)$", _compact(line))
                if change and _value(change[1].lstrip("-−")):
                    self.split_change_page = page_no
        if _NONE.search(compact):
            self.no_dividend_pages.append(page_no)
        if _EX_NAV.search(compact):
            self.reinvest_page = page_no
        next_page = self.awaiting == page_no
        has_header = ("除息日" in compact or ("场内除" in compact and "场外除" in compact))
        if not next_page and not (has_header and "利润分配" in compact):
            return
        self.awaiting = None
        found = False
        for table in page.extract_tables():
            rows = [[s for cell in row if (s := _compact(cell))] for row in table]
            if not rows:
                continue
            heading = "".join(c for row in rows[:5] for c in row)
            header = all(s in heading for s in ("序号", "权益登记日", "除息日", "每10份基金份额分红数"))
            if header and (not _DIVIDEND_RMB.search(compact) or "场内" not in heading or "场外" not in heading
                           or heading.index("场内") >= heading.index("场外")
                           or not heading.index("权益登记日") < heading.index("除息日") < heading.index("每10份基金份额分红数")):
                self.invalid_table = True
                return
            continuation = bool(next_page and rows[0] and rows[0][0] == str(len(self.distributions) + 1))
            if not header and not continuation:
                continue
            if found:
                self.invalid_table = True
                return
            found = True
            if header:
                if self.table_page is not None and not next_page:
                    self.invalid_table = True
                self.table_page = self.table_page or page_no
            self._read_rows(rows, page_no)
            if self.total is None and not self.invalid_table:
                self.awaiting = page_no + 1

    def _read_rows(self, rows: list[list[str]], page_no: int) -> None:
        for row in rows:
            if not row or not (row[0].isdigit() or row[0] == "合计"):
                continue
            # 布局可能把一个标题拆为多栏，实际数据列必须顺序明确且数量相符。
            if len(row) != 9 or (value := _value(row[4])) is None or self.total is not None:
                self.invalid_table = True
                return
            if row[0] == "合计":
                self.total = value / 10
                continue
            registered, ex = _on(row[1]), _on(row[2])
            if (not registered or not ex or row[0] != str(len(self.distributions) + 1)
                    or value <= 0 or row[3] not in ("-", "—") and not _on(row[3])):
                self.invalid_table = True
                return
            self.distributions.append((ex, value / 10, page_no))

    def share_review(self, period: str, published: str, url: str) -> list[dict]:
        """份额变动表可独立证明本报告期的拆分情况，无需同时披露分红。"""
        if len(self.periods) != 1 or not self.split_change_page and len(self.split_pages) != 1:
            return []
        first, last = next(iter(self.periods))
        if last.isoformat() != period or published < period or (last-first).days > 366:
            return []
        page = self.split_change_page or self.split_pages[0]
        fields = dict(start=first.isoformat(), end=period, status="checked", basis="report")
        if self.split_change_page:
            fields.update(status="unresolved", split_change=True, detail="本期报告列有拆分变动份额")
        return [dict(kind="share_review", date=first.isoformat(), public=published,
                     source=f"{url}#page={page}", data=fields)]

    def rows(self, period: str, published: str, url: str) -> list[dict]:
        """分红发生日和两种证据公开日各自保存。再投资价格未知时保留每份现金原值。"""
        if len(self.periods) != 1 or self.invalid_table:
            return []
        start, end = next(iter(self.periods))
        if end.isoformat() != period or published < period or (end-start).days > 366:
            return []
        try:
            dates = trading_dates(start.isoformat(), period)
        except FlowError:
            return []
        if self.table_page is not None:
            valid = (not self.no_dividend_pages and bool(self.distributions) and self.total is not None
                     and self.total == sum(row[1] for row in self.distributions)
                     and all(ex.isoformat() in dates for ex, _, _ in self.distributions)
                     and len({r[0] for r in self.distributions}) == len(self.distributions))
            if not valid:
                return []
            dividend_page = self.table_page
        elif self.no_dividend_pages:
            dividend_page = self.no_dividend_pages[0]
        else:
            return []

        events: dict[str, dict] = {}
        facts = []
        for ex, amount, page_no in self.distributions:
            if self.reinvest_page:
                event = {"type": "dividend", "per_unit": str(amount), "reinvest_at_ex_nav": True,
                         "reinvestment_basis_page": self.reinvest_page}
            else:
                event = {"type": "dividend", "per_unit": str(amount)}
            events[ex.isoformat()] = event
            facts.append(dict(kind="event", date=ex.isoformat(), public=published,
                              source=f"{url}#page={page_no}", data=event))
        for on in dates:
            fields = {"income_verified": True}
            if len(self.split_pages) == 1 and not self.split_change_page:
                fields.update(events_verified=True, verified_events=[events[on]] if on in events else [],
                              split_evidence_page=self.split_pages[0])
            facts.append(dict(kind="daily", date=on, public=published, source=f"{url}#page={dividend_page}", data=fields))
        return facts
