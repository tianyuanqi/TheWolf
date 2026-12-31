"""交易所、F10 与管理人只喂合成数据，不打开任何工作库。"""

import json
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

from pmi.sources import disclosures, exchange, f10, https, mairui, managers, run
from pmi.sources.fields import Invalid, ShortPage

from test_sources import A, B, SID, SourceCase

ETF = "159123.SZ"
SH_ETF = "510123.SH"
SH_LINK = "https://www.sse.com.cn/disclosure/fund/announcement/a.pdf"
SZ_PATH = "/disc/disk03/finalpage/2024-01-03/a.pdf"


def sz(catalog, tab, columns, row):
    meta = dict(catalogid=catalog, tabkey=tab, cols=columns, pageno=1, recordcount=1, pagecount=1, pagesize=30)
    return [dict(metadata=meta, data=[row])]


class ExchangeTests(SourceCase):
    def test_sz_daily_indented_labels_and_safe_failure(self):
        # 1803_sczm 的 tab1 有实体缩进且 recordcount 为 0，tab2 为空。金额为合成值。
        cols = dict(lbmc="证券类别", cjje="成交金额<br>(亿元)")
        meta = dict(catalogid="1803_sczm", tabkey="tab1", recordcount=0, subname=str(A), cols=cols)
        indent = "&nbsp;" * 6
        rows = [dict(lbmc="股票", cjje="99"), dict(lbmc=indent + "主板A股", cjje="1.23"),
                dict(lbmc=indent + "主板B股", cjje="20"), dict(lbmc=indent + "创业板A股", cjje="2.00")]
        tabs = [dict(metadata=meta, data=rows), dict(metadata=dict(meta, tabkey="tab2", subname=""), data=[])]
        req = exchange.turnover("SZ", A)
        self.fetch(req, tabs)
        self.assertEqual(self.rows("market_turnover")[0]["amount_yuan"], "323000000.00")
        rows.append(dict(lbmc="secret?token=private"))
        rows.append(rows[1])
        for _ in range(2):
            reason = self.fetch(req, tabs, expected="failed").reason
            self.assertIn("主板A股、主板B股", reason)
            self.assertNotIn("secret", reason)
            self.assertNotIn("private", reason)
            del rows[3:]

    @patch("pmi.sources.core.HTTPSConnection")
    def test_bse_daily_public_headers_and_redacted_redirect(self, connection):
        req = exchange.turnover("BJ", A)
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 302
        path = "/marketStatController/dailyReport.do"
        for location, visible in (("https://user:secret@www.bse.cn" + path + "?token=private#secret", path),
                                  ("/private/secret?token=secret", "/…")):
            response.getheader.return_value = location
            reason = run(self.root, req, https).reason
            self.assertEqual(reason, f"来源返回 HTTP 302（跳转至 www.bse.cn{visible}）")
        self.assertEqual(conn.request.call_count, 2)
        args = conn.request.call_args.args
        self.assertEqual(args[:3], ("GET", path + "?HQJSRQ=20240102", None))
        self.assertEqual(args[3], {"Referer": "https://www.bse.cn/static/statisticdata.html",
                                  "User-Agent": "TheWolf/0.1", "Accept": "application/json",
                                  "Accept-Encoding": "identity"})
        # 按官网 null(...)、日期、类别和量额字段构造，数值及股票行均为合成样本。
        response.status = 200
        response.getheader.return_value = None
        rows = [dict(xxzrlx=k, rq="20240102", hqcjje=12.34, hqcjsl=2) for k in ("XJX", "X", "M", "C", "B", "2")]
        response.read.return_value = b"null(" + json.dumps(rows).encode() + b")"
        self.assertEqual(run(self.root, req, https).status, "succeeded")
        self.assertEqual(self.rows("market_turnover")[0]["amount_yuan"], "12.34")

    def test_sz_includes_sme_board_only_before_merge(self):
        before, after = date(2021, 4, 2), date(2021, 4, 6)
        cols = dict(lbmc="证券类别", cjje="成交金额<br>(亿元)")

        def report(on, *labels):
            meta = dict(catalogid="1803_sczm", tabkey="tab1", subname=on.isoformat(), cols=cols)
            rows = [dict(lbmc="主板A股", cjje="3.00"), dict(lbmc="创业板" if on == before else "创业板A股", cjje="2"),
                    dict(lbmc="主板B股", cjje="50")]
            return [dict(metadata=meta, data=rows + [dict(lbmc=label, cjje="1.23") for label in labels])]

        req = exchange.turnover("SZ", before)
        for label in ("中小板", "中小企业板", "中小板A股", "中小企业板A股"):
            self.fetch(req, report(before, label))
        self.fetch(req, report(before), expected="failed")
        self.fetch(req, report(before, "中小板", "中小企业板"), expected="failed")
        self.fetch(exchange.turnover("SZ", after), report(after, "中小板"))
        rows = self.rows("market_turnover")
        self.assertEqual([(r["as_of_date"], r["amount_yuan"]) for r in rows],
                         [("2021-04-02", "623000000.00"), ("2021-04-06", "500000000.00")])

    def test_shanghai_price_and_shares(self):
        req = exchange.etf_history(SH_ETF, A, B)
        row = dict(code="510123", begin=0, end=1, total=100, kline=[[20240102, 1, 2, "0.9", 2, 100, "186.00"]])
        self.fetch(req, row)
        self.fetch(req, dict(row, end=2), expected="failed")
        share = exchange.shares(SH_ETF, A)
        data = dict(SEC_CODE="510123", STAT_DATE="2024-01-02", TOT_VOL="1.2345")
        self.fetch(share, dict(sqlId=exchange.SCALE, result=[data]))
        self.fetch(share, dict(sqlId=exchange.SCALE, result=[dict(data, SEC_CODE="999999")]), expected="failed")
        price, shares = self.rows("etf_daily_fact")
        self.assertEqual((price["volume_shares"], price["amount_yuan"], price["reference_price"]), ("100", "186.00", None))
        self.assertEqual(shares["total_shares"], "12345.0000")
        self.assertFalse(self.rows("quota_usage"))

    def test_shenzhen_1815_two_routes_units_and_reference(self):
        header = dict(code="基金代码", t="交易日期", o="开盘", h="最高", l="最低", c="今收", v="成交量<br>（万份）",
                      a="成交金额(万元)", pc="前收盘价(元)")
        row = dict(code="159123", t="2024-01-02", o="1", h="2", l="0.9", c="1.5", v="1,002", a="1234", pc="1.11")
        for archive, route in ((False, "1815_stock_snapshot"), (True, "1815_stock")):
            req = exchange.etf_history(ETF, A, B, archive=archive)
            self.assertIn(route, req.url)
            self.fetch(req, sz(route, "tab2", header, row))
            self.fetch(req, sz(route, "tab2", dict(header, a="成交金额"), row), expected="failed")
        price = self.rows("etf_daily_fact")[0]
        self.assertEqual((price["volume_shares"], price["amount_yuan"], price["reference_price"]),
                         ("10020000", "12340000", "1.11"))
        data = sz("scsj_fund_jjgm", "tab1", dict(code="代码", t="统计日期", s="规模(万份)"), dict(row, s="1.002"))
        self.fetch(exchange.shares(ETF, A), data)
        self.assertEqual(self.rows("etf_daily_fact", "kind='shares'")[0]["total_shares"], "10020.000")
        self.fetch(exchange.shares(ETF, B), data, expected="failed")

    def test_three_market_turnover_filters_and_date(self):
        sse = [dict(TRADE_DATE=20240102, PRODUCT_CODE=k, TRADE_AMT=v)
               for k, v in (("01", "1.22"), ("03", "2.78"), ("02", "99"))]
        self.fetch(exchange.turnover("SH", A), dict(result=sse))
        self.fetch(exchange.turnover("SH", A), dict(result=sse[1:]), expected="failed")
        cols = dict(lbmc="证券类别", cjje="成交金额<br>(亿元)")
        rows = [dict(lbmc=k, cjje=v) for k, v in (("主板A股", "3.00"), ("创业板A股", "2"), ("基金", "10"))]
        meta = dict(catalogid="1803_sczm", tabkey="tab1", subname="2024-01-02", cols=cols)
        self.fetch(exchange.turnover("SZ", A), [dict(metadata=meta, data=rows)])
        self.fetch(exchange.turnover("SZ", B), [dict(metadata=meta, data=rows)], expected="failed")
        bj = b'null([{"xxzrlx":"2","rq":"20240102","hqcjje":"23.10"},{"xxzrlx":"1","rq":"20240102","hqcjje":20}])'
        self.fetch(exchange.turnover("BJ", A), bj)
        self.fetch(exchange.turnover("BJ", B), bj, expected="failed")
        self.assertEqual({r["market"]: r["amount_yuan"] for r in self.rows("market_turnover")},
                         {"BJ": "23.10", "SH": "400000000.00", "SZ": "500000000.00"})
        self.assertFalse(self.rows("quota_usage"))


