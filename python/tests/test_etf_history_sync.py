"""长历史、两种成交口径、披露键、事务恢复及盘后任务，只用隔离库。"""
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from sqlite_fixture import initialize
from pmi.market_data.etf_query import daily, manager, pcf
from pmi.market_data.etf_query.download import EtfDownloads, append_facts, daily_changes, display_facts, read_facts
from pmi.market_data.etf_query.history import checkpoints, needs_period, save_checkpoint, trading_dates, window
from pmi.market_data.etf_query.official import Batch, fact
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.stock_lookup.sources import SHANGHAI
from pmi.market_data.storage import StorageError

SID = "510001.SH"
URL = "https://query.sse.com.cn/commonQuery.do"
FUND = dict(id=SID,code=SID[:6],market="SH",name="合成基金",listed_on="2026-09-01")


class HistorySyncTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = StockRepository(initialize(Path(temp.name).resolve()))
        with self.store.transaction() as c:
            self.store.ensure_domain(c)
            self.store.write(c,"etf-catalog",dict(funds=[FUND]))

    def test_manual_continues_unattempted_share_dates_under_the_same_fund(self):
        from urllib.parse import parse_qs, urlsplit
        dates = trading_dates("2026-10-26","2026-11-06")
        calls = []
        def send(url):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual(q["SEC_CODE"], [FUND["code"]])
            on = q["STAT_DATE"][0]
            calls.append(on)
            if len(calls) <= 3:
                raise TimeoutError()
            return json.dumps(dict(sqlId=q["sqlId"][0],result=[
                dict(SEC_CODE=FUND["code"],STAT_DATE=on,TOT_VOL="2")])).encode()
        job = dict(start=dates[0],end=dates[-1],clicked=dates[-1])
        batches=list(daily.sync(self.store,FUND,job,[],Event(),send,dates[0],dates[0],{"shares"}))
        self.assertEqual(calls,list(reversed(dates)))
        self.assertEqual({r["date"] for batch,_ in batches for r in batch}, set(dates[:-3]))

    def test_busy_save_reuses_the_received_response(self):
        from pmi.market_data.etf_query.download import save_batch
        real_save=save_batch
        requests, writes=[],[]
        on="2026-11-30"
        class Provider:
            def collect(self, store, fund, job, old, stop):
                requests.append(fund["id"])
                yield Batch([fact("daily",on,on,URL,{"shares":"120"})],b"saved-response"), ""
        def save(*args, **kwargs):
            writes.append(args[3].raw)
            result = real_save(*args, **kwargs)
            if len(writes)==1:
                raise StorageError("storage_writer_busy")
            return result
        downloads=EtfDownloads(self.store,lambda:None,provider=Provider(),
            clock=lambda:datetime(2026,12,3,16,tzinfo=SHANGHAI))
        self.addCleanup(downloads.close)
        with patch("pmi.market_data.etf_query.download.save_batch", side_effect=save):
            downloads.start(SID,str(uuid4()))
            for _ in range(200):
                if not downloads.status(SID)["active"]:
                    break
                sleep(.01)
        self.assertEqual(requests,[SID])
        self.assertEqual(writes,[b"saved-response"]*2)
        with self.store.db.read() as c:
            self.assertEqual([r["data"] for r in read_facts(self.store,c,SID)],[{"shares":"120"}])

    def test_recent_nav_is_persisted_before_a_saved_report_can_interrupt_update(self):
        from pmi.market_data.etf_query import official
        from pmi.market_data.etf_query.download import save_batch
        from pmi.market_data.etf_query.view import etf_price_summary
        from pmi.market_data.storage.originals import Originals
        from pmi.market_data.storage.database import StorageBusy

        fund = dict(FUND, manager="南方基金管理股份有限公司", established="2025-01-01", listed_on="2025-01-10")
        report = "https://www.sse.com.cn/disclosure/fund/announcement/c/2026-03-25/sample.pdf"
        target = "2026-12-11"
        dates = trading_dates("2026-12-08", target)
        source = manager.SOURCES["southern"]
        url, _ = source.request(SID[:6], SID[:6], "2026-12-01", target, 1)
        with self.store.transaction() as c:
            self.store.write(c, "etf-catalog", dict(funds=[fund]))
            raw = Originals(self.store.db).put(b"%PDF-synthetic", "application/pdf")
            receipt = dict(url=report, period="2025-12-31", public="2026-03-25", title="合成年度报告",
                           version=0, doc=raw)
            self.store.write(c, "etf-documents:" + SID, {report: receipt})
            append_facts(c, SID, [fact("manager_nav","2026-12-07","2026-12-07",url,
                                       {"nav":"1","cumulative_nav":"2"})], target)
            save_checkpoint(c, SID, ("southern","2026-12-01","2026-12-07",
                                     {"nav":["2026-12-07"],"cumulative_nav":["2026-12-07"]}, {}),
                            "2026-12-08T16:00:00+08:00")
        sends = []
        def get(address, *, form=None):
            if address == official.pcf_locator(SID):
                return json.dumps(dict(sqlId=official.PCF, result=[])).encode()
            self.assertEqual(form["fundCode"], SID[:6])
            sends.append((form["startDate"],form["endDate"]))
            rows = [dict(fdate_ex=d, fdate=d.replace("-", ""), fundCode=None,
                         fundNav="1.20", ljfundNav="2.20") for d in dates]
            info = dict(pageNum=1,pageSize=31,size=len(rows),total=3400,isLastPage=True,hasNextPage=False,list=rows)
            return json.dumps(dict(code="ETS-5BP00000", data={"jjjzList":info})).encode()

        def selected_sync(store, fund, job, old, stop, get, start, listed, selections):
            if "nav" in selections:
                yield from original_sync(store, fund, job, old, stop, get, "2026-12-01", listed, {"nav"})
        original_sync = daily.sync
        class Provider:
            def collect(self, store, fund, job, old, stop):
                yield from official.OfficialSources()._collect(store, fund, job, old, stop, get)
        def busy_on_report(*args, **kwargs):
            if kwargs.get("document"):
                raise StorageBusy("local_read:console_documents")
            return save_batch(*args, **kwargs)
        downloads = EtfDownloads(self.store, lambda:None, provider=Provider(),
                                 clock=lambda:datetime(2026,12,12,12,tzinfo=SHANGHAI))
        self.addCleanup(downloads.close)
        profile = fact("profile","2025-12-31","2026-03-25",report+"#page=2",{"currency":"CNY"})
        with (patch.object(official,"extract_report",return_value=[profile]),
              patch("pmi.market_data.etf_query.payouts.report_evidence",return_value=(False,())),
              patch.object(daily,"sync",side_effect=selected_sync),
              patch("pmi.market_data.etf_query.download.save_batch",side_effect=busy_on_report)):
            downloads.start(SID,str(uuid4()))
            downloads.pool.shutdown(wait=True)
        with self.store.db.read() as c:
            job = self.store.read(c, "etf-job:" + SID)
            saved = [r["date"] for r in read_facts(self.store,c,SID) if r["kind"] == "manager_nav"]
        self.assertEqual(job["result"]["state"], "partial")
        self.assertEqual(job["result"]["issues"][-1]["code"], "save_failed")
        self.assertEqual(sends, [("20261208","20261211")])
        self.assertEqual(saved, ["2026-12-07", *dates])
        self.assertIn("本地数据库正忙", etf_price_summary(job, [], {}))
        self.assertIn("控制台", job["result"]["issues"][-1]["reason"])

    def test_last_local_attempt_waits_for_a_reader_without_resending(self):
        from threading import Thread
        from pmi.market_data.etf_query.download import save_batch

        held, release, committing = Event(), Event(), Event()
        def reader():
            with self.store.db.read() as c:
                c.execute("SELECT count(*) FROM state").fetchone()
                held.set()
                committing.wait(6)
                release.wait(2.5)
        sends, writes = [], []
        class Provider:
            def collect(self, store, fund, job, old, stop):
                sends.append(fund["id"])
                yield Batch([fact("daily","2026-12-04","2026-12-04",URL,{"shares":"100"})], b"{}"), ""
        worker = Thread(target=reader)
        def save(*args, **kwargs):
            writes.append(args[3].raw)
            if len(writes) < 3:
                raise StorageError("storage_writer_busy")
            worker.start()
            self.assertTrue(held.wait(3))
            value = save_batch(*args, **kwargs)
            committing.set()
            return value
        downloads = EtfDownloads(self.store,lambda:None,provider=Provider(),
                                 clock=lambda:datetime(2026,12,4,16,tzinfo=SHANGHAI))
        try:
            with patch("pmi.market_data.etf_query.download.save_batch", side_effect=save):
                downloads.start(SID,str(uuid4()))
                downloads.pool.shutdown(wait=True)
            self.assertEqual(downloads.status(SID)["result"]["state"], "updated")
            self.assertEqual(sends, [SID])
            self.assertEqual(writes, [b"{}"]*3)
            with self.store.db.read() as c:
                self.assertEqual(len(read_facts(self.store,c,SID)), 1)
        finally:
            committing.set()
            release.set()
            if worker.ident is not None:
                worker.join(5)
            downloads.close()

    def test_old_save_failure_shows_affected_dates_beside_current_quote(self):
        from pmi.market_data.etf_query.view import etf_price_summary
        target = "2026-12-11"
        issue = dict(code="save_failed", first="2017-12-25", last="2018-03-23",
                     reason="本地保存失败（storage_writer_busy）")
        job = dict(start="2016-12-07", end=target, result=dict(state="partial", issues=[issue]))
        bar = fact("daily",target,target,URL,dict(close=2, open=2, high=2, low=2, volume=123, amount=246))
        summary = etf_price_summary(job, [bar], {})
        self.assertIn("已入库", summary)
        self.assertIn("本地数据库正忙", summary)
        self.assertIn("2017-12-25 至 2018-03-23", summary)
        self.assertNotIn("storage_writer_busy", summary)

    def test_commit_has_priority_over_later_polls_without_replaying_the_save(self):
        """已有页面持有旧快照时，下一次轮询须排到提交之后，不能导致整批重做。"""
        from concurrent.futures import ThreadPoolExecutor
        from pmi.market_data.storage import Database

        other = Database(self.store.db.root)
        writes, started = [], Event()
        def save(c):
            writes.append(c.execute("PRAGMA busy_timeout").fetchone()[0])
            self.store.write(c, "etf-saved:" + SID, "new")
            started.set()

        def poll():
            with other.read() as c:
                return self.store.read(c, "etf-saved:" + SID)

        with ThreadPoolExecutor(2) as pool:
            with other.read() as c:
                self.assertIsNone(self.store.read(c, "etf-saved:" + SID))
                pending = pool.submit(self.store.save_response, save)
                self.assertTrue(started.wait(3))
                # 超过单次 SQLite 超时，后到的读取不能在回滚重做的间隙抢进来。
                sleep(2.08)
                later = pool.submit(poll)
                self.assertIsNone(poll())
                sleep(.08)
            pending.result(timeout=3)
            self.assertEqual(later.result(timeout=3), "new")
            self.assertEqual(writes, [2000])

    def test_cancel_or_timeout_releases_the_commit_queue_and_preserves_old_data(self):
        from concurrent.futures import ThreadPoolExecutor
        from pmi.market_data.storage.database import StorageBusy
        db, key = self.store.db, "etf-saved:" + SID
        stop, changed = Event(), Event()

        def write(c):
            self.store.write(c, key, "candidate")
            changed.set()

        def timeout():
            with db.writer(), db.transaction(commit_deadline=monotonic() + .15) as c:
                write(c)

        def poll():
            with db.read() as c:
                return self.store.read(c, key)

        with ThreadPoolExecutor(2) as pool, db.read(purpose="etf_detail") as reader:
            self.assertIsNone(self.store.read(reader, key))
            with self.assertRaises(StorageBusy) as busy:
                pool.submit(timeout).result(timeout=2)
            self.assertEqual(busy.exception.stage, "local_read:etf_detail")
            changed.clear()
            saving = pool.submit(self.store.save_response, write, stop)
            self.assertTrue(changed.wait(2))
            stop.set()
            with self.assertRaises(InterruptedError):
                saving.result(timeout=1)
            self.assertIsNone(pool.submit(poll).result(timeout=1))
        self.store.save_response(lambda c: self.store.write(c, key, "complete"))
        self.assertEqual(poll(), "complete")

    def test_calendar_targets_and_late_disclosure_keys(self):
        at = datetime(2026,12,7,8,tzinfo=SHANGHAI)
        self.assertEqual(window(at,None),("2023-12-04","2026-12-04"))
        self.assertEqual(window(at.replace(hour=18),"2026-09-01"),("2026-09-01","2026-12-07"))
        self.assertEqual(window(at,None,"2016-01-10")[0],"2023-12-04")
        self.assertEqual(trading_dates("2019-04-30","2019-05-06"),("2019-04-30","2019-05-06"))
        self.assertEqual(trading_dates("2020-01-23","2020-02-03"),("2020-01-23","2020-02-03"))
        # 周日披露的净值未被交易日历排除。旧快照中的一天丢失时仍须回查整段。
        days = ["2026-09-18","2026-09-20"]
        receipt = ("huaxia","2026-09-01","2026-09-30",{"nav":days},{})
        with self.store.transaction() as c:
            save_checkpoint(c,SID,receipt,"2026-11-18T18:00:00+08:00")
            state = checkpoints(c,SID)
        def needed(known):
            return needs_period(state,"huaxia",receipt[1],receipt[2],"2026-12-04",known)
        self.assertFalse(needed({d:{"nav"} for d in days}))
        self.assertTrue(needed({days[0]:{"nav"}}))
        self.assertFalse(needs_period(state,"huaxia",receipt[1],receipt[2],"2026-12-20",{d:{"nav"} for d in days}))
        self.assertTrue(needs_period({("reports",receipt[1]):state[("huaxia",receipt[1])]},
                                    "reports",receipt[1],receipt[2],"2026-12-20",{}))
        for feed in ("notices", "reports"):
            with self.store.transaction() as c:
                save_checkpoint(c,SID,(feed,"2026-09-01","2026-09-30",{"notice":[]},{}),"2026-10-01")
                empty_month = checkpoints(c,SID)
            self.assertFalse(needs_period(empty_month,feed,"2026-09-01","2026-09-30","2026-12-20",{}))

    def test_shanghai_raw_versions_never_mix_high_low_or_volume_with_totals(self):
        code=FUND["code"]
        stats = fact("daily","2026-12-03","2026-12-03",URL,{"close":"9","volume":"888","amount":"999","shares":"70"})
        def kline(close, observed):
            raw=json.dumps(dict(code=code,begin=0,end=1,total=1,kline=[[20261203,2,3,1,close,30,66]])).encode()
            return daily.sh_prices(lambda _:raw,FUND,"2026-12-03",observed, ["2026-12-03"])
        initial, updated = kline(2,"2026-12-04"), kline(2.1,"2026-12-05")
        with self.store.transaction() as c:
            append_facts(c,SID,[stats],"2026-12-05")
            self.assertEqual(append_facts(c,SID,initial,"2026-12-05"),1)
            self.assertEqual(append_facts(c,SID,updated,"2026-12-05"),1)
            self.assertEqual(append_facts(c,SID,updated,"2026-12-05"),0)
            facts=read_facts(self.store,c,SID)
        def prices(on):
            d={}
            for row in display_facts(facts,SID,on):
                d.update(row["data"])
            return d
        self.assertEqual(prices("2026-12-03"),{"shares":"70"})
        self.assertEqual(prices("2026-12-04")["close"],"2")
        self.assertEqual((prices("2026-12-05")["close"],prices("2026-12-05")["amount"]),("2.1","66"))

    def test_shanghai_daily_requests_only_the_hole_and_accepts_only_its_own_dated_url(self):
        first, hole, last = "2026-12-01", "2026-12-02", "2026-12-03"
        fields = dict(open="2",high="3",low="1",close="2",volume="10",amount="20",trade_currency="CNY")
        old = [fact("kline",on,on,daily.kline_url(FUND["code"]),fields) for on in (first,last)]
        job = dict(start=first,end=last,clicked=last)
        raw = json.dumps(dict(code=FUND["code"],begin=0,end=1,total=1,kline=[[20261202,2,3,1,2,10,20]])).encode()
        get = Mock(return_value=raw)
        batches = list(daily.sync(self.store,FUND,job,old,Event(),get,first,first,{"price"}))
        url = get.call_args.args[0]
        get.assert_called_once()
        self.assertTrue(daily.kline_matches(url,SID,hole))
        self.assertFalse(daily.kline_matches(url,SID,first))
        self.assertFalse(daily.kline_matches(url,"510002.SH",hole))
        added = [r for batch, _ in batches for r in batch]
        with self.store.transaction() as c:
            self.assertEqual(append_facts(c,SID,added,last),1)
        list(daily.sync(self.store,FUND,job,old+added,Event(),get,first,first,{"price"}))
        get.assert_called_once()

        partial = json.dumps(dict(code=FUND["code"], begin=1, end=3, total=3,
            kline=[[20261201,2,3,1,2,10,20],[20261203,2,3,1,2,10,20]])).encode()
        first_download = Mock(side_effect=[partial, raw])
        batches = list(daily.sync(self.store,FUND,job,[],Event(),first_download,first,first,{"price"}))
        self.assertEqual([call.args[0] for call in first_download.call_args_list], [daily.price_url(SID, daily.date.fromisoformat(first), daily.date.fromisoformat(last)), url])
        self.assertEqual([r["date"] for batch,_ in batches for r in batch], [first, last, hole])

    def test_shanghai_manual_prices_continue_at_untouched_dates_after_an_outage(self):
        dates = trading_dates("2026-11-16", "2026-11-27")
        complete = dict(open="2", high="3", low="1", close="2", volume="10", amount="20")
        old = [fact("kline", on, on, daily.kline_url(FUND["code"]), complete) for on in dates[::2]]
        holes = list(reversed(dates[1::2]))
        job = dict(start=dates[0], end=dates[-1], clicked=dates[-1])
        for slot in (None, "scheduled"):
            with self.subTest(slot=slot):
                calls = []
                def send(url):
                    from urllib.parse import parse_qs, urlsplit
                    params = parse_qs(urlsplit(url).query)
                    on = datetime.strptime(params["begin"][0], "%Y%m%d").date().isoformat()
                    self.assertEqual(params["begin"], params["end"])
                    calls.append(on)
                    if on in holes[:3]:
                        raise TimeoutError()
                    return json.dumps(dict(code=FUND["code"], begin=0, end=1, total=1,
                        kline=[[int(params["begin"][0]),2,3,1,2,10,20]])).encode()
                batches = daily.sync(self.store, FUND, dict(job, slot=slot), old, Event(), send,
                                     dates[0], dates[0], {"price"})
                added = [row["date"] for batch, _ in batches for row in batch]
                self.assertEqual(calls, holes[:3] if slot else holes)
                self.assertEqual(added, [] if slot else holes[3:])

    def test_inflight_cancel_survives_failure_replay_and_restart(self):
        from pmi.market_data.stock_lookup.sources import StockError
        moment = datetime(2026,12,4,18,tzinfo=SHANGHAI)
        entered, release = Event(), Event()
        provider = Mock()
        def collect(*args):
            entered.set()
            release.wait(5)
            raise TimeoutError("合成超时")
        provider.collect.side_effect = collect
        etf = EtfDownloads(self.store, lambda: None, provider=provider, clock=lambda:moment)
        self.addCleanup(etf.close)
        self.addCleanup(release.set)
        with self.store.transaction() as c:
            self.store.write(c, "etf-scheduled", [SID])
            self.store.write(c, "etf-job:"+SID, {"after_close":True})
        etf.run_due(moment)
        self.assertTrue(entered.wait(3))
        token = str(uuid4())
        result = etf.start(SID, token, after_close=False)
        self.assertTrue(result["active"])
        self.assertFalse(result["after_close"])
        with self.assertRaises(StockError):
            etf.start(SID, token, after_close=True)
        self.assertFalse(etf.start(SID, str(uuid4()))["after_close"])
        self.assertTrue(etf.start(SID, str(uuid4()), after_close=True)["after_close"])
        self.assertTrue(etf.start(SID, token, after_close=False)["after_close"])
        etf.start(SID, str(uuid4()), after_close=False)
        release.set()
        deadline = monotonic()+4
        while etf.status(SID)["active"] and monotonic()<deadline:
            sleep(.01)
        with self.store.db.read() as c:
            self.assertNotIn(SID, self.store.read(c,"etf-scheduled"))
            self.assertNotIn("retry_at", self.store.read(c,"etf-job:"+SID))
        fresh = EtfDownloads(self.store, lambda:None, provider=provider, clock=lambda:moment)
        self.addCleanup(fresh.close)
        fresh.run_due(moment.replace(hour=23, minute=30))
        self.assertFalse(fresh.status(SID)["after_close"])
        provider.collect.assert_called_once()

    def test_scheduler_resumes_long_outage_repairs_hole_and_reuses_settled_days(self):
        moment = datetime(2026,12,4,18,tzinfo=SHANGHAI)
        checked, returned = [], []
        on = moment.date().isoformat()
        old_start, old_end = "2026-09-01","2026-10-12"
        hole = "2026-09-11"
        old_days = list(trading_dates(old_start,old_end))
        with self.store.transaction() as c:
            self.store.write(c,"etf-job:"+SID,dict(start="2023-10-12",end=old_end,active=False))
            append_facts(c,SID,[fact("daily",d,d,URL,{"shares":"10000"}) for d in old_days if d!=hole],on)
        class Provider:
            def collect(inner,store,fund,job,old,stop):
                checked.append(job.copy())
                def get(url):
                    from urllib.parse import parse_qs,urlsplit
                    q=parse_qs(urlsplit(url).query)
                    day=q["STAT_DATE"][0]
                    returned.append(day)
                    return json.dumps(dict(sqlId=q["sqlId"][0],result=[dict(SEC_CODE=fund["code"],STAT_DATE=day,
                                    TOT_VOL="2" if len(checked)>1 and day==on else "1")])).encode()
                yield from daily.sync(store,fund,job,old,stop,get,old_start,old_start,{"shares"})
        etf=EtfDownloads(self.store,lambda:None,provider=Provider(),clock=lambda:moment)
        self.addCleanup(etf.close)
        def wait():
            deadline=monotonic()+5
            while etf.status(SID)["active"] and monotonic()<deadline:
                sleep(.01)
            self.assertFalse(etf.status(SID)["active"])
        etf.run_due(moment)
        self.assertFalse(checked)
        etf.start(SID,str(uuid4()),after_close=True)
        wait()
        self.assertIn(hole,returned)
        self.assertIn("2026-10-13",returned)
        self.assertEqual(checked[0]["start"],"2023-12-04")
        moment += timedelta(days=1)
        etf.run_due(moment)
        wait()
        etf.run_due(moment)
        self.assertEqual(len(checked),2)
        self.assertEqual(checked[1]["start"],checked[0]["start"])
        with self.store.db.read() as c:
            rows=[r for r in read_facts(self.store,c,SID) if r["date"]==on]
            self.assertEqual([r["data"]["shares"] for r in rows],["10000"])
            self.assertEqual([r["public"] for r in rows],[on])
            self.assertEqual(returned.count(on), 1)
        etf.start(SID,str(uuid4()),after_close=False)
        wait()
        etf.run_due(moment+timedelta(days=2))
        self.assertEqual(len(checked),3)

    def test_pcf_validates_identity_and_keeps_previous_nav_separate_from_basket(self):
        on="2016-12-07"
        url=pcf.FILES+"/files/text/etf/ETF15900120161207.txt"
        raw="""合成ETF申购赎回清单
( 2016-12-07 )
基金代码： 159001
2016-12-06日 信息内容
最小申购、赎回单位资产净值： 100000元
基金份额净值： 1.25元
2016-12-07日 信息内容
""".encode("gb18030")
        row=pcf.parse(raw,url,"159001",on,"2026-12-04",None)[0]
        self.assertEqual((row["public"],row["data"]["nav_date"],row["data"]["nav"]),(on,"2016-12-06","1.25"))
        with self.assertRaises(ValueError):
            pcf.parse(raw,url,"159002",on,"2026-12-04",None)
        with self.assertRaises(ValueError):
            manager.harvest_id(b'<input id="product_id" value="5"><h2 id="product_title">159002</h2>',"159001")

    def test_live_scheduler_recovers_failed_commit_and_uses_codes_for_retry(self):
        from pmi.market_data.etf_query.download import save_batch
        now = datetime(2026,12,4,18,tzinfo=SHANGHAI)
        days = ["2026-12-03","2026-12-04"]
        calls = []
        offline = False
        saving = False
        class Provider:
            def collect(self, store, fund, job, old, stop):
                nonlocal saving
                missing = [on for on in days if not any(r["date"] == on for r in old)]
                calls.append(missing)
                if offline:
                    yield Batch([], None).problem("notices", URL, days[0], days[-1],
                        "模拟公告请求中断", error=TimeoutError())
                    return
                for on in missing:
                    saving = True
                    try:
                        yield Batch([fact("daily",on,on,URL,{"shares":"150"})], b"{}"), ""
                    finally:
                        saving = False
                yield [], "历史备注：此前请求失败"
        def check_writes():
            if saving:
                with self.store.db.read() as c:
                    self.assertEqual(c.execute("PRAGMA query_only").fetchone()[0], 0)
        etf = EtfDownloads(self.store,check_writes,provider=Provider(),clock=lambda:now)
        self.addCleanup(etf.close)
        def wait():
            deadline = monotonic()+5
            while etf.status(SID)["active"] and monotonic()<deadline:
                sleep(.01)
            self.assertFalse(etf.status(SID)["active"])
            return etf.status(SID)["result"]
        def fail_last(*args, **kwargs):
            result = save_batch(*args, **kwargs)
            if args[3][0]["date"] == days[-1]:
                raise StorageError("storage_writer_busy")
            return result
        with patch("pmi.market_data.etf_query.download.save_batch",side_effect=fail_last):
            etf.start(SID,str(uuid4()),after_close=True)
            first = wait()
        self.assertEqual((first["state"],first["saved"]),("partial",1))
        issue, = first["issues"]
        self.assertEqual([issue[k] for k in ("asset","kind","first","last","source","stage","code")],
                         [SID,"daily",days[-1],days[-1],URL,"save","save_failed"])
        with self.store.db.read() as c:
            self.assertEqual([r["date"] for r in read_facts(self.store,c,SID)],days[:1])
        now += timedelta(minutes=29)
        etf.run_due(now)
        self.assertEqual(calls,[days])
        now += timedelta(minutes=1)
        etf.run_due(now)
        self.assertEqual(wait(),dict(state="updated",saved=1,issues=[]))
        etf.run_due(now+timedelta(minutes=40))
        self.assertEqual(calls,[days,days[1:]])
        # 时段已完成后手动更新断网，持续运行的同一实例仍会在原时段补更。
        offline = True
        etf.start(SID,str(uuid4()))
        attempted = wait()
        self.assertEqual((attempted["state"],attempted["saved"]),("partial",0))
        self.assertEqual(attempted["issues"][0]["code"],"request_failed")
        offline = False
        now += timedelta(minutes=30)
        etf.run_due(now)
        self.assertEqual(wait(),dict(state="current",saved=0,issues=[]))
        self.assertEqual(calls,[days,days[1:],[],[]])

    def test_midnight_and_reissued_public_date_do_not_change_past_observations(self):
        versions = {}
        old = fact("daily", "2026-12-03", "2026-12-04", URL, {"shares":"100"})
        daily_changes(versions, [old])
        late = dict(old, data={"shares":"110"}, check_revision=True)
        revision, = daily_changes(versions, [late], "2026-12-06")
        self.assertEqual(revision["public"], "2026-12-06")
        self.assertEqual(daily_changes(versions, [late], "2026-12-07"), [])
        row = fact("daily","2026-12-03","2026-12-06",URL,{"nav":"2"},first_seen=True)
        after_midnight, = daily_changes(versions,[row],"2026-12-07")
        self.assertEqual(after_midnight["public"],"2026-12-07")

    def test_preferred_nav_can_use_same_day_same_value_official_unit(self):
        on = "2026-12-03"
        main = fact("manager_nav",on,"2026-12-04",manager.HUAXIA,{"nav":"2.00"})
        other = fact("daily",on,"2026-12-05",URL,{"nav":"2","nav_currency":"HKD"})

        def values(records, cutoff=None):
            fields = {}
            for row in display_facts(records,SID,cutoff):
                fields.update(row["data"])
            return fields

        self.assertNotIn("nav_currency", values([main,other], "2026-12-04"))
        self.assertEqual(values([main,other])["nav_currency"],"HKD")
        self.assertNotIn("nav_currency", values([dict(main,data={"nav":"2.01"}),other]))
        corrected = dict(other, public="2026-12-06", data={"nav":"2.1"})
        self.assertNotIn("nav_currency", values([main,other,corrected]))
        conflict = dict(other, source="https://www.sse.com.cn/other.pdf", data={"nav":"2","nav_currency":"USD"})
        self.assertTrue(values([main,other,conflict])["nav_currency_conflict"])
        explicit = dict(main,data={"nav":"2","nav_currency":"EUR"})
        self.assertEqual(values([explicit,other,conflict])["nav_currency"], "EUR")

    def test_manager_keeps_published_currency_and_leaves_empty_original_field_empty(self):
        for unit, expected in (("港币","HKD"), ("USD","USD"), ("",None)):
            def get(_url, *, form):
                return json.dumps(dict(error_no=0, results=[dict(totalRows=1, numPerPage=20, totalPages=1,
                    currentPage=1, data=[dict(product_id="371", nav_date="2026-12-03", relate_price="2.00",
                                             money_type=unit)])])).encode()
            result = list(manager.nav_pages(get,"harvest","159919","2026-12-01","2026-12-04","2026-12-07","371"))
            batch, _ = result[0]
            self.assertEqual(batch[0]["data"].get("nav_currency"), expected)
            with self.store.transaction() as c:
                append_facts(c,"159919.SZ",batch,"2026-12-07")

    def test_http_download_retry_returns_the_committed_receipt(self):
        from http_test_support import ReadClient
        client = ReadClient(self.store.db.root)
        service = client.config.market_data._stock_lookup
        self.addCleanup(service.close)
        downloads = service.etf_downloads
        downloads.enabled = True
        downloads.provider = Mock()
        downloads.provider.collect.return_value = ()
        token = str(uuid4())

        def submit():
            return client.request('/api/stocks/' + SID + '/etf-download', 'POST', body=b'{}',
                                  headers={'content-type':'application/json', 'x-wolf-request-id':token})

        with patch.object(downloads, 'check_writes', side_effect=StorageError('storage_writer_busy')):
            busy = submit()
        self.assertEqual(busy.status, 409)
        self.assertIn('正忙', busy.json()['detail']['message'])
        with self.store.db.read() as c:
            self.assertIsNone(self.store.read(c, 'request:' + token))

        with patch.object(downloads, 'status', side_effect=StorageError('storage_writer_busy')):
            accepted = submit()
            self.assertEqual(accepted.status, 202)
            self.assertTrue(accepted.json()['active'])
            self.assertEqual(submit().status, 202)
        deadline = monotonic() + 5
        while downloads.status(SID)['active'] and monotonic() < deadline:
            sleep(.01)
        self.assertFalse(downloads.status(SID)['active'])
        with self.store.db.read() as c:
            self.assertEqual(self.store.read(c, 'request:' + token), ['etf-download', SID])
        downloads.provider.collect.assert_called_once()

    def test_http_older_tabs_and_new_schedule_use_the_same_store(self):
        from http_test_support import ReadClient
        from types import SimpleNamespace
        client = ReadClient(self.store.db.root)
        service = client.config.market_data._stock_lookup
        self.addCleanup(service.close)
        downloads = service.etf_downloads
        downloads.enabled = True
        downloads.provider = SimpleNamespace(collect=lambda *args: ())
        url = "/api/stocks/" + SID
        profile = {"accept":"application/json;profile=etf-history-v1"}
        moment = datetime(2026,9,2,18,tzinfo=SHANGHAI)
        service.console.clock = downloads.clock = lambda:moment
        result = dict(state="partial",saved=1,issues=[dict(asset=SID,kind="price",source="合成行情",
                      first="2026-09-01",last="2026-09-01",stage="request",code="request_failed",reason="模拟断线")])
        with self.store.transaction() as c:
            quote = fact("kline","2026-09-02","2026-09-02",daily.kline_url(FUND["code"]),
                         dict(open="2", high="3", low="1", close="2", amount="10", volume="5", trade_currency="CNY"))
            append_facts(c,SID,[quote],"2026-09-02")
            self.store.write(c,"etf-job:"+SID,dict(active=False,result=result,note="模拟任务结束"))
        old = client.request(url + "/etf-query").json()
        new = client.request(url + "/etf-query",headers=profile).json()
        shares = client.request(url + "/etf-query",headers={"accept":"application/json;profile=etf-shares-v1"}).json()
        manager_profile = {"accept":"application/json;profile=etf-manager-v1"}
        manager_view = client.request(url + "/etf-query", headers=manager_profile).json()
        availability = client.request(url + "/etf-query",headers={"accept":"application/json;profile=etf-availability-v1"})
        self.assertEqual(availability.status,200)
        current = availability.json()
        self.assertEqual(current["job"]["result"],result)
        self.assertNotIn("result",manager_view["job"])
        self.assertNotIn("status",manager_view["totals"][0])
        self.assertEqual(current["totals"][0]["status"],"history_incomplete")
        assets = client.request("/api/data-console").json()["assets"]
        price = next(a for a in assets if a["id"]==SID)["materials"]["price"]
        self.assertEqual((price["count"],price["last"],price["gaps"]),(1,"2026-09-02",["2026-09-01"]))
        self.assertIn("日行情待补 1 日（2026-09-01 至 2026-09-01）",current["issues"])
        self.assertNotIn("nav_history", manager_view)
        paged = client.request(url + "/etf-query?nav_page=1", headers=manager_profile)
        self.assertEqual(paged.status, 200)
        self.assertEqual(paged.json()["nav_history"], dict(total=0, pages=0, page=1, rows=[], latest=None))
        self.assertEqual(client.request(url + "/etf-query?nav_page=0", headers=manager_profile).status, 422)
        self.assertNotIn("manager_coverage", shares)
        self.assertIn("raw_change", manager_view["rows"][-1])
        fields = {item["kind"]: item for item in manager_view["manager_coverage"]["fields"]}
        self.assertEqual(fields["pcf"]["reasons"], [{"code":"source_not_connected","dates":[]}])
        past = client.request(url + "/etf-query?as_of=2026-09-02", headers=manager_profile).json()
        self.assertIn("profile", past)
        self.assertNotIn("manager_coverage", past)
        self.assertNotIn("raw_change", new["rows"][-1])
        self.assertNotIn("valid_days", new["totals"][0])
        self.assertIn("raw_change", shares["rows"][-1])
        self.assertEqual(shares["totals"][-1]["valid_days"], 0)
        self.assertNotIn("after_close",old["job"])
        self.assertNotIn("open",old["rows"][-1])
        self.assertFalse(new["job"]["after_close"])
        self.assertEqual(new["rows"][-1]["open"],2)
        for body, headers, expected in (({}, {}, None), ({"after_close":True}, profile, True),
                                         ({"after_close":False}, profile, False)):
            headers = dict(headers, **{"content-type":"application/json", "x-wolf-request-id":str(uuid4())})
            reply = client.request(url + "/etf-download","POST",headers=headers,body=json.dumps(body).encode())
            self.assertEqual(reply.status,202)
            self.assertIs(reply.json().get("after_close"),expected)
            deadline = monotonic()+5
            while downloads.status(SID)["active"] and monotonic()<deadline:
                sleep(.01)
            with self.store.db.read() as c:
                self.assertEqual(SID in (self.store.read(c,"etf-scheduled") or []),bool(expected))

    def test_failed_second_nav_page_keeps_old_value_then_requests_only_missing_dates(self):
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_query.history import save_checkpoint
        fund = dict(id="159001.SZ", code="159001")
        job = dict(start="2026-11-01", end="2026-11-22", clicked="2026-12-04")
        pages = []
        broken = True
        def get(url):
            q = parse_qs(urlsplit(url).query)
            cat, page = q["CATALOGID"][0], int(q["PAGENO"][0])
            if cat != "1833":
                raise ValueError("无近期列表")
            left, right = q["txtKsrq"][0], q["txtZzrq"][0]
            pages.append((left, right, page))
            if broken and page == 2:
                raise ValueError("模拟来源中断")
            days = [f"2026-11-{d:02d}" for d in range(1,23) if left <= f"2026-11-{d:02d}" <= right]
            return json.dumps([dict(metadata=dict(tabkey="tab1",catalogid=cat,pageno=page,
                recordcount=len(days),pagecount=(len(days)+19)//20,pagesize=20,cols=dict(c="基金代码",d="净值日期",v="单位净值(元)")),
                data=[dict(c=fund["code"],d=d,v="1.20") for d in days[(page-1)*20:page*20]])]).encode()
        def run():
            with self.store.db.read() as c:
                old = read_facts(self.store,c,fund["id"])
            notes = []
            for batch, note in daily.sync(self.store,fund,job,old,Event(),get,job["start"],job["start"],{"nav"}):
                notes.append(note)
                with self.store.transaction() as c:
                    if batch:
                        append_facts(c,fund["id"],batch,"2026-12-04")
                    if getattr(batch,"checkpoint",None):
                        save_checkpoint(c,fund["id"],batch.checkpoint,"2026-12-04")
            return notes
        source = "https://www.szse.cn/api/report/ShowReport/data?CATALOGID=1833&txtDmorjc=159001"
        prior = fact("exchange_nav","2026-11-01","2026-11-02",source,{"nav":"1.10"})
        with self.store.transaction() as c:
            append_facts(c,fund["id"],[prior],job["clicked"])
        self.assertTrue(any("未通过核对" in n for n in run()))
        with self.store.db.read() as c:
            saved = read_facts(self.store,c,fund["id"])
            self.assertEqual(len(saved),21)
            self.assertIn(prior,saved)
            self.assertFalse(checkpoints(c,fund["id"]))
        broken = False
        run()
        self.assertEqual(pages,[("2026-11-02",job["end"],1),("2026-11-02",job["end"],2),
                                (job["end"],job["end"],1)])
        with self.store.db.read() as c:
            self.assertEqual(len(read_facts(self.store,c,fund["id"])),22)
            self.assertEqual(len(checkpoints(c,fund["id"])[("1833",job["start"])][2]["nav"]),22)
