"""固定本次服务使用的行情代码，延迟导入和新起的下载、解析进程不能绕过热更新限制。"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
_READERS = ("stock_catalog_bse.cjs", "stock_exchange_read.cjs", "stock_f10_read.cjs",
            "stock_browser_meter.cjs", "stock_browser_runtime.cjs")


def _copy_code(destination: Path) -> None:
    """仅复制行情包源码、子进程导入入口和固定的浏览器读取脚本。绝不复制工作库或私有配置。"""
    project = ROOT.parents[2]
    files = [ROOT / "__init__.py", ROOT / "service.py", ROOT / "service_config.py",
             *(ROOT / "market_data").rglob("*.py")]
    files.extend(project / "tools" / name for name in _READERS if (project / "tools" / name).exists())
    for source in files:
        if source.resolve() != source or not source.is_file():
            raise ValueError("服务源码必须是本地普通文件")
        target = destination / source.relative_to(project)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())


@contextmanager
def pinned_sources() -> Iterator[None]:
    """服务装配完成后、开始接收任务前固定搜索目录，退出后释放本次私有临时目录。"""
    with TemporaryDirectory(prefix="wolf-service-code-") as directory:
        root = Path(directory).resolve()
        _copy_code(root)
        src = root / "python/src"
        # 已导入的对象保留原身份。只调整行情包及其已导入子包，后续首次导入沿用启动时的文件。
        packages = []
        for name, module in sys.modules.copy().items():
            if module is None or not (name == "pmi.market_data" or name.startswith("pmi.market_data.")):
                continue
            paths = vars(module).get("__path__")
            if paths is not None:
                packages.append((paths, list(paths), str(src.joinpath(*name.split(".")))))
        # multiprocessing 的 spawn 会继承 sys.path，解析旧报告时也必须使用同一版。
        sys.path.insert(0, str(src))
        try:
            for paths, _, pinned in packages:
                paths[:] = [pinned]
            yield
        finally:
            for paths, original, _ in packages:
                paths[:] = original
            sys.path.remove(str(src))
