"""报告原值独立预期、身份、修订可知时间和缺失语义。"""
from copy import deepcopy
from decimal import Decimal, localcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from etf_flow_fixture import AT, END, stored_sample
from etf_holder_fixture import holder_bundle
from pmi.market_data.etf_flow.evidence import Evidence
from pmi.market_data.etf_flow.holders import calculate_report, report_catalog, visible_reports
from pmi.market_data.etf_flow.model import FlowError, digest
from pmi.market_data.etf_flow.repository import Repository
from pmi.market_data.storage.etf_store import Store
from pmi.market_data.storage.originals import Originals


class HolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='wolf-holder-tests-', dir='/private/tmp')
        cls.root = Path(cls.temporary.name)
        cls.store = Store(cls.root)
        cls.store.initialize()
        with cls.store.writer():
            cls.config, cls.inputs, cls.evidence, _ = stored_sample(cls.store)
            cls.raw = holder_bundle(cls.config, cls.evidence, cls.store)
        cls.members = {m.id for m in cls.config.pools[-1].members}

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()
        assert not cls.root.exists()

    def parse(self, raw=None):
        return Evidence.parse(raw or self.raw, self.members)

    def calculate(self, raw=None, index=1, on='2026-09-01'):
        evidence = self.parse(raw)
        return calculate_report(evidence.holder_reports[index], evidence.holder_reports,
                                {s.object_id: s for s in evidence.sources}, on)

    def test_exact_values_total_identity_join_and_new_holder(self):
        result = self.calculate()
        self.assertEqual(result['national_ratio'], '0.28')
        self.assertEqual(result['top_ten_shares'], '429')
        self.assertEqual(result['top_ten_ratio'], '0.429')
        self.assertEqual(result['rows'][0]['ratio'], '0.2')
        self.assertEqual(result['rows'][0]['change'], {'state': 'increase', 'value': '1', 'reason': None})
        self.assertEqual(result['rows'][1]['change']['state'], 'unchanged')
        self.assertEqual(result['rows'][2]['change']['value'], '-0.5')
        self.assertEqual(result['rows'][-1]['change']['state'], 'new')
        with localcontext() as context:
            context.prec = 180
            self.assertEqual(Decimal(result['change']['value']), Decimal(429) / Decimal(358) - 1)
        raw = deepcopy(self.raw)
        raw['holder_reports'][0]['rows'].reverse()
        self.assertEqual(result, self.calculate(raw))

    def test_period_and_correction_are_selected_by_public_time(self):
        evidence = self.parse()
        member = next(iter(self.members))
        reports = evidence.holder_reports
        self.assertEqual(visible_reports(reports, member, '2026-03-30'), [])
        self.assertEqual([r.id for r in visible_reports(reports, member, '2026-08-28')], [reports[0].id])
        self.assertEqual(visible_reports(reports, member, '2026-09-01')[0].id, reports[1].id)
        self.assertEqual(visible_reports(tuple(reversed(reports)), member, '2026-10-20')[0].id, reports[2].id)
        summary = report_catalog(reports, {s.object_id: s for s in evidence.sources}, member, '2026-10-20')
        self.assertEqual(summary['reports'][0]['national_ratio'], '0.3')
        self.assertNotIn('rows', summary['reports'][0])
        with self.assertRaises(FlowError):
            self.calculate(index=2)

    def test_unknown_publication_and_future_classification_do_not_leak(self):
        raw = deepcopy(self.raw)
        raw['holder_reports'] = raw['holder_reports'][:2]
        raw['holder_reports'][1]['published_date'] = None
        evidence = self.parse(raw)
        self.assertEqual(len(visible_reports(evidence.holder_reports, next(iter(self.members)), END)), 1)
        raw = deepcopy(self.raw)
        newer_source = raw['holder_reports'][2]['source_id']
        raw['holder_reports'][1]['rows'][0].update(classification_source_id=newer_source)
        result = self.calculate(raw)
        self.assertIsNone(result['national_ratio'])
        self.assertEqual(result['national_reason'], 'classification_unconfirmed')
        self.assertEqual(result['rows'][0]['classification'], 'unknown')
        self.assertIsNone(result['rows'][0]['classification_basis'])
        self.assertNotIn(newer_source, [s['object_id'] for s in result['sources']])

    def test_partial_denominator_missing_and_zero_previous(self):
        for field, value, reason in (('completeness', 'unverified', 'report_incomplete'),
                                     ('total_shares', None, 'denominator_invalid'),
                                     ('comparable', False, 'comparability_unconfirmed')):
            raw = deepcopy(self.raw)
            raw['holder_reports'][1][field] = value
            if field == 'total_shares':
                raw['holder_reports'][1]['denominator_basis'] = None
            result = self.calculate(raw)
            self.assertEqual(result['comparison_reason'], reason)
            self.assertEqual(result['rows'][-1]['change']['state'], 'unavailable')
        raw = deepcopy(self.raw)
        raw['holder_reports'][0]['rows'][0]['shares'] = '0'
        self.assertEqual(self.calculate(raw)['rows'][0]['change']['reason'], 'zero_comparison_base')
        raw['holder_reports'][1]['total_shares'] = '0'
        for row in raw['holder_reports'][1]['rows']:
            row['shares'] = '0'
        self.assertIsNone(self.calculate(raw)['national_ratio'])
        self.assertEqual(self.calculate(raw)['comparison_reason'], 'denominator_invalid')

    def test_missing_previous_never_guesses_another_period(self):
        raw = deepcopy(self.raw)
        raw['holder_reports'][1]['previous_report_id'] = 'missing-report'
        result = self.calculate(raw)
        self.assertEqual(result['comparison_reason'], 'previous_report_missing')
        self.assertEqual(result['rows'][-1]['change']['state'], 'unavailable')

    def test_unverified_alias_does_not_become_new_but_known_subjects_still_compare(self):
        raw = deepcopy(self.raw)
        raw['holder_reports'][0]['rows'][-1].update(identity_confirmed=False, identity_basis=None, identity_source_id=None)
        result = self.calculate(raw)
        self.assertEqual(result['rows'][-1]['change']['reason'], 'previous_identity_unconfirmed')
        self.assertEqual(result['rows'][0]['change']['value'], '1')
        raw['holder_reports'][1]['rows'][0].update(identity_confirmed=False, identity_basis=None, identity_source_id=None)
        result = self.calculate(raw)
        self.assertEqual(result['rows'][0]['change']['reason'], 'identity_unconfirmed')
        self.assertIsNone(result['national_ratio'])

    def test_current_exclusion_survives_unknown_cross_period_identity(self):
        raw = deepcopy(self.raw)
        row = raw['holder_reports'][1]['rows'][-1]
        row.update(identity_confirmed=False, identity_basis=None, identity_source_id=None)
        result = self.calculate(raw)
        self.assertEqual(result['national_ratio'], '0.28')  # (200 + 80) / 1000
        self.assertEqual(result['rows'][-1]['classification'], 'excluded')
        self.assertEqual(result['rows'][-1]['classification_basis'], row['classification_basis'])
        self.assertEqual(result['rows'][-1]['classification_source_id'], row['classification_source_id'])
        self.assertEqual(result['rows'][-1]['change'], {'state': 'unavailable', 'value': None, 'reason': 'identity_unconfirmed'})
        evidence = self.parse(raw)
        catalog = report_catalog(evidence.holder_reports, {s.object_id: s for s in evidence.sources},
            next(iter(self.members)), '2026-09-01')
        self.assertEqual(catalog['reports'][0]['national_ratio'], result['national_ratio'])
        for kind in ('included', 'unknown', 'future_exclusion'):
            candidate = deepcopy(raw)
            target = candidate['holder_reports'][1]['rows'][-1]
            if kind == 'included': target['classification'] = 'included'
            elif kind == 'unknown': target.update(classification='unknown', classification_basis=None, classification_source_id=None)
            else: target['classification_source_id'] = candidate['holder_reports'][2]['source_id']
            with self.subTest(kind=kind):
                unavailable = self.calculate(candidate)
                self.assertIsNone(unavailable['national_ratio'])
                self.assertEqual(unavailable['rows'][-1]['classification'], 'unknown')
                self.assertIsNone(unavailable['rows'][-1]['classification_source_id'])

    def test_duplicate_and_ambiguous_identity_contradictory_total_and_revision_rejected(self):
        for kind in ('duplicate', 'same_name_same_basis', 'sum_exceeds_total', 'incomplete_ten', 'revision_fork', 'revision_cycle'):
            raw = deepcopy(self.raw)
            row = raw['holder_reports'][1]
            if kind == 'duplicate': row['rows'][1]['subject_id'] = row['rows'][0]['subject_id']
            elif kind == 'same_name_same_basis': row['rows'][1]['name'] = row['rows'][0]['name']
            elif kind == 'sum_exceeds_total': row['total_shares'] = '1'
            elif kind == 'incomplete_ten': row['rows'].pop()
            elif kind == 'revision_fork':
                other = deepcopy(raw['holder_reports'][2]); other.update(id='forked-report', version='forked-version'); raw['holder_reports'].append(other)
            else:
                row['supersedes'] = raw['holder_reports'][2]['id']
                row['published_date'] = raw['holder_reports'][2]['published_date']
            with self.assertRaises(FlowError, msg=kind): self.parse(raw)

    def test_report_public_date_cannot_precede_its_own_source(self):
        raw = deepcopy(self.raw)
        raw['holder_reports'][1]['published_date'] = '2026-08-28'
        with self.assertRaisesRegex(FlowError, 'etf_invalid_holder_report_time'):
            self.parse(raw)

    def test_report_get_reads_no_originals_or_daily_inputs_and_old_report_immutable(self):
        evidence = self.parse()
        repo = Repository(self.store, verify_reads=False)
        with self.store.writer():
            snapshot = repo.publish(self.config, evidence, self.inputs, end=END, selection_at=AT,
                operation_key=digest('holder-publish'), expected=None)
        member = next(iter(self.members)); report = evidence.holder_reports[1]
        with (patch.object(Originals, 'get', side_effect=AssertionError('report GET must not read originals')),
              patch.object(self.store, 'input_window', side_effect=AssertionError('report GET must not read daily inputs'))):
            result = repo.holder_report(snapshot, member, report.id, '2026-09-01')
        self.assertEqual(result['report']['national_ratio'], '0.28')
        from test_sqlite_import import backup
        with tempfile.TemporaryDirectory(prefix='wolf-holder-restore-', dir='/private/tmp') as directory:
            target = Path(directory)
            self.assertTrue(backup(self.root, target/'copy')['passed'])
            self.assertTrue(backup(target/'copy', target/'restored')['passed'])
            restored = Repository(Store(target/'restored'))
            self.assertEqual(restored.holder_report(snapshot, member, report.id, '2026-09-01'), result)
        self.assertFalse(target.exists())
        with self.assertRaises(FlowError): repo.holder_report(snapshot, member, report.id, END)
        with self.assertRaises(FlowError): repo.holder_report(snapshot, 'unknown-member', report.id, '2026-09-01')
        changed = deepcopy(self.raw)
        changed['version'] = 'replacement-with-removed-report'
        changed['holder_reports'] = changed['holder_reports'][1:]
        with self.store.writer(), self.assertRaisesRegex(FlowError, 'etf_holder_report_history_changed'):
            repo.publish(self.config, self.parse(changed), self.inputs, end=END, selection_at=AT,
                operation_key=digest('holder-remove'), expected=snapshot)


if __name__ == '__main__':
    unittest.main()
