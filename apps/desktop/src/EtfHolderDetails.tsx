import { useEffect, useState } from 'react';
import { EtfFlowClient, etfReason, type EtfHolderReport, type EtfHolderSummary, type EtfView } from './etfFlowClient';
import { EtfDialog, EtfEvidenceDialog } from './EtfFlowDetails';
import { etfDate, etfNumber, etfPercent, etfSignedNumber, etfTime, etfTone, etfRingPercent, etfViewSigned, etfViewTone } from './etfFlowDisplay';

type Member = EtfView['members'][number];
type Change = EtfHolderReport['report']['change'];

/** 圆环仅绘制后端比例；灰色不是对其他主体身份的结论。 */
export function EtfHoldingRing({ report }: { report?: EtfHolderSummary }) {
  const institution = report?.institution;
  const ratio = institution?.ratio;
  const percent = ratio == null ? 0 : Number(ratio) * 100;
  return <span className="etf-holding-content"><span className="etf-holding-ring etf-ring-disc" role="img" aria-label={`机构持仓占比 ${etfRingPercent(ratio)}${report ? '，' + report.label : '，暂无披露'}`} title={ratio == null ? etfReason(institution?.ratio_reason ?? 'institution_not_disclosed') : institution?.locator ?? undefined}>
    <svg className="etf-ring" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="27" className="etf-ring-track" />
      <circle cx="32" cy="32" r="27" pathLength="100" strokeDasharray={`${percent} 100`} className="etf-ring-value" /></svg>
    <strong className="etf-ring-label numeric">{etfRingPercent(ratio)}</strong>
  </span><span className="etf-holding-delta" title={institution?.points == null ? etfReason(institution?.points_reason ?? 'institution_not_disclosed') : undefined}>
    <span>较上期</span><strong className={`numeric ${etfViewTone(institution?.points)}`}>{etfViewSigned(institution?.points)}</strong><span>{institution?.points == null ? '无法比较' : '个百分点'}</span>
  </span></span>;
}

function shares(value: string | null): string {
  if (value === null) return '—';
  const divisor = Number(value) >= 1e8 ? 1e8 : Number(value) >= 1e4 ? 1e4 : 1;
  return etfNumber(value, divisor) + (divisor === 1e8 ? '亿' : divisor === 1e4 ? '万' : '');
}

function HoldingChange({ value, total = false }: { value: Change; total?: boolean }) {
  if (value.state === 'unavailable') return <span title={etfReason(value.reason)}>无法比较</span>;
  if (value.state === 'new') return <span className="m-flat" title="新进入前十大，不代表首次买入">新进</span>;
  if (value.state === 'unchanged') return <span className="m-flat">不变</span>;
  return <span className={etfTone(value.value)}>{!total && (Number(value.value) > 0 ? '增持 ' : '减持 ')}{etfSignedNumber(value.value, .01)}%</span>;
}

