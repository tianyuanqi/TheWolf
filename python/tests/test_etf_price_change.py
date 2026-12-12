"""单只 ETF 场内涨跌幅。只使用合成公告、日 K 和隔离工作库。"""

from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pmi.market_data.etf_query.view import project
from test_etf_query_view import FUND, JOB, fact

THU, FRI, SAT, MON = "2026-08-27", "2026-08-28", "2026-08-29", "2026-08-31"


def review(first=THU, last=FRI, public=SAT, **fields):
    data = dict(basis="notices", start=first, end=last, status="checked", total=0,
                income_reviewed=True, page=1, pages=1)
    return fact("share_review", first, {**data, **fields}, public=public)


def quote(*facts, as_of=None):
    return project(FUND, THU, list(facts), JOB, today=date(2026, 9, 2), as_of=as_of,
                   estimates=True, dated_metrics=True)["latest_rows"]["quote"]


class PriceChangeTests(TestCase):
    def setUp(self):
        self.before = fact("daily", THU, {"close": "2.000"})
        self.after = fact("daily", FRI, {"close": "1.980"})

    def test_complete_notice_receipt_only_contributes_when_visible(self):
        records = [self.before, self.after, review()]
        self.assertIsNone(quote(*records, as_of=FRI)["price_change"])
        row = quote(*records, as_of=SAT)
        self.assertEqual(row["price_change"], -1)
        self.assertEqual(row["price_change_note"], "较前收盘")
        self.assertIsNone(row["nav"])
        self.assertIsNone(row["flow"])
        self.assertEqual(quote(self.before, fact("daily", FRI, {"close": 2}), review(total=2))["price_change"], 0)
        self.assertEqual(quote(*records, review(public=MON, status="failed"))["price_change"], -1)

    def test_incomplete_unknown_or_undated_events_cannot_prove_an_ordinary_day(self):
        for extra in ([], [review(pages=2)], [review(status="failed")], [review(status="unresolved")],
                      [review(total=1, income_reviewed=False)], [review(last=THU)],
                      [review(), fact("notice", THU, {"title": "合成基金分红公告"})],
                      [review(), fact("notice", THU, {"title": "合成证券投资基金实施份额拆分的公告"})]):
            with self.subTest(extra=extra):
                self.assertIsNone(quote(self.before, self.after, *extra)["price_change"])

    def test_reference_has_priority_on_special_days_even_without_adjacent_close(self):
        verified = fact("daily", FRI, {"events_verified": True, "verified_events": []})
        for action in ({"type": "dividend"}, {"type": "split", "factor": "2"}, {"type": "split_plan"}):
            event = fact("event", FRI, action, public=THU)
            with self.subTest(action=action):
                raw = quote(self.before, self.after, review(), event, verified)
                self.assertEqual(raw["close"], 1.98)
                self.assertIsNone(raw["price_change"])
                self.assertIsNone(quote(self.before, self.after, event, review(),
                                        fact("daily", FRI, {"price_reference": 0}))["price_change"])
                adjusted = quote(self.after, event, fact("daily", FRI, {"price_reference": "1.800"}))
                self.assertEqual(adjusted["price_change"], 10)
                self.assertIn("交易所参考价", adjusted["price_change_note"])
        self.assertEqual(quote(self.before, self.after, verified)["price_change"], -1)

    def test_only_adjacent_same_currency_closes_and_complete_weekend_coverage(self):
        monday = fact("daily", MON, {"close": "2.178"})
        complete = review(FRI, MON, MON)
        self.assertEqual(quote(self.after, monday, complete)["price_change"], 10)
        self.assertEqual(quote(self.after, monday, review(SAT, "2026-08-30", MON),
                               review(MON, MON, MON))["price_change"], 10)
        missing = quote(self.before, monday, complete)
        self.assertIsNone(missing["price_change"])
        self.assertEqual(missing["price_change_note"], "缺前一交易日收盘价")
        self.assertIsNone(quote(self.after, monday, review(MON, MON, MON))["price_change"])
        self.assertIsNone(quote(self.after, monday, complete, fact("daily", MON, {"trade_currency": "USD"}))["price_change"])
        self.assertIsNone(quote(self.after, monday, complete, fact("event", SAT, {"type": "dividend"}))["price_change"])
        self.assertIsNone(quote(self.after, monday, complete,
                                fact("daily", FRI, {"nav": 2, "shares": 100}),
                                fact("daily", MON, {"nav": 1, "shares": 200}))["price_change"])

    def test_corrected_ex_date_does_not_rewrite_the_old_observation(self):
        original = fact("event", FRI, {"type": "dividend"}, public=THU)
        revised = fact("event", MON, {"type": "dividend", "correction": True, "replaces_date": FRI}, public=MON)
        facts = [self.before, self.after, review(total=1), original, revised]
        self.assertIsNone(quote(*facts, as_of=SAT)["price_change"])
        self.assertEqual(quote(*facts, as_of=MON)["price_change"], -1)
        moved = quote(*facts, review(SAT, MON, MON), fact("daily", MON, {"close": "1.950"}))
        self.assertIsNone(moved["price_change"])
        self.assertEqual(moved["price_change_note"], "缺交易所参考价")

    def test_no_close_or_unverified_income_is_not_a_price_comparison(self):
        no_close = fact("daily", FRI, {"nav": "2.10"})
        detail = project(FUND, THU, [self.before, no_close, review()], JOB, today=date(2026, 9, 2))
        self.assertIsNone(detail["rows"][-1]["price_change"])
        self.assertEqual(detail["rows"][-1]["price_change_note"], "缺同日场内收盘价")
        self.assertIsNone(quote(self.before, self.after, review(income_reviewed=False))["price_change"])

    def test_saved_kline_and_complete_empty_index_reach_browser_without_new_download(self):
        from http_test_support import ReadClient
        from pmi.market_data.etf_query.daily import kline_url
        from pmi.market_data.etf_query.download import append_facts
        from pmi.market_data.etf_query.official import ANN, complete_notice_pages
        from pmi.market_data.etf_query.share_review import index_reviews
        from pmi.market_data.storage.originals import Originals
        from sqlite_fixture import initialize

        raw = json.dumps(dict(sqlId=ANN, pageHelp=dict(pageNo=1, pageCount=0, pageSize=100, total=0),
                              result=[])).encode()
        pages = complete_notice_pages(lambda _: raw, FUND["id"], THU, FRI)
        batch, = index_reviews(self.fail, FUND["id"], THU, FRI, SAT, pages)
        bars = [dict(fact("kline", on, dict(open="2", high="2.1", low="1.9", close=value, volume=100,
                                           amount=200, trade_currency="CNY")), source=kline_url(FUND["code"]))
                for on, value in ((THU, "2"), (FRI, "2.02"))]
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            initialize(root)
            client = ReadClient(root)
            service = client.config.market_data._stock_lookup
            try:
                store = service.store
                with store.transaction() as c:
                    store.ensure_domain(c)
                    store.write(c, "etf-catalog", dict(as_of=THU, complete=True, funds=[FUND]))
                    append_facts(c, FUND["id"], bars, FRI)
                    original = Originals(store.db).put(batch.raw, "application/json")
                    append_facts(c, FUND["id"], batch, SAT, original)

                def request(version, on):
                    path = f"/api/stocks/{FUND['id']}/etf-query?as_of={on}&days=20&nav_page=1"
                    response = client.request(path, headers={"accept": f"application/json;profile=etf-estimates-v{version}"})
                    self.assertEqual(response.status, 200, response.body[:250])
                    return response.json()

                legacy = request(2, SAT)
                self.assertEqual(legacy["latest_rows"]["quote"]["price_change"], 1)
                self.assertNotIn("price_change_note", legacy["rows"][-1])
                self.assertNotIn("price_change_note", legacy["latest_rows"]["quote"])
                current = request(3, SAT)
                self.assertEqual(current["latest_rows"]["quote"]["price_change_note"], "较前收盘")
                self.assertEqual(current["rows"][-1]["price_change"], 1)
                self.assertIsNone(request(3, FRI)["latest_rows"]["quote"]["price_change"])
                self.assertFalse(current["job"]["attempted"])
            finally:
                service.close()
