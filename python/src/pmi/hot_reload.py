"""本机开发热更新。只允许列明的普通查询与展示函数，保留实例身份和后台调度。"""
from __future__ import annotations

import ast
from collections.abc import Iterator
from functools import lru_cache
import inspect
from pathlib import Path
import sys
from threading import Event, Thread
from types import CodeType, FunctionType, ModuleType

from starlette.types import ASGIApp, Receive, Scope, Send
from watchfiles import PythonFilter, watch

from pmi.market_data import run_log, work
from pmi.service_config import ServiceConfig

ROOT = Path(__file__).resolve().parent
# 精确到文件和函数。请求分发器同时处理读写，行情视图也可能执行计算，均不能整体放行。
# 新增条目前须检查调用者，尤其不得用于来源清洗、写入回执、发起下载或调度决策。
_READ_ONLY = {
    "api.py": {"_series_error"},
    "update_service.py": {"UpdateService.lookup"},
    "market_data/__init__.py": {"MarketData.index_catalog", "MarketData.storage_status", "MarketData.periodic_status"},
    "market_data/index_catalog.py": {"public_index"},
    "market_data/stock_lookup/service.py": {"StockLookup.catalog", "StockLookup.favorites", "StockLookup.recent"},
    "market_data/stock_lookup/repository.py": {"StockRepository.search"},
    "market_data/etf_query/identity.py": {"aliases"},
    "market_data/data_console.py": {"DataConsole._public_run"},
}
_LRU_CACHE = type(lru_cache()(lambda: None))


class RestartRequired(ValueError):
    """本次编辑需要重新装配对象或连接，不能安全替换。"""


def _source(path: Path) -> bytes:
    """只读当前源码目录中的普通 Python 文件，不跟随编辑器替换的链接。"""
    if not path.is_relative_to(ROOT) or path.suffix != ".py" or path.resolve() != path or not path.is_file():
        raise RestartRequired
    return path.read_bytes()


