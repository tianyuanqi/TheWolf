"""单只查询追加或更正后，观察池应读取同一组日值，原快照可独立重放。"""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from etf_flow_fixture import configuration, stored_sample, END, AT
from pmi.market_data.etf_flow import shared, view
from pmi.market_data.etf_flow.model import FlowError, Input, canonical, digest
from pmi.market_data.etf_flow.repository import Repository
from pmi.market_data.etf_flow.sources import SHARES_QUERY, parse, request_for
from pmi.market_data.etf_query.download import append_facts, save_batch
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.storage.etf_store import Store
from sqlite_fixture import initialize
from test_etf_query_view import FUND, fact


def published_shares(store, member, inputs):
    """合成旧池的上交所份额原件，确保能通过单只查询的主机、代码、单位和日期核验。"""
    result = []
    for i, row in enumerate(inputs, start=2000 - len(inputs)):
        request = request_for(member, "shares", row.date, row.date)
        raw = canonical(dict(sqlId=SHARES_QUERY, result=[
            dict(SEC_CODE=member.code, STAT_DATE=row.date, TOT_VOL=str(Decimal(i) / 100))]))
        parsed = parse(member, request, raw, store.put(raw), AT)
        data = deepcopy(row.raw)
        data["fields"]["shares"] = parsed.rows[0].raw["fields"]["shares"]
        result.append(Input.parse(data))
    return tuple(result)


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
        stock, repo, snapshot, dates, today = self.published_pool("multiple")
        with stock.transaction() as c:
            state.write(c, "etf", "pool-metadata", snapshot, immutable=True)
            c.execute("DELETE FROM current_row WHERE domain_id='etf'")
            c.execute("DELETE FROM current_publication WHERE domain_id='etf'")
            append_facts(c, FUND["id"], [
                fact("profile", today, {"tracking_index": "虚构指数甲"}),
                fact("daily", END, {"benchmark": 110, "close": 2}),
                fact("daily", END, {"shares": -1, "nav": "0"}),
                fact("daily", "2015-12-31", {"nav": "1.20"}),  # 核准日历之前的旧值。
            ], today)
            self.assertIsNone(shared.version(c, None, today))
            append_facts(c, FUND["id"], [fact("daily", on, dict(shares=100, close=2, nav=2, events_verified=True))
                                          for on in dates[-4:-1]], today)
            version = shared.version(c, None, today)
        self.assertEqual(version["source_coverage"], dict(start=dates[-4], end=dates[-2]))
        self.assertIsNone(repo.store.current_id())
        loaded = repo.load(snapshot)
        self.assertEqual(len(loaded.config.pools[-1].members), 5)
        self.assertEqual({a.member_id for a in loaded.admissions},
                         {member.id for member in loaded.config.pools[-1].members})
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

    def test_sz_clear_bounds_use_nav_date_and_valid_close_only(self):
        from pmi.market_data.etf_query.pcf import FILES

        sid, nav_day, published = "159001.SZ", "2026-11-03", "2026-11-04"
        pcf = dict(fact("pcf", published, {"nav_date": nav_day, "nav": "1.25"}),
                   source=FILES + "/files/text/etf/ETF15900120261104.txt")
        with TemporaryDirectory() as name:
            stock = StockRepository(initialize(Path(name).resolve()))
            with stock.transaction() as c:
                stock.ensure_domain(c)
                append_facts(c, sid, [pcf], published)
                self.assertIsNone(shared._daily_date(c, sid, None, nav_day))
                self.assertEqual(shared._daily_date(c, sid, None, published), nav_day)
                self.assertIsNone(shared._daily_date(c, sid, published, published))
                self.assertIsNone(shared._daily_date(c, sid, None, published, listed=published))
                daily = dict(fact("daily", published, {"close": "1.30"}), source="https://www.szse.cn/test")
                append_facts(c, sid, [daily], published)
                self.assertEqual(shared._daily_date(c, sid, published, published), published)
                self.assertEqual(shared._daily_date(c, sid, None, published, latest=True), published)
                self.assertEqual(shared._daily_date(c, sid, None, published), nav_day)

    def published_pool(self, name="single", *, exchange_shares=False, split=False):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        stock = StockRepository(initialize(root))
        store = Store(root)
        store.initialize()
        repo = Repository(store)
        raw = configuration(name)
        for pool in raw["pool_versions"]:
            for member in pool["members"]:
                if member["id"] == "lab-fund-a":
                    member["code"] = FUND["code"]
        with store.writer(), patch('etf_flow_fixture.configuration', return_value=raw):
            config, inputs, evidence, dates = stored_sample(store, name)
            if exchange_shares:
                inputs = published_shares(store, config.pools[-1].members[0], inputs)
            if split:
                from pmi.market_data.etf_flow.evidence import Evidence
                proof = deepcopy(evidence.raw)
                source_id = store.put(canonical(dict(test="split", member=proof["adjustments"][0]["member_id"],
                                                     date=END, factor="2", tail="1")))
                proof["sources"].append(dict(proof["sources"][0], object_id=source_id, locator="合成折算倍率及尾差"))
                proof["adjustments"].append(dict(proof["adjustments"][0], kind="adjustment",
                    start=END, end=END, factor="2", tail="1", source_ids=[source_id], confirmation="合成折算确认"))
                evidence = Evidence.parse(proof, {m.id for m in config.pools[-1].members})
            snapshot = repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                                    operation_key=digest('test'), expected=None)
        today = AT[:10]
        with stock.transaction() as c:
            stock.ensure_domain(c)
            stock.write(c, 'etf-catalog', dict(as_of=today, funds=[dict(FUND, listed_on=dates[0])]))
        return stock, repo, snapshot, dates, today

    def switched_view(self, stock, repo, snapshot, dates, today):
        published = dict(publication_id=snapshot, source_coverage=dict(start=dates[0], end=END))
        with stock.db.read() as c:
            revision = shared.version(c, published, today)["daily_revision"]
        current = shared.load(repo, stock, snapshot, revision, AT, None)
        return view.build(repo, snapshot, mode="current", period=20, end=None, group=None,
                          server_day=today, shared=current)

    def test_switched_member_never_borrows_or_overwrites_shares_from_the_published_pool(self):
        from pmi.market_data.etf_query import legacy
        from pmi.market_data.etf_query.daily import sh_share

        pool = self.published_pool(exchange_shares=True)
        stock, repo, snapshot, dates, today = pool
        sid = FUND["id"]
        with stock.transaction() as c:
            old = [r for r in legacy.facts(c, sid) if "shares" in r["data"]]
            self.assertEqual([Decimal(r["data"]["shares"]) for r in old[-2:]], [199800, 199900])
            append_facts(c, sid, [fact("daily", on, {"nav": "2"}) for on in dates], today)
        only_nav = self.switched_view(*pool)
        member = only_nav["members"][0]
        self.assertEqual([s["field"] for s in member["daily_sources"]], ["nav"])
        self.assertIsNone(member["metrics"]["shares"])
        self.assertIsNone(member["metrics"]["amount"])
        self.assertIsNone(only_nav["summary"]["amount_5"])
        self.assertEqual(only_nav["summary"]["evaluation"]["valid_count"], 0)

        # 原发布的取得日晚一天。它也不能覆盖单只表已核实的下降方向。
        with stock.transaction() as c:
            for on, value in zip(dates[-2:], ("19.98", "19.97")):
                raw = canonical(dict(sqlId=SHARES_QUERY, result=[
                    dict(SEC_CODE=FUND["code"], STAT_DATE=on, TOT_VOL=value)]))
                batch = sh_share(lambda url: raw, FUND["code"], on, END)
                save_batch(stock, c, sid, batch, batch, END + "T19:00:00+08:00")
        current = self.switched_view(*pool)
        member = current["members"][0]
        self.assertEqual([Decimal(member["metrics"][k]) for k in ("shares", "delta", "amount")],
                         [199700, -100, -200])
        self.assertEqual({s["field"]: s["public_day"] for s in member["daily_sources"]},
                         {"shares": END, "nav": END})
        self.assertIsNone(current["summary"]["amount_5"])
        replay = view.build(repo, snapshot, mode="current", period=20, end=None, group=None, server_day=today)
        self.assertEqual(Decimal(replay["members"][0]["metrics"]["amount"]), 100)

    def test_switched_shares_use_confirmed_split_and_tail_but_reject_conflict(self):
        pool = self.published_pool(exchange_shares=True, split=True)
        stock, _, _, dates, today = pool
        with stock.transaction() as c:
            append_facts(c, FUND["id"], [fact("daily", on, dict(shares=value, nav=2), public=today)
                                        for on, value in zip(dates[-2:], (100, 205))], today)
        metrics = self.switched_view(*pool)["members"][0]["metrics"]
        self.assertEqual((metrics["comparable_previous"], metrics["delta"], metrics["amount"]), ("201", "4", "8"))
        with stock.transaction() as c:
            append_facts(c, FUND["id"], [fact("event", END, {"type": "split", "factor": "3"}, public=today)], today)
        conflict = self.switched_view(*pool)["members"][0]["metrics"]
        self.assertIsNone(conflict["amount"])
        self.assertEqual(conflict["reason"], "adjustment_unverified")

    def test_removed_member_uses_published_identity_regardless_of_favorites(self):
        pool = self.published_pool("multiple")
        stock, _, _, dates, today = pool
        sid = FUND["id"]
        with stock.transaction() as c:
            append_facts(c, sid, [fact("daily", on, dict(shares=100+i, nav=2))
                                  for i, on in enumerate(dates[-2:])], today)
        before = self.switched_view(*pool)
        stock.set_favorite(sid, True, str(uuid4()))
        with stock.transaction() as c:
            stock.write(c, "etf-catalog", dict(as_of=today, funds=[dict(
                FUND, id=FUND["code"] + ".SZ", market="SZ", listed_on=today)]))
        favorite = self.switched_view(*pool)
        stock.set_favorite(sid, False, str(uuid4()))
        removed = self.switched_view(*pool)
        self.assertEqual(len(removed["members"]), 5)
        self.assertEqual(removed["input_version"], favorite["input_version"])
        self.assertNotEqual(removed["input_version"], before["input_version"])
        for result in (favorite, removed):
            self.assertEqual([m["metrics"] for m in result["members"]], [m["metrics"] for m in before["members"]])
            self.assertEqual(result["members"][0]["metrics"]["amount"], "2")

    def test_removed_member_keeps_published_listing_after_clear(self):
        from pmi.market_data.etf_flow.calendar import preceding_window
        from pmi.market_data.storage import state

        stock, repo, snapshot, dates, today = self.published_pool()
        before, listed = preceding_window(dates[0], 2)
        with stock.transaction() as c:
            state.write(c, "etf", "pool-metadata", snapshot, immutable=True)
            c.execute("DELETE FROM current_row WHERE domain_id='etf'")
            c.execute("DELETE FROM current_publication WHERE domain_id='etf'")
            stock.write(c, "etf-catalog", dict(as_of=today, funds=[]))
            append_facts(c, FUND["id"], [fact("daily", before, {"nav": "1.12"})], today)
            self.assertIsNone(shared.version(c, None, today))
            append_facts(c, FUND["id"], [fact("daily", listed, {"nav": "1.15"})], today)
            version = shared.version(c, None, today)
        self.assertEqual(version["source_coverage"], {"start": listed, "end": listed})
        current = shared.load(repo, stock, snapshot, version["daily_revision"], AT, None)
        self.assertEqual(current[0].calculator.metrics("lab-fund-a", listed)["nav"], "1.15")

    def test_only_visible_daily_values_replace_a_published_member(self):
        """档案和公告先到、场内行情中断时仍读原发布。日值接入后不混用旧字段。"""
        stock, repo, snapshot, dates, today = self.published_pool()
        published = dict(publication_id=snapshot, source_coverage=dict(start=dates[0], end=END))

        def render():
            with stock.db.read() as c:
                version = shared.version(c, published, today)
            revision = version.get("daily_revision")
            current = shared.load(repo, stock, snapshot, revision, AT, None) if revision else None
            return view.build(repo, snapshot, mode="current", period=20, end=None, group=None,
                              server_day=today, shared=current)

        before = render()
        self.assertEqual(before["summary"]["evaluation"]["valid_count"], 1)
        with stock.transaction() as c:
            append_facts(c, FUND["id"], [
                fact("profile", today, {"tracking_index": "合成指数"}),
                fact("notice", END, {"title": "合成公告"}, public=today),
                fact("daily", END, {"benchmark": 110}),
                fact("daily", "2023-01-03", {"nav": 1}),
                fact("daily", "2026-11-01", {"nav": 1}),  # 周日不进入交易日序列。
            ], today)
            append_facts(c, FUND["id"], [fact("daily", END, {"shares": 200}, public="2026-11-06")], "2026-11-06")
        actual = render()
        self.assertEqual(actual["summary"], before["summary"])
        self.assertEqual(actual["members"][0]["metrics"], before["members"][0]["metrics"])
        with stock.transaction() as c:
            append_facts(c, FUND["id"], [fact("daily", END, {"shares": 100})], today)
        metrics = render()["members"][0]["metrics"]
        self.assertEqual(metrics["shares"], "100")
        self.assertIsNone(metrics["nav"])
        self.assertIsNone(metrics["close"])

    def test_pre_listing_nav_keeps_published_member_until_listing_day(self):
        stock, repo, snapshot, dates, today = self.published_pool()
        listed = dates[3]
        published = dict(publication_id=snapshot, source_coverage=dict(start=dates[0], end=END))
        with stock.transaction() as c:
            stock.write(c, "etf-catalog", dict(as_of=today, funds=[
                dict(FUND, established=dates[0], listed_on=listed)]))
            append_facts(c, FUND["id"], [fact("daily", dates[1], {"nav": "1.12"}, public=today)], today)
            self.assertEqual(shared.version(c, published, today), published)
            append_facts(c, FUND["id"], [fact("daily", listed, {"nav": "1.15"}, public=today)], today)
            revision = shared.version(c, published, today)["daily_revision"]
        current = shared.load(repo, stock, snapshot, revision, AT, listed)
        for on, expected in ((dates[1], None), (listed, "1.15")):
            result = view.build(repo, snapshot, mode="current", period=20, end=on, group=None,
                                server_day=today, shared=current)
            self.assertEqual(result["members"][0]["metrics"]["nav"], expected)

    def test_cleared_pool_uses_visible_profile_listing_for_both_bounds(self):
        from pmi.market_data.storage import state

        stock, repo, snapshot, dates, today = self.published_pool()
        listed = dates[3]
        with stock.transaction() as c:
            state.write(c, "etf", "pool-metadata", snapshot, immutable=True)
            c.execute("DELETE FROM current_row WHERE domain_id='etf'")
            c.execute("DELETE FROM current_publication WHERE domain_id='etf'")
            stock.write(c, "etf-catalog", dict(as_of=dates[0], funds=[dict(FUND, listed_on=dates[0])]))
            append_facts(c, FUND["id"], [fact("profile", listed, {"listed": listed}),
                                         fact("daily", dates[1], {"nav": "1.12"})], today)
            self.assertIsNone(shared.version(c, None, today))
            append_facts(c, FUND["id"], [fact("profile", today, {"listed": END}, public="2026-11-06")],
                         "2026-11-06")
            append_facts(c, FUND["id"], [fact("daily", listed, {"shares": 100})], today)
            version = shared.version(c, None, today)
        self.assertEqual(version["source_coverage"], dict(start=listed, end=listed))
        current = shared.load(repo, stock, snapshot, version["daily_revision"], AT, None)
        result = view.build(repo, snapshot, mode="current", period=20, end=None, group=None,
                            server_day=today, shared=current)
        self.assertEqual(result["members"][0]["metrics"]["shares"], "100")

    def test_revision_and_coverage(self):
        stock, repo, snapshot, dates, today = self.published_pool()
        with stock.transaction() as c:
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
