"""新定稿：按需窗口与完整输入对照，旧固定引用保留，GET不保存结果。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from etf_flow_fixture import AT, END, replace_field, stored_sample
from pmi.market_data.etf_flow.model import Configuration, FlowError, digest
from pmi.market_data.etf_flow.repository import Repository, group_ids
from pmi.market_data.etf_flow.view import build
from pmi.market_data.storage.etf_store import Store
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.validation import check_etf


class OnDemandTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='wolf-etf-demand-', dir='/private/tmp')
        self.root = Path(self.temporary.name)
        self.store = Store(self.root)
        self.store.initialize()
        self.repo = Repository(self.store, verify_reads=False)

    def tearDown(self):
        self.temporary.cleanup()
        self.assertFalse(self.root.exists())

    def seed(self, name='single', count=321, long_rule=False):
        with self.store.writer():
            config, inputs, evidence, dates = stored_sample(self.store, name, count)
            if long_rule:
                raw = deepcopy(config.raw)
                raw['rule_versions'][0].update(window=70, streak_days=90)
                config = Configuration.parse(raw)
            snapshot = self.repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                operation_key=digest('demand-initial'), expected=None, allow_daily_signal=True)
        return snapshot, config, inputs, evidence, dates

    def view(self, snapshot, end=None, period=60, group=None):
        return build(self.repo, snapshot, mode='current', period=period, end=end, group=group,
                     server_day='2026-11-06', calculated_at='2026-11-06T12:00:00+08:00')

    def files(self):
        return {str(p.relative_to(self.root)): (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                for p in self.root.rglob('*') if p.is_file()}

    def test_no_new_daily_results_and_get_is_rebuildable_and_read_only(self):
        snapshot, _, _, _, _ = self.seed()
        manifest = self.store.get_json(snapshot)
        self.assertEqual(manifest['format'], 'etf-flow-snapshot-v2')
        self.assertIsNone(manifest['archive_ref'])
        self.assertEqual(manifest['signal_refs'], [])
        before = self.files()
        with patch.object(Originals, 'get', side_effect=AssertionError('GET must not read originals')):
            view = self.view(snapshot)
            restarted = Repository(Store(self.root), verify_reads=False)
            again = build(restarted, snapshot, mode='current', period=60, end=None, group=None,
                server_day='2026-11-06', calculated_at='2026-11-06T12:00:00+08:00')
        self.assertEqual(view, again)
        self.assertEqual(before, self.files())
        self.assertEqual(view['summary']['evaluation']['amount'], '40')
        self.assertEqual(view['summary']['evaluation']['c2']['reason'], 'fewer_than_two_valid_members')
        self.assertEqual(view['data_status']['complete_amount_through'], END)
        self.assertNotEqual(view['selection_at'], view['calculated_at'])
        self.assertNotIn('history', view)
        self.assertNotIn('original_recorded', view['data_status'])
        with self.assertRaises(FlowError):
            build(self.repo, snapshot, mode='original', period=60, end=None, group=None, server_day='2026-11-06')

    def test_window_full_input_equality_long_rule_groups_and_earliest_history(self):
        snapshot, config, _, _, dates = self.seed('multiple', 700, long_rule=True)
        full_load = self.repo.load
        def whole(*args, **kwargs):
            kwargs.pop('window', None)
            return full_load(*args, **kwargs)
        groups = group_ids(config, AT)
        for end in (END, dates[-100], dates[100]):
            for period in (20, 60, 120, 260):
                for group in groups:
                    with patch.object(self.repo, 'load', whole):
                        expected = self.view(snapshot, end, period, group)
                    with patch.object(Originals, 'get', side_effect=AssertionError('raw forbidden')):
                        actual = self.view(snapshot, end, period, group)
                    self.assertEqual(actual, expected, (end, period, group))
        loaded = self.repo.load(snapshot, window=(None, 20, groups[-1], 'current'))
        self.assertLessEqual(len(loaded.inputs), (90 + 70 + 1) * len(loaded.calculator.pool.members))
        with self.assertRaises(FlowError):
            loaded.calculator.qualify()
        with self.assertRaises(FlowError):
            loaded.calculator.evaluate(END, groups[-1], original=True)
        with self.assertRaises(FlowError):
            loaded.calculator.evaluate(END, None)
        with self.assertRaises(FlowError):
            loaded.calculator.evaluate(dates[100], groups[-1])

    def test_complete_cutoff_before_screen_and_no_complete_day(self):
        snapshot, config, inputs, evidence, dates = self.seed(count=500)
        cutoff = dates[-100]
        missing = tuple(replace_field(row, 'nav', None) if row.date > cutoff else row for row in inputs)
        with self.store.writer():
            newer = self.repo.publish(config, evidence, missing, end=END, selection_at=AT,
                operation_key=digest('missing-tail'), expected=snapshot)
        view = self.view(newer, period=20)
        self.assertEqual(view['data_status']['complete_amount_through'], cutoff)
        self.assertTrue(all(row['evaluation']['amount'] is None for row in view['series']))
        self.assertIsNone(view['summary']['amount_20'])
        all_missing = tuple(replace_field(row, 'nav', None) for row in inputs)
        with self.store.writer():
            none = self.repo.publish(config, evidence, all_missing, end=END, selection_at=AT,
                operation_key=digest('missing-all'), expected=newer)
        self.assertIsNone(self.view(none, period=20)['data_status']['complete_amount_through'])

    def test_legacy_archive_and_signal_preserved_in_mixed_store(self):
        snapshot, config, inputs, evidence, _ = self.seed()
        loaded = self.repo.load(snapshot)
        calc = loaded.calculator
        # 明确合成一个旧格式发布，验证历史兼容；产品发布入口仍只产生v2。
        with self.store.writer():
            archive = {'format': 'etf-flow-recalculation-v1', 'selection_at': AT,
                'pool_hash': calc.pool.hash, 'rule_hash': calc.rule.hash, 'input_version': calc.input_version,
                'evaluations': [calc.evaluate(END, group) for group in group_ids(config, AT)]}
            archive_ref = self.store.put_json(archive)
            signal = {'format': 'etf-flow-signal-v1', 'date': END, 'recorded_at': AT,
                **{key: loaded.manifest[key] for key in ('configuration_ref', 'evidence_ref', 'dataset_ref', 'admission_refs', 'context_ref')},
                'evaluations': [calc.evaluate(END, group, original=True) for group in group_ids(config, AT)]}
            signal_ref = self.store.put_json(signal)
            legacy = {**loaded.manifest, 'format': 'etf-flow-snapshot-v1', 'archive_ref': archive_ref,
                'parent': snapshot, 'operation_key': digest('legacy-fixture'), 'signal_refs': [signal_ref]}
            legacy_id = self.store.put_json(legacy)
            self.store.publish(legacy_id, snapshot)
            newer = self.repo.publish(config, evidence, inputs, end=END, selection_at=AT,
                operation_key=digest('after-legacy'), expected=legacy_id, allow_daily_signal=True)
        self.assertEqual(self.store.get_json(newer)['signal_refs'], [signal_ref])
        self.assertEqual(self.store.get_json(archive_ref), archive)
        self.assertEqual(self.store.get_json(signal_ref), signal)
        self.assertEqual(self.store.get_json(legacy_id), legacy)
        self.assertEqual(self.repo.archived_evaluations(self.repo.load(legacy_id), 'current', None)[END]['amount'], '40')
        self.assertEqual(self.repo.evaluations(self.repo.load(newer), 'original', None)[END], signal['evaluations'][0])
        self.assertEqual(self.view(newer)['summary']['evaluation']['amount'], '40')
        with self.store.database.read() as connection:
            for identity in (snapshot, legacy_id, newer):
                check_etf(self.store.database, connection, identity)
        from test_sqlite_import import backup
        before = self.files()
        with tempfile.TemporaryDirectory(prefix='wolf-etf-restore-', dir='/private/tmp') as directory:
            target = Path(directory)
            first = backup(self.root, target/'backup')
            restored = backup(target/'backup', target/'restored')
            self.assertTrue(first['passed'] and restored['passed'])
            self.assertEqual(first['tables'], restored['tables'])
            other = Repository(Store(target/'restored'))
            self.assertEqual(other.evaluations(other.load(newer), 'original', None)[END], signal['evaluations'][0])
            self.assertEqual(other.store.get_json(legacy_id), legacy)
            self.assertEqual(other.store.get_json(archive_ref), archive)
        self.assertFalse(target.exists())
        self.assertEqual(before, self.files())


if __name__ == '__main__':
    unittest.main()
