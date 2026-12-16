"""由本地登记生成市场下载范围，在用户点击后按股、按期间取得对应资料。"""

from pmi.market_data.history_config import history_years
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from urllib.parse import urlsplit

from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.originals import Originals
from .catalog import MARKETS
from .bse_reports import BseReports, HOST as BSE_HOST
from .bse_prices import read_bse_prices
from .bse_financial import needs_refresh as needs_bse_refresh
from .exchange_inputs import UNLIMITED
from .filing_coverage import FINANCE_RULE_VERSION, FinanceFailure, pending_fields, period_checks
from .filing_identity import verify_filing_pages
from .filing_tables import business_extract, check_refresh, financial_row, needs_bank_refresh
from .reports import text_pages
from .research_valuation import shares_at
from .sources import KINDS, MAX_FILE, STOCK_ID, StockError, StockSource, day, decode, invalid, local_bytes
from .sse_reports import PDF_HOSTS, QUERY_HOST, REPORT_KINDS, SseReports
from .sse_prices import PRICE_HOST, read_sse_prices
from .szse import HOST as SZSE_HOST, PDF_HOST as SZSE_PDF_HOST, SzseReports, read_szse_prices

SMALL_FILE = 2 * 1024 * 1024


def market_scope(root: Path, sid: str, today: date, pinned: str | None, *, hosts=(), catalog_member=False,
                 business_source="", structured_finance=False) -> dict:
    """预览仅打开市场的日期及来源登记。重试始终固定首次点击时的资料日期。"""
    market = sid[-2:]
    base = root / "markets" / market
    cutoff = day(pinned) if pinned else today
    if cutoff > today:
        raise invalid("资料截至日晚于本地观察日")
    date_selected = False
    if not pinned:
        try:
            release = decode(local_bytes(base / "current.json", SMALL_FILE))
        except FileNotFoundError:
            release = None
        if release is not None:
            as_of = day(release["as_of"])
            if release.get("market") != market or as_of > today:
                raise invalid("市场资料批次的市场或截至日无法核对")
            stocks = release.get("as_of_stocks")
            if "as_of_stocks" in release and (
                not isinstance(stocks, list)
                or any(not isinstance(s, str) or not STOCK_ID.fullmatch(s) or s[-2:] != market for s in stocks)
            ):
                raise invalid("资料截至日适用的股票身份或市场无法核对")
            if stocks is None or sid in stocks:
                cutoff, date_selected = as_of, True
    try:
        registry = decode(local_bytes(base / str(cutoff) / "sources.json", SMALL_FILE))
    except FileNotFoundError:
        registry = None
    channels = registry["sources"] if registry is not None else {}
    if registry is not None and (
        registry.get("market") != market
        or registry.get("as_of") != str(cutoff)
        or not isinstance(channels, dict)
        or any(not isinstance(v, str) or not v.strip() for v in channels.values())
    ):
        raise invalid("本市场的资料来源登记无法核对")
    parts = {k: {"source": channels[k]} for k in KINDS if k in channels}
    scope = dict(
        stock_id=sid,
        as_of=str(cutoff),
        market=market,
        configured=date_selected or registry is not None,
        registered=registry is not None,
        max_requests=0,
        parts=parts,
        shares_source=channels.get("shares"),
        issues={k: MARKETS[market] + "该项来源尚未核准或未配置" for k in KINDS if k not in channels},
    )
    peers = registry.get("peer_downloads", []) if registry else []
    if not isinstance(peers, list) or any(not isinstance(s, str) or not STOCK_ID.fullmatch(s) or s[-2:] != market for s in peers):
        raise invalid("本市场的同行下载范围无法核对")
    scope["peer_enabled"] = sid in peers and "basic.10jqka.com.cn" in hosts
    registry = registry or {}
    legacy = "sse_periodic" in registry and "official_downloads" not in registry
    grants = registry.get("sse_periodic" if legacy else "official_downloads", {})
    if legacy and market != "SH" or not isinstance(grants, dict):
        raise invalid("交易所资料登记的市场或股票范围无效")
    grant = grants.get(sid)
    if grant is None and catalog_member and not date_selected and not parts:
        try:
            enabled = decode(local_bytes(root / "markets" / "manual.json", SMALL_FILE))["markets"]
        except FileNotFoundError:
            enabled = []
        if not isinstance(enabled, list) or any(m not in MARKETS for m in enabled):
            raise invalid("手动下载市场登记无效")
        if market in enabled:
            grant = dict(reports=True, daily_prices=True, max_requests=UNLIMITED)
            scope["manual"] = True
    if grant is None:
        if not registry and date_selected:
            scope["reason"] = "该股在本次截至日尚未登记可用资料来源。"
        if "official_downloads" in registry or legacy:
            scope["registered"] = bool(parts)
        return scope
    scope["registered"] = bool(parts)
    if not isinstance(grant, dict):
        raise invalid("本股交易所请求范围无效")
    quota = grant.get("max_requests")
    if quota != UNLIMITED and (type(quota) is not int or not 0 <= quota <= 1000):
        raise invalid("本股交易所请求额度无效")
    expiry = grant.get("valid_until")
    valid_until = None if quota == UNLIMITED and expiry is None else day(expiry)
    reason = None
    if not quota or valid_until is not None and valid_until < today:
        reason = "本股交易所请求额度未启用或已到期"
    reports = legacy or grant.get("reports") is True
    if market == "BJ" and grant.get("verified_capital") is True:
        scope["shares_source"] = "北交所公司公告及已核验股本记录"
    channels = {"SH": ("上交所", "sse"), "SZ": ("深交所", "szse"), "BJ": ("北交所", "bse")}
    label, prefix = channels[market]
    report_hosts = {"SH": QUERY_HOST in hosts and bool(PDF_HOSTS.intersection(hosts)),
                    "BJ": BSE_HOST in hosts, "SZ": SZSE_HOST in hosts and SZSE_PDF_HOST in hosts}[market]
    report_reason = reason or (None if report_hosts else "本机尚未配置交易所公告查询及报告原件的获准域名")
    if scope.get("manual") and not report_reason:
        parts["capital"] = dict(source=label + "公司公告及股本变动原件", provider=prefix + "-capital")
    for kind in REPORT_KINDS if reports else ():
        if kind not in parts:
            if report_reason:
                scope["issues"][kind] = report_reason
            else:
                parts[kind] = dict(source=label + "公司公告及定期报告全文", provider=prefix + "-periodic")
                del scope["issues"][kind]
    if structured_finance and reports and not reason and "finance" not in parts:
        parts["finance"] = dict(source="麦蕊财务接口", provider="mairui")
        scope["issues"].pop("finance", None)
    if business_source and reports and not reason:
        scope["business_enabled"] = True
        for kind in ("annual", "interim"):
            parts.setdefault(kind, {"provider": "f10-business"})["source"] = business_source
            scope["issues"].pop(kind, None)
    if market in ("SH", "SZ") and not legacy and grant.get("daily_prices") is True and "prices" not in parts:
        price_host = PRICE_HOST if market == "SH" else SZSE_HOST
        if reason or price_host not in hosts:
            scope["issues"]["prices"] = reason or "本机尚未配置" + label + "日行情域名"
        else:
            parts["prices"] = dict(source="深交所证券历史行情（股票，所有交易方式合计）" if market == "SZ" else label + "官网个股日行情",
                                   provider=prefix + "-prices")
            del scope["issues"]["prices"]
    if market == "BJ" and "prices" not in parts:
        if not legacy and grant.get("daily_prices") is True and not reason and BSE_HOST in hosts:
            parts["prices"] = dict(source="北交所官网个股日 K", provider="bse-prices")
            if grant.get("previous_code"):
                old = grant["previous_code"]
                if not isinstance(old,str) or not re.fullmatch(r"[0-9]{6}",old):
                    raise invalid("北交所日行情原证券代码无效")
                parts["prices"]["previous_code"]=old
            del scope["issues"]["prices"]
        else:
            scope["issues"]["prices"] = reason or "本股尚未登记北交所日 K 下载范围"
    if any(p.get("provider") for p in parts.values()):
        scope.update(registered=True, max_requests=quota, valid_until=valid_until.isoformat() if valid_until else None)
    elif not parts:
        scope["reason"] = reason or (report_reason if reports else None)
    return scope