def _shape(source: bytes) -> tuple[str, dict[str, ast.Module]]:
    """分离函数体。导入、默认参数、装饰器和类结构需要与运行时一致。"""
    tree = ast.parse(source)
    functions = {}

    def collect(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                collect(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                if name in functions:
                    raise RestartRequired
                # 比较模块结构时只留函数签名，函数体单独核对。
                functions[name] = ast.Module(body=node.body, type_ignores=[])
                node.body = []

    collect(tree.body, "")
    return ast.dump(tree), functions


def _codes(code: CodeType) -> Iterator[tuple[str, CodeType]]:
    for item in code.co_consts:
        if isinstance(item, CodeType):
            yield item.co_qualname, item
            if not item.co_flags & inspect.CO_NEWLOCALS:  # 类体
                yield from _codes(item)


def _target(module: ModuleType, name: str, code: CodeType) -> FunctionType:
    obj = module
    for part in name.split("."):
        obj = vars(obj)[part]
    if isinstance(obj, (staticmethod, classmethod)):
        obj = obj.__func__
    if isinstance(obj, property):
        obj = obj.fget
    fn = inspect.unwrap(obj)
    if (not isinstance(fn, FunctionType) or fn.__globals__ is not vars(module)
            or fn.__qualname__ != name or fn.__code__.co_freevars != code.co_freevars
            or fn.__code__.co_flags != code.co_flags):
        raise RestartRequired
    return fn


def _restricted(body: ast.Module) -> set[str]:
    """防止在普通查询里顺手加上新的来源调用、写操作或运算。复杂改动等下次启动。"""
    effects = set()
    for node in ast.walk(body):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in {"str", "dict", "list", "tuple", "len", "sorted", "reversed"}:
                continue
            effects.add(ast.dump(node.func))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and any(
                isinstance(side, ast.Constant) and isinstance(side.value, str) for side in (node.left, node.right)):
            continue  # 拼接展示文案
        elif isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.Delete,
                               ast.AugAssign, ast.BinOp, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            effects.add(ast.dump(node))
        elif isinstance(node, ast.Attribute) or isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
            effects.add(ast.dump(node))
    return effects


def replacements(module: ModuleType, old: bytes, new: bytes, *, startup: bytes | None = None) -> dict[FunctionType, CodeType]:
    """编译但不执行模块顶层代码。整批验证通过后再更新原函数，已导入的别名同时生效。"""
    path = Path(module.__file__)
    if not path.is_relative_to(ROOT) or path.relative_to(ROOT).as_posix() not in _READ_ONLY:
        raise RestartRequired
    allowed = _READ_ONLY[path.relative_to(ROOT).as_posix()]
    compiled = compile(new, module.__file__, "exec", dont_inherit=True)
    before, original = _shape(old)
    after, functions = _shape(new)
    if before != after:
        raise RestartRequired
    baseline = original if startup is None or old == startup else _shape(startup)[1]
    codes = dict(_codes(compiled))
    result = {}
    for name, body in functions.items():
        if ast.dump(original[name]) == ast.dump(body):
            continue
        if name not in allowed or _restricted(body) - _restricted(baseline[name]):
            raise RestartRequired
        code = codes[name]
        result[_target(module, name, code)] = code
    return result


def _loaded() -> dict[Path, ModuleType]:
    modules = {}
    for name, module in sys.modules.copy().items():
        if module is None or not name.startswith("pmi."):
            continue
        filename = vars(module).get("__file__")
        if filename and Path(filename).is_relative_to(ROOT):
            modules[Path(filename)] = module
    return modules


def _sources() -> dict[Path, bytes]:
    return {ROOT / name: _source(ROOT / name) for name in _READ_ONLY}


def _identity(config: ServiceConfig) -> tuple[str, ...]:
    """连接预期必须与本次启动一致，不能让页面自动接受新的配置或权限。"""
    return (config.config_id, config.index_config_id, config.activity_config_id,
            config.etf_config_id if config.etf_options else "")


class Changes:
    """合并连续保存。任务忙时保留待处理文件，空闲后读取最后一次保存的内容。"""

    def __init__(self, config: ServiceConfig):
        self.sources = _sources()
        self.startup = self.sources.copy()
        self.pending: set[Path] = set()
        self.config = config
        self.identity = _identity(config)

    def apply(self) -> None:
        """空闲时校验整批编辑。任何文件不兼容，都不留下部分生效的函数。"""
        modules = _loaded()
        updates = {}
        saved = {}
        for path in sorted(self.pending):
            if path not in self.sources:
                raise RestartRequired
            new = _source(path)
            if new != self.sources[path]:
                if path not in modules:
                    raise RestartRequired
                updates.update(replacements(modules[path], self.sources[path], new, startup=self.startup[path]))
                saved[path] = new

        if updates:
            self.config.market_data.clear_views()
            for path in saved:
                module = modules[path]
                if module.__name__.startswith("pmi.market_data."):
                    for value in tuple(vars(module).values()):
                        if isinstance(value, _LRU_CACHE) and value.__module__ == module.__name__:
                            value.cache_clear()
            previous = {fn: fn.__code__ for fn in updates}
            try:
                for fn, code in updates.items():
                    fn.__code__ = code
                if _identity(self.config) != self.identity:
                    raise RestartRequired
            except Exception:
                for fn, code in previous.items():
                    fn.__code__ = code
                raise
            run_log.event("reload.applied", count=len(updates))
            print(f"热更新已生效，更新了 {len(updates)} 个函数。", file=sys.stderr, flush=True)
        self.sources.update(saved)
        self.pending.clear()

    def monitor(self, stop: Event) -> None:
        """只监听项目 Python 源码。错误保留原实现，等下一次保存再尝试。"""
        retry = False
        ready = False
        for events in watch(ROOT, watch_filter=PythonFilter(), stop_event=stop, step=150,
                            debounce=600, rust_timeout=500, yield_on_timeout=True):
            if not ready:
                ready = True
                run_log.event("reload.ready")
                print("后端热更新已启用，仅限普通查询和展示。金融计算、下载、清洗、写库需重启。", file=sys.stderr, flush=True)
            if not events and not retry:
                continue
            changed = {Path(path) for _, path in events if path.endswith(".py")}
            if changed - self.sources.keys():
                run_log.event("reload.restart_required")
                print("所改文件不在普通查询和展示清单中，重启后生效。", file=sys.stderr, flush=True)
            self.pending.update(changed & self.sources.keys())
            if not self.pending:
                continue
            try:
                busy = not work.when_idle(self.apply)
                if busy and not retry:
                    run_log.event("reload.waiting")
                    print("热更新等待当前请求或后台任务结束。", file=sys.stderr, flush=True)
                retry = busy
            except Exception as error:
                retry = False
                run_log.event("reload.deferred", error=error)
                if isinstance(error, SyntaxError):
                    reason = f"第 {error.lineno} 行有语法错误，修正保存后重试"
                elif isinstance(error, RestartRequired):
                    reason = "包含非许可函数、调用或结构变化，需重启后生效"
                else:
                    reason = f"{type(error).__name__}，请检查文件后重新保存"
                names = "、".join(str(path.relative_to(ROOT)) for path in sorted(self.pending))
                print(f"热更新保留上一版。{names} 有待处理的编辑。{reason}。", file=sys.stderr, flush=True)
                if isinstance(error, RestartRequired):
                    # 不更新比较基准。下次仍检查该文件的全部差异，但不挡住其他文件的普通查询。
                    self.pending.clear()


class HotReload:
    """仅挂在本机服务上。一次请求从进入 HTTP 边界到发完响应始终使用同一版代码。"""

    def __init__(self, app: ASGIApp, config: ServiceConfig):
        self.app = app
        self.config = config

    @staticmethod
    def _unavailable(error: Exception) -> None:
        run_log.event("reload.unavailable", error=error)
        print(f"热更新监听不可用（{type(error).__name__}），请重启后端。", file=sys.stderr, flush=True)

    def _watch(self, changes: Changes, stop: Event) -> None:
        try:
            changes.monitor(stop)
        except Exception as error:
            self._unavailable(error)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            stop = Event()
            try:
                changes = Changes(self.config)
                thread = Thread(target=self._watch, args=(changes, stop), name="python-hot-reload", daemon=True)
                thread.start()
            except Exception as error:
                # 监听失败不能让 Uvicorn 误判为不支持 lifespan 而跳过正常启动和关闭。
                self._unavailable(error)
                return await self.app(scope, receive, send)
            try:
                await self.app(scope, receive, send)
            finally:
                stop.set()
                thread.join(2)
        else:
            with work.active():
                await self.app(scope, receive, send)
