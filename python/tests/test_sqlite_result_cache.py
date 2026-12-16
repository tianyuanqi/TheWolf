"""首页并发计算、清理与失败缓存边界；不访问金融数据。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
import unittest

from pmi.market_data.storage.result_cache import ResultCache


class ResultCacheTests(unittest.TestCase):
    def test_same_key_computes_once_and_hits_do_not_wait_for_other_calculation(self):
        cache = ResultCache()
        cache.get(('warm',), lambda: {'value': 'warm'})
        started, release = Event(), Event()
        state_lock = Lock()
        state = {'calls': 0, 'active': 0, 'maximum': 0}
        def calculate(block=False):
            with state_lock:
                state['calls'] += 1; state['active'] += 1
                state['maximum'] = max(state['maximum'], state['active'])
            try:
                if block:
                    started.set()
                    self.assertTrue(release.wait(3))
                return {'value': 'calculated'}
            finally:
                with state_lock: state['active'] -= 1
        with ThreadPoolExecutor(max_workers=5) as pool:
            first = pool.submit(cache.get, ('same',), lambda: calculate(True))
            try:
                self.assertTrue(started.wait(3))
                same = [pool.submit(cache.get, ('same',), calculate) for _ in range(2)]
                other = pool.submit(cache.get, ('different',), calculate)
                hit = pool.submit(cache.get, ('warm',), lambda: self.fail('warm key recalculated'))
                self.assertEqual(hit.result(timeout=2), {'value': 'warm'})
            finally:
                release.set()
            for future in [first, *same, other]:
                self.assertEqual(future.result(timeout=3), {'value': 'calculated'})
        self.assertEqual(state, {'calls': 2, 'active': 0, 'maximum': 1})

    def test_fund_calculations_only_wait_for_the_same_input_version(self):
        cache = ResultCache(independent=True)
        started, release = Event(), Event()
        def slow():
            started.set()
            self.assertTrue(release.wait(5))
            return {"close": "2.000"}
        with ThreadPoolExecutor(max_workers=3) as pool:
            first = pool.submit(cache.get, ("first", 1), slow)
            try:
                self.assertTrue(started.wait(2))
                same = pool.submit(cache.get, ("first", 1), lambda: self.fail("同一基金重复计算"))
                other = pool.submit(cache.get, ("other", 1), lambda: {"close": "3.120"})
                self.assertEqual(other.result(timeout=2)["close"], "3.120")
                self.assertFalse(same.done())
            finally:
                release.set()
            self.assertEqual(same.result(timeout=2), first.result(timeout=2))
        self.assertFalse(cache._by_key)

    def test_preview_avoids_busy_report_and_never_replaces_a_complete_view(self):
        cache = ResultCache(independent=True)
        held, release = Event(), Event()
        def full():
            held.set()
            self.assertTrue(release.wait(5))
            return {"close": "2", "pct": "1"}
        def preview():
            return cache.get(("same",), lambda: {"close": "2"}, preview_if=lambda v: "pct" not in v)
        self.assertEqual(preview(), {"close": "2"})
        self.assertEqual(cache.get(("same",), lambda: self.fail("首屏不应重新解析"), preview_if=lambda v: True),
                         {"close": "2"})
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(cache.get, ("same",), full)
            try:
                self.assertTrue(held.wait(1))
                self.assertEqual(pool.submit(preview).result(timeout=1), {"close": "2"})
            finally:
                release.set()
            self.assertEqual(pending.result(timeout=1), preview())
        self.assertEqual(preview()["pct"], "1")

    def test_late_preview_does_not_replace_full_and_clear_invalidates_both(self):
        cache = ResultCache(entries=1, independent=True)
        started, release = Event(), Event()
        key = ("snapshot", 1)
        def slow():
            started.set()
            self.assertTrue(release.wait(3))
            return {"pending": True}

        with ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(cache.get, key, slow, preview_if=lambda v: True)
            try:
                self.assertTrue(started.wait(1))
                full = cache.get(key, lambda: {"close": 1})
            finally:
                release.set()
            self.assertEqual(waiting.result(1), full)
        self.assertEqual(cache.get(key, lambda: self.fail("不能被首屏覆盖")), full)
        cache.clear()
        self.assertEqual(cache.get(key, lambda: {"pending": True}, preview_if=lambda v: True), {"pending": True})
        self.assertEqual(cache.get(key, lambda: {"close": 2}), {"close": 2})
        self.assertGreater(cache._bytes, 0)

    def test_clear_during_calculation_does_not_repopulate_old_generation(self):
        cache, started, release = ResultCache(), Event(), Event()
        def old():
            started.set()
            self.assertTrue(release.wait(3))
            return {'value': 'old-request'}
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(cache.get, ('fixed',), old)
            try:
                self.assertTrue(started.wait(3)); cache.clear()
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3), {'value': 'old-request'})
        self.assertEqual(cache.get(('fixed',), lambda: {'value': 'new-calculation'}), {'value': 'new-calculation'})
        self.assertEqual(cache.get(('fixed',), lambda: self.fail('fresh result missing')), {'value': 'new-calculation'})

    def test_failure_capacity_and_mutation_do_not_pollute_other_results(self):
        cache = ResultCache()
        with self.assertRaises(ValueError):
            cache.get(('failed',), lambda: {'value': float('nan')})
        self.assertEqual(cache.get(('failed',), lambda: {'value': 'valid'}), {'value': 'valid'})
        for number in range(13): cache.get((number,), lambda number=number: {'nested': {'value': number}})
        self.assertEqual(cache.get((0,), lambda: {'value': 'recomputed'}), {'value': 'recomputed'})
        copy = cache.get((12,), lambda: self.fail('recent result evicted'))
        copy['nested']['value'] = 'mutated'
        self.assertEqual(cache.get((12,), lambda: self.fail('recent result evicted')), {'nested': {'value': 12}})
