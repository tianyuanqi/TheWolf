"""经营分析以 F10 返回的金额、占比和分组合计入库，财务资料仅供独立展示。"""

from hashlib import sha256
import json
from types import SimpleNamespace
from unittest import TestCase
from urllib.parse import parse_qs, urlsplit

from pmi.market_data.stock_lookup.business_f10 import (
    BANK_SEGMENT, EM, EM_HOST, THS, THS_HOST, collect, em_url, read_business, ths_url,
)
from pmi.market_data.stock_lookup.sources import StockError


SID = "600123.SH"
PERIOD = "2026-06-30"
CUTOFF = "2026-08-16"
LINK = dict(stock_id=SID, kind="interim", period_end=PERIOD, published_at="2026-08-15", evidence="official")


def primary(period, groups):
    data = []
    for dim, (total, rows) in groups.items():
        frame = dict(time=period, index_total_list=[dict(index_id="income", index_total=total)],
                     product_index_item_list=[
                         dict(level="1", product_name=name, index_analysis_list=[
                             dict(index_id="income", index_unit="元", index_currency="CNY",
                                  index_value=value, account=fraction)])
                         for name, value, fraction in rows])
        data.append(dict(analysis_type=dim, time_operate_index_item_list=[frame]))
    return dict(status_code=0, data=data)


def alternate(period=PERIOD, dim="2", name="备选", amount=5, ratio="0.03"):
    return dict(SECUCODE=SID, SECURITY_CODE=SID[:6], REPORT_DATE=period, MAINOP_TYPE=dim,
                ITEM_NAME=name, MAIN_BUSINESS_INCOME=amount, MBI_RATIO=ratio)


def download(periods, *, em=None, cached=None, links=(), cutoff=CUTOFF, name="测试公司"):
    calls, issues = [], []
    def fetch(url):
        calls.append(url)
        if url == em_url(SID):
            data = dict(zygcfx=em)
        else:
            period = parse_qs(urlsplit(url).query)["date"][0]
            entry = periods.get(period, {})
            if isinstance(entry, Exception):
                raise entry
            data = primary(period, entry)
        return data, sha256(json.dumps(data).encode()).hexdigest()

    hosts = {THS_HOST} if em is None else {THS_HOST, EM_HOST}
    records = dict(collect(SimpleNamespace(hosts=hosts), SID, name, links, cached or {}, cutoff, fetch=fetch, issues=issues))
    return records, calls, issues


