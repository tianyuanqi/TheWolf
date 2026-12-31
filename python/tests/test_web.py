"""在进程内调用 FastAPI 的 ASGI 接口，运行真实生命周期，来源只使用合成回包。"""

import asyncio
import json
import sys
import time
from datetime import datetime, timedelta
from threading import Event
from unittest.mock import patch
from urllib.parse import quote

from pmi.sources import f10
from pmi.store.schema import SCHEMA_VERSION
from pmi.web import create_app
from pmi.web.local import local_services

from test_services import CORE_POOL, A, B, C, ETF, STOCK, Isolated, bar
from test_services_etf import index, notice
import test_services_overview
import test_services_stock


async def request(app, method, path, body, origin):
    route, _, query = path.partition("?")
    headers = [(b"host", b"127.0.0.1"), (b"content-type", b"application/json")]
    if origin:
        headers.append((b"origin", origin.encode()))
    scope = {"type": "http", "method": method, "path": "/api/" + route, "scheme": "http",
             "headers": headers, "query_string": quote(query, safe="=&").encode()}
    incoming = asyncio.Queue()
    incoming.put_nowait({"type": "http.request", "body": json.dumps(body).encode() if body is not None else b""})
    responses = []

    async def send(message):
        responses.append(message)

    await app(scope, incoming.get, send)
    raw = b"".join(part["body"] for part in responses[1:])
    return responses[0]["status"], json.loads(raw)


