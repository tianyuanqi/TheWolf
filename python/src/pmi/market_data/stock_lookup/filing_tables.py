"""从与披露索引同版本的结构化原表提取五模块用值，保留中文栏名、单位和页码。"""

from decimal import Decimal, ROUND_HALF_UP

from .filing_coverage import FINANCE_RULE_VERSION, RULE_VERSION, business_fields, finance_fields
from .research import DIMENSIONS
from .research_finance import BASE_FIELDS, excluded_roe_label, verified_quarter_table
from .sources import _number, invalid


BANK_EXTRACT_VERSION = 2


def needs_bank_refresh(extract: dict) -> bool:
    """辨认老版本已核验的银行净收入摘录，供手动补提同一原件。"""
    return ("合并营业收入按净利息等净收入列报" in extract.get("reasons", {}).get("ps", "")
            and extract.get("bank_extract_version", 0) < BANK_EXTRACT_VERSION)


def check_refresh(previous: tuple, row: dict, extract: dict) -> None:
    """同一份原件补提时，先前核验的本期、比较期和单季读数都必须保全。"""
    _, old_row, old = previous
    cells = {v["label"]: (v["unit"], Decimal(v["value"])) for v in row["values"]}
    if any(cells.get(v["label"]) != (v["unit"], Decimal(v["value"])) for v in old_row["values"]):
        raise invalid("同一原件的本期金额或单位与原有摘录不一致")
    for column in ("facts", "quarter", "prior"):
        fresh = extract.get(column, {})
        if any(k not in fresh or Decimal(fresh[k]["value"]) != Decimal(v["value"])
               for k, v in old.get(column, {}).items()):
            raise invalid("同一原件的辅助字段、单季或比较列与原有摘录不一致")
    for column, cells in old.get("column_sources", {}).items():
        fresh = extract.get("column_sources", {}).get(column, {})
        if any(k not in fresh or v["unit"] != fresh[k]["unit"] for k,v in cells.items()):
            raise invalid("同一原件的单季或比较列单位与原有摘录不一致")
    quarters = {(v["key"], v["quarter"]): Decimal(v["value"]) for v in extract.get("reported_quarters", [])}
    if any(quarters.get((v["key"], v["quarter"])) != Decimal(v["value"]) for v in old.get("reported_quarters", [])):
        raise invalid("同一原件的年报分季度表与已核对读数不一致")


def page_number(value: int) -> int:
    if type(value) is not int or value < 1:
        raise invalid("报告字段缺少有效页码")
    return value


