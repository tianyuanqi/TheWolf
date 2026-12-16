"""单只查询追加或更正后，观察池应读取同一组日值，原快照可独立重放。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from etf_flow_fixture import configuration, stored_sample, END, AT
from pmi.market_data.etf_flow import shared, view
from pmi.market_data.etf_flow.model import FlowError, digest
from pmi.market_data.etf_flow.repository import Repository
from pmi.market_data.etf_query.download import append_facts
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.storage.etf_store import Store
from sqlite_fixture import initialize
from test_etf_query_view import FUND, fact


class SharedTests(TestCase):
    def test_pool_reuses_only_confirmed_ordinary_dates_with_new_shares(self):
        """行情清空后，准入与普通日证据可以复用，旧行情及未核实日期不能借用。"""
        from pmi.market_data.storage import state
        from pmi.market_data.etf_query.history import save_checkpoint

        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            stock = StockRepository(initialize(root))
            store = Store(root)
            store.initialize()
            repo = Repository(store)
            raw = configuration()
            item = raw["pool_versions"][0]["members"][0]
            item["code"] = FUND["code"]
            item["basis"]["url"] = "https://www.chinaamc.com.cn/test-fixture/approved-report.pdf"
            raw["rule_versions"][0]["window"] = 60
            with store.writer(), patch("etf_flow_fixture.configuration", return_value=raw):
                config, inputs, evidence, dates = stored_sample(store)
                snapshot = repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                                        operation_key=digest("replay"), expected=None)
            today = AT[:10]
            with stock.transaction() as c:
                stock.ensure_domain(c)
                stock.write(c, "etf-catalog", dict(as_of=today, funds=[dict(FUND, listed_on=dates[0])]))
                state.write(c, "etf", "pool-metadata", snapshot, immutable=True)
                c.execute("DELETE FROM current_row WHERE domain_id='etf'")
                c.execute("DELETE FROM current_publication WHERE domain_id='etf'")
                days = [*dates[-80:], today]
                append_facts(c, FUND["id"], [fact("daily", d, dict(shares=100+i, nav=2))
                                             for i, d in enumerate(days)], today)

            def render():
                with stock.db.read() as c:
                    version = shared.version(c, None, today)
                current = shared.load(repo, stock, snapshot, version["daily_revision"], AT, None)
                return view.build(repo, snapshot, mode="current", period=20, end=None, group=None,
                                  server_day=today, shared=current)

            partial = render()
            self.assertEqual(partial["members"][0]["series"][-2]["metrics"]["amount"], "2")
            self.assertEqual(partial["members"][0]["reason"], "adjustment_unverified")
            with stock.transaction() as c:
                save_checkpoint(c, FUND["id"], ("notices", today, today, {"notice": []}, {}), AT)
            complete = render()
            self.assertNotEqual(complete["input_version"], partial["input_version"])
            self.assertEqual(complete["summary"]["evaluation"]["valid_count"], 1)
            self.assertEqual(complete["summary"]["amount_5"], "10")
            self.assertEqual(complete["summary"]["amount_20"], "40")
            self.assertEqual(complete["series"][-1]["cumulative"], "40")
            self.assertEqual(complete["members"][0]["metrics"]["shares"], "180")
            self.assertIsNone(store.current_id())
            # 已确认的普通区间不可掩盖后来发现的疑似拆分。
            with stock.transaction() as c:
                append_facts(c, FUND["id"], [fact("event", END, {"type": "split_plan"}, public=today)], today)
            blocked = render()
            self.assertEqual(blocked["members"][0]["reason"], "baseline_insufficient")
            self.assertIsNone(blocked["summary"]["amount_5"])

    def test_clear_keeps_admissions_and_only_new_daily_values_are_displayed(self):
        from pmi.market_data.storage import state
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        stock = StockRepository(initialize(root))
        store = Store(root)
        store.initialize()
        repo = Repository(store)
        raw = configuration("multiple")
        for pool in raw["pool_versions"]:
            for member in pool["members"]:
                if member["id"] == "lab-fund-a":
                    member["code"] = FUND["code"]
        with store.writer(), patch("etf_flow_fixture.configuration", return_value=raw):
            config, inputs, evidence, dates = stored_sample(store, "multiple")
            snapshot = repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                                    operation_key=digest("test"), expected=None)
        today = AT[:10]
        with stock.transaction() as c:
            stock.ensure_domain(c)
            stock.write(c, "etf-catalog", dict(as_of=today, funds=[dict(FUND, listed_on=dates[0])]))
            state.write(c, "etf", "pool-metadata", snapshot, immutable=True)
            c.execute("DELETE FROM current_row WHERE domain_id='etf'")
            c.execute("DELETE FROM current_publication WHERE domain_id='etf'")
            append_facts(c, FUND["id"], [fact("profile", today, {"tracking_index": "虚构指数甲"})], today)
            self.assertIsNone(shared.version(c, None, today))
            append_facts(c, FUND["id"], [fact("daily", on, dict(shares=100, close=2, nav=2, events_verified=True))
                                          for on in dates[-4:-1]], today)
            version = shared.version(c, None, today)
        self.assertEqual(version["source_coverage"], dict(start=dates[-4], end=dates[-2]))
        self.assertIsNone(store.current_id())
        self.assertEqual({a.member_id for a in repo.load(snapshot).admissions},
                         {member.id for member in config.pools[-1].members})
        current = shared.load(repo, stock, snapshot, version["daily_revision"], AT, None)
        self.assertFalse(current[0].inputs)
        actual = view.build(repo, snapshot, mode="current", period=20, end=None, group=None, server_day=today, shared=current)
        self.assertEqual(actual["end"], dates[-2])
        metrics = {m["id"]: m["metrics"] for m in actual["members"]}
        self.assertEqual(float(metrics["lab-fund-a"]["shares"]), 100)
        self.assertEqual(float(metrics["lab-fund-a"]["nav"]), 2)
        # 沪市日行情只认日 K，不能从普通份额记录或归档池取收盘价。
        self.assertTrue(all(m["close"] is None for m in metrics.values()))
        self.assertTrue(all(m["shares"] is None and m["nav"] is None for k, m in metrics.items() if k != "lab-fund-a"))


    def test_revision_and_coverage(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        stock = StockRepository(initialize(root))
        store = Store(root)
        store.initialize()
        repo = Repository(store)
        raw = configuration()
        raw['pool_versions'][0]['members'][0]['code'] = FUND['code']
        with store.writer(), patch('etf_flow_fixture.configuration', return_value=raw):
            config, inputs, evidence, dates = stored_sample(store)
            snapshot = repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                                    operation_key=digest('test'), expected=None)
        today = AT[:10]
        with stock.transaction() as c:
            stock.ensure_domain(c)
            stock.write(c, 'etf-catalog', dict(as_of=today, funds=[dict(FUND, listed_on=dates[0])]))
            append_facts(c, FUND['id'], [
                *[fact('daily', on, dict(shares=100, nav=2, close=2, events_verified=True)) for on in dates[-4:]],
                fact('daily', today, dict(shares=105, close=2, events_verified=True))], today)
        def revision():
            with stock.db.read() as c:
                return shared.selection(c, snapshot, today).revision
        def render(version):
            return view.build(repo, snapshot, mode='current', period=20, end=None, group=None, server_day=today,
                              shared=shared.load(repo, stock, snapshot, version, AT, None))
        first = revision()
        before = render(first)
        self.assertEqual(before['end'], today)
        self.assertIsNone(before['members'][0]['metrics']['amount'])
        with stock.transaction() as c:
            append_facts(c, FUND['id'], [fact('daily', today, dict(nav=3))], today)
        self.assertNotEqual(first, revision())
        with self.assertRaisesRegex(FlowError, 'etf_snapshot_changed'):
            render(first)
        current = render(revision())
        self.assertEqual(float(current['members'][0]['metrics']['amount']), 15)
        self.assertEqual(current['summary']['evaluation']['valid_count'], 1)
        self.assertEqual(repo.load(snapshot, verify=False).manifest['end'], END)
