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
                return json.dumps(dict(sqlId=ANN,pageHelp=dict(pageNo=1,pageCount=0,pageSize=100,total=0),result=[])).encode()
            raise StockError("fixture_failure","合成断线")

        with tempfile.TemporaryDirectory() as t, patch("pmi.market_data.etf_query.daily.sync", return_value=()):
            store=StockRepository(initialize(Path(t).resolve()))
            job=dict(start="2026-11-19",end=END,clicked=END+"T18:30:00+08:00")
            for batch,_ in OfficialSources()._collect(store,FUND,job,[],Event(),get):
                records=[r for r in batch if r["kind"]=="share_review"]
                if records:
                    with store.transaction() as c:
                        oid=Originals(store.db).put(batch.raw,media_type(batch.raw)) if batch.raw else None
                        append_facts(c,FUND["id"],records,END,oid)
            with store.db.read() as c:
                reviews=read_facts(store,c,FUND["id"])
            self.assertEqual([(r["date"],r["data"]["status"]) for r in reviews],
                             [("2026-12-01","checked"),("2026-11-19","failed")])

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
        titles = ["样本基金管理有限公司关于旗下基金投资关联方承销期内承销证券的公告",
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
