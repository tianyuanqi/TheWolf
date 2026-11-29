"""日常更新只用合成临时库与假传输；禁止测试意外联网或接触真实工作库。"""
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from contextlib import redirect_stdout

from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage.database import digest
from pmi.market_data.storage.documents import Documents
from pmi.market_data.storage.facts import Facts
from pmi.market_data.storage.observations import observation, provenance
from pmi.market_data.storage.originals import Originals
from pmi.market_data.storage.publications import Publications
from pmi.market_data.storage.integrity import Integrity
from pmi.market_data.storage.validation import check_all
from pmi.market_data.treasury_yields.cli import _backup_tool, main
from pmi.market_data.treasury_yields.daily import Daily
from pmi.market_data.treasury_yields.daily_state import State, MonthlyDownloads, BudgetStop, daily_slot, monthly_slot, read_json
from pmi.market_data.treasury_yields.daily_backup import Protection, fingerprints, rotation_candidates
from pmi.market_data.treasury_yields.inventory import build, apply
from pmi.market_data.treasury_yields.model import START, SERIES, SourceFile, YieldError
from pmi.market_data.treasury_yields.download import treasury_url, fred_url
from pmi.market_data.treasury_yields.retention import rotate, read as retention_read
from pmi.market_data.treasury_yields.store import TreasuryStore, current
from pmi.market_data.treasury_yields.parsing import treasury
from test_treasury_yields import source, STAMP


class DailyTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix='wolf-treasury-daily-', dir='/private/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        for name in ('work', 'state', 'backup', 'old'):
            (self.base / name).mkdir(mode=0o700)
        self.db = Database(self.base / 'work'); self.db.initialize()
        self.store = TreasuryStore(self.db)
        self.old = source('10/30/2026,1.00,4.91,5.31\n', '202610')
        self.ingest(self.old, '2026-10-30')
        with self.db.writer(), self.db.transaction() as c:
            Publications(c).domain('price-v2', digest('synthetic-prices'))
            self.other = Originals(self.db).put(b'synthetic price original')
            Facts(c).instrument('TEST:PRICE', 'index')
            field = {'trade_date': '2026-10-30', 'open': '1.00', 'high': '2.00', 'low': '1.00', 'close': '2.00',
                     'object_id': self.other, 'locator': 'test-row'}
            projection = Facts(c).price('TEST:PRICE', field, unit='points', precision=2, price_type='index_points')
            meta = {'source': 'synthetic', 'object_id': self.other, 'retrieved_at': STAMP}
            obs = observation(c, 'price-v2', Documents(c).put(meta), meta)
            provenance(c, 'price', projection, {self.other: [obs]}, [{'object_id': self.other, 'locator': 'test-row'}])
        self.price_before = {k: v for k, v in fingerprints(self.db).items() if k.startswith(('price_', 'source_price_'))}
        self.schema_before = self.schema()
        self.point = datetime.fromisoformat('2026-11-03T00:00:00+00:00')
        self.state = State.prepare(self.db, self.base / 'state')
        self.protection = Protection(self.state, self.base / 'backup', lambda: self.point)
        self.receipt = {'url': self.old.url, 'file': self.old.sha256 + '.raw', 'bytes': len(self.old.raw),
                        'sha256': self.old.sha256, 'started_at': STAMP, 'retrieved_at': STAMP, 'state': 'complete'}
        (self.base / 'old' / self.receipt['file']).write_bytes(self.old.raw)
        (self.base / 'old' / 'requests.json').write_text(json.dumps({'limit': 110, 'attempts': [self.receipt]}))
        self.calendar = self.base / 'calendar.json'
        dates = {}
        point = datetime(2026, 10, 1)
        while point.year < 2028:
            dates[point.date().isoformat()] = {'status': 'closed' if point.weekday() > 4 else 'open', 'source': 'synthetic calendar'}
            point += timedelta(days=1)
        self.calendar.write_text(json.dumps(dates))
        self.transport_calls = []
        self.responses = {self.old.url: self.old.raw,
            treasury_url('202611'): source('11/02/2026,1.00,4.92,5.32\n', '202611').raw}
        self.network = patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('Network forbidden in synthetic tests'))
        self.network.start(); self.addCleanup(self.network.stop)

    def schema(self):
        with self.db.read() as c:
            return [tuple(r) for r in c.execute('SELECT name,sql FROM sqlite_master ORDER BY name')]

    def ingest(self, material, end):
        preview = self.store.preview([material], START, end)
        return self.store.ingest([material], START, end, expected=preview['base_publication'])

    def clean(self):
        inventory = build(self.db, self.base / 'old')
        with self.state.lock():
            apply(self.state, inventory, inventory['sha256'], self.protection)
        self.state.value['fred_done'] = '2026-10'; self.state.save()
        return inventory

    def transport(self, url):
        self.transport_calls.append(url)
        return self.responses[url], 'text/plain'

    def runner(self):
        return Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, self.transport)

    def test_latest_only_append_no_old_value_comparison_and_price_unchanged(self):
        self.clean()
        self.responses[self.old.url] = source('10/30/2026,1.00,INVALID,INVALID\n', '202610').raw
        result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'published')
        with self.db.read() as c:
            values = current(c)
            self.assertEqual(values[(SERIES[0], '2026-10-30')].value, '4.91')
            self.assertEqual(values[(SERIES[0], '2026-11-02')].value, '4.92')
            latest = retention_read(c)['latest']
            self.assertEqual(len(values), 4)
        self.assertEqual(set(p.name for p in (self.db.root / 'objects').iterdir()), {self.other, latest})
        self.assertEqual(list(self.state.root.glob('pending-*.raw')), [])
        self.assertEqual(self.price_before, {k: v for k, v in fingerprints(self.db).items() if k in self.price_before})
        self.assertEqual(self.schema(), self.schema_before)
        Integrity(self.db).run('full', semantic_check=lambda c: check_all(self.db, c))
        calls = len(self.transport_calls)
        self.assertEqual(self.runner().tick()['daily']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), calls)

    def test_timezone_before_eight_and_coalescing(self):
        self.assertEqual(daily_slot(datetime.fromisoformat('2026-11-03T07:59:00+08:00')), '2026-11-02')
        self.assertEqual(daily_slot(datetime.fromisoformat('2026-11-03T09:00:00+09:00')), '2026-11-03')
        self.assertEqual(monthly_slot(datetime.fromisoformat('2026-11-05T07:59:00+08:00')), '2026-10')
        self.assertEqual(monthly_slot(datetime.fromisoformat('2026-11-05T08:00:00+08:00')), '2026-11')
        self.clean(); self.point = datetime.fromisoformat('2026-11-03T07:59:00+08:00')
        self.runner().tick()
        self.assertEqual(self.state.value['daily_done'], '2026-11-02')
        self.point += timedelta(minutes=1)
        self.runner().tick()
        self.assertEqual(self.state.value['daily_done'], '2026-11-03')

    def test_not_due_poll_does_not_scan_tables_acquire_writer_or_use_network(self):
        self.clean(); self.runner().tick()
        calls = len(self.transport_calls)
        with patch('pmi.market_data.treasury_yields.daily_backup.fingerprints', side_effect=AssertionError('full scan on idle poll')), \
                patch.object(Database, 'writer', side_effect=AssertionError('writer on idle poll')):
            result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'not_due')
        self.assertEqual(result['fred']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), calls)

    def test_budget_wait_does_not_repeat_work_until_next_due_day_or_month(self):
        self.clean(); self.seed_fred_new_dates(); self.point = datetime.fromisoformat('2026-11-05T08:00:00+08:00')
        self.state.value['attempts'] = [
            {'month': '2026-11', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(60)]
        self.state.save()
        result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'budget_wait')
        self.assertEqual(result['fred']['status'], 'budget_wait')
        self.point += timedelta(minutes=1)
        with patch('pmi.market_data.treasury_yields.daily_backup.fingerprints', side_effect=AssertionError('scan before next due')), \
                patch.object(Database, 'writer', side_effect=AssertionError('writer before next due')):
            result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'not_due')
        self.assertEqual(result['fred']['status'], 'not_due')
        self.assertEqual(self.transport_calls, [])

    def test_task_lock_and_fixed_directory(self):
        with self.state.lock():
            with self.assertRaisesRegex(YieldError, '正在运行'):
                with State(self.db, self.state.root).lock():
                    self.fail('second task entered')
        other = self.base / 'another'; other.mkdir()
        with self.assertRaises((YieldError, FileNotFoundError)):
            State.prepare(self.db, other)

    def test_budget_59_60_61_and_clock_month_rollover(self):
        downloads = MonthlyDownloads(self.state, lambda: self.point, self.transport)
        self.state.value['fred_closed'] = ['2026-11']
        self.state.value['attempts'] = [{'month': '2026-11', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(59)]
        self.state.save()
        downloads.fetch(self.old.url, 'daily-2026-11-03', 'treasury', lambda b: None)
        with self.assertRaises(BudgetStop):
            downloads.fetch(treasury_url('202611'), 'daily-2026-11-03', 'treasury', lambda b: None)
        self.assertEqual(downloads.used(), 60); self.assertEqual(len(self.transport_calls), 1)
        self.point = datetime.fromisoformat('2026-11-30T16:00:00+00:00')
        downloads.fetch(treasury_url('202611'), 'daily-2026-12-01', 'treasury', lambda b: None)
        self.assertEqual(downloads.used(), 1)
        self.assertEqual(sum(a['month'] == '2026-11' for a in self.state.value['attempts']), 60)

    def test_fred_reservation_and_two_failures_survive_restart(self):
        self.state.value['attempts'] = [{'month': '2026-11', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(56)]
        self.state.save()
        downloads = MonthlyDownloads(self.state, lambda: self.point, self.transport)
        with self.assertRaises(BudgetStop):
            downloads.fetch(self.old.url, 'daily-2026-11-03', 'treasury', lambda b: None)
        self.assertEqual(self.transport_calls, [])
        def fail(url):
            self.transport_calls.append(url); raise TimeoutError('not logged secret')
        for _ in range(2):
            state = State(self.db, self.state.root)
            with self.assertRaises(YieldError):
                MonthlyDownloads(state, lambda: self.point, fail).fetch(fred_url('DGS10', START, '2026-10-31'), 'fred-2026-11', 'fred', lambda b: None)
        self.assertEqual(len(self.transport_calls), 2)
        self.assertNotIn('not logged secret', self.state.path.read_text())

    def test_fred_late_series_not_passed_and_raw_cleaned(self):
        self.clean(); self.seed_fred_new_dates(); self.point = datetime.fromisoformat('2026-11-05T08:00:00+08:00')
        self.state.value['daily_done'] = '2026-11-05'; self.state.save()
        for series, rows in [('DGS10', '2026-10-30,4.91'), ('DGS30', '2026-10-30,.')]:
            self.responses[fred_url(series, '2026-10-30', '2026-10-30')] = ('observation_date,' + series + '\n' + rows + '\n').encode()
        result = self.runner().tick()['fred']
        self.assertFalse(result['passed']); self.assertEqual(result['status'], 'incomplete')
        self.assertIn('2026-10-30', result['awaiting_fred_dates'][SERIES[1]])
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])
        calls = len(self.transport_calls); self.runner().tick(); self.assertEqual(len(self.transport_calls), calls)

    def test_fred_incremental_baseline_skips_existing_history_without_network(self):
        self.clean(); self.point = datetime.fromisoformat('2026-11-05T08:00:00+08:00')
        self.state.value['daily_done'] = '2026-11-05'; self.state.save()
        result = self.runner().tick()
        self.assertEqual(result['fred']['status'], 'no_new_data')
        self.assertEqual(self.transport_calls, [])
        self.assertEqual(self.state.value['fred_incremental']['baseline'], dict.fromkeys(SERIES, '2026-10-30'))
        self.assertNotIn('passed', result['fred'])

    def new_fred_batch(self) -> None:
        self.clean(); self.runner().initialize_fred_scope()
        self.ingest(source('11/02/2026,1.00,4.92,5.32\n11/03/2026,1.00,4.93,5.33\n'
                           '11/04/2026,1.00,4.94,5.34\n', '202611'), '2026-11-04')
        self.fred_only('2026-12-05T08:00:00+08:00')
        for series, values in [('DGS10', ('4.92', '4.93', '4.94')), ('DGS30', ('5.32', '5.33', '5.34'))]:
            rows = ''.join(f'2026-11-{day:02d},{value}\n' for day, value in zip((2, 3, 4), values))
            self.responses[fred_url(series, '2026-11-02', '2026-11-04')] = f'observation_date,{series}\n{rows}'.encode()

    def test_fred_only_downloads_and_compares_new_dates_then_advances_once(self):
        self.new_fred_batch()
        before = fingerprints(self.db)
        result = self.runner().tick()['fred']
        self.assertEqual(result['status'], 'passed'); self.assertEqual(result['comparisons'], 6)
        self.assertEqual(self.transport_calls, [fred_url(s, '2026-11-02', '2026-11-04') for s in ('DGS10', 'DGS30')])
        self.assertEqual(fingerprints(self.db), before)
        baseline = self.state.value['fred_incremental']['baseline']
        self.assertEqual(baseline, dict.fromkeys(SERIES, '2026-10-30'))
        self.ingest(source('11/05/2026,1.00,4.95,5.35\n', '202611'), '2026-11-05')
        self.state = State(self.db, self.state.root)
        self.fred_only('2027-01-05T08:00:00+08:00')
        for series, value in [('DGS10', '4.95'), ('DGS30', '5.35')]:
            self.responses[fred_url(series, '2026-11-05', '2026-11-05')] = f'observation_date,{series}\n2026-11-05,{value}\n'.encode()
        self.assertEqual(self.runner().tick()['fred']['comparisons'], 2)
        self.assertEqual(self.transport_calls[-2:], [fred_url(s, '2026-11-05', '2026-11-05') for s in ('DGS10', 'DGS30')])
        self.assertEqual(self.state.value['fred_incremental']['baseline'], baseline)

    def test_fred_missing_new_day_retries_only_that_day_and_series_next_month(self):
        self.new_fred_batch()
        self.responses[fred_url('DGS10', '2026-11-02', '2026-11-04')] = (
            b'observation_date,DGS10\n2026-11-02,4.92\n2026-11-03,.\n2026-11-04,4.94\n')
        result = self.runner().tick()['fred']
        self.assertFalse(result['passed']); self.assertEqual(result['comparisons'], 5)
        self.assertEqual(result['awaiting_fred_dates'], {SERIES[0]: ['2026-11-03'], SERIES[1]: []})
        self.fred_only('2026-12-06T08:00:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        self.fred_only('2027-01-05T08:00:00+08:00')
        self.responses[fred_url('DGS10', '2026-11-03', '2026-11-03')] = b'observation_date,DGS10\n2026-11-03,4.93\n'
        result = self.runner().tick()['fred']
        self.assertEqual(result['status'], 'passed'); self.assertEqual(result['comparisons'], 1)
        self.assertEqual(len(self.transport_calls), 3)
        self.assertEqual(self.transport_calls[-1], fred_url('DGS10', '2026-11-03', '2026-11-03'))
        self.assertEqual(self.state.value['fred_incremental']['progress'][SERIES[0]]['pending'], [])

    def test_fred_difference_is_preserved_without_rechecking_completed_dates(self):
        self.new_fred_batch()
        url = fred_url('DGS10', '2026-11-02', '2026-11-04')
        self.responses[url] = self.responses[url].replace(b'4.92', b'4.00')
        before = fingerprints(self.db)
        result = self.runner().tick()['fred']
        self.assertEqual(result['status'], 'incomplete'); self.assertEqual(result['difference_count'], 1)
        self.assertEqual(fingerprints(self.db), before)
        self.fred_only('2027-01-05T08:00:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'no_new_data')
        self.assertEqual(len(self.transport_calls), 2)
        self.assertEqual(self.state.value['fred_reports']['2026-12']['difference_count'], 1)

    def test_fred_overbroad_response_does_not_compare_old_dates_or_advance(self):
        self.new_fred_batch()
        self.responses[fred_url('DGS10', '2026-11-02', '2026-11-04')] = (
            b'observation_date,DGS10\n2026-10-30,0.00\n2026-11-02,4.92\n')
        progress = json.loads(json.dumps(self.state.value['fred_incremental']['progress']))
        result = self.runner().tick()['fred']
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.state.value['fred_incremental']['progress'], progress)
        self.assertEqual(self.transport_calls, [fred_url('DGS10', '2026-11-02', '2026-11-04')] * 2)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])

    def test_fred_download_completed_before_progress_checkpoint_resumes_without_network_repeat(self):
        self.new_fred_batch()
        original = State.save
        interrupted = False
        def checkpoint(state):
            nonlocal interrupted
            if not interrupted and state.value.get('fred_active', {}).get('completed'):
                interrupted = True
                raise KeyboardInterrupt('synthetic interruption before progress checkpoint')
            return original(state)
        with patch.object(State, 'save', checkpoint), self.assertRaises(KeyboardInterrupt):
            self.runner().tick()
        self.state = State(self.db, self.state.root)
        self.assertEqual(len(self.transport_calls), 1)
        self.assertEqual(len(list(self.state.root.glob('pending-fred-*.raw'))), 1)
        self.assertEqual(self.runner().tick()['fred']['status'], 'passed')
        self.assertEqual(len(self.transport_calls), 2)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])

    def test_fred_scope_initialization_interruption_preserves_original_baseline(self):
        self.clean()
        original = State.save
        def checkpoint(state):
            if state.value.get('fred_incremental', {}).get('activated'):
                raise KeyboardInterrupt('synthetic scope-change interruption')
            return original(state)
        with patch.object(State, 'save', checkpoint), self.assertRaises(KeyboardInterrupt):
            self.runner().initialize_fred_scope()
        self.ingest(source('11/02/2026,1.00,4.92,5.32\n', '202611'), '2026-11-02')
        self.state = State(self.db, self.state.root)
        self.runner().initialize_fred_scope()
        self.assertTrue(self.state.value['fred_incremental']['activated'])
        self.assertEqual(self.state.value['fred_incremental']['baseline'], dict.fromkeys(SERIES, '2026-10-30'))
        self.fred_only('2026-12-05T08:00:00+08:00')
        for series, value in [('DGS10', '4.92'), ('DGS30', '5.32')]:
            self.responses[fred_url(series, '2026-11-02', '2026-11-02')] = f'observation_date,{series}\n2026-11-02,{value}\n'.encode()
        self.assertEqual(self.runner().tick()['fred']['comparisons'], 2)

    def test_fred_missing_or_backward_progress_stops_without_rebuilding_baseline(self):
        self.new_fred_batch()
        progress = self.state.value.pop('fred_incremental'); self.state.save()
        with self.assertRaisesRegex(YieldError, '进度丢失'):
            self.runner().tick()
        self.assertEqual(self.transport_calls, [])
        self.state.value['fred_incremental'] = progress
        progress['progress'][SERIES[0]]['through'] = '2026-10-29'; self.state.save()
        with self.assertRaisesRegex(YieldError, '进度越过'):
            self.runner().tick()
        self.assertEqual(self.transport_calls, [])

    def test_legacy_full_history_timeout_is_cancelled_without_resetting_history(self):
        self.clean()
        checked = '2026-11-05T00:01:00+00:00'
        legacy = {'status': 'failed', 'error': 'YieldError', 'checked_at': checked, 'evidence': []}
        attempts = [{'month': '2026-11', 'job': 'fred-2026-11', 'kind': 'fred',
                     'url': fred_url('DGS10', START, '2026-10-31'), 'status': 'failed',
                     'error': 'TimeoutError', 'started_at': checked, 'retrieved_at': checked,
                     'retry': retry} for retry in (False, True)]
        self.state.value.update(daily_done='2026-11-05', fred_done='2026-11', fred_closed=['2026-11'],
                                attempts=attempts, fred_reports={'2026-11': legacy})
        self.state.save()
        self.point = datetime.fromisoformat('2026-11-06T07:59:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        self.assertEqual(self.transport_calls, [])
        self.point += timedelta(minutes=1)
        self.state.value['daily_done'] = '2026-11-06'; self.state.save()
        before = fingerprints(self.db)
        result = self.runner().tick()
        self.assertEqual(result['fred']['status'], 'not_due')
        self.assertEqual(result['requests_used'], 2)
        self.assertEqual(self.state.value['attempts'][:2], attempts)
        self.assertEqual(self.state.value['fred_reports']['2026-11'], legacy)
        self.assertEqual(self.state.value['fred_incremental']['baseline'], dict.fromkeys(SERIES, '2026-10-30'))
        self.assertEqual(fingerprints(self.db), before)
        self.state = State(self.db, self.state.root)
        with patch.object(Database, 'writer', side_effect=AssertionError('idle writer')):
            self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), 0)

    def seed_fred_new_dates(self) -> None:
        """合成进度：10月29日是旧边界，库中10月30日这批仍待首次核对。"""
        self.runner().initialize_fred_scope()
        self.state.value['fred_incremental']['baseline'] = dict.fromkeys(SERIES, '2026-10-29')
        self.state.value['fred_incremental']['progress'] = {
            s: {'through': '2026-10-29', 'pending': []} for s in SERIES}
        self.state.save()

    def fred_only(self, point: str) -> None:
        if 'fred_incremental' not in self.state.value:
            self.seed_fred_new_dates()
        self.point = datetime.fromisoformat(point)
        self.state.value['daily_done'] = daily_slot(self.point); self.state.save()

    def fred_responses(self, ten: str = '4.91') -> None:
        for series, value in [('DGS10', ten), ('DGS30', '5.31')]:
            self.responses[fred_url(series, '2026-10-30', '2026-10-30')] = f'observation_date,{series}\n2026-10-30,{value}\n'.encode()

    def test_fred_repeated_timeouts_wait_until_each_next_day_and_restart_keeps_limits(self):
        self.clean(); self.fred_only('2026-11-05T08:00:00+08:00')
        def timeout(url):
            self.transport_calls.append(url)
            raise TimeoutError('synthetic timeout')
        def run():
            return Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, timeout).tick()
        self.assertEqual(run()['fred']['next_retry_at'], '2026-11-06T08:00:00+08:00')
        self.state = State(self.db, self.state.root)
        self.assertEqual(run()['fred']['status'], 'not_due')
        self.fred_only('2026-11-06T07:59:00+08:00')
        self.assertEqual(run()['fred']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), 2)
        self.fred_only('2026-11-06T08:00:00+08:00')
        self.assertEqual(run()['fred']['next_retry_at'], '2026-11-07T08:00:00+08:00')
        self.assertEqual(len(self.transport_calls), 4)
        self.state = State(self.db, self.state.root)
        before = self.state.path.read_bytes()
        with patch.object(Database, 'writer', side_effect=AssertionError('idle writer')):
            self.assertEqual(run()['fred']['status'], 'not_due')
        self.assertEqual(self.state.path.read_bytes(), before)
        self.fred_only('2026-11-07T08:00:00+08:00'); self.fred_responses()
        self.assertEqual(self.runner().tick()['fred']['status'], 'passed')
        self.assertEqual(len(self.state.value['fred_round_reports']), 3)
        self.assertEqual(len(self.transport_calls), 6)
        self.fred_only('2026-11-08T08:00:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), 6)

    def test_fred_retry_after_midnight_timeout_uses_actual_failure_day(self):
        self.clean(); self.fred_only('2026-11-05T23:59:55+08:00')
        def timeout(url):
            self.point += timedelta(seconds=10)
            raise TimeoutError('synthetic timeout')
        result = Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, timeout).tick()
        self.assertEqual(result['fred']['next_retry_at'], '2026-11-07T08:00:00+08:00')
        self.fred_only('2026-11-06T08:00:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')

    def test_fred_retry_raw_and_history_survive_interruption_without_refetching_success(self):
        self.clean(); self.fred_only('2026-11-05T08:00:00+08:00'); self.fred_responses()
        def first(url):
            if 'DGS30' in url:
                self.transport_calls.append(url); raise TimeoutError('synthetic timeout')
            return self.transport(url)
        Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, first).tick()
        old = self.state.value['fred_reports']['2026-11']
        self.assertEqual(len(old['evidence']), 1)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])
        self.fred_only('2026-11-06T08:00:00+08:00'); self.fred_responses(ten='4.92')
        def interrupted(url):
            if 'DGS30' in url:
                self.transport_calls.append(url); raise RuntimeError('synthetic process exit')
            return self.transport(url)
        with self.assertRaises(RuntimeError):
            Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, interrupted).tick()
        self.state = State(self.db, self.state.root)
        self.assertEqual(len(list(self.state.root.glob('pending-fred-*.raw'))), 0)
        result = self.runner().tick()
        self.assertEqual(result['fred']['status'], 'passed')
        self.assertEqual(len(self.transport_calls), 5)
        self.assertEqual(sum('DGS10' in url for url in self.transport_calls), 1)
        self.assertEqual(self.state.value['fred_round_reports']['fred-2026-11-incremental'], old)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])
        self.assertNotIn('fred_active', self.state.value)

    def fred_retry_at_budget(self) -> dict:
        self.clean(); self.fred_only('2026-11-29T08:00:00+08:00')
        self.state.value['attempts'] = [
            {'month': '2026-11', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(57)]
        self.state.save()
        def timeout(url):
            self.transport_calls.append(url); raise TimeoutError('synthetic timeout')
        Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, timeout).tick()
        first = self.state.value['fred_reports']['2026-11']
        self.fred_only('2026-11-30T08:00:00+08:00'); self.fred_responses()
        result = self.runner().tick()
        self.assertEqual(result['fred']['status'], 'budget_wait')
        self.assertEqual(result['requests_used'], 60)
        self.assertEqual(len(self.transport_calls), 3)
        self.assertEqual(len(list(self.state.root.glob('pending-fred-*.raw'))), 1)
        with patch.object(Database, 'writer', side_effect=AssertionError('budget idle writer')):
            self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        return first

    def test_fred_retry_stops_at_sixty_and_resumes_next_month_without_recounting_cache(self):
        self.fred_retry_at_budget()
        november = list(self.state.value['attempts'])
        self.fred_only('2026-12-01T07:59:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')
        self.assertEqual(len(self.transport_calls), 3)
        self.state = State(self.db, self.state.root)
        self.fred_only('2026-12-01T08:00:00+08:00')
        result = self.runner().tick()
        self.assertEqual(result['fred']['status'], 'passed')
        self.assertEqual(result['requests_used'], 1)
        self.assertEqual(len(self.transport_calls), 4)
        self.assertEqual(self.state.value['attempts'][:60], november)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])

    def test_unfinished_fred_retry_coalesces_into_new_month_and_preserves_both_old_rounds(self):
        first = self.fred_retry_at_budget()
        self.fred_only('2026-12-05T08:00:00+08:00'); self.fred_responses()
        self.runner().tick()
        rounds = self.state.value['fred_round_reports']
        self.assertEqual(rounds['fred-2026-11-incremental'], first)
        partial = rounds['fred-2026-11-incremental-retry-2026-11-30']
        self.assertEqual(partial['status'], 'incomplete')
        self.assertEqual(partial['merged_into'], '2026-12')
        self.assertEqual(len(partial['evidence']), 1)
        self.assertEqual(len(self.transport_calls), 4)
        self.assertIn('DGS30', self.transport_calls[-1])
        self.assertIn('cosd=2026-10-30&coed=2026-10-30', self.transport_calls[-1])
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])

    def test_wrapped_fred_timeout_is_retryable_and_non_timeout_failure_is_not(self):
        from urllib.error import URLError
        self.clean(); self.fred_only('2026-11-05T08:00:00+08:00')
        def wrapped(url):
            raise URLError(TimeoutError('private diagnostic'))
        result = Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, wrapped).tick()
        self.assertEqual(result['fred']['next_retry_at'], '2026-11-06T08:00:00+08:00')
        self.assertNotIn('private diagnostic', self.state.path.read_text())
        self.fred_only('2026-11-06T08:00:00+08:00')
        def invalid(url):
            raise ValueError('invalid source')
        result = Daily(self.state, self.base / 'backup', self.calendar, lambda: self.point, invalid).tick()
        self.assertNotIn('next_retry_at', result['fred'])
        self.fred_only('2026-11-07T08:00:00+08:00')
        self.assertEqual(self.runner().tick()['fred']['status'], 'not_due')

    def test_gap_and_null_do_not_write_or_discard_last_valid(self):
        self.clean()
        self.responses[treasury_url('202611')] = source('11/03/2026,1.00,4.92,5.32\n', '202611').raw
        self.point = datetime.fromisoformat('2026-11-04T08:00:00+08:00')
        result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'failed')
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))
        with self.db.read() as c:
            self.assertEqual(retention_read(c)['latest'], self.old.sha256)

    def test_empty_month_retains_last_valid_and_wrong_period_old_rows_rejected(self):
        self.clean()
        self.responses[treasury_url('202611')] = b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
        result = self.runner().tick()['daily']
        self.assertEqual(result['status'], 'awaiting_source')
        self.assertTrue(result['months'][-1]['empty_month'])
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))
        with self.db.read() as c:
            self.assertEqual(retention_read(c)['latest'], self.old.sha256)
        self.assertTrue((self.db.root / 'objects' / self.old.sha256).exists())
        self.assertEqual(list(self.state.root.glob('pending-*.raw')), [])
        wrong = SourceFile(self.old.raw, treasury_url('202611'), STAMP, STAMP, '202611', 'xml', '2026-10-30')
        with self.assertRaisesRegex(YieldError, '超出请求期间'):
            treasury(wrong)

    def test_truncated_response_retries_once_without_losing_valid_original(self):
        self.clean()
        self.responses[treasury_url('202611')] = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        result = self.runner().tick()['daily']
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.transport_calls.count(treasury_url('202611')), 2)
        self.assertTrue((self.db.root / 'objects' / self.old.sha256).exists())
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))

    def test_multimonth_budget_commits_complete_month_and_resumes_without_refetch(self):
        self.clean()
        self.point = datetime.fromisoformat('2026-12-02T08:00:00+08:00')
        self.state.value.update(fred_done='2026-11', fred_closed=['2026-12'], attempts=[
            {'month': '2026-12', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(58)])
        self.state.save()
        for period, count in [('202611', 30), ('202612', 31)]:
            rows = ''.join(f'{period[4:]}/{day:02d}/{period[:4]},1.00,4.92,5.32\n'
                           for day in range(1, count + 1) if datetime(int(period[:4]), int(period[4:]), day).weekday() < 5)
            self.responses[treasury_url(period)] = source(rows, period).raw
        first = self.runner().tick()['daily']
        self.assertEqual(first['status'], 'budget_wait')
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-11-30'))
        self.assertEqual(self.state.value['month_cursor'], '202612')
        self.assertEqual(len(self.transport_calls), 2)
        calls = list(self.transport_calls)
        self.state = State(self.db, self.state.root)
        self.point = datetime.fromisoformat('2027-01-01T08:00:00+08:00')
        self.state.value['fred_done'] = '2026-12'; self.state.save()
        final = self.runner().tick()['daily']
        self.assertEqual(final['status'], 'published')
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-12-31'))
        self.assertEqual(self.transport_calls[len(calls):], [treasury_url('202612')])
        self.assertEqual(sum(a['month'] == '2026-12' for a in self.state.value['attempts']), 60)
        self.assertEqual(sum(a['month'] == '2027-01' for a in self.state.value['attempts']), 1)
        self.assertEqual(len(list((self.db.root / 'objects').iterdir())), 2)

    def test_month_cursor_survives_interruption_after_download_unlink(self):
        self.clean(); self.point = datetime.fromisoformat('2026-12-02T08:00:00+08:00')
        self.state.value.update(fred_done='2026-11', fred_closed=['2026-12'], attempts=[
            {'month': '2026-12', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(58)])
        self.state.save()
        for period, count in [('202611', 30), ('202612', 31)]:
            rows = ''.join(f'{period[4:]}/{day:02d}/{period[:4]},1.00,4.92,5.32\n'
                           for day in range(1, count + 1) if datetime(int(period[:4]), int(period[4:]), day).weekday() < 5)
            self.responses[treasury_url(period)] = source(rows, period).raw
        november_hash = hashlib.sha256(self.responses[treasury_url('202611')]).hexdigest()
        original = MonthlyDownloads.discard
        def interrupted(downloads, receipt):
            original(downloads, receipt)
            if receipt['sha256'] == november_hash:
                raise KeyboardInterrupt('synthetic exit after unlink')
        with patch.object(MonthlyDownloads, 'discard', interrupted), self.assertRaises(KeyboardInterrupt):
            self.runner().tick()
        self.state = State(self.db, self.state.root)
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-11-30'))
        self.assertEqual(self.state.value['month_cursor'], '202612')
        self.assertTrue(self.state.value['pending_discards'])
        calls = len(self.transport_calls)
        self.point = datetime.fromisoformat('2027-01-01T08:00:00+08:00')
        self.state.value['fred_done'] = '2026-12'; self.state.save()
        self.runner().tick()
        self.assertEqual(self.transport_calls[calls:], [treasury_url('202612')])
        self.assertEqual(self.state.value['pending_discards'], [])

    def test_fred_reports_survive_month_change_and_cleanup_interruption(self):
        self.clean(); self.seed_fred_new_dates(); self.point = datetime.fromisoformat('2026-11-05T08:00:00+08:00')
        self.state.value['daily_done'] = '2026-11-05'; self.state.save()
        for series, value in [('DGS10', '4.91'), ('DGS30', '5.31')]:
            self.responses[fred_url(series, '2026-10-30', '2026-10-30')] = f'observation_date,{series}\n2026-10-30,{value}\n'.encode()
        with patch.object(MonthlyDownloads, 'discard', side_effect=OSError('synthetic interruption')):
            with self.assertRaises(OSError):
                self.runner().tick()
        self.state = State(self.db, self.state.root)
        report = self.state.value['fred_reports']['2026-11']
        self.assertEqual(len(report['evidence']), 2)
        calls = len(self.transport_calls)
        self.runner().tick()
        self.assertEqual(len(self.transport_calls), calls)
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])
        self.point = datetime.fromisoformat('2026-12-05T08:00:00+08:00')
        self.state.value['daily_done'] = '2026-12-05'; self.state.save()
        self.runner().tick()
        self.assertEqual(self.state.value['fred_reports']['2026-11'], report)
        self.assertEqual(self.state.value['fred_reports']['2026-12']['status'], 'no_new_data')
        self.assertEqual(len(self.transport_calls), calls)

    def interrupted_month(self, phase):
        self.clean(); self.point = datetime.fromisoformat('2026-12-02T08:00:00+08:00')
        self.state.value.update(fred_done='2026-11', fred_closed=['2026-12'], attempts=[
            {'month': '2026-12', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(58)])
        self.state.save()
        for period, count in [('202611', 30), ('202612', 31)]:
            rows = ''.join(f'{period[4:]}/{day:02d}/{period[:4]},1.00,4.92,5.32\n'
                           for day in range(1, count + 1) if datetime(int(period[:4]), int(period[4:]), day).weekday() < 5)
            self.responses[treasury_url(period)] = source(rows, period).raw
        ingest = TreasuryStore.ingest
        def interrupt_ingest(store, sources, *args, **kwargs):
            selected = sources[0].period == '202611'
            if selected and phase == 'before_ingest':
                raise KeyboardInterrupt('synthetic exit before commit')
            result = ingest(store, sources, *args, **kwargs)
            if selected and phase == 'after_ingest':
                raise KeyboardInterrupt('synthetic exit after commit')
            return result
        def interrupt_rotate(database, material):
            result = rotate(database, material)
            if material.period == '202611' and phase == 'after_rotate':
                raise KeyboardInterrupt('synthetic exit after rotation')
            return result
        with patch.object(TreasuryStore, 'ingest', interrupt_ingest), \
                patch('pmi.market_data.treasury_yields.daily.rotate', interrupt_rotate), self.assertRaises(KeyboardInterrupt):
            self.runner().tick()
        self.state = State(self.db, self.state.root)
        self.assertEqual(self.state.value['pending_month']['source']['period'], '202611')
        calls = len(self.transport_calls)
        self.point = datetime.fromisoformat('2027-01-01T08:00:00+08:00')
        self.state.value['fred_done'] = '2026-12'; self.state.save()
        self.runner().tick()
        self.assertEqual(self.transport_calls[calls:], [treasury_url('202612')])
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-12-31'))
        self.assertEqual(len(list((self.db.root / 'objects').iterdir())), 2)
        self.assertEqual(list(self.state.root.glob('pending-*.raw')), [])
        self.assertNotIn('pending_month', self.state.value)

    def test_interrupted_before_month_commit_resumes_same_receipt(self):
        self.interrupted_month('before_ingest')

    def test_interrupted_after_month_commit_resumes_same_receipt(self):
        self.interrupted_month('after_ingest')

    def test_interrupted_after_rotation_resumes_same_receipt(self):
        self.interrupted_month('after_rotate')

    def test_commit_then_rotation_interruption_keeps_facts_and_next_day_converges(self):
        self.clean()
        def interrupt(database, material):
            if material.period == '202611':
                raise OSError('synthetic interruption')
            return rotate(database, material)
        with patch('pmi.market_data.treasury_yields.daily.rotate', side_effect=interrupt):
            result = self.runner().tick()['daily']
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-11-02'))
        self.assertTrue((self.db.root / 'objects' / self.old.sha256).exists())
        with self.db.read() as c:
            before = {tuple(r) for r in c.execute('SELECT * FROM daily_metric')}
        self.point += timedelta(days=1)
        self.runner().tick()
        with self.db.read() as c:
            self.assertEqual({tuple(r) for r in c.execute('SELECT * FROM daily_metric')}, before)
            latest = retention_read(c)['latest']
        self.assertEqual({p.name for p in (self.db.root / 'objects').iterdir()}, {self.other, latest})
        self.assertEqual(list(self.state.root.glob('pending-*.raw')), [])

    def test_missed_weekly_restore_runs_without_network_and_failure_stops_all_work(self):
        self.clean()
        self.point = datetime.fromisoformat('2026-11-10T08:00:00+08:00')
        self.state.value.update(daily_done='2026-11-10', fred_done='2026-11'); self.state.save()
        self.runner().tick()
        self.assertEqual(self.state.value['restore_week'], '2026-11-09')
        self.assertEqual(self.transport_calls, [])
        self.assertEqual(list((self.base / 'backup').glob('treasury-daily-restore-*')), [])
        self.point += timedelta(days=7)
        actual = _backup_tool()
        with patch('pmi.market_data.treasury_yields.daily_backup._backup_tool') as tool:
            tool.return_value.logical_fingerprints = actual.logical_fingerprints
            tool.return_value.backup.side_effect = OSError('synthetic restore failure')
            with self.assertRaises(OSError):
                self.runner().tick()
        self.assertIn('restore_pending', self.state.value)
        self.assertEqual(self.transport_calls, [])
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))

    def test_rolled_back_original_is_reclaimed_without_touching_foreign_orphan(self):
        self.clean()
        foreign_raw = b'foreign unfinished object'
        foreign_id = hashlib.sha256(foreign_raw).hexdigest()
        foreign = self.db.root / 'objects' / foreign_id
        foreign.write_bytes(foreign_raw)
        with patch('pmi.market_data.treasury_yields.store.validate', side_effect=YieldError('synthetic rollback')):
            self.assertEqual(self.runner().tick()['daily']['status'], 'failed')
        failed_id = hashlib.sha256(self.responses[treasury_url('202611')]).hexdigest()
        self.assertTrue((self.db.root / 'objects' / failed_id).exists())
        self.assertIn(failed_id, self.state.value['pending_objects'])
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))
        self.point += timedelta(days=1)
        self.responses[treasury_url('202611')] = source('11/02/2026,1.00,4.92,5.32\n11/03/2026,1.00,4.93,5.33\n', '202611').raw
        self.assertEqual(self.runner().tick()['daily']['status'], 'published')
        self.assertFalse((self.db.root / 'objects' / failed_id).exists())
        self.assertEqual(foreign.read_bytes(), foreign_raw)
        with self.db.read() as c:
            latest = retention_read(c)['latest']
        self.assertEqual({p.name for p in (self.db.root / 'objects').iterdir()}, {self.other, foreign_id, latest})
        self.assertFalse(self.state.value['pending_objects'])

    def test_partial_incoming_is_reclaimed_before_resuming_same_month(self):
        self.clean()
        raw = self.responses[treasury_url('202611')]
        identity = hashlib.sha256(raw).hexdigest()
        partial = self.db.root / 'incoming' / ('.object-' + identity + '-synthetic-partial')
        foreign = self.db.root / 'incoming' / '.object-foreign-unfinished'
        foreign.write_bytes(b'not our temporary file')
        put = Originals.put
        def interrupt(originals, data, *args, **kwargs):
            if data == raw:
                partial.write_bytes(data[:17])
                raise KeyboardInterrupt('synthetic partial original write')
            return put(originals, data, *args, **kwargs)
        with patch.object(Originals, 'put', interrupt), self.assertRaises(KeyboardInterrupt):
            self.runner().tick()
        self.assertTrue(partial.exists())
        self.state = State(self.db, self.state.root)
        calls = len(self.transport_calls)
        result = self.runner().tick()
        self.assertEqual(result['recovery']['status'], 'published')
        self.assertEqual(len(self.transport_calls), calls)
        self.assertFalse(partial.exists())
        self.assertEqual(foreign.read_bytes(), b'not our temporary file')
        self.assertEqual(self.state.value['pending_objects'], {})
        self.assertNotIn('pending_month', self.state.value)
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-11-02'))

    def test_half_fred_round_is_reported_and_cleaned_when_next_month_coalesces(self):
        self.clean(); self.seed_fred_new_dates(); self.point = datetime.fromisoformat('2026-11-05T08:00:00+08:00')
        self.state.value.update(daily_done='2026-11-05', attempts=[
            {'month': '2026-11', 'job': 'prior', 'url': 'old', 'status': 'failed'} for _ in range(59)])
        self.state.save()
        self.responses[fred_url('DGS10', '2026-10-30', '2026-10-30')] = b'observation_date,DGS10\n2026-10-30,4.91\n'
        self.assertEqual(self.runner().tick()['fred']['status'], 'budget_wait')
        self.assertEqual(len(list(self.state.root.glob('pending-fred-*.raw'))), 1)
        self.point = datetime.fromisoformat('2026-12-05T08:00:00+08:00')
        self.state.value['daily_done'] = '2026-12-05'; self.state.save()
        self.fred_responses()
        self.runner().tick()
        self.assertEqual(list(self.state.root.glob('pending-fred-*.raw')), [])
        old = self.state.value['fred_reports']['2026-11']
        self.assertFalse(old['passed']); self.assertEqual(old['merged_into'], '2026-12')
        self.assertEqual(len(old['evidence']), 1)

    def test_first_inventory_includes_historical_text_samples(self):
        raw = b'<html>synthetic treasury text sample</html>'
        identity = hashlib.sha256(raw).hexdigest()
        (self.base / 'old' / (identity + '.raw')).write_bytes(raw)
        path = self.base / 'old' / 'requests.json'
        ledger = json.loads(path.read_text())
        ledger['attempts'].append({**self.receipt, 'file': identity + '.raw', 'sha256': identity, 'bytes': len(raw),
            'url': 'https://home.treasury.gov/resource-center-data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=199001'})
        path.write_text(json.dumps(ledger))
        inventory = build(self.db, self.base / 'old')
        self.assertIn(identity, [r['sha256'] for r in inventory['files']])
        self.assertEqual(inventory['latest']['object_id'], self.old.sha256)

    def test_backup_failure_blocks_before_write_and_restore_cleans_only_own_temp(self):
        self.clean()
        self.point += timedelta(days=1)
        before = self.store.last_dates()
        with patch('pmi.market_data.treasury_yields.daily_backup._backup_tool') as tool:
            tool.return_value.logical_fingerprints = _backup_tool().logical_fingerprints
            tool.return_value.backup.side_effect = OSError('synthetic disk failure')
            result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'failed')
        self.assertEqual(self.store.last_dates(), before)
        self.assertIn('backup_pending', self.state.value)
        self.assertEqual(list((self.base / 'backup').glob('treasury-daily-restore-*')), [])

    def test_backup_omits_treasury_but_restores_values_and_price_original(self):
        self.clean(); self.runner().tick()
        self.point += timedelta(days=1)
        self.protection.ensure(changing=True)
        record = self.state.value['backups'][-1]
        archived = Database(Path(record['path']))
        self.assertEqual(set(p.name for p in (archived.root / 'objects').iterdir()), {self.other})
        with archived.read() as c:
            self.assertEqual(current(c)[(SERIES[0], '2026-11-02')].value, '4.92')
        self.protection.restore_check(record)
        self.assertEqual(list((self.base / 'backup').glob('treasury-daily-restore-*')), [])

    def test_foreign_change_is_not_claimed_as_own_and_forces_new_backup(self):
        self.clean()
        before = len(self.state.value['backups'])
        with self.db.writer(), self.db.transaction() as c:
            Documents(c).put({'foreign': 'change'})
        self.protection.ensure(changing=False)
        with self.db.writer():
            self.protection.remember_own_change()
        self.assertIsNone(self.state.value['own_fingerprint'])
        self.protection.ensure(changing=True)
        self.assertEqual(len(self.state.value['backups']), before + 1)
        with self.assertRaisesRegex(YieldError, '写租约'):
            self.protection.remember_own_change()

    def test_foreign_write_after_backup_stops_daily_commit(self):
        self.clean()
        original = Protection.ensure
        def interleave(protection, *, changing):
            baseline = original(protection, changing=changing)
            if changing:
                with self.db.writer(), self.db.transaction() as c:
                    Documents(c).put({'interleaved': 'not ours'})
            return baseline
        with patch.object(Protection, 'ensure', interleave):
            result = self.runner().tick()
        self.assertEqual(result['daily']['status'], 'failed')
        self.assertEqual(self.store.last_dates(), dict.fromkeys(SERIES, '2026-10-30'))

    def test_inventory_is_read_only_and_stale_objects_cannot_expand_deletion(self):
        before = fingerprints(self.db)
        inventory = build(self.db, self.base / 'old')
        self.assertEqual(fingerprints(self.db), before)
        self.assertFalse(inventory['executed'])
        original = self.protection.ensure
        extra = source('11/02/2026,1.00,4.92,5.32\n', '202611')
        def interleave(*, changing):
            baseline = original(changing=changing)
            self.ingest(extra, '2026-11-02')
            return baseline
        with patch.object(self.protection, 'ensure', interleave), self.state.lock():
            with self.assertRaisesRegex(YieldError, '工作库改变'):
                apply(self.state, inventory, inventory['sha256'], self.protection)
        self.assertTrue((self.db.root / 'objects' / extra.sha256).exists())
        self.assertTrue((self.db.root / 'objects' / self.old.sha256).exists())
        self.assertTrue((self.base / 'old' / self.receipt['file']).exists())

    def test_shared_original_cannot_be_released(self):
        with self.db.writer(), self.db.transaction() as c:
            meta = {'source': 'another domain', 'object_id': self.old.sha256, 'retrieved_at': STAMP}
            observation(c, 'price-v2', Documents(c).put(meta), meta)
        with self.assertRaisesRegex(YieldError, '共享'):
            rotate(self.db, self.old)
        self.assertTrue((self.db.root / 'objects' / self.old.sha256).exists())

    def test_disabled_cli_and_launchd_generation_do_not_run_or_install(self):
        config = self.base / 'config.json'
        config.write_text(json.dumps({'format': 'treasury-daily-config-v1', 'enabled': False,
            'root': str(self.db.root), 'state': str(self.state.root), 'backup_parent': str(self.base / 'backup'), 'calendar': str(self.calendar)}))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['daily-run', '--config', str(config), '--apply']), 0)
        self.assertEqual(json.loads(out.getvalue())['status'], 'disabled')
        plist = self.base / 'agent.plist'
        self.assertEqual(main(['daily-launchd', '--config', str(config), '--output', str(plist)]), 0)
        value = plistlib.loads(plist.read_bytes())
        self.assertEqual(value['StartInterval'], 60); self.assertTrue(value['RunAtLoad'])
        self.assertEqual(value['ProgramArguments'][-1], '--apply')

    def test_backup_retention_only_lists_candidates(self):
        records = [{'path': str(i), 'day': f'2026-11-{i:02d}', 'week': f'week-{i//7}', 'created_at': f'{i:02d}', 'passed': True}
                   for i in range(1, 22)]
        candidates = rotation_candidates(records)
        self.assertNotIn('21', candidates); self.assertNotIn('1', candidates)
        self.assertIn('2', candidates)
