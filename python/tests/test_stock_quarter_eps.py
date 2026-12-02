"""单季基本 EPS，按手动同步的结构化凭据入口构造合成报告。"""

from copy import deepcopy
from decimal import Decimal
import json
from unittest import TestCase
from unittest.mock import patch

from pmi.market_data.stock_lookup.archived_ratios import merge_ratio_cells
from pmi.market_data.stock_lookup.eps_filing import monthly_note
from pmi.market_data.stock_lookup.finance_results import current_reports, projection, report_set
from pmi.market_data.stock_lookup.mairui_finance import combine_editions, finance_editions
from test_stock_finance_local import D, SID, filing, source


FIRST = filing("2025-03-31", "2025-04-24")
HALF = filing("2025-06-30", "2025-08-21")


def column(link, key, value, kind="facts", **options):
    period = link["period_end"]
    unit = {"ordinary":"元", "eps":"元/股", "roe":"%"}.get(key, "股")
    return dict(stock_id=SID, period=period, target_period=period, published=link["published_at"],
                reference=link["evidence"], scope="合并", currency="CNY", table="每股收益附注",
                column=options.pop("column", "本期累计" if kind=="facts" else "本季"),
                kind=kind, field=key, value=value, unit=options.pop("unit", unit), **options)


def editions(columns, *, checks=(), links=(FIRST, HALF)):
    income = [source(f["period_end"], f["published_at"], 50) for f in links]
    return finance_editions(SID, links, {"income":json.dumps(income)}, D, issuer="合成公司",
                            statement_columns=columns, share_checks=checks)


def quarter(rows, links=(FIRST, HALF), *, at_close=None, period=HALF["period_end"]):
    reports = (report_set(rows, links, at_close) if at_close else current_reports(rows, links, D))
    return next(v for r in projection(reports)["history"] if r["period"]==period for v in r["metrics"] if v["key"]=="eps")


def interval(start, end, value, mode="days", field="eps_outstanding"):
    return column(HALF, field, value, "eps_shares", start=start, end=end, share_basis="原股数", weighting=mode)


def reports_with_capital(changes, columns=(), *, links=(FIRST,HALF), profits=(100,300), eps=(), treasury=None, **tables):
    capital = [dict(bdrq=date,plrq=date,zgb=count,xsltgf=0,ysltag=count) for date,count in changes]
    income = [source(f["period_end"], f["published_at"], n) for f,n in zip(links,profits)]
    for row, value in zip(income, eps):
        row["jbmgsy"] = value
    if treasury is not None:
        tables["balance"] = json.dumps([dict(jzrq=r["jzrq"],plrq=r["plrq"],j_kcg=treasury) for r in income])
    tables.setdefault("capital", json.dumps(capital))
    tables.setdefault("income", json.dumps(income))
    return finance_editions(SID,links,tables,D,
                            issuer="合成公司",statement_columns=columns)


def note_lines(*, profit=300, opening=1000, bonus=0, issued=0, months=0, weighted=1000, eps=".3000"):
    return ["项目 序号 本期数",f"归属于公司普通股股东的净利润 A {profit}",f"期初股份总数 D {opening}",
            f"因公积金转增股本或股票股利分配等增加股份数 E {bonus}",f"发行新股或债转股等增加股份数 F {issued}",
            f"增加股份次月起至报告期期末的累计月数 G {months}","报告期月份数 K 6",
            f"发行在外的普通股加权平均数 L=D+E+F×G/K-H×I/K-J {weighted}",f"基本每股收益 M=A/L {eps}"]


