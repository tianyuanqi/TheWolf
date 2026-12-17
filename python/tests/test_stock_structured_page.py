"""隔离验证结构化下载的额度、披露时点、空值与更正版本。"""

from contextlib import closing
from datetime import datetime
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pmi.market_data.stock_lookup import StockSource
from pmi.market_data.stock_lookup.business_f10 import EM_HOST, THS_HOST, em_url, ths_url
from pmi.market_data.stock_lookup.exchange_capital import (
    LEGACY_METHOD, METHOD, SZ_CURRENT_SNAPSHOT_ONLY, a_share_figure, beijing, checked_capital,
    issued_figure, shanghai, shanghai_url, shenzhen, shenzhen_url,
)
from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.mairui_quota import read_certificates
from pmi.market_data.stock_lookup.mairui_finance import TABLES, bank_income_lines, combine_editions, finance_editions
from pmi.market_data.stock_lookup.research import peer_finance_known
from pmi.market_data.stock_lookup.sources import SHANGHAI, StockError, day, exchange_sessions
from pmi.market_data.stock_lookup.sse_reports import latest_editions, PAY_SUPPLEMENTS
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from pmi.market_data.stock_lookup.structured_view import report_set
from sqlite_fixture import initialize
from stock_market_fixture import put, seed
from test_stock_exchange_reports import announcement, page_of
from test_stock_lookup import settled, states


def filing(day, url, **other):
    return dict(stock_id="600123.SH", kind="finance", period_end="2026-03-31", published_at=day,
                issuer="测试公司", title="测试公司2026年一季度报告", evidence=url, **other)


