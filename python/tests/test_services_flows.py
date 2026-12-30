"""自选观察池、同日成交比重、机构占比和错峰发布的合成回归。"""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from pmi.services import etf
from pmi.services.common import days
from pmi.store import facts, read, write
from pmi.store.originals import save_original

from test_services import A, B, CORE_POOL, ETF, Isolated


class FlowWorkbench(Isolated):
    def test_catalog_assets_use_latest_same_day_shares_and_nav_when_price_arrives_first(self):
        self.app.update_catalog("etf")
        with write(self.root) as db:
            ref = save_original(db, source="test.catalog", fetched_at=self.at, body=b"quotes")
            for sid, day, kind, value in (
                (ETF, A, "shares", facts.EtfDaily(total_shares=Decimal("1200"))),
                (ETF, A, "nav", facts.EtfDaily(unit_nav=Decimal("1.025"))),
                (ETF, B, "price", facts.EtfDaily(close=Decimal("1.051"))),
                (CORE_POOL[0], B, "price", facts.EtfDaily(close=Decimal("2"))),
                (CORE_POOL[1], A, "shares", facts.EtfDaily(total_shares=Decimal("500"))),
                (CORE_POOL[1], B, "nav", facts.EtfDaily(unit_nav=Decimal("2"))),
            ):
                facts.append(db, facts.FactKey("SH", day, sid[:6], kind), value, original=ref, published_at=day)
        self.calls.clear()
        items = {item.sid: item for item in self.app.search(kind="etf")}
        self.assertEqual(items[ETF].latest_assets_yuan, Decimal("1230"))
        for sid in CORE_POOL[:2]:
            self.assertTrue(items[sid].cached)
            self.assertIsNone(items[sid].latest_assets_yuan)
        self.assertFalse(items[CORE_POOL[2]].cached)
        self.assertFalse(self.calls)

    def test_daily_ratios_use_prior_twenty_and_full_market_only(self):
        pool = self.app.create_pool("自选", [ETF, CORE_POOL[0]])
        dates = days(date(2023, 11, 1), B)[-24:]
        with write(self.root) as db:
            ref = save_original(db, source="test.market", fetched_at=self.at, body=b"daily")
            for i, day in enumerate(dates):
                amount = 200 if day == A else 100
                for index, sid in enumerate(pool.members):
                    for kind, value in [
                        ("price", facts.EtfDaily(close=Decimal(2), amount_yuan=Decimal(amount))),
                        ("shares", facts.EtfDaily(total_shares=Decimal(100 + index * 100 + i))),
                        ("nav", facts.EtfDaily(unit_nav=Decimal(2))),
                    ]:
                        facts.append(db, facts.FactKey("SH", day, sid[:6], kind), value, original=ref, published_at=day)
                for market, total in (("SH", 300), ("SZ", 500), ("BJ", 200)):
                    if day == B and market == "BJ":
                        continue
                    facts.append(db, facts.FactKey(market, day), facts.MarketTurnover(amount_yuan=Decimal(total)),
                                 original=ref, published_at=day)
            index_ref = save_original(db, source="mairui.hsindex.history", fetched_at=self.at, body=b"index")
            facts.append(db, facts.FactKey("SH", B, "000001"), facts.IndexPrice(close=Decimal("3111.12")),
                         original=index_ref, published_at=B)
        self.app.set_home_pool(pool.pool_id)
        page = self.app.flows()
        self.assertEqual(page["as_of"], B)
        self.assertEqual(page["updated_at"], self.at.isoformat())
        self.assertEqual([m["sid"] for m in page["members"]], [ETF, CORE_POOL[0]])
        self.assertEqual(page["summary"]["total_assets_yuan"], 692)
        self.assertEqual(page["summary"]["streak"], 23)
        self.assertEqual(page["summary"]["pool_totals"][20], etf.Total(80, 20, 20))
        self.assertIsNone(page["daily"][-5].amt_ratio_20)
        last = page["daily"][-1]
        self.assertEqual((last.amount_yuan, last.market_yuan, last.share_of_market_pct, last.share_ratio_20),
                         (200, None, None, None))
        self.assertEqual(last.amt_ratio_20, Decimal(100) / 105)
        self.assertEqual(page["ref_indices"]["000001.SH"][0].close, Decimal("3111.12"))
        self.assertFalse(page["ref_indices"]["399001.SZ"])
        with patch.object(self.app, "window", return_value=(A, B)):
            clipped = self.app.flows()
        first, _ = clipped["daily"]
        self.assertEqual((first.date, first.amount_yuan, first.market_yuan, first.share_of_market_pct,
                          first.amt_ratio_20, first.share_ratio_20), (A, 400, 1000, 40, 2, 2))
        for member in clipped["members"]:
            row = member["rows"][0]
            self.assertEqual((row.date, row.amt_ratio_20, row.ma20_amount_yuan), (A, 2, 100))
        self.assertFalse(self.calls)

    def test_unchanged_members_stay_cached_and_incomplete_windows_never_fill_zeros(self):
        self.app.update_catalog("etf")
        self.app.update(ETF)
        pool = self.app.create_pool("大盘", [CORE_POOL[0], ETF, ETF])
        page = self.app.flows(pool.pool_id)
        cached, empty = page["members"]
        self.assertEqual((cached["sid"], cached["latest_assets_yuan"]), (ETF, 240000))
        self.assertEqual(cached["totals"][5], etf.Total(40000, 1, 5))
        self.assertEqual((empty["cached"], empty["rows"]), (False, []))
        self.assertEqual(page["summary"]["pool_totals"][5], etf.Total(None, 0, 5))
        day = page["daily"][-1]
        self.assertEqual((day.flow_yuan, day.valid_flow, day.total_count, day.complete_flow), (40000, 1, 2, False))
        self.app.update_pool(pool.pool_id, members=[ETF])
        self.assertEqual(self.app.preview_flows(pool.pool_id).total, 0)
        self.app.delete_pool(pool.pool_id)
        self.assertEqual(self.app.etf_detail(ETF)["rows"][-1].flow_yuan, 40000)
        with read(self.root) as db:
            self.assertGreater(db.execute("SELECT count(*) FROM etf_report_fact WHERE code=?", (ETF[:6],)).fetchone()[0], 0)

    def test_institutions_compare_matching_scope_then_average_ratios(self):
        pool = self.app.create_pool("报告", list(CORE_POOL[:3]))
        with write(self.root) as db:
            for i, sid in enumerate(pool.members[:2]):
                for period, pct, shares in [(date(2023, 6, 30), 50, 1000), (date(2023, 12, 31), 60 + 20*i, 1200 - 300*i)]:
                    ref = save_original(db, source="test.report", fetched_at=self.at, body=f"{period}-{sid}".encode())
                    for metric, value in (("institution", pct), ("institution_shares", shares)):
                        key = facts.FactKey("SH", period, sid[:6], "holders", "上市份额", metric)
                        facts.append(db, key, facts.EtfReport(value=Decimal(value)), original=ref, published_at=B)
        data = self.app.flows(pool.pool_id)
        self.assertIsNone(data["as_of"])
        self.assertEqual(data["updated_at"], self.at.isoformat())
        stats = data["summary"]["inst_summary"]
        self.assertEqual((stats.avg_pct, stats.min_pct, stats.max_pct, stats.inc_count, stats.dec_count,
                          stats.period_label, stats.loaded, stats.total), (70, 60, 80, 1, 1, "2023年报", 2, 3))
        first = data["members"][0]["institution"]
        self.assertEqual((first["pct_delta"], first["change_ratio_pct"]), (10, 20))
        self.assertIsNone(data["members"][-1]["institution"])
        self.assertFalse(self.calls)
