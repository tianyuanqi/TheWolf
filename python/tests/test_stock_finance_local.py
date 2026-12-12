"""单股财务同步、版本重放与股息率。仅用临时 SQLite 和合成来源回执。"""

from contextlib import closing
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from pmi.market_data.storage.database import digest
from pmi.market_data.stock_lookup.archived_ratios import with_archived_ratios
from pmi.market_data.stock_lookup.dividends import combine_dividends, dividend_records, dividend_yield
from pmi.market_data.stock_lookup.exchange_capital import METHOD
from pmi.market_data.stock_lookup.finance_results import (
    apply_comparatives, close_reports, current_reports, join_reports, projection, released_inputs,
)
from pmi.market_data.stock_lookup.mairui_finance import finance_editions, selected_receipt
from pmi.market_data.stock_lookup.research_finance import Report
from pmi.market_data.stock_lookup.structured_service import StructuredStockLookup
from sqlite_fixture import initialize

SID = "600123.SH"
D = "2026-10-28"


def filing(end, public, clock="12:00:00", title="财报"):
    return dict(stock_id=SID, issuer="合成公司", period_end=end, published_at=public,
                published_time=public+"T"+clock+"+08:00", title=title,
                evidence="https://www.sse.com.cn/test/"+end+"/"+public, kind="annual" if end.endswith("12-31") else "finance")


def source(end, public, value):
    return dict(jzrq=end, plrq=public, gsmgsyzzdjlr=value, yyzsr=value+1, yysr=value, yycb=60, jlr=value)


