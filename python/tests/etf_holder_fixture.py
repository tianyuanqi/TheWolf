"""独立假配置生成报告；可用于领域测试与正式服务的隔离页面验证。"""
from copy import deepcopy
from pathlib import Path

from etf_flow_fixture import AT
from pmi.market_data.etf_flow.model import canonical, decode, digest


def holder_bundle(config, evidence, store=None, *, unconfirmed_excluded=False, institutions=False, revised_previous=False):
    """为配置成员生成两可比期及更正版；原件与所有身份均明确为合成。"""
    fixture = decode((Path(__file__).parent / 'fixtures/etf_flow/holders.json').read_bytes())
    raw = deepcopy(evidence.raw)
    raw.update(format='etf-flow-evidence-v2', version='synthetic-holder-evidence-v2', holder_reports=[])
    for member_index, member in enumerate(config.pools[-1].members):
        ids = [member.id + '-' + suffix for suffix in ('old-report', 'new-report', 'corrected-report')]
        for index, (date, published) in enumerate((('2025-12-31', '2026-03-31'), ('2026-06-30', '2026-08-29'), ('2026-06-30', '2026-10-20'))):
            subjects = fixture['subjects'][:10] if index == 0 else fixture['subjects'][:9] + fixture['subjects'][10:]
            shares = list(fixture['old_shares'] if index == 0 else fixture['new_shares'])
            if index == 2:
                shares[0] = '220'
            document = {'synthetic': True, 'member_id': member.id, 'report_id': ids[index], 'subjects': subjects, 'shares': shares}
            institution_shares = str(((600,660),(830,780),(650,660),(550,550))[member_index % 4][int(index > 0)])
            report_total = '1100' if member_index % 4 == 2 and index > 0 else fixture['total_shares']
            if institutions:
                document.update(institution_shares=institution_shares,total_shares=report_total)
            source_id = store.put(canonical(document)) if store else digest(document)
            raw['sources'].append({'object_id': source_id, 'publisher': '虚构报告发布方', 'channel': '隔离合成报告',
                'url': member.basis.url, 'retrieved_at': AT, 'published_at': published + 'T09:00:00+08:00',
                'locator': '合成持有人表', 'original_unit': '份', 'precision': '合成整数原值'})
            rows = [{'subject_id': subject['id'], 'name': subject['name'], 'shares': value,
                'identity_confirmed': True, 'identity_basis': '合成稳定身份定位', 'identity_source_id': source_id,
                'classification': 'included' if position < 2 else 'excluded',
                'classification_basis': '隔离测试分类，非真实国家队名单', 'classification_source_id': source_id}
                for position, (subject, value) in enumerate(zip(subjects, shares))]
            if unconfirmed_excluded:
                rows[-1].update(identity_confirmed=False, identity_basis=None, identity_source_id=None)
            raw['holder_reports'].append({'id': ids[index], 'member_id': member.id, 'label': '合成上期' if index == 0 else '合成本期',
                'report_date': date, 'published_date': published, 'version': 'fixture-' + str(index + 1),
                'total_shares': fixture['total_shares'], 'denominator_basis': '同报告同期总份额（合成）',
                'completeness': 'complete', 'previous_report_id': None if index == 0 else ids[0],
                'comparable': True, 'comparability_basis': '合成同口径，无真实金融含义',
                'supersedes': ids[1] if index == 2 else None, 'source_id': source_id, 'locator': '虚构报告第1页', 'rows': rows})
            if institutions:
                institution_document={'synthetic':True,'kind':'all-institutions','member_id':member.id,
                    'report_id':ids[index],'shares':institution_shares,'report_date':date}
                institution_source=store.put(canonical(institution_document)) if store else digest(institution_document)
                raw['sources'].append({**raw['sources'][-1],'object_id':institution_source,'locator':'合成报告第2页全部机构汇总'})
                raw['holder_reports'][-1].update(total_shares=report_total, institution={
                    'shares':institution_shares,'status':'disclosed','source_id':institution_source,
                    'locator':'合成报告第2页全部机构汇总','comparable':True,
                    'comparability_basis':'合成同口径，独立于前十大'})
        if institutions and revised_previous and member_index == 0:
            # 本期仍关联600份旧上期；700份的上期更正版只能作为独立可选报告，不能倒灌比较。
            previous=deepcopy(next(report for report in raw['holder_reports'] if report['id']==ids[0]))
            previous.update(id=ids[0]+'-revised',supersedes=ids[0],version='fixture-old-revised',published_date='2026-04-15')
            previous['institution']['shares']='700'
            document={'synthetic':True,'report_id':previous['id'],'kind':'revised-report','institution_shares':'700','total_shares':previous['total_shares']}
            report_source=store.put(canonical(document)) if store else digest(document)
            institution_doc={**document,'kind':'revised-institution-summary'}
            institution_source=store.put(canonical(institution_doc)) if store else digest(institution_doc)
            original_source=next(source for source in raw['sources'] if source['object_id']==previous['source_id'])
            for source_id,locator in [(report_source,'上期更正版分母第1页'),(institution_source,'上期更正版机构汇总第2页')]:
                raw['sources'].append({**original_source,'object_id':source_id,'locator':locator,'published_at':'2026-04-15T09:00:00+08:00'})
            previous.update(source_id=report_source,locator='上期更正版分母第1页')
            previous['institution'].update(source_id=institution_source,locator='上期更正版机构汇总第2页')
            raw['holder_reports'].append(previous)
    if institutions:
        raw['format'] = 'etf-flow-evidence-v3'
    return raw
