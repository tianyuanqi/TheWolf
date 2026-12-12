"""正式 React 页面与合成服务联调，结束时回收本次临时服务和工作库。"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from overview_performance import opened, port, process, network_guard
from pmi.api import create_app
from pmi.market_data.etf_query.official import Batch, fact
from pmi.market_data.stock_lookup import StockSource
from pmi.service_config import ServiceConfig
from sqlite_fixture import initialize
from test_data_console import TODAY, NOW, URL, certificates, populate


def config(root, backend, frontend):
    return ServiceConfig(root / "db", backend, ("http://127.0.0.1:" + str(frontend),),
                         stock_source=StockSource(root / "source"))


class Provider:
    failed = False

    def collect(self, store, fund, job, old, stop):
        if job["console_kinds"] == ("shares",):
            if not self.failed:
                self.failed = True
                yield [], "隔离来源暂未返回份额"
            else:
                yield Batch([fact("daily", TODAY, TODAY, URL, {"shares": 1200})], b"{}"), ""


def serve(root, backend, frontend):
    import uvicorn

    sys.addaudithook(network_guard)
    settings = config(root, backend, frontend)
    stock = settings.market_data._stock_lookup
    stock.console.clock = lambda: NOW
    stock.etf_downloads.provider = Provider()
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port,
                log_level="warning", proxy_headers=False, access_log=False)


def check(root):
    db = root / "db"
    db.mkdir()
    source = root / "source"
    source.mkdir()
    certificates(source)
    initialize(db)
    backend, frontend = port(), port()
    while backend == frontend:
        frontend = port()
    configuration = config(root, backend, frontend)
    stock = configuration.market_data._stock_lookup
    populate(stock)
    stock.close()
    (root / "base.json").write_text(json.dumps(configuration.public_descriptor()))
    env = {key: value for key, value in os.environ.items() if not key.startswith("WOLF_")
           or key in {"WOLF_BROWSER_EXECUTABLE", "WOLF_PLAYWRIGHT_MODULE"}}
    env.update(WOLF_DEV_PORT=str(frontend), WOLF_BROWSER_CONFIG=str(root / "base.json"),
                            WOLF_VITE_CACHE=str(root / "vite-cache"), WOLF_UI_ORIGIN=f"http://127.0.0.1:{frontend}",
                            WOLF_CONSOLE_BACKEND=f"http://127.0.0.1:{backend}")
    try:
        with ExitStack() as stack:
            api = stack.enter_context(process([sys.executable, "-B", __file__, str(root), str(backend), str(frontend)],
                                              root, "service", env))
            web = stack.enter_context(process(["node", "apps/desktop/node_modules/vite/bin/vite.js", "apps/desktop", "--config",
                                              "apps/desktop/vite.config.ts", "--configLoader", "runner"], root, "web", env))
            deadline = time.monotonic() + 30
            while not (opened(backend) and opened(frontend)):
                if api.poll() is not None or web.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("隔离服务未就绪")
                time.sleep(.15)
            subprocess.run(["node", "apps/desktop/scripts/data_console_browser.mjs"], env=env, check=True, timeout=100)
    finally:
        assert not opened(backend) and not opened(frontend)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        serve(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    else:
        with TemporaryDirectory(prefix="wolf-console-browser-", dir="/private/tmp") as name:
            check(Path(name))
