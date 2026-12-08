"""ETF 正式查询投影。算例只在隔离输入或临时 SQLite 运行。"""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pmi.market_data.etf_query.view import project
from pmi.market_data.stock_lookup.sources import StockError

FUND = {"id": "510300.SH", "market": "SH", "code": "510300", "name": "合成基金", "manager": "合成管理人"}
JOB = {"attempted": False, "active": False, "note": "尚未下载"}
URL = "https://www.sse.com.cn/test.pdf"
DAYS = ["2026-08-24", "2026-08-25", "2026-08-26"]


def fact(kind, on, data, *, public=None):
    if kind == "daily":
        # 默认算例原表以人民币报价；跨币种和缺单位的反例另行指定。
        data = {"nav_currency": "CNY", "trade_currency": "CNY", "benchmark_currency": "CNY", **data}
        if "shares" in data:
            data = {"share_scope":"挂牌份额", "share_unit":"份", **data}
    return {"kind": kind, "date": on, "public": public or on, "data": data, "source": URL}


def result(data, **selection):
    return project(FUND, "2026-08-23", data, JOB, today=date(2026, 9, 4), **selection)


class ViewTests(TestCase):
    def test_missing_etf_currency_defaults_to_cny_and_disclosed_usd_is_preserved(self):
        for nav_unit, unit, premium, size in (("美元", "USD", None, 1000), (None, "CNY", 2, 1000)):
            rows = [
                fact(
                    "daily",
                    d,
                    dict(
                        nav=2,
                        close=2.04,
                        benchmark=100,
                        shares=500,
                        nav_currency=nav_unit,
                        events_verified=True,
                    ),
                )
                for d in DAYS
            ]
            view = result(rows)
            row = view["rows"][-1]
            self.assertEqual(
                (row["close"], row["nav"], row["trade_currency"], row["premium"]), (2.04, 2, "CNY", premium)
            )
            self.assertEqual(view["performance"]["difference"], None if unit == "USD" else 0)
            self.assertEqual(view["performance"]["benchmark"], 0)
            self.assertEqual((row["size"], row["nav_currency"]), (size, unit))

    def test_both_listing_markets_including_cross_border_use_the_default_only_for_missing_units(self):
        for code, market in (("510001", "SH"), ("159001", "SZ")):
            fund = dict(FUND, id=f"{code}.{market}", code=code, market=market, fund_type="跨境ETF")
            tape = [fact("daily", DAYS[0], dict(close=2.04, nav=2, shares=500, nav_currency=None,
                                                trade_currency="--", benchmark=100, benchmark_currency=None))]
            def show():
                return project(fund, "2026-08-23", tape, JOB, today=date(2026,9,4))
            view = show()
            row = view["rows"][-1]
            self.assertEqual((row["nav_currency"],row["trade_currency"],row["premium"],row["size"]),("CNY","CNY",2,1000))
            self.assertIn({"name":"计价货币","value":"人民币（默认）"},view["profile"])
            self.assertIsNone(tape[0]["data"]["nav_currency"])
            self.assertIsNone(view["performance"]["benchmark"])
            tape.append(fact("profile","2026-08-20",{"currency":"港元","trade_currency":"美元"}))
            row = show()["rows"][-1]
            self.assertEqual((row["nav_currency"], row["trade_currency"], row["premium"]), ("HKD","USD",None))
            tape[0]["data"]["nav_currency"] = "USD"
            self.assertEqual(show()["rows"][-1]["premium"], 2)
            tape[0]["data"].pop("nav")
            self.assertIsNone(show()["rows"][-1]["size"])

    def test_future_currency_disclosure_cannot_change_earlier_observation(self):
        series = [fact("daily", DAYS[0], {"nav":"2", "close":"2.04", "nav_currency":None}),
                  fact("profile",DAYS[0],{"currency":"美元"},public=DAYS[2])]
        then = result(series, as_of=DAYS[1])["rows"][-1]
        latest = result(series)["rows"][-1]
        self.assertEqual((then["nav_currency"],then["premium"]),("CNY",2))
        self.assertEqual((latest["nav_currency"],latest["premium"]),("USD",None))

    def test_daily_and_fund_benchmark(self):
        facts = [
            fact("daily", d, {"nav": v, "events_verified": True, "benchmark": b})
            for d, v, b in zip(DAYS, ("1.00", "1.10", "0.99"), (100, 105, 102))
        ]
        self.assertEqual(result(facts)["performance"], dict(fund=-1, benchmark=2, difference=-3, drawdown=10))
        no_middle = result([facts[0], facts[2]])
        self.assertEqual(no_middle["rows"][1]["date"], DAYS[1])
        self.assertIsNone(no_middle["performance"]["drawdown"])
        self.assertIsNone(no_middle["performance"]["fund"])
        self.assertEqual(no_middle["performance"]["benchmark"], 2)
        facts = [
            fact("daily", DAYS[0], {"shares": 1000000}),
            fact(
                "daily", DAYS[1], {"shares": 1100000, "close": "2.04", "amount": 123, "events_verified": True}
            ),
            fact("daily", DAYS[1], {"nav": "2.00"}, public=DAYS[2]),
        ]
        old = result(facts, as_of=DAYS[1])["rows"][-1]
        latest = result(facts)["rows"][-1]
        self.assertEqual(
            [old[k] for k in ("close", "amount", "shares", "change", "flow", "size", "premium")],
            [2.04, 123, 1100000, 100000, None, None, None],
        )
        self.assertEqual([latest[k] for k in ("flow", "size", "premium")], [200000, 2200000, 2])
        self.assertTrue(all(t["value"] is None for t in result(facts)["totals"]))

    def test_reinvestment_split_and_missing_terms(self):
        daily = [
            fact("daily", on, {"nav": nav, "events_verified": True})
            for on, nav in zip(DAYS, ("1", ".90", ".99"))
        ]
        dividend = fact("event", DAYS[1], {"type": "dividend", "per_unit": ".10", "reinvest_nav": ".90"})
        view = result([*daily, dividend])
        self.assertEqual(view["rows"][1]["fund_return"], 0)
        self.assertAlmostEqual(view["performance"]["fund"], 10)
        self.assertEqual(view["performance"]["drawdown"], 0)
        partial = result([*daily, fact("event", DAYS[1], {"type": "dividend", "per_unit": ".10"})])
        self.assertIsNone(partial["performance"]["fund"])
        self.assertIsNone(partial["performance"]["drawdown"])
        split = [
            fact("daily", DAYS[0], {"nav": "2", "shares": 50}),
            fact("daily", DAYS[1], {"nav": "1", "shares": 100, "events_verified": True}),
            fact("event", DAYS[1], {"type": "split", "factor": "2", "tail": "0"}),
        ]
        row = result(split)["rows"][-1]
        self.assertEqual([row[k] for k in ("fund_return", "change", "flow")], [0, 0, 0])
        self.assertIsNone(row["price_change"])

    def test_weekend_publication_correction_and_weights(self):
        portfolio = {
            "positions": [{"code": "600001", "group": "指数投资", "name": "合成股", "weight": 3}],
            "assets": [{"name": "股票", "weight": 75}, {"name": "债券", "weight": 30}],
            "industries": [
                {"name": "采矿业", "group": "指数投资 · 境内", "weight": "2.50"},
                {"name": "资料缺项行业", "weight": None},
                {"name": "制造业", "group": "指数投资 · 境内", "weight": "52.12"},
                {"name": "采矿业", "group": "积极投资 · 境内", "weight": "0"},
                {"name": "运输业", "weight": "2.50"},
            ],
        }
        fp = fact("portfolio", "2026-06-30", portfolio, public="2026-08-29")
        revised = fact(
            "portfolio",
            "2026-06-30",
            {**portfolio, "assets": [{"name": "股票", "weight": 76}]},
            public="2026-09-02",
        )
        fs = [
            fact("daily", "2026-08-28", {"close": 2}),
            fp,
            revised,
            fact("notice", "2026-06-30", {"title": "合成中报"}, public="2026-08-29"),
        ]
        self.assertIsNone(result(fs, as_of="2026-08-28")["portfolio"])
        weekend = result(fs, as_of="2026-08-29")
        self.assertEqual(weekend["trade_date"], "2026-08-28")
        self.assertEqual(weekend["notices"][0]["public"], "2026-08-29")
        self.assertIsNone(weekend["portfolio"]["top_weight"])
        self.assertEqual(sum(i["weight"] for i in weekend["portfolio"]["assets"]), 105)
        self.assertEqual([(i["name"], i["weight"]) for i in weekend["portfolio"]["industries"]], [
            ("制造业", 52.12), ("采矿业", 2.5), ("运输业", 2.5), ("采矿业", 0), ("资料缺项行业", None),
        ])
        self.assertEqual(result(fs)["portfolio"]["assets"][0]["weight"], 76)
        self.assertIsNone(result(fs, as_of="2026-08-28", report="2026-06-30")["portfolio"])

    def test_holder_comparability_and_missing_personal(self):
        records = [
            fact(
                "holders",
                "2025-12-31",
                {"institution": 70, "institution_shares": 70, "scope": "全基金"},
                public="2026-03-31",
            ),
            fact(
                "holders",
                "2026-06-30",
                {"institution": 75, "institution_shares": 75, "personal": 25, "scope": "全基金"},
                public="2026-08-29",
            ),
        ]
        holder = result(records)["holders"]
        self.assertEqual((holder["institution"], holder["personal"], holder["points"]), (75, 25, 5))
        self.assertIsNone(result(records, as_of="2026-08-28")["holders"]["personal"])
        del records[1]["data"]["scope"]
        self.assertIsNone(result(records)["holders"]["points"])

    def test_mixed_http_reads_and_legacy_identity(self):
        from http_test_support import ReadClient
        from urllib.parse import urlencode
        from pmi.market_data.etf_query.download import append_facts
        from sqlite_fixture import initialize
        from uuid import uuid4

        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            initialize(root)
            client = ReadClient(root)
            service = client.config.market_data.stock_lookup
            self.addCleanup(service.close)
            with service.store.transaction() as c:
                service.store.ensure_domain(c)
                service.store.write(
                    c, "etf-catalog", {"as_of": "2026-08-23", "complete": True, "funds": [FUND]}
                )
            url = "/api/stocks/"
            for q in ("5103", "%E5%90%88%E6%88%90"):
                page = client.request(url + "catalog?query=" + q + "&include_etf=1")
                self.assertEqual(page.status, 200, page.body[:250])
                self.assertEqual(page.json()["items"][0]["kind"], "etf")
            self.assertFalse(client.request(url + "catalog?query=510300").json()["items"])
            detail = client.request(url + "510300.SH/etf-query")
            self.assertEqual(detail.status, 200, detail.body[:250])
            self.assertFalse(detail.json()["job"]["attempted"])
            full_name = "合成全市场交易型开放式证券投资基金"
            with service.store.transaction() as c:
                append_facts(c, FUND["id"], [fact("profile", DAYS[0], {"full_name": full_name})], DAYS[0])
            query = urlencode({"include_etf": "1", "query": full_name})
            named = client.request(url + "catalog?" + query)
            self.assertEqual([item["id"] for item in named.json()["items"]], [FUND["id"]])
            headers = {"x-wolf-request-id": str(uuid4()), "content-type": "application/json"}
            changed = client.request(
                url + "510300.SH/favorite?include_etf=1", "POST", headers=headers, body=b'{"selected":true}'
            )
            self.assertEqual(changed.status, 200, changed.body[:250])
            self.assertFalse(client.request(url + "favorites").json()["items"])
            self.assertEqual(client.request(url + "favorites?include_etf=1").json()["items"][0]["kind"], "etf")
            self.assertEqual(client.request(url + "510300.SH/etf-query?days=17").status, 422)
            self.assertEqual(client.request(url + "510300.SH/etf-query?as_of=2026-02-30").status, 409)

    def test_etf_names_put_manager_first_and_keep_original_search_terms(self):
        from pmi.market_data.etf_query.identity import aliases, public_identity

        cases = [
            ("300ETF", ["沪深300ETF华泰柏瑞"], "华泰柏瑞基金管理有限公司", "华泰柏瑞沪深300ETF"),
            ("沪深300ETF嘉实", [], "嘉实基金管理有限公司", "嘉实沪深300ETF"),
            ("A500增强ETF工银", [], "工银瑞信基金管理有限公司", "工银瑞信A500增强ETF"),
            ("日利", ["银华日利ETF"], "银华基金管理股份有限公司", "银华日利ETF"),
            ("科技ETF", [], "合成基金管理有限公司", "合成科技ETF"),
        ]
        for name, expanded, manager, expected in cases:
            with self.subTest(name=name):
                fund = {**FUND, "name": name, "aliases": expanded, "manager": manager}
                self.assertEqual(public_identity(fund)["name"], expected)
                self.assertIn(name, aliases(fund))
                self.assertTrue(set(expanded) <= set(aliases(fund)))

    def test_benchmark_history_uses_declared_profile_and_known_dates(self):
        import json
        from threading import Event
        from pmi.market_data.etf_query.benchmark import history

        job = dict(start=DAYS[0], end=DAYS[-1], clicked=DAYS[-1] + "T16:00:00+08:00")
        raw = json.dumps(
            dict(
                code="000300",
                begin=0,
                end=3,
                total=3,
                kline=[
                    [int(on.replace("-", "")), 100, 105, 95, point, 5, 100]
                    for on, point in zip(DAYS, (100, 105, 102))
                ],
            )
        ).encode()
        calls = []

        def get(url):
            calls.append(url)
            return raw

        profile = fact("profile", DAYS[0], {"benchmark_name": "沪深300指数收益率", "currency": "人民币"})
        batches = list(history(get, FUND, job, [profile], Event()))
        self.assertEqual(len(batches), 1)
        rows, note = batches[0]
        self.assertEqual(note, "")
        self.assertEqual(len(calls), 1)
        self.assertIn("/v1/sh1/dayk/000300?", calls[0])
        self.assertEqual(rows[-1]["data"]["benchmark"], "102")
        self.assertEqual(list(history(get, FUND, job, [profile, *rows], Event())), [])
        different = fact("profile", DAYS[1], {"benchmark_name": "沪深300全收益指数", "currency": "人民币"})
        self.assertTrue(list(history(get, FUND, job, [different], Event()))[0][1])
        self.assertEqual(len(calls), 1)
        del profile["data"]["currency"]
        other_listing = {**FUND, "id": "159919.SZ", "code": "159919", "market": "SZ"}
        observations, note = list(history(get, other_listing, job, [profile], Event()))[0]
        self.assertFalse(note)
        self.assertEqual(observations[-1]["data"]["benchmark_currency"], "CNY")
        obsolete = [fact("daily", on, {"benchmark_id": "csi:000852:price"}, public=job["end"]) for on in DAYS]
        restored, note = list(history(get, FUND, job, [profile, *observations, *obsolete], Event()))[0]
        self.assertFalse(note)
        self.assertEqual([r["date"] for r in restored], DAYS)

    def test_catalog_and_report_profile_are_versioned_per_field(self):
        report = fact(
            "profile", "2026-06-30", {"manager": "旧管理人", "currency": "人民币"}, public="2026-08-22"
        )
        fund = {**FUND, "manager": "新管理人"}

        def profile(on):
            view = project(fund, "2026-09-02", [report], JOB, as_of=on, today=date(2026, 9, 4))
            return {r["name"]: r["value"] for r in view["profile"]}

        self.assertEqual(profile("2026-09-01")["基金管理人"], "旧管理人")
        self.assertEqual(profile("2026-09-03")["基金管理人"], "新管理人")
        self.assertEqual(profile("2026-09-03")["计价货币"], "人民币")

    def test_official_summary_annual_fees_require_named_fund_and_year_header(self):
        from pmi.market_data.etf_query.profile import profile_tables

        pages = [
            ("产品资料概要", [[["基金代码", "510300", "交易币种", "人民币"], ["基金管理人", "合成管理人"]]]),
            (
                "基金运作相关费用",
                [
                    [
                        ["费用类别", "年费率或金额", "收取方"],
                        ["管理费", "0.15%", "管理人"],
                        ["托管费", "0.05%", "托管人"],
                        ["认购费", "1.2%", "销售机构"],
                    ]
                ],
            ),
        ]
        facts = profile_tables(pages, FUND["id"], "2026-10-09", URL)
        self.assertEqual(facts[1]["data"], dict(management_fee="0.15", custody_fee="0.05"))
        self.assertEqual(facts[0]["data"]["trade_currency"], "人民币")
        self.assertNotIn("currency", facts[0]["data"])
        self.assertTrue(facts[1]["source"].endswith("#page=2"))
        self.assertEqual(profile_tables(pages, "510050.SH", "2026-10-09", URL), [])