class QuarterEpsTest(TestCase):
    def setUp(self):
        self.profits = [column(FIRST,"ordinary",100), column(HALF,"ordinary",300)]

    def test_stable_capital_estimate_requires_both_bounds_and_consistent_profit(self):
        ends = [("2025-03-31",1000),("2025-06-30",1000)]
        result = quarter(reports_with_capital(ends))
        self.assertEqual((result["quarter"],result["quarter_method"]),("0.2","估算"))
        for field in (column(FIRST,"ordinary",80),column(HALF,"ordinary",280),column(FIRST,"treasury_shares",5)):
            self.assertIsNone(quarter(reports_with_capital(ends,[field]))["quarter"])
        self.assertIsNone(quarter(reports_with_capital(ends[1:]))["quarter"])
        moving = reports_with_capital([*ends,("2025-05-07",1100)])
        self.assertIsNone(quarter(combine_editions(moving,reports_with_capital(ends),partial=True))["quarter"])
        changed = reports_with_capital(ends)
        changed[-1]["supplement"]["eps_basis"] = {"weighted_changed":True}
        self.assertIsNone(quarter(changed)["quarter"])

    def test_stock_repurchase_amount_does_not_supply_a_share_count(self):
        rows = reports_with_capital([("2025-03-31",1000),("2025-06-30",1000)])
        rows[-1]["supplement"]["facts"]["treasury_amount"] = dict(value="500",unit="元",proof="库存股账面金额")
        result = quarter(rows)
        self.assertIsNone(result["quarter"])
        self.assertIn("库存股金额", result["quarter_reason"])

    def test_repurchase_estimate_checks_both_reports_at_disclosed_precision(self):
        ends = [("2024-12-31",1000), ("2025-03-31",1000), ("2025-06-30",1000)]
        def estimate(profits, eps, columns=()):
            return quarter(reports_with_capital(ends,columns,profits=profits,eps=eps,treasury=50))
        point = estimate((41,103), (".04",".1"))
        self.assertEqual((point["quarter"],point["quarter_method"]), ("0.062","估算"))
        for value in ("0.04", "0.10", FIRST["period_end"], HALF["period_end"]):
            self.assertIn(value, point["quarter_proof"])
        for profits, eps, end in (((41,103),(".05",".1"),FIRST), ((41,108),(".04",".1"),HALF),
                                 ((41,103),(".0410",".1000"),HALF)):
            point = estimate(profits, eps)
            self.assertIsNone(point["quarter"])
            self.assertIn(end["period_end"], point["quarter_reason"])
            self.assertIn("不符", point["quarter_reason"])
        self.assertEqual(estimate((41,41),(".04",".04"))["quarter"], "0")
        self.assertEqual(estimate((-41,-103),("-.04","-.10"))["quarter"], "-0.062")
        point = estimate((41,108),(".04",".1"),[column(HALF,"eps","0.075","quarter")])
        self.assertEqual((point["quarter"],point["quarter_method"]), ("0.075","披露"))

    def test_moving_capital_uses_effective_dates_and_keeps_input_versions(self):
        events = [("2024-12-31",1000), ("2025-03-31",1000), ("2025-05-01",1500), ("2025-06-30",1500)]
        for cols, eps, average in (([], ".26", Decimal(1000*30 + 1500*61)/91),
                                   ([column(FIRST,"weighted_shares",1000,weighting="months")], ".28", Decimal(3500)/3)):
            rows = reports_with_capital(events, cols, eps=(".10",eps))
            point = quarter(rows)
            self.assertEqual((Decimal(point["quarter"]),point["quarter_method"]), (Decimal(200)/average,"估算"))
            self.assertIn("2025-05-01", point["quarter_proof"])
            inputs = projection(current_reports(rows,[FIRST,HALF],D))["quarters"][HALF["period_end"]]["eps"]["inputs"]
            self.assertTrue({(f["period_end"],k) for f in (FIRST,HALF) for k in ("eps","parent","eps_capital")}
                            <= {(p,k) for p,version,k in inputs if version})

    def test_estimate_rejects_inconsistent_or_missing_share_records(self):
        ends = [("2024-12-31",1000), ("2025-03-31",1000), ("2025-06-30",1000)]
        rows = reports_with_capital(ends, eps=(".10",".30"), treasury=5)
        for missing_day in (0,1,2):
            partial = deepcopy(rows)
            del partial[-1]["supplement"]["eps_capital"][missing_day]
            self.assertIsNone(quarter(partial)["quarter"])
        for extra in (dict(day="2025-03-31",published="2025-04-01",shares="900"),
                      dict(day="2025-02-01",published="2025-02-01",shares="900")):
            partial = deepcopy(rows)
            partial[-1]["supplement"]["eps_capital"].append(extra)
            self.assertIsNone(quarter(partial)["quarter"])
        late = deepcopy(rows)
        late[0]["supplement"]["eps_capital"][0]["published"] = "2025-05-01"
        self.assertIsNone(quarter(late)["quarter"])
        for cols in ([column(HALF,"ordinary",290)], [column(HALF,"treasury_shares",20)],
                     [column(HALF,"weighted_shares",900)], [column(HALF,"preferred_equity",10,unit="元")]):
            self.assertIsNone(quarter(reports_with_capital(ends,cols,eps=(".10",".30"),treasury=5))["quarter"])

    def test_known_stock_dividend_blocks_gross_capital_estimate_as_of_announcement(self):
        ends = [("2024-12-31",1000), ("2025-03-31",1000), ("2025-06-30",1000)]
        raw = dict(sdate="2025-05-03", cdate="2025-06-04", line="实施", give=5, change="-")
        for change, expected in (({}, None), ({"sdate":"2025-09-03"}, "0.2"), ({"line":"预案"},"0.2")):
            rows = reports_with_capital(ends,eps=(".10",".30"),treasury=50,dividends=json.dumps([dict(raw,**change)]))
            self.assertEqual(quarter(rows)["quarter"], expected)
        after_close = dict(raw, cdate="2025-07-04",sdate="2025-06-10")
        rows = reports_with_capital(ends,eps=(".10",".20"),dividends=json.dumps([after_close]))
        self.assertIsNone(quarter(rows)["quarter"])

        later = filing("2026-06-30","2026-08-18")
        links = (FIRST, HALF, later)
        comparable = dict(column(later,"eps",".00","prior",column="上年同期送转追溯调整后"),
                          target_period=HALF["period_end"])
        for treasury in (None,10):
            rows = reports_with_capital(ends,[comparable],links=links,profits=(1,3,3),eps=(".00",".00",".00"),treasury=treasury)
            self.assertIsNone(quarter(rows,links)["quarter"])
            self.assertIsNotNone(quarter(rows,links,at_close="2025-08-22")["quarter"])

    def test_undated_share_change_must_have_a_matching_dated_record(self):
        points = [dict(bdrq=d,plrq=d,zgb=1000,xsltgf=0,ysltag=1000)
                  for d in ("2024-12-31","2025-03-31","2025-06-30")]
        unknown = dict(bdrq="2025-05-10",plrq=None,zgb=3000,xsltgf=0,ysltag=3000)
        for treasury in (None,10):
            rows = reports_with_capital([],eps=(".10",".30"),treasury=treasury,capital=json.dumps([*points,unknown]))
            self.assertIsNone(quarter(rows)["quarter"])
        duplicate = dict(points[-1],plrq=None)
        self.assertEqual(quarter(reports_with_capital([],eps=(".1",".3"),treasury=10,
                         capital=json.dumps([*points,duplicate])))["quarter"], "0.2")

    def test_later_dated_capital_correction_is_replayable_on_retry(self):
        def point(effective, published, count):
            return dict(bdrq=effective,plrq=published,zgb=count,xsltgf=0,ysltag=count)
        base = [point(d,d,1000) for d in ("2024-12-31","2025-03-31")]
        old = [*base,point("2025-05-01","2025-05-01",1500),point("2025-06-30","2025-07-01",1500)]
        fix = [point("2025-05-01","2025-06-05",1600),point("2025-06-30","2025-07-15",1600)]
        def from_rows(events):
            return reports_with_capital([],eps=(".10",".25"),treasury=10,capital=json.dumps(events))
        earlier = from_rows(old)
        fresh = from_rows([*old,*fix])
        self.assertIsNone(quarter(earlier)["quarter"])
        expected = quarter(fresh)
        self.assertEqual(Decimal(expected["quarter"]).quantize(Decimal(".0001")), Decimal(".1426"))
        for rows in (combine_editions(earlier,fresh,partial=False),combine_editions(fresh,earlier,partial=True)):
            self.assertEqual(quarter(rows)["quarter"], expected["quarter"])
        conflict = from_rows([*old,*fix,point("2025-05-01","2025-06-05",1550)])
        self.assertIsNone(quarter(conflict)["quarter"])

    def test_same_edition_keeps_the_finest_eps_precision_in_either_order(self):
        points = [("2024-12-31",1000), ("2025-03-31",1000), ("2025-06-30",1000)]
        q1 = dict(source(FIRST["period_end"],FIRST["published_at"],41),jbmgsy=".04")
        h1 = dict(source(HALF["period_end"],HALF["published_at"],103),jbmgsy=".1")
        fine = dict(h1,jbmgsy=".1000")
        def rows(income, index=()):
            return reports_with_capital(points,treasury=10,income=income,pershareindex=json.dumps(index))
        raw = json.dumps([q1,h1])
        precise = json.dumps([q1,fine])
        for editions in (rows([raw,precise]), rows([precise,raw]), rows(raw,[fine]), rows(precise,[h1]),
                         combine_editions(rows(raw),rows(precise),partial=False),
                         combine_editions(rows(precise),rows(raw),partial=False)):
            self.assertEqual(editions[-1]["supplement"]["facts"]["eps"]["value"], "0.1000")
            self.assertIsNone(quarter(editions)["quarter"])
        conflict = rows(raw,[dict(fine,jbmgsy=".20")])
        self.assertIn("eps",conflict[-1]["supplement"]["conflicts"])
        self.assertIsNone(quarter(conflict)["quarter"])

    def test_monthly_issuance_note_agrees_with_moving_capital(self):
        events = [("2024-12-31",1000),("2025-03-31",1000),("2025-05-10",1600),("2025-06-30",1600)]
        cols = [column(HALF,"weighted_shares",1100,weighting="months")]
        rows = reports_with_capital(events,cols,eps=(".10",".2727"))
        note = monthly_note(note_lines(issued=600,months=1,weighted=1100,eps="0.2727"),
                            6,Decimal(".2727"),Decimal(300))
        filing = dict(version="同版半年报",published=HALF["published_at"],reference=HALF["evidence"],
                      parent={"value":"300","proof":"归母"},note=dict(note,page="p.20",ordinary_only=""))
        rows[-1]["supplement"]["eps_filing"] = filing
        point = quarter(rows)
        self.assertEqual((Decimal(point["quarter"]),point["quarter_method"]), (Decimal(200)/1200,"估算"))
        self.assertIn("p.20", point["quarter_proof"])

    def test_monthly_note_checks_share_units_and_uses_the_disclosed_ordinary_profit(self):
        lines = note_lines(profit=280,eps="0.2800")
        note = monthly_note(lines,6,Decimal(".28"),None,Decimal(1000),Decimal(300))
        self.assertEqual(note["ordinary"],"280")
        self.assertIsNone(monthly_note(lines,6,Decimal(".29"),None,Decimal(1000)))
        scaled = ["金额单位：万元，股数单位：万股",*note_lines(profit=0,eps="0.0000")]
        self.assertEqual(Decimal(monthly_note(scaled,6,Decimal(0),Decimal(0))["weighted"]),10_000_000)
        self.assertIsNone(monthly_note(scaled[1:],6,Decimal(0),Decimal(0)))

    def test_structured_sync_reuses_previously_verified_note_without_opening_pdf(self):
        row = editions([column(HALF,"eps",".05")])[-1]
        archived = dict(date=HALF["period_end"], published_at=HALF["published_at"],
                        sha256="a"*64, evidence=HALF["evidence"])
        report = {"facts": {key:dict(value=value, proof="累计栏")
                            for key,value in (("parent","50"),("eps",".05"))}}
        note = monthly_note(note_lines(profit=50,eps="0.0500"), 6, Decimal(".05"), Decimal(50))
        note.update(page="p.25", ordinary_only="")
        with (patch("pmi.market_data.stock_lookup.archived_ratios.extract_for", return_value=report),
              patch("pmi.market_data.stock_lookup.eps_filing.read_monthly_note", side_effect=AssertionError("打开 PDF"))):
            fresh = merge_ratio_cells("本地结构化资料", SID, row, archived)
            self.assertNotIn("note", fresh["supplement"]["eps_filing"])
            saved = merge_ratio_cells("本地结构化资料", SID, row, archived, saved_filing=dict(note=note))
            self.assertEqual(saved["supplement"]["facts"]["weighted_shares"]["value"], "1000")

    def test_bonus_and_last_month_issue_use_note_and_preserve_reported_q1(self):
        links=(FIRST,HALF)
        cols=[column(FIRST,"eps",".1000"),column(HALF,"eps",".2000")]
        rows=reports_with_capital([],cols,links=links)
        note=monthly_note(note_lines(bonus=500,issued=20,weighted=1500,eps="0.2000"),6,Decimal(".2"),Decimal(300))
        rows[-1]["supplement"]["eps_filing"]=dict(version="半年报指纹",published=HALF["published_at"],
            reference=HALF["evidence"],parent={"value":"300","proof":"归母"},note=dict(note,page="p.15",ordinary_only="本期权益变动表"))
        half=quarter(rows)
        self.assertEqual((Decimal(half["quarter"]),half["quarter_method"]),(Decimal(200)/1500,"复算"))
        self.assertIn("1500",half["quarter_proof"])
        self.assertEqual(quarter(rows,period=FIRST["period_end"])["quarter"],"0.1000")
        rows[-1]["supplement"]["conflicts"]={"facts.weighted_shares":["1500","1600"]}
        self.assertIsNone(quarter(rows)["quarter"])

    def test_full_year_profit_correction_without_original_quarters_cannot_be_mixed(self):
        third=filing("2025-09-30","2025-10-20")
        annual=filing("2025-12-31","2026-03-20")
        revised=filing("2025-12-31","2026-04-20",title="年报利润更正")
        links=(third,annual,revised)
        rows=reports_with_capital([("2025-09-30",1000),("2025-12-31",1000)],links=links,profits=(300,400,450))
        self.assertIsNone(quarter(rows,links,period=annual["period_end"])["quarter"])

    def test_share_adjusted_comparative_keeps_original_q1_but_profit_restatement_updates_it(self):
        later=filing("2026-03-31","2026-04-20")
        links=(FIRST,later)
        cells=[column(FIRST,"eps","0.20"), dict(column(later,"eps","0.10","prior",column="上年同期送转调整后"),
                                                target_period=FIRST["period_end"])]
        point=quarter(editions(cells,links=links),links,period=FIRST["period_end"])
        self.assertEqual((point["value"],point["quarter"],point["quarter_method"]),("0.10","0.20","披露"))
        cells.append(dict(column(later,"parent","60","prior",column="上年同期追溯重述"),
                          unit="元",target_period=FIRST["period_end"]))
        point=quarter(editions(cells,links=links),links,period=FIRST["period_end"])
        self.assertEqual(point["quarter"],"0.10")

    def test_disclosed_cumulative_share_months_days_and_provenance(self):
        profits = [column(FIRST, "ordinary", 1_000_000), column(HALF, "ordinary", 3_000_000)]
        for mode, shares in (("months", Decimal(15_000_000)), ("days", Decimal(12_500_000*181-10_000_000*90)/91)):
            rows = editions([*profits, column(FIRST,"weighted_shares",10_000_000,weighting=mode),
                             column(HALF,"weighted_shares",12_500_000,weighting=mode)])
            point = quarter(rows)
            self.assertEqual(Decimal(point["quarter"]), Decimal(2_000_000)/shares)
            self.assertEqual(point["quarter_method"], "复算")
            inputs = projection(current_reports(rows,[FIRST,HALF],D))["quarters"][HALF["period_end"]]["eps"]["inputs"]
            self.assertEqual({(i[0],i[2]) for i in inputs},
                             {(r["period_end"], k) for r in (FIRST,HALF) for k in ("ordinary","weighted_shares")})
            self.assertIn("加权股数",point["quarter_proof"])

    def test_no_rounded_eps_ending_shares_or_mixed_weighting(self):
        columns = [*self.profits,column(FIRST,"eps",".10"),column(HALF,"eps",".24"),column(HALF,"shares",1500)]
        self.assertIsNone(quarter(editions(columns))["quarter"])
        for first, second in (({},{}), ({"weighting":"months"},{"weighting":"days"}),
                              ({"weighting":"months","share_basis":"转增前"},{"weighting":"months","share_basis":"转增后"})):
            point = quarter(editions([*columns,column(FIRST,"weighted_shares",1000,**first),
                                      column(HALF,"weighted_shares",1250,**second)]))
            self.assertIsNone(point["quarter"])
        self.assertEqual(Decimal(quarter(editions([*columns, column(FIRST,"weighted_shares",1000),
                                                   column(HALF,"weighted_shares",1000)]))["quarter"]), Decimal(".2"))

    def test_complete_daily_events_and_monthly_effective_weight(self):
        for mode, shares in (("days", Decimal(1000*30+1500*61)/91), ("months", Decimal(3500)/3)):
            items = [interval("2025-03-31","2025-04-30",1000,mode),
                     interval("2025-05-01","2025-06-30",1500,mode)]
            self.assertEqual(Decimal(quarter(editions(self.profits+items))["quarter"]), Decimal(200)/shares)
            gap = [dict(items[0],end="2025-04-29"), items[1]]
            self.assertIn("2025-04-30",quarter(editions(self.profits+gap))["quarter_reason"])
            overlap = [dict(items[0],end="2025-05-01"),items[1]]
            self.assertIn("冲突",quarter(editions(self.profits+overlap))["quarter_reason"])

    def test_share_checks_deduct_treasury_and_respect_source_coverage(self):
        def record(a,b,own):
            return dict(start=a,end=b,object_id="股本凭据"+a, record=dict(effective=a,verified_through=b,known_by=a,
                        classes=[{"class":"普通股","market":"A","issued":"1000","treasury":own}],equal_rights=True,proof="回购记录"))
        checks = [record("2025-04-01","2025-05-31","0"),record("2025-06-01","2025-06-30","100")]
        cells = self.profits+[interval("2025-04-01","2025-06-30",None,field="verified_outstanding")]
        base = Decimal(1000*61+900*30)/91
        self.assertEqual(Decimal(quarter(editions(cells,checks=checks))["quarter"]), Decimal(200)/base)
        self.assertIsNone(quarter(editions(self.profits,checks=checks))["quarter"])
        future = deepcopy(checks)
        future[-1]["record"]["known_by"] = "2026-01-01"
        self.assertIsNone(quarter(editions(cells,checks=future))["quarter"])
        self.assertIsNone(quarter(editions(cells,checks=[dict(check,stock_id="000002.SZ") for check in checks]))["quarter"])
        contradictory = deepcopy(checks)
        contradictory[-1]["record"]["classes"][0]["outstanding"] = "1000"
        self.assertIsNone(quarter(editions(cells,checks=contradictory))["quarter"])
        wrong = dict(interval("2025-04-01","2025-06-30",1000),column="期末总股本（含库存股，库存股数未核实）")
        self.assertIsNone(quarter(editions(self.profits+[wrong]))["quarter"])

    def test_constant_entire_quarter_and_later_profit_only_correction(self):
        full = dict(interval("2025-04-01","2025-06-30",1000,"months"),unchanged=True)
        correction = filing(HALF["period_end"],"2025-09-30","18:00:00","半年报利润更正")
        links = [FIRST,HALF,correction]
        rows = editions([*self.profits,full,column(correction,"ordinary",350)],links=links)
        self.assertEqual(Decimal(quarter(rows,links,at_close="2025-09-30")["quarter"]),Decimal(".2"))
        self.assertEqual(Decimal(quarter(rows,links)["quarter"]),Decimal(".25"))

    def test_explicit_month_range_matches_target_quarter(self):
        third = filing("2025-09-30","2025-10-23")
        for label, expected in (("2025年1月至9月",False),("上年同期",False),("第二季度",False),
                                ("2025年7至9月",True),("7月—9月",True),("第三季度",True)):
            rows = editions([column(third,"eps",".2345","quarter",column=label)],links=[third])
            value = quarter(rows,[third],period=third["period_end"])["quarter"]
            self.assertEqual(value is not None,expected,label)
        totals = dict(column(third,"eps",".35"), table="2025年第三季度报告 · 主要会计数据和财务指标")
        self.assertEqual(quarter(editions([totals],links=[third]),[third],period=third["period_end"])["value"], "0.35")

    def test_archived_units_weights_and_profit_match_the_eps_edition(self):
        rows = editions([column(HALF,"eps",".60"),column(HALF,"roe",5),column(HALF,"weighted_shares",1000,"quarter")])
        row = deepcopy(rows[-1])
        row["supplement"]["source_url"] = ""
        archive = {"sha256":"a"*64, "evidence":HALF["evidence"]}
        data = {"facts":{k:{"value":v,"proof":"累计栏"} for k,v in (("parent","50"),("eps",".40"),("roe","5"))},
                "quarter":{"ordinary":{"value":"225","proof":"当季普通股利润"}}}
        def merge():
            with patch("pmi.market_data.stock_lookup.archived_ratios.extract_for",return_value=data):
                return merge_ratio_cells(None,SID,row,archive)
        roe_only = merge()
        self.assertEqual(roe_only["supplement"]["quarter"]["ordinary"]["ratio_scope"],"roe")
        self.assertIsNone(quarter([rows[0],roe_only],[])["quarter"])
        data["facts"]["eps"]["value"] = ".60"
        data["quarter"]["eps"] = {"value":"2","unit":"分/股","proof":"当季基本 EPS"}
        self.assertEqual(quarter([rows[0],merge()],[])["quarter"],"0.225")
        data["quarter"]["weighted_shares"] = {"value":"1000","weighting":"months","proof":"当季加权股数"}
        self.assertEqual(merge()["supplement"]["quarter"]["weighted_shares"]["weighting"],"months")
        row["supplement"]["quarter"]["weighted_shares"]["weighting"] = "days"
        self.assertIn("quarter.weighted_shares",merge()["supplement"]["conflicts"])

    def test_comparative_with_unchanged_share_count_but_revised_weighting(self):
        later = filing("2026-06-30","2026-08-21")
        links = [FIRST,HALF,later]
        comparison = column(later,"weighted_shares",1250,"prior",weighting="days",column="上年同期调整后")
        comparison["target_period"] = HALF["period_end"]
        rows = editions([*self.profits,column(FIRST,"weighted_shares",1000,weighting="months"),
                         column(HALF,"weighted_shares",1250,weighting="months"),column(HALF,"eps",".1333","quarter"),
                         comparison],links=links)
        self.assertIsNone(quarter(rows,links)["quarter"])

    def test_excludes_wrong_quarter_diluted_basis_and_preserves_zero_loss(self):
        for label in ("本报告期", "上半年累计", "第二季度稀释每股收益", "本季扣非基本每股收益"):
            point = quarter(editions([column(HALF,"eps","1","quarter",column=label)]))
            self.assertIsNone(point["quarter"])
        direct = column(HALF,"eps","0","quarter",column="第二季度基本每股收益")
        self.assertEqual(quarter(editions([direct]))["quarter_method"], "披露")
        base = column(HALF,"weighted_shares",100,"quarter")
        for profit in ("100","-50"):
            point = quarter(editions([self.profits[0],column(HALF,"ordinary",profit),base]))
            self.assertEqual(Decimal(point["quarter"]), (Decimal(profit)-100)/100)
        point = quarter(editions([base]))
        self.assertIn("普通股股东利润",point["quarter_reason"])

    def test_restatement_recalculates_and_close_before_release_keeps_old_eps(self):
        correction = filing(HALF["period_end"],"2025-09-30","18:00:00","半年报更正")
        links = [FIRST,HALF,correction]
        cells = [*self.profits, column(FIRST,"weighted_shares",1000,weighting="months"),
                 column(HALF,"weighted_shares",1250,weighting="months"),column(HALF,"eps",".13","quarter"),
                 column(correction,"weighted_shares",1500,weighting="months")]
        rows = editions(cells,links=links)
        self.assertEqual(quarter(rows,links,at_close="2025-09-30")["quarter_method"],"披露")
        self.assertEqual(Decimal(quarter(rows,links)["quarter"]), Decimal(".10"))
        self.assertEqual(quarter(rows,links)["quarter_method"],"复算")
        disputed = editions([*cells[:-1],dict(cells[-1],weighting="days")],links=links)
        self.assertIsNone(quarter(combine_editions(rows,disputed,partial=True),links)["quarter"])