/** 按当前固定成员/日期/报告修订读取明细；切换取消旧请求，错误不显示旧报告。 */
export function EtfHolderDialog({ client, view, member, reportId, select, close }: {
  client: EtfFlowClient; view: EtfView; member: Member; reportId: string;
  select: (id: string) => void; close: () => void;
}) {
  const [loaded, setLoaded] = useState<{key:string; value?:EtfHolderReport; error?:string}>();
  const [retry, setRetry] = useState(0);
  const [sourceId, setSourceId] = useState<string>();
  const key = JSON.stringify([client.instance, client.expected.config_id, view.snapshot_id, member.id, view.end, reportId, retry]);
  useEffect(() => {
    const abort = new AbortController(); setLoaded({key}); setSourceId(undefined);
    void client.holderReport(view, member.id, reportId, abort.signal).then(value=>{
      if(!abort.signal.aborted)setLoaded({key,value});
    }).catch(error=>{if(!abort.signal.aborted)setLoaded({key,error:error instanceof Error?error.message:'报告读取失败'});});
    return ()=>abort.abort();
  }, [client, view, member.id, reportId, key]);
  const result = loaded?.key===key ? loaded : undefined;
  const report = result?.value?.report;
  const selected = member.holder_reports.reports.find(item=>item.id===reportId);
  return <EtfDialog title="股东持股明细" module="fund-flows.15" close={close} eyebrow="持有人披露" subtitle={`${member.name} · ${member.code} · 十大持有人`}>
    <div className="etf-holder-toolbar"><label className="etf-field">报告期<select aria-label="持有人报告期" value={reportId} onChange={event=>select(event.target.value)}>
      {member.holder_reports.reports.map(item=><option key={item.id} value={item.id}>{item.label} · {item.report_date}</option>)}</select></label>
      <span className="etf-muted">披露日 {etfDate(selected?.published_date)}</span></div>
    {result?.error ? <p role="alert">{result.error} <button onClick={()=>setRetry(value=>value+1)}>重新读取报告</button></p>
      : !report ? <p role="status">正在读取所选报告…</p> : <>
      <div className="etf-holder-summary etf-holders-summary" aria-live="polite"><div><span>十大持有人合计</span><strong className="numeric" title={report.top_ten_shares??undefined}>{shares(report.top_ten_shares)}<small>份</small></strong></div>
        <div><span>合计持仓占比</span><strong className="numeric">{report.top_ten_ratio == null ? '—' : <>{etfNumber(report.top_ten_ratio, .01)}<small>%</small></>}</strong></div>
        <div><span>持有份额环比</span><strong className="numeric etf-holders-change"><HoldingChange value={report.change} total/></strong></div></div>
      <div className="etf-table-scroll" role="region" aria-label="股东持股明细表，窄窗可横向滚动" tabIndex={0}><table className="etf-holder-table etf-holders-table"><thead><tr>
        <th scope="col">股东名称</th><th scope="col">持仓份额（份）</th><th scope="col">占比</th><th scope="col">环比增减</th></tr></thead>
        <tbody>{report.rows.map(row=><tr key={row.subject_id}><th scope="row"><span className="etf-holder-name">{row.name}</span>
          {row.classification==='included' && <span className="etf-national-tag">国家队</span>}</th>
          <td className="numeric" title={`${row.shares} 份`}>{shares(row.shares)}</td><td className="numeric">{etfPercent(row.ratio)}</td><td className="numeric"><HoldingChange value={row.change}/></td></tr>)}</tbody></table></div>
      <div className="etf-holders-footnote"><p>{report.previous_report_date ? `比较期：${member.holder_reports.reports.find(item => item.report_date === report.previous_report_date)?.label ?? report.previous_report_date}（${report.previous_report_date}）；环比按持有份额计算。` : '缺少上一可比披露期，环比无法比较。'}</p>
        <p>“新进”仅指新进入前十大；合计环比可能包含名单变化。</p></div>
      <details className="etf-holder-sources etf-holders-source"><summary>来源与统计说明</summary>
        {report.national_reason && <p>国家队持仓占比：{etfReason(report.national_reason)}</p>}
        {report.comparison_reason && <p>{etfReason(report.comparison_reason)}</p>}<p>{report.comparison_note}</p>
        <p>报告期末 {report.report_date} · 披露日 {report.published_date} · 版本 {report.version} · {report.locator}</p>
        <p>分母：{report.denominator_basis ?? '资料缺失'} · {report.total_shares ?? '未知'} 份。</p>
        <p>可比性依据：{report.comparability_basis ?? '待确认'}</p><p>{report.classification_note}</p>
        <p>灰色圆环为未计入该合计的份额，不直接等同非国家队持仓。未进入前十名不代表持仓为零。</p>
        <p>资料确认 {etfTime(result!.value!.confirmed_at)}（北京时间）：{result!.value!.confirmation}</p>
        {report.rows.map(row=><article className="etf-record" key={row.subject_id}><strong>{row.name}</strong>
          <p>原始份额 {row.shares} 份 · 主体ID {row.subject_id}</p><p>身份依据：{row.identity_basis ?? '未确认'}</p>
          <p>归类依据：{row.classification_basis ?? '未确认'}</p></article>)}
        {report.sources.map(source=><p key={source.object_id}>{source.publisher} · {source.locator}
          <button className="outline-button" onClick={()=>setSourceId(source.object_id)}>核对报告证据</button></p>)}
      </details>
    </>}
    {sourceId && <EtfEvidenceDialog key={sourceId} client={client} view={view} sourceId={sourceId} close={()=>setSourceId(undefined)}/>}
  </EtfDialog>;
}
