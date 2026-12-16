"""实例内的有界计算缓存；键由完整请求身份组成，失败不缓存。"""
from collections import OrderedDict
import json
from threading import Lock, RLock
from typing import Callable, NamedTuple
from weakref import WeakValueDictionary


class _Entry(NamedTuple):
    payload: bytes
    preview: bool


class ResultCache:
    def __init__(self, *, entries: int = 12, independent: bool = False):
        self._entries = entries
        self._values: OrderedDict[tuple, _Entry] = OrderedDict()
        self._bytes = 0
        self._lock = Lock()
        # SQLite逐行装配释放GIL；多个首页视图同时解码会反复争用它。
        # 只串行未缓存计算，缓存命中不等待计算锁。
        # 需要读取原件的基金详情按完整键合并相同计算，不让一只基金排在另一只的 PDF 后面。
        self._calculate = RLock()
        self._by_key = WeakValueDictionary() if independent else None
        self._generation = 0

    def clear(self) -> None:
        with self._lock:
            self._values.clear()
            self._bytes = 0
            self._generation += 1

    def _find(self, key, allow_preview):
        item = self._values.get(key)
        if item is None or (item.preview and not allow_preview):
            return None
        self._values.move_to_end(key)
        return item.payload

    def _remember(self, key, payload, preview):
        old = self._values.get(key)
        if old is not None:
            # 慢到的首屏不能覆盖另一请求已核实的完整结果。
            if preview and not old.preview:
                return old.payload
            self._bytes -= len(old.payload)
            del self._values[key]
        self._values[key] = _Entry(payload, preview)
        self._bytes += len(payload)
        while len(self._values) > self._entries or self._bytes > 32 * 1048576:
            _, removed = self._values.popitem(last=False)
            self._bytes -= len(removed.payload)
        return payload

    def get(self, key: tuple, calculate: Callable[[], dict], *,
            preview_if: Callable[[dict], bool] | None = None) -> dict:
        """只允许首屏读取复用未完成的结果。普通请求须等完整计算，命中后统一返回副本。"""
        allow_preview = preview_if is not None
        with self._lock:
            value = self._find(key, allow_preview)
            if value is None:
                # 首屏不排在旧报告后面。完整读取仍按相同身份合并。
                gate = (self._by_key.setdefault((key, allow_preview), RLock())
                        if self._by_key is not None else self._calculate)
        if value is None:
            with gate:
                with self._lock:
                    value = self._find(key, allow_preview)
                    generation = self._generation
                if value is None:
                    result = calculate()
                    preview = bool(preview_if and preview_if(result))
                    value = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
                    if len(value) <= 32 * 1048576:
                        with self._lock:
                            # 维护/断连清理不能被较早开始的计算重新填回。
                            if generation == self._generation:
                                value = self._remember(key, value, preview)
        return json.loads(value)
