"""自然日启用使用真实确认/准入时点；隔离合成数据，不联网。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import tempfile,unittest
from etf_flow_fixture import AT,END,sample,stored_sample
from pmi.market_data.etf_flow.model import Configuration,Input,digest
from pmi.market_data.etf_flow.calculation import Calculator
from pmi.market_data.etf_flow.evidence import Evidence
from pmi.market_data.etf_flow.repository import Repository
from pmi.market_data.storage.etf_store import Store

SUNDAY='2026-11-08T10:12:13+08:00'

def add_member(config,inputs,adjustments):
    raw=deepcopy(config.raw);pool=deepcopy(raw['pool_versions'][-1]);old=pool['members'][0]
    member=dict(old,id=old['id']+'-natural-day',code=old['code']+'X',enabled_date='2026-11-08')
    pool.update(version='test-natural-day',effective_date='2026-11-08',confirmed_at=SUNDAY,
                confirmation='隔离自然日测试',change='周日核验后启用',members=[*pool['members'],member])
    raw['pool_versions'].append(pool)
    extra=[]
    for row in inputs:
        if row.member_id==old['id']:
            value=deepcopy(row.raw);value['member_id']=member['id'];extra.append(Input.parse(value))
    return Configuration.parse(raw),(*inputs,*extra),(*adjustments,replace(adjustments[0],member_id=member['id'])),member['id']

class NaturalDayTests(unittest.TestCase):
    def test_sunday_publish_preserves_old_snapshot_and_records_actual_admission(self):
        with tempfile.TemporaryDirectory(prefix='wolf-natural-day-',dir='/private/tmp') as directory:
            store=Store(Path(directory));store.initialize();repo=Repository(store)
            with store.writer():
                config,inputs,evidence,_=stored_sample(store)
                before=repo.publish(config,evidence,inputs,end=END,selection_at=AT,operation_key=digest('before'),expected=None)
                new,rows,adjustments,member=add_member(config,inputs,evidence.adjustments)
                eraw=deepcopy(evidence.raw)
                eraw.update(version='test-natural-day-evidence',confirmed_at=SUNDAY)
                adjusted=deepcopy(eraw['adjustments'][0]);adjusted['member_id']=member;eraw['adjustments'].append(adjusted)
                ev=Evidence.parse(eraw,{m.id for m in new.pools[-1].members})
                after=repo.publish(new,ev,rows,end=END,selection_at=SUNDAY,operation_key=digest('sunday'),expected=before)
            old=repo.load(before,verify=True);current=repo.load(after,verify=True)
            self.assertEqual(len(old.calculator.pool.members),1)
            self.assertEqual(current.calculator.evaluate(END)['valid_count'],2)
            self.assertEqual(current.manifest['end'],END)
            self.assertIn(old.admissions[0],current.admissions)
            admission=next(a for a in current.admissions if a.member_id==member)
            self.assertEqual(admission.first_qualified_at,SUNDAY);self.assertEqual(admission.checked_at,SUNDAY)
            self.assertEqual(len(new.selected('2026-11-08T10:12:12+08:00')[0].members),1)
            self.assertEqual(new.pools[-1].members[-1].enabled_date,'2026-11-08')

    def test_natural_day_does_not_relax_321_day_gate(self):
        config,inputs,adjustments,_=sample()
        new,rows,adj,member=add_member(config,inputs,adjustments)
        first=next(r for r in rows if r.member_id==member)
        rows=tuple(r for r in rows if r is not first)
        calc=Calculator(new,rows,adj,(),selection_at=SUNDAY,end=END)
        qualified=Calculator(new,rows,adj,calc.qualify(),selection_at=SUNDAY,end=END)
        result=qualified.evaluate(END)
        self.assertEqual(result['active_count'],2);self.assertEqual(result['ready_count'],1)
        self.assertEqual(result['valid_count'],1)
        self.assertIn({'member_id':member,'reason':'history_insufficient'},result['exclusions'])

if __name__=='__main__':unittest.main()