class StockBusinessF10Tests(TestCase):
    def test_units_period_and_numeric_levels_on_different_securities(self):
        from pmi.market_data.stock_lookup.business_f10 import receipt
        for sid in (SID, "000123.SZ", "920123.BJ"):
            data = primary("2026/06/30", {"industry": ("2", [("甲", "1,000.5", "0.25"), ("乙", 8, None)])})
            frame = data["data"][0]["time_operate_index_item_list"][0]
            frame["index_total_list"][0]["index_unit"] = "亿元"
            for item, unit in zip(frame["product_index_item_list"], ("万元","美元")):
                item["level"] = 1
                item["index_analysis_list"][0]["index_unit"] = unit
            data["status_code"] = "0"
            got = receipt(THS, sid, PERIOD, ths_url(sid,PERIOD), "fixture", data, CUTOFF)
            group = got["groups"]["industry"]
            self.assertEqual(group["rows"], [["甲","10005000","0.25"]])
            self.assertEqual(group["total"], "200000000")

    def test_four_periods_without_filings_or_financial_statements(self):
        periods = ("2025-12-31", "2026-03-31", PERIOD, "2025-09-30")
        records, calls, issues = download({p: {"industry": ("120", [("甲", "130.00", "0.55")])} for p in periods})
        self.assertEqual(set(calls), {ths_url(SID, p) for p in periods})
        self.assertFalse(issues)
        reports = read_business(records, [], [], {})
        self.assertEqual({r["kind"] for r in reports}, {"annual", "q1", "interim", "q3"})
        for r in reports:
            self.assertEqual((r["published"], r["source_totals"], r["total"]), ("", {"industry": "120"}, None))
            self.assertEqual(r["lines"], [dict(dimension="industry", name="甲", amount="130.00", pct="55")])

    def test_different_financial_total_and_correction_do_not_hide_income(self):
        records, _, _ = download({PERIOD: {"product": ("125", [("甲", "90", "0.6")])}}, links=[LINK])
        base = dict(kind="interim", period=PERIOD, published=LINK["published_at"], total="70", version="v")
        r, = read_business(records, [base], [LINK], {PERIOD: SimpleNamespace(version="v")})
        self.assertEqual((r["total"], r["source_totals"]["product"], r["lines"][0]["pct"]), ("70", "125", "60"))
        corrected = dict(LINK, evidence="other version", published_at=CUTOFF)
        r, = read_business(records, [], [LINK, corrected], {})
        self.assertEqual((r["lines"][0]["amount"], r["published"]), ("90", ""))

    def test_prefer_primary_group_and_use_one_em_response_for_missing_dimensions(self):
        periods = {PERIOD: {"product": ("100", [("甲", "30", None)])}}
        em = [alternate(name="甲", amount=50), alternate(name="乙", amount=70),
              alternate(dim="3", name="境内", ratio="0.4567"), alternate(period="2025-12-31", name="上一年")]
        records, calls, _ = download(periods, em=em)
        self.assertEqual(calls[0], ths_url(SID, PERIOD))
        self.assertEqual(calls.count(em_url(SID)), 1)
        r = records["interim"]["report"]
        self.assertEqual(r["lines"], [dict(dimension="product", name="甲", amount="30", pct=None),
                                     dict(dimension="region", name="境内", amount="5", pct="45.67")])
        self.assertEqual(r["notes"], {"product": THS, "industry": "", "region": EM})
        self.assertEqual(records["annual"]["report"]["lines"][0]["name"], "上一年")

    def test_nonempty_retry_replaces_removed_dimensions_and_missing_values_stay_missing(self):
        old, _, _ = download({PERIOD: {"product": ("100", [("甲", "100", "1")]),
                                       "area": ("25", [("境内", "25", "1")])}})
        current, _, _ = download({PERIOD: {"product": (None, [("新产品", "0", None)])}}, cached=old)
        r = current["interim"]["report"]
        self.assertEqual(r["lines"], [dict(dimension="product", name="新产品", amount="0", pct=None)])
        self.assertEqual(r["source_totals"], {})
        self.assertNotEqual(r["version"], old["interim"]["report"]["version"])
        self.assertEqual(download({}, cached=current)[0], {})
        failed, _, issues = download({PERIOD: StockError("offline", "来源超时")}, cached=current)
        self.assertEqual(failed, {})
        self.assertTrue(any("来源超时" in issue for issue in issues))

    def test_one_source_failure_keeps_other_dimensions_with_their_original_receipt(self):
        old, _, _ = download({PERIOD: {"product": ("25",[("原产品","25",None)]),
                                      "area": ("30",[("原地区","30",None)])}})
        updated, _, issues = download({PERIOD: StockError("offline","模拟断线")},
                                      em=[alternate(name="更正产品",amount=40)], cached=old)
        record = updated["interim"]
        self.assertTrue(issues)
        self.assertEqual([(r["name"],r["amount"]) for r in record["report"]["lines"]],
                         [("更正产品","40"),("原地区","30")])
        self.assertEqual(record["receipts"][THS],old["interim"]["receipts"][THS])

    def test_new_annual_not_available_refreshes_last_annual_and_never_replaces_newer_period(self):
        prior = "2025-12-31"
        periods = {prior: {"area": ("100", [("境内", "88", "0.8")])}}
        records, calls, _ = download(periods, cutoff="2027-01-04")
        self.assertEqual(records["annual"]["report"]["period"], prior)
        self.assertIn(ths_url(SID, "2026-12-31"), calls)
        self.assertIn(ths_url(SID, prior), calls)
        spring, spring_calls, _ = download(periods, cutoff="2027-04-02")
        self.assertIn(ths_url(SID, "2027-03-31"), spring_calls)
        self.assertEqual(spring["annual"]["report"]["period"], prior)
        old, _, _ = download({PERIOD: {"product": (None, [("产品", "2", None)])}})
        income, _, _ = download({}, em=[alternate(period="2025-06-30")], cached=old)
        self.assertNotIn("interim", income)

    def test_one_bad_row_or_total_keeps_source_precision_and_valid_siblings(self):
        periods = {PERIOD: {"industry": ("未披露", [("无金额", "未披露", None), ("项目", "1.2300", "0.040000000000000001")]),
                            "area": ("200", [("境内", "8", "-")])}}
        records, _, issues = download(periods)
        self.assertFalse(issues)
        r = records["interim"]["report"]
        self.assertEqual(r["source_totals"], {"region": "200"})
        self.assertEqual(r["lines"], [dict(dimension="industry", name="项目", amount="1.2300", pct="4.0000000000000001"),
                                     dict(dimension="region", name="境内", amount="8", pct=None)])

    def test_first_nonempty_group_total_is_available_without_finance_and_empty_rows_preserve_history(self):
        total = {PERIOD: {"area": ("21.00", [])}}
        records, _, _ = download(total)
        r, = read_business(records, [], [], {})
        self.assertEqual((r["source_totals"], r["lines"], r["notes"]["region"]), ({"region": "21.00"}, [], THS))
        old, _, _ = download({PERIOD: {"area": ("22", [("境内", "20", None)])}})
        self.assertEqual(download(total, cached=old)[0], {})

    def test_bank_segment_keeps_interface_values_and_separate_verified_net_income(self):
        records, _, _ = download({PERIOD: {"industry": ("150", [("零售金融业务", "70", "0.48")]),
                                           "area": ("100", [("境内", "100", "1")])}}, links=[LINK], name="测试银行")
        base = dict(kind="interim", period=PERIOD, version="v", total="100", net_income_breakdown=True,
                    lines=[dict(dimension="product", name="净利息收入", amount="80", pct="80")])
        r, = read_business(records, [base], [LINK], {PERIOD: SimpleNamespace(version="v")})
        self.assertEqual(r["source_totals"], {BANK_SEGMENT: "150", "region": "100"})
        self.assertEqual([line["dimension"] for line in r["lines"]], [BANK_SEGMENT, "region", "net_income"])
        self.assertEqual((r["lines"][0]["pct"], r["lines"][-1]["pct"]), ("48", "80"))

    def test_foreign_security_and_unknown_period_are_not_attributed_to_this_stock(self):
        other = dict(alternate(), SECUCODE="600222.SH")
        income, _, _ = download({}, em=[other, alternate(period="2027-06-30")])
        self.assertEqual(income, {})

    def test_legacy_snapshot_is_readable_before_first_successful_refresh(self):
        report = dict(kind="interim", period=PERIOD, published=LINK["published_at"], version="legacy",
                      total="100", source=THS, profile="", profile_page=None, notes={}, lines=[
                          dict(dimension="product", name="旧项", amount="100", pct="100")])
        old = {"interim": dict(reference=dict(period=PERIOD, published=LINK["published_at"], filing="official",
                                              proof={"source": "正式披露"}), report=report, sources={"product": [THS]})}
        self.assertEqual(read_business(old, [], [LINK], {})[0]["lines"], report["lines"])
        corrected = dict(LINK, published_at=CUTOFF, evidence="corrected")
        self.assertEqual(read_business(old, [], [LINK, corrected], {}), [])

    def test_profile_stays_attached_to_its_own_filing_across_same_and_later_periods(self):
        report = dict(kind="interim", period=PERIOD, published=LINK["published_at"], version="legacy",
                      total="77", source="正式披露", profile="原报告的主业介绍。", profile_page=17,
                      notes={}, lines=[])
        ref = dict(period=PERIOD, published=LINK["published_at"], filing="official", proof={"source": "正式披露"})
        cached = {"interim": dict(reference=ref, report=report)}
        settled, _, _ = download({PERIOD: {"area": ("10", [("境内", "8", "0.8")])}}, cached=cached, links=[LINK])
        same, = read_business(settled, [], [LINK], {})
        self.assertEqual((same["profile"], same["profile_page"], same["published"]), (report["profile"], 17, LINK["published_at"]))
        new_period = "2027-06-30"
        new_link = dict(LINK, period_end=new_period, published_at="2027-08-10", evidence="next")
        new, _, _ = download({new_period: {"product": (None, [("新", "3", None)])}}, cached=settled,
                             links=[LINK, new_link], cutoff="2027-08-15")
        recent, older = read_business(new, [], [LINK, new_link], {})
        self.assertEqual((recent["period"], recent["profile"], older["period"], older["profile"]),
                         (new_period, "", PERIOD, report["profile"]))
        base = dict(report, profile="本地正式介绍。", profile_page=2)
        self.assertEqual(read_business(settled, [base], [LINK], {PERIOD: SimpleNamespace(version="legacy")})[0]["profile"], base["profile"])
