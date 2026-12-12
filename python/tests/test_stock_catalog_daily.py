"""日更只在自有临时库运行；来源函数使用合成交易所页面。"""
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from sqlite_fixture import initialize
from test_stock_lookup import exchange_pages, DAY, SID
from pmi.market_data.stock_lookup.daily import update_stock_catalog, bse_catalog
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.stock_lookup.exchanges import sh_catalog


class DailyCatalogTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name).resolve()
        self.state=root/"attempts"
        db=root/"db"
        db.mkdir()
        self.store=StockRepository(initialize(db,activity=False))
        self.calls=[]
        self.now=DAY

    def fetch(self, folder, stamp, _):
        self.calls.append(stamp)
        exchange_pages(folder,date.fromisoformat(stamp))

    def execute(self,apply=True,fn=None):
        return update_stock_catalog(self.state,self.store,apply=apply,collect_fn=fn or self.fetch,clock=lambda:self.now)

    def test_missing_node_is_local_and_not_billed(self):
        from pmi.market_data.stock_lookup.daily import browser_pages
        from pmi.market_data.stock_lookup.sources import StockSource, StockError
        with patch("subprocess.Popen", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(StockError, "Node"):
                StockSource.read_browser_document("stock_exchange_read.cjs", "交易所", "https://www.sse.com.cn",
                                                  100, before_send=lambda: self.fail("环境不可用时不能记发送"))
            with self.assertRaisesRegex(ValueError, "Node"):
                browser_pages(Path("unused"), lambda: False)

    def test_replay_failed_day_and_recovery(self):
        self.assertEqual(self.execute(False)["status"],"verified")
        self.assertEqual(self.store.search("",0)["catalog_count"],0)
        self.assertEqual(self.execute()["counts"],{"SH":2,"SZ":2,"BJ":1})
        self.assertEqual(self.execute()["status"],"already_published")
        self.store.set_favorite(SID,True,"user-action")
        self.now += timedelta(days=1)
        def missing(folder,stamp,arg):
            self.fetch(folder,stamp,arg)
            (folder/"catalog-BJ.json").unlink()
            raise ValueError("BJ 缺末页")
        with self.assertRaises(ValueError): self.execute(fn=missing)
        with self.assertRaises(ValueError): self.execute()
        with self.store.db.read() as c:
            self.assertEqual(self.store.read(c,"catalog-day"),DAY.isoformat())
        self.assertIn("北市",self.store.search("",0)["issue"])
        self.now += timedelta(days=1)
        self.assertEqual(self.execute()["status"],"published")
        self.assertEqual(self.calls,[str(DAY),str(DAY+timedelta(days=1)),str(self.now)])
        with self.store.db.read() as c:
            self.assertEqual(self.store.favorites(c)["items"][0]["id"],SID)

    def test_staged_edit_cannot_publish(self):
        self.execute(False)
        p=self.state/str(self.now)/"catalog-SH.json"
        p.write_bytes(p.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"变动"): self.execute()
        self.assertFalse(self.store.search("",0)["complete"])

    def test_reject_duplicate_bse_pages(self):
        raw=self.state
        raw.mkdir()
        def browser(evidence,stopping):
            (raw/"bj-visible-pages.json").write_text('[[["920001","合成甲"],["920001","合成乙"]]]')
        with patch("pmi.market_data.stock_lookup.daily.browser_pages",side_effect=browser):
            with self.assertRaisesRegex(ValueError,"重复"): bse_catalog(raw,str(DAY))

    def test_sh_exchange_count_mismatch(self):
        count={"result":[{"PRODUCT_CODE":"01","LIST_NUM":"2","TRADE_DATE":"20261112"}]}
        page={"pageHelp":{"pageNo":1,"total":1},"result":[{"A_STOCK_CODE":"600001"}]}
        with patch("pmi.market_data.stock_lookup.exchanges.sh_stats",return_value=count), patch(
             "pmi.market_data.stock_lookup.exchanges.sse_page",return_value=page):
            with self.assertRaisesRegex(ValueError,"挂牌数"): sh_catalog(self.state,str(DAY))

    def test_project_lifespan_restart_and_closed(self):
        import asyncio
        from threading import Event
        from pmi.api import create_app
        from pmi.service_config import ServiceConfig
        self.state.mkdir()
        def start_and_stop():
            cfg = ServiceConfig(self.store.db.root,18081,("http://127.0.0.1:18082",),
                                stock_catalog_daily_root=self.state)
            app=create_app(cfg)
            finished=Event()
            def actual(state,store,**kw):
                try:
                    return update_stock_catalog(state,store,collect_fn=self.fetch,clock=lambda:self.now,**kw)
                finally:
                    finished.set()
            async def lifecycle():
                with patch("pmi.market_data.stock_lookup.daily.update_stock_catalog",side_effect=actual):
                    async with app.router.lifespan_context(app):
                        self.assertTrue(await asyncio.to_thread(finished.wait,5))
                        self.assertTrue(cfg.market_data._stock_lookup.timer.is_alive())
                self.assertFalse(cfg.market_data._stock_lookup.timer.is_alive())
            asyncio.run(lifecycle())
        start_and_stop()
        start_and_stop()
        self.assertEqual(self.calls,[str(DAY)])
        self.now += timedelta(days=3)
        start_and_stop()
        self.assertEqual(self.calls,[str(DAY),str(DAY+timedelta(days=3))])

    def test_midnight_during_same_project_session(self):
        from datetime import datetime
        from pmi.market_data.stock_lookup import StockLookup
        from pmi.market_data.stock_lookup.sources import SHANGHAI
        self.state.mkdir()
        app=StockLookup(self.store.db,catalog_root=self.state)
        self.addCleanup(app.close)
        clocks=iter([datetime(2026,11,20,23,58,tzinfo=SHANGHAI),
                     datetime(2026,11,20,23,59,tzinfo=SHANGHAI),
                     datetime(2026,11,21,0,0,tzinfo=SHANGHAI)])
        def advance(zone):
            self.assertEqual(zone,SHANGHAI)
            now=next(clocks); self.now=now.date(); return now
        def perform(state,store,**kw):
            update_stock_catalog(state,store,collect_fn=self.fetch,clock=lambda:self.now,**kw)
        def tick(seconds):
            if len(self.calls)==2: app.stop_event.set()
        with patch("pmi.market_data.stock_lookup.service.datetime") as wall, patch.object(
                app.stop_event,"wait",side_effect=tick), patch(
                "pmi.market_data.stock_lookup.daily.update_stock_catalog",side_effect=perform):
            wall.now.side_effect=advance
            app._schedule()
        self.assertEqual(self.calls,["2026-11-20","2026-11-21"])
