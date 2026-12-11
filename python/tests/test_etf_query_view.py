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
    def test_download_summary_uses_order_date_and_complete_quote_fields(self):
        from contextlib import closing
        from datetime import datetime
        from pmi.market_data.etf_query.download import append_facts
        from pmi.market_data.etf_query.view import read_view
        from pmi.market_data.stock_lookup.sources import SHANGHAI
        from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
        from sqlite_fixture import initialize

        sid, first, target = "159001.SZ", DAYS[0], DAYS[-1]
        job = dict(start=first, end=target, note="归档报表连接中断", result=dict(state="partial"))
        fields = dict(open=2, high=2, low=2, close=2, volume=0)
        def price(on, values):
            return dict(fact("daily", on, values), source="https://www.szse.cn/test")
        with TemporaryDirectory() as tmp, closing(StructuredStockLookup(initialize(Path(tmp).resolve()))) as app:
            # 当前视图比订单晚一天，另一天的缺项不计在此单内。
            app.etf_downloads.clock = lambda: datetime(2026, 8, 27, 16, tzinfo=SHANGHAI)
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "etf-catalog", dict(as_of=target, funds=[dict(FUND, id=sid, market="SZ", code=sid[:6], listed_on=first)]))
                app.store.write(c, "etf-job:" + sid, job)
                append_facts(c, sid, [price(first, dict(fields, amount=0)), price(target, fields)], target)
            def read_note(**selection):
                return read_view(app, sid, availability=True, **selection)["job"]["note"]
            note = read_note()
            self.assertIn(f"{target} 尚无完整行情", note)
            self.assertIn("历史行情 · 待补 1 个交易日（" + DAYS[1] + "）", note)
            with app.store.transaction() as c:
                append_facts(c, sid, [price(target, dict(amount=0))], target)
            note = read_note()
            self.assertIn(f"{target} 已入库", note)
            self.assertIn("其他历史缺项 · 日终份额 2 日", note)
            self.assertTrue(note.endswith("\n\n" + job["note"]))
            self.assertEqual(read_note(as_of=first), job["note"])
            self.assertEqual(app.etf_downloads.status(sid)["note"], job["note"])

    def test_benchmark_descriptions_share_identity_without_changing_source_roles(self):
        from threading import Event
        from pmi.market_data.etf_query.benchmark import _index, assignments, history

        for description, expected in (
            ("本基金的业绩比较基准为“上证 ５０ 指数”收益率。", "sse:000016:price"),
            ("标的指数收益率。本基金的标的指数为中证500指数。", "csi:000905:price"),
            ("中证500指数（指数代码：399905.SZ）", "csi:000905:price"),
            ("上证50全收益指数收益率", "sse:H00016:total"),
            ("沪深300指数同期收益率", "csi:000300:price"),
        ):
            with self.subTest(description=description):
                self.assertEqual(_index(description).index_id, expected)
        for description in ("中证500指数（000016）", "95%×上证50指数收益率＋5%×存款利率", "某境外指数"):
            self.assertIsNone(_index(description))

        generic = fact("profile", DAYS[0], {"benchmark_name":"标的指数收益率"})
        tracking = fact("profile", DAYS[0], {"tracking_index":"中证500指数"})
        other = dict(tracking, source=URL.replace("test.pdf","second.pdf"))
        self.assertIsNone(assignments([generic, other], DAYS, DAYS[-1])[DAYS[0]][1])
        assigned = assignments([generic, dict(tracking, source=URL+"#page=4")], DAYS, DAYS[-1])
        self.assertEqual(assigned[DAYS[0]][1].index_id, "csi:000905:price")
        conflict = dict(other, data={"benchmark_name":"上证50指数"})
        self.assertIsNone(assignments([generic, tracking, conflict], DAYS, DAYS[-1])[DAYS[0]][1])
        job = dict(start=DAYS[0], end=DAYS[-1], clicked=DAYS[-1]+"T18:00")
        for name in ("上证50指数", "中证500指数"):
            rows = [fact("profile", DAYS[1], {"benchmark_name":name})]
            batches = list(history(lambda *_: self.fail("自动更新不请求仅获手动许可的指数"), FUND, job, rows, Event()))
            self.assertEqual([(b.issues[0]["code"], b.issues[0]["first"], b.issues[0]["last"]) for b,_ in batches],
                             [("missing_input", DAYS[0], DAYS[0]), ("source_not_connected", DAYS[1], DAYS[-1])])

    def test_manual_benchmark_only_fills_missing_disclosed_price_days(self):
        import json
        from threading import Event
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_query.benchmark import _index, history
        for name, code in (("上证50指数","000016"), ("中证500指数","000905")):
            dates = ["2026-12-01","2026-12-02","2026-12-03","2026-12-04"]
            identity = _index(name).index_id
            rows = [fact("profile",dates[1],{"benchmark_name":name}),
                    fact("daily",dates[2],{"benchmark":"101","benchmark_id":identity,"benchmark_currency":"CNY"})]
            job = dict(start=dates[0],end=dates[-1],clicked=dates[-1],manual_benchmark=True)
            requests = []
            def get(url):
                parsed = urlsplit(url)
                self.assertEqual(parsed.path, "/v1/sh1/dayk/"+code)
                query = parse_qs(parsed.query)
                self.assertEqual(query["begin"],query["end"])
                stamp = query["begin"][0]
                requests.append(stamp)
                return json.dumps(dict(code=code,begin=0,end=1,total=1,kline=[[int(stamp),100,102,98,101,0,0]])).encode()
            batches = list(history(get, FUND, job, rows, Event()))
            self.assertEqual(requests,["20261204","20261202"])
            saved = [r for batch,_ in batches for r in batch]
            self.assertEqual({r["data"]["benchmark_id"] for r in saved},{identity})
            self.assertTrue(all(not batch for batch,_ in history(lambda _: self.fail("完整日期不重取"),
                                FUND, job, [*rows,*saved], Event())))

    def test_benchmark_change_does_not_join_two_ends_across_different_scope(self):
        points = [fact("daily", d, dict(close=1, benchmark=100+i, benchmark_id="csi:000300:price")) for i,d in enumerate(DAYS)]
        rows = [fact("profile", d, {"benchmark_name": name}, public=DAYS[-1]) for d,name in
                zip(DAYS, ("沪深300指数", "中证500指数", "沪深300指数"))]
        self.assertIsNotNone(result(points+rows[:1])["performance"]["benchmark"])
        self.assertIsNone(result(points+rows)["performance"]["benchmark"])
        self.assertNotIn("中证500", str(result(points+rows, as_of=DAYS[1])["benchmark_name"]))

    def test_report_fields_keep_their_period_and_disclosure_and_explicit_empty_holding(self):
        older, latest = "2025-12-31", "2026-06-30"
        old = fact("portfolio", older, dict(assets=[dict(name="股票", weight="61", page=9)],
                   positions=[dict(name="样本", code="000123", rank=2, group="指数投资", weight=4)]), public="2026-03-30")
        new = fact("portfolio", latest, dict(industries=[dict(name="制造业", weight=50)]), public="2026-08-28")
        holders = [fact("holders", older, dict(personal=30, institution=70, scope="挂牌份额"), public="2026-03-30"),
                   fact("holders", latest, dict(personal=25, scope="挂牌份额"), public="2026-08-28")]
        rows = [old, new, *holders]
        read = result(rows, report_sources=True)
        portfolio, own = read["portfolio"], read["holders"]
        self.assertEqual((portfolio["period"], portfolio["positions"][0]["rank"]), (latest, 2))
        sources = {r["field"]:r for r in portfolio["field_sources"]}
        self.assertEqual((sources["assets"]["period"], sources["assets"]["public"], sources["assets"]["source"]),
                         (older, "2026-03-30", URL+"#page=9"))
        self.assertEqual((own["personal"], own["institution"], own["points"]), (25, 70, None))
        self.assertEqual(own["field_sources"][0]["period"], older)
        self.assertFalse(result(rows, report=latest, report_sources=True)["portfolio"]["positions"])
        self.assertEqual(result(rows, as_of="2026-08-27", report_sources=True)["portfolio"]["period"], older)
        revised = fact("portfolio", latest, dict(no_stocks=True), public="2026-08-30")
        revised_view = result([*rows, revised], report_sources=True)
        cleared = revised_view["portfolio"]
        self.assertEqual((cleared["positions"], cleared["industries"], revised_view["stock_holdings_status"]), ([], [], "none_held"))
        self.assertNotIn("field_sources", result(rows)["portfolio"])
        cash = project(dict(FUND, fund_type="交易型货币基金"), DAYS[0], [], JOB, report_sources=True,
                       today=date(2026, 9, 4))
        self.assertEqual(cash["stock_holdings_status"], "inapplicable")
        self.assertNotIn("stock_holdings_status", result([], report_sources=True))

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
                append_facts(c, FUND["id"], [fact("daily",d,dict(nav=2,shares=100)) for d in DAYS], DAYS[-1])
            path = url + FUND["id"] + "/etf-query?as_of=" + DAYS[-1] + "&nav_page=1"
            updated = client.request(path, headers={"accept":"application/json;profile=etf-estimates-v1"})
            self.assertEqual(updated.status, 200, updated.body[:200])
            total = updated.json()["totals"][0]
            self.assertEqual((total["value"],total["status"],total["valid_days"],total["estimated_dates"]),
                             (0,"partial",2,DAYS[1:]))
            self.assertEqual(updated.json()["nav_history"]["latest"]["conversion_status"],"estimated")
            older = client.request(path, headers={"accept":"application/json;profile=etf-report-fields-v1"}).json()
            self.assertIsNone(older["totals"][0]["value"])
            self.assertNotIn("conversion_status",older["rows"][-1])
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
