"""官方净值的基金身份、按字段回执、断点补齐与版本，只用合成响应及隔离库。"""
from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from urllib.parse import parse_qs, urlsplit

from sqlite_fixture import initialize
from pmi.market_data.etf_query import daily, manager
from pmi.market_data.etf_query.download import append_facts, daily_changes, read_facts, save_batch
from pmi.market_data.etf_query.history import SEGMENTS, checkpoints, trading_dates
from pmi.market_data.etf_query.nav_coverage import coverage
from pmi.market_data.stock_lookup.repository import StockRepository

FUND = dict(id="510300.SH", code="510300", manager="华泰柏瑞基金管理有限公司")
SOUTHERN = dict(id="510500.SH", code="510500", manager="南方基金管理股份有限公司")
START, END = "2026-09-01", "2026-09-30"
STAMP = "2026-12-07T16:00:00+08:00"


class ManagerNavTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = StockRepository(initialize(Path(tmp.name).resolve()))
        with self.store.transaction() as c:
            self.store.ensure_domain(c)

    def sync(self, get, fund=FUND, start=START, end=END, observed=STAMP):
        sid = fund["id"]
        with self.store.db.read() as c:
            old = read_facts(self.store, c, sid)
        versions = {}
        daily_changes(versions, old)
        added, notes = 0, []
        job = dict(start=start, end=end, clicked=observed)
        for batch, note in daily.sync(self.store, fund, job, old, Event(), get, start, start, {"nav"}):
            if note:
                notes.append(note)
            records = daily_changes(versions, batch, observed[:10])
            if records or getattr(batch, "checkpoint", None) or getattr(batch, "mapping", None):
                with self.store.transaction() as c:
                    count, _ = save_batch(self.store, c, sid, batch, records, observed)
                    added += count
        return added, notes

    def states(self, fund=FUND, start=START, end=END):
        with self.store.db.read() as c:
            return {item.kind: item for item in coverage(fund, checkpoints(c, fund["id"]),
                    read_facts(self.store, c, fund["id"]), start, end)}

    @staticmethod
    def huatai(days, partial="", wrong_code=False):
        def get(url):
            query = parse_qs(urlsplit(url).query)
            rows = [dict(fundcode="999999" if wrong_code else query["fundcode"][0], date=d, netvalue="2.1234",
                         totalnetvalue=None if d == partial else "1.1380") for d in days
                    if query["from"][0] <= d <= query["to"][0]]
            return json.dumps(dict(currentPage=1, totalPage=int(bool(rows)), totalCount=len(rows), isHb=False,
                                   dataList=rows)).encode()
        return get

    def test_interior_missing_on_first_response_is_retried_then_old_month_is_skipped(self):
        days = list(trading_dates(START, END))
        hole = days.pop(3)
        added, _ = self.sync(self.huatai(days, partial=days[0]))
        self.assertEqual(added, len(days))
        partial = self.states()
        self.assertEqual(partial["nav"].reasons["history_incomplete"], (hole,))
        self.assertEqual(partial["cumulative_nav"].reasons["history_incomplete"], (days[0], hole))
        added, _ = self.sync(self.huatai([*days, hole]))
        self.assertEqual(added, 2)
        self.assertEqual(self.states()["nav"].reasons, {"covered": ()})
        self.assertEqual(self.sync(lambda *_: self.fail("完整旧月不应请求"))[0], 0)
        for kind in ("dividend", "split", "pcf"):
            self.assertEqual(self.states()[kind].reasons, {"source_not_connected": ()})

    def test_recovers_only_the_missing_field_from_its_bound_original_before_network(self):
        from pmi.market_data.etf_query.official import Batch, fact
        source = manager.BY_COMPANY[FUND["manager"]]
        url, _ = source.request(FUND["code"], FUND["code"], START, START, 1)
        raw = self.huatai([START])(url)
        row = fact("manager_nav", START, START, url, {"nav":"2.1234"})
        with self.store.transaction() as c:
            save_batch(self.store, c, FUND["id"], Batch([row], raw), [row], START)
        added, _ = self.sync(lambda _: self.fail("可从原页补提"), start=START, end=START)
        self.assertEqual(added, 1)
        with self.store.db.read() as c:
            facts = read_facts(self.store, c, FUND["id"])
            self.assertEqual([r["data"] for r in facts], [{"nav":"2.1234"}, {"cumulative_nav":"1.1380"}])
            self.assertEqual(facts[-1]["public"], STAMP[:10])

    def test_invalid_unit_nav_preserves_cumulative_and_the_other_day(self):
        days = ["2026-09-01", "2026-09-02"]
        def read(url):
            doc = json.loads(self.huatai(days)(url))
            doc["dataList"][0]["netvalue"] = "8%"
            return json.dumps(doc).encode()
        batch, _ = next(manager.nav_pages(read, "huatai_pb", FUND["code"], *days, STAMP[:10]))
        self.assertEqual(batch[0]["data"], {"cumulative_nav":"1.1380"})
        self.assertEqual(batch[1]["data"]["nav"], "2.1234")
        self.assertEqual((batch.issues[0]["first"], batch.issues[0]["stage"]), (days[0], "parse"))

    def test_current_tail_missing_request_failure_and_recovery_are_distinct(self):
        first, end = "2026-12-01", "2026-12-07"
        days = list(trading_dates(first, end))[:-1]
        def states():
            return self.states(start=first, end=end)["nav"]
        self.sync(self.huatai(days), start=first, end=end)
        self.assertEqual(states().reasons, {"not_published": (end,)})
        self.sync(self.huatai([end], wrong_code=True), start=first, end=end)
        self.assertIn("request_failed", states().reasons)
        self.assertNotIn("not_published", states().reasons)
        self.assertEqual(states().dates, tuple(days))
        self.assertEqual(self.sync(self.huatai([*days, end]), start=first, end=end)[0], 1)
        self.assertEqual(states().reasons, {"covered": ()})
        self.assertEqual(self.sync(self.huatai([*days, end]), start=first, end=end)[0], 0)

    def test_unknown_company_unmapped_share_and_product_page_failure(self):
        def never(*args):
            self.fail("未登记的来源或份额不发请求")
        for fund, state in ((dict(FUND, manager="合成公司"), "source_not_connected"),
                            (dict(FUND, fund_type="交易型货币基金"), "source_not_connected")):
            self.sync(never, fund)
            self.assertIn(state, self.states(fund)["nav"].reasons)
        fund = dict(FUND, manager="嘉实基金管理有限公司")
        self.sync(lambda _: b'<h2 id="product_title">888888</h2>', fund)
        self.assertIn("mapping_missing", self.states(fund)["nav"].reasons)
        def unavailable(_):
            raise OSError("合成断线")
        self.sync(unavailable, fund)
        self.assertIn("request_failed", self.states(fund)["nav"].reasons)
        self.sync(lambda _: b"<html>Service unavailable</html>", fund)
        self.assertIn("request_failed", self.states(fund)["nav"].reasons)

    def test_company_alias_and_direct_code_serve_independent_shares(self):
        for code, name in (("510301", "华泰柏瑞"), ("510302", " 华泰柏瑞 基金 ")):
            fund = dict(FUND, id=code+".SH", code=code, manager=name)
            self.assertEqual(self.sync(self.huatai([START]), fund, START, START)[0], 1)
            self.assertEqual(self.states(fund, START, START)["nav"].dates, (START,))
        self.assertIsNone(manager.for_company("华泰证券（上海）资产管理有限公司"))

    def test_product_binding_survives_new_jobs_and_rebinds_on_id_mismatch(self):
        fund = dict(FUND, id="510307.SH", code="510307", manager="嘉实基金")
        product = "31"
        lookups = []
        def get(url, *, form=None):
            if form is None:
                lookups.append(url)
                return f'<h2 id="product_title">合成基金（{fund["code"]}）</h2><input id="product_id" value="{product}">'.encode()
            row = dict(nav_date=form["start_date"], product_id=product, relate_price="1", cumulative_net="2")
            return json.dumps(dict(error_no=0, results=[dict(totalRows=1, numPerPage=20, totalPages=1,
                                   currentPage=1, data=[row])])).encode()
        for on in ("2026-09-01", "2026-10-09"):
            self.assertEqual(self.sync(get, fund, on, on)[0], 1)
        self.assertEqual(len(lookups), 1)
        product = "32"
        self.assertEqual(self.sync(get, fund, "2026-11-02", "2026-11-02")[0], 1)
        self.assertEqual(lookups, [manager.product_page(fund["code"])] * 2)

    def test_old_receipt_with_only_unit_nav_repairs_the_other_field(self):
        fund = dict(FUND, manager="嘉实基金管理有限公司")
        source = manager.BY_COMPANY[fund["manager"]]
        on, product = START, "371"
        url, _ = source.request(fund["code"], product, on, on, 1)
        with self.store.transaction() as c:
            row = dict(kind="manager_nav", date=on, public=on, source=url, data={"nav":"2"})
            append_facts(c, fund["id"], [row], on)
            c.execute(SEGMENTS)
            c.execute("INSERT INTO etf_query_segment VALUES(?,?,?,?,?,?)",
                      (fund["id"], source.key, on, on, STAMP, json.dumps({"nav":[on]})))
        self.assertEqual(self.states(fund, on, on)["cumulative_nav"].reasons, {"history_incomplete": (on,)})
        def get(address, *, form=None):
            if form is None:
                return b'<h2 id="product_title">510300</h2><input id="product_id" value="371">'
            self.assertEqual(address, url)
            row = dict(product_id=product, nav_date=on, relate_price="2", cumulative_net="1.25")
            return json.dumps(dict(error_no=0, results=[dict(totalRows=1, numPerPage=20, totalPages=1,
                                   currentPage=1, data=[row])])).encode()
        self.assertEqual(self.sync(get, fund, on, on), (1, []))
        self.assertEqual(self.states(fund, on, on)["cumulative_nav"].reasons, {"covered": ()})

    def test_southern_binds_request_and_checks_period_end_instead_of_lifetime_total(self):
        source = manager.BY_COMPANY[SOUTHERN["manager"]]
        days = list(trading_dates(START, END))
        def get(url, *, form):
            self.assertEqual((form["fundCode"], form["startDate"], form["endDate"]), ("510500","20260901","20260930"))
            self.assertTrue(source.matches(url, SOUTHERN["id"]))
            self.assertFalse(source.matches(url, FUND["id"]))
            rows = [dict(fdate_ex=d, fdate=d.replace("-", ""), fundCode=None,
                         fundNav="6.1000", ljfundNav="2.0000") for d in days]
            info = dict(pageNum=1, pageSize=31, size=len(rows), total=3400, isLastPage=True,
                        hasNextPage=False, list=rows)
            return json.dumps(dict(code="ETS-5BP00000", data={"jjjzList":info})).encode()
        self.assertEqual(self.sync(get, SOUTHERN)[0], len(days))
        self.assertEqual(self.states(SOUTHERN)["cumulative_nav"].reasons, {"covered": ()})
        source_url, form = source.request("510500","510500",START,END,1)
        with self.assertRaises(ValueError):
            manager.read_request(None, source, SOUTHERN["id"], source_url, dict(form, fundCode="999999"))

    def test_newly_registered_southern_fund_recovers_a_missing_mapping_receipt(self):
        from pmi.market_data.etf_query.history import save_checkpoint
        fund = dict(SOUTHERN, code="512100", id="512100.SH")
        source = manager.SOURCES["southern"]
        days = list(trading_dates(START, END))
        with self.store.transaction() as c:
            missing = {"mapping_missing:" + field: [START, END] for field in manager.NAV_FIELDS}
            save_checkpoint(c, fund["id"], (source.key, START, END, {}, missing), STAMP)
        self.assertEqual(self.states(fund)["nav"].reasons, {"not_checked": (START, END)})
        def get(url, *, form):
            self.assertEqual(form["fundCode"], fund["code"])
            self.assertTrue(source.matches(url, fund["id"]))
            self.assertFalse(source.matches(url, SOUTHERN["id"]))
            rows = [dict(fdate_ex=d, fdate=d.replace("-", ""), fundNav="2.1234", ljfundNav="1.1") for d in days]
            info = dict(pageNum=1, pageSize=31, size=len(rows), total=2000, isLastPage=True,
                        hasNextPage=False, list=rows)
            return json.dumps(dict(code="ETS-5BP00000", data={"jjjzList":info})).encode()
        self.assertEqual(self.sync(get, fund), (len(days), []))
        self.assertEqual(self.states(fund)["nav"].reasons, {"covered": ()})
        self.assertEqual(self.sync(lambda *a, **k: self.fail("完整旧月不应请求"), fund)[0], 0)

    def test_no_half_month_on_page_failure_and_total_changes(self):
        code = "159919"
        first, last = "2026-10-01", "2026-10-31"
        def get(url, *, form):
            page = form["curtpage"]
            count = 22 if page == 1 else 21
            dates = [date.fromisoformat(first) + timedelta(days=i) for i in range((page-1)*20, min(page*20,count))]
            rows = [dict(product_id="371", nav_date=d.isoformat(), relate_price="1", cumulative_net="2") for d in dates]
            return json.dumps(dict(error_no=0, results=[dict(totalRows=count, numPerPage=20, totalPages=2,
                                   currentPage=page, data=rows)])).encode()
        with self.assertRaisesRegex(ValueError, "分页发生变化"):
            list(manager.nav_pages(get, "harvest", code, first, last, STAMP[:10], "371"))

    def test_huatai_uses_returned_page_count_when_the_server_limits_page_size(self):
        days = trading_dates(START, END)
        def get(url):
            page = int(parse_qs(urlsplit(url).query)["pages"][0].split("-")[0])
            group = days[(page-1)*10:page*10]
            rows = [dict(fundcode="510300", date=d, netvalue="2.01", totalnetvalue="1.13") for d in group]
            return json.dumps(dict(currentPage=page, totalPage=(len(days)+9)//10, totalCount=len(days),
                                   isHb=False, dataList=rows)).encode()
        self.assertEqual(self.sync(get), (len(days), []))
        self.assertEqual(self.states()["nav"].reasons, {"covered": ()})