class F10Tests(SourceCase):
    def test_industry_url_encodings_and_peer_referer(self):
        req = f10.industry(SID)
        self.assertEqual(req.url, "https://basic.10jqka.com.cn/000012/field.html")
        self.assertEqual(f10.peers(SID, "丙", "market_value").referer, req.url)
        html = """<title>合成(000012)</title><p class="threecate">三级行业分类：甲--乙--丙（共1家）</p>
        <table id="hy3_table_1"><tr><td>000012</td></tr></table>"""
        for encoding in ("utf-8-sig", "gbk", "gb18030"):
            with self.subTest(encoding=encoding):
                page = html.replace("甲", "𠀀" if encoding == "gb18030" else "甲")
                self.assertEqual(f10.FieldPage(page.encode(encoding)).title, "合成(000012)")
                self.fetch(req, page.encode(encoding))
        self.assertEqual({r["item"] for r in self.rows("stock_supplement")}, {"甲 / 乙 / 丙", "𠀀 / 乙 / 丙"})
        self.assertIn("解码", self.fetch(req, b"\xff", expected="failed").reason)

    def test_peer_detail_needs_owner_and_unique_codes_not_matching_total(self):
        req = f10.peers(SID, "合成行业", "market_value")
        owner = dict(code=SID[:6], market_id=33, rank=2, value="100")
        other = dict(code="600123", market_id=17, rank=1, value="200")
        delisted = dict(code="600696", market_id=19, rank=None, value=None)
        hk_edge = dict(code="06979", market_id=177, rank=3, value="50")
        unknown_mid = dict(code="888888", market_id=999, rank=4, value="40")
        rank = dict(index=dict(key="market_value", unit="元"), industry=dict(name="合成行业", total=12, median_value="135"),
                    that=owner, detail=[owner, other, delisted, hk_edge, unknown_mid], version=dict(that=dict(name="2024-01-02")))
        doc = dict(status_code=0, data=dict(rank=rank))
        self.fetch(req, doc)
        items = {r["item"] for r in self.rows("stock_supplement") if r["metric"] == "market_value"}
        # 保留本股、沪深正常股与沪市退市股(19)，跳过港股与未登记市场码，不阻断整批且保留原排名与中位数
        self.assertEqual(items, {SID, "600123.SH", "600696.SH"})
        self.assertEqual(len(self.rows("stock_supplement")), 7)
        for invalid in ([other], [owner, other, other], [owner, owner]):
            rank["detail"] = invalid
            self.fetch(req, doc, expected="failed")
        self.assertEqual(len(self.rows("original_object")), 1)

    def test_business_dimensions_and_eastmoney(self):
        income = dict(index_id="income", index_value="1.25", index_unit="万元", index_currency="CNY", account="0.30")
        elim = dict(index_id="income", index_value="-0.10", index_unit="万元", index_currency="CNY", account="-0.02")
        items = [dict(product_name="分项", level=1, index_analysis_list=[income]),
                 dict(product_name="内部抵销", level=1, index_analysis_list=[elim])]
        frame = dict(time="2023-12-31", product_index_item_list=items)
        doc = dict(status_code=0, data=[dict(analysis_type=k, time_operate_index_item_list=[frame])
                                       for k in ("product", "industry", "area")])
        period = A.replace(year=2023, month=12, day=31)
        self.fetch(f10.business(SID, period), doc)
        values = self.rows("stock_supplement", "metric='income' AND item='分项'")
        self.assertEqual({r["kind"] for r in values}, {"industry", "product", "region"})
        self.assertEqual({r["value"] for r in values}, {"12500.00"})
        ratios = self.rows("stock_supplement", "metric='ratio'")
        self.assertEqual({r["item"] for r in ratios}, {"分项"})
        self.assertEqual({r["value"] for r in ratios}, {"30.00"})
        income["index_currency"] = "USD"
        self.fetch(f10.business(SID, period), doc, expected="failed")
        em = dict(REPORT_DATE="2023-12-31 00:00:00", SECUCODE=SID, SECURITY_CODE=SID[:6],
                  MAINOP_TYPE=1, ITEM_NAME="行业", MAIN_BUSINESS_INCOME="10", MBI_RATIO="0.43")
        self.fetch(f10.business(SID, period, eastmoney=True), dict(zygcfx=[em]))
        em_rows = {r["metric"]: r["value"] for r in self.rows("stock_supplement", "source='eastmoney.business'")}
        self.assertEqual(em_rows, {"income": "10", "ratio": "43.00"})

    def test_membership_and_all_six_metrics(self):
        html = """<title>合成(000012)</title><p class="threecate">三级行业分类：甲--乙--丙（共1家）</p>
        <a targ="hy3_1">2023-12-31</a><table id="hy3_table_1"><tr><td>000012</td><td>合成</td></tr></table>"""
        self.fetch(f10.industry(SID), html.encode())
        owner = dict(code=SID[:6], market_id=33, name="合成", rank=1, value="12.345")
        group = dict(name="丙Ⅲ", total=1, median_value="12.345")
        for metric, (_, unit) in f10.METRICS.items():
            req = f10.peers(SID, "丙", metric)
            rank = dict(index=dict(key=metric, unit=unit), industry=group, that=owner, detail=[owner],
                        version=dict(that=dict(id="2023-12-31", name="2024-01-02")))
            self.fetch(req, dict(status_code=0, data=dict(rank=rank)))
        self.assertEqual(len(self.rows("stock_supplement", "kind='peers'")), 18)
        rank["index"]["unit"] = "元"
        self.fetch(req, dict(status_code=0, data=dict(rank=rank)), expected="failed")
        self.assertFalse(self.rows("quota_usage"))


