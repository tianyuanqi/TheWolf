"""正式 React 页面与合成服务联调，结束时回收本次临时服务和工作库。"""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from overview_performance import opened, port, process, network_guard
from pmi.api import create_app
from pmi.market_data import run_log
from pmi.market_data.etf_query.download import append_facts
from pmi.market_data.etf_query.official import Batch, fact
from pmi.market_data.stock_lookup import StockSource
from pmi.service_config import ServiceConfig
from sqlite_fixture import initialize
from stock_market_fixture import put
from test_data_console import TODAY, NOW, URL, certificates, populate
import test_stock_szse_closing_capital as closing


def config(root, backend, frontend, publication):
    hosts = ("www.szse.cn", "disc.static.szse.cn") if publication else ()
    return ServiceConfig(root / "db", backend, ("http://127.0.0.1:" + str(frontend),),
                         stock_source=StockSource(root / "source", hosts=hosts))


class Provider:
    failed = False

    def collect(self, store, fund, job, old, stop):
        if job["console_kinds"] == ("shares",):
            if not self.failed:
                self.failed = True
                yield [], "隔离来源暂未返回份额"
            else:
                yield Batch([fact("daily", TODAY, TODAY, URL, {"shares": 1200})], b"{}"), ""


@contextmanager
def delayed_capital(root, stock):
    """首次行情超时，第一次股本返回旧日期。等浏览器看到新行情后才放行同日股本。"""
    run_log.configure(root / "logs")
    stock.console.clock = lambda: closing.NOW
    market = closing.ClosingExchange()
    market.bars.append([closing.TODAY, "11", "11", "11", "11", None, None, 100, 110000])

    def exchange(*args, **kwargs):
        if not market.requests:
            market.requests.append("timeout")
            raise TimeoutError()
        try:
            return market.exchange(*args, **kwargs)
        finally:
            (root / "sends").write_text(json.dumps(market.requests))

    wait = stock.console.stop.wait

    def wait_for_page(seconds):
        if seconds != 300:
            return wait(seconds)
        deadline = time.monotonic() + 45
        while not (root / "next").exists():
            if time.monotonic() > deadline or wait(.05):
                return True
        market.index = dict(lastDate=closing.TODAY, data=[dict(now_zgb="3.00")])
        return False

    with (patch("pmi.market_data.stock_lookup.listing.listing_for", return_value=(
            closing.NOW.date(), "https://www.szse.cn/test/listing", root / "listing.json")),
          patch.object(StockSource, "read_url", side_effect=exchange),
          patch("pmi.market_data.data_console.may_recheck", return_value=True),
          patch.object(stock.console.stop, "wait", side_effect=wait_for_page)):
        yield


def slow_console(settings, stock):
    stock.console.clock = lambda: NOW
    # 让测试在首次盘点尚未完成时打开页面，不依赖浏览器启动速度。
    from threading import Event
    opened_console = Event()
    measure, snapshot = stock.console.measure_storage, settings.market_data.stock_lookup.snapshot
    def slow_inventory():
        opened_console.wait(20)
        measure()
    def read_console(**options):
        try:
            return snapshot(**options)
        finally:
            opened_console.set()
    stock.console.measure_storage = slow_inventory
    settings.market_data.stock_lookup.snapshot = read_console
    stock.etf_downloads.provider = Provider()


def serve(root, backend, frontend, publication):
    import uvicorn

    sys.addaudithook(network_guard)
    settings = config(root, backend, frontend, publication)
    stock = settings.market_data._stock_lookup
    with ExitStack() as stack:
        if publication:
            stack.enter_context(delayed_capital(root, stock))
        else:
            slow_console(settings, stock)
        uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port,
                    log_level="warning", proxy_headers=False, access_log=False)


