"""由桌面交互测试独占。随机回环端口，同源提供构建产物和临时库，不开放测试控制接口。"""

import socket
import sys
import time
from datetime import date, datetime
from math import sin
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from pmi.services import Services
from pmi.store.database import BEIJING
from pmi.web import create_app
from test_services import CORE_POOL, CERTS, Isolated, bar, interval
from test_services_etf import index
from test_services_overview import Market


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise AssertionError("隔离后端禁止外连")


class Fixture(Isolated):
    def listed(self, sid):
        return self.core_start if sid in CORE_POOL else "2025-01-02"

    def reply(self, req):
        # 跨日增量时分批发布。未到的来源返回对应格式的空结果。
        if (Path(root) / "pending-close").exists():
            if req.target == "000688.SH" or req.source == "mairui.jj.lsjz":
                return []
            if req.source == "bj.turnover":
                return b"null([])"
            if req.source == "sse.JJGM_SEARCH_L":
                return {**super().reply(req), "result": []}
        # 给总览可辨的区间走势、正负方向和分位水位，便于核对缩放与同轴对齐。
        if req.source == "mairui.hsindex.history":
            rows = []
            for on in interval(req):
                n = on.toordinal() + int(req.target[3:6])
                close = round(3200 + 190 * sin(n / 67) + 65 * sin(n / 10) + 18 * sin(n * 1.7), 2)
                opening = round(close + 26 * sin(n / 1.3), 2)
                rows.append(dict(t=str(on), o=opening, h=max(opening, close) + 15, l=min(opening, close) - 10,
                                 c=close, v=40000000 + n, a=450000000000 + n))
            return rows
        if req.target == "SH":
            stamp = req.params["date"]
            n = date.fromisoformat(stamp).toordinal()
            value = round(6800 + 1200 * sin(n / 31) + 500 * sin(n / 3), 2)
            return dict(result=[dict(TRADE_DATE=stamp, PRODUCT_CODE=k, TRADE_AMT=str(value)) for k in ("01", "03")])
        if req.target in ("SZ", "BJ"):
            return Market.reply(self, req)
        if req.source in ("mairui.hslt.list", "mairui.fd.list.etf"):
            # 隔离测试可暂缓单次合成响应，以便浏览器在它返回前取消两笔不同的任务。
            deadline = time.monotonic() + 30
            while (Path(root) / "hold-catalog").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            if req.source == "mairui.fd.list.etf" and (Path(root) / "timeout-etf-catalog").exists():
                raise TimeoutError()
            rows = super().reply(req)
            for row in rows:
                row["ssrq"] = "2024-11-01" if req.source == "mairui.hslt.list" else self.listed(row["dm"])
            return rows
        if req.source == "mairui.jj.lsjz":
            # 观察池先于目录下载，净值历史从合成基金成立日起算。
            rows = [r for r in super().reply(req) if r["jzrq"] >= self.listed(req.target)]
            # 单只查询的三日样例为人民币、美元、人民币，核对图例与原币读数。
            if req.target not in CORE_POOL:
                for row in rows:
                    if row["jzrq"] == "2025-01-03":
                        row.update(dwjz="0.28", ljjz="0.42", currency="USD")
            return rows
        if req.source == "sse.yunhq" and req.target in CORE_POOL:
            prices = super().reply(req)
            for entry in prices["kline"]:
                n = date.fromisoformat(entry[0]).toordinal()
                close = round(2.1 + .19 * sin(n / 31) + .07 * sin(n / 5), 3)
                entry[1:5] = [close, close, close, close]
                entry[-1] = round((5 + sin(n / 17)) * 1e8) * (3 if entry[0] == "2025-01-06" else 1)
            return prices
        if req.source == "sse.JJGM_SEARCH_L" and req.target in CORE_POOL:
            daily = super().reply(req)
            n = CORE_POOL.index(req.target)
            on = date.fromisoformat(req.params["date"]).day
            daily["result"][0]["TOT_VOL"] = 300000 + (n - 1) * 10000 * (on % 5)
            return daily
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
    fixture.core_start = sys.argv[3] if len(sys.argv) > 3 else "2025-01-02"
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