class LocalFinanceTest(TestCase):
    def test_same_day_notice_only_invalidates_the_released_version_when_public(self):
        end = "2025-12-31"
        original = filing(end, D, "09:00:00", "年报")
        tables = {"income": json.dumps([source(end, D, 100)])}
        saved = finance_editions(SID, [original], tables, D, issuer="合成公司")
        later = dict(filing(end, D, "18:00:00", "年报更正公告"), issue="更正全文待核", evidence="notice")
        links = [later, original]
        unbound = finance_editions(SID, links, tables, D, issuer="合成公司")
        future = finance_editions(SID, [dict(later, issue="")], tables, D)
        visible, known = released_inputs(saved + unbound + future, links, D + "T14:00:00+08:00")
        self.assertEqual((visible, known), (saved, [original]))
        self.assertEqual(current_reports(visible, known, D)[end].field("parent").value, 100)
        wrong = deepcopy(saved)
        wrong[0]["supplement"]["stock_id"] = "600999.SH"
        self.assertIsNone(current_reports(wrong, known, D)[end].field("parent").value)
        self.assertEqual(close_reports(saved + unbound, links, D)[end].field("parent").value, 100)
        for correction, at_close in ((later, 100), (dict(later, published_time=None), 100),
                                     (dict(later, published_time=D+"T15:00:00+08:00"), None)):
            with self.subTest(correction=correction):
                known = [original, correction]
                self.assertEqual(close_reports(saved + unbound, known, D)[end].field("parent").value, at_close)
                self.assertIsNone(current_reports(saved + unbound, known, D)[end].field("parent").value)
                self.assertIsNone(close_reports(saved + unbound, known, "2026-10-29")[end].field("parent").value)

    def test_same_day_corrections_need_ordered_full_reports_and_matching_fields(self):
        end = "2025-12-31"
        first = filing(end, D, "09:00:00", "年报")
        noon = dict(filing(end, D, "12:00:00", "年报（修订版）"), evidence="z")
        late = dict(filing(end, D, "16:00:00", "年报（更正后）"), evidence="a")
        links = [late, first, noon]
        tables = {"income": json.dumps([source(end, D, 999)])}
        columns = [dict(stock_id=SID, period=end, target_period=end, published=D, reference=link["evidence"],
                        table="利润表", column="本年", scope="合并", currency="CNY", unit="元",
                        kind="facts", field="parent", value=value)
                   for link, value in ((first, 100), (noon, 90), (late, 80))]
        rows = finance_editions(SID, links, tables, D, issuer="合成公司", statement_columns=columns)
        self.assertEqual(close_reports(rows, links, D)[end].field("parent").value, 90)
        self.assertEqual(current_reports(rows, links, D)[end].field("parent").value, 80)
        self.assertIsNone(current_reports(rows, links, D)[end].field("sales").value)
        self.assertEqual(close_reports(rows, links, "2026-10-29")[end].field("parent").value, 80)
        for other in (dict(noon, published_time=first["published_time"]), dict(noon, published_time=None),
                      dict(noon, title="年报")):
            self.assertIsNone(current_reports(rows, [first, other], D)[end].field("parent").value)
        missing = finance_editions(SID, links, tables, D, issuer="合成公司", statement_columns=columns[:2])
        self.assertIsNone(current_reports(missing, links, D)[end].field("parent").value)

    def test_same_day_replay_keeps_trend_and_all_valuation_bases_on_one_edition(self):
        end = "2025-12-31"
        first = filing(end, D, "09:00:00", "年报")
        late = dict(filing(end, D, "18:00:00", "年报（更正版）"), evidence="correction")
        def edition(link, profit):
            tables = {"income": json.dumps([dict(source(end, D, profit), yysr=profit*2)]),
                      "balance": json.dumps([dict(jzrq=end, plrq=D, gsmgdqsyhj=profit*3)])}
            return finance_editions(SID, [link], tables, D)

        with TemporaryDirectory() as temp, closing(StructuredStockLookup(
                initialize(Path(temp).resolve(), activity=False), None)) as app:
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c, "catalog", dict(stocks=[dict(id=SID, name="合成公司", market="SH", code=SID[:6])]))
                app.store.write(c, "api-job:"+SID, dict(request_id="one", requests=0, as_of=D,
                    materials=[dict(kind=k, state="ready", note=None) for k in ("finance","annual","interim")]))
                app.store.write(c, "api-prices:"+SID, dict(data=dict(price_type="不复权", rows=[
                    dict(date=D, open="12", high="12", low="12", close="12", volume="100", amount="1200")])))
                app.store.write(c, "api-total-shares:"+SID+":"+D, dict(method=METHOD, stock_id=SID, date=D,
                    shares=100, proof="合成交易所股本", sources=[{"object_id":"local"}]))

            def check(as_of, profit):
                view = app.research(SID, as_of=as_of)
                trend = view["finance"][-1]
                cards = view["valuation"]["items"]
                self.assertEqual((trend["ttm_parent"], trend["ttm_sales"]), (str(profit), str(profit*2)))
                self.assertEqual([i["base"] for i in cards], [str(profit*n) for n in (1, 3, 2)])
                self.assertEqual([Decimal(i["value"]) for i in cards], [Decimal(1200)/(profit*n) for n in (1, 3, 2)])

            app._publish_finance(SID, "one", edition(first, 100), [first], None, None, partial=False)
            check(D, 100)
            app._publish_finance(SID, "one", [], [late], None, None, partial=True)
            pending = app.research(SID)
            self.assertTrue(any(gap["period"] == end and "待核" in gap["reason"] for gap in pending["finance_gaps"]))
            self.assertEqual([i["base"] for i in pending["valuation"]["items"]], [None]*3)
            check(D, 100)
            app._publish_finance(SID, "one", edition(late, 80), [late], None, None, partial=False)
            with patch("pmi.market_data.stock_lookup.structured_view.projection", side_effect=AssertionError):
                check(None, 80)
                check(D, 100)

    def test_research_profile_marks_estimate_only_for_clients_that_can_display_it(self):
        from pmi.api import _dispatch_stock
        payload = dict(valuation={}, finance=[dict(
            metrics=[dict(key="roe",quarter="3.99",quarter_method="估算",quarter_proof="月份及利润",quarter_reason="")],
            quarter_series=[dict(quarter=1,key="roe",value="2.53",method="披露",proof="一季报",reason="")])])
        boundary = Mock()
        boundary.config.market_data.stock_lookup.research.side_effect = lambda *args, **kwargs: deepcopy(payload)
        for supports_method in (True,False):
            paths = dict(stock_id=SID,finance_profile=True,structured_profile=True,quarter_series=True,roe_profile=supports_method)
            result = json.loads(_dispatch_stock(boundary, "stockResearch", paths, {}).body)["finance"][0]
            point = result["metrics"][0]
            self.assertEqual(point["quarter"], "3.99" if supports_method else None)
            self.assertEqual(point.get("quarter_method"), "估算" if supports_method else None)
            self.assertEqual(result["quarter_series"][0]["value"], "2.53")
            self.assertEqual(result["quarter_series"][0].get("method"), "披露" if supports_method else None)

    def test_profit_correction_cannot_reuse_old_roe_denominator(self):
        dates = ("2025-03-31","2025-06-30")
        def version(end, published, values, quarter=None):
            def cells(items):
                return {k:dict(value=str(v),proof=k) for k,v in items.items()}
            return Report(dict(date=end,published_at=published,values=[],sha256=digest([end,published,values])),
                          dict(stock_id=SID,basis="合并",facts=cells(values),quarter=cells(quarter or {})))
        first = version(dates[0],"2025-04-20",dict(parent=10,roe=2))
        half = version(dates[1],"2025-08-20",dict(parent=40,roe=6))
        def revised(values):
            new = join_reports(half,version(dates[1],"2025-09-20",values))
            row = projection({dates[0]:first,dates[1]:new})["history"][-1]
            return next(m for m in row["metrics"] if m["key"]=="roe")
        self.assertIsNone(revised(dict(parent=50))["quarter"])
        self.assertEqual(revised(dict(parent=50,roe=6))["quarter_method"],"估算")
        self.assertEqual(revised(dict(parent=50,weighted_equity=800))["quarter_method"],"估算")

    def test_incompatible_reported_roe_columns_are_not_published_as_single_quarter(self):
        end, public = "2025-06-30","2025-08-20"
        link=filing(end,public)
        cell=dict(stock_id=SID,period=end,published=public,reference=link["evidence"],scope="合并",currency="CNY",
                  unit="%",table="财务指标",target_period=end,kind="quarter",field="roe",value="10")
        for column in ("净资产收益率（年化）","扣非后加权净资产收益率","摊薄净资产收益率","本报告期","年初至本期末"):
            with self.subTest(column=column):
                e, = finance_editions(SID,[link],dict(income=json.dumps([source(end,public,20)])),D,
                                      issuer="合成公司",statement_columns=[dict(cell,column=column)])
                self.assertNotIn("roe",e["supplement"].get("quarter",{}))

    def test_stored_quarter_roe_precedes_estimate_and_checks_edition(self):
        q1, h1, q3 = "2026-03-31", "2026-06-30", "2026-09-30"
        pubs = ("2026-04-20", "2026-08-20", D)
        data = [source(d, p, v) for d, p, v in zip((q1,h1,q3),pubs,(15,45,90))]
        indices = [dict(jzrq=r["jzrq"], plrq=r["plrq"], jqjzcsyl=v) for r,v in zip(data,(3,8,15))]
        tables = {"income":json.dumps(data), "pershareindex":json.dumps(indices)}
        link = filing(q3, D)
        editions = finance_editions(SID, [], tables, D, issuer="合成公司")
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            directory = root / SID
            (directory / "research").mkdir(parents=True)
            sha = digest("合成财报")
            archived = {"stock_id":SID, "period":q3, "published":D, "version":sha,
                        "facts":{k:{"value":v,"proof":"合成财报累计栏"} for k,v in (("roe","15"),("parent","90"))},
                        "quarter":{"roe":{"value":"7.25","proof":"p.2 本报告期（7—9月）"}}}
            def store_extract():
                (directory / "research" / (sha+".json")).write_text(json.dumps({"report":archived,"digest":digest(archived)}))
            store_extract()
            raw = json.dumps(dict(stock_id=SID,kind="finance",rows=[dict(date=q3,published_at=D,sha256=sha,evidence=link["evidence"])])).encode()
            (directory/"finance.json").write_bytes(raw)
            (directory/"plan.json").write_text(json.dumps(dict(stock_id=SID,parts=dict(finance=dict(file="finance.json",sha256=sha256(raw).hexdigest())))))
            merged = with_archived_ratios(root, SID, editions)
            self.assertNotIn("quarter", editions[-1]["supplement"])
            result = projection(current_reports(merged, [], D))
            q2_result, q3_result = (result["quarters"][end]["roe"] for end in (h1,q3))
            self.assertEqual(q2_result["method"], "估算")
            self.assertEqual((q3_result["value"],q3_result["method"]), ("7.25","披露"))
            self.assertEqual({r[0] for r in q2_result["inputs"]}, {q1,h1})
            earlier_point = next(p for p in result["history"][-1]["quarter_series"] if (p["quarter"],p["key"])==(2,"roe"))
            self.assertEqual((earlier_point["value"],earlier_point["method"]),(q2_result["value"],"估算"))
            self.assertEqual(with_archived_ratios(root, SID, merged), merged)
            for field,value in (("published","2026-10-27"), ("stock_id","600999.SH")):
                original = archived[field]
                archived[field] = value
                store_extract()
                self.assertEqual(with_archived_ratios(root, SID, editions), editions)
                archived[field] = original
            archived["facts"]["parent"]["value"] = "99"
            store_extract()
            self.assertEqual(with_archived_ratios(root, SID, editions), editions)

    def test_asof_and_current_use_transactionally_published_results(self):
        periods = [("2025-09-30","2025-10-20",70), ("2025-12-31","2026-03-20",100),
                   ("2026-06-30","2026-08-20",50), ("2026-09-30","2026-10-26",80)]
        links = [filing(p,d) for p,d,_ in periods]
        raw = [source(*r) for r in periods]
        revised = filing("2026-09-30",D,"18:00:00","三季报更正")
        bars = [dict(date=d,open="11",high="11",low="11",close="11",volume="100",amount="1100") for d in (D,"2026-10-29")]
        with TemporaryDirectory(dir="/private/tmp") as root, closing(StructuredStockLookup(initialize(Path(root),activity=False),None)) as app:
            def write(key, val):
                with app.store.transaction() as c:
                    app.store.write(c,key,val)
            with app.store.transaction() as c:
                app.store.ensure_domain(c)
                app.store.write(c,"catalog", dict(app.store.catalog_data(c),stocks=[dict(id=SID,name="合成公司",market="SH",code=SID[:6],pinyin=None)]))
            write("api-job:"+SID,dict(request_id="one",requests=0,materials=[dict(kind=k,state="ready",note=None) for k in ("finance","annual","interim")],as_of=D))
            def quote(rows):
                write("api-prices:"+SID,{"data":dict(rows=rows,price_type="不复权")})
                for bar in rows:
                    write("api-total-shares:"+SID+":"+bar["date"],dict(method=METHOD,stock_id=SID,date=bar["date"],shares=105,
                          proof="合成交易所股本",sources=[{"object_id":"local"}]))
            def publish():
                all_editions=finance_editions(SID,links,{"income":json.dumps(raw)},D,issuer="合成公司")
                app._publish_finance(SID,"one",all_editions,links,None,None,partial=False)
            quote(bars[:1])
            publish()
            self.assertEqual(Decimal(app.research(SID)["valuation"]["items"][0]["value"]),Decimal("10.5"))
            links.append(revised)
            raw.append(source("2026-09-30",D,75))
            from datetime import datetime
            with patch("pmi.market_data.stock_lookup.structured_service.datetime", wraps=datetime) as clock:
                clock.now.return_value=datetime.fromisoformat(D+"T14:00:00+08:00")
                publish()
                self.assertEqual(app.research(SID)["finance"][-1]["ttm_parent"],"110")
            with patch("pmi.market_data.stock_lookup.structured_service.publish_results",side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    publish()
            self.assertEqual(app.research(SID)["finance"][-1]["ttm_parent"],"110")
            publish()
            with app.store.db.read() as c:
                log=app.store.read(c,"api-finance-observations:"+SID)
                manifest=app.store.read(c,"api-finance-results:"+SID)
            publish()
            with app.store.db.read() as c:
                self.assertEqual(log,app.store.read(c,"api-finance-observations:"+SID))
                self.assertEqual(manifest,app.store.read(c,"api-finance-results:"+SID))
            with (patch.object(app,"_financial_tables",side_effect=AssertionError),
                  patch.object(app.store,"write",side_effect=AssertionError),
                  patch("pmi.market_data.stock_lookup.structured_view.projection",side_effect=AssertionError),
                  patch("pmi.market_data.stock_lookup.research_valuation.trailing",side_effect=AssertionError)):
                for cutoff,profit,pe,quarter in ((None,"105",11,"25"),(D,"110",Decimal("10.5"),"30")):
                    view=app.research(SID,as_of=cutoff,quarter_series=True)
                    trend=view["finance"][-1]
                    self.assertEqual(trend["ttm_parent"],profit)
                    self.assertEqual(next(m for m in trend["metrics"] if m["key"]=="parent")["quarter"],quarter)
                    self.assertEqual((view["valuation"]["items"][0]["base"],Decimal(view["valuation"]["items"][0]["value"])),(profit,pe))
            quote(bars)
            self.assertEqual(Decimal(app.research(SID,as_of="2026-10-29")["valuation"]["items"][0]["value"]),11)

    def test_disclosed_inputs_missing_fields_and_comparatives(self):
        seq=[("03-31","04-20",20),("06-30","08-20",50),("09-30","10-20",80),("12-31","03-20",120)]
        rows=[source("2025-"+end,("2026-" if n==120 else "2025-")+pub,n) for end,pub,n in seq]
        links=[filing(r["jzrq"],r["plrq"]) for r in rows]
        cash=[dict(jzrq=r["jzrq"],plrq=r["plrq"],jyhdcsdxjlxj=n) for r,n in zip(rows,(100,150))]
        cap=[dict(bdrq=r["jzrq"],plrq=r["plrq"],zgb=n,xsltgf=0,ysltag=n) for r,n in zip(rows,(100,125))]
        def material(items, **extras):
            e=finance_editions(SID,links,dict(income=json.dumps(items),cashflow=json.dumps(cash),capital=json.dumps(cap)),
                               D,issuer="合成公司",**extras)
            reports={i["row"]["date"]:Report(i["row"],i["supplement"]) for i in e}
            return projection(apply_comparatives(reports))
        m=material(rows)
        def metric(row,key):return next(r for r in row["metrics"] if r["key"]==key)
        self.assertEqual([metric(r,"parent")["quarter"] for r in m["history"]],["20","30","30","40"])
        self.assertEqual(Decimal(metric(m["history"][1],"cash_ps")["quarter"]),Decimal(".40"))
        self.assertIsNone(metric(m["history"][1],"eps")["quarter"])
        sparse=material([rows[0],rows[2]])["history"][-1]
        self.assertIsNone(metric(sparse,"parent")["quarter"])
        self.assertIsNone(next(r for r in sparse["quarter_series"] if r["key"]=="parent" and r["quarter"]==2)["value"])
        third=links[2]
        cell=dict(stock_id=SID,period=third["period_end"],published=third["published_at"],reference=third["evidence"],
                  scope="合并",currency="CNY",unit="元",table="正式合并表",column="当季",target_period=third["period_end"],
                  kind="quarter",field="parent",value="25")
        revised=material([rows[0],rows[2]],statement_columns=[cell])["history"][-1]
        self.assertEqual(next(r for r in revised["quarter_series"] if r["key"]=="parent" and r["quarter"]==2)["value"],"35")
        comparative=dict(cell,period=rows[-1]["jzrq"],published=rows[-1]["plrq"],reference=links[-1]["evidence"],
                         kind="prior",column="调整后上年同期",target_period="2024-12-31",value="95")
        self.assertEqual(material(rows,statement_columns=[comparative])["history"][0]["ttm_parent"],"95")
        raw, rejected=selected_receipt(json.dumps([None,{"jzrq":"bad"},dict(rows[0],jzrq="20250331",plrq="",irrelevant=2),
                                                   dict(rows[1],stock_id="000000.SZ")]),"income",SID)
        self.assertEqual(rejected,3)
        self.assertNotIn("irrelevant",raw)
        edition,=finance_editions(SID,[],{"income":raw},D,issuer="合成公司")
        self.assertEqual((edition["row"]["published_at"],edition["supplement"]["facts"]["parent"]["value"]),("","20"))

    def test_weak_disclosure_dates_keep_unaffected_source_fields(self):
        end="2025-12-31"
        tables={"income":json.dumps([source(end,"2026-04-20",100)]),
                "balance":json.dumps([dict(jzrq=end,plrq="2026-04-21",gsmgdqsyhj=555)])}
        ed=finance_editions(SID,[],tables,D,issuer="合成公司")
        report=current_reports(ed,[],D)[end]
        self.assertEqual([report.field(k).value for k in ("parent","sales","parent_equity")],[100,100,555])
        self.assertEqual((report.ordinary_equity().value, report.ordinary_equity().method), (555, "估算"))
        self.assertEqual(report.field_published("parent"),"2026-04-20")
        self.assertEqual(report.field_published("parent_equity"),"2026-04-21")

    def test_disputed_revised_quarter_drops_old_direct_value(self):
        end="2026-06-30"
        links=[filing(end,d) for d in ("2026-08-01","2026-08-05")]
        rows=[source(end,f["published_at"],50) for f in links]
        columns=[dict(stock_id=SID,period=end,target_period=end,published=links[i]["published_at"],
                 reference=links[i]["evidence"],table="合并表",column="单季",scope="合并",currency="CNY",unit="元",
                 kind="quarter",field="parent",value=v) for i,v in ((0,30),(1,31),(1,32))]
        ed=finance_editions(SID,links,{"income":json.dumps(rows)},D,issuer="合成公司",statement_columns=columns)
        report=current_reports(ed,links,D)[end]
        self.assertNotIn("parent",report.direct)
        q=next(r for r in projection({end:report})["history"][0]["metrics"] if r["key"]=="parent")
        self.assertEqual(q["value"],"50")
        self.assertIsNone(q["quarter"])

    def test_unique_missing_quarter_supports_ttm_without_annual_total(self):
        fields=lambda **items:{k:dict(value=str(v),proof=k) for k,v in items.items()}
        def r(end, direct,**values):
            return Report(dict(date=end,published_at=end,values=[]),
                          dict(stock_id=SID,basis=["合并","CNY"],facts=fields(**values),quarter=fields(**direct)))
        for key,card in (("parent","pe"),("sales","ps")):
            reports=[r("2025-12-31",{key:40}),r("2026-03-31",{},**{key:20}),r("2026-09-30",{key:25},**{key:80})]
            result=projection({x.period:x for x in reports})
            self.assertEqual(result["bases"]["2026-09-30"][card]["value"],"120")

    def test_later_original_correction_supersedes_older_comparative(self):
        rows=[source("2025-09-30","2025-10-20",70),source("2025-12-31","2026-03-20",100),
              source("2026-09-30","2026-10-26",80),source("2025-09-30","2026-11-10",60)]
        links=[filing(r["jzrq"],r["plrq"]) for r in rows]
        columns=[dict(stock_id=SID,period="2026-09-30",target_period="2025-09-30",published="2026-10-26",
                      reference=links[2]["evidence"],table="合并表",column="上年同期",scope="合并",currency="CNY",
                      unit="元",kind="prior",field=k,value="70") for k in ("parent","sales")]
        for stop,amount in (("2026-10-26",110),("2026-11-10",120)):
            ed=finance_editions(SID,links,{"income":json.dumps(rows)},stop,issuer="合成公司",statement_columns=columns)
            reports=apply_comparatives({e["row"]["date"]:Report(e["row"],e["supplement"]) for e in ed})
            latest=projection(reports)["history"][-1]
            self.assertEqual((latest["ttm_parent"],latest["ttm_sales"]),(str(amount),str(amount)))
            if amount==120:
                self.assertEqual(Decimal(next(m["yoy"] for m in latest["metrics"] if m["key"]=="parent")).quantize(Decimal(".01")),Decimal("33.33"))

    def test_dividend_window_cash_split_zero_and_missing_coverage(self):
        end="2026-10-28"
        def coverage(kind,events):
            return dict(stock_id=SID,market="A",currency="CNY",complete=True,start="2025-10-28",end=end,published=end,
                        reference="交易所完整事件清单",kind=kind,events=events)
        def event(k,d,**fields):
            return dict(id=k,ex=d,reference="实施公告"+k,**fields)
        a,b="2026-03-12","2026-09-01"
        cash=[event("a",a,cash_per_ten=2),event("b",b,cash_per_ten=3),event("edge","2025-10-28",cash_per_ten=10)]
        def calculate(entries,raw=()):
            rec=dividend_records(SID,[json.dumps(raw)],entries,end)
            return dividend_yield(combine_dividends(rec,rec),end,"10")
        empty=coverage("adjustments",[])
        self.assertIsNone(calculate([])["value"])
        self.assertIsNone(calculate([coverage("cash",[])])["value"])
        self.assertEqual(Decimal(calculate([coverage("cash",[]),empty])["value"]),0)
        for excluded in (dict(status="proposal"),dict(distribution_type="优先股")):
            self.assertEqual(Decimal(calculate([coverage("cash",[dict(cash[0],**excluded)]),empty])["value"]),0)
        for state in (dict(complete=False),dict(coverage="partial"),dict(complete=None)):
            self.assertIsNone(calculate([dict(coverage("cash",[]),**state),empty])["value"])
        receipts=[dict(sdate="2026-02-01",rdate="2025-12-31",line="已实施",cdate=a,send="2",give="0",change="0"),
                  dict(sdate="2026-10-25",rdate="2026-09-30",line="预案",cdate="",send="8")]
        self.assertEqual(Decimal(calculate([coverage("cash",cash),empty],receipts)["value"]),5)
        self.assertEqual(Decimal(calculate([coverage("cash",cash),coverage("adjustments",[event("a",a,factor=2)])])["value"]),4)

    def test_undated_figure_is_blocked_by_unverified_correction(self):
        period = "2025-12-31"
        tables = {"income": json.dumps([source(period, "", 10)])}
        editions = finance_editions(SID, [], tables, D, issuer="合成公司")
        self.assertEqual(current_reports(editions, [], D)[period].field("parent").value, 10)
        correction = filing(period, "2026-04-25", title="年报勘误")
        report = current_reports(editions, [correction], D)[period]
        self.assertIsNone(report.field("parent").value)
        self.assertEqual(report.published, "2026-04-25")

    def test_provider_publication_without_link_and_partial_valuation_use_the_close_date(self):
        from pmi.market_data.stock_lookup.finance_results import close_reports
        from pmi.market_data.stock_lookup.research_finance import Figure
        from pmi.market_data.stock_lookup.research_valuation import valuation

        period, first, revised = "2025-12-31","2026-04-20","2026-04-23"
        def income(public, profit):
            return dict(jzrq=period,plrq=public,gsmgsyzzdjlr=profit,jbmgsy="0.126")
        tables=dict(income=json.dumps([income(first,10),income(revised,12)]),
                    pershareindex=json.dumps([dict(jzrq=period,plrq=first,jbmgsy="0.13")]))
        editions=finance_editions(SID,[],tables,revised,issuer="合成公司")
        self.assertFalse(close_reports(editions,[],first))
        for on,expected in (("2026-04-21",10),(revised,10),("2026-04-24",12)):
            known=close_reports(editions,[],on)
            report=known[period]
            self.assertEqual(report.field("parent").value,expected)
            self.assertEqual(report.field("eps").value,Decimal("0.126"))
            v=valuation({"daily":[dict(end=on,close="2")]},known,[],None,
                        issued=Figure(Decimal(60),"合成股本"))
            self.assertEqual(v["cap"],"120")
            self.assertEqual([r["value"] for r in v["items"]],[str(120//expected),None,None])
        original = editions[0]
        supplement = deepcopy(original["supplement"])
        precise=supplement["facts"].pop("eps")
        other=dict(precise,table="pershareindex",value="0.13")
        supplement["conflicts"]={"eps":[precise,other]}
        self.assertEqual(Report(original["row"],supplement).field("eps").value,Decimal("0.126"))
        other["value"]="0.19"
        self.assertIsNone(Report(original["row"],supplement).field("eps").value)
        missing=filing(period,"2026-04-25",title="年报更正")
        self.assertIsNone(close_reports(editions,[missing],"2026-04-26")[period].field("parent").value)
