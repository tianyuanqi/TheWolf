"""手动 ETF 请求与来源版本的隔离回归；所有响应均为本测试构造。"""

import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from uuid import uuid4

from sqlite_fixture import initialize
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.stock_lookup.sources import SHANGHAI
from pmi.market_data.etf_query.download import EtfDownloads, append_facts, has_facts, read_facts, window
from pmi.market_data.etf_query.official import Batch, PCF, fact, official_url, pcf_rows
from pmi.market_data.etf_query.reports import _holder_table, report_period, period_columns, period_value
from decimal import Decimal

SID = "510001.SH"
URL = "https://query.sse.com.cn/commonQuery.do?sqlId=test"


class EtfDownloadTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = StockRepository(initialize(Path(temp.name).resolve()))
        with self.store.transaction() as conn:
            self.store.ensure_domain(conn)
            self.store.write(
                conn,
                "etf-catalog",
                dict(
                    complete=True,
                    updated_at="2026-12-02",
                    as_of="2026-12-02",
                    funds=[dict(id=SID, code=SID[:6], market="SH", name="合成ETF", aliases=[])],
                ),
            )

    def test_first_click_and_repeated_while_running(self):
        entered, release = Event(), Event()

        class Provider:
            calls = 0

            def collect(inner, store, fund, job, rows, stop):
                inner.calls += 1
                entered.set()
                release.wait(3)
                yield Batch(
                    [fact("daily", "2026-12-01", "2026-12-02", URL, {"nav": "2.00"})], b'{"sample":"fixture"}'
                ), ""

        provider = Provider()
        downloads = EtfDownloads(
            self.store,
            lambda: None,
            provider=provider,
            clock=lambda: datetime(2026, 12, 2, 16, tzinfo=SHANGHAI),
        )
        self.addCleanup(downloads.close)
        with self.store.db.read() as c:
            self.assertFalse(has_facts(self.store, c, SID))
        token = str(uuid4())
        self.assertTrue(downloads.start(SID, token)["active"])
        self.assertTrue(entered.wait(2))
        self.assertTrue(downloads.start(SID, str(uuid4()))["active"])
        release.set()
        deadline = monotonic() + 3
        while downloads.status(SID)["active"] and monotonic() < deadline:
            sleep(0.01)
        self.assertEqual(provider.calls, 1)
        self.assertIn("新增 1", downloads.status(SID)["note"])
        with self.store.db.read() as c:
            self.assertEqual(read_facts(self.store, c, SID, "2026-12-01"), [])
            self.assertEqual(read_facts(self.store, c, SID)[0]["data"], {"nav": "2.00"})

    def test_new_fields_revisions_do_not_rewrite_or_duplicate(self):
        def write(data, public, url=URL):
            with self.store.transaction() as c:
                return append_facts(c, SID, [fact("daily", "2026-12-01", public, url, data)], "2026-12-03")

        self.assertEqual(write({"close": "2.10", "volume": "400"}, "2026-12-01"), 1)
        self.assertEqual(write({"close": "2.1", "volume": "400"}, "2026-12-02", URL + "&page=2"), 0)
        self.assertEqual(write({"nav": "2.00"}, "2026-12-02"), 1)
        self.assertEqual(write({"close": "2.20", "volume": "400"}, "2026-12-03"), 1)
        self.assertEqual(write({"close": "2.10", "volume": "400"}, "2026-12-03"), 1)
        self.assertEqual(write({"close": "2.1", "volume": "400"}, "2026-12-03"), 0)
        with self.store.db.read() as c:
            self.assertEqual(len(read_facts(self.store, c, SID, "2026-12-01")), 1)
            rows = read_facts(self.store, c, SID)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]["data"], {"close": "2.10"})

    def test_windows_and_pcf_attribution(self):
        at = datetime(2026, 12, 3, 14, tzinfo=SHANGHAI)
        self.assertEqual(window(at, None), ("2023-12-02", "2026-12-02"))
        self.assertEqual(window(at.replace(hour=15), "2026-08-03"), ("2026-08-03", "2026-12-03"))
        raw = json.dumps(
            {
                "sqlId": PCF,
                "result": [
                    dict(
                        TRADE_CODE=SID[:6],
                        NAV="2.13",
                        NAVPERCU="230000",
                        PRE_TRADING_DAY="20261201",
                        TRADING_DAY="20261202",
                    )
                ],
            }
        ).encode()
        actual = pcf_rows(raw, SID[:6], "2023-12-02", "2026-12-02", "2026-12-02", URL)
        self.assertEqual(
            [(r["date"], r["public"], r["data"]) for r in actual],
            [("2026-12-01", "2026-12-02", {"nav": "2.13"})],
        )
        with self.assertRaises(ValueError):
            pcf_rows(raw, "510520", "2023-12-02", "2026-12-02", "2026-12-02", URL)
        self.assertFalse(official_url("https://www.sse.com.cn.evil.example/quote", SID))
        self.assertFalse(official_url("https://yunhq.sse.com.cn:32042/v1/sh1/dayk/../report", SID))

    def test_holder_inclusion_uses_original_total(self):
        header = ["机构投资者", "个人投资者", "联接基金"]
        rows = [header, ["50", "2", "70", "70", "25", "25", "5", "5"]]
        self.assertEqual(_holder_table(rows, Decimal(100), SID, 35)["institution"], "75")
        rows[-1] = ["50", "2", "75", "75", "25", "25", "5", "5"]
        self.assertEqual(_holder_table(rows, Decimal(100), SID, 35)["institution"], "75")
        simple = [["机构投资者", "个人投资者"], ["50", "2", "75", "75", "—", "—"]]
        self.assertEqual(_holder_table(simple, Decimal(100), SID, 1)["institution"], "75")
        self.assertNotIn("personal", _holder_table(simple, Decimal(100), SID, 1))
        rows[-1] = ["—", "—", "70.00", "70", "24.99", "25", "5.00", "5"]
        self.assertEqual(_holder_table(rows, Decimal("100.00"), SID, 1)["institution_shares"], "75.00")
        rows[-1][4] = "24.00"
        self.assertNotIn("institution_shares", _holder_table(rows, Decimal("100.00"), SID, 1))
        sparse = [["机构投资者","个人投资者"], ["","","10","10","","25.1"]]
        self.assertEqual(_holder_table(sparse, None, SID, 1)["personal"], "25.1")
        base = period_columns(["资产", "附注", "2024年12月31日", "2025年12月31日"], "2025-12-31")
        self.assertEqual(period_value(["净资产合计", "8.5.2", "80", "100"], base), Decimal(100))
        self.assertEqual(period_value(["净资产合计", "8.5.2", "尚未披露", "100"], base), Decimal(100))
        self.assertIsNone(period_value(["净资产合计", "8.5.2", "80", ""], base))
        self.assertIsNone(period_value(["净资产合计", "8.5.2", "80"], base))
        self.assertIsNone(period_value(["净资产合计", "80", "100"], None))
        self.assertEqual(report_period("某基金2026年第3季度报告"), "2026-09-30")

    def test_reordered_report_columns_units_and_listed_share_class(self):
        from pmi.market_data.etf_query.reports import amount_scale, holding_columns, holding_row

        header = ["排 名", "证券名称", "占基金资产净值比例(%)", "股票代码", "公允价值(万元)"]
        table = [[c.replace(" ","") for c in header], ["2", "样本股票", "3.1%", "000123", "1,234.50"]]
        kind, columns = holding_columns(table, "基金期末股票投资明细")
        scale = amount_scale(header[-1], "金额单位：元")
        row = holding_row(table[1], kind, columns, scale, "指数投资", 3)
        self.assertEqual((row["rank"], row["weight"], Decimal(row["amount"])), (2, "3.1", Decimal("12345000")))
        self.assertIsNone(holding_row([*table[1][:-1],"—"], kind, columns, scale, "指数投资", 3)["amount"])
        self.assertIsNone(amount_scale("公允价值(美元)", ""))
        self.assertIsNone(holding_columns([["序号","证券名称","占基金资产净值比例","证券代码"]], "债券投资明细"))
        self.assertEqual(report_period("样本基金２０２５年 年 度 报 告（更新）"), "2025-12-31")
        self.assertEqual(report_period("样本基金2026年半年度报告"), "2026-06-30")
        holder = [["份额类别","户数","户均","个人投资者","","机构投资者",""],
                  ["123456","10","10","10","10","90","90"], [SID[:6],"10","10","25","25","75","75"]]
        parsed = _holder_table(holder, Decimal(100), SID, 2)
        self.assertEqual((parsed["institution"], parsed["personal"]), ("75", "25"))
        self.assertFalse(_holder_table(holder, Decimal(100), "510999.SH", 2))

    def test_official_sh_adapter_sources_match_date_and_units(self):
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_flow.sources import SHARES_QUERY
        from datetime import date
        from pmi.market_data.stock_lookup.sse_prices import price_url
        from pmi.market_data.etf_query.official import OfficialSources
        job = {"clicked":"2026-12-02T16:00:00+08:00","start":"2026-12-02","end":"2026-12-02",
               "console_kinds":("shares","price")}
        fund = {"code":SID[:6],"id":SID,"market":"SH"}
        def get(url):
            if url == price_url(SID, date(2026, 12, 2), date(2026, 12, 2)):
                return json.dumps(dict(code=fund["code"], begin=0,end=1,total=1,
                    kline=[[20261202,3,3.1,2.99,3.01,25000,42500]])).encode()
            q = parse_qs(urlsplit(url).query)
            self.assertEqual((q["sqlId"],q["STAT_DATE"]),([SHARES_QUERY],["2026-12-02"]))
            return json.dumps(dict(sqlId=SHARES_QUERY, result=[
                dict(SEC_CODE=fund["code"],STAT_DATE="2026-12-02",TOT_VOL="10.25")])).encode()
        facts = [r for batch,_ in OfficialSources()._collect(self.store,fund,job,[],Event(),get) for r in batch]
        self.assertEqual([r["kind"] for r in facts],["kline","daily"])
        observed = {k:v for r in facts for k,v in r["data"].items()}
        self.assertEqual(observed,dict(shares="102500.00",open="3",high="3.1",low="2.99",close="3.01",
                                       volume="25000",amount="42500",trade_currency="CNY"))

    def test_sz_report_units_identity_and_publication(self):
        from pmi.market_data.etf_query.official import _sz_records
        table = dict(metadata=dict(tabkey="tab1",catalogid="fund_jjgm",pageno=1,recordcount=1,pagecount=1,
                                   cols=dict(code="基金代码", on="日期", vol="基金份额<br>（万份）", pub="公告日期")),
                     data=[dict(code="159000",on="2026-12-01",vol="12.5",pub="2026-12-02")])
        def run(code):
            return list(_sz_records(lambda _:json.dumps([table]).encode(), {"code":code}, "fund_jjgm",
                                    "2026-11-01", "2026-12-02", "2026-12-03"))
        batch = run("159000")[0][0]
        self.assertEqual((batch[0]["date"],batch[0]["public"],batch[0]["data"]),("2026-12-01","2026-12-02",{"shares":"125000.0"}))
        with self.assertRaises(ValueError):
            run("159001")

    def test_sz_fund_notice_pagination_is_independent_of_stock_reports(self):
        from pmi.market_data.etf_query.official import ANNOUNCEMENTS, complete_notice_pages
        from pmi.market_data.stock_lookup.sources import StockError
        on = "2024-12-05"
        rows = [dict(secCode=["159000"], title=f"合成公告{i}", publishTime=on,
                     attachPath=f"/disc/finalpage/{on}/{i}.pdf") for i in range(101)]

        def get(url, body, size=100):
            self.assertEqual((url, body["channelCode"], body["pageSize"]), (ANNOUNCEMENTS, ["etfNotice_disc"], 100))
            page = body["pageNum"]
            return json.dumps(dict(pageNum=page, pageSize=size, announceCount=len(rows),
                                   data=rows[(page-1)*size:page*size])).encode()

        pages = complete_notice_pages(get, "159000.SZ", on, on)
        self.assertEqual([len(page[2]) for page in pages], [100, 1])
        with self.assertRaises(StockError):
            complete_notice_pages(lambda url, body: get(url, body, 50), "159000.SZ", on, on)

    def test_sz_first_click_newly_identified_inception_and_fund_table(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_query.official import OfficialSources, ANNOUNCEMENTS
        fund = dict(id="159000.SZ",code="159000",market="SZ",listed_on="2024-12-04")
        job = dict(start="2024-11-29",end="2024-12-05",clicked="2024-12-05T16:00:00+08:00")
        calls = []
        def get(url,body=None):
            if url == ANNOUNCEMENTS:
                data = [dict(secCode=[fund["code"]],title=title,publishTime=on,attachPath=f"/disc/finalpage/{on}/abc.pdf")
                        for title,on in (("合成份额发售公告","2024-11-29"),("合成基金产品资料概要","2024-12-05"))
                        if body["seDate"][0] <= on <= body["seDate"][1]]
                return json.dumps(dict(pageNum=1,pageSize=100,announceCount=len(data),data=data)).encode()
            if url.endswith(".pdf"):
                return b"fixture"
            q = parse_qs(urlsplit(url).query)
            cat = q["CATALOGID"][0]
            calls.append(q)
            cols = dict(code="证券代码",on="交易日期")
            dates=["2024-12-04"]
            if cat in ("1833","fund_jjjz"):
                dates = [d for d in ("2024-12-02","2024-12-03") if cat=="1833" and
                         q["txtKsrq"][0] <= d <= q["txtZzrq"][0]]
                cols["value"]="单位净值（元）"
            elif cat == "scsj_fund_jjgm":
                self.assertEqual((q["jjlb"], q["txtDm"], q["txtEnd"]), (["ETF"], ["159000"], ["2024-12-05"]))
                dates = q["txtStart"]
                cols["value"]="基金份额(万份)"
            elif cat == "1815_stock":
                self.assertEqual((q["TABKEY"],q["txtDMorJC"]),(["tab2"],["159000"]))
                self.assertNotIn("txtEndDate",q)
                dates=q["txtBeginDate"]
                cols.update(value="今收",v="成交量(万份)",a="成交额(万元)")
            else:
                self.fail(cat)
            rows=[dict(code="159000",on=d,value="1",v="2",a="3") for d in dates]
            meta=dict(tabkey=q.get("TABKEY",["tab1"])[0],catalogid=cat,pageno=1,recordcount=len(rows),pagecount=1,cols=cols)
            return json.dumps([dict(metadata=meta,data=rows)]).encode()
        def profile(raw,sid,public,url,title):
            return [fact("profile",public,public,url,{"established":"2024-12-02"})]
        with patch("pmi.market_data.etf_query.profile.extract_profile",side_effect=profile):
            result=list(OfficialSources()._collect(self.store,fund,job,[],Event(),get))
        rows = [row for batch,_ in result for row in batch]
        self.assertEqual([r["date"] for r in rows if "nav" in r["data"]],["2024-12-02","2024-12-03"])
        self.assertEqual(sorted(r["date"] for r in rows if "close" in r["data"]),["2024-12-04","2024-12-05"])
        self.assertEqual([r["date"] for r in rows if r["kind"]=="notice"],["2024-12-05"])
        self.assertEqual([(q["txtStart"], q["txtEnd"]) for q in calls if q["CATALOGID"] == ["scsj_fund_jjgm"]],
                         [(["2024-12-04"], ["2024-12-05"]), (["2024-12-05"], ["2024-12-05"])])
        self.assertEqual([r["date"] for r in rows if "shares" in r["data"]], ["2024-12-04", "2024-12-05"])

    def test_sz_late_latest_share_only_rechecks_that_day_on_manual_update(self):
        from io import BytesIO
        from unittest.mock import patch
        from urllib.parse import parse_qs
        from pmi.market_data.etf_query.official import OfficialSources
        from pmi.market_data.stock_lookup.sources import SourceRequests
        left, right = "2026-12-02", "2026-12-03"
        fund = dict(id="159000.SZ", code="159000", market="SZ", listed_on=left, established=left)
        job = dict(start=left, end=right, clicked=right+"T19:00:00+08:00", console_kinds=("shares",),
                   wanted_dates={left, right})

        def reply(dates):
            cols = dict(code="基金代码", on="交易日期", value="基金份额(万份)")
            rows = [dict(code=fund["code"], on=d, value="3.25") for d in dates]
            meta = dict(catalogid="scsj_fund_jjgm", tabkey="tab1", pageno=1, pagecount=1,
                        recordcount=len(rows), cols=cols)
            return BytesIO(json.dumps([dict(metadata=meta, data=rows)]).encode())

        for extra, repeat in (({}, True), (dict(slot=right+" 18:00"), False),
                              (dict(clicked="2026-12-04T09:00:00+08:00"), False)):
            with (self.subTest(extra=extra), patch("pmi.market_data.stock_lookup.sources.build_opener") as opener,
                  patch.object(SourceRequests, "wait") as wait):
                send = opener.return_value.open
                send.side_effect = [reply([left]), reply([]), reply([right])]
                batches = list(OfficialSources().collect(self.store, fund, dict(job, **extra), [], Event()))
                calls = [parse_qs(call.args[0].full_url.split("?")[1]) for call in send.call_args_list]
                self.assertEqual([(q["txtStart"][0], q["txtEnd"][0]) for q in calls],
                                 [(left, right)] + ([(right, right)]*2 if repeat else []))
                self.assertEqual(wait.call_count, int(repeat))
                records = [(r["date"], r["data"]["shares"]) for batch, _ in batches for r in batch]
                self.assertEqual(records, [(d, "32500.00") for d in ([left, right] if repeat else [left])])

    def test_sz_download_saves_five_day_quotes_zero_page_nav_and_etf_notices(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_flow.calendar import trading_dates
        from pmi.market_data.etf_query.official import ANNOUNCEMENTS, CURRENT
        from pmi.market_data.stock_lookup.sources import StockSource

        fund = dict(id="159002.SZ", code="159002", market="SZ", established="2026-11-09", listed_on="2026-11-09", name="合成深市ETF", aliases=[])
        sessions = trading_dates(fund["listed_on"], "2026-12-03")
        with self.store.transaction() as c:
            self.store.write(c, "etf-catalog", dict(funds=[fund], complete=True, as_of="2026-12-03"))
        quotes, notices, nav_pages = [], [], []

        def respond(url, limit, *, json_body=None):
            if url == ANNOUNCEMENTS:
                notices.append(json_body)
                row = dict(secCode=[fund["code"]], title="合成基金公告", publishTime="2026-12-01",
                           attachPath="/disc/finalpage/2026-12-01/test.pdf")
                rows = [row] if json_body["seDate"][0] <= row["publishTime"] <= json_body["seDate"][1] else []
                return json.dumps(dict(announceCount=len(rows), data=rows)).encode()
            query = parse_qs(urlsplit(url).query)
            catalog = query["CATALOGID"][0]
            columns = dict(code="基金代码", day="交易日期")
            meta = dict(catalogid=catalog, tabkey="tab1", pageno=1, pagecount=1, cols=columns)
            if catalog == CURRENT:
                start, end = query["txtBeginDate"][0], query["txtEndDate"][0]
                quotes.append((start, end))
                meta["tabkey"] = query["TABKEY"][0]
                columns.update(price="今收", volume="成交量<br>（万份）", amount="成交金额<br>(万元)")
                rows = [dict(code=fund["code"], day=on, price="1.12", volume="3", amount="4")
                        for on in sessions if start <= on <= end]
            elif catalog in ("1833","sgshqd"):
                columns.update(day="净值日期", nav="单位基金净值（元）")
                rows = []
            elif catalog == "fund_jjjz":
                nav_pages.append(query["PAGENO"][0])
                meta.update(pageno=0, pagecount=0, recordcount=0)
                columns.update(day="净值日期", nav="单位基金净值<br>(元)")
                rows = [dict(code=fund["code"], day=on, nav="1.2345") for on in reversed(sessions[-10:])]
            else:
                self.assertEqual(catalog, "scsj_fund_jjgm")
                columns.update(shares="总份额(份)")
                rows = [dict(code=fund["code"], day=on, shares="10000") for on in sessions
                        if query["txtStart"][0] <= on <= query["txtEnd"][0]]
            meta.setdefault("recordcount", len(rows))
            return json.dumps([dict(metadata=meta, data=rows)]).encode()

        downloads = EtfDownloads(self.store, lambda: None, clock=lambda: datetime(2026, 12, 4, 14, tzinfo=SHANGHAI))
        self.addCleanup(downloads.close)
        with patch.object(StockSource, "read_url", side_effect=respond):
            for _ in range(2):  # 首次下载，随后由同一入口点击更新。
                downloads.start(fund["id"], str(uuid4()))
                deadline = monotonic() + 5
                while downloads.status(fund["id"])["active"] and monotonic() < deadline:
                    sleep(0.01)
                self.assertFalse(downloads.status(fund["id"])["active"])
        with self.store.db.read() as c:
            facts = read_facts(self.store, c, fund["id"])
        periods = [("2026-12-01", "2026-12-03"), ("2026-11-26", "2026-11-30"),
                   ("2026-11-23", "2026-11-25"), ("2026-11-16", "2026-11-20"), ("2026-11-09", "2026-11-13")]
        self.assertEqual(quotes, periods * 2)
        self.assertEqual(nav_pages, ["1"])
        self.assertEqual([(n["stock"], n.get("channelCode")) for n in notices], [([fund["code"]], ["etfNotice_disc"])] * 3)
        self.assertEqual(notices[-1]["seDate"], ["2026-12-04", "2026-12-04"])
        self.assertEqual([r["data"]["title"] for r in facts if r["kind"] == "notice"], ["合成基金公告"])
        prices = {r["date"]: r["data"] for r in facts if "close" in r["data"]}
        self.assertEqual(set(prices), set(sessions))
        for row in prices.values():
            self.assertEqual((row["close"], row["volume"], row["amount"]), ("1.12", "30000", "40000"))
        self.assertEqual({r["date"]: r["data"]["nav"] for r in facts if "nav" in r["data"]},
                         dict.fromkeys(sessions[-10:], "1.2345"))
        note = downloads.status(fund["id"])["note"]
        self.assertIn("已新增 0 条", note)
        self.assertIn("单位净值已存 10 个披露日", note)

    def test_sz_zero_page_exception_is_limited_to_the_nav_snapshot(self):
        from pmi.market_data.etf_query.official import _sz_rows, _sz_records

        meta = dict(catalogid="fund_jjjz", tabkey="tab1", pageno=0, recordcount=0, pagecount=0,
                    cols=dict(code="基金代码", day="净值日期", nav="单位基金净值（元）"))
        row = dict(code="159002", day="2026-12-01", nav="1.15")
        for overrides, page in [({"catalogid": "scsj_fund_jjgm"}, 1), ({"recordcount": 2}, 1),
                                ({"pagecount": 2}, 1), ({"pageno": 0.5}, 1), ({}, 2)]:
            metadata = dict(meta, **overrides)
            raw = json.dumps([dict(metadata=metadata, data=[row])]).encode()
            with self.subTest(metadata=overrides, page=page), self.assertRaises(ValueError):
                _sz_rows(raw, row["code"], metadata["catalogid"], page)
        for invalid_rows, reason in [([dict(row, code="159003")], "所选基金不符"), ([row, row], "分页重叠")]:
            raw = json.dumps([dict(metadata=meta, data=invalid_rows)]).encode()
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                list(_sz_records(lambda url: raw, {"code": row["code"]}, "fund_jjjz",
                                 "2026-11-23", "2026-12-03", "2026-12-04"))

    def test_accounting_currency_is_separate_from_share_currency(self):
        from unittest.mock import MagicMock, patch
        from pmi.market_data.etf_query.reports import extract_report, nav_unit
        pages = []
        for text, cells in (("2025年12月31日",None),
                            ("2.1 基金基本情况",[["基金主代码",SID[:6]],["计价币种","美元"]]),
                            ("7.1 资产负债表\n单位：人民币元",[["资产","期末"],["净资产合计","800"]]),
                            ("3.1 净值",[["期末基金份额净值","2.45"]])):
            page = MagicMock()
            page.width = 100
            page.extract_text.return_value = text
            page.crop.return_value.extract_text.return_value = text
            table = MagicMock()
            table.bbox=(0,20,90,60)
            table.extract.return_value=cells
            page.find_tables.return_value=[table] if cells else []
            pages.append(page)
        with patch("pmi.market_data.etf_query.reports.pdfplumber.open") as opened:
            opened.return_value.__enter__.return_value.pages=pages
            rows=extract_report(b"%PDF-",SID,"2025-12-31","2026-03-31",URL)
        self.assertEqual(next(r["data"] for r in rows if r["kind"]=="profile")["currency"],"美元")
        self.assertEqual(next(r["data"] for r in rows if r["kind"]=="daily"),{"nav":"2.45"})
        self.assertEqual(nav_unit("期末基金份额净值（美元）","单位：人民币元"),"USD")

    def test_cross_exchange_benchmark_is_limited_to_registered_index_and_daily_fields(self):
        url = "https://yunhq.sse.com.cn:32042/v1/sh1/dayk/000300"
        fields = {"benchmark":"3900","benchmark_id":"csi:000300:price","benchmark_currency":"CNY"}
        def save(url,kind,row):
            with self.store.transaction() as c:
                return append_facts(c,"159000.SZ",[fact(kind,"2026-12-01","2026-12-02",url,row)],"2026-12-02")
        self.assertEqual(save(url,"daily",fields),1)
        for source,kind,data in ((url,"portfolio",fields),(url,"daily",dict(fields,nav=1)),
                                 (url,"daily",dict(fields,benchmark_id="csi:000852:price")),
                                 (url.replace("000300","600000"),"daily",fields),
                                 (url.replace(":32042",":443"),"daily",fields),
                                 ("https://www.sse.com.cn/disclosure/fund/announcement/c/x.pdf","notice",{"title":"测试"})):
            with self.assertRaises(ValueError):
                save(source,kind,data)

    def test_updated_benchmark_retains_identity_through_write_validation(self):
        from pmi.market_data.etf_query.download import daily_changes
        on="2026-12-01"
        base=dict(benchmark_id="csi:000300:price",benchmark_currency="CNY")
        url="https://yunhq.sse.com.cn:32042/v1/sh1/dayk/000300"
        state={}
        with self.store.transaction() as c:
            for close,public,expected in (("100","2026-12-01",1),("101","2026-12-02",1),("101","2026-12-03",0)):
                incoming=[fact("daily",on,public,url,dict(base,benchmark=close))]
                selected=daily_changes(state,incoming)
                if expected:
                    self.assertEqual(selected[0]["data"],dict(base,benchmark=close))
                self.assertEqual(append_facts(c,"159000.SZ",selected,public),expected)
            rows=read_facts(self.store,c,"159000.SZ")
            self.assertEqual([r["data"] for r in rows],[dict(base,benchmark="100"),{"benchmark":"101"}])

    def test_existing_pcf_is_visible_after_disclosure_and_persists_only_on_update(self):
        from pmi.market_data.etf_query.official import OfficialSources, pcf_locator
        from pmi.market_data.storage.originals import Originals
        locator = pcf_locator(SID)
        report = "https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-08-31/test.pdf#page=3"
        raw = json.dumps({"sqlId": PCF, "result": [
            dict(TRADE_CODE=SID[:6], NAV="￥4.1529", NAVPERCU="￥3737577.35",
                 PRE_TRADING_DAY="20261202",TRADING_DAY="20261203", FUND_NAME="合成 ETF"),
        ]}).encode()
        proof = fact("daily","2026-06-30","2026-08-31",report,dict(nav="3.1",nav_currency="CNY"))
        def nav(facts):
            return [r["data"] for r in facts if r["kind"]=="daily" and r["date"]=="2026-12-02" and "nav" in r["data"]]
        self.assertEqual(nav(pcf_rows(raw,SID[:6],"2026-12-02","2026-12-03","2026-12-03",locator)),[dict(nav="4.1529")])
        fund_trade_only = fact("profile","2026-01-01","2026-03-01",report,{"trade_currency":"人民币"})
        no_proof=[fund_trade_only, dict(proof,public="2026-12-05")]
        self.assertEqual(nav(pcf_rows(raw,SID[:6],"2026-12-02","2026-12-03","2026-12-03",locator,no_proof)),[dict(nav="4.1529")])
        with self.store.transaction() as c:
            object_id = Originals(self.store.db).put(raw,"application/json")
            append_facts(c,SID,[proof],"2026-12-03")
            append_facts(c,SID,[fact("profile","2026-12-03","2026-12-03",locator,{"full_name":"合成 ETF"})],"2026-12-03",object_id)
        with self.store.db.read() as c:
            self.assertEqual(nav(read_facts(self.store,c,SID,"2026-12-02")),[])
            self.assertEqual(nav(read_facts(self.store,c,SID)),[dict(nav="4.1529",nav_currency="CNY",nav_currency_source=report)])
            saved=read_facts(self.store,c,SID,include_local_pcf=False)
            self.assertEqual(nav(saved),[])
        with self.store.transaction() as c:
            last = c.execute("SELECT MAX(ordinal) FROM etf_query_fact WHERE fund=? AND kind='profile'", (SID,)).fetchone()[0]
            self.store.write(c, "etf-pcf-cleared-through:" + SID, last)
        with self.store.db.read() as c:
            self.assertEqual(nav(read_facts(self.store,c,SID)), [])
            self.assertEqual(read_facts(self.store,c,SID), saved)
            self.assertEqual(Originals(self.store.db).get(object_id), raw)
        def offline(*args):
            raise ValueError("fixture has no network")
        job=dict(clicked="2026-12-03T16:00:00+08:00",start="2026-12-02",end="2026-12-03")
        fund=dict(code=SID[:6],id=SID,market="SH")
        batches=list(OfficialSources()._collect(self.store,fund,job,saved,Event(),offline))
        def corrected(url):
            if url == locator:
                return raw.replace(b"4.1529",b"4.1600")
            raise ValueError("offline fixture")
        newer=dict(job,clicked="2026-12-04T16:00:00+08:00")
        first_update=[(r["public"],r["data"]["nav"]) for records,_ in
                      OfficialSources()._collect(self.store,fund,newer,saved,Event(),corrected)
                      for r in records if "nav" in r["data"]]
        self.assertEqual(first_update,[("2026-12-03","4.1529"),("2026-12-04","4.1600")])
        candidate=next(b for b,_ in batches if nav(b))
        self.assertEqual(candidate.raw,raw)
        with self.store.transaction() as c:
            self.assertEqual(append_facts(c,SID,candidate,"2026-12-03",object_id),1)
            self.assertEqual(len(nav(read_facts(self.store,c,SID,include_local_pcf=False))),1)
            self.assertEqual(len(nav(read_facts(self.store,c,SID))),1)

    def test_sse_shares_fetches_only_missing_recent_and_historical_days(self):
        from urllib.parse import parse_qs, urlsplit
        from pmi.market_data.etf_query.official import OfficialSources
        from pmi.market_data.etf_flow.sources import SHARES_QUERY
        job = dict(clicked="2026-12-03T16:00:00+08:00",start="2026-12-01",end="2026-12-03",
                   console_kinds=("shares",))
        fund = dict(code=SID[:6],id=SID,market="SH")
        stored = [fact("daily","2026-12-01","2026-12-02",URL,{"shares":"100000"})]
        requests=[]
        def get(url):
            q=parse_qs(urlsplit(url).query)
            on=q["STAT_DATE"][0]
            self.assertEqual(q["sqlId"],[SHARES_QUERY])
            requests.append(on)
            return json.dumps(dict(sqlId=SHARES_QUERY,result=[dict(SEC_CODE=SID[:6],STAT_DATE=on,TOT_VOL="8.32")])).encode()
        rows=[r for batch,_ in OfficialSources()._collect(self.store,fund,job,stored,Event(),get) for r in batch]
        self.assertEqual(requests,["2026-12-03","2026-12-02"])
        self.assertEqual([r["data"]["shares"] for r in rows],["83200.00"]*2)
        later=dict(job, clicked="2026-12-20T17:00:00+08:00",start="2026-10-12",end="2026-10-14")
        history=[fact("daily",on,on,URL,{"shares":"50000"}) for on in ("2026-10-12","2026-10-14")]
        requests.clear()
        list(OfficialSources()._collect(self.store,fund,later,history,Event(),get))
        self.assertEqual(requests,["2026-10-13"])

    def test_quarterly_numbered_nav_only_from_matching_reporting_period(self):
        from unittest.mock import MagicMock, patch
        from pmi.market_data.etf_query.reports import extract_report
        page=MagicMock()
        page.width=100
        page.extract_text.return_value="2026年9月30日"
        page.crop.return_value.extract_text.return_value="3.1 主要财务指标\n单位：人民币元"
        table=MagicMock()
        table.bbox=(0,20,90,60)
        page.find_tables.return_value=[table]
        def run(as_of, split=False):
            header = [["主要财务指标","报告期（2026年7月1日 - "+as_of+"）"]]
            if split:
                header = [["","报告期（2026年7月1日 - "+as_of[:-1]], ["主要财务指标",None], [None,as_of[-1]+"）"]]
            table.extract.return_value=[*header, ["基金主代码",SID[:6]],
                ["4.期末基金资产净值","7000"],["5.期末基金份额净值","4.4312"],
                ["注：5.期末基金份额净值","91"]]
            with patch("pmi.market_data.etf_query.reports.pdfplumber.open") as opened:
                opened.return_value.__enter__.return_value.pages=[page]
                return [r for r in extract_report(b"fixture",SID,"2026-09-30","2026-10-27",URL) if r["kind"]=="daily"]
        self.assertEqual(run("2026年9月30日")[0]["data"],dict(nav="4.4312",nav_currency="CNY"))
        self.assertEqual(run("2026年6月30日"),[])
        self.assertEqual(run("2026年9月30日", split=True)[0]["data"]["nav"], "4.4312")
        self.assertEqual(run("2026年6月30日", split=True), [])

    def test_same_pcf_list_correction_first_seen_date_and_raw_version(self):
        from pmi.market_data.etf_query.download import daily_changes
        from pmi.market_data.etf_query.official import pcf_locator
        from pmi.market_data.storage.originals import Originals
        locator = pcf_locator(SID)
        def raw(value):
            return json.dumps({"sqlId":PCF,"result":[dict(TRADE_CODE=SID[:6],NAV=value,NAV_CURRENCY="CNY",
                              PRE_TRADING_DAY="20261202",TRADING_DAY="20261203",FUND_NAME="合成 ETF")]}).encode()
        a,b = raw("￥4.1529"),raw("￥4.1600")
        def apply(original,clicked):
            with self.store.transaction() as c:
                persisted=read_facts(self.store,c,SID,include_local_pcf=False)
                state={}
                daily_changes(state,persisted)
                out=pcf_rows(original,SID[:6],"2026-12-01","2026-12-02",clicked,locator,persisted)
                selected=daily_changes(state,[r for r in out if r["kind"]=="daily"])
                object_id=Originals(self.store.db).put(original,"application/json")
                return append_facts(c,SID,selected,clicked,object_id)
        with self.store.transaction() as c:
            first=Originals(self.store.db).put(a,"application/json")
            append_facts(c,SID,[fact("profile","2026-12-03","2026-12-03",locator,{"full_name":"合成 ETF"})],
                         "2026-12-03",first)
        def visible(day):
            with self.store.db.read() as c:
                versions=[r for r in read_facts(self.store,c,SID,day) if "nav" in r["data"]]
            return [(r["public"],r["data"]["nav"]) for r in versions]
        self.assertEqual(visible("2026-12-03"),[("2026-12-03","4.1529")])
        self.assertEqual(apply(a,"2026-12-03"),1)
        self.assertEqual(apply(b,"2026-12-04"),1)
        self.assertEqual(apply(b,"2026-12-05"),0)
        self.assertEqual(apply(a,"2026-12-06"),1)
        self.assertEqual(visible("2026-12-03"),[("2026-12-03","4.1529")])
        self.assertEqual(visible("2026-12-04")[-1],("2026-12-04","4.1600"))
        self.assertEqual(visible("2026-12-06")[-1],("2026-12-06","4.1529"))
        with self.store.db.read() as c:
            row=c.execute("SELECT original_id FROM etf_query_fact WHERE fund=? AND public_day='2026-12-04'",(SID,)).fetchone()
        self.assertEqual(Originals(self.store.db).get(row[0]),b)