@dataclass
class Material:
    raw: bytes
    spec: dict
    extracts: dict = field(default_factory=dict)
    originals: dict[str, Path] = field(default_factory=dict)
    retained: set[str] = field(default_factory=set)
    retained_from: date | None = None
    shares: list = field(default_factory=list)
    share_issue: str = ""
    share_object: str | None = None
    refreshed_business: dict = field(default_factory=dict)

    def save_evidence(self, originals: Originals, main_id: str) -> list[str]:
        """以指纹引用原文件，发表前逐个复验；股本、原表、披露索引与下载收据同事务登记。"""
        # 同一次首单的币种依据可能仍在本批原件中，须从实际持有它的来源验签并登记。
        refs = sorted(self.retained.difference(self.originals))
        for version in refs:
            originals.get(version)
        for version, path in self.originals.items():
            if version != main_id:
                raw = local_bytes(path, MAX_FILE)
                if sha256(raw).hexdigest() != version:
                    raise invalid("来源原件在本次整理期间发生变化")
                media = {".pdf": "application/pdf", ".jsonp": "application/javascript",
                         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}.get(path.suffix, "application/json")
                refs.append(originals.put(raw, media))
        return refs


class MarketDownload:
    """一次点击共用披露索引与原表，只访问该股、该期间和本次待补类别。"""

    def __init__(self, source: StockSource, plan: dict, index_checked=None, *, listing_folder=None):
        self.source, self.plan = source, plan
        self.sid, self.cutoff = plan["stock_id"], day(plan["as_of"])
        self.base = source.root / "markets" / plan["market"] / plan["as_of"]
        self._index = None
        self._tables = {}
        self._gaps = []
        self.remote: SseReports | None = None
        self.inputs = None
        self.index_checked = index_checked
        self.checked_channels = set()
        self.previous_finance = {}
        self.previous_prices = None
        self.previous_refresh = set()
        self.previous_shares = None
        self.report_periods: dict[str, str] = {}
        self.report_versions: dict[str, str] = {}
        self.listing_folder = listing_folder
        self.archive = None
        self.archive_refs = set()
        self.archived_index = None

    def report_bytes(self, path: Path, version: str, limit: int, material: Material) -> bytes:
        if self.archive and version in self.archive_refs:
            material.retained.add(version)
            return self.archive.get(version, limit=limit)
        raw = local_bytes(path, limit)
        material.originals[version] = path
        return raw

    def disclosures(self, material: Material, kind: str):
        if self.plan["parts"][kind].get("provider"):
            return self.remote.disclosures(kind, material)
        path = self.base / "disclosures" / (self.sid + ".json")
        if self._index is None:
            try:
                raw = local_bytes(path, SMALL_FILE)
            except FileNotFoundError:
                if not self.archived_index or not self.archive:
                    raise invalid("尚缺该公司本次截至日的正式披露索引") from None
                raw = self.archive.get(self.archived_index, limit=SMALL_FILE)
            index = decode(raw)
            self._index = self.source.check_disclosures(index, self.sid, self.cutoff)
            self._gaps = index.get("finance_gaps", [])
            self._index_version = sha256(raw).hexdigest()
        if self._index_version == self.archived_index:
            material.retained.add(self._index_version)
        else:
            material.originals[self._index_version] = path
        material.spec["index_version"] = self._index_version
        return self._index

    def financial_gaps(self) -> dict:
        """只接受索引明确说明的未披露期间；上市日期和缺少文件均不足以证明未披露。"""
        gaps = {}
        for item in self._gaps:
            period, evidence = day(item["period_end"]), urlsplit(item["evidence"])
            if (
                item["stock_id"] != self.sid
                or (period.month, period.day) not in ((3, 31), (6, 30), (9, 30), (12, 31))
                or not period <= day(item["known_by"]) <= self.cutoff
                or evidence.scheme != "https"
                or not evidence.hostname
                or not isinstance(item["reason"], str)
                or not item["reason"].strip()
                or str(period) in gaps
            ):
                raise invalid("未披露期间的公司、时点或依据无法核对")
            if period.year >= self.cutoff.year - history_years():
                gaps[str(period)] = item
        return gaps

    def tables(self, filing: dict, material: Material, pdf: bytes | None = None) -> dict:
        """核验结构化原表或直接提取被披露索引固定的 PDF，不要求公司事先有摘录。"""
        structured = "tables_sha256" in filing
        version = filing["tables_sha256"] if structured else filing["sha256"]
        if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{64}", version):
            raise invalid("披露索引的原表指纹无效")
        if material.spec.get("provider"):
            material.retained.add(version)
            return self.remote.tables[version]
        path = self.base / "filings" / (version + (".json" if structured else ".pdf"))
        issuer = filing.get("issuer") or self.plan.get("issuer")
        code = self.sid[:6]
        if self.sid.endswith(".BJ") and (historical := filing.get("filing_code")) and historical != code:
            if self.source.catalog(self.cutoff)["aliases"].get(historical + ".BJ") != self.sid:
                raise invalid("原件披露代码与本地已核验的换码关系不符")
            code = historical
        if structured and pdf is not None:
            verify_filing_pages(text_pages(pdf), filing, issuer, local=True, code=code)
        if version not in self._tables:
            raw = (
                pdf
                if pdf is not None and not structured
                else self.report_bytes(path, version, SMALL_FILE if structured else MAX_FILE, material)
            )
            if sha256(raw).hexdigest() != version:
                raise invalid("披露原表与索引的版本摘要不一致")
            if structured:
                self._tables[version] = decode(raw)
            else:
                pages = text_pages(raw)
                verify_filing_pages(pages, filing, issuer, local=True, code=code)
                annual = None
                if filing["kind"] != "annual" and self._index and "annual" not in self._index[1]:
                    prior_end = f"{int(filing['period_end'][:4])-1}-12-31"
                    prior = next((r for r in reversed(self._index[0]) if r["kind"] == "annual" and
                                  r["period_end"] == prior_end and r["published_at"] <= filing["published_at"]), None)
                    if prior and not prior.get("issue"):
                        try:
                            annual = self.tables(prior, material)
                        except (FileNotFoundError, StockError):
                            annual = None
                reader = {"SH": SseReports, "SZ": SzseReports, "BJ": BseReports}[self.sid[-2:]](self.sid, self.cutoff, None)
                self._tables[version] = {**filing, **reader.read_tables(raw, pages, filing, annual=annual)}
        table = self._tables[version]
        if any(table.get(k) != filing[k] for k in ("stock_id", "period_end", "published_at", "sha256")):
            raise invalid("原表与报告的公司、报告期、披露日或原件版本不一致")
        if version in self.archive_refs:
            material.retained.add(version)
        else:
            material.originals[version] = path
        return table

    def price_listing(self, material: Material, end: date) -> None:
        if self.plan.get("manual") and self.listing_folder:
            from .listing import listing_for
            from .sources import price_start
            listing = listing_for(self.listing_folder, self.sid, self.plan["issuer"])
            if listing and listing[0] > price_start(end):
                listed, evidence, path = listing
                version = sha256(local_bytes(path, MAX_FILE)).hexdigest()
                material.spec.update(listed_on=listed.isoformat(), listing_evidence=evidence, listing_object=version)
                material.originals[version] = path

    def read(self, kind: str) -> Material:
        """从登记的市场来源生成各项清单。指标进入正式校验后才发布。"""
        spec = dict(self.plan["parts"][kind])
        material = Material(b"", spec)
        index = None
        if kind == "prices":
            end = day(spec["price_as_of"]) if "price_as_of" in spec else self.cutoff
            self.price_listing(material, end)
            if self.previous_prices and self.previous_prices["rows"]:
                material.retained_from = day(self.previous_prices["rows"][0]["date"])
            if spec.get("provider") == "sse-prices":
                material.raw = read_sse_prices(self.inputs, self.sid, end, material, self.previous_prices)
            elif spec.get("provider") == "bse-prices":
                material.raw = read_bse_prices(self.inputs, self.remote, self.sid, end, material, self.previous_prices)
            elif spec.get("provider") == "szse-prices":
                material.raw = read_szse_prices(self.inputs, self.sid, end, material, self.previous_prices)
            else:
                material.raw = local_bytes(self.base / "prices" / (self.sid + ".json"), MAX_FILE)
            data = decode(material.raw)
            if data.get("price_type") != "不复权":
                raise invalid("来源缺少已核验的不复权行情")
            for key in ("coverage_start", "coverage_end", "listed_on", "listing_evidence", "suspensions"):
                if key in data:
                    spec[key] = data[key]
            spec["dates"] = [r["date"] for r in data["rows"]]
        else:
            index = self.disclosures(material, kind)
            reports, issues = index
            channel = spec.get("provider")
            if self.index_checked and channel not in self.checked_channels:
                self.index_checked(channel, index)
                self.checked_channels.add(channel)
            if kind in issues or (kind == "finance" and issues):
                raise invalid("所需类别的正式披露索引无法核对")
            if kind == "finance":
                self.read_finance(reports, material)
                if "capital" not in self.plan["parts"] and not self.plan.get("local_report_kind"):
                    self.read_shares(material)
                elif self.previous_shares and self.plan.get("local_report_kind"):
                    self.read_shares(material)
            else:
                latest = next((r for r in reversed(reports) if r["kind"] == kind), None)
                if spec.get("index_issue") and (not latest or latest["period_end"] <= self.remote.history_end):
                    raise invalid(spec["index_issue"])
                if latest is None:
                    raise invalid("截至该日的披露索引中没有这类报告")
                spec.update(period_end=latest["period_end"], published_at=latest["published_at"])
                self.report_periods[kind] = f"{latest['period_end']} 期末，{latest['published_at']} 披露"
                if spec.get("provider"):
                    version = self.remote.resolve(kind, latest, material)
                    material.raw = self.remote.inputs.originals.get(version, limit=MAX_FILE)
                else:
                    version = latest["sha256"]
                    material.raw = self.report_bytes(self.base / "filings" / (version + ".pdf"), version, MAX_FILE, material)
                if sha256(material.raw).hexdigest() != version:
                    raise invalid("报告原件摘要与已披露版本不符")
                self.report_versions[kind] = version
                material.extracts[version] = {
                    "business": business_extract(self.tables(latest, material, material.raw))
                }
        spec.update(
            file=kind + (".pdf" if kind in ("annual", "interim") else ".json"),
            bytes=len(material.raw),
            sha256=sha256(material.raw).hexdigest(),
        )
        self.source.check_part(self.sid, self.cutoff, kind, spec, self.plan, index, retained_from=material.retained_from)
        return material

    def read_finance(self, reports: list[dict], material: Material) -> None:
        """逐期核对。已保存且披露版本相同的报告沿用原件，更正与待补期间重新提取。"""
        first = date(self.cutoff.year - history_years(), 1, 1).isoformat()
        latest = {r["period_end"]: r for r in reports if r["period_end"] >= first}
        absent = {end for end in self.previous_finance if end >= first} - latest.keys()
        if absent:
            raise FinanceFailure({end:"公告版本 · 新目录缺少之前核验的期间" for end in absent},
                                 material.spec.get("index_issue"), "本次披露索引缺少已核验期间，已保留上次的财报")
        remote = self.remote if material.spec.get("provider") else None
        gaps = {} if remote else self.financial_gaps()
        year_ends = {f"{y}-12-31" for y in range(self.cutoff.year - history_years(), self.cutoff.year)}
        pending = {end: "尚缺该年度的正式披露索引或未披露依据" for end in sorted(year_ends - latest.keys() - gaps.keys())}
        listed = None
        if self.listing_folder:
            from .listing import listing_for
            listing = listing_for(self.listing_folder, self.sid, self.plan["issuer"])
            if listing:
                listed, evidence, path = listing
                material.spec.update(listed_on=str(listed), listing_evidence=evidence)
                material.originals[sha256(local_bytes(path, MAX_FILE)).hexdigest()] = path
        if listed:
            latest = {on: row for on, row in latest.items() if on >= str(listed)}
            pending = {on: issue for on, issue in pending.items() if on >= str(listed)}
        checks = period_checks(latest, gaps, self.cutoff, listed)
        rows, versions, refresh_issues = [], {}, {}
        for end, filing in latest.items():
            previous = self.previous_finance.get(end)
            refresh = False
            stage = "公告版本及原件"
            try:
                if remote and previous:
                    saved = remote.saved_version(filing)
                    if saved:
                        filing["sha256"] = saved
                unchanged = previous and previous[0] == digest(filing)
                provider = material.spec.get("provider")
                refresh = bool(unchanged and (
                    previous[2].get("extract_version") != FINANCE_RULE_VERSION
                    or end in self.previous_refresh
                    or (self.plan.get("local_report_kind") == "finance" or self.plan.get("field_retry"))
                    and pending_fields(previous[2].get("fields", {}))
                    or provider == "sse-periodic" and needs_bank_refresh(previous[2])
                    or provider == "bse-periodic" and needs_bse_refresh(previous[2])
                ))
                if unchanged and not refresh:
                    _, row, extract = previous
                    material.retained.add(filing.get("tables_sha256", filing["sha256"]))
                else:
                    report = Material(b"", material.spec)
                    if remote:
                        remote.resolve("finance", filing, report)
                    stage = "原表字段"
                    tables = self.tables(filing, report)
                    row, extract = financial_row(tables, filing)
                    if extract.get("currency_proof"):
                        report.retained.add(extract["currency_proof"]["version"])
                    if refresh:
                        check_refresh(previous, row, extract)
                    if refresh and filing["kind"] in ("annual", "interim") and tables.get("operations", {}).get("income", {}).get("rows"):
                        material.refreshed_business[filing["sha256"]] = business_extract(tables)
                    material.originals.update(report.originals)
                    material.retained.update(report.retained)
            except (FileNotFoundError, StockError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
                reason = "本期报告原件或原表暂时无法取得" if isinstance(exc, FileNotFoundError) else "本期原表字段未通过核对"
                reason = stage + " · " + (exc.message if isinstance(exc, StockError) else reason)
                if not refresh:
                    pending[end] = reason
                    continue
                _, row, extract = previous
                material.retained.add(filing["sha256"])
                refresh_issues[end] = "已保留原有摘录，本次补提未完成：" + reason
            rows.append(row)
            material.extracts[filing["sha256"]] = extract
            versions[end] = digest(filing)
        if not rows:
            confirmed = {end: "已确认未披露 · " + item["reason"] for end, item in gaps.items()}
            raise FinanceFailure({**confirmed, **checks, **pending}, material.spec.get("index_issue"))
        material.spec.update(dates=[r["date"] for r in rows], finance_gaps=gaps, pending_reports=pending,
                             period_checks=checks, finance_versions=versions, refresh_issues=refresh_issues)
        material.raw = canonical(dict(stock_id=self.sid, kind="finance", rows=rows))

    def read_shares(self, material: Material) -> None:
        """股本依据随财务分项保留，以同权和生效区间校验，缺少依据时财报继续可用。"""
        if self.previous_shares:
            material.shares, material.share_object = self.previous_shares
            material.retained.add(material.share_object)
            if self.inputs:
                ledger = decode(self.inputs.originals.get(material.share_object))
                material.retained.update(r["sha256"] for r in ledger.get("evidence_files", []))
            return
        if not self.plan.get("shares_source"):
            material.share_issue = (f"尚缺截至 {self.cutoff} 收盘的同权在外普通股与库存股变动依据"
                                    if material.spec.get("provider") else "该公司股本来源尚未核准或未配置")
            return
        try:
            path = self.base / "capital" / (self.sid + ".json")
            raw = local_bytes(path, SMALL_FILE)
            ledger = decode(raw)
            if ledger["stock_id"] != self.sid or day(ledger["as_of"]) != self.cutoff:
                raise invalid("股本依据身份或日期不符")
            records = ledger["records"]
            if (
                not isinstance(records, list)
                or not records
                or any(
                    not isinstance(r["proof"], str)
                    or not r["proof"].strip()
                    or day(r["verified_through"]) > self.cutoff
                    or shares_at([r], r["verified_through"])[0].value is None
                    for r in records
                )
            ):
                raise invalid("收盘日股本与有效期间未核实")
            evidence = ledger.get("evidence_files", [])
            if self.plan.get("shares_source") == "北交所公司公告及已核验股本记录" and not evidence:
                raise invalid("股本记录缺少已核验的交易所公告原件")
            files = {}
            for ref in evidence:
                version, suffix = ref["sha256"], ref["format"]
                if (not re.fullmatch(r"[a-f0-9]{64}", version) or suffix not in ("pdf", "jsonp")
                        or urlsplit(ref["url"]).hostname != BSE_HOST or not ref.get("purpose")):
                    raise invalid("股本公告原件标识与来源无法核对")
                file = path.parent / "evidence" / (version + "." + suffix)
                if sha256(local_bytes(file, MAX_FILE)).hexdigest() != version:
                    raise invalid("股本公告原件的摘要不符")
                files[version] = file
            material.originals.update(files)
            material.shares = records
            material.share_object = sha256(raw).hexdigest()
            material.originals[material.share_object] = path
        except FileNotFoundError:
            material.share_issue = "尚缺该公司收盘日股本依据"
        except (KeyError, TypeError, ValueError, AttributeError, OSError, StockError):
            material.share_issue = "该公司股本原件的身份、期间或同权股数未通过核对"
