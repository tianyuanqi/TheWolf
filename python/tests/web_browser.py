"""由桌面交互测试独占。随机回环端口，同源提供构建产物和临时库，不开放测试控制接口。"""

import socket
import sys
import time
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from pmi.services import Services
from pmi.store.database import BEIJING
from pmi.web import create_app
from test_services import CERTS, Isolated, bar, interval
from test_services_etf import index
from test_services_overview import Market


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise AssertionError("隔离后端禁止外连")


class Fixture(Isolated):
    def reply(self, req):
        if req.target in ("SH", "SZ", "BJ"):
            return Market.reply(self, req)
        if req.source in ("mairui.hslt.list", "mairui.fd.list.etf"):
            # 隔离测试可暂缓单次合成响应，以便浏览器在它返回前取消两笔不同的任务。
            deadline = time.monotonic() + 30
            while (Path(root) / "hold-catalog").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            rows = super().reply(req)
            for row in rows:
                row["ssrq"] = "2024-11-01" if req.source == "mairui.hslt.list" else "2025-01-02"
            return rows
        if req.source == "mairui.jj.lsjz":
            # 观察池先于目录下载，净值历史从合成基金成立日起算。
            return [r for r in super().reply(req) if r["jzrq"] >= "2025-01-02"]
        if req.source == "mairui.hsstock.history":
            return [dict(t=str(day), sf=1) if str(day) == "2025-01-03" else bar(day) for day in interval(req)]
        if req.source == "mairui.hsstock.financial.capital" and self.sources.count(req.source) == 1:
            raise TimeoutError()
        if req.source == "sh.notices":
            return index([])
        return super().reply(req)


if __name__ == "__main__":
    root, day = sys.argv[1:3]
    fixture = Fixture()
    fixture.calls, fixture.unexpected, fixture.responses = [], [], {}
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
    sys.addaudithook(offline)
    services = Services(Path(root), fixture.send, CERTS, wait=lambda wake, seconds: wake.is_set(),
                        clock=lambda: datetime(2025, 1, int(day), 18, tzinfo=BEIJING))
    app = create_app(services, origin=origin)
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[2] / "apps/desktop/dist", html=True))
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error", proxy_headers=False))
    sock.listen()
    print(origin, flush=True)
    server.run(sockets=[sock])
    if fixture.unexpected:
        raise AssertionError(fixture.unexpected)