def check_publication(root, settings):
    requests = json.loads((root / "sends").read_text())
    assert requests == ["timeout", "data", "stockKeyIndexGeneralization", "stockKeyIndexGeneralization"], requests
    stock = settings.market_data._stock_lookup
    try:
        with stock.store.db.read() as c:
            assert stock.store.read(c, "api-job:" + closing.SID) is None
            shares = stock.store.read(c, f"api-total-shares:{closing.SID}:{closing.TODAY}")
            assert shares["shares"] == 300000000
        run, = stock.console.snapshot()["runs"]
        assert run["items"][0]["status"] == "updated" and not run["retry"]
    finally:
        stock.close()
    rows = [json.loads(line) for line in (root / "logs" / "backend.log").read_text().splitlines()]
    events = [row["event"] for row in rows]
    transfers = [(r["event"], r["kind"]) for r in rows if r["event"] in
                 ("source.send", "source.received", "source.failed", "source.retry")]
    assert transfers == [
        ("source.send", "prices"), ("source.failed", "prices"), ("source.retry", "prices"),
        ("source.send", "prices"), ("source.received", "prices"),
        ("source.send", "capital"), ("source.received", "capital"),
        ("source.send", "capital"), ("source.received", "capital"),
    ], transfers
    assert {"publication.wait", "source.retry", "validation.passed"} <= set(events)
    assert events.count("batch.start") == events.count("batch.end") == 1
    print("单次提交、超时恢复、跨页只读、同日股本自动补齐、库内回执和本地日志通过")


def check(root, publication):
    db = root / "db"
    db.mkdir()
    source = root / "source"
    source.mkdir()
    if publication:
        put(source / "markets" / "manual.json", {"markets": ["SZ"]})
        put(root / "listing.json", {"code": closing.CODE, "listed_on": closing.TODAY})
    else:
        certificates(source)
    initialize(db)
    backend, frontend = port(), port()
    while backend == frontend:
        frontend = port()
    configuration = config(root, backend, frontend, publication)
    stock = configuration.market_data._stock_lookup
    if publication:
        closing.seed_console(stock)
    else:
        populate(stock)
        # 旧资料仍在，当前目录已经没有这只基金。预览时应单独跳过。
        with stock.store.transaction() as c:
            append_facts(c, "519999.SH", [fact("daily", TODAY, TODAY, URL, {"shares": 500})], TODAY)
    stock.close()
    (root / "base.json").write_text(json.dumps(configuration.public_descriptor()))
    env = {key: value for key, value in os.environ.items() if not key.startswith("WOLF_")
           or key in {"WOLF_BROWSER_EXECUTABLE", "WOLF_PLAYWRIGHT_MODULE"}}
    env.update(WOLF_DEV_PORT=str(frontend), WOLF_BROWSER_CONFIG=str(root / "base.json"),
                            WOLF_VITE_CACHE=str(root / "vite-cache"), WOLF_UI_ORIGIN=f"http://127.0.0.1:{frontend}",
                            WOLF_CONSOLE_BACKEND=f"http://127.0.0.1:{backend}")
    try:
        with ExitStack() as stack:
            mode = "publication" if publication else "console"
            api = stack.enter_context(process([sys.executable, "-B", __file__, str(root), str(backend), str(frontend), mode],
                                              root, "service", env))
            web = stack.enter_context(process(["node", "apps/desktop/node_modules/vite/bin/vite.js", "apps/desktop", "--config",
                                              "apps/desktop/vite.config.ts", "--configLoader", "runner"], root, "web", env))
            deadline = time.monotonic() + 30
            while not (opened(backend) and opened(frontend)):
                if api.poll() is not None or web.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("隔离服务未就绪")
                time.sleep(.15)
            args = [str(root), closing.SID, closing.NAME, closing.TODAY] if publication else []
            subprocess.run(["node", "apps/desktop/scripts/data_console_browser.mjs", *args], env=env, check=True, timeout=100)
        if publication:
            check_publication(root, config(root, backend, frontend, publication))
    finally:
        assert not opened(backend) and not opened(frontend)


if __name__ == "__main__":
    if len(sys.argv) == 5:
        serve(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "publication")
    else:
        for delayed in (False, True):
            with TemporaryDirectory(prefix="wolf-console-browser-", dir="/private/tmp") as name:
                check(Path(name).resolve(), delayed)
