"""同一原件的字段覆盖，以及与已命中目录独立的自然季度核对。"""

from pmi.market_data.history_config import history_years
from datetime import date
import re

from .research_finance import ENDS, METRICS, Report
from .sources import StockError


RULE_VERSION = 1
FINANCE_RULE_VERSION = 5

REPORT_KINDS = ("finance", "annual", "interim")
LABELS = {"revenue": "营业总收入", "parent": "归母净利润", "adjusted": "扣非归母净利润",
          "roe": "加权平均净资产收益率", "net_margin": "销售净利率", "gross_margin": "销售毛利率",
          "cash_ps": "每股经营现金流", "eps": "基本每股收益", "profile": "主营业务",
          "product": "产品", "industry": "行业", "region": "地区", "denominator": "收入分母"}


def rule_version(kind: str) -> int:
    """财务和经营独立标识提取版本，供同原件手动补提。"""
    return FINANCE_RULE_VERSION if kind == "finance" else RULE_VERSION


class FinanceFailure(StockError):
    def __init__(self, periods: dict, index_issue: str | None, message="没有可校验的财务期间"):
        self.periods = periods
        messages = [f"{end} · {issue}" for end, issue in sorted(periods.items())]
        if index_issue:
            messages.append(index_issue)
        super().__init__("stock_input_invalid", message + "：" + "；".join(messages or ["截至该日未找到财报"]))


def finance_fields(row: dict, extract: dict) -> dict:
    report = Report(row, extract)
    fields = {}
    for key in METRICS:
        figure = report.metric(key, None, False)
        if figure.value is not None:
            state = "extracted" if key in report.facts else "calculated"
        elif key in extract.get("inapplicable", {}) or figure.reason in ("营业收入为零", "计算分母为零"):
            state = "inapplicable"
        elif key in extract.get("undisclosed", {}):
            fields[key] = dict(state="undisclosed", evidence=extract["undisclosed"][key])
            continue
        else:
            state = "pending"
        fields[key] = dict(state=state, evidence=figure.proof or figure.reason)
    return fields


def business_fields(business: dict) -> dict:
    fields = {}
    for key in ("profile", "product", "industry", "region", "denominator"):
        pages = []
        if key == "profile" and business["profile"]:
            pages = [business["profile_page"]]
        elif key == "denominator" and business["total"] is not None:
            pages = [business["total_page"]]
        elif key in ("product", "industry", "region"):
            pages = sorted({r["page"] for r in business["lines"] if r["dimension"] == key})
        note = business["notes"].get(key) or LABELS[key] + "尚待核对"
        if pages:
            state, note = "extracted", "、".join(f"p.{p}" for p in pages)
        elif key in business.get("disclosure_pages", {}) and re.search(r"未披露|不适用", note):
            state = "undisclosed" if "未披露" in note else "inapplicable"
            note += f"（p.{business['disclosure_pages'][key]}）"
        else:
            state = "pending"
        fields[key] = dict(state=state, evidence=note)
    return fields


def pending_fields(fields: dict) -> list[str]:
    return [LABELS[key] for key, item in fields.items() if item["state"] == "pending"]


def period_checks(known: dict, excused: dict, cutoff: date, listed: date | None = None, *,
                  missing_reason="公告索引待核，尚无该期全文或明确未披露的依据") -> dict:
    """完整年度逐季核对。本年用已见较晚期次或上一年该期实际披露日作复核线索。"""
    checks = {}
    for year in range(cutoff.year - history_years(), cutoff.year + 1):
        for suffix in ENDS:
            end = f"{year}-{suffix}"
            if end >= cutoff.isoformat() or listed and end < listed.isoformat() or end in known or end in excused:
                continue
            if year == cutoff.year and not any(other > end for other in known):
                previous = known.get(f"{year-1}-{suffix}", {})
                published = previous.get("published_at", "")
                if not published or published[:4] != str(year-1) or published[5:] > cutoff.isoformat()[5:]:
                    continue
            checks[end] = missing_reason
    return checks