class ManagerTests(SourceCase):
    def test_no_request_if_main_complete_and_fill_only_missing_field(self):
        self.fetch(mairui.nav(ETF, A, B), [dict(t=20240102, dwjz=1, ljjz=2), dict(t=20240103, dwjz=2)])
        self.assertIsNone(managers.gap(self.root, ETF, A, "southern"))
        req = managers.gap(self.root, ETF, B, "southern")
        row = dict(fdate_ex="2024-01-03", fdate="20240103", fundCode=ETF[:6], fundNav=7, ljfundNav="2.222")
        info = dict(pageNum=1, pageSize=31, size=1, total=88, isLastPage=True, hasNextPage=False, list=[row])
        self.fetch(req, dict(code="ETS-5BP00000", data=dict(jjjzList=info)))
        self.assertIsNone(managers.gap(self.root, ETF, B, "southern"))
        row["fundCode"] = "000000"
        self.fetch(req, dict(code="ETS-5BP00000", data=dict(jjjzList=info)), expected="failed")
        extra, = self.rows("etf_daily_fact", "source='southern.nav'")
        self.assertEqual((extra["unit_nav"], extra["cumulative_nav"]), (None, "2.222"))
        main, = self.rows("etf_daily_fact", "source='mairui.jj.lsjz' AND as_of_date='2024-01-03'")
        self.assertEqual(main["unit_nav"], "2")
        self.assertEqual(sum(r["used"] for r in self.rows("quota_usage")), 1)

    def test_harvest_identity_and_huatai_and_huaxia(self):
        with self.assertRaisesRegex(Invalid, "嘉实产品页"):
            managers.gap(self.root, ETF, A, "harvest")
        page = b'<h2 id="product_title">Test (159123)</h2><input id="product_id" value="333">'
        self.fetch(managers.harvest_product(ETF), page)
        req = managers.gap(self.root, ETF, A, "harvest")
        self.assertIn(b"product_id=333", req.body)
        data = dict(nav_date="2024-01-02", product_id="333", fundcode=ETF[:6], relate_price="1.01",
                    cumulative_net=2, money_type="人民币元")
        self.fetch(req, dict(error_no=0, results=[dict(totalRows=1, numPerPage=20, totalPages=1, currentPage=1, data=[data])]))
        self.assertEqual(self.rows("etf_daily_fact")[0]["currency"], "CNY")
        huatai = dict(totalCount=1, totalPage=1, isHb=False, currentPage=1,
                      dataList=[dict(fundcode=ETF[:6], date="2024-01-02", netvalue=1, totalnetvalue=2)])
        req = managers.gap(self.root, ETF, A, "huatai_pb")
        self.assertIsNone(req.body)
        self.assertIn("from=2024-01-02&to=2024-01-02", req.url)
        self.fetch(req, huatai)
        html = """<input id="fundcode" value="159123"><input id="beginDate" value="2024-01-02">
        <input id="endDate" value="2024-01-02"><script>let totalPage='1'; let currentPage='1';</script>
        <table id="hoverBox1"><tr><th>净值日期</th><th>单位净值(元)</th><th>累计净值</th></tr></table>
        <table id="hoverBox1_1"><tr><td>2024-01-02</td><td>1.01</td><td>2</td></tr></table>"""
        self.fetch(managers.gap(self.root, ETF, A, "huaxia"), html.encode())
        self.assertEqual(len(self.rows("etf_daily_fact")), 3)
        self.assertFalse(self.rows("quota_usage"))


