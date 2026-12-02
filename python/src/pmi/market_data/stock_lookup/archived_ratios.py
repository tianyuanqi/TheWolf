"""手动同步时复用同一披露版本中已存的单季比率及其计算依据。"""

from collections import defaultdict
from hashlib import sha256

from pmi.market_data.storage.database import digest
from .catalog import BOARDS, official
from .eps_filing import filing_inputs
from .mairui_finance import conflicting_cells, edition_key, number
from .research import extract_for
from .research_finance import merge_annual_ratios, suitable_ratio_cell
from .sources import StockError, decode, local_bytes


def with_archived_ratios(root, sid, editions, saved_editions=()):
    """只匹配固定来源清单和报告摘要。同日多版不以文件顺序选取。"""
    try:
        plan = decode(local_bytes(root / sid / "plan.json", 2 * 1024 * 1024))
        spec = plan["parts"]["finance"]
        if plan["stock_id"] != sid or not isinstance(spec, dict) or spec.get("file") != "finance.json":
            return editions
        raw = local_bytes(root / sid / "finance.json", 4 * 1024 * 1024)
        if sha256(raw).hexdigest() != spec["sha256"]:
            return editions
        manifest = decode(raw)
        if manifest["stock_id"] != sid or manifest["kind"] != "finance" or not isinstance(manifest.get("rows"), list):
            return editions
        index = defaultdict(list)
        for row in manifest["rows"]:
            if isinstance(row, dict) and isinstance(row.get("date"), str) and isinstance(row.get("published_at"), str):
                index[row["date"], row["published_at"]].append(row)
    except (OSError, StockError, ValueError, KeyError, TypeError):
        return editions
    # 旧库已核对过的附注也是结构化输入。手动下载只复用同一披露版本的数字。
    saved_filings = {}
    for entry in saved_editions:
        data = entry["supplement"]
        filing = data.get("eps_filing")
        if (isinstance(filing, dict) and all(filing.get(key) for key in ("published", "reference", "version", "note"))
                and data.get("stock_id") == sid and "eps_filing" not in data.get("conflicts", {})):
            saved_filings[entry["row"]["date"], filing["published"], filing["reference"], filing["version"]] = filing
    result = []
    for edition in editions:
        period, public, url = edition_key(edition)
        candidates = [r for r in index[period, public] if not url or url == r.get("evidence")]
        if len(candidates) == 1:
            try:
                archived = candidates[0]
                saved = saved_filings.get((period, public, archived["evidence"], archived["sha256"]))
                edition = merge_ratio_cells(root, sid, edition, archived, saved_filing=saved)
            except (OSError, StockError, ValueError, KeyError, TypeError, AttributeError):
                pass  # 一份可选摘录有误只影响它自己的补列。
        result.append(edition)
    return result


