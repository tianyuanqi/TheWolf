"""隔离的三市完整公告、PDF、任务和 SQLite。所有外部传输均由本测试承接。"""

from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import wrap
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from pmi.market_data.stock_lookup import StockError, StockSource, verify_share_capital
from pmi.market_data.stock_lookup.capital_facts import compact, dividend_counts, stock_dividend_change
from pmi.market_data.stock_lookup.exchange_inputs import ExchangeInputs
from pmi.market_data.stock_lookup.research import read_research
from pmi.market_data.stock_lookup.research_valuation import shares_at
from pmi.market_data.stock_lookup.sources import SHANGHAI, decode
from pmi.market_data.stock_lookup.szse import ANNOUNCEMENTS, HISTORY
from pmi.market_data.storage.database import canonical
from pmi.market_data.storage.documents import Documents
from stock_market_fixture import SAMPLES, put, report_pdf, seed
from test_stock_catalog_manual import quote_table
from test_stock_lookup import settled, states


class Exchange:
    """同一组原始公告用沪、深、北各自的分页、日期和原件地址返回。"""

    def __init__(self, sid):
        self.sid = sid
        self.issuer = SAMPLES[sid][0]
        self.items = []
        self.requests = []
        self.wrong_code = False
        self.incomplete = False
        self.unavailable = set()

    def add(self, public, title, *lines, clock="09:00:00", code=None, cover_title=None):
        code = code or self.sid[:6]
        i = len(self.items)
        path = {
            "SH": f"/disclosure/listedinfo/announcement/c/new/{public}/{i}.pdf",
            "SZ": f"/disc/disk01/finalpage/{public}/{i}.PDF",
            "BJ": f"/disclosure/{public[:4]}/{public}/{i}.pdf",
        }[self.sid[-2:]]
        body = [piece for line in lines for piece in wrap(line, width=32)]
        self.items.append(
            (
                public,
                clock,
                title,
                path,
                report_pdf(
                    [
                        f"证券代码：{code} 证券简称：{self.issuer}",
                        f"{self.issuer}股份有限公司",
                        cover_title or title,
                        *body,
                    ]
                ),
            )
        )

    def baseline(self):
        self.add(
            "2026-10-20",
            "2026年第三季度报告",
            "本公司仅发行人民币普通股（A股）。",
            "截至2026年9月30日，公司总股本为1,000股，回购专用证券账户中的股份数为100股，",
            "总股本扣除回购专用证券账户中的股份数为900股。",
        )

    def fetch(self, url, limit, *, json_body=None, before_send=None):
        if before_send:
            before_send()
        self.requests.append((url, json_body))
        parts = urlsplit(url)
        if url == ANNOUNCEMENTS:
            first, last = json_body["seDate"]
            page, size = json_body["pageNum"], json_body["pageSize"]
        elif parts.hostname in ("www.bse.cn", "query.sse.com.cn") and not parts.path.endswith("pdf"):
            q = parse_qs(parts.query, keep_blank_values=True)
            if self.sid.endswith(".BJ"):
                first, last = q["startTime"][0], q["endTime"][0]
                page, size = int(q["page"][0]) + 1, 20
            else:
                first, last = q["beginDate"][0], q["endDate"][0]
                page, size = int(q["pageHelp.pageNo"][0]), 25
        else:
            for _, _, _, path, body in self.items:
                if parts.path == path:
                    if path in self.unavailable:
                        raise StockError("stock_material_unavailable", "隔离公告原件不可用")
                    return body
            raise StockError("stock_material_unavailable", "隔离行情来源暂不可用")
        found = [item for item in self.items if first <= item[0] <= last]
        total = len(found)
        found = found[(page - 1) * size : page * size]
        rows = []
        code = "600999" if self.wrong_code else self.sid[:6]
        for public, clock, title, path, _ in found:
            if self.sid.endswith(".SH"):
                rows.append(
                    dict(SECURITY_CODE=code, SECURITY_NAME=self.issuer, SSEDATE=public, TITLE=title, URL=path)
                )
            elif self.sid.endswith(".BJ"):
                rows.append(
                    dict(
                        companyCd=code,
                        companyName=self.issuer,
                        publishDate=public,
                        disclosureTitle=title,
                        destFilePath=path,
                        fileExt="pdf",
                    )
                )
            else:
                rows.append(
                    dict(
                        secCode=[code],
                        secName=[self.issuer],
                        publishTime=public + " " + clock,
                        title=title,
                        attachPath=path,
                        annId=path,
                    )
                )
        if self.incomplete:
            total += 1
        if self.sid.endswith(".SH"):
            return canonical(
                dict(
                    result=rows,
                    pageHelp=dict(
                        pageNo=page, pageSize=size, total=total, pageCount=(total + size - 1) // size
                    ),
                )
            )
        if self.sid.endswith(".BJ"):
            page_count = (total + size - 1) // size
            info = dict(
                content=rows,
                totalElements=total,
                size=size,
                number=page - 1,
                totalPages=page_count,
                firstPage=page == 1,
                lastPage=page >= page_count,
                numberOfElements=len(rows),
            )
            return b"wolfReports(" + canonical([dict(status=0, listInfo=info)]) + b");"
        return canonical(dict(data=rows, announceCount=total))


class ShareCapitalTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.app = seed(root)
        self.addCleanup(self.app.close)
        self.root = root / "official"
        self.root.mkdir()
        put(self.root / "markets" / "manual.json", {"markets": ["SH", "SZ", "BJ"]})
        self.app.source = StockSource(
            self.root,
            hosts=(
                "query.sse.com.cn",
                "static.sse.com.cn",
                "yunhq.sse.com.cn",
                "www.szse.cn",
                "disc.static.szse.cn",
                "www.bse.cn",
            ),
        )

    def inputs(self, exchange, target):
        sid = exchange.sid
        plan = dict(
            stock_id=sid,
            market=sid[-2:],
            as_of=target,
            max_requests="unlimited",
            parts={"capital": {"close_day": target}},
        )

        def change(kind, update):
            with self.app.store.transaction() as c:
                update(c, {"max_requests": "unlimited", "requests": 0}, {})
            return True

        return ExchangeInputs(self.app.store, self.app.source, plan, change, self.app.check_writes)

    def verify(self, exchange, target):
        with patch.object(StockSource, "read_url", side_effect=exchange.fetch), patch.object(
            StockSource, "read_exchange_browser", side_effect=exchange.fetch
        ):
            return verify_share_capital(exchange.sid, target, self.inputs(exchange, target))

    def test_three_exchanges_full_paging_identity_cache_and_receipts(self):
        for sid in SAMPLES:
            with self.subTest(sid=sid):
                exchange = Exchange(sid)
                exchange.baseline()
                for i in range(32):
                    exchange.add("2026-11-04", f"投资者关系活动记录第{i}次")
                result = self.verify(exchange, "2026-11-20")
                self.assertEqual(shares_at([result["record"]], "2026-11-20")[0].text(), "900")
                self.assertGreaterEqual(len(result["sources"]), 3)
                calls = list(exchange.requests)
                self.assertEqual(self.verify(exchange, "2026-11-20")["object_id"], result["object_id"])
                self.assertEqual(self.verify(exchange, "2026-11-10")["object_id"], result["object_id"])
                self.assertEqual(calls, exchange.requests)

    def test_ordinary_esg_is_directory_only_but_material_and_mixed_notices_are_checked(self):
        exchange = Exchange("601232.SH")
        exchange.baseline()
        exchange.add("2026-11-05", "2025年环境、社会及治理（ESG）报告")
        exchange.add("2026-11-06", "2026年可持续发展报告（英文版）")
        exchange.add("2026-11-09", "重大事项公告", "关于调整产品销售价格的通知。")
        exchange.unavailable.update(item[3] for item in exchange.items[1:3])
        result = self.verify(exchange, "2026-11-20")
        self.assertEqual(shares_at([result["record"]], result["end"])[0].text(), "900")
        self.assertEqual(result["indexes"][0]["count"], 4)
        fetched = {urlsplit(url).path for url, _ in exchange.requests}
        for i in (1, 2):
            self.assertNotIn(exchange.items[i][3], fetched)
        self.assertIn(exchange.items[3][3], fetched)
        exchange.add("2026-11-23", "可持续发展报告暨回购股份进展公告", "尚待披露回购后的股数。")
        exchange.unavailable.add(exchange.items[-1][3])
        with self.assertRaisesRegex(StockError, "回购股份进展公告"):
            self.verify(exchange, "2026-11-24")
        self.assertEqual(self.verify(exchange, "2026-11-20"), result)

    def test_cash_distribution_net_basis_requires_full_entitlement_and_cash_agreement(self):
        prefix = "分派对象为登记在册的本公司全体股东。"
        scheme = "以方案实施前的公司总股本扣除回购专用账户内的股份1,234股为基数，"
        cash = "每股派发现金红利0.10001元（含税），共计派发现金红利123.41元。"

        def counts(s):
            return dividend_counts(compact(s), compact(s))

        self.assertEqual(counts(prefix + scheme + cash), {"outstanding": "1234"})
        self.assertIsNone(counts(scheme + cash))
        with self.assertRaisesRegex(StockError, "分配基数|分红|现金红利"):
            counts(prefix + scheme + cash.replace("123.41", "125.00"))
        self.assertEqual(
            counts(prefix + scheme + cash.replace("每股派发现金红利0.10001", "每10股派发现金红利1.0001")),
            {"outstanding": "1234"},
        )
        with self.assertRaisesRegex(StockError, "其他扣除|分配权"):
            counts(prefix + scheme + cash + "公司员工持股计划不参与本次利润分配。")

    def test_report_confirms_earlier_buyback_once_and_cannot_cover_a_new_program(self):
        def notices():
            e = Exchange("601232.SH")
            result_title = e.issuer + "关于回购股份实施结果暨股份变动的公告"
            e.add(
                "2026-05-28",
                result_title,
                "2026年5月27日，公司回购股份实施完成，实际回购公司股份100股。",
                "预计公司将于2026年5月28日办理注销。",
                cover_title="关于股份回购实施结果暨股份变动的公告",
            )
            e.add(
                "2026-06-22",
                "年度权益分派实施公告",
                "本公司仅发行人民币普通股（A股）。",
                "股权登记日为2026年6月25日。分派对象为登记在册的本公司全体股东。",
                "以方案实施前的公司总股本扣除回购专用账户内的股份900股为基数，",
                "每股派发现金红利0.1元（含税），共计派发现金红利90.00元。",
            )
            return e, result_title

        def interim(e, result_title, extra):
            e.add(
                "2026-08-15",
                "2026年半年度报告",
                "本公司仅发行人民币普通股（A股）。",
                "根据公司2026年5月28日披露的《" + result_title + "》（公告编号：临2026-021），",
                "公司累计回购股份100股，并在中国证券登记结算有限责任公司上海分公司完成注销，",
                "公司股份总数由1,000股减少至900股。",
                extra,
            )

        e, title = notices()
        interim(e, title, "截至资产负债表日，公司已累计回购股份100股，并已在登记结算机构办理完成注销。")
        self.verify(e, "2026-06-26")
        result = self.verify(e, "2026-11-20")
        self.assertEqual(shares_at([result["record"]], result["end"])[0].text(), "900")
        self.assertIn("2026-05-28", result["record"]["proof"])
        self.assertIn("半年度报告", result["record"]["proof"])
        e.add("2026-11-23", "2026年第三季度报告", "本公司于2026年9月28日完成股份注销，尚待核对变动后股数。")
        with self.assertRaisesRegex(StockError, "股本变动|准确股数"):
            self.verify(e, "2026-11-24")

    def test_report_reference_does_not_resolve_a_different_or_unverified_buyback(self):
        for sid, change in (("601232.SH", "原公告的实际回购数量不同"), ("001234.SZ", "中报还有一笔回购")):
            with self.subTest(sid=sid):
                e = Exchange(sid)
                title = "关于回购股份实施结果暨股份变动的公告"
                qty = 90 if sid.endswith(".SH") else 100
                e.add("2026-05-28", title, f"2026年5月27日，公司回购股份实施完成，实际回购公司股份{qty}股。")
                e.add(
                    "2026-06-22",
                    "权益分派实施公告",
                    "本公司仅发行人民币普通股（A股）。",
                    "股权登记日为2026年6月25日。分派对象为登记在册的本公司全体股东。",
                    "以公司总股本扣除回购专用账户内的股份900股为基数，每股派发现金红利1元，共计派发现金红利900元。",
                )
                e.add(
                    "2026-08-15",
                    "2026年半年度报告",
                    "根据公司2026年5月28日披露的《" + title + "》，公司累计回购股份100股，",
                    "并在登记结算机构完成注销，公司股份总数由1000股减少至900股。",
                    "截至2025年12月31日，公司发行在外普通股总数为850股。",
                    "公司累计回购股份3股，期末持有数量待核。" if sid.endswith(".SZ") else "",
                )
                with self.assertRaisesRegex(StockError, "报告中的回购注销|报告载有股本变动", msg=change):
                    self.verify(e, "2026-11-20")

    def test_wrong_result_cover_is_rejected_even_if_body_mentions_the_expected_title(self):
        exchange = Exchange("601232.SH")
        exchange.baseline()
        exchange.add(
            "2026-11-17",
            "关于回购股份实施结果暨股份变动的公告",
            "本公司董事会及全体董事保证本公告内容真实。",
            "详见《关于股份回购实施结果暨股份变动的公告》。",
            "2026年11月16日，公司回购股份实施完成，实际回购公司股份50股。",
            cover_title="关于回购股份方案的公告",
        )
        with self.assertRaisesRegex(StockError, "公告首页标题"):
            self.verify(exchange, "2026-11-20")

    def test_increment_reuses_baseline_and_applies_scheduled_change_only_when_effective(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        exchange.add(
            "2026-11-18",
            "新增股份登记完成公告",
            "本公司仅发行人民币普通股（A股）。生效日期为2026年11月24日，公司已完成新增发行普通股登记300股。",
        )
        first = self.verify(exchange, "2026-11-20")
        self.assertEqual(first["record"]["classes"][0]["issued"], "1000")
        self.assertEqual(len(first["pending"]), 1)
        exchange.requests.clear()
        exchange.add(
            "2026-11-20",
            "回购股份实施结果公告",
            "截至2026年11月20日，公司总股本为1,000股，库存股数量为110股。",
            clock="18:00:00",
        )
        interim = self.verify(exchange, "2026-11-23")
        self.assertEqual(shares_at([interim["record"]], "2026-11-23")[0].text(), "890")
        self.assertEqual(
            [body["seDate"] for _, body in exchange.requests if body], [["2026-11-20", "2026-11-23"]]
        )
        later = self.verify(exchange, "2026-11-25")
        self.assertEqual(shares_at([later["record"]], "2026-11-25")[0].text(), "1190")
        self.assertEqual(self.verify(exchange, "2026-11-20")["object_id"], first["object_id"])

    def test_failure_keeps_old_evidence_and_retries_only_missing_document(self):
        exchange = Exchange("601232.SH")
        exchange.baseline()
        old = self.verify(exchange, "2026-11-20")
        exchange.add("2026-11-23", "注销股份公告", "本次注销股份，尚未披露生效日。")
        with self.assertRaisesRegex(StockError, "注销股份公告"):
            self.verify(exchange, "2026-11-24")
        self.assertEqual(self.verify(exchange, "2026-11-19")["object_id"], old["object_id"])
        self.assertIsNone(shares_at([old["record"]], "2026-11-24")[0].value)

    def test_stock_date_pagination_and_unknown_class_are_rejected(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        inputs = self.inputs(exchange, "2026-11-20")
        for sid, d in (("601232.SH", "2026-11-20"), (exchange.sid, "2026-11-21"), (exchange.sid, "2026-11-14")):
            with self.assertRaises(StockError):
                verify_share_capital(sid, d, inputs)
        exchange.incomplete = True
        with self.assertRaisesRegex(StockError, "分页"):
            self.verify(exchange, "2026-11-20")
        exchange.incomplete, exchange.wrong_code = False, True
        with self.assertRaisesRegex(StockError, "证券不一致"):
            self.verify(exchange, "2026-11-20")
        other = Exchange("601232.SH")
        other.add("2026-11-02", "股本变动公告", "截至2026年10月31日，公司总股本为1,000股，库存股数量为10股。")
        with self.assertRaisesRegex(StockError, "类别"):
            self.verify(other, "2026-11-20")

    def test_unknown_close_time_and_missing_treasury(self):
        exchange = Exchange("601232.SH")
        exchange.baseline()
        exchange.add(
            "2026-11-20", "新增股份登记公告", "截至2026年11月20日，公司总股本为1,100股，库存股数量为100股。"
        )
        with self.assertRaisesRegex(StockError, "盘后公开"):
            self.verify(exchange, "2026-11-20")
        other = Exchange("001234.SZ")
        other.add(
            "2026-10-20",
            "2026年第三季度报告",
            "本公司仅发行人民币普通股（A股）。",
            "截至2026年9月30日，公司总股本为999股。",
        )
        with self.assertRaisesRegex(StockError, "库存股数"):
            self.verify(other, "2026-11-20")

    def test_real_entry_capital_survives_failing_finance_and_reads_without_network(self):
        sid = "001234.SZ"
        exchange = Exchange(sid)
        exchange.baseline()

        def read(url, limit, *, json_body=None):
            if url == ANNOUNCEMENTS and json_body["pageSize"] == 100:
                raise StockError("stock_material_unavailable", "隔离财报下载失败")
            if url.partition("?")[0] == HISTORY:
                q = parse_qs(urlsplit(url).query)
                return canonical(quote_table(sid[:6], q["txtBeginDate"][0], q["txtEndDate"][0]))
            return exchange.fetch(url, limit, json_body=json_body)

        self.app.catalog_root = self.root
        evidence = self.root / "listing.json"
        put(evidence, {"stock": sid})
        with patch("pmi.market_data.stock_lookup.service.datetime", wraps=datetime) as clock, patch.object(
            StockSource, "read_url", side_effect=read
        ), patch(
            "pmi.market_data.stock_lookup.listing.listing_for",
            return_value=(
                date(2026, 11, 23),
                "https://www.szse.cn/market/product/stock/list/index.html",
                evidence,
            ),
        ):
            clock.now.return_value = datetime(2026, 11, 26, 17, tzinfo=SHANGHAI)
            self.assertEqual(self.app.store.search("明河能源", 0)["items"][0]["id"], sid)
            preview = self.app.details(sid)
            self.assertIn("capital", states(preview))
            self.assertFalse(exchange.requests)
            self.app.start(sid, str(uuid4()), preview["plan_id"])
            result = settled(self.app, sid)
            self.assertEqual(states(result)["capital"], "ready", result)
            self.assertEqual(states(result)["prices"], "ready", result)
            self.assertEqual(states(result)["finance"], "failed")
            with patch.object(StockSource, "read_url", side_effect=AssertionError("浏览禁止联网")):
                view = read_research(self.app, sid)
            self.assertEqual(view["valuation"]["shares"], "900")
            self.assertEqual(view["valuation"]["cap"], "8280.00")
            self.assertIsNone(view["valuation"]["items"][0]["value"])
            calls = list(exchange.requests)
            self.app.start(sid, str(uuid4()), self.app.details(sid)["plan_id"])
            self.assertEqual(states(settled(self.app, sid))["capital"], "ready")
            self.assertEqual(exchange.requests, calls)

    def test_treasury_purchase_and_cancellation_are_not_deducted_twice(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        exchange.add("2026-11-12", "回购股份实施结果公告", "截至2026年11月12日，公司已完成回购普通股20股。")
        exchange.add("2026-11-16", "注销股份完成公告", "于2026年11月16日，公司已完成注销已回购的普通股20股。")
        result = self.verify(exchange, "2026-11-20")
        (group,) = result["record"]["classes"]
        self.assertEqual((group["issued"], group["treasury"]), ("980", "100"))
        self.assertEqual(shares_at([result["record"]], result["end"])[0].text(), "880")

    def test_stock_dividend_does_not_carry_registration_shares_to_ex_date(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        exchange.add(
            "2026-11-18",
            "年度权益分派实施公告",
            "本次向全体普通股股东分配。公司总股本为1,000股，库存股数量为100股。",
            "股权登记日为2026年11月20日，除权（息）日为2026年11月23日，每10股转增2股。",
        )
        first = self.verify(exchange, "2026-11-20")
        self.assertEqual(shares_at([first["record"]], first["end"])[0].text(), "900")
        with self.assertRaisesRegex(StockError, "送股或转增"):
            self.verify(exchange, "2026-11-23")
        self.assertEqual(self.verify(exchange, "2026-11-20"), first)
        self.assertIsNone(stock_dividend_change("每10股送红股0.00股，不以资本公积金转增股本。"))
        self.assertIsNone(
            stock_dividend_change(
                "(1+按总股本折算的每股送红股数+按总股本折算的每股转增股数)=(前收盘价-0.2975542)÷(1+0+0)"
            )
        )

    def test_missing_quantity_waits_for_effective_day(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        exchange.add(
            "2026-11-16",
            "新增股份登记公告",
            "截至2026年11月12日，公司总股本为1,000股，库存股数量为100股。",
            "本次新增股份登记的生效日期为2026年11月23日，最终股数见登记结果。",
        )
        first = self.verify(exchange, "2026-11-20")
        self.assertEqual(first["record"]["classes"][0]["issued"], "1000")
        with self.assertRaisesRegex(StockError, "缺少该项变动生效后的准确股数"):
            self.verify(exchange, "2026-11-23")

    def test_dividend_exclusion_on_another_page_and_conflicting_quantities(self):
        page = "以公司现有总股本1,000股为基数,向全体股东分配。"
        self.assertEqual(dividend_counts(page, page), {"issued": "1000", "treasury": "0"})
        self.assertIsNone(dividend_counts(page, page + "本次分派尚需扣除回购专户股份。"))
        with self.assertRaisesRegex(StockError, "不能勾稽"):
            dividend_counts("全体股东。公司总股本为1,000股，库存股数量为100股，应分配股数为920股。", "")

    def test_ongoing_buyback_and_published_correction_block_extension(self):
        exchange = Exchange("601232.SH")
        exchange.baseline()
        exchange.add(
            "2026-11-19",
            "关于回购股份进展的公告",
            "截至2026年11月18日，公司总股本为1,000股，库存股数量为110股。",
        )
        with self.assertRaisesRegex(StockError, "实施期间"):
            self.verify(exchange, "2026-11-20")
        other = Exchange("001234.SZ")
        other.baseline()
        other.add(
            "2026-11-19", "股本变动更正公告", "截至2026年11月18日，公司总股本为1,001股，库存股数量为100股。"
        )
        with self.assertRaisesRegex(StockError, "更正"):
            self.verify(other, "2026-11-20")

    def test_multimarket_requires_explicit_economic_rights_and_each_quantity(self):
        sid = "601232.SH"
        exchange = Exchange(sid)
        exchange.add(
            "2026-11-04",
            "股本变动公告",
            "截至2026年11月3日，公司全部普通股分为A股及H股，两类普通股享有相同每股经济权益，",
            "A股在外普通股数为800股，H股在外普通股数为200股。",
        )
        result = self.verify(exchange, "2026-11-20")
        figure, only_a = shares_at([result["record"]], result["end"])
        self.assertFalse(only_a)
        self.assertEqual(figure.text(), "1000")
        other = Exchange("001234.SZ")
        other.add(
            "2026-11-04",
            "股本变动公告",
            "公司全部普通股分为A股及H股。",
            "截至2026年11月3日，公司总股本为1,000股，库存股数量为0股。",
        )
        with self.assertRaisesRegex(StockError, "各上市地"):
            self.verify(other, "2026-11-20")

    def test_compatible_legacy_proof_and_partial_failure_do_not_fetch(self):
        exchange = Exchange("601232.SH")
        row = dict(
            effective="2026-11-17",
            known_by="2026-11-18",
            verified_through="2026-11-20",
            equal_rights=True,
            proof="已存单股公告",
            classes=[{"market": "A", "class": "普通股", "outstanding": "800"}],
        )
        with self.app.store.transaction() as c:
            self.app.store.write(c, "valuation-shares:" + exchange.sid, [row])
        result = self.verify(exchange, "2026-11-19")
        self.assertTrue(result["legacy"])
        self.assertEqual(result["record"], row)
        self.assertEqual(exchange.requests, [])

    def test_atomic_publication_after_lease_loss_and_cached_original_retry(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        target = "2026-11-20"
        inputs = self.inputs(exchange, target)
        normal_change = inputs.change

        def change(kind, update):
            if update.__name__ == "publish":
                return False
            return normal_change(kind, update)

        inputs.change = change
        with patch.object(StockSource, "read_url", side_effect=exchange.fetch), self.assertRaisesRegex(
            StockError, "任务已变更"
        ):
            verify_share_capital(exchange.sid, target, inputs)
        with self.app.store.db.read() as c:
            self.assertIsNone(self.app.store.read(c, "share-verification:" + exchange.sid))
        before = list(exchange.requests)
        self.verify(exchange, target)
        self.assertEqual(exchange.requests, before)

    def test_pre_feature_cached_manual_stock_can_retry_just_capital(self):
        exchange = Exchange("001234.SZ")
        exchange.baseline()
        sid = exchange.sid
        key = "download:" + sid
        local = StockSource(self.root.parent / "sources")
        base = local.root / "markets" / "SZ" / "2026-11-20"
        (base / "capital" / (sid + ".json")).unlink()
        prices = base / "prices" / (sid + ".json")
        raw = decode(prices.read_bytes())
        raw["suspensions"] = [{"date": raw["rows"].pop()["date"], "evidence": "隔离公司停牌公告"}]
        put(prices, raw)
        with patch.object(self.app, "source", local):
            self.app.start(sid, str(uuid4()), self.app.details(sid)["plan_id"])
            old_parts = settled(self.app, sid)["materials"]
        self.assertTrue(all(p["state"] == "ready" for p in old_parts))
        with self.app.store.transaction() as c:
            record = self.app.store.read(c, key)
            record.update(first_click_at="2026-11-20T17:00:00+08:00", price_as_of="2026-11-20")
            docs = Documents(c)
            proof = docs.get(record["receipts"]["prices"])
            proof["evidence"].pop("dates")
            record["receipts"]["prices"] = docs.put(proof)
            self.app.store.write(c, key, record)
        with patch.object(StockSource, "read_url", side_effect=exchange.fetch), patch(
            "pmi.market_data.stock_lookup.service.datetime", wraps=datetime
        ) as clock:
            clock.now.return_value = datetime(2026, 11, 26, 17, tzinfo=SHANGHAI)
            preview = self.app.details(sid)
            self.assertEqual(states(preview)["capital"], "failed")
            with self.app.store.db.read() as c:
                self.assertEqual(self.app.store.read(c, key), record)
            self.app.start(sid, str(uuid4()), preview["plan_id"])
            result = settled(self.app, sid)
            self.assertEqual(states(result)["capital"], "ready", result)
            capital = next(p for p in result["materials"] if p["kind"] == "capital")
            self.assertIn("2026-11-19", capital["period"])
            self.assertEqual([p for p in result["materials"] if p["kind"] != "capital"], old_parts)

    def test_mismatching_original_identity_and_duplicate_page_are_not_accepted(self):
        exchange = Exchange("601232.SH")
        exchange.add(
            "2026-11-18",
            "股本变动公告",
            "本公司仅发行人民币普通股（A股）。",
            "截至2026年11月17日，公司总股本为998股，库存股数量为20股。",
            code="601999",
        )
        with self.assertRaisesRegex(StockError, "证券代码"):
            self.verify(exchange, "2026-11-20")
        other = Exchange("001234.SZ")
        other.baseline()
        other.items.append(other.items[0])
        with self.assertRaisesRegex(StockError, "重复"):
            self.verify(other, "2026-11-20")