class Web(Isolated):
    def setUp(self):
        super().setUp()
        self.loop = self.enterContext(asyncio.Runner())
        self.lifespan = None
        self.addCleanup(self.disconnect)
        self.connect(self.app)

    def connect(self, services):
        self.disconnect()
        self.web = create_app(services)
        self.lifespan = self.web.router.lifespan_context(self.web)
        self.loop.run(self.lifespan.__aenter__())

    def disconnect(self):
        if self.lifespan:
            self.loop.run(self.lifespan.__aexit__(None, None, None))
            self.lifespan = None

    def call(self, method, path, body=None, *, status=200, origin=None):
        code, result = self.loop.run(request(self.web, method, path, body, origin))
        self.assertEqual(code, status, str(result)[:300] if code != status else "")
        return result

    def reply(self, req):
        if req.target in ("SH", "SZ", "BJ"):
            return test_services_overview.Market.reply(self, req)
        return super().reply(req)

    def get(self, path):
        return self.call("GET", path)

    def run_job(self, path, body=None):
        ticket = self.call("POST", path, body, status=202)
        self.assertEqual(ticket["status"], "queued")
        deadline = time.monotonic() + 90
        while ticket["status"] in ("queued", "running"):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01 if path != "overview/update" else 0.2)
            ticket = self.get(f"updates/{ticket['job_id']}")
        return ticket

    def test_empty_to_retry_increment_and_restart(self):
        health = self.get("health")
        self.assertEqual(set(health), {"instance_id", "db_id", "schema_version", "writable"})
        self.assertTrue(health["writable"])
        self.assertEqual(health["schema_version"], SCHEMA_VERSION)
        self.assertEqual(self.get("inventory")["items"], [])
        self.assertEqual(self.get("securities"), [])
        self.assertEqual(self.get("updates"), [])
        self.assertEqual([b["used"] for b in self.get("balances")], [0, 0])
        self.assertEqual(self.get("settings"), {"years": 3})
        self.assertEqual(self.get("overview")["indices"]["000001.SH"]["bars"], [])
        self.assertFalse(self.calls)
        self.assertEqual(self.run_job("catalog/update")["status"], "succeeded")
        for query in ("00001", "科技", "SLKJ"):
            self.assertEqual(self.get("securities?q=" + query)[0]["sid"], STOCK)
        self.assertEqual(len(self.get("securities?q=hcjj")), 6)
        self.call("PUT", "favorites/" + STOCK, {"enabled": True})
        self.call("POST", "recent/" + STOCK)
        self.assertEqual(len(self.calls), 2)

        capital = "mairui.hsstock.financial.capital"
        self.responses[capital] = TimeoutError()
        failed = self.run_job(f"securities/{STOCK}/update")
        self.assertTrue(failed["retryable"])
        self.assertEqual(failed["status"], "partial")
        self.assertIn("超时", failed["reason"])
        self.assertEqual(self.get("stocks/" + STOCK)["chart"]["bars"][0]["amount_yuan"], "123.456")
        self.assertTrue(self.get("inventory?pending=true&kind=stock")["items"][0]["gaps"])
        self.calls.clear()
        del self.responses[capital]
        job = failed["job_id"]
        self.assertEqual(self.run_job(f"updates/{job}/retry")["status"], "succeeded")
        self.assertEqual(self.sources, [capital])
        details = self.get(f"updates/{job}/details")
        self.assertEqual(details[-1]["retry_of"], details[-2]["job_id"])
        self.call("POST", f"updates/{job}/retry", status=400)
        self.assertEqual(self.get("stocks/" + STOCK)["valuations"][-1]["market_cap"], "10000")
        self.assertEqual(self.run_job(f"securities/{ETF}/update")["status"], "succeeded")
        self.assertEqual(self.get("etfs/" + ETF)["rows"][-1]["flow_yuan"], "40000")
        self.assertFalse(any("notices" in name for name in self.sources))
        self.at += timedelta(days=1)
        self.calls.clear()
        self.assertEqual(self.get("balances")[0]["used"], 0)
        self.assertEqual(self.get("inventory?q=科技")["items"][0]["gaps"][0]["dates"], [str(C)])
        preview = self.call("POST", "updates/preview", {})
        self.assertEqual((preview["count"], preview["estimated_requests"]), (2, 3))
        body = {k: preview[k] for k in ("first", "last", "targets")}
        self.assertFalse(self.calls)
        self.assertEqual(self.run_job("updates", body)["status"], "succeeded")
        self.assertEqual(self.calls[0][2], {"start": str(C), "end": str(C)})
        self.assertEqual(self.get("inventory")["pending"], 0)
        # 批量只接续行情，单只再确认一次跨日股本，重启后两者均已齐。
        self.calls.clear()
        self.assertEqual(self.run_job(f"securities/{STOCK}/update")["sent_requests"], 1)
        self.assertEqual(self.sources, [capital])
        self.calls.clear()
        self.connect(self.start())
        self.assertEqual(self.get("health")["db_id"], health["db_id"])
        self.assertNotEqual(self.get("health")["instance_id"], health["instance_id"])
        self.assertEqual(self.get("favorites"), self.get("recent"))
        self.assertEqual(self.get("favorites")[0]["traded_on"], str(C))
        self.assertEqual(self.get("etfs/" + ETF)["rows"][-1]["flow_yuan"], "0")
        self.assertEqual(self.run_job(f"securities/{STOCK}/update")["status"], "no_change")
        self.assertFalse(self.calls)

    def test_market_all_indices_and_turnover_then_increment(self):
        # 合成三所日报使用两板合并后的表头，窗口从 2022 年起。
        self.at = self.at.replace(year=2025, day=2)
        self.assertEqual(self.run_job("overview/update")["status"], "succeeded")
        data = self.get("overview")
        self.assertEqual(list(data["indices"]), ["000001.SH", "399001.SZ", "399006.SZ", "000688.SH"])
        self.assertEqual(data["as_of"], "2025-01-02")
        self.assertTrue(all(chart["latest_date"] == data["as_of"] for chart in data["indices"].values()))
        self.assertEqual(data["national_team"]["valid_count"], 4)
        self.assertEqual(data["national_team"]["day_yuan"], self.get("flows")["daily"][-1]["flow_yuan"])
        self.assertEqual(data["turnover"][-1]["amounts"]["BJ"], "0")
        self.assertEqual(data["turnover"][-1]["total_yuan"], "646000000.00")
        self.assertEqual(len(data["indices"]["000001.SH"]["bars"][-1]["averages"]), 8)
        saved = self.call("PUT", "overview/anchors", {"sync": True, "slot": "low",
                                                     "sid": "000001.SH", "date": "2024-12-31"})
        self.assertTrue(all(v["low_close"] == "10" for v in saved["items"].values()))
        self.calls.clear()
        self.connect(self.start())
        month = self.get("overview?period=month&pct_mode=anchor")
        self.assertTrue(month["indices"]["000688.SH"]["bars"])
        self.assertEqual(month["turnover_percentile"]["sample_days"], 2)
        self.assertEqual(month["anchors"], saved)
        self.assertEqual(self.run_job("overview/update")["status"], "no_change")
        self.assertFalse(self.calls)
        self.at += timedelta(days=1)
        self.assertEqual(self.run_job("overview/update")["sent_requests"], 4 + 2 * len(CORE_POOL))
        self.assertEqual(len(self.calls), 7 + 4 * len(CORE_POOL))

    def test_overview_inputs_and_empty_dates(self):
        path = "overview/anchors"
        before = self.get("overview")
        self.assertIsNone(before["as_of"])
        self.assertTrue(all(chart["latest_date"] is None for chart in before["indices"].values()))
        self.assertIsNone(before["updated_at"])
        self.assertEqual(before["turnover_percentile"]["sample_days"], 0)
        self.assertFalse(self.call("PUT", path, {"sync": False})["sync"])
        body = {"sync": True, "slot": "high", "sid": "399006.SZ", "date": "2024-01-01"}
        for invalid in ({"date": "2024-02-30"}, {"date": 0}, {"slot": "open"}, {"sync": 1}, {"extra": True}):
            self.call("PUT", path, body | invalid, status=422)
        self.call("PUT", path, body | {"sid": STOCK}, status=400)
        self.call("PUT", path, {"slot": "low", "sync": True}, status=400)
        saved = self.call("PUT", path, body)
        for item in saved["items"].values():
            self.assertEqual(item["high_date"], body["date"])
            self.assertIsNone(item["high_close"])
        cleared = self.call("PUT", path, body | {"date": None})
        self.assertEqual(cleared, before["anchors"])
        self.assertEqual(self.get("overview?pct_mode=anchor")["turnover_percentile"]["effective_mode"], "1y")
        error = self.call("GET", "overview?pct_mode=custom&pct_start=2024-01-03&pct_end=2024-01-02", status=400)
        self.assertEqual(error["detail"], "起始日期不能晚于结束日期")
        self.call("GET", "overview?pct_mode=custom", status=400)
        self.assertFalse(self.calls)

    def test_pool_and_reports_independent_of_daily_download(self):
        self.assertEqual({m["sid"] for m in self.get("flows")["members"]}, set(CORE_POOL))
        self.assertFalse(self.calls)
        self.run_job("catalog/update")
        self.calls.clear()
        self.assertEqual(self.run_job("flows/update")["status"], "succeeded")
        self.assertFalse(any("notices" in name for name in self.sources))
        data = self.get("flows")
        self.assertEqual(data["daily"][-1]["valid_flow"], 4)
        self.assertEqual(data["daily"][-1]["flow_yuan"], "160000")
        self.assertEqual(next(r for r in data["daily"] if r["date"] == str(A))["valid_flow"], 0)
        sid = CORE_POOL[0]
        rows = next(m for m in data["members"] if m["sid"] == sid)["rows"]
        self.assertEqual([{k: v for k, v in r.items() if k not in ("amt_ratio_20", "ma20_amount_yuan")}
                          for r in rows], self.get("etfs/" + sid)["rows"])
        self.calls.clear()
        self.responses["sh.notices"] = index([])
        self.run_job("flows/reports")
        self.assertEqual(self.sources, ["sh.notices"] * 4)
        self.responses["sh.notices"] = index([notice(ETF)])
        self.responses["sh.etf.report"] = TimeoutError()
        self.assertIn("超时", self.run_job(f"etfs/{ETF}/reports")["reason"])
        self.assertTrue(self.get("etfs/" + ETF)["notices"])
        self.assertEqual(self.get("flows")["daily"][-1]["valid_flow"], 4)

    def test_flows_keep_previous_summary_when_only_last_price_has_arrived(self):
        prior, today = test_services_overview.Market._staggered_close(self)
        self.calls.clear()
        home = self.get("overview")["national_team"]
        page = self.get(f"flows?pool_id={home['pool_id']}")
        self.assertEqual(page["as_of"], str(prior))
        self.assertEqual(page["updated_at"], self.at.isoformat())
        self.assertEqual(page["daily"][-2]["flow_yuan"], home["day_yuan"])
        self.assertIsNone(page["daily"][-1]["flow_yuan"])
        self.assertEqual(page["summary"]["streak"], 20)
        for n in ("5", "20"):
            self.assertEqual(page["summary"]["pool_totals"][n], home["totals"][n])
        self.assertTrue(all(m["latest_assets_yuan"] is not None for m in page["members"]))
        # 仅有场内价、全窗口从未出现有效净申赎时，收盘日才退回行情日。
        with patch.object(self.app, "window", return_value=(today, today)):
            tail = self.get("flows")
        self.assertEqual(tail["as_of"], str(today))
        self.assertEqual(tail["summary"]["streak"], 0)
        self.assertIsNone(tail["summary"]["total_assets_yuan"])
        self.assertFalse(self.calls)

    def test_pool_edit_binding_scopes_and_delete_fallback(self):
        data = self.get("flows")
        home = data["active_pool_id"]
        self.assertIsNone(data["as_of"])
        self.assertTrue(all(not m["cached"] and not m["rows"] for m in data["members"]))
        self.assertEqual(self.call("DELETE", f"flow-pools/{home}", status=400)["detail"], "至少保留一个观察池")
        for name in ("   ", " 国家队核心宽基 "):
            self.call("POST", "flow-pools", {"name": name}, status=400)
        for bad in ("510050", "01234a.SH", "510050.BJ"):
            self.call("POST", "flow-pools", {"name": "无效", "members": [bad]}, status=400)
        pool = self.call("POST", "flow-pools", {"name": " 新池 "})
        self.assertEqual((pool["name"], pool["is_home"], pool["members"]), ("新池", False, []))
        pool_id = pool["pool_id"]
        path, body = f"flow-pools/{pool_id}", {"pool_id": pool_id}
        self.call("PUT", path + "/home")
        self.assertEqual(self.get("overview")["national_team"]["member_count"], 0)
        for route in ("flows/update", "flows/reports"):
            self.assertEqual(self.call("POST", route, body, status=400)["detail"], "当前观察池暂无成员")
        self.call("PATCH", path, {"name": "改名", "members": [ETF, ETF]})
        self.call("PATCH", path, {"members": [CORE_POOL[0], "1.SH"]}, status=400)
        self.call("PUT", "flow-pools/999/home", status=400)
        self.assertEqual(self.get("flows")["active_pool_id"], pool_id)
        team = self.get("overview")["national_team"]
        self.assertEqual((team["pool_id"], team["pool_name"], team["member_count"]), (str(pool_id), "改名", 1))
        self.assertFalse(self.calls)
        with patch.object(self.app, "window", return_value=(A, B)):
            self.assertEqual(self.run_job("overview/update")["status"], "succeeded")
            team = self.get("overview")["national_team"]
            self.assertEqual((team["day_yuan"], team["daily"][-1]["amount_yuan"]), ("40000", "40000"))
        self.assertEqual({sid for _, sid, _, _ in self.calls if sid.endswith((".SH", ".SZ"))},
                         {ETF, "000001.SH", "399001.SZ", "399006.SZ", "000688.SH"})
        self.assertEqual(self.get("etfs/" + ETF)["rows"][-1]["flow_yuan"], "40000")
        self.assertTrue(self.get("inventory")["items"][0]["can_update"])
        self.calls.clear()
        self.call("PUT", f"flow-pools/{home}/home")
        self.assertEqual(self.get("flows")["active_pool_id"], home)
        self.assertEqual(len(self.get(f"flows?pool_id={pool_id}")["members"]), 1)
        self.responses["sh.notices"] = index([])
        self.run_job("flows/reports", body)
        self.assertEqual([(source, target) for source, target, *_ in self.calls], [("sh.notices", ETF)])
        self.calls.clear()
        self.at += timedelta(days=1)
        with patch.object(self.app, "window", return_value=(A, C)):
            self.assertEqual(self.run_job("flows/update", body)["status"], "succeeded")
        self.assertEqual({sid for _, sid, _, _ in self.calls}, {ETF})
        self.assertNotIn("sh.notices", self.sources)
        self.calls.clear()
        self.run_job("catalog/update", {"kind": "etf"})
        self.assertEqual(self.sources, ["mairui.fd.list.etf"])
        self.assertTrue(all(x["kind"] == "etf" for x in self.get("securities?kind=etf&q=hcjj")))
        self.assertTrue(self.get("securities?kind=etf&q=510123")[0]["cached"])
        self.call("PUT", path + "/home")
        self.connect(self.start())
        self.assertEqual(self.get("flows")["active_pool_id"], pool_id)
        remaining = self.call("DELETE", path)
        self.assertEqual([(p["pool_id"], p["is_home"]) for p in remaining], [(home, True)])
        self.call("GET", f"flows?pool_id={pool_id}", status=400)
        self.assertEqual(self.get("etfs/" + ETF)["rows"][-1]["flow_yuan"], "0")

    def test_market_event_dates_filters_edit_delete_and_restart(self):
        path = "market-events"
        item = {"event_date": "2024-01-06", "title": " 周末会议 ", "url": "https://example.invalid/a"}
        for bad, status in [({"event_date": "2024-02-31"}, 422), ({"event_date": "20240106"}, 422),
                            ({"tag": "未分类"}, 422), ({"url": "javascript:alert(1)"}, 400),
                            ({"url": "https://"}, 400), ({"title": "  "}, 400)]:
            self.call("POST", path, item | bad, status=status)
        weekend = self.call("POST", path, item)
        self.assertEqual((weekend["event_date"], weekend["trading_date"], weekend["shifted"]),
                         ("2024-01-06", "2024-01-08", True))
        single = f"{path}/{weekend['event_id']}"
        edit = self.call("PATCH", single, {"starred": True})
        self.assertEqual((edit["title"], edit["url"], edit["starred"]), ("周末会议", item["url"], True))
        self.call("PATCH", single, {"url": "file:///tmp"}, status=400)
        holiday = self.call("POST", path, {"event_date": "2024-10-01", "tag": "市场观察", "title": "节日"})
        self.assertEqual((holiday["trading_date"], holiday["shifted"]), ("2024-10-08", True))
        trading = self.call("POST", path, item | {"event_date": "2023-12-29"})
        self.assertFalse(trading["shifted"])
        self.connect(self.start())
        self.assertEqual(self.get(path + "?year=2024"), {"events": [holiday, edit], "years": [2024, 2023]})
        self.assertEqual(self.get(path + "?tag=政策/会议&starred_only=true")["events"], [edit])
        self.call("PATCH", single, {"event_date": "2024-02-31"}, status=422)
        edited = self.call("PATCH", single, {"title": "复盘", "event_date": "2024-01-09", "url": None, "note": "已核对"})
        self.assertEqual((edited["event_date"], edited["trading_date"], edited["shifted"]),
                         ("2024-01-09", "2024-01-09", False))
        self.assertEqual((edited["url"], edited["starred"], edited["note"]), (None, True, "已核对"))
        self.assertEqual(self.call("DELETE", single), {"deleted": edited})
        self.assertFalse(self.get(path + "?starred_only=true")["events"])
        self.assertFalse(self.calls)

    def test_settings_optional_calibration_and_preview_scope(self):
        for years in [5, 10, 3]:
            self.assertEqual(self.call("PUT", "settings", {"years": years}), {"years": years})
        for value in (-1, True):
            self.call("POST", "balances/calibrate", {"alias": "甲", "used": value}, status=422)
        balances = self.call("POST", "balances/calibrate", {"alias": "甲", "used": 2})
        self.assertEqual(balances[1]["status"], "当前")
        self.assertFalse(self.calls)
        self.run_job("catalog/update")
        self.assertEqual(self.calls[0][3], "乙")
        self.call("PUT", "settings", {"years": 4}, status=422)
        self.call("POST", f"securities/{ETF}/update", {"finance": True}, status=400)
        self.call("POST", f"etfs/{STOCK}/reports", status=400)
        self.call("GET", "stocks/920001.BJ", status=400)
        self.call("POST", "catalog/update", origin="https://invalid.test", status=403)
        self.assertEqual(len(self.calls), 2)
        args = {"sid": STOCK, "history": True}
        pre = self.call("POST", "updates/preview", args)
        self.at += timedelta(days=1)
        args.update({k: pre[k] for k in ("first", "last", "targets")})
        self.call("POST", "updates", args, status=400)
        self.assertEqual(len(self.calls), 2)

    def test_retry_waits_for_discovered_pdf(self):
        self.run_job("catalog/update")
        self.responses["sh.notices"] = TimeoutError()
        failed = self.run_job(f"etfs/{ETF}/reports")
        job = failed["job_id"]
        self.responses["sh.notices"] = index([notice(ETF)])
        during = []

        def pdf(_):
            during.append(self.app.record(job).status)
            raise TimeoutError()

        self.responses["sh.etf.report"] = pdf
        result = self.run_job(f"updates/{job}/retry")
        self.assertEqual(during, ["running"])
        self.assertEqual(result["status"], "partial")
        self.assertIn("超时", result["reason"])
        self.assertTrue(result["retryable"])

    def test_bad_manifest_does_not_block_cached_data(self):
        self.run_job("catalog/update")
        private = self.root / "synthetic"
        private.mkdir()
        (private / "mairui-certificates.json").write_text("{")
        self.connect(local_services(self.root, private))
        self.assertTrue(self.get("securities?q=科技"))
        result = self.run_job("catalog/update")
        self.assertEqual(result["sent_requests"], 0)
        self.assertIn("证书清单", result["reason"])
        self.assertTrue(result["retryable"])

    def test_valid_before_switches_at_beijing_midnight(self):
        private = self.root / "synthetic"
        private.mkdir()
        entries = [
            dict(alias="备用", account="乙", file="backup.licence", limit=5,
                 valid_until="2024-01-04", valid_before="2024-01-05"),
            dict(alias="首选", account="甲", file="first.licence", limit=5, valid_before="2024-01-04"),
        ]
        (private / "mairui-certificates.json").write_text(json.dumps(dict(current="first.licence", certificates=entries)))
        backup = private / "backup.licence"
        backup.write_text("synthetic-backup-only")
        backup.chmod(0o600)
        with patch("pmi.services.datetime") as clock, patch("pmi.sources.core.HTTPSConnection") as connection:
            clock.now.return_value = datetime.fromisoformat("2024-01-03T15:59:59+00:00")
            self.connect(local_services(self.root, private))
            self.assertEqual([(b["alias"], b["status"]) for b in self.get("balances")],
                             [("首选", "当前"), ("备用", "备用")])
            clock.now.return_value += timedelta(seconds=1)
            self.assertEqual([b["status"] for b in self.get("balances")], ["已到期", "当前"])
            connection.assert_not_called()
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.getheader.return_value = None
            response.will_close = False
            response.read.side_effect = [b'[{"dm":"000012.SZ","mc":"AB"}]', b'[{"dm":"510123.SH","mc":"CD"}]']
            job = self.run_job("catalog/update")
            self.assertEqual(job["status"], "succeeded")
            connection.assert_called_once()
            connection.return_value.close.assert_called_once()
            self.assertEqual([b["used"] for b in self.get("balances")], [0, 2])
            self.assertEqual([r["cert_alias"] for r in self.get(f"updates/{job['job_id']}/details")], ["备用"] * 2)

    def test_reject_conflicting_dates_or_unknown_current(self):
        private = self.root / "synthetic"
        private.mkdir()
        for current, dates, field in [
            ("first.licence", {"valid_until": "2024-01-04", "valid_before": "2024-01-04"}, "valid_before"),
            ("missing.licence", {}, "current"),
        ]:
            with self.subTest(field=field):
                config = dict(current=current, certificates=[
                    dict(alias="备用", account="乙", file="backup.licence", limit=5),
                    dict(alias="首选", account="甲", file="first.licence", limit=5, **dates)])
                (private / "mairui-certificates.json").write_text(json.dumps(config))
                self.connect(local_services(self.root, private))
                self.assertEqual(self.get("balances"), [])
                result = self.run_job("catalog/update")
                self.assertEqual(result["sent_requests"], 0)
                self.assertIn(field, result["reason"])

    def test_cancel_queued_and_running_then_resume_only_the_missing_part(self):
        entered, release = Event(), Event()
        self.addCleanup(release.set)

        def hold(req):
            entered.set()
            release.wait(timeout=10)
            return self.reply(req)

        self.responses["mairui.hslt.list"] = hold
        current = self.call("POST", "catalog/update", status=202)["job_id"]
        self.assertTrue(entered.wait(timeout=5))
        queued = self.call("POST", "catalog/update", status=202)["job_id"]
        self.responses["sh.notices"] = index([])
        other = self.call("POST", "flows/reports", status=202)["job_id"]
        ticket = self.call("POST", f"updates/{queued}/cancel")
        self.assertEqual((ticket["status"], ticket["reason"], ticket["retryable"], ticket["sent_requests"]),
                         ("cancelled", "用户手动取消", True, 0))
        self.assertEqual(self.get(f"updates/{current}")["status"], "running")
        child = self.get(f"updates/{current}/details")[0]["job_id"]
        self.call("POST", f"updates/{child}/cancel", status=400)
        pending = self.call("POST", f"updates/{current}/cancel")
        self.assertEqual((pending["status"], pending["retryable"]), ("cancelling", False))
        self.call("POST", f"updates/{current}/retry", status=400)
        release.set()
        self.web.state.worker.submit(lambda: None).result(timeout=5)
        self.assertEqual(self.sources, ["mairui.hslt.list"] + ["sh.notices"] * 4)
        self.assertEqual(self.get(f"updates/{other}")["status"], "no_change")
        self.assertFalse(self.get(f"updates/{queued}/details"))
        self.assertEqual(self.get("securities?q=科技")[0]["sid"], STOCK)
        self.assertEqual(self.get("securities?q=hcjj"), [])
        self.disconnect()
        self.calls.clear()
        self.responses.clear()
        self.connect(self.start())
        self.assertEqual({r["job_id"]: r["status"] for r in self.get("updates")},
                         {queued: "cancelled", current: "cancelled", other: "no_change"})
        saved = self.get(f"updates/{current}")
        self.assertEqual((saved["completed"], saved["total"], saved["sent_requests"], saved["reason"],
                          saved["retryable"]), (1, 2, 1, "用户手动取消", True))
        self.assertEqual(self.run_job(f"updates/{current}/retry")["status"], "succeeded")
        self.assertEqual(self.sources, ["mairui.fd.list.etf"])
        self.call("POST", f"updates/{current}/cancel", status=400)
        self.assertEqual(self.run_job(f"updates/{queued}/retry")["status"], "succeeded")
        self.assertEqual(self.sources[1:], ["mairui.hslt.list", "mairui.fd.list.etf"])

    def test_shutdown_preserves_progress_and_cancels_waiting_jobs(self):
        entered = Event()

        def first_request(req):
            entered.set()
            self.app.stopping.wait(timeout=5)
            return self.reply(req)

        self.responses["mairui.hslt.list"] = first_request
        current = self.call("POST", "catalog/update", status=202)["job_id"]
        self.assertTrue(entered.wait(timeout=5))
        queued = self.call("POST", "catalog/update", status=202)["job_id"]
        self.disconnect()
        self.assertEqual(self.sources, ["mairui.hslt.list"])
        for job in (current, queued):
            ticket = self.app.record(job)
            self.assertEqual(ticket.status, "incomplete")
            self.assertTrue(ticket.retryable)
        self.assertEqual(self.app.record(current).completed, 1)
        self.assertEqual(self.app.details(queued), [])
        self.calls.clear()
        self.responses.clear()
        self.connect(self.start())
        self.assertEqual(self.get("securities?q=科技")[0]["sid"], STOCK)
        self.assertFalse(self.calls)
        self.assertEqual(self.run_job(f"updates/{current}/retry")["status"], "succeeded")
        self.assertEqual(self.sources, ["mairui.fd.list.etf"])
        self.assertEqual(self.get(f"updates/{queued}")["status"], "incomplete")

    def test_console_can_update_cached_pool_without_directory(self):
        self.responses["mairui.jj.lsjz"] = [dict(jzrq=str(d), dwjz=2, ljjz=3) for d in (A, B)]
        self.assertEqual(self.run_job("flows/update")["status"], "succeeded")
        self.assertEqual(self.get("securities"), [])
        items = self.get("inventory")["items"]
        self.assertEqual({r["sid"] for r in items}, set(CORE_POOL))
        self.assertTrue(all(r["name"] is None and r["can_update"] for r in items))
        self.call("POST", f"securities/{ETF}/update", status=400)
        self.at += timedelta(days=1)
        self.responses.clear()
        self.calls.clear()
        sid = CORE_POOL[0]
        self.assertEqual(self.run_job(f"securities/{sid}/update", {"daily": True})["status"], "succeeded")
        self.assertEqual({c[1] for c in self.calls}, {sid})
        self.assertEqual(self.call("POST", "updates/preview", {"sid": sid, "history": True})["targets"], [sid])
        preview = self.call("POST", "updates/preview", {})
        self.assertEqual(set(preview["targets"]), set(CORE_POOL))
        self.calls.clear()
        self.assertEqual(self.run_job("updates", {k: preview[k] for k in ("first", "last", "targets")})["status"], "succeeded")
        self.assertEqual({c[1] for c in self.calls}, set(CORE_POOL[1:]))
        self.assertEqual(self.get("flows")["daily"][-1]["valid_flow"], 4)

    def test_financial_precision_and_cutoff_in_http_response(self):
        test_services_stock.Stocks.prepare_finance(self)
        self.run_job("catalog/update")
        job = self.run_job(f"securities/{STOCK}/update", {"finance": True})
        self.assertEqual(job["status"], "succeeded")
        result = self.get(f"stocks/{STOCK}?annual=true&quarter=true")
        self.assertEqual(result["trends"][-1]["metrics"]["revenue"]["value"], "200")
        self.assertIsNone(result["trends"][-1]["metrics"]["roe"]["value"])
        self.assertTrue(result["trends"][-1]["links"][0].endswith("/a.pdf"))
        prior, latest = result["valuations"][-2:]
        self.assertEqual((prior["period"], latest["period"]), ("2025-03-31", "2025-06-30"))
        self.assertEqual(latest["pe_ttm"]["denominator"], "60")
        self.assertTrue(latest["inputs"]["2025-06-30"]["income.yysr"]["original_id"])

    def test_suspension_only_at_selected_day(self):
        self.run_job("catalog/update")
        self.responses["mairui.hsstock.history"] = [dict(t=str(A), sf=1), bar(B)]
        self.run_job(f"securities/{STOCK}/update")
        for query, expected in [("", None), (f"?focus={A}", str(A)), (f"?focus={B}", None)]:
            chart = self.get("stocks/" + STOCK + query)["chart"]
            self.assertEqual(chart["suspended_on"], expected)
            self.assertEqual([b["date"] for b in chart["bars"]], [str(B)])

    def test_lazy_private_file_no_charge_on_missing_and_no_secret_in_store(self):
        private = self.root / "synthetic"
        private.mkdir()
        config = dict(current="first.licence", certificates=[
            dict(alias="合成一", account="示例", file="first.licence", limit=1),
            dict(alias="合成二", account="示例", file="second.licence", limit=3)])
        (private / "mairui-certificates.json").write_text(json.dumps(config))
        key = "synthetic-credential-only"
        target = self.root / "isolated"
        self.connect(local_services(target, private))
        self.assertEqual(self.get("balances")[0]["used"], 0)
        self.assertEqual(self.get("securities"), [])
        with patch("pmi.sources.core.HTTPSConnection") as connection:
            failed = self.run_job("catalog/update")
            self.assertEqual(failed["sent_requests"], 0)
            self.assertIn("证书文件", failed["reason"])
            connection.assert_not_called()
            for item in config["certificates"]:
                path = private / item["file"]
                path.write_text(key + item["file"].split(".")[0])
                path.chmod(0o600)
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.getheader.return_value = None
            response.read.side_effect = [b'[{"dm":"000012.SZ","mc":"AB"}]', b'[{"dm":"510123.SH","mc":"CD"}]']
            result = self.run_job(f"updates/{failed['job_id']}/retry")
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual([x["used"] for x in self.get("balances")], [1, 1])
            paths = [call.args[1] for call in connection.return_value.request.call_args_list]
            self.assertTrue(paths[0].endswith(key + "first") and paths[1].endswith(key + "second"))
        for endpoint in ("balances", "updates", f"updates/{result['job_id']}/details"):
            self.assertNotIn(key, str(self.get(endpoint)))
        for path in target.iterdir():
            self.assertNotIn(key.encode(), path.read_bytes())
        self.assertFalse(any(k.startswith(("pmi.market_data", "pmi.http_contract")) for k in sys.modules))

    def test_queued_restart_no_autorun(self):
        job = self.app.enqueue(self.app.preview_catalog())
        self.connect(self.start())
        ticket = self.get(f"updates/{job.job_id}")
        self.assertTrue(ticket["retryable"])
        self.assertEqual(ticket["status"], "incomplete")
        self.assertFalse(self.calls)
        self.assertEqual(self.run_job(f"updates/{job.job_id}/retry")["status"], "succeeded")

    def test_stock_anchors_and_dividend_yield_and_etf_summary_endpoints(self):
        self.run_job("catalog/update")
        self.responses["sz.notices"] = dict(announceCount=0, data=[])
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2024-01-01", rdate="2023-12-31", cdate=str(A), edate="2023-12-29", send="2.00", line="已实施"),
        ]
        self.run_job(f"securities/{STOCK}/update", {"finance": True})
        stock_data = self.get("stocks/" + STOCK)
        self.assertIn("metrics", stock_data)
        self.assertIn("dividend_summary", stock_data)
        self.assertEqual(stock_data["dividend_summary"]["latest_rolling_send_per_10"], "2.00")
        self.assertEqual(stock_data["dividend_summary"]["latest_yield_pct"], "2.00")
        saved = self.call("PUT", f"stocks/{STOCK}/anchors", {"slot": "low", "date": str(A)})
        self.assertEqual(saved["low_date"], str(A))
        self.assertEqual(saved["low_close"], "10")
        self.call("PUT", f"stocks/{STOCK}/anchors", {"slot": "bad", "date": str(A)}, status=422)
        self.call("PUT", f"stocks/{STOCK}/anchors", {"slot": "low", "date": "2024-02-31"}, status=422)
        self.call("PUT", f"stocks/{ETF}/anchors", {"slot": "low", "date": str(A)}, status=400)
        cleared = self.call("PUT", f"stocks/{STOCK}/anchors", {"slot": "low", "date": None})
        self.assertIsNone(cleared["low_date"])

        self.run_job(f"securities/{CORE_POOL[0]}/update")
        etf_data = self.get("etfs/" + CORE_POOL[0])
        self.assertTrue(etf_data["summary"]["cached"])
        self.assertTrue(etf_data["summary"]["pools"])
        self.assertEqual(set(etf_data["perf_ranges"]), {"3m", "6m", "1y", "all"})

    def test_update_records_search_by_code_and_safe_delete(self):
        self.run_job("catalog/update")
        self.responses["sz.notices"] = dict(announceCount=0, data=[])
        self.responses["mairui.hscp.jnfh"] = [
            dict(sdate="2024-01-01", rdate="2023-12-31", cdate=str(A), edate="2023-12-29", send="2.00", line="已实施"),
        ]
        # 先制造一条失败记录，再用后续成功记录覆盖，验证删除较新成功记录后不会令旧失败复活为假缺口。
        self.responses["mairui.hsstock.financial.capital"] = TimeoutError()
        failed_stock = self.run_job(f"securities/{STOCK}/update")
        self.assertEqual(failed_stock["status"], "partial")
        del self.responses["mairui.hsstock.financial.capital"]

        stock_ok = self.run_job(f"securities/{STOCK}/update", {"finance": True})
        self.assertEqual(stock_ok["status"], "succeeded")
        etf_ok = self.run_job(f"securities/{ETF}/update")
        self.assertEqual(etf_ok["status"], "succeeded")

        # 跨日执行一次批量更新，同时覆盖 STOCK 与 ETF，用于验证按股票代码穿透命中批量任务。
        self.at += timedelta(days=1)
        preview = self.call("POST", "updates/preview", {})
        self.assertEqual(set(preview["targets"]), {STOCK, ETF})
        batch_ok = self.run_job("updates", {k: preview[k] for k in ("first", "last", "targets")})
        self.assertEqual(batch_ok["status"], "succeeded")
        no_change = self.run_job(f"securities/{ETF}/update")
        self.assertEqual(no_change["status"], "no_change")

        # 按 6 位代码、全称、拼音、任务号与状态筛选检索。
        by_code = self.get("updates?q=000012")
        by_code_ids = [r["job_id"] for r in by_code]
        self.assertIn(batch_ok["job_id"], by_code_ids)
        self.assertIn(stock_ok["job_id"], by_code_ids)
        self.assertIn(failed_stock["job_id"], by_code_ids)
        self.assertNotIn(etf_ok["job_id"], by_code_ids)
        batch_rec = next(r for r in by_code if r["job_id"] == batch_ok["job_id"])
        self.assertEqual(batch_rec["matched_targets"], [STOCK])
        self.assertEqual(batch_rec["target_names"][STOCK], "示例科技")
        self.assertEqual([r["job_id"] for r in self.get("updates?q=SLKJ")], by_code_ids)
        self.assertEqual([r["job_id"] for r in self.get("updates?q=示例科技")], by_code_ids)
        self.assertEqual([r["job_id"] for r in self.get(f"updates?q=#{etf_ok['job_id']}")], [etf_ok["job_id"]])
        self.assertEqual([r["job_id"] for r in self.get("updates?status=attention")], [failed_stock["job_id"]])
        self.assertEqual([r["job_id"] for r in self.get("updates?status=no_change")], [no_change["job_id"]])
        self.call("GET", "updates?status=invalid", status=422)
        details = self.get(f"updates/{batch_ok['job_id']}/details")
        self.assertTrue(any(d["target"] == STOCK and d["target_name"] == "示例科技" for d in details))

        # 删除已成功的个股财务任务：保留缓存事实、今日额度及增量检查点，且旧失败不复活。
        balances_before = self.get("balances")
        stock_before = self.get("stocks/" + STOCK)
        etf_before = self.get("etfs/" + ETF)
        inv_before = self.get("inventory")
        deleted_one = self.call("DELETE", f"updates/{stock_ok['job_id']}")
        self.assertEqual(deleted_one, {"deleted_ids": [stock_ok["job_id"]], "skipped_active_ids": []})
        self.call("GET", f"updates/{stock_ok['job_id']}", status=400)
        self.assertNotIn(stock_ok["job_id"], [r["job_id"] for r in self.get("updates")])
        self.assertEqual(self.get("balances"), balances_before)
        self.assertEqual(self.get("stocks/" + STOCK), stock_before)
        self.assertEqual(self.get("etfs/" + ETF), etf_before)
        self.assertEqual(self.get("inventory")["pending"], inv_before["pending"])

        # 再核对一次带财务的更新（跨到 C 日）：原 B 日及以前的公告与事实检查点均保留，
        # 公告仅查新增的 C 日（绝不重扫全历史），随后同日再跑一次零请求。
        self.calls.clear()
        day_c = self.run_job(f"securities/{STOCK}/update", {"finance": True})
        self.assertIn(day_c["status"], ("succeeded", "no_change"))
        notice_calls = [c for c in self.calls if c[0] == "sz.notices"]
        self.assertTrue(all(c[2]["start"] == str(C) and c[2]["end"] == str(C) for c in notice_calls))
        self.calls.clear()
        recheck = self.run_job(f"securities/{STOCK}/update", {"finance": True})
        self.assertEqual(recheck["status"], "no_change")
        self.assertFalse(self.calls)

        # 参数校验与排队/运行中任务保护。
        for bad in ({"job_ids": []}, {"job_ids": [0]}, {"job_ids": [True]}, {"extra": 1}):
            self.call("POST", "updates/delete", bad, status=422)
        self.call("DELETE", "updates/999999", status=400)
        self.call("DELETE", f"updates/{2**63}", status=400)

        # B1 回归：F10 行业对比先失败再新单成功，删除较新成功单后不得令旧失败复活为假缺口。
        self.responses["ths.industry"] = TimeoutError()
        peers_fail = self.run_job(f"securities/{STOCK}/update", {"peers": True})
        self.assertEqual(peers_fail["status"], "failed")
        self.assertGreater(self.get("inventory")["pending"], 0)
        html = (
            '<title>示例科技(000012)</title><p class="threecate">三级行业分类：甲--乙--丙（共1家）</p>'
            f'<a targ="hy3_1">{C}</a><table id="hy3_table_1"><tr><td>000012</td><td>示例科技</td></tr></table>'
        ).encode()
        self.responses["ths.industry"] = html
        owner = dict(code=STOCK[:6], market_id=33, name="示例科技", rank=1, value="12.345")
        group = dict(name="丙Ⅲ", total=1, median_value="12.345")
        self.responses["ths.peers"] = lambda req: dict(status_code=0, data=dict(rank=dict(
            index=dict(key=req.params["kind"], unit=f10.METRICS[req.params["kind"]][1]),
            industry=group, that=owner, detail=[owner],
            version=dict(that=dict(id="2023-12-31", name=str(C))),
        )))
        peers_ok = self.run_job(f"securities/{STOCK}/update", {"peers": True})
        self.assertEqual(peers_ok["status"], "succeeded")
        self.assertEqual(self.get("inventory")["pending"], 0)
        self.call("DELETE", f"updates/{peers_ok['job_id']}")
        self.assertEqual(self.get("inventory")["pending"], 0)

        queued = self.app.enqueue(self.app.preview_catalog())
        self.call("DELETE", f"updates/{queued.job_id}", status=400)
        mixed = self.call("POST", "updates/delete", {
            "job_ids": [queued.job_id, no_change["job_id"], failed_stock["job_id"], no_change["job_id"]],
        })
        self.assertEqual(mixed["deleted_ids"], [no_change["job_id"], failed_stock["job_id"]])
        self.assertEqual(mixed["skipped_active_ids"], [queued.job_id])
        self.assertEqual(self.get(f"updates/{queued.job_id}")["status"], "queued")
        # S2 回归：排队取消后立即删除，工作线程处理残余任务时静默跳过不抛异常。
        self.call("POST", f"updates/{queued.job_id}/cancel")
        self.call("DELETE", f"updates/{queued.job_id}")
        self.assertIsNone(self.app.run_queued(queued.job_id, queued.updated_at))

        # 运行中任务保护：阻塞发送端使任务保持 running，确认单删被拒。
        entered, release = Event(), Event()
        original_reply = self.reply

        def hold_reply(req):
            entered.set()
            release.wait(10)
            return original_reply(req)

        with patch.object(self, "reply", side_effect=hold_reply):
            running_ticket = self.call("POST", "catalog/update", status=202)
            self.assertTrue(entered.wait(5))
            self.call("DELETE", f"updates/{running_ticket['job_id']}", status=400)
            release.set()
            deadline = time.monotonic() + 30
            while self.get(f"updates/{running_ticket['job_id']}")["status"] in ("queued", "running"):
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.01)

        # 重启后已删除记录保持不存在，业务数据与额度保持不变。
        self.connect(self.start())
        remaining_ids = {r["job_id"] for r in self.get("updates")}
        self.assertTrue({stock_ok["job_id"], no_change["job_id"], failed_stock["job_id"]}.isdisjoint(remaining_ids))
        self.assertEqual(self.get("stocks/" + STOCK)["valuations"], stock_before["valuations"])