def merge_ratio_cells(root, sid, edition, archived, *, saved_filing=None):
    period, public, url = edition_key(edition)
    reference = archived["evidence"]
    if not official(reference, BOARDS[sid.split(".")[1]][2]):
        return edition
    report = extract_for(root, sid, archived["sha256"], period, public)
    data = edition["supplement"]
    if not report or data.get("trend", {}).get("changed") or not public:
        return edition
    # 缺公告链接时，按各指标自己的累计值及累计利润核对版本。
    matches = {}
    for key in ("parent", "roe", "eps"):
        api = number(data.get("facts", {}).get(key, {}).get("value"))
        local = number(report.get("facts", {}).get(key, {}).get("value"))
        matches[key] = bool(url) if api is None or local is None else api == local
    if not matches["parent"] or not (matches["roe"] or matches["eps"]):
        return edition
    supplement = dict(data)
    conflicts = dict(data.get("conflicts", {}))
    if matches["eps"]:
        if root is not None:
            supplement["eps_filing"] = filing_inputs(None, sid, archived, report)
            if saved_filing and saved_filing.get("note"):
                supplement["eps_filing"]["note"] = saved_filing["note"]
            note = supplement["eps_filing"].get("note")
            if note:
                facts = dict(report.get("facts", {}))
                facts.setdefault("ordinary", dict(value=note["ordinary"], unit="元", ratio_scope="eps",
                                 proof=note["page"] + " 基本每股收益附注 普通股股东应占利润"))
                shares = dict(value=note["weighted"], unit="股", weighting="months",
                              proof=note["page"] + " 基本每股收益附注 累计发行在外普通股加权平均数")
                if number(note["bonus"]):
                    shares["share_basis"] = f"{period[:4]}年期初{note['opening']}股，送转{note['bonus']}股"
                facts.setdefault("weighted_shares", shares)
                report = dict(report, facts=facts)
        basis = report.get("trend", {})
        flags = {k:True for k in ("changed","weighted_changed") if basis.get(k) is True}
        if isinstance(basis.get("ordinary_basis"), str) and basis["ordinary_basis"].strip():
            flags["ordinary_basis"] = f"{reference} · {basis['ordinary_basis']}"
        if flags:
            supplement["eps_basis"] = flags
    units = {"ordinary":"元", "weighted_equity":"元", "weighted_shares":"股", "roe":"%", "eps":"元/股"}
    for group, keys in (("quarter", units), ("facts", ("ordinary", "weighted_equity", "weighted_shares"))):
        cells = dict(data.get(group, {}))
        for key in keys:
            if key != "ordinary" and not matches["eps" if key in ("eps","weighted_shares") else "roe"]:
                continue
            item = report.get(group, {}).get(key) or {}
            val, proof = number(item.get("value")), item.get("proof")
            name = group + "." + key
            if val is None or not isinstance(proof, str) or not proof.strip() or name in conflicts:
                continue
            details = report.get("column_sources", {}).get(group, {}).get(key, {})
            if any(source.get("unit", units[key]) != units[key] for source in (details, item)):
                continue
            if not (item.get("unit") or details.get("unit")) and item.get("source_unit", units[key]) != units[key]:
                continue
            if (group == "facts" and key in conflicts) or not suitable_ratio_cell(key, {**details, **item}, period, single=group=="quarter"):
                continue
            cell = dict(value=str(val), unit=units[key], table="已存定期报告", column=proof, target_period=period,
                        report_sha256=archived["sha256"], proof=f"{reference} · {proof}")
            if key == "ordinary" and matches["eps"] != matches["roe"]:
                cell["ratio_scope"] = "eps" if matches["eps"] else "roe"
            elif item.get("ratio_scope") == "eps":
                cell["ratio_scope"] = "eps"
            if key == "weighted_shares":
                cell.update({k:item[k] for k in ("weighting","share_basis") if isinstance(item.get(k),str) and item[k]})
                if cell.get("weighting") not in (None,"days","months"):
                    continue
            if key in cells:
                if conflicting_cells(key, cells[key], cell):
                    conflicts[name] = [cells.pop(key), cell]
                elif key == "weighted_shares":
                    if any(k in cell and not cells[key].get(k) for k in ("weighting", "share_basis")):
                        cells[key] = {**cell, **cells[key], "proof":cells[key]["proof"] + "，" + cell["proof"]}
                continue
            cells[key] = cell
        if cells or group in data:
            supplement[group] = cells
    if conflicts:
        supplement["conflicts"] = conflicts
    if period.endswith("12-31"):
        annual = [dict(r, proof=f"{reference} · {r['proof']}") for r in report.get("reported_quarters", [])
                  if isinstance(r, dict) and matches.get(r.get("key")) and r.get("key") in ("roe","eps")
                  and isinstance(r.get("proof"), str) and r["proof"].strip()]
        merge_annual_ratios(supplement, annual, [s for s in report.get("quarter_conflicts", []) if matches.get(s[1])])
    if data == supplement:
        return edition
    return dict(row=dict(edition["row"], sha256=digest([sid, period, url, public, supplement])), supplement=supplement)
