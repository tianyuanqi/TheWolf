"""份额与申赎只用合成交易日、报告行与公告响应。"""
from datetime import date
from decimal import Decimal
import json
from unittest import TestCase
from unittest.mock import patch
from threading import Event
from urllib.parse import parse_qs, urlsplit

from pmi.market_data.etf_query.events import ReportEvents
from pmi.market_data.etf_query.history import trading_dates
from pmi.market_data.etf_query.official import ANN, complete_notice_pages
from pmi.market_data.etf_query.share_review import index_reviews, notice_event, review_saved_indexes
from pmi.market_data.etf_query.view import project
from test_etf_query_view import FUND, JOB, fact

END = "2026-12-04"
DAYS = trading_dates("2026-08-01", END)[-61:]


def period(first, last, status="checked", **fields):
    return fact("share_review", first, dict(start=first,end=last,status=status,basis="notices",**fields), public=END)


def view(rows, **kw):
    return project(FUND, None, rows, JOB, today=date(2026,12,7), **kw)


class ShareFlowTests(TestCase):
    def test_nav_history_pages_keep_disclosure_dates_and_same_day_inputs(self):
        days = trading_dates("2024-01-02", "2024-01-25")[:11]
        records = [fact("daily", on, dict(nav=2, close=2.25, shares=100+i, events_verified=True))
                   for i, on in enumerate(days)]
        records.extend([fact("daily", "2024-01-06", {"nav":1.75}, public="2024-01-08"),
                        fact("daily", days[1], {"nav":2.5}, public="2026-12-06"),
                        fact("daily", "2026-12-07", {"close":3, "shares":300})])
        first = view(records, window=20, nav_page=1)
        self.assertIsNone(first["rows"][-1]["premium"])
        self.assertFalse(any(r["nav"] is not None for r in first["rows"]))
        second = view(records, window=60, nav_page=2)["nav_history"]
        history = first["nav_history"]
        self.assertEqual((history["total"], history["pages"], second["page"]), (12, 2, 2))
        self.assertEqual(history["latest"], second["latest"])
        combined = history["rows"] + second["rows"]
        self.assertEqual([r["date"] for r in combined], sorted([*days, "2024-01-06"], reverse=True))
        items = {r["date"]:r for r in combined}
        weekend = items["2024-01-06"]
        self.assertEqual((weekend["nav"], weekend["size"], weekend["premium"], weekend["flow"]), (1.75,None,None,None))
        corrected = items[days[1]]
        self.assertEqual((corrected["nav"], corrected["size"], corrected["premium"], corrected["flow"]), (2.5,252.5,-10,2.5))
        monday = items["2024-01-08"]
        self.assertEqual((monday["raw_change"], monday["flow"]), (1,2))
        past = view(records, as_of=days[1], nav_page=5)["nav_history"]
        self.assertEqual((past["page"], past["total"], past["latest"]["nav"]), (1,2,2))

    def test_regular_collector_records_empty_scope_and_failed_scope_separately(self):
        import tempfile
        from pathlib import Path
        from sqlite_fixture import initialize
        from pmi.market_data.etf_query.download import append_facts, read_facts, media_type
        from pmi.market_data.etf_query.official import OfficialSources
        from pmi.market_data.stock_lookup.repository import StockRepository
        from pmi.market_data.stock_lookup.sources import StockError
        from pmi.market_data.storage.originals import Originals

        def get(url, *args, **kwargs):
            params = parse_qs(urlsplit(url).query)
            if params.get("sqlId") == [ANN] and params["START_DATE"] == ["2026-12-01"]:
                return json.dumps(dict(sqlId=ANN,pageHelp=dict(pageNo=1,pageCount=0,pageSize=1,total=0),result=[])).encode()
            if params.get("sqlId") == [ANN] and params["pageHelp.pageNo"] == ["1"]:
                row = dict(SECURITY_CODE=FUND["code"], SSEDATE="2026-11-20", TITLE="合成董事变更公告",
                           URL="/disclosure/fund/announcement/first.pdf")
                return json.dumps(dict(sqlId=ANN,pageHelp=dict(pageNo=1,pageCount=2,pageSize=1,total=2),
                                       result=[row])).encode()
            raise StockError("fixture_failure","合成断线")

        with (tempfile.TemporaryDirectory() as t, patch("pmi.market_data.etf_query.daily.sync", return_value=()),
              patch("pmi.market_data.etf_query.official.PAGE", 1)):
            store=StockRepository(initialize(Path(t).resolve()))
            job=dict(start="2026-11-19",end=END,clicked=END+"T18:30:00+08:00")
            failures = []
            for batch,_ in OfficialSources()._collect(store,FUND,job,[],Event(),get):
                failures.extend(getattr(batch, "issues", ()))
                records=[r for r in batch if r["kind"] in ("share_review","notice")]
                if records:
                    with store.transaction() as c:
                        oid=Originals(store.db).put(batch.raw,media_type(batch.raw)) if batch.raw else None
                        append_facts(c,FUND["id"],records,END,oid)
            with store.db.read() as c:
                facts=read_facts(store,c,FUND["id"])
            self.assertEqual([r["data"]["title"] for r in facts if r["kind"]=="notice"],["合成董事变更公告"])
            self.assertEqual([(r["date"],r["data"]["status"]) for r in facts if r["kind"]=="share_review"],
                             [("2026-12-01","checked")])
            self.assertTrue(any(r["first"] == "2026-11-19" and r["code"] == "request_failed"
                                and r["stage"] == "request" for r in failures))

    def test_raw_and_window_baselines_do_not_depend_on_chart_window(self):
        facts = [fact("daily", on, dict(shares=str(100+i),nav=str(i+1))) for i,on in enumerate(DAYS)]
        raw = view(facts)["rows"][-1]
        self.assertEqual((raw["shares"],raw["raw_change"],raw["change"],raw["flow"]), (160,1,None,None))
        self.assertIn("尚未采集",raw["flow_issue"])
        facts.append(period(DAYS[1],END))
        totals = view(facts,window=20)["totals"]
        for total in totals:
            n=total["days"]
            self.assertEqual((total["value"],total["valid_days"],total["base_date"],total["start"],total["end"]),
                             (sum(range(62-n,62)),n,DAYS[-n-1],DAYS[-n],END))
        missing = view(facts[1:],window=20)["totals"]
        self.assertEqual([t["valid_days"] for t in missing],[5,20,59])
        self.assertTrue(all(t["value"] is not None for t in missing[:2]))
        self.assertIsNone(missing[-1]["value"])
        self.assertIn(DAYS[0],str(missing[-1]["gaps"]))
        facts[-4]["data"].pop("nav")
        gap = view(facts)["totals"][0]
        self.assertEqual(gap["valid_days"],4)
        self.assertIsNone(gap["value"])
        self.assertIn(DAYS[-3],str(gap["gaps"]))

    def test_precise_formula_scoped_split_cash_lot_and_old_date(self):
        on=DAYS[-1]
        base=[fact("daily",DAYS[-2],{"shares":"25261866800","nav":"2.9015"}),
              fact("daily",on,{"shares":"24889266800","nav":"2.8915"}),
              period(DAYS[-2],on),
              fact("event","2005-02-04",{"type":"split","factor":"1.18384097"}),
              fact("event",on,{"type":"dividend","per_unit":"0.052"}),
              fact("event",on,{"type":"minimum_lot_change","factor":"2"})]
        row=view(base)["rows"][-1]
        self.assertEqual((row["raw_change"],row["change"],row["flow"]),(-372600000,-372600000,-1077372900))
        base[-5]["data"].update(shares="50523733600",share_tail="37")
        base.append(fact("event",on,{"type":"split","factor":"2"}))
        row=view(base)["rows"][-1]
        self.assertEqual((row["change"],row["flow"]),(0,0))
        base[1]["data"]["share_scope"]="另一份额类别"
        row=view(base)["rows"][-1]
        self.assertIsNone(row["raw_change"])
        self.assertIsNone(row["flow"])
        self.assertIn("范围",row["raw_issue"])
        base[1]["data"].update(share_scope="挂牌份额",share_unit="万份")
        self.assertIsNone(view(base)["rows"][-1]["raw_change"])

    def test_partial_failed_uncollected_and_not_yet_public(self):
        daily=[fact("daily",on,{"shares":100,"nav":2}) for on in DAYS[-2:]]
        late=period(DAYS[-2],END)
        late["public"]="2026-12-07"
        self.assertIsNone(view([*daily,late],as_of=END)["rows"][-1]["flow"])
        self.assertEqual(view([*daily,late])["rows"][-1]["flow"],0)
        for review, reason in [(period(DAYS[0],DAYS[-3]),"未覆盖"),(period(DAYS[0],END,"failed"),"请求失败"),
                               (period(DAYS[0],END,page=1,pages=2,version="a"),"分页不完整"),
                               (period(DAYS[0],END,"unresolved",detail="结果公告未核实"),"结果公告未核实")]:
            r=view([*daily,review])["rows"][-1]
            self.assertEqual(r["raw_change"],0)
            self.assertIsNone(r["flow"])
            self.assertIn(reason,r["flow_issue"])

    def test_quarterly_table_is_limited_to_its_period_independent_of_dividend_table(self):
        e=ReportEvents()
        e.observe(2,None,"本报告期自2026年7月1日起至9月30日止。")
        table="""§6 开放式基金份额变动
报告期期初基金份额总额 20
报告期期间基金总申购份额 12
减：报告期期间基金总赎回份额 7
报告期期间基金拆分变动份额 -
报告期期末基金份额总额 25"""
        e.observe(13,None,table)
        record,=e.share_review("2026-09-30","2026-10-27","https://www.sse.com.cn/quarter.pdf")
        self.assertEqual((record["data"]["start"],record["data"]["end"],record["public"]),("2026-07-01","2026-09-30","2026-10-27"))
        self.assertTrue(record["source"].endswith("#page=13"))
        bad=ReportEvents()
        bad.observe(2,None,"本报告期自2026年7月1日起至9月30日止。")
        bad.observe(13,None,table.replace(" 25"," 24"))
        self.assertFalse(bad.share_review("2026-09-30","2026-10-27","https://www.sse.com.cn/q.pdf"))

    def test_two_pages_or_failure_never_marks_partial_as_verified(self):
        def get(url):
            page=int(parse_qs(urlsplit(url).query)["pageHelp.pageNo"][0])
            items=[{"SECURITY_CODE":FUND["code"],"SSEDATE":END,"TITLE":"基金2026年第3季度报告",
                    "URL":f"/disclosure/fund/announcement/{page}.pdf"}]
            return json.dumps(dict(sqlId=ANN,pageHelp=dict(pageNo=page,pageSize=1,total=2),result=items)).encode()
        with patch("pmi.market_data.etf_query.official.PAGE",1):
            pages=complete_notice_pages(get,FUND["id"],DAYS[-2],END)
            records = [b[0] for b in index_reviews(get,FUND["id"],DAYS[-2],END,END,pages)]
            daily=[fact("daily",on,dict(shares=150,nav="2.15")) for on in DAYS[-2:]]
            self.assertIsNone(view([*daily,records[0]])["rows"][-1]["flow"])
            self.assertEqual(view([*daily,*records])["rows"][-1]["flow"],0)
            def duplicate(url):
                return get(url).replace(b'/2.pdf', b'/1.pdf')
            with self.assertRaises(ValueError): complete_notice_pages(duplicate,FUND["id"],DAYS[-2],END)
            def incomplete(url):
                doc=json.loads(get(url))
                if doc["pageHelp"]["pageNo"]==2: doc["result"]=[]
                return json.dumps(doc).encode()
            with self.assertRaises(ValueError): complete_notice_pages(incomplete,FUND["id"],DAYS[-2],END)

    def test_routine_notices_correct_an_existing_review_without_hiding_unresolved_events(self):
        import tempfile
        from pathlib import Path
        from sqlite_fixture import initialize
        from pmi.market_data.etf_query.download import append_facts, read_facts
        from pmi.market_data.stock_lookup.repository import StockRepository
        from pmi.market_data.stock_lookup.sources import StockError
        from pmi.market_data.storage.originals import Originals

        first, last = "2026-11-01", "2026-11-30"
        titles = ["样本基金管理有限公司董事变更情况的公告", "样本基金管理有限公司高级管理人员变更公告",
                  "样本基金管理有限公司关于旗下基金投资关联方承销期内承销证券的公告",
                  "样本交易型开放式指数证券投资基金基金产品资料概要更新",
                  "样本交易型开放式指数证券投资基金基金产品资料概要（更新）",
                  "样本交易型开放式指数证券投资基金招募说明书（更新）"]
        def get(url):
            if url.endswith(".pdf"):
                raise StockError("fixture_failure", "合成原件待核")
            items = [dict(SECURITY_CODE=FUND["code"], SSEDATE=last, TITLE=t,
                          URL=f"/disclosure/fund/announcement/{i}.pdf") for i,t in enumerate(titles)]
            return json.dumps(dict(sqlId=ANN, pageHelp=dict(pageNo=1,pageSize=100,total=len(items)),
                                   result=items)).encode()

        def receipt(checked):
            pages = complete_notice_pages(get, FUND["id"], first, last)
            batch, = index_reviews(get, FUND["id"], first, last, checked, pages)
            return batch

        with patch("pmi.market_data.etf_query.share_review._classify", return_value="unknown"):
            old = receipt("2026-12-03")
        corrected = receipt(END)
        self.assertEqual(corrected[0]["data"]["status"], "checked")
        with tempfile.TemporaryDirectory() as folder:
            store = StockRepository(initialize(Path(folder).resolve()))
            with store.transaction() as c:
                doc = Originals(store.db).put(old.raw)
                self.assertEqual([append_facts(c, FUND["id"], b, END, doc)
                                  for b in (old, corrected, corrected)], [1, 1, 0])
            with store.db.read() as c:
                reviews = read_facts(store, c, FUND["id"])
        shares = [fact("daily","2026-11-27",dict(shares=110,nav=3)),
                  fact("daily",last,dict(shares=100,nav="4.1920"))]
        self.assertIsNone(view(shares+reviews,as_of="2026-12-03")["rows"][-1]["flow"])
        row = view(shares+reviews)["rows"][-1]
        self.assertEqual((row["raw_change"],row["change"],row["flow"]),(-10,-10,-41.92))
        for ambiguous in ("样本基金其他事项公告", "样本基金份额折算结果公告",
                          "关于样本证券投资基金基金产品资料概要更新"):
            titles.append(ambiguous)
            result = receipt(END)[0]["data"]
            self.assertEqual(result["status"], "unresolved")
            self.assertIn(ambiguous, result["detail"])
            titles.pop()

    def test_159919_two_review_rounds_and_new_evidence_scope(self):
        from pmi.market_data.etf_query.share_review import review_ranges, share_factor
        first, end = "2026-12-01", "2026-12-08"
        def receipt(last, status, public, **fields):
            return dict(kind="share_review", date=first, public=public, data=dict(
                basis="notices", fund="159919.SZ", start=first, end=last, status=status, **fields))
        initial = receipt(end, "checked", end, version="complete")
        failed = receipt("2026-12-09", "failed", "2026-12-09")
        incomplete = receipt("2026-12-10", "checked", "2026-12-10", page=1, pages=2, version="new")
        for later in ([failed], [incomplete], [failed, incomplete]):
            ranges = review_ranges([initial, *later])
            self.assertEqual(share_factor(end, {}, [], ranges)[0], 1)
            self.assertIsNone(share_factor("2026-12-09", {}, [], ranges)[0])
        evidence = receipt("2026-12-10", "unresolved", "2026-12-10", detail="待辨公告",
                           unclassified_dates=["2026-12-08"], version="identified")
        ranges = review_ranges([initial, failed, incomplete, evidence])
        self.assertIsNone(share_factor(end, {}, [], ranges)[0])
        self.assertEqual(share_factor("2026-12-07", {}, [], ranges)[0], 1)
        self.assertEqual(share_factor("2026-12-09", {}, [], ranges, previous_day=end)[0], 1)

    def test_explicit_split_correction_and_cancellation_follow_publication_time(self):
        name = "样本交易型开放式指数证券投资基金"
        on, old = notice_event("基金代码510300。份额拆分日为2026年12月2日。基金份额拆分比例为2。",
                               "510300", "关于" + name + "份额拆分结果的公告")
        _, corrected = notice_event("基金代码510300。份额拆分日为2026年12月2日。更正后：基金份额拆分比例为3。",
                                    "510300", "关于" + name + "份额拆分结果的更正公告")
        _, cancelled = notice_event("基金代码510300。份额拆分日为2026年12月2日。取消本次基金份额拆分。",
                                    "510300", "关于" + name + "取消份额拆分的公告")
        base = [fact("daily","2026-12-01",dict(shares=10,nav=1)), fact("daily",on,dict(shares=30,nav=1)),
                dict(period("2026-12-01",on),public=on), fact("event",on,dict(old,id="first"),public=on),
                fact("event",on,dict(corrected,id="second"),public="2026-12-03"),
                fact("event",on,cancelled,public="2026-12-04")]
        for cutoff, change in ((on,10),("2026-12-03",0),("2026-12-04",20)):
            row = next(r for r in view(base,as_of=cutoff)["rows"] if r["date"]==on)
            self.assertEqual(row["change"],change)

    def test_actual_event_text_binds_date_ratio_and_fund(self):
        text="基金代码 510300 基金份额折算基准日为2026年12月2日。基金份额折算比例为2.35。"
        on,event=notice_event(text,"510300","基金份额折算结果公告")
        self.assertEqual((on,event["factor"]),("2026-12-02","2.35"))
        self.assertIsNone(notice_event(text.replace("2.35","1:2"),"510300","基金份额折算结果公告")[1]["factor"])
        for title in ("调整最小申赎单位公告","基金份额折算提示公告"):
            with self.assertRaises(ValueError): notice_event(text,"510300",title)
        with self.assertRaises(ValueError): notice_event(text,"510050","基金份额折算结果公告")
        cash="基金主代码510300 本次分红方案（单位：元/10份基金份额）0.520 本基金收益分配采取现金方式。除息日2026年12月2日"
        on,event=notice_event(cash,"510300","基金收益分配公告")
        self.assertEqual((on,event["type"],Decimal(event["per_unit"])),("2026-12-02","dividend",Decimal(".052")))

    def test_mixed_lot_notice_and_later_result_apply_on_one_effective_day(self):
        name = "样本交易型开放式指数证券投资基金"
        plan = "关于" + name + "实施基金份额拆分并调整最小申购、赎回单位及相关业务安排的公告"
        result = "关于" + name + "基金份额拆分结果的公告"
        plan_text = "基金代码510300。份额拆分日：2026年9月1日。最小申购、赎回单位调整为40万份。"
        result_text = ("基金代码510300。基金份额拆分比例为2.15。份额拆分日（2026年9月1日）日终完成登记。"
                       "自份额拆分日的下一工作日（2026年9月2日）起调整最小申赎单位。")
        on, announcement = notice_event(plan_text, "510300", plan)
        self.assertEqual((on, announcement), ("2026-09-01", {"type":"split_plan"}))
        effective, completed = notice_event(result_text, "510300", result)
        self.assertEqual((effective, completed), (on, {"type":"split","factor":"2.15"}))
        with self.assertRaises(ValueError):
            notice_event(result_text + "份额拆分日（2026年9月3日）。", "510300", result)
        rows = [fact("daily",d,dict(shares=q,nav="2.5")) for d,q in
                [("2026-08-31",100), (on,215), ("2026-09-02",220)]]
        rows.append(fact("event", on, announcement, public="2026-08-28"))
        rows.append(fact("event", on, completed, public="2026-09-02"))
        review = period("2026-09-01", "2026-09-02")
        review["public"] = "2026-09-02"
        rows.append(review)
        before = view(rows, as_of=on)["rows"][-1]
        self.assertEqual((before["raw_change"],before["change"],before["flow"]),(115,None,None))
        actual, later = view(rows)["rows"][-2:]
        self.assertEqual((actual["change"],actual["flow"],later["change"],later["flow"]),(0,0,5,12.5))

    def test_legacy_pending_requires_complete_matching_result_and_later_checked_coverage(self):
        from hashlib import sha256
        import tempfile
        from pathlib import Path
        from sqlite_fixture import initialize
        from pmi.market_data.storage.originals import Originals
        from pmi.market_data.etf_query.share_review import share_factor

        sid, name = FUND["id"], "样本交易型开放式指数证券投资基金"
        plan = "关于" + name + "实施基金份额拆分并调整最小申购、赎回单位及相关业务安排的公告"
        result = "关于" + name + "基金份额拆分结果的公告"
        with tempfile.TemporaryDirectory() as folder:
            db = initialize(Path(folder).resolve())
            def replay(entries, total=None):
                raw = json.dumps(dict(sqlId=ANN, pageHelp=dict(pageNo=1,pageSize=100,total=len(entries)),
                    result=[dict(SECURITY_CODE=sid[:6],SSEDATE=public,TITLE=title,
                                 URL=f"/disclosure/fund/announcement/{i}.pdf")
                            for i,(public,title) in enumerate(entries)])).encode()
                with db.writer(),db.transaction():
                    doc = Originals(db).put(raw, "application/json")
                receipt = dict(basis="notices",start="2026-08-01",end="2026-08-31",status="unresolved",
                               detail="合成待核",pending_from="2026-08-23",page=1,pages=1,
                               total=len(entries) if total is None else total,version=sha256(raw).hexdigest())
                review_saved_indexes(db,sid,[(receipt,doc)])
                return receipt

            entries = [("2026-08-23",plan),("2026-08-30",result)]
            held = replay(entries)
            verified = dict(basis="notices",start="2026-09-01",end=END,status="checked")
            self.assertEqual(held["pending_until"], "2026-08-30")
            self.assertIsNone(share_factor("2026-08-31",{},[],[held],"2026-08-28")[0])
            self.assertIsNone(share_factor(END,{},[],[held])[0])
            self.assertEqual(share_factor(END,{},[],[held,verified])[0], 1)
            for uncertain in (replay(entries[:1]), replay(entries,3),
                              replay(entries + [("2026-08-31",plan)]),
                              replay([(entries[0][0],plan),(entries[1][0],result.replace("样本","另一"))])):
                self.assertNotIn("pending_until",uncertain)
                self.assertIsNone(share_factor(END,{},[],[uncertain,verified])[0])

    def test_cancelled_split_and_merge_across_complete_monthly_indexes(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from sqlite_fixture import initialize
        from pmi.market_data.stock_lookup.sources import StockError
        from pmi.market_data.storage.originals import Originals

        sid, fund = FUND["id"], "关于样本交易型开放式指数证券投资基金"
        split = fund + "实施基金份额拆分并调整最小申购、赎回单位及相关业务安排的公告"
        cancel = fund + "调整最小申购、赎回单位及取消基金份额拆分的公告"
        merge = fund + "实施基金份额合并及调整最小申购、赎回单位相关业务安排的公告"
        reminder = merge.replace("的公告", "的第一次提示性公告")
        result = fund + "基金份额合并结果及恢复交易和申购、赎回的公告"
        effective, actual = notice_event("基金代码" + sid[:6] + "。确定2026年9月2日为本基金的基金份额合并日。"
            "基金份额折算比例为0.36555。9月5日起调整最小申赎单位。", sid[:6], result)
        self.assertEqual((effective, actual), ("2026-09-02", {"type":"split", "factor":"0.36555"}))
        with TemporaryDirectory() as directory, patch("pmi.market_data.etf_query.official.PAGE", 1):
            db = initialize(Path(directory).resolve())
            def month(left, right, entries):
                def get(url):
                    if url.endswith(".pdf"):
                        raise StockError("fixture_missing", "合成原件待核")
                    page = int(parse_qs(urlsplit(url).query)["pageHelp.pageNo"][0])
                    day, title = entries[page-1]
                    row = dict(SSEDATE=day, TITLE=title, SECURITY_CODE=sid[:6],
                               URL=f"/disclosure/fund/announcement/{day}.pdf")
                    return json.dumps(dict(sqlId=ANN,pageHelp=dict(pageNo=page,pageSize=1,total=len(entries)),
                                           result=[row])).encode()
                pages = complete_notice_pages(get, sid, left, right)
                with db.writer(), db.transaction():
                    return [(b[0]["data"], Originals(db).put(b.raw)) for b in index_reviews(get,sid,left,right,END,pages)]

            july = month("2026-07-01","2026-07-31",[("2026-07-25",split),("2026-07-30",cancel)])
            august = month("2026-08-01","2026-08-31",[("2026-08-24",merge),("2026-08-26",reminder)])
            september = month("2026-09-01","2026-09-30",[
                ("2026-09-01",reminder.replace("第一","第二")),("2026-09-05",result)])
            def replay(records):
                current = [(dict(data), original) for data, original in records]
                review_saved_indexes(db, sid, current)
                return [data.get("pending_until") for data, _ in current]
            self.assertEqual(replay([*july,*august,*september]), ["2026-07-30"]*2 + ["2026-09-05"]*4)
            self.assertEqual(replay([*august, september[1]]), [None]*3)
            self.assertEqual(replay(july[:1]), [None])
            other = month("2026-09-01","2026-09-30",[("2026-09-05",result.replace("合并","拆分"))])
            self.assertEqual(replay([*august,*other])[:2], [None]*2)
            gap = month("2026-09-02","2026-09-30",[("2026-09-05",result)])
            self.assertEqual(replay([*august,*gap])[:2], [None]*2)

    def test_estimated_ordinary_days_partial_totals_and_late_nav(self):
        facts = [fact("daily", on, dict(shares=100+i, nav=2, close=3, volume=9, amount=27))
                 for i,on in enumerate(DAYS)]
        late = DAYS[-3]
        del facts[-3]["data"]["nav"]
        # 大额申赎本身不会造成折算。净值未到的当天仍可比较份额。
        facts[-1]["data"]["shares"] = 400
        out = view(facts, estimates=True, nav_page=1)
        self.assertEqual([(t["valid_days"], t["status"], len(t["estimated_dates"])) for t in out["totals"]],
                         [(4,"partial",4), (19,"partial",19), (59,"partial",59)])
        self.assertEqual(out["totals"][-1]["value"], (400-100-1)*2)
        row = out["rows"][-3]
        self.assertEqual([row[k] for k in ("close","shares","volume","amount","conversion_status","change")],
                         [3,158,9,27,"estimated",1])
        self.assertTrue(all(row[k] is None for k in ("size","premium","flow")))
        updated = facts+[fact("daily", late, {"nav":2}, public="2026-12-07")]
        self.assertEqual(view(updated, estimates=True)["totals"][-1]["valid_days"],60)
        self.assertEqual(view(updated, estimates=True, as_of=END)["totals"][-1]["valid_days"],59)
        for f in facts:
            f["data"]["shares"] = 100
        short = project(dict(FUND, listed_on=DAYS[-4]), DAYS[-4], facts[-4:], JOB, today=date(2026,12,7),
                        estimates=True)["totals"][-1]
        self.assertEqual((short["value"],short["valid_days"],short["status"]), (0,2,"history_incomplete"))
        self.assertEqual(view([], estimates=True)["totals"][0]["value"],None)
        for field, changed in (("nav_currency","USD"), ("share_scope","另一份额")):
            sample = [fact("daily",on,dict(shares=100+i,nav=1)) for i,on in enumerate(DAYS[-6:])]
            for f in sample[-2:]:
                f["data"][field]=changed
            t=view(sample,estimates=True)["totals"][0]
            self.assertTrue(t["valid_days"]>=3)
            self.assertEqual((t["status"],t["value"]),("incompatible",None))

    def test_ordinary_factor_cannot_explain_an_inverse_jump_or_override_a_split(self):
        first, last = DAYS[-2:]
        for before, after, nav, unit, factor in ((100, 200, 2, 1, "2"), (200, 100, 1, 2, "0.5")):
            with self.subTest(factor=factor):
                rows = [fact("daily", first, dict(shares=before, nav=nav)),
                        fact("daily", last, dict(shares=after, nav=unit, share_factor="1"))]
                event = fact("event", last, dict(type="split", factor=factor), public="2026-12-07")
                report = fact("share_review", first, dict(start=first, end=last, status="checked", basis="report"),
                              public=last)
                for estimates in (False, True):
                    old = view(rows + [report, event], estimates=estimates, as_of=last)["rows"][-1]
                    self.assertEqual((old["raw_change"], old["change"], old["flow"]), (after - before, None, None))
                    self.assertIn("反向跳变", old["flow_issue"])
                actual = view(rows + [event], estimates=True)["rows"][-1]
                self.assertEqual((actual["change"], actual["flow"], actual["conversion_status"]), (0, 0, "verified"))

    def test_large_subscription_is_allowed_but_ordinary_proof_cannot_hide_partial_pages(self):
        first, last = DAYS[-2:]
        rows = [fact("daily", first, dict(shares=100, nav=2)),
                fact("daily", last, dict(shares=200, nav=2, share_factor=1))]
        ordinary = view(rows, estimates=True)["rows"][-1]
        self.assertEqual((ordinary["flow"], ordinary["conversion_status"]), (200, "verified"))
        partial = period(first, last, page=1, pages=2)
        pending = view(rows + [partial], estimates=True)["rows"][-1]
        self.assertEqual((pending["flow"], pending["conversion_status"]), (200, "estimated"))
        self.assertIsNone(view(rows + [partial])["rows"][-1]["flow"])

    def test_estimate_risk_receipts_and_corrections_keep_their_dates(self):
        days=trading_dates("2026-08-27","2026-09-04")
        rows=[fact("daily",on,dict(shares=100 if i<3 else 200,nav=2 if i<3 else 1))
              for i,on in enumerate(days)]
        before=view(rows,estimates=True)["rows"]
        self.assertEqual((before[3]["raw_change"],before[3]["change"],before[3]["conversion_status"]),
                         (100,None,"uncertain"))
        self.assertEqual((before[4]["flow"],before[4]["conversion_status"]),(0,"estimated"))
        rows.append(fact("event",days[3],dict(type="split_plan"),public=days[0]))
        rows.append(fact("event",days[3],dict(type="split",factor=2),public=days[4]))
        self.assertIsNone(view(rows,estimates=True,as_of=days[3])["rows"][-1]["flow"])
        actual=view(rows,estimates=True)["rows"][3]
        self.assertEqual((actual["change"],actual["flow"],actual["conversion_status"]),(0,0,"verified"))
        rows.append(fact("event",days[3],dict(type="split",factor=".5",correction=True),public=days[5]))
        self.assertEqual(view(rows,estimates=True)["rows"][3]["change"],150)
        rows.append(fact("event",days[3],dict(type="split_cancel"),public=days[6]))
        self.assertEqual(view(rows,estimates=True)["rows"][3]["raw_change"],100)
        reviews=[fact("share_review",days[0],dict(start=days[0],end=days[4],status="checked",basis="notices"),
                      public=days[4]),
                 fact("share_review",days[0],dict(start=days[0],end=days[-1],status="failed",basis="notices"),
                      public=days[-1])]
        only_ordinary = [fact("daily",on,dict(shares=100, nav=2)) for on in days]
        out=view(only_ordinary+reviews,estimates=True)
        self.assertEqual([r["conversion_status"] for r in out["rows"][-3:]],["verified","estimated","estimated"])
        self.assertEqual(out["totals"][0]["value"],0)

    def test_metrics_use_their_own_latest_window_and_keep_current_subtotal(self):
        days = DAYS[-25:]
        data = [fact("daily",on,dict(close=2,shares=100+i,nav=100+i,benchmark=100+2*i)) for i,on in enumerate(days)]
        data[-1]["data"].pop("nav")
        data[-2]["data"].pop("nav")
        page = view(data,window=20,estimates=True,dated_metrics=True)
        snaps = page["latest_rows"]
        self.assertEqual([snaps[k]["date"] for k in ("quote","shares","flow")],[days[-1],days[-1],days[-3]])
        perf = page["performance"]
        self.assertEqual(perf["periods"]["benchmark"],dict(start=days[-20],end=days[-1]))
        same = dict(start=days[-22],end=days[-3])
        self.assertEqual([perf["periods"][k] for k in ("fund","drawdown","difference")],[same]*3)
        self.assertAlmostEqual(perf["difference"],(122/103-144/106)*100)
        total = page["totals"][0]
        self.assertEqual((total["valid_days"],total["end"]),(3,days[-1]))
        self.assertEqual(total["latest_complete"]["end"],days[-3])

    def test_return_inputs_independent_benchmark_and_official_reinvestment(self):
        days=DAYS[-4:]
        daily=[fact("daily",on,dict(nav=nav,benchmark=100+i,cumulative_nav=1000+i*100))
               for i,(on,nav) in enumerate(zip(days,(1,1.1,1,1.05)))]
        indexed=period(days[0],END)
        no_events=view(daily,estimates=True)["performance"]
        self.assertAlmostEqual(no_events["fund"],5)
        self.assertTrue(no_events["fund_estimated"])
        self.assertEqual(no_events["benchmark"],3)
        known=view([*daily,indexed],estimates=True)
        self.assertAlmostEqual(known["performance"]["fund"],5)
        self.assertTrue(known["performance"]["drawdown_estimated"])
        self.assertAlmostEqual(known["performance"]["drawdown"],100/11)
        dividend=fact("event",days[2],dict(type="dividend",per_unit=".1"),public=days[1])
        gaps=view([*daily,indexed,dividend],estimates=True)
        self.assertAlmostEqual(gaps["performance"]["fund"],15.5)
        self.assertTrue(gaps["performance"]["fund_estimated"])
        self.assertAlmostEqual(gaps["performance"]["drawdown"],0)
        self.assertEqual(gaps["performance"]["benchmark"],3)
        dividend["data"]["deferred_reinvestment"]=True
        deferred=view([*daily,indexed,dividend],estimates=True)
        self.assertIsNone(deferred["performance"]["fund"])
        self.assertIn("再投资",deferred["rows"][2]["return_issue"])
        del dividend["data"]["deferred_reinvestment"]
        for f in daily:
            f["data"].pop("benchmark")
        corrected=fact("event",days[2],dict(type="dividend",per_unit=".1",reinvest_nav=1,correction=True),public=END)
        full=view([*daily,indexed,dividend,corrected],estimates=True)
        self.assertAlmostEqual(full["performance"]["fund"],15.5)
        self.assertEqual(full["performance"]["drawdown"],0)
        self.assertIsNone(full["performance"]["benchmark"])
        self.assertIsNone(full["performance"]["difference"])
        # 正式再投资指数能直接连接首尾，但中间缺点不能据此给出完整回撤。
        daily[0]["data"]["total_return_index"]=10
        daily[-1]["data"]["total_return_index"]=12
        del daily[1]["data"]["nav"]
        direct=view([*daily,indexed,dividend],estimates=True)["performance"]
        self.assertEqual((direct["fund"],direct["fund_estimated"],direct["drawdown"]),(20,False,None))
        index_only=view([fact("daily",d,dict(benchmark=100+i)) for i,d in enumerate(days)],estimates=True)
        self.assertEqual((index_only["performance"]["fund"],index_only["performance"]["benchmark"]),(None,3))
        missing_start=project(dict(FUND,listed_on=DAYS[0]),DAYS[0],
                              [fact("daily",d,dict(total_return_index=100+i)) for i,d in enumerate(days)],
                              JOB, today=date(2026,12,7), estimates=True)
        self.assertEqual(len(missing_start["rows"]),60)
        self.assertIsNone(missing_start["performance"]["drawdown"])

    def test_unlocated_payout_needs_a_matching_completed_distribution(self):
        from pmi.market_data.etf_query.payouts import _statement, payout_bounds
        days=DAYS[-6:]
        missing=dict(fact("notice",days[1],{"title":"合成基金分红公告"}),source="https://www.sse.com.cn/payout.pdf")
        reported=dict(fact("event",days[3],{"type":"dividend","per_unit":"1"},public=days[-1]),
                      source="https://www.sse.com.cn/annual.pdf#page=12")
        self.assertEqual(payout_bounds([missing]),{})
        self.assertEqual(payout_bounds([reported,missing]),{missing["source"]:(days[3], True)})
        data=[fact("daily",on,dict(nav=2,shares=100)) for on in days]
        receipt=period(days[0],days[-1])
        out=view([*data,missing,reported,receipt],estimates=True)
        self.assertEqual(out["rows"][3]["fund_return"],50)
        self.assertTrue(out["rows"][3]["return_estimated"])
        unlocated=view([*data,missing,receipt],estimates=True)
        self.assertIsNone(unlocated["performance"]["fund"])
        self.assertIsNone(out["rows"][-1]["return_issue"])
        self.assertEqual(out["rows"][-1]["flow"],0)
        self.assertEqual(_statement("本基金本报告期实施利润分配1次"),(True,set()))
        self.assertEqual(_statement("本基金于2026年7月15日进行分配，每10份派发红利。")[1],{"2026-07-15"})
        self.assertFalse(_statement("本基金计划于2026年7月15日进行分配。")[1])

    def test_result_without_effective_date_protects_prior_session_and_correction_moves_once(self):
        days = DAYS[-5:]
        shares = [fact("daily",d,dict(nav=2,shares=100)) for d in days]
        terminal = fact("notice",days[3],{"title":"关于样本交易型开放式指数证券投资基金份额合并结果的公告"})
        history = dict(period(days[0],days[0]),public=days[0])
        history["data"]["basis"]="report"
        out=view([*shares,history,terminal],estimates=True)
        self.assertIsNone(out["rows"][2]["change"])
        self.assertEqual(out["rows"][2]["raw_change"],0)
        self.assertEqual(out["rows"][-1]["change"],0)
        raw="基金代码510300。更正前：份额合并日为2026年12月1日。更正后：份额合并日为2026年12月2日。基金份额合并比例为0.5。"
        on, new=notice_event(raw,"510300","基金份额合并结果的更正公告")
        self.assertEqual((on,new["replaces_date"]),("2026-12-02","2026-12-01"))
        first=fact("event",new["replaces_date"],dict(type="split",factor=2))
        fixed=fact("event",on,new,public=days[-1])
        old_view=view([*shares,first,fixed],as_of=days[-2],estimates=True)
        now=view([*shares,first,fixed],estimates=True)
        self.assertEqual(next(r["change"] for r in old_view["rows"] if r["date"]==first["date"]),-100)
        self.assertEqual(next(r["change"] for r in now["rows"] if r["date"]==first["date"]),0)
        self.assertEqual(next(r["change"] for r in now["rows"] if r["date"]==on),50)
