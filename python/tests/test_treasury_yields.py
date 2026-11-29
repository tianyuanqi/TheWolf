"""只用隔离合成原表，核金融边界、版本、失败原子性与请求额度。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import urllib.error
import io
from contextlib import redirect_stderr, redirect_stdout

from pmi.market_data.storage import Database, StorageError
from pmi.market_data.storage.integrity import Integrity
from pmi.market_data.storage.validation import check_all
from pmi.market_data.treasury_yields.model import SERIES, SourceFile, YieldError, months_since
from pmi.market_data.treasury_yields.parsing import treasury, fred_api
from pmi.market_data.treasury_yields.store import TreasuryStore, current
from pmi.market_data.treasury_yields.download import Downloads,treasury_url
from pmi.market_data.treasury_yields.audit import reconcile, webpage,gaps
from pmi.market_data.treasury_yields.cli import main

STAMP = '2026-11-15T00:00:00+00:00'
URL = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=2026'


def source(rows: str, period='2026') -> SourceFile:
    if '-' in period:
        url='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/par-yield-curve-rates-'+period+'.csv'
        return SourceFile(('Date,2 Yr,10 Yr,30 Yr\n' + rows).encode(),url,STAMP,STAMP,period,'csv')
    from datetime import datetime
    entries=[]
    for line in rows.strip().splitlines():
        d,two,ten,thirty=line.split(',');d=datetime.strptime(d,'%m/%d/%Y').date().isoformat()
        entries.append('<entry><content><properties><NEW_DATE>'+d+'T00:00:00</NEW_DATE><BC_2YEAR>'+two+'</BC_2YEAR><BC_10YEAR>'+ten+'</BC_10YEAR><BC_30YEAR>'+thirty+'</BC_30YEAR></properties></content></entry>')
    raw=('<feed xmlns="http://www.w3.org/2005/Atom">'+''.join(entries)+'</feed>').encode()
    return SourceFile(raw,treasury_url(period),STAMP,STAMP,period,'xml')


class TreasuryTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix='wolf-treasury-', dir='/private/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = Database(self.root); self.db.initialize()
        self.store = TreasuryStore(self.db)

    def ingest(self, data, **options):
        preview = self.store.preview([data], '1990-01-02', '2026-11-13', **options)
        return self.store.ingest([data], '1990-01-02', '2026-11-13', expected=preview['base_publication'], **options)

    def counts(self):
        with self.db.read() as c:
            return {table: c.execute('SELECT count(*) FROM '+table).fetchone()[0]
                    for table in ('daily_metric','publication','instrument','original_object','price_row','source_price_value')}

    def test_scope_units_idempotence_provenance_and_full_replay(self):
        data = source('11/10/2026,9.99,4.98,5.35\n11/12/2026,8.88,5.10,5.43\n')
        first = self.ingest(data); before = self.counts()
        self.assertEqual(first['new_records'], 4)
        self.assertEqual(self.ingest(data)['status'], 'no_new_data')
        self.assertEqual(self.counts(), before)
        self.assertEqual(before['instrument'], 2); self.assertEqual(before['daily_metric'], 4)
        self.assertEqual(before['price_row'], 0); self.assertEqual(before['source_price_value'], 0)
        with self.db.read() as c:
            self.assertEqual(current(c)[(SERIES[0], '2026-11-10')].value, '4.98')
            self.assertEqual(c.execute('SELECT count(*) FROM row_provenance').fetchone()[0],4)
            self.assertEqual(c.execute('SELECT retrieved_at FROM source_observation').fetchone()[0], STAMP)
            self.assertEqual(c.execute("SELECT count(*) FROM daily_metric WHERE unit='percent_per_annum'").fetchone()[0],4)
        self.assertEqual(Integrity(self.db).run('full', semantic_check=lambda c: check_all(self.db,c))['state'],'passed')

    def test_discontinued_boundary_and_closed_placeholder(self):
        data=source('02/08/2006,1.00,4.56,N/A\n02/09/2006,1.00,4.54,4.51\n10/11/2010,N/A,N/A,N/A\n','1990-2023')
        self.ingest(data)
        with self.db.read() as c:
            rows=current(c)
            self.assertEqual(rows[(SERIES[1],'2006-02-08')].reason,'series_discontinued')
            self.assertIsNone(rows[(SERIES[1],'2006-02-08')].value)
            self.assertEqual(rows[(SERIES[1],'2006-02-09')].value,'4.51')
            self.assertNotIn((SERIES[0],'2010-10-11'),rows)
        with self.assertRaisesRegex(YieldError,'停发'):
            treasury(source('02/08/2006,1.00,4.56,4.50\n','2006'))
        before=self.counts()
        with self.assertRaisesRegex(YieldError,'2026-11-11两期限均缺值'):
            self.ingest(source('11/11/2026,N/A,N/A,N/A\n'))
        self.assertEqual(self.counts(),before)

    def test_incremental_reports_old_change_but_only_adds_new_dates(self):
        self.ingest(source('11/10/2026,1.00,4.98,5.35\n'))
        newer=source('11/10/2026,1.00,5.00,5.35\n11/12/2026,1.00,5.10,5.43\n')
        result=self.ingest(newer,mode='incremental')
        self.assertEqual(result['new_records'],2); self.assertEqual(len(result['differences']),1)
        self.assertEqual(result['differences'][0]['new_value'],'5.00')
        with self.db.read() as c:
            self.assertEqual(current(c)[(SERIES[0],'2026-11-10')].value,'4.98')
        counts=self.counts()
        self.assertEqual(self.ingest(newer,mode='incremental')['new_records'],0)
        self.assertEqual(self.counts(),counts)

    def test_explicit_simulated_revision_keeps_old_version(self):
        first=self.ingest(source('11/10/2026,1.00,4.98,5.35\n'))
        changed=source('11/10/2026,1.00,5.00,5.35\n')
        decision={'series':SERIES[0],'date':'2026-11-10','old_value':'4.98','old_reason':None,'new_value':'5.00','new_reason':None}
        with self.assertRaisesRegex(YieldError,'决定'):
            self.ingest(changed)
        result=self.ingest(changed,mode='revision',decisions=[decision])
        self.assertEqual(result['new_records'],1)
        with self.db.read() as c:
            self.assertEqual(current(c)[(SERIES[0],'2026-11-10')].value,'5.00')
            self.assertEqual(current(c,first['publication'])[(SERIES[0],'2026-11-10')].value,'4.98')
            self.assertEqual(c.execute('SELECT count(*) FROM daily_metric').fetchone()[0],3)
            check_all(self.db,c)

    def test_malformed_later_row_and_commit_failure_leave_no_partial_facts(self):
        before=self.counts()
        with self.assertRaises(YieldError):
            self.ingest(source('11/10/2026,1.00,4.98,5.35\n11/12/2026,1.00,garbled,5.43\n'))
        self.assertEqual(self.counts(),before)
        with patch('pmi.market_data.treasury_yields.store.Publications.select',side_effect=OSError('simulated failure')):
            with self.assertRaises(OSError):
                self.ingest(source('11/10/2026,1.00,4.98,5.35\n'))
        self.assertEqual(self.counts(),before)

    def test_cross_month_empty_current_month_and_missing_old_row(self):
        self.assertEqual(months_since(dict.fromkeys(SERIES,'2026-10-30'),'2026-11-01'),['202610','202611'])
        self.assertEqual(months_since(dict.fromkeys(SERIES,'2025-12-31'),'2026-01-01'),['202512','202601'])
        self.ingest(source('10/29/2026,1.00,4.90,5.30\n10/30/2026,1.00,4.91,5.31\n','202610'))
        empty=SourceFile(b'<feed xmlns="http://www.w3.org/2005/Atom"/>',treasury_url('202611'),STAMP,STAMP,'202611','xml')
        previous=source('10/30/2026,1.00,4.91,5.31\n','202610')
        preview=self.store.preview([previous,empty],'1990-01-02','2026-11-01',mode='incremental')
        self.assertEqual(preview['new_records'],0)
        self.assertEqual([x['kind'] for x in preview['differences']],['source_row_absent','source_row_absent'])

    def test_independent_web_parser_and_fred_discrepancy(self):
        raw=b'<table><tr><th>Date</th><th>2 Yr</th><th>10 Yr</th><th>30 Yr</th></tr><tr><td>11/10/2026</td><td>9.99</td><td>4.98</td><td>5.35</td></tr></table>'
        self.assertEqual(webpage(raw),{'2026-11-10':('4.98','5.35')})
        report=reconcile({'2026-11-10':('4.98','5.35')},{'2026-11-10':'4.99'},{'2026-11-10':'5.35'},'2026-11-10')
        self.assertFalse(report['passed']); self.assertEqual(report['differences'][0]['treasury'],'4.98')
        payload={'count':1,'offset':0,'units':'lin','observation_start':'2026-11-10','observation_end':'2026-11-10','observations':[{'date':'2026-11-10','value':'4.98'}]}
        self.assertEqual(fred_api(json.dumps(payload).encode(),'DGS10','2026-11-10','2026-11-10'),{'2026-11-10':'4.98'})
        payload['count']=2
        with self.assertRaises(YieldError):fred_api(json.dumps(payload).encode(),'DGS10','2026-11-10','2026-11-10')

    def test_webpage_uses_nominal_column_not_other_thirty_year_series(self):
        raw=b'''<table><tr><th>Date</th><th>30 YR</th><th>10 Yr</th><th>30 Yr</th></tr>
        <tr><td headers="view-field-tdr-date-table-column">01/02/1990</td>
        <td headers="view-field-tc-30year-table-column">N/A</td>
        <td headers="view-field-bc-10year-table-column">7.94</td>
        <td headers="view-field-bc-30year-table-column">8.00</td></tr></table>'''
        self.assertEqual(webpage(raw),{'1990-01-02':('7.94','8.00')})

    def test_rejects_real_yield_or_mismatched_period_source(self):
        good=source('11/10/2026,1.00,4.98,5.35\n')
        for url in (good.url.replace('daily_treasury_yield_curve','daily_treasury_real_yield_curve'),treasury_url('2025')):
            with self.assertRaisesRegex(YieldError,'名义'):
                SourceFile(good.raw,url,STAMP,STAMP,'2026','xml')

    def test_fred_each_series_uses_its_own_overlap_and_closed_conflict(self):
        values={'2026-11-12':('5.10','5.43'),'2026-11-13':('5.15','5.47')}
        r=reconcile(values,{'2026-11-12':'5.10','2026-11-13':'5.99'},{'2026-11-12':'5.43'},'2026-11-13')
        self.assertFalse(r['passed']);self.assertEqual(r['differences'][0]['date'],'2026-11-13')
        r=gaps({'2026-11-11':('5.10','5.43')},'2026-11-11','2026-11-11',{'2026-11-11':{'status':'closed','source':'synthetic-calendar'}})
        self.assertEqual(len(r['published_on_closed_date']),1)

    def test_fred_suspension_estimates_are_counted_without_filling_treasury(self):
        values={'2002-02-19':('4.90',None),'2006-02-08':('4.56',None)}
        before=dict(values)
        fred10={'2002-02-18':None,'2002-02-19':'4.90','2006-02-08':'4.56'}
        fred30={'2002-02-18':None,'2002-02-19':'5.54','2006-02-08':'4.67'}
        report=reconcile(values,fred10,fred30,'2006-02-08')
        self.assertTrue(report['passed']);self.assertEqual(report['differences'],[])
        self.assertEqual(report['difference_count'],0)
        self.assertEqual(report['expected_difference_count'],2)
        self.assertEqual([x['date'] for x in report['expected_differences']],['2002-02-19','2006-02-08'])
        self.assertEqual(report['expected_differences'][0]['reason'],'停发期：财政部空、FRED 有估算值')
        self.assertEqual(values,before)
        self.assertTrue(all(x['treasury'] is None for x in report['expected_differences']))
        self.assertEqual(fred30['2002-02-19'],'5.54')

    def test_fred_exception_does_not_hide_wrong_series_dates_or_absent_day(self):
        cases=[
            ('ten_year',{'2002-02-19':('4.90',None)},{'2002-02-19':'4.91'},{'2002-02-19':None}),
            ('before_stop',{'2002-02-15':('4.91','5.37')},{'2002-02-15':'4.91'},{'2002-02-15':'5.38'}),
            ('after_stop',{'2006-02-09':('4.54','4.51')},{'2006-02-09':'4.54'},{'2006-02-09':'4.52'}),
            ('source_missing_after_stop',{'2006-02-09':('4.54',None)},{'2006-02-09':'4.54'},{'2006-02-09':'4.51'}),
            ('absent_treasury_day',{}, {'2002-02-18':None},{'2002-02-18':'5.54'}),
            ('treasury_has_value',{'2002-02-19':('4.90','5.53')},{'2002-02-19':'4.90'},{'2002-02-19':'5.54'}),
        ]
        for name,values,fred10,fred30 in cases:
            with self.subTest(name=name):
                report=reconcile(values,fred10,fred30,'2006-02-09')
                self.assertFalse(report['passed']);self.assertEqual(report['expected_difference_count'],0)
                self.assertEqual(report['difference_count'],1)

    def test_fred_reports_expected_and_unexpected_differences_together(self):
        values={'2002-02-19':('4.90',None),'2006-02-09':('4.54','4.51')}
        report=reconcile(values,{'2002-02-19':'4.90','2006-02-09':'4.54'},
                         {'2002-02-19':'5.54','2006-02-09':'4.52'},'2006-02-09')
        self.assertFalse(report['passed']);self.assertEqual(report['expected_difference_count'],1)
        self.assertEqual(report['difference_count'],1)
        self.assertEqual(report['differences'][0]['date'],'2006-02-09')

    def cli_paths(self):
        temporary=TemporaryDirectory(prefix='wolf-treasury-cli-',dir='/private/tmp');self.addCleanup(temporary.cleanup)
        parent=Path(temporary.name);downloads=parent/'downloads';downloads.mkdir(mode=0o700)
        (downloads/'requests.json').write_text(json.dumps({'limit':100,'prior_document_queries':0,'attempts':[]}))
        return parent,downloads

    def receipt(self,root,data,name):
        (root/name).write_bytes(data.raw)
        return {'url':data.url,'file':name,'bytes':len(data.raw),'sha256':data.sha256,'started_at':STAMP,'retrieved_at':STAMP,'state':'complete'}

    def test_cli_cross_month_no_data_downloads_both_and_does_not_write(self):
        old=source('10/30/2026,1.00,4.91,5.31\n','202610');self.ingest(old)
        parent,downloads=self.cli_paths();empty=source('','202611')
        records={old.url:self.receipt(downloads,old,'oct.raw'),empty.url:self.receipt(downloads,empty,'nov.raw')}
        output=parent/'report.json';before=self.counts()
        with patch('pmi.market_data.treasury_yields.cli.Downloads.fetch',side_effect=lambda u,*a,**kw:records[u]) as fetch,redirect_stdout(io.StringIO()):
            code=main(['update','--downloads',str(downloads),'--root',str(self.root),'--end','2026-11-01','--output',str(output),'--apply','--backup-parent',str(parent)])
        self.assertEqual(code,0);self.assertEqual(fetch.call_count,2)
        self.assertEqual(json.loads(output.read_text())['status'],'no_new_data');self.assertEqual(self.counts(),before)
        self.assertFalse(list(parent.glob('treasury-backup-*')))

    def test_cli_unwritable_report_rejected_before_download_or_write(self):
        self.ingest(source('11/10/2026,1.00,4.98,5.35\n'));parent,downloads=self.cli_paths();before=self.counts()
        with patch('pmi.market_data.treasury_yields.cli.Downloads.fetch') as fetch,patch('pmi.market_data.treasury_yields.cli.protected_ingest') as write,redirect_stderr(io.StringIO()):
            code=main(['update','--downloads',str(downloads),'--root',str(self.root),'--end','2026-11-13','--output',str(parent/'missing'/'report.json'),'--apply','--backup-parent',str(parent)])
        self.assertEqual(code,1);fetch.assert_not_called();write.assert_not_called();self.assertEqual(self.counts(),before)

    def test_cli_postcommit_report_failure_explains_committed_state(self):
        self.ingest(source('11/10/2026,1.00,4.98,5.35\n'));parent,downloads=self.cli_paths()
        newer=source('11/10/2026,1.00,4.98,5.35\n11/12/2026,1.00,5.10,5.43\n','202611')
        record=self.receipt(downloads,newer,'nov.raw');messages=io.StringIO()
        def write(store,material,start,end,mode,parent,preview,decisions):
            result=store.ingest(material,start,end,mode=mode,expected=preview['base_publication'])
            return {**result,'backup':str(parent/'synthetic-backup'),'restore_check':str(parent/'synthetic-restored')}
        with patch('pmi.market_data.treasury_yields.cli.Downloads.fetch',return_value=record),patch('pmi.market_data.treasury_yields.cli.protected_ingest',side_effect=write),patch('pmi.market_data.treasury_yields.cli.save',side_effect=OSError('disk failure')),redirect_stderr(messages):
            code=main(['update','--downloads',str(downloads),'--root',str(self.root),'--end','2026-11-13','--output',str(parent/'report.json'),'--apply','--backup-parent',str(parent)])
        self.assertEqual(code,1);self.assertIn('事实已整批提交',messages.getvalue());self.assertEqual(self.counts()['daily_metric'],4)
        self.assertIn(str(parent/'synthetic-backup'),messages.getvalue());self.assertIn(str(parent/'synthetic-restored'),messages.getvalue())
        with self.db.read() as c:
            self.assertIn(c.execute("SELECT publication_id FROM current_publication WHERE domain_id='treasury-yields'").fetchone()[0],messages.getvalue())


class DownloadTests(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(prefix='wolf-treasury-download-',dir='/private/tmp');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        (self.root/'requests.json').write_text(json.dumps({'limit':100,'prior_document_queries':0,'attempts':[]}))
        self.downloads=Downloads(self.root)

    def test_success_is_reused_and_corruption_fails_without_network(self):
        with patch('pmi.market_data.treasury_yields.download.request',return_value=(b'raw','text/plain')) as transport:
            first=self.downloads.fetch(URL,'test')
            self.assertEqual(self.downloads.fetch(URL,'test'),first); self.assertEqual(transport.call_count,1)
        (self.root/first['file']).write_bytes(b'corrupt')
        with patch('pmi.market_data.treasury_yields.download.request') as transport:
            with self.assertRaises(YieldError):self.downloads.fetch(URL,'test')
            transport.assert_not_called()

    def test_timeout_stops_after_two_and_resuming_does_not_retry_or_leak(self):
        secret='synthetic-private-key-not-for-logs'
        with patch('pmi.market_data.treasury_yields.download.request',side_effect=urllib.error.URLError(secret)) as transport, patch('pmi.market_data.treasury_yields.download.time.sleep'):
            with self.assertRaises(YieldError):self.downloads.fetch(URL,'test')
            with self.assertRaises(YieldError):self.downloads.fetch(URL,'test')
            self.assertEqual(transport.call_count,2)
        self.assertNotIn(secret,(self.root/'requests.json').read_text())
        self.assertEqual(len(self.downloads.read()['attempts']),2)

    def test_global_budget_counts_failed_attempt_and_prevents_retry(self):
        (self.root/'requests.json').write_text(json.dumps({'limit':100,'prior_document_queries':99,'attempts':[]}))
        with patch('pmi.market_data.treasury_yields.download.request',side_effect=TimeoutError()) as transport, patch('pmi.market_data.treasury_yields.download.time.sleep'):
            with self.assertRaisesRegex(YieldError,'100次'):self.downloads.fetch(URL,'test')
            self.assertEqual(transport.call_count,1)