class DisclosureTests(SourceCase):
    def test_sz_only_splits_a_valid_short_page_in_a_multi_day_window(self):
        req = disclosures.notices(SID, A, B, etf=False)
        self.assertEqual(json.loads(req.body)["pageSize"], 50)
        valid = dict(announceCount=51, pageNum=1, pageSize=50, data=[])
        with self.assertRaises(ShortPage):
            list(req.parse(json.dumps(valid).encode(), None))
        for doc in (dict(valid, pageNum=2), dict(valid, pageSize=100), dict(valid, announceCount=-1),
                    dict(valid, announceCount=True), dict(valid, announceCount=1.5), dict(valid, data=None)):
            with self.assertRaises(Invalid) as error:
                list(req.parse(json.dumps(doc).encode(), None))
            self.assertNotIsInstance(error.exception, ShortPage)
        for blocked in (disclosures.notices(SID, A, A, etf=False),
                        disclosures.notices(SID, A, B, etf=False, depth=disclosures.MAX_SPLIT_DEPTH)):
            with self.assertRaises(Invalid) as error:
                list(blocked.parse(json.dumps(valid).encode(), None))
            self.assertNotIsInstance(error.exception, ShortPage)

    def test_two_exchanges_formal_links_and_no_stock_pdf(self):
        meta = dict(pageNo=1, pageSize=100, total=1)
        row = dict(SECURITY_CODE="510123", SSEDATE="2024-01-03", TITLE="2023年年度报告", URL=SH_LINK)
        self.fetch(disclosures.notices(SH_ETF, A, B, etf=True), dict(sqlId=disclosures.SH_ANN, pageHelp=meta, result=[row]))
        row.update(SECURITY_CODE="600123", URL="/disclosure/listedinfo/announcement/a.pdf")
        req = disclosures.notices("600123.SH", A, B, etf=False)
        self.fetch(req, b"wolfStockReports(" + json.dumps(dict(pageHelp=meta, result=[row])).encode() + b");")
        row = dict(secCode=[SID[:6]], publishTime="2024-01-02 18:00:00", title="2023年第三季度报告", attachPath=SZ_PATH)
        req = disclosures.notices(SID, A, B, etf=False)
        self.assertIn(b"listedNotice_disc", req.body)
        self.fetch(req, dict(announceCount=1, data=[row]))
        for link in ("https://wrong.invalid/a.pdf", "/../a.pdf"):
            self.fetch(req, dict(announceCount=1, data=[dict(row, attachPath=link)]), expected="failed")
        self.fetch(req, dict(announceCount=2, data=[row]), expected="failed")
        values = self.rows("stock_finance_fact")
        self.assertEqual({r["as_of_date"] for r in values}, {"2023-09-30", "2023-12-31"})
        self.assertTrue(any(r["published_at"].startswith("2024-01-02T18:00") for r in values))
        self.assertTrue(all(r["disclosure_url"].startswith("https://") for r in values))
        self.assertEqual(len(self.rows("original_object")), 3)

    @patch("pmi.sources.disclosures.pdfplumber.open")
    def test_etf_pdf_code_period_and_profile(self, opened):
        pages = []
        for text, cells in (("2023年12月31日", None),
                            ("2.1 基金基本情况", [["基金主代码", SH_ETF[:6]], ["基金名称", "合成基金"]]),
                            ("4.1 股票投资", [["排名", "股票代码", "股票名称", "公允价值(万元)", "占基金净值比例"],
                                          ["1", "600123", "合成公司", "2.50", "5%"]])):
            page = MagicMock(width=100)
            page.extract_text.return_value = page.crop.return_value.extract_text.return_value = text
            table = MagicMock(bbox=(0, 20, 90, 60))
            table.extract.return_value = cells
            page.find_tables.return_value = [table] if cells else []
            pages.append(page)
        opened.return_value.__enter__.return_value.pages = pages
        req = disclosures.report(SH_ETF, A.replace(year=2023, month=12, day=31), B, SH_LINK)
        self.fetch(req, b"%PDF-synthetic")
        self.assertIn("合成基金", {r["text_value"] for r in self.rows("etf_report_fact")})
        position, = self.rows("etf_report_fact", "kind='positions' AND metric='amount'")
        self.assertEqual((position["value"], position["unit"]), ("25000.00", "元"))
        self.assertEqual(position["disclosure_url"], SH_LINK + "#page=3")
        self.fetch(disclosures.report(SH_ETF, A, B, SH_LINK), b"%PDF-invalid", expected="failed")

    @patch("pmi.sources.disclosures.pdfplumber.open")
    def test_conversion_requires_original_ratio(self, opened):
        page = MagicMock()
        opened.return_value.__enter__.return_value.pages = [page]
        req = disclosures.conversion(SH_ETF, B, SH_LINK)
        page.extract_text.return_value = "交易代码：510123，折算基准日为2024年1月2日，折算比例为1.2300。"
        self.fetch(req, b"%PDF-test")
        self.assertEqual(self.rows("etf_daily_fact")[0]["conversion_ratio"], "1.2300")
        for text in ("折算比例待公布", "折算比例为1:2", "折算比例为10%"):
            page.extract_text.return_value = "交易代码：510123，折算基准日为2024年1月2日，" + text
            self.fetch(req, b"%PDF-uncertain", expected="failed")
        self.assertEqual(len(self.rows("original_object")), 1)


class IndependentPackages(unittest.TestCase):
    def test_all_store_and_source_modules_import_without_old_package(self):
        # 全新解释器防止其他测试预载旧包，导入所有模块时明确禁用旧包。
        check = """
import importlib, pkgutil, sys
sys.path.insert(0, sys.argv[1])
sys.modules["pmi.market_data"] = None
from pmi import store, sources
for package in (store, sources):
    for info in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        importlib.import_module(info.name)
"""
        src = Path(__file__).resolve().parents[1] / "src"
        subprocess.run([sys.executable, "-I", "-B", "-c", check, str(src)], check=True)
