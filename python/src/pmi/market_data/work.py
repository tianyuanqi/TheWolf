"""为本机服务标记不能中途换代码的请求和任务，不串行化正常读写。"""
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from threading import Lock
from typing import TypeVar

_T = TypeVar("_T")
_lock = Lock()
_count = 0


def _enter() -> None:
    global _count
    with _lock:
        _count += 1


def _leave() -> None:
    global _count
    with _lock:
        _count -= 1


@contextmanager
def active() -> Iterator[None]:
    """保护一次请求、后台操作或定时检查。定时器等待期间留出更新机会。"""
    _enter()
    try:
        yield
    finally:
        _leave()


def when_idle(change: Callable[[], None]) -> bool:
    """仅在没有进行中或已排队的工作时切换，期间新任务等切换完再进入。"""
    with _lock:
        if _count:
            return False
        change()
        return True


class WorkerPool(ThreadPoolExecutor):
    """从提交到结束都算进行中，包括在队列等待及取消的任务。"""

    def submit(self, fn: Callable[..., _T], /, *args, **kwargs) -> Future[_T]:
        _enter()
        try:
            future = super().submit(fn, *args, **kwargs)
        except BaseException:
            _leave()
            raise
        future.add_done_callback(lambda _: _leave())
        return future