def financial_row(tables: dict, filing: dict) -> tuple[dict, dict]:
    """只取报告本期合并栏。辅助字段按原表名称映射，不从用户行业或独立母公司报表推算。"""
    if tables.get("scope") != "合并":
        raise invalid("财务原表的合并范围未核实")
    rmb = tables.get("currency") == "CNY"
    values, facts, labels, reasons = [], {}, set(), {}
    if not rmb:
        reasons = {key: "报告的人民币列报单位尚未核实" for key, unit in BASE_FIELDS.values() if unit != "%"}
    if tables.get("ps_note"):
        reasons["ps"] = tables["ps_note"]
    if tables.get("roe_note"):
        reasons["roe"] = tables["roe_note"]
    if tables.get("revenue_note"):
        reasons["revenue"] = tables["revenue_note"]
    extra = {
        "营业成本": "cost",
        "合并净利润": "net",
        "普通股股东净资产": "equity",
        "期末普通股总股数": "shares",
        "归属于普通股股东的净利润": "ordinary",
    }
    for label,reason in tables.get("field_conflicts",{}).items():
        key = BASE_FIELDS[label][0] if label in BASE_FIELDS else extra.get(label)
        if key:
            reasons[key] = reason
    for cell in tables["current"]:
        label, unit = cell["label"], cell["unit"]
        if label not in BASE_FIELDS and label not in extra:
            continue
        if not label or label in labels or not unit:
            raise invalid("本期合并财务栏位缺失或重复")
        labels.add(label)
        page = page_number(cell["page"])
        key, expected_unit = (
            BASE_FIELDS[label]
            if label in BASE_FIELDS
            else (extra[label], "股" if extra[label] == "shares" else "元")
        )
        if not rmb and expected_unit != "%":
            reasons[key] = f"p.{page} 原表人民币列报单位尚未核实"
            continue
        if unit != expected_unit or cell.get("value") is None:
            reason = "原表单位与该指标不符" if unit != expected_unit else cell.get("reason") or "原表该栏无值"
            reasons[key] = f"p.{page} {reason}"
            continue
        _number(cell["value"])
        values.append(
            dict(
                label=label,
                value=cell["value"],
                unit=unit,
                source_page=page,
                source_label=cell.get("source_label", label),
                **({k: cell[k] for k in ("source_unit", "source_value")} if "source_value" in cell else {}),
            )
        )
        if label in extra:
            facts[key] = dict(value=cell["value"], proof=f"p.{page} 合并原表 · {cell.get('source_label', label)}")
    if not values:
        raise invalid("尚未从本期合并财报提取到可核对的指标")
    row = dict(
        date=filing["period_end"], published_at=filing["published_at"], sha256=filing["sha256"], values=values
    )
    basis = tables.get("comparable_basis")
    if basis is not None and (not isinstance(basis, str) or not basis.strip()):
        raise invalid("累计报表的可比口径无法核实")
    extract = dict(
        stock_id=filing["stock_id"],
        period=row["date"],
        published=row["published_at"],
        version=filing["sha256"],
        basis=basis,
        facts=facts,
        reasons=reasons,
    )
    if "roe" in reasons:
        extract["quarter_reasons"] = {"roe": reasons["roe"]}
    if rmb and tables.get("trend"):
        extract["trend"] = dict(tables["trend"])
    for cell in tables["current"]:
        if rmb and cell["label"] == "每股经营现金流" and cell["unit"] == "元/股" and cell.get("value") is not None:
            trend = extract.setdefault("trend", {})
            if "cumulative_cash_ps" in trend:
                raise invalid("本期累计每股经营现金流重复")
            _number(cell["value"])
            # 每股披露有时剔除库存股。只有与已核实期末普通股口径一致时才作为累计依据。
            shares = facts.get("shares")
            cash = next((v for v in values if v["label"]=="经营活动现金流量净额"),None)
            if shares and cash and Decimal(shares["value"])>0:
                printed = Decimal(cell["value"])
                per_share = Decimal(cash["value"])/Decimal(shares["value"])
                if per_share.quantize(printed,rounding=ROUND_HALF_UP)!=printed:
                    continue
            elif cell.get("source_unit") == "元/股" and cell.get("source_label") != "每股经营现金流":
                # 只有场外摘要行名时，还缺这笔每股数所用的分母。
                continue
            trend["cumulative_cash_ps"] = dict(value=cell["value"],
                proof=f"p.{page_number(cell['page'])} {cell.get('source_label', cell['label'])} · 本期累计")
    if rmb and tables.get("reported_quarters"):
        clean, conflicts = verified_quarter_table(tables["reported_quarters"])
        extract["reported_quarters"] = clean
        if conflicts:
            extract["quarter_conflicts"] = sorted(conflicts)
    if tables.get("bse_extract_version"):
        extract["bse_extract_version"] = tables["bse_extract_version"]
        if tables.get("no_restatement"):
            extract["no_restatement"] = True
    if tables.get("currency_proof"):
        extract["currency_proof"] = tables["currency_proof"]
    if tables.get("operations", {}).get("income", {}).get("net_income_breakdown"):
        extract["bank_extract_version"] = BANK_EXTRACT_VERSION
        if tables.get("parent_basis_page"):
            extract["parent_basis_page"] = page_number(tables["parent_basis_page"])
    metrics = {
        **BASE_FIELDS,
        "合并净利润": ("net", "元"),
        "营业成本": ("cost", "元"),
        "销售毛利率": ("gross_margin", "%"),
        "销售净利率": ("net_margin", "%"),
        "每股经营现金流": ("cash_ps", "元/股"),
        "归属于普通股股东的净利润": ("ordinary", "元"),
        "加权平均发行在外普通股股数": ("weighted_shares", "股"),
        "加权平均普通股净资产": ("weighted_equity", "元"),
    }
    for column in ("quarter", "prior"):
        for cell in tables.get(column, []):
            match = metrics.get(cell["label"])
            if not match or match[1] != cell["unit"] or (not rmb and match[1] != "%"):
                continue
            key = match[0]
            if key == "roe" and excluded_roe_label(cell.get("source_label", cell["label"])):
                continue
            dest = extract.setdefault(column, {})
            if key in dest:
                raise invalid("同一财务指标的单季度或比较栏重复")
            _number(cell["value"])
            page = page_number(cell["page"])
            basis_label = "本报告期单季" if column == "quarter" else "上年同期可比列"
            if column == "prior" and cell.get("adjusted") is True:
                basis_label = "上年同期调整后"
            dest[key] = dict(value=cell["value"], proof=f"p.{page} {cell['label']} · {basis_label}")
            extract.setdefault("column_sources", {}).setdefault(column, {})[key] = dict(
                page=page, unit=cell["unit"], source_label=cell.get("source_label", cell["label"]),
                source_unit=cell.get("source_unit", cell["unit"]), source_value=cell.get("source_value", cell["value"]))
    for note in tables.get("inapplicable", []):
        match = metrics.get(note["label"])
        if match and isinstance(note["reason"], str) and note["reason"].strip():
            page = page_number(note["page"])
            extract.setdefault("inapplicable", {})[match[0]] = f"{note['reason']}（p.{page}）"
    for cell in tables["current"]:
        key = metrics.get(cell["label"])
        reason = cell.get("reason", "")
        if key and cell.get("value") is None and isinstance(reason, str) and "未披露" in reason:
            extract.setdefault("undisclosed", {})[key[0]] = f"p.{page_number(cell['page'])} {reason}"
    extract.update(extract_version=FINANCE_RULE_VERSION, fields=finance_fields(row, extract))
    return row, extract


