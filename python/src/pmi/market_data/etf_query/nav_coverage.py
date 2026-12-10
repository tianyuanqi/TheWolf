"""管理人净值的逐 ETF、逐字段覆盖。月回执记录实际披露和可重试缺口。"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from .history import months, trading_dates
from .manager import for_company, DATA_TYPES, NAV_FIELDS, NavSource
from .identity import money_market


STATUS = {
    "source_not_connected": "来源未接入",
    "mapping_missing": "产品映射缺失",
    "request_failed": "请求失败",
    "not_checked": "尚未核查",
    "not_published": "尚未发布",
    "history_incomplete": "历史覆盖不足",
    "covered": "已核对",
}


def failure(source, sid, status, first, last):
    """单段失败保留旧披露键，供下一次更新重试。"""
    return {f"{status}:{field}": [first, last] for field in source.fields(sid)}


def reported_days(receipt):
    """任一净值字段的已存披露日都可用于发现另一字段漏存，含旧版月回执。"""
    return {on for field in NAV_FIELDS for on in receipt[2].get(field, ())} if receipt else set()


def pending_fields(source: NavSource, sid: str, first: str, last: str, end: str, observed: str,
                   dates: set, disclosed: dict, known: dict, prior) -> dict:
    """交易日对账限已核实的日披露产品。近期末日未披露与历史缺口分别记录。"""
    sessions = set(trading_dates(first, last))
    product = (source.products or {}).get(sid)
    previously = reported_days(prior)
    expected = dates | previously
    if product and product.trading_daily:
        expected.update(sessions)
    # 只有当前目标交易日的成功查询可以说明该日尚未发布。
    yesterday = (date.fromisoformat(observed) - timedelta(days=1)).isoformat()
    next_day = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    current_end = last == end and end in sessions and not trading_dates(next_day, yesterday)
    if current_end:
        expected.add(end)
    pending = {}
    for field in source.fields(sid):
        missing = {on for on in expected if on not in disclosed.get(field, ()) and field not in known.get(on, ())}
        if current_end and end in missing and end not in dates and end not in previously:
            pending["not_published:" + field] = [end]
            missing.remove(end)
        if missing:
            pending["history_incomplete:" + field] = sorted(missing)
        elif not dates and not any(field in known.get(d, ()) for d in sessions):
            historical = sessions - {end} if current_end else sessions
            if historical:
                pending["history_incomplete:" + field] = sorted(historical)
    return pending


@dataclass(frozen=True)
class Coverage:
    """一只 ETF 的一类数据，保存披露日和各状态各自涉及的日期或范围。"""
    kind: str
    dates: tuple[str, ...]
    reasons: dict[str, tuple[str, ...]]

    def as_dict(self) -> dict:
        return dict(kind=self.kind, label=DATA_TYPES[self.kind], summary=self.description(),
                    count=len(self.dates), first=self.dates[0] if self.dates else None,
                    last=self.dates[-1] if self.dates else None,
                    reasons=[dict(code=state, dates=list(dates)) for state, dates in self.reasons.items()])

    def description(self) -> str:
        parts = []
        if self.dates:
            parts.append(f"已存 {len(self.dates)} 个披露日（{self.dates[0]} 至 {self.dates[-1]}）")
        for state, dates in self.reasons.items():
            text = STATUS[state]
            if dates:
                text += " " + dates[0]
                if dates[-1] != dates[0]:
                    text += " 至 " + dates[-1]
            parts.append(text)
        return "，".join(parts)


def coverage(fund: dict, saved: dict, facts: list, start: str, end: str) -> list[Coverage]:
    """按目标窗口汇总原件对应的事实和检查凭据；交易所数据不会抬高管理人覆盖。"""
    source, sid = for_company(fund.get("manager")), fund["id"]
    actual = defaultdict(set)
    if source:
        for row in facts:
            if (row["kind"] == "manager_nav" and start <= row["date"] <= end
                    and source.matches(row["source"], sid)):
                for field in NAV_FIELDS:
                    if row["data"].get(field) is not None:
                        actual[field].add(row["date"])
    result = []
    for kind in DATA_TYPES:
        dates = tuple(sorted(actual[kind]))
        reasons = defaultdict(set)
        if not source or kind not in source.fields(sid) or money_market(fund):
            reasons["source_not_connected"]
        elif not source.mapped(sid):
            reasons["mapping_missing"]
        else:
            checked = False
            unexamined = []
            for first, last in months(start, end):
                receipt = saved.get((source.key, first))
                if not receipt:
                    unexamined.extend((first, last))
                    continue
                if receipt[0] and receipt[0] < last:
                    unexamined.extend(((date.fromisoformat(receipt[0]) + timedelta(days=1)).isoformat(), last))
                checked |= bool(receipt[0])
                for key, values in receipt[3].items():
                    state, _, field = key.partition(":")
                    if field == kind and state in STATUS:
                        # 老回执只说明当时未登记。现已绑定的产品还需首次核对这个月。
                        if state == "mapping_missing" and not source.identity_page and source.mapped(sid):
                            state = "not_checked"
                        for on in values:
                            if start <= on <= end:
                                reason = "history_incomplete" if state == "not_published" and on != end else state
                                reasons[reason].add(on)
                    elif key == kind or key == "no_disclosure":
                        for on in values:
                            if start <= on <= end:
                                reasons["history_incomplete"].add(on)
                lost = {on for on in reported_days(receipt) if start <= on <= end} - actual[kind]
                if lost:
                    reasons["history_incomplete"].update(lost)
            if unexamined:
                reasons["history_incomplete" if checked or dates else "not_checked"].update(unexamined)
            if not reasons:
                reasons["covered" if checked else "not_checked"]
        result.append(Coverage(kind, dates, {k: tuple(sorted(v)) for k, v in reasons.items()}))
    return result
