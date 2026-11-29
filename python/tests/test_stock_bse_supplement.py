"""北市财报有歧义时留缺，手动同行任务按股票、截止日期和来源分组。"""

import json
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from pmi.market_data.stock_lookup.bse_financial import balance_anchor, filing_currency, needs_refresh, summary_rows
from pmi.market_data.stock_lookup.bse_tables import bse_tables
from pmi.market_data.stock_lookup.bse_prices import price_rows, price_url
from pmi.market_data.stock_lookup.bse_valuation import ordinary_equity
from pmi.market_data.stock_lookup.reports import _has_quarter_columns
from pmi.market_data.stock_lookup.research_finance import Figure
from pmi.market_data.stock_lookup.f10_source import HOST, UNITS
from pmi.market_data.stock_lookup.peer_quotes import current_quote, latest_closed, post_close, publish_quote
from pmi.market_data.storage.database import canonical, digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.originals import Originals
from pmi.market_data.stock_lookup.sources import SHANGHAI, invalid
from pmi.market_data.stock_lookup.research import read_peers
from pmi.market_data.stock_lookup.research_valuation import quarter_amounts, valuation
from pmi.market_data.stock_lookup.sources import StockError, StockSource
from stock_market_fixture import seed, CUTOFF


class BseSupplementTests(TestCase):
    def test_annual_opening_date_and_targeted_currency_replay(self):
        page = ("（一） 合并资产负债表\n单位：元\n项目 附注 2020年12月31日 2020年1月1日\n"
                "资产总计 170.00 150.00\n负债合计 70.00 35.00")
        self.assertEqual(balance_anchor([page], "2020-12-31")["资产总计"][0][0], "170.00")
        for bad in ("2020年3月31日", "2019年1月1日"):
            self.assertFalse(balance_anchor([page.replace("2020年1月1日", bad)], "2020-12-31"))
        self.assertTrue(needs_refresh({"bse_extract_version": 2}))
        self.assertFalse(needs_refresh({"bse_extract_version": 2, "currency_proof": {"page": 8}}))

    def test_annual_quarter_columns_must_match_printed_months_and_values(self):
        parts = [(90, 0, "2025 年分季度主要财务数据"), (40, 0, "营业收入")]
        for i, (name, span) in enumerate(zip("一二三四", ("1-3", "4-6", "7-9", "10-12")), 1):
            parts += [
                (70, i * 60, f"第{name}季度"),
                (60, i * 60 - 6, f"（{span}月份）"),
                (40, i * 60 - 8, "120.00"),
            ]
        self.assertTrue(_has_quarter_columns(parts))
        reversed_heads = [(y, 300 - x if y == 70 else x, label) for y, x, label in parts]
        self.assertFalse(_has_quarter_columns(reversed_heads))
        self.assertFalse(_has_quarter_columns(parts[:-1]))

    def test_quarter_breakdown_does_not_subtract_a_later_revision(self):
        def report(end, published, profit):
            r = Mock(period=end, published=published, basis=None)
            r.data = {"stock_id": "920234.BJ", "currency_proof": {"page": 2}, "no_restatement": True}
            r.field.return_value = Figure(Decimal(profit), end)
            r.cumulative_quarter.return_value = Figure(None, reason="缺少可比相邻报告")
            r.direct = {"parent": r.field.return_value}
            return r

        first = report("2026-03-31", "2026-10-22", 20)
        half = report("2026-06-30", "2026-08-28", 50)
        latest = report("2026-09-30", "2026-10-29", 80)
        latest.bse_interim_matches.return_value = True
        reports = {r.period: r for r in (first, half, latest)}
        self.assertIsNone(quarter_amounts(reports, latest, "parent")[half.period].value)
        first.published = "2026-04-29"
        self.assertEqual(quarter_amounts(reports, latest, "parent")[half.period].value, 30)

    def test_bse_daily_units_cutoff_order_and_calendar(self):
        start, end = date(2026, 11, 19), date(2026, 11, 20)
        bar = dict(jsrq="20261119", jrkp=5, drzd=7, drzx=4, jrsp=6, cjl=2309, cjje=16163.50)
        last = dict(bar, jsrq="20261120")

        def body(rows):
            return b"wolfBars(" + json.dumps(dict(status=0, data=rows)).encode() + b")"

        rows = price_rows(body([bar, last, dict(last, jsrq="20261123")]), start, end)
        self.assertEqual([r["date"] for r in rows], [str(start), str(end)])
        self.assertEqual((rows[1]["volume"], rows[1]["amount"]), ("2309", "16163.5"))
        self.assertIn("/920234.do?", price_url("920234.BJ"))
        for invalid_rows in ([bar, bar], [last, bar], [dict(bar, cjl=1.5)], [dict(bar, cjje=None)]):
            with self.assertRaises(StockError):
                price_rows(body(invalid_rows), start, end)
        with TemporaryDirectory(dir="/private/tmp") as root:
            source = StockSource(Path(root))
            spec = {"provider": "bse-prices"}
            source.check_price_dates("920234.BJ", start, end, [str(start), str(end)], spec)
            with self.assertRaises(StockError):
                source.check_price_dates("920234.BJ", start, end, [str(start)], spec)

    def test_ordinary_equity_requires_reconciliation_and_both_periods(self):
        rows = [
            "(一) 合并资产负债表",
            "单位：元",
            "项目 2026年9月30日 2025年12月31日",
            "所有者权益（或股东权益）：",
            "股本 100 80",
            "其他权益工具",
            "其中：优先股",
            "永续债",
            "资本公积 11 10",
            "减：库存股 4 4",
            "其他综合收益 -2 -2",
            "专项储备 3 2",
            "盈余公积 5 8",
            "一般风险准备",
            "未分配利润 70 60",
            "归属于母公司所有者权益合计 183 154",
            "少数股东权益 10 20",
            "所有者权益（或股东权益）合计 193 174",
        ]
        text = "\n".join(rows)
        self.assertEqual(ordinary_equity([text], "2026-09-30")["value"], "183")
        for before, after in (
            ("183 154", "183 153"),
            ("其中：优先股", "其中：优先股 1 1"),
            ("193 174", "193 173"),
            ("合并资产负债表", "母公司资产负债表"),
        ):
            self.assertIsNone(ordinary_equity([text.replace(before, after)], "2026-09-30"))

    def test_conflicting_currency_and_missing_first_cell(self):
        headings = "元、万元指人民币元、人民币万元\n（三）合并利润表\n单位：元\n项目 2026年1-9月 2025年1-9月\n其中：营业收入 10 9"
        for note in ("列报币种：美元", "本财务报表的列报货币为美元。"):
            self.assertEqual(filing_currency([headings], [note]), (False, None))
            result = bse_tables([headings], "2026-09-30", [note], {"version": "a"})
            self.assertIsNone(result["currency"])
        self.assertFalse(
            summary_rows("归属于上市公司股东的扣除非经常性损益后的净利润 - 123 - 96", 1, annual=True)
        )
        self.assertEqual(
            valuation({"daily": []}, {}, [], None)["items"][0]["reason"], "缺少已核实的 A 股收盘价和交易日"
        )

    def test_manual_peer_groups_retry_and_idempotence(self):
        with TemporaryDirectory(dir="/private/tmp") as temp:
            app = seed(Path(temp))
            self.addCleanup(app.close)
            app.source = StockSource(app.source.root, hosts=(HOST,))
            sid = "920234.BJ"
            path = app.source.root / "markets" / "BJ" / str(CUTOFF) / "sources.json"
            registry = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(registry, peer_downloads=[sid])))
            trade_day = "2026-11-26"
            moment = datetime(2026, 11, 26, 17, tzinfo=SHANGHAI)
            reject_pe = [True]
            url_log = []
            entered, release = Event(), Event()
            days = ["2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25", trade_day]
            bars = [dict(jsrq=d.replace("-", ""), jrkp=10, drzd=11, drzx=9, jrsp=10, cjl=100, cjje=1000) for d in days]
            body = b"wolfBars(" + canonical(dict(status=0,data=bars)) + b");"
            with app.store.transaction() as c:
                obj = Originals(app.store.db).put(body)
                url = price_url(sid)
                receipt = Documents(c).put(dict(stock_id=sid,kind="prices",as_of=str(CUTOFF),
                    retrieved_at=moment.isoformat(),source_objects=[obj],evidence=dict(sha256=obj,source_url=url)))
                app.store.write(c,"report-input:"+digest([sid,str(CUTOFF),"bse-periodic",url]),
                                dict(files=[dict(url=url,object_id=obj)]))
                app.store.write(c,"download:"+sid,dict(stock=app.store.identity(c,sid),as_of=str(CUTOFF),
                                source_mode="market",receipts=dict(prices=receipt),materials=[]))

            def fetch(reader, provider, url, limit):
                url_log.append(url)
                if url.endswith("/field.html"):
                    entered.set()
                    if not release.wait(4):
                        raise AssertionError("missing test release")
                    return (
                        '<title>北地研究(920234)</title><p class="threecate">三级行业分类：制造 -- 电池 -- 测试</p>'.replace(
                            "测试</p>", "测试 （共3家）</p>"
                        )
                        + '<a targ="hy3_1">2026-09-30</a><table id="hy3_table_1"><tr><td>920234</td><td>北地研究</td></tr>'
                        "<tr><td>601232</td><td>明河</td></tr></table>"
                    ).encode()
                if url.endswith("/event.html"):
                    title = "北地研究(920234)" if "920234" in url else "明河(601232)"
                    return (
                        f"<title>{title}</title>"
                        + "<table><tr><td>2026-10-28</td><td>业绩披露 2026年三季报</td></tr></table>"
                    ).encode()
                q = parse_qs(urlsplit(url).query)
                key = q["index"][0]
                finance = q["source"] == ["finance"]
                if key == "pe_ttm" and reject_pe[0]:
                    raise invalid("本次 PE 响应缺失")
                rows = [
                    dict(code=c, name=n, market_id=m, rank=i, value=v)
                    for c, n, m, i, v in (
                        ("920234", "北地研究", "151", 1, "0" if key == "change_rate_5_days" else "10"),
                        ("601232", "明河", "17", 2, "8"),
                    )
                ]
                rank = dict(
                    index=dict(key=key, unit="" if key=="pe_ttm" else UNITS[key], standard="VALUATION_NEGATIVE_NORMAL"),
                    that=rows[0],
                    detail=rows,
                    industry=dict(name="测试", code="884000", market_id="49", total=2, median_value="9"),
                    version=dict(that=dict(name=trade_day, id="2026-09-30" if finance else "")),
                )
                return json.dumps(dict(status_code=0, data=dict(rank=rank))).encode()

            def settle():
                for _ in range(250):
                    if not app.peers.status(sid)["active"]:
                        return
                    time.sleep(0.02)
                self.fail("同行任务没有完成")

            with patch.object(StockSource, "read_browser_document", side_effect=fetch), patch(
                "pmi.market_data.stock_lookup.peer_download.clock",return_value=moment
            ):
                self.assertFalse(app.peers.status(sid)["active"])
                self.assertFalse(url_log)
                a = app.peers.start(sid, "first")
                self.assertTrue(entered.wait(2))
                self.assertEqual(app.peers.start(sid, "duplicate")["request_id"], a["request_id"])
                self.assertFalse(app.peers.status("601232.SH")["active"])
                release.set()
                settle()
                with app.store.db.read() as c:
                    view = read_peers(app.store, c, sid, str(CUTOFF))
                    self.assertEqual(
                        (view["headline_count"], len(view["members"]), len(view["metrics"])), (3, 2, 3)
                    )
                    self.assertEqual(read_peers(app.store, c, sid, "2026-10-20")["metrics"], [])
                before = list(url_log)
                reject_pe[0] = False
                app.peers.start(sid, "retry")
                settle()
                self.assertEqual(len(url_log) - len(before), 1)
                with app.store.db.read() as c:
                    view = read_peers(app.store, c, "601232.SH")
                    self.assertEqual(len(view["metrics"]), 6)
                    self.assertEqual(view["metrics"][0]["date"], trade_day)
                    self.assertEqual(len(read_peers(app.store,c,sid,str(CUTOFF))["metrics"]), 3)
                    self.assertIsNone(app.store.read(c,"f10-quote:"+app.store.read(c,"f10-industry:"+sid)+":"+trade_day))
                app.peers.start(sid, "retry")
                self.assertEqual(len(url_log) - len(before), 1)
                with app.store.db.read() as c:
                    ind = app.store.read(c, "f10-industry:" + sid)
                    previous = current_quote(c, ind)
                    finance = app.store.read(c, "f10-finance:" + ind)
                reject_pe[0] = True
                before = len(url_log)
                app.peers.start(sid, "refresh-with-one-failure")
                settle()
                self.assertIn("PE 响应缺失", app.peers.status(sid)["note"])
                self.assertFalse(any(u.endswith("/event.html") for u in url_log[before:]))
                with app.store.db.read() as c:
                    self.assertEqual(current_quote(c, ind), previous)
                    self.assertEqual(app.store.read(c, "f10-finance:" + ind), finance)
                reject_pe[0] = False
                before = len(url_log)
                app.peers.start(sid, "complete-refresh")
                settle()
                self.assertEqual(len(url_log) - before, 1)
                self.assertEqual(app.peers.status(sid)["note"], "")

    def test_last_close_and_source_time(self):
        when = datetime(2026, 11, 26, 14, 59, tzinfo=SHANGHAI)
        self.assertEqual(latest_closed("BJ", when), "2026-11-25")
        self.assertFalse(post_close(when.isoformat(), "2026-11-26", when.replace(hour=18)))
        self.assertEqual(latest_closed("SH", when.replace(day=28)), "2026-11-27")

    def test_replace_daily_quotes_and_replay_only_referenced_inputs(self):
        with TemporaryDirectory(dir="/private/tmp") as temp:
            app = seed(Path(temp))
            self.addCleanup(app.close)
            store = app.store
            pool = Originals(store.db)
            sid, industry = "920234.BJ", "isolated-quote"
            with store.transaction() as c:
                docs = Documents(c)
                checked_prices = pool.put(b"isolated closing prices")
                member = dict(industry=industry, path="合成/测试/同行", members=[sid], observed="2026-11-20")
                member["version"] = docs.put(member)
                store.write(c, "f10-members:" + industry, member)
                store.write(c, "f10-industry:" + sid, industry)

                def publish(date, amount, hour=16):
                    raw, refs, metrics = {}, {}, {}
                    for key in ("market_value", "change_rate_5_days", "pe_ttm"):
                        raw[key] = canonical([key, date, amount])
                        refs[key] = dict(object_id=sha256(raw[key]).hexdigest(), url="https://example.test/" + key,
                                         retrieved_at=f"{date}T{hour}:00:00+08:00")
                        metrics[key] = dict(median=amount, rows=[dict(id=sid, rank=1, value=amount)])
                    proof = dict(stock_id=sid, object_id=checked_prices, end=date)
                    publish_quote(store, c, member, metrics, refs, raw, proof)
                    return current_quote(c, industry)

                nov19 = publish("2026-11-19", "8")
                nov20 = publish("2026-11-20", "9")
                self.assertIsNone(store.read(c, "f10-quote:" + industry + ":2026-11-19"))
                self.assertFalse(c.execute("SELECT 1 FROM document WHERE id=?", (digest(nov19),)).fetchone())
                fixed = nov20["metrics"]["pe_ttm"]["version"]
                docs.put(dict(valuation_day="2026-11-20", source_metric=fixed))
                publish("2026-11-20", "10", 17)
                self.assertEqual(docs.get(fixed)["median"], "9")
                self.assertEqual(pool.get(nov20["sources"]["pe_ttm"]["object_id"]), canonical(["pe_ttm","2026-11-20","9"]))
                pinned = store.read(c, "f10-quote:" + industry + ":2026-11-20")
                self.assertEqual(pinned["membership"], member["version"])
                store.write(c, "f10-quote:" + industry + ":2026-11-20",
                            dict(pinned, comparable_parent_pe_ttm_period="2026-09-30"))
                publish("2026-11-26", "11")
                with self.assertRaises(StockError):
                    publish("2026-11-25", "23")
                self.assertEqual(c.execute("SELECT count(*) FROM stock_peer_quote_current").fetchone()[0], 1)
                current = read_peers(store, c, sid)
                past = read_peers(store, c, sid, "2026-11-20")
                self.assertEqual(current["metrics"][0]["date"], "2026-11-26")
                self.assertEqual(past["comparable_pe_period"], "2026-09-30")
                self.assertEqual(past["metrics"][2]["median"], "9")