def business_extract(tables: dict) -> dict:
    """只提取可定位的主营段落和按元列示的收入构成，各维度保留报告已说明的缺项。"""
    section = tables.get("operations", {})
    profile = section.get("profile") or {}
    text = profile.get("text", "").strip()
    page = page_number(profile["page"]) if text else None
    table = section.get("income") or {}
    total, lines, notes = None, [], {}
    denominator_note = ""
    if table.get("unit") == "元" and (tables.get("currency") == "CNY" or table.get("currency") == "CNY"):
        total = table.get("total")
        if total is not None:
            _number(total)
            page_number(table["page"])
            sales = [r for r in tables.get("current", []) if r["label"] == "营业收入" and r["unit"] == "元"]
            if sales and (len(sales) != 1 or _number(sales[0]["value"]) != Decimal(total)):
                total = None
                denominator_note = "收入分母与同期合并原表尚未核对，保留已披露的项目金额"
            elif Decimal(total) <= 0:
                denominator_note = "同期收入分母非正，保留已披露的项目金额"
        for dim in DIMENSIONS:
            names, items = set(), []
            for cell in table.get("rows", []):
                if cell["dimension"] != dim:
                    continue
                name = cell["name"].strip()
                if not name or name in names:
                    raise invalid("本期收入构成项目为空或重复")
                names.add(name)
                _number(cell["amount"])
                items.append(
                    dict(
                        dimension=dim,
                        name=name,
                        amount=cell["amount"],
                        page=page_number(cell["page"]),
                        **({k:cell[k] for k in ("source_unit", "source_amount")} if "source_unit" in cell else {}),
                        elimination=cell.get("elimination") is True
                        or name in ("内部抵销", "内部交易抵销", "分部间抵销"),
                    )
                )
            if (
                total is not None
                and Decimal(total) > 0
                and not any(r["elimination"] for r in items)
                and (sum(Decimal(r["amount"]) for r in items) > Decimal(total))
            ):
                notes[dim] = "该维度与已披露总额无法核对"
            else:
                lines.extend(items)
                if not items:
                    notes[dim] = table.get("notes", {}).get(dim) or "该维度尚未提取核对"
                elif total is None or denominator_note:
                    notes[dim] = denominator_note or "缺少同期同口径收入分母，保留已披露的项目金额"
    for dim, p in table.get("disclosure_pages", {}).items():
        if dim in DIMENSIONS and table.get("notes", {}).get(dim) and not any(r["dimension"] == dim for r in lines):
            page_number(p)
            notes[dim] = table["notes"][dim]
    if not (text or total is not None or lines or notes.keys() & table.get("disclosure_pages", {}).keys()):
        raise invalid("报告已定位，尚未提取到可核对的主营段落或收入构成")
    evidence = {}
    if table.get("source_unit") == "人民币百万元" and total is not None:
        if _number(table["source_total"]) * 1000000 != _number(total):
            raise invalid("营业收入合计与原表百万元金额不符")
        originals = []
        for item in table["rows"]:
            if _number(item["source_amount"]) * 1000000 != _number(item["amount"]):
                raise invalid("收入构成与原表百万元金额不符")
            originals.append(dict(name=item["name"], amount=item["source_amount"], page=item["page"]))
        evidence["income_original"] = dict(unit=table["source_unit"], total=table["source_total"],
                                            page=table["page"], rows=originals)
        if table.get("net_income_breakdown") is True:
            evidence["net_income_breakdown"] = True
    result = dict(profile=text, profile_page=page, total=total, total_page=table.get("page"),
                  lines=lines, notes=notes, **evidence)
    result["disclosure_pages"] = {dim: page_number(p) for dim, p in table.get("disclosure_pages", {}).items()
                                  if dim in notes}
    result.update(extract_version=RULE_VERSION, fields=business_fields(result))
    return result


def check_business_refresh(previous: dict, fresh: dict) -> None:
    """同一 SHA 的补提不得丢失已核验的主营、分母或各维度金额。"""
    if previous.get("profile") and previous["profile"] != fresh["profile"]:
        raise invalid("同一原件的主营段落与原摘录不符")
    if previous.get("total") is not None and (
            fresh["total"] is None or Decimal(previous["total"]) != Decimal(fresh["total"])):
        raise invalid("同一原件的收入分母与原摘录不符")
    amounts = {(r["dimension"], r["name"]): (Decimal(r["amount"]), r.get("elimination", False))
               for r in fresh["lines"]}
    if any(amounts.get((r["dimension"], r["name"])) != (Decimal(r["amount"]), r.get("elimination", False))
           for r in previous.get("lines", [])):
        raise invalid("同一原件的收入构成金额与原摘录不符")
