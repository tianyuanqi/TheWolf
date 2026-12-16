"""隔离验证同一进程换代码，测试编辑只发生在临时目录或内存模块。"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import fcntl
from importlib import import_module
import json
from multiprocessing import get_context
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler, Request, build_opener

import test_b1_managed as managed
from pmi import hot_reload, market_data, runtime_sources
from pmi.market_data import work
from pmi.market_data.price_formulas import change_pct_v1

REPO = Path(__file__).resolve().parents[2]


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.module = ModuleType("pmi.market_data.example")
        self.module.__file__ = str(hot_reload.ROOT / "market_data/example.py")
        self.original = b"""
from functools import lru_cache
def value():
    return 1
@lru_cache
def cached():
    return value()
class View:
    def show(self, n=1):
        return (n, value())
    @staticmethod
    def text():
        return 'before'
"""
        exec(compile(self.original, self.module.__file__, "exec"), vars(self.module))
        self.path = Path(self.module.__file__)
        self.clears = []
        self.config = SimpleNamespace(config_id="fixed", index_config_id="index", activity_config_id="activity",
                                      etf_options=None, market_data=SimpleNamespace(clear_views=lambda: self.clears.append(1)))
        with patch.object(hot_reload, "_sources", return_value={self.path: self.original}):
            self.changes = hot_reload.Changes(self.config)

    def save(self, source):
        self.changes.pending.add(self.path)
        with (patch.object(hot_reload, "_loaded", return_value={self.path: self.module}),
              patch.dict(hot_reload._READ_ONLY, {"market_data/example.py": {"value", "View.show", "View.text"}}),
              patch.object(hot_reload, "_source", return_value=source)):
            return work.when_idle(self.changes.apply)

    def test_existing_import_and_bound_method_see_changes_after_work(self):
        value = self.module.value
        show = self.module.View().show
        text = self.module.View.text
        self.assertEqual(self.module.cached(), 1)
        with work.active():
            self.assertFalse(self.save(self.original.replace(b"return 1", b"return 2")))
            self.assertEqual((value(), show(), text()), (1, (1, 1), "before"))
        source = self.original.replace(b"return 1", b"return 3").replace(b"(n, value())", b"(value(), n)").replace(b"before", b"after")
        self.assertTrue(self.save(source))
        self.assertEqual((value(), show(2), text()), (3, (3, 2), "after"))
        self.assertEqual(self.module.cached(), 3)
        self.assertTrue(self.save(source))
        self.assertEqual(self.clears, [1])

    def test_invalid_or_structural_edit_keeps_last_good_code(self):
        changed = self.original.replace(b"return 1", b"return 5")
        self.save(changed)
        with self.assertRaises(SyntaxError):
            self.save(self.original + b"def broken(")
        for source in (self.original.replace(b"n=1", b"n=2"), self.original + b"raise RuntimeError()",
                       self.original.replace(b"return 1", b"yield 1")):
            with self.assertRaises(hot_reload.RestartRequired):
                self.save(source)
            self.assertEqual(self.module.value(), 5)
        self.save(self.original)
        self.assertEqual(self.module.value(), 1)
        self.assertEqual(self.clears, [1, 1])

    def test_identity_change_rolls_back_every_function(self):
        self.config.index_config_id = "changed"
        with self.assertRaises(hot_reload.RestartRequired):
            self.save(self.original.replace(b"return 1", b"return 8").replace(b"before", b"after"))
        self.assertEqual((self.module.value(), self.module.View.text()), (1, "before"))
        self.assertEqual(self.changes.sources[self.path], self.original)

    def test_unrelated_files_are_not_watch_targets(self):
        sources = hot_reload._sources()
        self.assertIn(hot_reload.ROOT / "api.py", sources)
        self.assertIn(hot_reload.ROOT / "market_data/stock_lookup/service.py", sources)
        for name in ("service_config.py", "http_contract/models.py", "market_data/history_config.py",
                     "market_data/run_log.py", "hot_reload.py", "runtime_sources.py",
                     "market_data/price_formulas.py", "market_data/etf_flow/calculation.py",
                     "market_data/etf_query/view.py", "market_data/stock_lookup/structured_service.py",
                     "market_data/etf_query/download.py", "market_data/stock_lookup/sources.py",
                     "market_data/stock_lookup/filing_cells.py", "market_data/storage/database.py"):
            self.assertNotIn(hot_reload.ROOT / name, sources)
        for path in (REPO / "README.md", Path(__file__), hot_reload.ROOT / "http_contract/generation.json"):
            with self.assertRaises(hot_reload.RestartRequired):
                hot_reload._source(path)

    def test_reviewed_methods_exist_and_mixed_modules_do_not_grant_write_access(self):
        for path, source in hot_reload._sources().items():
            name = path.relative_to(hot_reload.ROOT)
            module = import_module("pmi." + ".".join(name.with_suffix("").parts).removesuffix(".__init__"))
            _, functions = hot_reload._shape(source)
            for qualified in hot_reload._READ_ONLY[name.as_posix()]:
                with self.subTest(function=qualified):
                    self.assertIn(qualified, functions)
                    # 仅生成替换计划，不修改真实服务类或模块。
                    lines = source.splitlines(keepends=True)
                    first = functions[qualified].body[0]
                    lines.insert(first.lineno - 1, b" " * first.col_offset + b"pass\n")
                    self.assertEqual(len(hot_reload.replacements(module, source, b"".join(lines))), 1)

        for filename, qualified in (("api.py", "_dispatch_stock"),
                                    ("update_service.py", "UpdateService._overview_worker"),
                                    ("market_data/__init__.py", "MarketData.read_index_calculations"),
                                    ("market_data/stock_lookup/service.py", "StockLookup.download_etf"),
                                    ("market_data/stock_lookup/repository.py", "StockRepository.write"),
                                    ("market_data/data_console.py", "DataConsole._save_item")):
            with self.subTest(protected=qualified):
                path = hot_reload.ROOT / filename
                source = path.read_bytes()
                node = hot_reload._shape(source)[1][qualified].body[0]
                lines = source.splitlines(keepends=True)
                lines.insert(node.lineno - 1, b" " * node.col_offset + b"pass\n")
                with self.assertRaises(hot_reload.RestartRequired):
                    hot_reload.replacements(SimpleNamespace(__file__=str(path)), source, b"".join(lines))

    def test_no_new_effects_or_partial_application_in_read_only_function(self):
        for edit in (b"return 1 * 100", b"return store.write()", b"return requests.get(url)",
                     b"import sqlite3", b"return clean(raw)", b"store.dirty = True", b"return sorted(rows, key=store.save)"):
            with self.subTest(edit=edit), self.assertRaises(hot_reload.RestartRequired):
                self.save(self.original.replace(b"return 1", edit))
        mixed = self.original.replace(b"return 1", b"return 2").replace(b"    return value()", b"    return 5")
        with self.assertRaises(hot_reload.RestartRequired):
            self.save(mixed)
        self.assertEqual(self.module.value(), 1)
        self.assertEqual(self.clears, [])
        self.assertEqual(self.changes.sources[self.path], self.original)

    def test_queue_cancellation_exception_and_submit_failure_release_work(self):
        release = Event()
        with work.WorkerPool(max_workers=1) as pool:
            try:
                first = pool.submit(release.wait, 3)
                queued = pool.submit(self.fail)
                self.assertTrue(queued.cancel())
                self.assertFalse(work.when_idle(self.fail))
            finally:
                release.set()
            self.assertTrue(first.result(timeout=3))
            with self.assertRaises(ValueError):
                pool.submit(int, "invalid").result(timeout=3)
        with self.assertRaises(RuntimeError):
            pool.submit(self.fail)
        self.assertTrue(work.when_idle(lambda: None))


class SourceTests(unittest.TestCase):
    def test_late_workers_keep_startup_version_and_release_private_directory(self):
        with TemporaryDirectory(prefix="wolf-sources-") as tmp:
            repo = Path(tmp).resolve()
            package = repo / "python/src/pmi"
            shutil.copytree(REPO / "python/src/pmi", package, ignore=shutil.ignore_patterns("__pycache__"))
            script = repo / "tools/stock_exchange_read.cjs"
            script.parent.mkdir()
            script.write_text('process.stdout.write("startup")')
            # 给副本打上容易识别的合成版本标记，子进程不得取工作区版本或后续编辑。
            probe = package / "market_data/test_worker.py"
            probe.write_text('print("startup")')
            formula = package / "market_data/price_formulas.py"
            formula.write_text(formula.read_text().replace("* 100)", "* 10)"))
            before = market_data._code_root()
            paths = sys.path.copy()
            with patch.object(runtime_sources, "ROOT", package), runtime_sources.pinned_sources():
                root = market_data._code_root()
                self.assertNotIn(root, (repo, before))
                self.assertFalse((root / ".local-data").exists())
                self.assertFalse(root.stat().st_mode & 0o077)
                script.write_text('process.stdout.write("edited")')
                probe.write_text('print("edited")')
                formula.write_text('raise RuntimeError("edited")')
                output = subprocess.check_output([sys.executable, "-B", "-m", "pmi.market_data.test_worker"],
                                                 cwd=root / "python/src", timeout=10)
                self.assertEqual(output.strip(), b"startup")
                # 只启动本次的合成脚本，内容只有一条标准输出语句。
                self.assertEqual((root / "tools" / script.name).read_text(), 'process.stdout.write("startup")')
                self.assertEqual(market_data.StockSource.read_browser_document(script.name, "合成", "", 64), b"startup")
                with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
                    self.assertEqual(pool.submit(change_pct_v1, "2", "1").result(timeout=10), "10.00")
            self.assertEqual(market_data._code_root(), before)
            self.assertEqual(sys.path, paths)
            self.assertFalse(root.exists())


class LiveTests(unittest.TestCase):
    """复用托管入口的合成空库及临时端口，保留实际启动、连接校验与退出路径。"""

    setUp = managed.LifecycleTests.setUp
    tearDown = managed.LifecycleTests.tearDown
    launch = managed.LifecycleTests.launch
    stopped = managed.LifecycleTests.stopped

    def fixture(self):
        repo = self.root / "repo"
        app = repo / "apps/desktop"
        (app / "scripts").mkdir(parents=True)
        shutil.copytree(REPO / "python/src/pmi", repo / "python/src/pmi", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "contracts/generated", repo / "contracts/generated")
        desktop = REPO / "apps/desktop"
        (app / "node_modules").symlink_to(desktop / "node_modules", target_is_directory=True)
        shutil.copytree(desktop / "src", app / "src")
        for name in ("index.html", "package.json", "vite.config.ts", "scripts/start_daily.mjs",
                     "scripts/managed_vite.mjs", "scripts/daily_release.mjs", "scripts/hot_reload_browser.mjs"):
            shutil.copyfile(desktop / name, app / name)
        self.entry = app / "scripts/start_daily.mjs"
        return repo

    def test_live_edits(self):
        repo = self.fixture()
        app = repo / "apps/desktop"
        api = repo / "python/src/pmi/api.py"
        data = api.parent / "market_data"
        lazy = data / "stock_lookup/test_late.py"
        lazy.write_text('def version(): return "startup"\n')
        # 只在启动前给副本加探针，验证未导入代码、真实公式与在途请求的版本。
        api.write_text(api.read_text().replace("    return response\n", """    if operation == "indexSeriesCatalog":
        from pathlib import Path
        import fcntl
        from pmi.market_data.stock_lookup.test_late import version
        from pmi.market_data.price_formulas import change_pct_v1
        response.headers["X-Late"] = version()
        response.headers["X-Percent"] = change_pct_v1("2", "1")
        gate = Path(__file__).with_suffix(".gate")
        if gate.exists():
            with gate.open("rb") as lock:
                run_log.event("test.request_entered")
                fcntl.flock(lock, fcntl.LOCK_SH)
    return response
