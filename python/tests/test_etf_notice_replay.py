"""用合成原件和临时工作库验证公告月账复核，不调用交易所。"""
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from pmi.market_data.etf_query.download import append_facts, load_fact_rows
from pmi.market_data.etf_query.history import checkpoints, save_checkpoint, trading_dates
from pmi.market_data.etf_query.official import ANN, OfficialSources, _flow_coverage, stored_notice_entries
from pmi.market_data.etf_query.view import notice_coverage, project
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.storage.originals import Originals
from sqlite_fixture import initialize
from test_etf_query_view import FUND, JOB, fact

FIRST, LAST, TODAY = "2026-11-19", "2026-11-20", "2026-11-21"
STAMP = TODAY + "T08:30:00+08:00"
TITLE = "合成基金管理有限公司董事变更情况的公告"
LINK = "/disclosure/fund/announcement/example.pdf"
URL = "https://www.sse.com.cn" + LINK
SID = FUND["id"]


class ReplayTests(TestCase):
    def setUp(self):
        self.new_store()

    def new_store(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = StockRepository(initialize(Path(directory.name).resolve()))
        with self.store.transaction() as c:
            self.store.ensure_domain(c)
            self.store.write(c, "etf-catalog", dict(as_of=TODAY, funds=[dict(FUND, listed_on=FIRST)]))
            append_facts(c, SID, [fact("daily", d, dict(shares=100+i, nav=2, close=2))
                                  for i, d in enumerate((FIRST, LAST))], TODAY)

    def save_notice(self, title=TITLE, *, code=FUND["code"], raw_title=None, count=1, public=LAST,
                    as_of=LAST, with_document=True):
        item = dict(SECURITY_CODE=code, SSEDATE=public, TITLE=raw_title or title, URL=LINK)
        raw = json.dumps(dict(sqlId=ANN, pageHelp=dict(pageNo=1, pageSize=100, total=count),
                              result=[item])).encode()
        notice = dict(fact("notice", as_of, {"title": title}, public=LAST), source=URL)
        with self.store.transaction() as c:
            doc = Originals(self.store.db).put(raw) if with_document else None
            append_facts(c, SID, [notice], TODAY, doc)

    def load(self):
        with self.store.db.read() as c:
            read = load_fact_rows(self.store, c, SID, review_saved_indexes=True)
        return read()

    def row(self, urls, *, stamp=STAMP, pending=None, feed="notices", as_of=None, extra=()):
        segments = {(feed, FIRST): (LAST, stamp, {"notice": urls}, pending or {})}
        result = project(FUND, TODAY, self.load()+list(extra), JOB, today=date.fromisoformat(TODAY),
                         as_of=as_of, estimates=True, notice_segments=notice_coverage(segments))
        return result["rows"][-1]

    def test_complete_receipt_matches_public_date_and_original_without_proving_price(self):
        self.save_notice(as_of="2026-09-30")
        row = self.row([URL])
        self.assertEqual(row["conversion_status"], "verified")
        self.assertEqual(float(row["flow"]), 2)
        self.assertIsNone(row["price_change"])
        for urls in ([], [URL, URL], [URL+"x"], [URL, URL+"y"]):
            with self.subTest(urls=urls):
                self.assertEqual(self.row(urls)["conversion_status"], "estimated")

    def test_explicit_zero_only_for_a_complete_visible_notice_query(self):
        self.assertEqual(self.row([])["conversion_status"], "verified")
        for kw in (dict(pending={"request_failed": [LAST]}), dict(feed="reports"), dict(stamp="2026-11-22"),
                   dict(stamp=FIRST), dict(stamp="invalid"), dict(stamp=LAST, as_of=LAST)):
            with self.subTest(kw=kw):
                self.assertEqual(self.row([], **kw)["conversion_status"], "estimated")
        self.assertEqual(self.row(None)["conversion_status"], "estimated")
        self.assertEqual(self.row([URL])["conversion_status"], "estimated")
        self.assertEqual(notice_coverage({("notices", FIRST): (LAST, STAMP, {}, {})}), [])

    def test_wrong_identity_title_day_missing_original_or_page_stays_unverified(self):
        for index, kwargs in enumerate((dict(code="510000"), dict(raw_title="另一条公告"), dict(public=FIRST),
                                        dict(with_document=False), dict(count=2), dict(title="事项待澄清的公告"))):
            with self.subTest(kwargs=kwargs):
                # 各反例必须独立，不能因为另一行未匹配而碰巧通过。
                if index:
                    self.new_store()
                self.save_notice(**kwargs)
                self.assertEqual(self.row([URL])["conversion_status"], "estimated")

    def test_dividend_requires_same_document_and_ex_date(self):
        self.save_notice(title="合成基金收益分配公告")
        self.assertEqual(self.row([URL])["conversion_status"], "estimated")
        with self.store.transaction() as c:
            doc = Originals(self.store.db).put(b"synthetic dividend")
            event = dict(fact("event", LAST, {"type": "dividend"}), source=URL)
            append_facts(c, SID, [event], TODAY, doc)
        with patch("pmi.market_data.etf_query.share_review.read_event", return_value=[event]):
            self.assertEqual(self.row([URL])["conversion_status"], "verified")
        with self.store.transaction() as c:
            append_facts(c, SID, [dict(event, date=FIRST)], TODAY, doc)
        self.assertEqual(self.row([URL])["conversion_status"], "estimated")

    def test_plan_anomaly_and_partial_review_take_priority_over_ordinary_records(self):
        plan = fact("event", LAST, {"type": "split_plan"})
        unusual = fact("daily", LAST, dict(shares=200, nav=1))
        partial = fact("share_review", FIRST, dict(start=FIRST, end=LAST, basis="notices",
                                                   status="checked", page=1, pages=2), public=LAST)
        for item in (plan, unusual):
            row = self.row([], extra=[item])
            self.assertEqual(row["conversion_status"], "uncertain")
            self.assertIsNone(row["flow"])
        self.assertEqual(self.row([], extra=[partial])["conversion_status"], "estimated")

    def test_shenzhen_rows_require_the_listed_code(self):
        item = dict(secCode=["159001"], publishTime=LAST, title=TITLE,
                    attachPath="/disc/finalpage/2026-11-20/notice.pdf")
        raw = json.dumps(dict(pageNum=1, pageSize=100, announceCount=1, data=[item])).encode()
        self.assertEqual(stored_notice_entries("159001.SZ", raw)[0][:2], (LAST, TITLE))
        with self.assertRaises(ValueError):
            stored_notice_entries("159002.SZ", raw)

    def test_update_includes_prior_sixty_and_reports_only_affected_dates(self):
        sessions = trading_dates("2026-06-01", LAST)[-62:]
        rows = [dict(date=d, raw_change=1, conversion_status="verified", change_issue=None,
                     flow=2, nav=2, nav_currency="CNY") for d in sessions]
        # 更早一天只影响整段统计。基线首日必须能够单独定位。
        for r in rows[:2]:
            r["conversion_status"] = "estimated"
        for r in (rows[-3], rows[-1]):
            r.update(nav=None, flow=None)
        result = list(_flow_coverage(rows, sessions))
        self.assertIn("58/61 日", result[1][1])
        self.assertEqual([(i["kind"], i["first"], i["last"]) for batch, _ in result
                          for i in getattr(batch, "issues", ())], [
            ("share_review", sessions[1], sessions[1]),
            ("nav", sessions[-3], sessions[-3]),
            ("nav", LAST, LAST),
        ])

    def test_update_checks_saved_coverage_without_retrying_or_rewriting(self):
        self.save_notice()
        provider = OfficialSources()
        job = dict(start=FIRST, end=LAST, clicked=STAMP)

        def audit():
            with (patch.object(provider, "_collect", return_value=()),
                  patch("pmi.market_data.etf_query.benchmark.history", return_value=()),
                  patch("pmi.market_data.etf_query.official.StockSource.read_url", side_effect=AssertionError)):
                result = list(provider.collect(self.store, FUND, job, self.load(), Event()))
            return [i for batch, _ in result for i in getattr(batch, "issues", ()) if i["kind"] == "share_review"]

        gap, = audit()
        self.assertEqual((gap["first"], gap["last"], gap["stage"], gap["code"]),
                         (LAST, LAST, "coverage", "missing_input"))
        with self.store.transaction() as c:
            save_checkpoint(c, SID, ("notices", FIRST, LAST, {"notice": [URL]}, {}), STAMP)
        self.assertEqual(audit(), [])
        with self.store.db.read() as c:
            self.assertEqual(len(notice_coverage(checkpoints(c, SID))), 1)
            self.assertEqual(c.execute("SELECT count(*) FROM etf_query_fact").fetchone()[0], 3)