class StockStructuredPageTest(unittest.TestCase):
    def test_unpublished_cap_requires_traded_target_and_same_stock_date_and_units(self):
        from pmi.market_data.stock_lookup.price_update import PRICE_BASES
        previous, target = "2026-12-07", "2026-12-09"
        with TemporaryDirectory() as tmp, closing(StructuredStockLookup(initialize(Path(tmp).resolve(), activity=False))) as app:
            ids = ("601232.SH", "001234.SZ", "920123.BJ")
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "catalog", dict(stocks=[dict(id=s, code=s[:6], market=s[-2:], name="隔离公司") for s in ids]))
            for sid in ids:
                bar = dict(date=target, open="10", close="10", high="11", low="9", volume="100", amount="1000")
                data = dict(stock_id=sid, price_type="不复权", kind="prices", currency="CNY", volume_unit="股", amount_unit="元",
                            rows=[dict(bar, date=previous), bar], turnover_basis=PRICE_BASES[sid[-2:]])
                capital = dict(method=METHOD, stock_id=sid, date=target, shares=123456, proof="合成股本",
                               sources=[dict(object_id="合成回执")])
                for name, prices, receipt, valid in [
                    ("同日", data, capital, True),
                    ("换股", data, dict(capital, stock_id="003456.SZ"), False),
                    ("旧日", data, dict(capital, date=previous), False),
                    ("缺凭据", data, dict(capital, sources=[]), False),
                    ("异股价格", dict(data, stock_id="003456.SZ"), capital, False),
                    ("量额口径", dict(data, turnover_basis="other"), capital, False),
                    ("币种", dict(data, currency="EUR"), capital, False),
                    ("单位", dict(data, volume_unit="手"), capital, False),
                    ("复权", dict(data, price_type="前复权"), capital, False),
                    ("零量", dict(data, rows=[dict(bar, volume="0")]), capital, False),
                    ("停牌", dict(data, suspensions=[dict(date=target, evidence="合成停牌依据")]), capital, False),
                    ("缺目标日", dict(data, rows=[dict(bar, date=previous)]), capital, False),
                    ("无日期", dict(data, rows=[dict(bar, date=None)]), capital, False),
                    ("四价", dict(data, rows=[dict(bar, high="5")]), capital, False),
                    ("重复", dict(data, rows=[bar, bar]), capital, False),
                ]:
                    with self.subTest(sid=sid, name=name):
                        with app.store.transaction() as c:
                            app.store.write(c, "price-gap:" + sid, dict(data=prices, target=target, source="隔离行情",
                                base=None, missing=["2026-12-08"], note="待补一天"))
                            app.store.write(c, f"api-total-shares:{sid}:{target}", receipt)
                            app.store.write(c, f"api-total-shares:{sid}:{previous}", dict(capital, date=previous))
                        view = app.research(sid)
                        self.assertEqual(view["valuation"]["cap"], "1234560" if valid else None)
                        self.assertTrue(all(item["value"] is None for item in view["valuation"]["items"]))
                        if name in ("异股价格", "量额口径", "币种", "单位", "复权", "零量", "四价", "重复", "无日期"):
                            self.assertFalse(view["prices"]["daily"])
                            self.assertIsNone(view["valuation"]["close"])
                            self.assertEqual(app.quotes([sid])["items"], [])
                        if name in ("停牌", "缺目标日"):
                            self.assertEqual([row["end"] for row in view["prices"]["daily"]], [previous])
                        if valid:
                            self.assertIsNone(view["prices"]["daily"][-1]["change"])
                            self.assertIsNone(app.research(sid, as_of=target)["valuation"]["cap"])

    def test_download_summarizes_saved_target_separately_from_older_gaps(self):
        from pmi.market_data.stock_lookup.szse import REPORT_BASIS
        sid, first, target = "001234.SZ", "2026-12-07", "2026-12-10"
        part = dict(kind="prices", state="failed", coverage="partial", note="归档连接中断")
        job = dict(as_of="2026-12-11", price_day=target, materials=[part], request_id="test", lease=0)
        with TemporaryDirectory() as tmp, closing(StructuredStockLookup(initialize(Path(tmp).resolve(), activity=False))) as app:
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "catalog", dict(stocks=[dict(id=sid, code=sid[:6], market="SZ", name="测试股票")]))
                app.store.write(c, "api-job:" + sid, job)
            for saved, missing, recent, history in (
                (target, [first], "已入库", f"待补 1 个交易日（{first}）"),
                (first, [target], "尚无已核实行情", "已核对区间内无缺日"),
            ):
                with self.subTest(saved=saved):
                    with app.store.transaction() as c:
                        app.store.write(c, "price-gap:" + sid, dict(base=None, target=target, missing=missing,
                            data=dict(turnover_basis=REPORT_BASIS, rows=[dict(date=saved)]), note="行情分段已保存"))
                    detail = app.details(sid)
                    self.assertIn(f"目标收盘日 {target} {recent}", detail["reason"])
                    self.assertIn("历史行情 · " + history, detail["reason"])
                    self.assertIn(part["note"], detail["materials"][0]["note"])
                    with app.store.db.read() as c:
                        self.assertEqual(app.store.read(c, "api-job:" + sid), job)

    def test_same_finance_fields_accept_supplier_formats_and_reject_other_market(self):
        from pmi.market_data.stock_lookup.mairui_finance import selected_receipt
        for sid in ("600123.SH", "920123.BJ"):
            code, market = sid.split(".")
            raw = dict(STOCK_ID=market+"."+code, JZRQ="20260331", PLRQ="2026/04/20 00:00:00",
                       YYZSR="１,２３４.50", GSMGSYZZDJLR="—")
            selected, rejected = selected_receipt(json.dumps([raw,dict(raw, STOCK_ID="sz."+code)]).encode(), "income", sid)
            self.assertEqual(rejected, 1)
            link = dict(filing("2026-04-20", "https://example.invalid/fixture.pdf"), stock_id=sid)
            edition, = finance_editions(sid, [link], {"income":selected}, "2026-04-25")
            report = report_set([edition], [link])[link["period_end"]]
            self.assertEqual(report.field("revenue").value, Decimal("1234.50"))
            self.assertIsNone(report.field("parent").value)

    def test_new_code_failed_job_preserves_data_bound_to_official_previous_code(self):
        old, new, other, on = "830123.BJ", "920123.BJ", "920124.BJ", "2026-11-27"
        def stock(sid):
            return dict(id=sid, code=sid[:6], market="BJ", name=sid, pinyin=None)
        bar = dict(date=on, open="10", close="10", high="10", low="10", volume="100", amount="1000")
        with TemporaryDirectory() as tmp, closing(StructuredStockLookup(initialize(Path(tmp).resolve(),activity=False),None)) as app:
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c,"catalog",dict(stocks=[stock(new),stock(other)], aliases={old:new}))
                app.store.write(c,"api-job:"+new,dict(as_of=on, price_day=on, materials=[
                    dict(kind="prices",state="failed",note="本次请求超时",coverage="partial")]))
                app.store.write(c,"api-prices:"+old,dict(data=dict(stock_id=old,price_type="不复权",rows=[bar])))
                app.store.write(c,f"api-total-shares:{old}:{on}",dict(method=LEGACY_METHOD,stock_id=old,date=on,
                                shares=10000,proof="北交所 xxzgb",sources=[dict(object_id="隔离回执")]))
            for query in (new,old):
                view = app.research(query)
                self.assertEqual((view["prices"]["daily"][0]["end"], view["valuation"]["cap"]), (on,"100000"))
                self.assertIn("超时", view["issues"]["prices"])
            self.assertFalse(app.research(other)["prices"]["daily"])

    def test_verified_pay_notice_keeps_prior_annual_but_other_notice_blocks(self):
        for sid, period, url in PAY_SUPPLEMENTS:
            original = dict(stock_id=sid, kind="annual", period_end=period,
                            published_at=str(int(period[:4])+1)+"-03-15", evidence="original", title="年报")
            notice = dict(original, evidence=url, published_at=url.split("/")[-2], title="年度报告补充公告", issue="待核")
            self.assertEqual(latest_editions([original, notice]), [original])
            unknown = dict(notice, evidence=url+".other")
            self.assertEqual(latest_editions([original, notice, unknown]), [unknown])

    def test_finance_uses_its_own_source_when_exchange_hosts_are_unconfigured(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixture = seed(root)
            fixture.close()
            source = root / "finance-only"
            put(source / "markets" / "manual.json", {"markets":["SH"]})
            with closing(StructuredStockLookup(fixture.store.db, StockSource(source, hosts=()))) as app:
                moment = datetime(2026,12,1,16,tzinfo=SHANGHAI)
                self.assertIsNone(app._plan("601232.SH", now=moment)[0])
                certificate = source / "mairui.licence"
                certificate.write_text("isolated-test-credential")
                certificate.chmod(0o600)
                plan, _ = app._plan("601232.SH", now=moment)
                self.assertEqual(set(plan["parts"]), {"finance"})
                self.assertEqual(plan["parts"]["finance"]["provider"], "mairui")
                self.assertIsNone(app._plan("920234.BJ", now=moment)[0])

    def test_capital_commits_when_same_day_price_fetch_fails(self):
        sid, on = "601232.SH", "2026-12-01"
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixture = seed(root)
            fixture.close()
            source = root / "capital-only"
            put(source / "markets" / "manual.json", {"markets":["SH"]})
            def fetch(url, *args, **kwargs):
                if url != shanghai_url(sid[:6]):
                    raise StockError("fixture_offline", "模拟缺行情或公告")
                return json.dumps(dict(result=[dict(COMPANY_CODE=sid[:6], TRADE_DATE="20261201",
                                                    TOTAL_DOMESTIC_VOL="2.5")])).encode()
            with (closing(StructuredStockLookup(fixture.store.db, StockSource(source, hosts=(
                    "www.sse.com.cn", "query.sse.com.cn", "yunhq.sse.com.cn")))) as app,
                  patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock,
                  patch.object(StockSource, "read_url", side_effect=fetch)):
                clock.now.return_value = datetime(2026,12,1,16,tzinfo=SHANGHAI)
                app.start(sid,str(uuid4()),app.details(sid)["plan_id"])
                done = states(settled(app,sid))
                self.assertEqual((done["prices"],done["capital"]), ("failed","ready"))
                with app.store.db.read() as c:
                    self.assertEqual(app.store.read(c,f"api-total-shares:{sid}:{on}")["shares"], 25000)
                capital = next(p for p in app.details(sid)["materials"] if p["kind"] == "capital")
                self.assertIn(on, capital["period"])
                self.assertEqual(capital["values"], [dict(label="交易所总股数", value="25000", unit="股")])
                self.assertIsNone(app.research(sid)["valuation"]["cap"])

    def test_cash_per_share_requires_matching_dated_share_count_and_ratio(self):
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        row = dict(jzrq=link["period_end"], plrq=link["published_at"])
        tables = {"cashflow": json.dumps([dict(row, jyhdcsdxjlxj=-30,jyhdxjlrxj=20,jyhdxjlcxj=50)]),
                  "pershareindex": json.dumps([dict(row, mgjyhdxjl=-0.3)])}
        def receipt(pub, shares):
            return dict(method="query_profit_data", stock="sh.600123", params=["2026","1"], fields=["code","statDate","pubDate","totalShare"],
                        rows=[["sh.600123",row["jzrq"],pub,shares]])
        def shares(receipts):
            e, = finance_editions(link["stock_id"],[link],tables,"2026-04-21",profit_receipts=receipts)
            return e["supplement"]["facts"].get("shares",{}).get("value")
        valid = receipt(row["plrq"],"100.00")
        self.assertEqual(shares([valid]),"100")
        self.assertIsNone(shares([receipt("2026-04-21","100.00")]))
        self.assertIsNone(shares([receipt(row["plrq"],"90")]))
        self.assertIsNone(shares([valid,receipt(row["plrq"],"99")]))
        capital = dict(bdrq=row["jzrq"], plrq=row["plrq"], zgb=110, xsltgf=10, ysltag=100)
        tables["capital"] = json.dumps([capital])
        self.assertIsNone(shares([valid]))
        self.assertEqual(shares([]), "110")
        tables["capital"] = json.dumps([capital, dict(capital, zgb=111, xsltgf=11)])
        self.assertIsNone(shares([valid]))
        tables["capital"] = [json.dumps([capital]), json.dumps([dict(capital, zgb=100, xsltgf=0)])]
        self.assertIsNone(shares([valid]))

    def test_peer_finance_cutoff_uses_observation_or_fixed_legacy_disclosure(self):
        legacy = dict(latest_effective="2026-11-30", latest_disclosure="2026-10-31", as_of="2026-12-01")
        self.assertTrue(peer_finance_known(legacy, "2026-11-30"))
        observed = {"as_of": "2026-11-30"}
        self.assertTrue(peer_finance_known(observed, "2026-11-30"))
        for cached in (legacy, observed, {}, {"latest_disclosure": "2026-10-31"}):
            self.assertFalse(peer_finance_known(cached, "2026-11-29"))

    def test_beijing_uses_dated_issued_count_even_with_treasury_and_trailing_code_metadata(self):
        code, date = "920123", "2026-11-27"
        row = dict(xxzqdm=code, xxjsrq="20261127", xxzgb=10200, xxfxsgb=10000)
        def response(rows):
            return ("wolfInfo(" + json.dumps(rows) + ")").encode()
        result = beijing(response([row, {"isExistOldCode": True}]), code, date)
        shares, proof = result["shares"], result["proof"]
        self.assertEqual(shares, 10200)
        for rows in ([dict(row, xxjsrq="20261126")], [dict(row, xxzqdm="920124")],
                     [row, row], [row, {"isExistOldCode": True, "xxzgb": 100}]):
            with self.assertRaises(StockError):
                beijing(response(rows), code, date)
        saved = dict(method=LEGACY_METHOD, stock_id=code+".BJ", date=date, shares=shares, proof=proof, sources=[{"object_id": "receipt"}])
        self.assertEqual(issued_figure(dict(saved, treasury=200), code+".BJ", date).value, shares)
        self.assertEqual(issued_figure(saved, code+".BJ", date).value, shares)
        self.assertIsNone(a_share_figure(saved, code+".BJ", date).value)
        classified = dict(saved, a_shares=9000, a_proof="同日分类，一部分为其他市场普通股")
        self.assertEqual(a_share_figure(classified, code+".BJ", date).value, 9000)
        self.assertEqual(issued_figure(classified, code+".BJ", date).value, 10200)

    def test_verified_a_share_subtotal_reuses_the_receipt_and_leaves_issuer_market_cap_missing(self):
        sid, date = "000123.SZ", "2026-11-27"
        covered = dict(method=LEGACY_METHOD, stock_id=sid, date=date, a_shares=50000, sources=[{"object_id": "receipt"}],
                       issue="已核 A 股小计，缺公司普通股合计")
        self.assertTrue(checked_capital(covered, sid, date))
        self.assertEqual(a_share_figure(covered, sid, date).value, 50000)
        self.assertIsNone(a_share_figure(covered, sid, "2026-11-26").value)
        figure = issued_figure(covered, sid, date)
        self.assertIsNone(figure.value)
        self.assertIn("旧回执缺少", figure.reason)
        for record in (dict(covered, method="earlier"), dict(covered, sources=[]),
                       dict(covered, date="2026-11-26"), dict(covered, stock_id="000124.SZ")):
            self.assertFalse(checked_capital(record, sid, date))
            self.assertIsNone(issued_figure(record, sid, date).value)

    def test_saved_beijing_total_immediately_supplies_headline_and_old_failed_order(self):
        sid, date = "920123.BJ", "2026-11-27"
        stock = dict(id=sid, code=sid[:6], market="BJ", name="隔离公司", pinyin=None)
        bar = dict(date=date, open="10", close="10", high="10", low="10", volume="100", amount="1000")
        part = dict(kind="capital", state="failed", source="所属交易所 A 股总股本", count=0, coverage="partial",
                    note="北交所证券信息仅列总股本，缺少该收盘日的 A 股分类股数", object_id=None, period=date, values=[])
        with TemporaryDirectory() as tmp, closing(StructuredStockLookup(initialize(Path(tmp).resolve(), activity=False), None)) as app:
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "catalog", dict(stocks=[stock]))
                app.store.write(c, "api-job:" + sid, dict(stock=stock, as_of=date, price_day=date, materials=[part],
                                                          request_id="previous", lease=0, page_complete=False))
                app.store.write(c, "api-prices:" + sid, dict(data=dict(price_type="不复权", rows=[bar])))
            absent = app.details(sid)["materials"][0]
            self.assertEqual((absent["state"], absent["object_id"], absent["note"]),
                             ("failed", None, f"缺少 {date} 收盘日的交易所总股数"))
            with app.store.transaction() as c:
                revision = app.store.write(c, f"api-total-shares:{sid}:{date}", dict(method=LEGACY_METHOD, stock_id=sid, date=date,
                                shares=10200, proof="北交所 xxzgb", sources=[dict(object_id="previous")]))
            revised = app.details(sid)["materials"][0]
            self.assertEqual((revised["state"], revised["object_id"], revised["count"], revised["note"]),
                             ("ready", revision, 1, None))
            self.assertEqual(app.research(sid)["valuation"]["cap"], "102000")
            with app.store.db.read() as c:
                self.assertEqual(app.store.read(c, "api-job:" + sid)["materials"], [part])

    def test_structured_multiples_use_exchange_total_even_with_other_share_classes(self):
        sid, date = "000123.SZ", "2026-04-24"
        annual = dict(filing("2026-04-20", "https://www.szse.cn/annual.pdf"),
                      stock_id=sid, period_end="2025-12-31", kind="annual")
        price = dict(date=date, open="10", close="10", high="10", low="10", volume="100", amount="1000")
        capital = dict(method=METHOD, stock_id=sid, date=date, shares=200000000, proof="交易所总股数",
                       a_shares=150000000, a_proof="已保存的 A 股分类", sources=[{"object_id": "receipt"}])
        by_quarter = [dict(key="parent", quarter=q, value=amount, proof="合成年报")
                      for q, amount in enumerate(("40000000", "40000000", "30000000", "-10000000"), 1)]
        with TemporaryDirectory(dir="/private/tmp") as tmp, closing(
            StructuredStockLookup(initialize(Path(tmp), activity=False), None)
        ) as app:
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "catalog", dict(app.store.catalog_data(c), stocks=[
                    dict(id=sid, code="000123", market="SZ", name="测试公司", pinyin=None)
                ]))
                app.store.write(c, "api-prices:" + sid, {"data": {"price_type": "不复权", "rows": [price]}})
                app.store.write(c, "api-links:" + sid, [annual])
            for profit, record, expected, reason in (
                ("100000000", capital, "20", ""),
                ("100000000", dict(capital, date="2026-04-23"), None, "缺少收盘日的交易所总股数"),
                ("-100000000", None, None, "归母净利润为负"),
                ("0", capital, None, "归母净利润为零"),
                ("100000000", dict(capital, other_ordinary=True), "20", ""),
                (None, capital, None, "归母净利润"),
            ):
                with self.subTest(profit=profit, record=record):
                    values = [] if profit is None else [dict(label="归母净利润", unit="元", value=profit)]
                    values.append(dict(label="营业收入", unit="元", value="400000000"))
                    edition = dict(row=dict(date=annual["period_end"], published_at=annual["published_at"], values=values),
                                   supplement=dict(source_url=annual["evidence"], facts={"equity": dict(value="500000000", proof="合成普通股权益")},
                                                   reported_quarters=by_quarter if profit == "100000000" else []))
                    with app.store.transaction() as c:
                        app.store.write(c, f"api-total-shares:{sid}:{date}", record)
                        app.store.write(c, "api-finance:" + sid, [edition])
                    valuation = app.research(sid)["valuation"]
                    pe = valuation["items"][0]
                    self.assertEqual((pe["key"], pe["base"], pe["value"]), ("pe", profit, expected))
                    if profit is None:
                        self.assertIn(reason, pe["reason"])
                    else:
                        self.assertEqual(pe["reason"], reason)
                    if expected is not None:
                        self.assertEqual(valuation["cap"], "2000000000")
                        self.assertEqual(valuation["a_share_cap"], "1500000000")
                        self.assertEqual([v["value"] for v in valuation["items"]], ["20", "4", "5"])
                        self.assertIn("200,000,000 股", pe["proof"])
                        self.assertIn("-10,000,000 元", pe["proof"])
            legacy = {
                "effective": "2026-04-20", "verified_through": date, "known_by": "2026-04-20",
                "equal_rights": True, "proof": "同日 A/H 股分类依据", "classes": [
                    {"class": "A", "market": "A", "outstanding": "200000000"},
                    {"class": "H", "market": "H", "outstanding": "100000000"},
                ],
            }
            with app.store.transaction() as c:
                app.store.write(c, "valuation-shares:" + sid, [legacy])
            view = app.research(sid)["valuation"]
            self.assertIn("归母净利润", view["items"][0]["reason"])
            self.assertEqual(view["cap"], "2000000000")
            self.assertEqual(view["a_share_cap"], "1500000000")

    def test_market_cap_names_the_missing_shenzhen_share_date(self):
        shares = a_share_figure(None, "001234.SZ", "2026-11-27", SZ_CURRENT_SNAPSHOT_ONLY)
        self.assertIsNone(shares.value)
        self.assertEqual(shares.reason,
                         "缺少 2026-11-27 收盘日的 A 股股本，当前深交所接口只提供最新股本快照")

    def test_shanghai_uses_reported_total_with_or_without_share_classes(self):
        code, date = "600123", "2026-11-27"
        row = dict(TRADE_DATE="20261127", TOTAL_DOMESTIC_VOL="30.1234")
        def parse(**change):
            return shanghai(json.dumps({"result": [dict(row, **change)]}).encode(), code, date)
        for fields in ({}, dict(B_VOL="2.00", CDR_VOL="1"), dict(B_VOL="-"), dict(B_VOL="0", CDR_VOL="0.00")):
            self.assertEqual(parse(**fields)["shares"], 301234)
        for key, value in (("TRADE_DATE", "20261126"), ("A_STOCK_CODE", "600124"),
                           ("TOTAL_DOMESTIC_VOL", "0"), ("TOTAL_DOMESTIC_VOL", "0.00001"), ("TOTAL_DOMESTIC_VOL", "-")):
            with self.subTest(key=key, value=value), self.assertRaises(StockError):
                parse(**{key: value})

    def test_replays_only_the_legacy_total_source_for_its_stock_and_date(self):
        date = "2026-11-27"
        shared = dict(method=LEGACY_METHOD, date=date, a_shares=100, a_proof="旧分类股数")
        for sid, url, response, expected in (
            ("600123.SH", shanghai_url("600123"), {"result": [dict(TRADE_DATE="20261127", TOTAL_DOMESTIC_VOL="0.01")]}, 100),
            ("000123.SZ", shenzhen_url("000123"), dict(lastDate=date, data=[dict(now_zgb="0.000004")]), 400),
        ):
            def read_original(ref):
                self.assertEqual(ref, "receipt")
                return json.dumps(response).encode()
            cap = dict(shared, stock_id=sid, shares=99, proof="旧反推股数", sources=[dict(url=url, object_id="receipt")])
            self.assertEqual(issued_figure(cap, sid, date, read_original=read_original).value, expected)
            self.assertIsNone(issued_figure(cap, sid, "2026-11-26", read_original=read_original).value)
            other = dict(cap, sources=[dict(url=url.replace(sid[:6], "000999"), object_id="receipt")])
            self.assertIsNone(issued_figure(other, sid, date, read_original=read_original).value)
            self.assertIsNone(issued_figure(cap, sid, date, read_original=lambda _: b"{}").value)

    def test_finance_binds_to_one_edition_and_only_enters_valuation_after_publication(self):
        original = filing("2026-04-20", "https://www.sse.com.cn/original.pdf",
                          published_time="2026-04-20T17:00:00+08:00")
        edition = filing("2026-04-23", "https://www.sse.com.cn/revised.pdf")
        raw = json.dumps([dict(jzrq="2026-03-31", plrq="2026-04-20", yyzsr=0)]).encode()
        reports = finance_editions(original["stock_id"], [original, edition], {"income": raw}, "2026-04-26")
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["supplement"]["facts"]["revenue"]["value"], "0")
        self.assertFalse(report_set(reports, [original, edition], "2026-04-20"))
        self.assertIn(original["period_end"], report_set(reports, [original, edition], "2026-04-21"))
        self.assertFalse(report_set(reports, [original, edition], "2026-04-24"))
        expected = report_set(reports, [original, edition], "2026-04-24", keep_missing=True)[original["period_end"]]
        self.assertEqual(expected.published, edition["published_at"])
        self.assertIsNone(expected.field("revenue").value)
        competing = filing("2026-04-20", "https://www.sse.com.cn/other.pdf")
        self.assertFalse(report_set(reports, [competing, original]))
        early = dict(original, published_time="2026-04-20T14:00:00+08:00")
        self.assertFalse(finance_editions(original["stock_id"], [early, competing], {"income": raw}, "2026-04-26"))
        self.assertIn(original["period_end"], report_set(reports, [early, competing], "2026-04-20"))  # 另一份缺时分，不能提前影响 15:00 版本

    def test_bank_shows_components_only_when_independent_subtotals_match(self):
        row = dict(lxzc="-", sxfjyjzc="-", yysr=50, yyzsr=50, yyzcb=30, yylr=20, lxsr=30,
                   sxfjyjsr=12, tzsy=3, gyjzbdsy=-1, hdsy=1, qtywsr=2, qtsy=2, fldzcczsy=1)
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        proof = dict(stock_id=link["stock_id"], period=link["period_end"], published=link["published_at"],
                     filing=link["evidence"], reference=link["evidence"], net_amounts=["50", "30", "12", "8"])
        self.assertEqual([r["amount"] for r in bank_income_lines(row, proof, link)], ["30", "12", "8"])
        self.assertEqual(len(bank_income_lines(dict(row, lxsr=Decimal("30.00")), proof, link)), 3)
        self.assertFalse(bank_income_lines(row, {}, link))
        self.assertFalse(bank_income_lines(row, proof, dict(link, published_at="2026-04-23")))
        self.assertFalse(bank_income_lines(dict(row, tzsy=4), proof, link))
        self.assertFalse(bank_income_lines(dict(row, hdsy="-"), proof, link))
        self.assertFalse(bank_income_lines(dict(row, lxzc=5), proof, link))

    def test_finance_keeps_provider_periods_alongside_linked_periods(self):
        link = filing("2026-04-20", "https://www.sse.com.cn/report.pdf")
        raw = json.dumps([dict(jzrq="2021-03-31", plrq="2021-04-20", yyzsr=30),
                          dict(jzrq="2026-03-31", plrq="2026-04-20", yyzsr=50)])
        editions = finance_editions(link["stock_id"], [link], {"income": raw}, "2026-04-21", issuer="测试公司")
        self.assertEqual([e["row"]["date"] for e in editions], ["2021-03-31", "2026-03-31"])
        self.assertEqual([e["supplement"]["source_url"] for e in editions], ["", link["evidence"]])
        self.assertEqual(list(report_set(editions, [link], "2026-04-21")), ["2026-03-31"])

    def test_partial_retry_keeps_verified_facts_of_the_same_filing(self):
        link = filing("2026-04-20", "https://www.sse.com.cn/original.pdf")
        row = dict(jzrq=link["period_end"], plrq=link["published_at"])
        income = json.dumps([dict(row, yyzsr=30)]).encode()
        index = json.dumps([dict(row, jqjzcsyl=4)]).encode()
        before = finance_editions(link["stock_id"], [link], {"income": income, "pershareindex": index}, link["published_at"])
        subset = finance_editions(link["stock_id"], [link], {"income": income}, link["published_at"])
        merged = combine_editions(before, subset, partial=True)
        self.assertEqual(merged, before)
        conflicting = finance_editions(link["stock_id"], [link], {"income": income.replace(b"30", b"31")}, link["published_at"])
        corrected = combine_editions(before, conflicting, partial=False)[0]["supplement"]
        self.assertEqual(corrected["facts"]["roe"]["value"], "4")
        self.assertNotIn("revenue", corrected["facts"])
        self.assertIn("revenue", corrected["conflicts"])
        new = dict(link, published_at="2026-04-23", evidence="https://www.sse.com.cn/revised.pdf")
        self.assertFalse(report_set(merged, [link, new]))

    def test_financial_calls_start_directly_and_failed_attempts_count_toward_daily_limit(self):
        with TemporaryDirectory(prefix="wolf-stock-budget-") as name:
            root = Path(name).resolve()
            store, source = root / "store", root / "source"
            store.mkdir()
            source.mkdir()
            certificate = source / "mairui.licence"
            certificate.write_text("isolated-test-credential")
            certificate.chmod(0o600)
            lookup = StructuredStockLookup(initialize(store, activity=False), StockSource(source))
            self.addCleanup(lookup.close)
            meter = "mairui-used:" + datetime.now(SHANGHAI).date().isoformat()
            with lookup.store.transaction() as c:
                lookup.store.ensure_domain(c)
                lookup.store.write(c, meter, 498)
            with patch("pmi.market_data.stock_lookup.mairui_finance.build_opener") as make:
                call = make.return_value.open
                call.side_effect = [BytesIO(b"[]"), OSError("offline")]
                plan = {"as_of": "2026-11-27"}
                tables, issue = lookup._financial_tables("600123.SH", plan)
                self.assertIn("连接失败", issue)
                self.assertIn("income", tables)
                tables, issue = lookup._financial_tables("600123.SH", plan)
                self.assertIn("旧账用量", issue)
                self.assertEqual(call.call_count, 2)
                for attempt, table in zip(call.call_args_list, ("income", "pershareindex")):
                    self.assertTrue(attempt.args[0].full_url.startswith(
                        f"https://api.mairuiapi.com/hsstock/financial/{table}/600123.SH/"))
            with lookup.store.db.read() as c:
                self.assertEqual(lookup.store.read(c, meter), 498)
                _, registered = read_certificates(lookup.source)
                used = registered.balance(lookup.store, c, datetime.now(SHANGHAI).date().isoformat())
                self.assertEqual(used["used"], 2)

    @patch("pmi.market_data.history_config.HISTORY_YEARS", 5)
    def test_same_day_and_range_reuses_provider_receipts(self):
        billing_day = datetime.now(SHANGHAI).date().isoformat()
        with TemporaryDirectory(prefix="wolf-stock-reuse-") as name:
            root = Path(name).resolve()
            app = StructuredStockLookup(initialize(root, activity=False), StockSource(root))
            self.addCleanup(app.close)
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                for k in TABLES:
                    first = "2020-12-31" if k == "capital" else "2021-01-01"
                    app.store.write(c, "api-mairui:600123.SH:"+k,
                                    dict(windows=["[]"], requested=[first, "2026-04-22"], checked=billing_day))
            with patch("pmi.market_data.stock_lookup.mairui_finance.build_opener", side_effect=AssertionError):
                tables, issue = app._financial_tables("600123.SH", dict(as_of="2026-04-22"))
            self.assertEqual(set(tables), set(TABLES))
            self.assertIsNone(issue)

            # 升级前保存的股本窗口差一个年初基数；只补这一表，成功后同日重试复用。
            key = "api-mairui:600123.SH:capital"
            with app.store.transaction() as c:
                old = app.store.read(c, key)
                app.store.write(c, key, dict(old, requested=["2021-01-01", "2026-04-22"]))
            certificate = root / "mairui.licence"
            certificate.write_text("isolated-test-credential")
            certificate.chmod(0o600)
            with patch("pmi.market_data.stock_lookup.mairui_finance.MairuiClient.fetch", return_value=b"[]") as fetch:
                for _ in range(2):
                    _, issue = app._financial_tables("600123.SH", dict(as_of="2026-04-22"))
                    self.assertIsNone(issue)
                fetch.assert_called_once_with("600123.SH", "capital", "2020-12-31", "2026-04-22")
                fetch.reset_mock()
                _, issue = app._financial_tables("600123.SH", dict(as_of="2026-04-22", refresh_sources=True))
                self.assertIsNone(issue)
                self.assertEqual([call.args[1] for call in fetch.call_args_list], list(TABLES))

    @patch("pmi.market_data.history_config.HISTORY_YEARS", 5)
    def test_download_shows_provider_history_when_exchange_index_fails(self):
        sid = "601232.SH"
        with TemporaryDirectory(prefix="wolf-stock-provider-history-") as name:
            root = Path(name).resolve()
            fixture = seed(root)
            fixture.close()
            source = root / "manual"
            source.mkdir()
            put(source / "markets" / "manual.json", {"markets": ["SH"]})
            certificate = source / "mairui.licence"
            certificate.write_text("isolated-test-credential")
            certificate.chmod(0o600)
            app = StructuredStockLookup(fixture.store.db, StockSource(source, hosts=(
                "query.sse.com.cn", "www.sse.com.cn", "yunhq.sse.com.cn")))
            row = dict(jzrq="2021-03-31", plrq="2021-04-20", yyzsr=30, gsmgsyzzdjlr=5, jbmgsy=".05")
            revision = dict(row, plrq="2021-05-05", yyzsr=33)
            future = dict(row, plrq="2026-12-02", yyzsr=100)
            half = dict(jzrq="2021-06-30", plrq="2021-08-18", yyzsr=75, gsmgsyzzdjlr=13, jbmgsy=".13")
            financial = dict(income=[row, revision, future, half],
                             balance=[dict(jzrq=r["jzrq"],plrq=r["plrq"],j_kcg=20) for r in (row,revision,half)],
                             capital=[dict(bdrq=d,plrq=d,zgb=100,xsltgf=10,ysltag=90)
                                      for d in ("2020-12-31","2021-03-31","2021-06-30")])

            def response(request, **kwargs):
                if "/hscp/jnfh/" in request.full_url:
                    return BytesIO(b"[]")
                table = urlsplit(request.full_url).path.split("/")[3]
                self.assertEqual(parse_qs(urlsplit(request.full_url).query),
                                 {"st": ["20201231" if table == "capital" else "20210101"], "et": ["20261201"]})
                return BytesIO(json.dumps(financial.get(table, [])).encode())

            with (closing(app), patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock,
                  patch.object(StockSource, "read_url", side_effect=StockError("offline", "行情暂缺")),
                  patch("pmi.market_data.stock_lookup.structured_service.SseReports.disclosures",
                        side_effect=StockError("offline", "公告索引缺页")) as index,
                  patch("pmi.market_data.stock_lookup.mairui_finance.build_opener") as make):
                clock.now.return_value = datetime(2026, 12, 1, 16, tzinfo=SHANGHAI)
                make.return_value.open.side_effect = response
                app.start(sid, str(uuid4()), app.details(sid)["plan_id"])
                self.assertEqual(states(settled(app, sid))["finance"], "ready")
                index.assert_called_once()
                self.assertEqual(make.return_value.open.call_count, len(TABLES))
                make.return_value.open.side_effect = AssertionError("打开详情只读本地")
                view = app.research(sid)
                finance = next(p for p in app.details(sid)["materials"] if p["kind"] == "finance")
                self.assertEqual((finance["coverage"], finance["count"]), ("partial", 2))
                self.assertIn("扣非归母净利润（累计、单季）", finance["note"])
                self.assertIn("2021 年一、二季度", finance["note"])
                self.assertNotIn("基本每股收益", finance["note"])
                for gap in view["finance_gaps"]:
                    self.assertIn(gap["period"], finance["note"])
                    self.assertIn(gap["reason"], finance["note"])
                report, half_report = view["finance"]
                self.assertEqual((report["period"], report["published"]), ("2021-03-31", "2021-05-05"))
                value = next(m for m in report["metrics"] if m["key"] == "revenue")
                self.assertEqual(value["value"], "33")
                self.assertIn("麦蕊", value["proof"])
                eps = next(m for m in half_report["metrics"] if m["key"] == "eps")
                self.assertEqual((eps["value"],eps["quarter"],eps["quarter_method"]), ("0.13","0.08","估算"))
                self.assertIn("0.05", eps["quarter_proof"])
                self.assertFalse(view["filings"])
                self.assertTrue(view["finance_gaps"])
                self.assertTrue(all("公告" not in r["reason"] for r in view["finance_gaps"]))
                self.assertEqual(view["issues"]["annual"], "公告索引缺页")
                with app.store.db.read() as c:
                    editions = app.store.read(c, "api-finance:" + sid)
                saved = next(e["supplement"] for e in editions if e["row"]["date"] == half["jzrq"])
                self.assertEqual(saved["facts"]["eps"]["value"], "0.13")
                self.assertNotIn("eps", saved.get("quarter", {}))
                self.assertFalse(report_set(editions, [], "2026-12-01", keep_missing=True))

    def test_retry_advances_after_close_and_preserves_the_last_verified_data_when_the_source_is_late(self):
        sid = "601232.SH"
        with TemporaryDirectory(prefix="wolf-stock-update-") as name:
            root = Path(name).resolve()
            fixture = seed(root)
            fixture.close()
            source = root / "manual"
            source.mkdir()
            put(source / "markets" / "manual.json", {"markets": ["SH"]})
            app = StructuredStockLookup(fixture.store.db, StockSource(source, hosts=(
                "query.sse.com.cn", "www.sse.com.cn", "yunhq.sse.com.cn", THS_HOST, EM_HOST)))
            reports = [announcement(y, "年度", f"{y+1}-04-01") for y in range(2021, 2026)]
            reports.append(announcement(2026, "半年度", "2026-08-01"))
            new_filing = announcement(2026, "三季度", "2026-11-26")
            price_requests, price_starts, share_requests = [], [], []
            delayed = False

            annual = "2025-12-31"
            business_requests, index_requests = [], []
            income = json.dumps([dict(jzrq=annual, plrq="2026-04-01", yysr="100")])
            def transport(url, limit, **options):
                address = urlsplit(url)
                query = parse_qs(address.query)
                if address.hostname in (THS_HOST, EM_HOST):
                    business_requests.append(url)
                    if address.hostname == THS_HOST:
                        return b'{"status_code":0,"data":[]}'
                    if delayed:
                        raise StockError("offline", "测试来源暂缺")
                    return json.dumps({"zygcfx": [dict(SECUCODE=sid, SECURITY_CODE=sid[:6], REPORT_DATE=annual,
                        MAINOP_TYPE="2", ITEM_NAME="合成业务", MAIN_BUSINESS_INCOME=100, MBI_RATIO=1)]}).encode()
                if address.hostname == "query.sse.com.cn":
                    sql = query.get("sqlId", [""])[0]
                    if sql.endswith("GPGK_GBJG_C"):
                        target = price_requests[-1]
                        share_requests.append(target)
                        row = dict(TRADE_DATE=target.replace("-", ""), TOTAL_DOMESTIC_VOL=f"0.{day(target).day}",
                                   B_VOL="0.00", CDR_VOL="0.00")
                        return json.dumps({"result": [row]}).encode()
                    if sql.endswith("GPGK_GSGK_C"):
                        self.fail("不应额外查询公司上市地来核验股本")
                    index_requests.append(url)
                    rows = [r for r in reports if query["beginDate"][0] <= r["SSEDATE"] <= query["endDate"][0]]
                    return page_of(rows, int(query["pageHelp.pageNo"][0]))
                self.assertEqual(address.hostname, "yunhq.sse.com.cn")
                first, last = [datetime.strptime(query[k][0], "%Y%m%d").date() for k in ("begin", "end")]
                price_requests.append(str(last))
                price_starts.append(str(first))
                dates = exchange_sessions("SH", first, last)
                if delayed:
                    dates = dates[:-1]
                rows = [[int(d.replace("-", "")), 10, 20, 9, day(d).day - 10 if d in (
                    "2026-11-25", "2026-11-26", "2026-11-27") else 10, 100, 1000] for d in dates]
                return json.dumps(dict(code=sid[:6], begin=0, end=len(rows), total=len(rows), kline=rows)).encode()

            def download(plan_id=None):
                token = str(uuid4())
                app.start(sid, token, plan_id or app.details(sid)["plan_id"])
                result = settled(app, sid)
                deadline = monotonic() + 2
                while (app.details(sid)["job_active"] or token in app.running) and monotonic() < deadline:
                    sleep(0.01)
                self.assertFalse(app.details(sid)["job_active"])
                self.assertNotIn(token, app.running)
                self.assertEqual(result["request_id"], token)
                return result

            with (closing(app), patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock,
                  patch.object(StockSource, "read_url", side_effect=transport),
                  patch.object(StockSource, "read_browser_document", side_effect=StockError("offline", "测试同行缺项")),
                  patch.object(app, "_financial_tables", return_value=({"income": income}, None))):
                clock.now.return_value = datetime(2026, 11, 26, 14, tzinfo=SHANGHAI)
                first = download()
                self.assertFalse(first["page_complete"])
                self.assertEqual(app.research(sid)["valuation"]["date"], "2026-11-25")
                first_business = list(business_requests)
                self.assertIn(ths_url(sid, annual), first_business)
                self.assertEqual(first_business.count(em_url(sid)), 1)
                self.assertEqual(next(r for r in app.research(sid)["business"]
                                      if r["kind"] == "annual")["lines"][0]["name"], "合成业务")
                before_index = len(index_requests)
                second = download()
                self.assertEqual(second["plan_id"], first["plan_id"])
                self.assertGreater(len(index_requests), before_index)
                self.assertEqual(business_requests, first_business * 2)
                annual_view = next(r for r in app.research(sid)["business"] if r["kind"] == "annual")
                self.assertEqual(annual_view["lines"][0]["name"], "合成业务")
                app.start(sid, second["request_id"], second["plan_id"])
                self.assertEqual(business_requests, first_business * 2)

                key = "api-total-shares:" + sid + ":2026-11-25"
                with app.store.transaction() as c:
                    older = app.store.read(c, key)
                    older.update(method=LEGACY_METHOD, shares=2499, proof="旧版推算", a_shares=2499, a_proof="旧分类")
                    app.store.write(c, key, older)
                self.assertEqual(states(download())["capital"], "ready")
                valuation = app.research(sid)["valuation"]
                self.assertEqual(valuation["shares"], "2500")
                self.assertEqual(valuation["cap"], "37500")
                self.assertTrue(all(v["value"] is None and v["reason"] for v in valuation["items"]))

                clock.now.return_value = datetime(2026, 11, 26, 16, tzinfo=SHANGHAI)
                reports.append(new_filing)
                with self.assertRaisesRegex(StockError, "范围已变化"):
                    app.start(sid, str(uuid4()), first["plan_id"])
                self.assertEqual(states(download())["prices"], "ready")
                view = app.research(sid)
                for period in ("daily", "weekly", "monthly"):
                    self.assertEqual(view["prices"][period][-1]["end"], "2026-11-26")
                    self.assertEqual(view["prices"][period][-1]["close"], "16")
                latest = view["prices"]["daily"][-1]
                self.assertEqual((latest["high"], latest["low"]), ("20", "9"))
                self.assertEqual(view["valuation"]["shares"], "2600")
                self.assertEqual(view["valuation"]["a_share_cap"], "41600")
                self.assertEqual(view["valuation"]["cap"], "41600")
                self.assertTrue(all(v["base"] is None for v in view["valuation"]["items"]))
                with app.store.db.read() as c:
                    capital = app.store.read(c, "api-total-shares:" + sid + ":2026-11-26")
                self.assertIn("0.26 万股", capital["proof"])
                self.assertEqual(len(capital["sources"]), 1)
                self.assertIn("2026-11-26", [r["published"] for r in view["filings"]])

                clock.now.return_value = datetime(2026, 11, 27, 16, tzinfo=SHANGHAI)
                delayed = True
                # 收盘当天合法空表会在本单短暂复查。持续为空仍须保留旧版，不能补写虚假的收盘日。
                with patch("pmi.market_data.stock_lookup.sources.SourceRequests.wait") as backoff:
                    self.assertEqual(states(download())["prices"], "failed")
                self.assertEqual([c.args[0] for c in backoff.call_args_list], [.5, 1, 2, 4])
                self.assertEqual(price_requests[2:], ["2026-11-27"] * 5)
                stale = app.research(sid)
                self.assertEqual(stale["prices"]["daily"][-1], latest)
                self.assertEqual(stale["valuation"]["shares"], "2600")
                self.assertIn("目标收盘日 2026-11-27", stale["prices"]["note"])
                self.assertEqual(next(r for r in stale["business"] if r["kind"] == "annual")["lines"], annual_view["lines"])
                delayed = False
                self.assertEqual(states(download())["prices"], "ready")
                self.assertEqual(app.research(sid)["valuation"]["shares"], "2700")
            self.assertEqual(business_requests.count(ths_url(sid, annual)), 6)
            self.assertEqual(business_requests.count(em_url(sid)), 6)
            self.assertEqual(price_requests, ["2026-11-25", "2026-11-26"] + ["2026-11-27"] * 6)
            self.assertEqual(price_starts[1:], price_requests[1:])
            self.assertEqual(share_requests, ["2026-11-25", "2026-11-26", "2026-11-27"])

    def test_first_f10_download_retries_and_reopens_offline_without_other_sources(self):
        from test_stock_business_f10 import primary

        sid, period = "601232.SH", "2026-06-30"
        with TemporaryDirectory(prefix="wolf-stock-f10-") as name:
            root = Path(name).resolve()
            fixture = seed(root)
            fixture.close()
            source = root / "manual"
            source.mkdir()
            put(source / "markets" / "manual.json", {"markets": ["SH"]})
            app = StructuredStockLookup(fixture.store.db, StockSource(source, hosts=(THS_HOST,)))
            values, calls = ["65.23", "71.45"], []
            target = ths_url(sid, period)
            def transport(url, limit, **kwargs):
                calls.append(url)
                requested = parse_qs(urlsplit(url).query)["date"][0]
                if url != target:
                    return json.dumps(primary(requested, {})).encode()
                if not values:
                    raise StockError("offline", "模拟接口超时")
                payload = primary(requested, {"product": ("61.00", [("接口原项", values.pop(0), "0.77")])})
                payload["status_msg"] = "success"
                return json.dumps(payload).encode()

            with (closing(app), patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock,
                  patch.object(StockSource, "read_url", side_effect=transport),
                  patch.object(app.peers, "start", return_value={"note": "同行资料待补"}),
                  patch.object(app, "_financial_tables", side_effect=AssertionError("无财报也要能展示经营分析"))):
                clock.now.return_value = datetime(2026, 8, 17, 16, tzinfo=SHANGHAI)
                for click, expected in enumerate(("65.23", "71.45", "71.45"), 1):
                    token = str(uuid4())
                    app.start(sid, token, app.details(sid)["plan_id"])
                    deadline = monotonic() + 5
                    while app.details(sid)["job_active"] and monotonic() < deadline:
                        sleep(0.01)
                    self.assertFalse(app.details(sid)["job_active"])
                    self.assertEqual(calls.count(target), click)
                    r, = app.research(sid)["business"]
                    self.assertEqual((r["period"], r["published"], r["source_totals"]["product"]), (period, "", "61.00"))
                    self.assertEqual((r["lines"][0]["amount"], r["lines"][0]["pct"]), (expected, "77"))
                    current = next(p for p in app.details(sid)["materials"] if p["kind"] == "interim")
                    self.assertEqual(current["coverage"], "complete" if click < 3 else "partial")
                    if click == 1:
                        # 旧订单拿到收入分项后仍沿用先前的“部分”。读取时修正展示，不回写历史订单。
                        with app.store.transaction() as c:
                            job = app.store.read(c, "api-job:" + sid)
                            saved = next(p for p in job["materials"] if p["kind"] == "interim")
                            self.assertEqual(saved["coverage"], "complete")
                            saved["coverage"] = "partial"
                            app.store.write(c, "api-job:" + sid, job)
                        reopened = next(p for p in app.details(sid)["materials"] if p["kind"] == "interim")
                        self.assertEqual(reopened["coverage"], "complete")
                        with app.store.db.read() as c:
                            self.assertEqual(app.store.read(c, "api-job:" + sid), job)
                    if click == 3:
                        self.assertIn("上次下载", current["note"])
                    app.start(sid, token)
                    self.assertEqual(calls.count(target), click)
                with app.store.db.read() as c:
                    originals = [app.store.read(c, row[0]) for row in c.execute(
                        "SELECT key FROM state WHERE key LIKE ?", ("api-f10-response:" + sid + ":%",))]
                bodies = [json.loads(raw["body"]) for raw in originals if raw["url"] == target]
                self.assertEqual(len(bodies), 2)
                self.assertTrue(all(payload["status_msg"] == "success" for payload in bodies))
                self.assertIn("模拟接口超时", app.details(sid)["reason"])
                self.assertIn("上次下载", app.research(sid)["issues"]["interim"])
            with closing(StructuredStockLookup(fixture.store.db, None)) as offline:
                self.assertEqual(offline.research(sid)["business"], [r])
            from http_test_support import ReadClient
            client = ReadClient(root / "store")
            with closing(client.config.market_data.stock_lookup):
                for profile, supports_totals in (("stock-business-v1", True), ("stock-finance-v2", False),
                                                ("stock-structured-v1", False)):
                    reply = client.request("/api/stocks/" + sid + "/research",
                                           headers={"Accept": "application/json;profile=" + profile})
                    self.assertEqual(reply.status, 200, reply.body)
                    self.assertIn("accept", reply.headers["vary"].lower())
                    loaded, = reply.json()["business"]
                    self.assertEqual("source_totals" in loaded, supports_totals)
                    self.assertEqual(loaded["lines"], r["lines"])

    def test_exchange_failure_keeps_metadata_without_writing_an_unexpected_document(self):
        with TemporaryDirectory(prefix="wolf-stock-links-") as name:
            root = Path(name).resolve()
            app = StructuredStockLookup(initialize(root, activity=False), StockSource(root))
            self.addCleanup(app.close)
            job = {}
            def change(kind, action):
                with app.store.transaction() as c:
                    app.store.ensure_domain(c)
                    action(c, job, {})
                return True
            inputs = ExchangeInputs(app.store, app.source, dict(structured=True, market="SH", as_of="2026-04-22",
                                    stock_id="600123.SH"), change, app.check_writes)
            with patch.object(inputs.originals, "put", side_effect=AssertionError):
                inputs.failed_page("finance", "https://www.sse.com.cn/index", b"%PDF-test", {"reason": "索引格式错误"})
            with app.store.db.read() as c:
                record = app.store.read(c, next(iter(job["report_page_failures"])))
                self.assertEqual(record["byte_length"], 9)
                self.assertNotIn("object_id", record)


if __name__ == "__main__":
    unittest.main()