""", 1))
        child = self.launch()
        origin = f"http://127.0.0.1:{self.value['browser_port']}"
        local = build_opener(ProxyHandler({}))
        with local.open(origin + "/__wolf/config", timeout=3) as response:
            descriptor = json.load(response)
        self.assertEqual(descriptor["endpoint"], f"http://127.0.0.1:{self.value['service_port']}")
        request = Request(descriptor["endpoint"] + "/api/session/ready", headers={"X-Wolf-Client": "1"})

        def ready():
            with local.open(request, timeout=15) as reply:
                self.assertEqual(json.load(reply)["instance_id"], descriptor["expected_instance_id"])
                self.assertEqual(reply.headers["X-Wolf-Config"], descriptor["config_id"])

        marker = {"X-Wolf-Client": "1"}
        with local.open(Request(descriptor["endpoint"] + "/api/index-series/session", headers=marker), timeout=5) as reply:
            series = json.load(reply)
        headers = marker | {"X-Wolf-Expected-Instance": descriptor["expected_instance_id"],
                            "X-Wolf-Expected-Config": series["config_id"]}

        def catalog():
            url = descriptor["endpoint"] + "/api/index-series/catalog"
            with local.open(Request(url, headers=headers), timeout=15) as reply:
                self.assertEqual(reply.headers["X-Late"], "startup")
                self.assertEqual(reply.headers["X-Percent"], "100.00")
                self.assertEqual(reply.headers["X-Wolf-Instance"], descriptor["expected_instance_id"])
                rows = json.load(reply)["indices"]
                return [row["code"] for row in rows], rows[0]["limitations"][1]

        def events():
            return [json.loads(line)["event"] for line in (self.root / "logs/backend.log").read_text().splitlines()]

        def wait_for(check):
            until = time.monotonic() + 12
            while time.monotonic() < until:
                if check():
                    return
                time.sleep(.1)
            self.fail(f"热更新未在期限内完成，隔离事件 {events()}")

        ready()
        wait_for(lambda: "reload.ready" in events())
        lazy.write_text('def version(): return "edited"\n')
        formula = data / "price_formulas.py"
        old_formula = formula.read_text()
        formula.write_text(old_formula.replace("* 100)", "* 10)"))
        self.assertNotEqual(formula.read_text(), old_formula)
        wait_for(lambda: "reload.restart_required" in events())
        order, note = catalog()
        self.assertGreater(len(order), 1)
        listing = data / "index_catalog.py"
        source = listing.read_text()
        updated = source.replace(note, "合成展示一")
        self.assertNotEqual(updated, source)
        listing.write_text(updated)
        wait_for(lambda: catalog() == (order, "合成展示一"))
        listing.write_text(updated + "\ndef unfinished(")
        wait_for(lambda: "reload.deferred" in events())
        self.assertEqual(catalog(), (order, "合成展示一"))
        with ThreadPoolExecutor(max_workers=1) as client:
            with api.with_suffix(".gate").open("wb") as gate:
                fcntl.flock(gate, fcntl.LOCK_EX)
                reading = client.submit(catalog)
                wait_for(lambda: "test.request_entered" in events())
                # 模拟 IDE 原子替换。旧请求结束后应自动应用新版本，无需再保存一次。
                waits = events().count("reload.waiting")
                staging = listing.with_suffix(".new")
                staging.write_text(updated.replace("合成展示一", "合成展示二"))
                staging.replace(listing)
                wait_for(lambda: events().count("reload.waiting") > waits)
                self.assertEqual(events().count("reload.applied"), 1)
            self.assertEqual(reading.result(timeout=3), (order, "合成展示一"))
        wait_for(lambda: catalog() == (order, "合成展示二"))
        # 一个文件同时改动展示和受保护函数，不得部分生效，也不阻塞另一文件的安全查询。
        deferred = events().count("reload.deferred")
        mixed = updated.replace("return list(INDICES)", "return []")
        self.assertNotEqual(mixed, updated)
        listing.write_text(mixed)
        wait_for(lambda: events().count("reload.deferred") > deferred)
        self.assertEqual(catalog(), (order, "合成展示二"))
        lookup = data / "__init__.py"
        lookup.write_text(lookup.read_text().replace("for item in search_indices(query)]",
                                                     "for item in reversed(search_indices(query))]"))
        wait_for(lambda: catalog() == (order[::-1], "合成展示二"))
        if os.environ.get("WOLF_PLAYWRIGHT_MODULE"):
            subprocess.run(["node", app / "scripts/hot_reload_browser.mjs", origin], check=True, timeout=60)
        ready()
        self.assertEqual(catalog(), (order[::-1], "合成展示二"))
        child.send_signal(signal.SIGINT)
        self.assertEqual(child.wait(12), 0)
        self.assertEqual(list((self.root / "runtime").iterdir()), [])
        log = events()
        for name in ("service.start", "service.configured", "reload.ready", "service.stop"):
            self.assertEqual(log.count(name), 1)
        self.assertEqual(log.count("reload.applied"), 3)
        self.assertNotIn("source.send", log)
        self.assertEqual(managed.disk(self.root / "data"), self.before_data)
