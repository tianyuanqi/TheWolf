"""全部机构与前十独立；用显式原值和预期核验金融、时间及兼容边界。"""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from etf_flow_fixture import AT, END, stored_sample
from etf_holder_fixture import holder_bundle
from pmi.market_data.etf_flow.evidence import Evidence
from pmi.market_data.etf_flow.holders import calculate_report, report_catalog
from pmi.market_data.etf_flow.institutions import calculate_institution, combine_institution_shares
from pmi.market_data.etf_flow.model import FlowError, digest
from pmi.market_data.etf_flow.repository import Repository
from pmi.market_data.etf_flow.view import build
from pmi.market_data.storage.etf_store import Store


class InstitutionTests(unittest.TestCase):
    def test_feeder_combination_preserves_comparable_total(self):
        before = combine_institution_shares('60', '10', 'separately_excluded')
        after = combine_institution_shares('70', '10', 'already_included')
        self.assertEqual(before, '70')
        self.assertEqual(after, '70')
        value = self.result(self.raw(old=before, current=after))
        self.assertEqual(Decimal(value['change_rate']), 0)
        self.assertEqual(Decimal(value['points']), 0)
        self.assertEqual(combine_institution_shares('1.123456789012345678', '0.000000000000000001',
                                                 'separately_excluded'), '1.123456789012345679')

    def test_feeder_unknown_missing_and_invalid_relationship(self):
        for reported, feeder, relationship in [('60','10','unknown'), (None,'10','separately_excluded'),
                                                ('60',None,'separately_excluded')]:
            self.assertIsNone(combine_institution_shares(reported, feeder, relationship))
        self.assertEqual(combine_institution_shares('60',None,'no_separate_feeder'),'60')
        self.assertEqual(combine_institution_shares('60',None,'already_included'),'60')
        for values in [('60','61','already_included'),('60','0','no_separate_feeder'),
                       ('60','-1','separately_excluded'),('60','10','guess')]:
            with self.subTest(values=values), self.assertRaises(FlowError):
                combine_institution_shares(*values)

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='wolf-institutions-', dir='/private/tmp')
        cls.store = Store(Path(cls.temporary.name)); cls.store.initialize()
        with cls.store.writer():
            cls.config, cls.inputs, cls.evidence, _ = stored_sample(cls.store)
            cls.legacy = holder_bundle(cls.config, cls.evidence, cls.store)
        cls.members = {m.id for m in cls.config.pools[-1].members}

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def raw(self, old='60', current='66', total='100'):
        raw = deepcopy(self.legacy); raw['format'] = 'etf-flow-evidence-v3'
        for i, report in enumerate(raw['holder_reports']):
            report.update(rows=[], completeness='partial', comparable=False, comparability_basis=None,
                          total_shares='100' if i == 0 else total)
            report['institution'] = {'shares': old if i == 0 else current, 'status': 'disclosed',
                'source_id': report['source_id'], 'locator': '合成持有人结构汇总 第2页',
                'comparable': True, 'comparability_basis': '合成同类别/同口径，非真实数据'}
        return raw

    def result(self, raw=None, index=1, on='2026-09-01'):
        ev = Evidence.parse(raw if raw is not None else self.raw(), self.members)
        return calculate_institution(ev.holder_reports[index], ev.holder_reports,
                                     {s.object_id:s for s in ev.sources}, on)

    def test_independent_direction_and_zero(self):
        for current, total, ratio, points, change in [
            ('66','100','0.66','6','0.1'), ('66','120','0.55','-5','0.1'),
            ('54','80','0.675','7.5','-0.1'), ('54','100','0.54','-6','-0.1'),
            ('60','100','0.6','0','0'), ('0','100','0','-60','-1')]:
            with self.subTest(current=current,total=total):
                value = self.result(self.raw(current=current,total=total))
                self.assertEqual([Decimal(value[k]) for k in ('ratio','points','change_rate')], [Decimal(ratio),Decimal(points),Decimal(change)])
                self.assertTrue(all(value[k] is None for k in ('ratio_reason','points_reason','change_reason')))

    def test_denominators_and_zero_base_are_independent(self):
        value = self.result(self.raw(old='0'))
        self.assertEqual(Decimal(value['points']),Decimal(66)); self.assertEqual(value['change_reason'],'zero_comparison_base')
        raw=self.raw(); raw['holder_reports'][1].update(total_shares=None,denominator_basis=None)
        value=self.result(raw)
        self.assertEqual(value['change_rate'],'0.1'); self.assertIsNone(value['ratio'])
        self.assertEqual(value['points_reason'],'denominator_invalid')
        raw=self.raw();raw['holder_reports'][0].update(total_shares=None,denominator_basis=None)
        value=self.result(raw);self.assertEqual(value['ratio'],'0.66');self.assertEqual(value['change_rate'],'0.1')
        self.assertEqual(value['points_reason'],'denominator_invalid')

    def test_missing_unverified_incomparable_and_source_visibility(self):
        for status in ['not_disclosed','unverified']:
            raw=self.raw();raw['holder_reports'][1]['institution'].update(status=status,shares=None)
            value=self.result(raw);self.assertIsNone(value['ratio']);self.assertIsNone(value['change_rate'])
        raw=self.raw();raw['holder_reports'][1]['institution'].update(comparable=False,comparability_basis=None)
        value=self.result(raw);self.assertEqual(value['ratio'],'0.66');self.assertEqual(value['points_reason'],'comparability_unconfirmed')
        raw=self.raw();raw['holder_reports'][1]['previous_report_id']=None
        value=self.result(raw);self.assertEqual(value['ratio'],'0.66');self.assertEqual(value['change_reason'],'previous_report_missing')
        # 独立机构来源后来公开，不得因主报告已公开而提前输出数值或来源定位。
        raw=self.raw();raw['holder_reports'][1]['institution']['source_id']=raw['holder_reports'][2]['source_id']
        value=self.result(raw);self.assertIsNone(value['shares']);self.assertIsNone(value['source_id'])
        self.assertEqual(value['ratio_reason'],'institution_not_public')
        value=self.result(raw,on='2026-10-21');self.assertEqual(value['ratio'],'0.66')
        raw=self.raw();raw['holder_reports'][0]['published_date']=None
        value=self.result(raw);self.assertEqual(value['change_reason'],'previous_report_not_public')
        self.assertIsNone(value['previous_report_id']);self.assertEqual(value['ratio'],'0.66')

    def test_legacy_report_payload_and_hash_unchanged(self):
        old=Evidence.parse(self.legacy,self.members)
        self.assertEqual(old.hash,digest(self.legacy));self.assertEqual(old.raw,self.legacy)
        result=report_catalog(old.holder_reports,{s.object_id:s for s in old.sources},old.holder_reports[0].member_id,'2026-09-01')
        self.assertIsNone(result['reports'][0]['institution']['ratio'])
        self.assertEqual(result['reports'][0]['national_ratio'],'0.28')
        upgraded=deepcopy(self.legacy);upgraded['format']='etf-flow-evidence-v3'
        ev=Evidence.parse(upgraded,self.members)
        for index in range(len(old.holder_reports)):
            sources={s.object_id:s for s in old.sources}
            self.assertEqual(calculate_report(old.holder_reports[index],old.holder_reports,sources,END),
                             calculate_report(ev.holder_reports[index],ev.holder_reports,sources,END))
        invalid=self.raw();invalid['format']='etf-flow-evidence-v2'
        with self.assertRaises(FlowError):Evidence.parse(invalid,self.members)

    def test_invalid_aggregates_and_sources_rejected(self):
        for patch in [{'shares':'101'},{'shares':'-1'},{'status':'unverified'}, {'comparable':True,'comparability_basis':None}, {'source_id':'f'*64}]:
            raw=self.raw();raw['holder_reports'][1]['institution'].update(patch)
            with self.subTest(patch=patch),self.assertRaises(FlowError):Evidence.parse(raw,self.members)

    def test_sqlite_v3_roundtrip_and_public_revision(self):
        evidence=Evidence.parse(self.raw(),self.members);repo=Repository(self.store)
        with self.store.writer():
            snapshot=repo.publish(self.config,evidence,self.inputs,end=END,selection_at=AT,
                                 operation_key=digest('institution-roundtrip'),expected=None)
        loaded=repo.load(snapshot)
        self.assertEqual(loaded.evidence.raw,evidence.raw)
        on='2026-09-01';view=build(repo,snapshot,mode='current',end=on,period=20,group=None,server_day=END)
        summary=view['members'][0]['holder_reports']['reports'][0]
        self.assertEqual(summary['id'],evidence.holder_reports[1].id)
        self.assertEqual(summary['institution']['ratio'],'0.66')
        detail=repo.holder_report(snapshot,evidence.holder_reports[1].member_id,summary['id'],on)
        self.assertNotIn('institution',detail['report'])
        self.assertEqual(detail['report']['completeness'],'partial')

    def test_latest_missing_does_not_fallback_and_v2_append_keeps_old_ids(self):
        with tempfile.TemporaryDirectory(prefix='wolf-institution-append-',dir='/private/tmp') as directory:
            store=Store(Path(directory));store.initialize();repo=Repository(store)
            with store.writer():
                config, inputs, base, _=stored_sample(store)
                legacy=holder_bundle(config,base,store)
                old_evidence=Evidence.parse(legacy,self.members)
                old=repo.publish(config,old_evidence,inputs,end=END,selection_at=AT,operation_key=digest('institution-old'),expected=None)
                raw=deepcopy(legacy);raw['format']='etf-flow-evidence-v3';raw['version']='institution-appended'
                correction=deepcopy(raw['holder_reports'][-1]);correction.update(id=correction['id']+'-institution',version='fixture-4',
                    supersedes=correction['id'],published_date='2026-11-03',institution={
                    'shares':None,'status':'not_disclosed','source_id':correction['source_id'],'locator':'合成汇总缺失定位',
                    'comparable':False,'comparability_basis':None})
                raw['holder_reports'].append(correction)
                new=repo.publish(config,Evidence.parse(raw,self.members),inputs,end=END,selection_at=AT,
                    operation_key=digest('institution-new'),expected=old)
            self.assertEqual(repo.load(old).evidence.raw,old_evidence.raw)
            member=next(iter(self.members))
            self.assertEqual(repo.holder_report(old,member,legacy['holder_reports'][-1]['id'],END)['report'],
                             repo.holder_report(new,member,legacy['holder_reports'][-1]['id'],'2026-10-21')['report'])
            current=build(repo,new,mode='current',period=20,end=END,group=None,server_day=END)['members'][0]['holder_reports']
            self.assertEqual(current['default_report_id'],correction['id'])
            self.assertIsNone(current['reports'][0]['institution']['ratio'])
            earlier=build(repo,new,mode='current',period=20,end='2026-10-21',group=None,server_day=END)['members'][0]['holder_reports']
            self.assertEqual(earlier['default_report_id'],legacy['holder_reports'][-1]['id'])

    def test_independent_institution_source_reachable_without_holder_detail(self):
        with tempfile.TemporaryDirectory(prefix='wolf-institution-source-',dir='/private/tmp') as directory:
            store=Store(Path(directory));store.initialize();repo=Repository(store)
            with store.writer():
                config, inputs, base, _=stored_sample(store)
                raw=holder_bundle(config,base,store,institutions=True)
                latest=raw['holder_reports'][-1];source_id=latest['institution']['source_id']
                next(source for source in raw['sources'] if source['object_id']==source_id)['published_at']='2026-11-01T09:00:00+08:00'
                snapshot=repo.publish(config,Evidence.parse(raw,self.members),inputs,end=END,selection_at=AT,
                    operation_key=digest('independent-institution-source'),expected=None)
            view=build(repo,snapshot,mode='current',period=20,end=END,group=None,server_day=END)
            summary=view['members'][0]['holder_reports']['reports'][0]['institution']
            self.assertEqual(summary['shares'],'660');self.assertEqual(summary['total_shares'],'1000')
            self.assertEqual(summary['denominator_basis'],latest['denominator_basis'])
            self.assertNotEqual(summary['source_id'],summary['denominator_source_id'])
            self.assertTrue({summary['source_id'],summary['denominator_source_id']} <= {s['object_id'] for s in view['sources']})
            for identity in (summary['source_id'],summary['denominator_source_id']):
                self.assertEqual(repo.evidence(snapshot,identity)['object_id'],identity)
            earlier=build(repo,snapshot,mode='current',period=20,end='2026-10-21',group=None,server_day=END)
            hidden=earlier['members'][0]['holder_reports']['reports'][0]['institution']
            self.assertIsNone(hidden['shares']);self.assertIsNone(hidden['source_id'])
            self.assertNotIn(source_id,{s['object_id'] for s in earlier['sources']})

    def test_actual_previous_revision_survives_catalog_replacement_and_future_source(self):
        with tempfile.TemporaryDirectory(prefix='wolf-institution-comparison-',dir='/private/tmp') as directory:
            store=Store(Path(directory));store.initialize();repo=Repository(store)
            with store.writer():
                config, inputs, base, _=stored_sample(store)
                raw=holder_bundle(config,base,store,institutions=True,revised_previous=True)
                old=raw['holder_reports'][0];old_source=old['institution']['source_id']
                next(source for source in raw['sources'] if source['object_id']==old_source)['published_at']='2026-11-02T09:00:00+08:00'
                snapshot=repo.publish(config,Evidence.parse(raw,self.members),inputs,end=END,selection_at=AT,
                    operation_key=digest('actual-previous-version'),expected=None)
            view=build(repo,snapshot,mode='current',period=20,end=END,group=None,server_day=END)
            catalog=view['members'][0]['holder_reports']['reports'];current=catalog[0]['institution']
            self.assertEqual(current['change_rate'],'0.1');self.assertEqual(current['previous']['shares'],'600')
            self.assertEqual(current['previous']['id'],old['id']);self.assertEqual(current['previous']['version'],old['version'])
            self.assertEqual(catalog[1]['institution']['shares'],'700');self.assertNotEqual(catalog[1]['id'],old['id'])
            self.assertIn(old_source,{source['object_id'] for source in view['sources']})
            self.assertEqual(repo.evidence(snapshot,old_source)['object_id'],old_source)
            before=build(repo,snapshot,mode='current',period=20,end='2026-10-30',group=None,server_day=END)
            hidden=before['members'][0]['holder_reports']['reports'][0]['institution']
            self.assertEqual(hidden['ratio'],'0.66');self.assertIsNone(hidden['change_rate'])
            self.assertEqual(hidden['previous']['id'],old['id']);self.assertIsNone(hidden['previous']['shares'])
            self.assertIsNone(hidden['previous']['source_id']);self.assertNotIn(old_source,{source['object_id'] for source in before['sources']})
        missing=self.raw();missing['holder_reports'][1]['previous_report_id']='not-retained-in-fixture'
        self.assertIsNone(self.result(missing)['previous'])
