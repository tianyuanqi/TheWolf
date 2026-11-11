import { useEffect, useState } from 'react';
import { EtfFlowClient, etfReason, type EtfHolderReport, type EtfHolderSummary, type EtfView } from './etfFlowClient';
import { EtfDialog, EtfEvidenceDialog } from './EtfFlowDetails';
import { etfNumber, etfPercent, etfSignedNumber, etfTime, etfTone } from './etfFlowDisplay';

type Member = EtfView['members'][number];
type Change = EtfHolderReport['report']['change'];

/** 圆环仅绘制后端比例；灰色不是对其他主体身份的结论。 */
export function EtfHoldingRing({ report }: { report?: EtfHolderSummary }) {
  const ratio = report?.national_ratio;
  if (ratio == null) return <span className="etf-ring-missing">—<small>{etfReason(report?.national_reason ?? 'no_public_report')}</small></span>;
  const percent = Number(ratio) * 100;
  return <span className="etf-ring-wrap" title={`报告期 ${report!.report_date} · 公开 ${report!.published_date}；仅报告前十名中已确认主体`}>
    <span className="etf-ring-disc"><svg className="etf-ring" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="27" className="etf-ring-track" />
      <circle cx="32" cy="32" r="27" pathLength="100" strokeDasharray={`${percent} ${100-percent}`} className="etf-ring-value" /></svg>
      <span className="etf-ring-label">{etfPercent(ratio)}</span></span><small>{report!.report_date}</small>
  </span>;
}

function shares(value: string | null): string {
  if (value === null) return '—';
  const divisor = Number(value) >= 1e8 ? 1e8 : Number(value) >= 1e4 ? 1e4 : 1;
  return etfNumber(value, divisor) + (divisor === 1e8 ? '亿' : divisor === 1e4 ? '万' : '');
}

function HoldingChange({ value }: { value: Change }) {
  if (value.state === 'unavailable') return <span title={etfReason(value.reason)}>无法比较</span>;
  if (value.state === 'new') return <span className="m-up" title="仅指新进入前十名，不证明首次建仓">新进</span>;
  if (value.state === 'unchanged') return <span className="m-flat">不变</span>;
  return <span className={etfTone(value.value)}>{etfSignedNumber(value.value, .01)}%</span>;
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
  return <EtfDialog title="股东持股明细" module="fund-flows.15" close={close}>
    <p>{member.name} · {member.code} · 十大持有人</p>
    <div className="etf-holder-toolbar"><label>报告期<select aria-label="持有人报告期" value={reportId} onChange={event=>select(event.target.value)}>
      {member.holder_reports.reports.map(item=><option key={item.id} value={item.id}>{item.label} · {item.report_date}</option>)}</select></label>
      <span>披露日 {selected?.published_date ?? '未知'}</span></div>
    {result?.error ? <p role="alert">{result.error} <button onClick={()=>setRetry(value=>value+1)}>重新读取报告</button></p>
      : !report ? <p role="status">正在读取所选报告…</p> : <>
      <div className="etf-holder-summary" aria-live="polite"><div><span>十大持有人合计</span><strong title={report.top_ten_shares??undefined}>{shares(report.top_ten_shares)}<small>份</small></strong></div>
        <div><span>合计持仓占比</span><strong>{etfPercent(report.top_ten_ratio)}</strong></div>
        <div><span>持有份额环比</span><strong><HoldingChange value={report.change}/></strong></div></div>
      {report.national_reason && <p className="m-warning">国家队持仓占比：{etfReason(report.national_reason)}。不以未知代替0%。</p>}
      <div className="etf-table-scroll" role="region" aria-label="股东持股明细表，窄窗可横向滚动" tabIndex={0}><table className="etf-holder-table"><thead><tr>
        <th scope="col">股东名称</th><th scope="col">持仓份额（份）</th><th scope="col">占比</th><th scope="col">环比增减</th></tr></thead>
        <tbody>{report.rows.map(row=><tr key={row.subject_id}><th scope="row"><span className="etf-holder-name">{row.name}</span>
          {row.classification==='included' && <span className="etf-tag">国家队</span>}{row.classification==='unknown' && <small>归类待确认</small>}</th>
          <td title={`${row.shares} 份`}>{shares(row.shares)}</td><td>{etfPercent(row.ratio)}</td><td><HoldingChange value={row.change}/></td></tr>)}</tbody></table></div>
      {!report.rows.length && <p>本报告缺少已核验具名持有人行，不代表持仓为零。</p>}
      <div className="etf-note"><p>比较期：{report.previous_report_date ?? '无可用上期'} · {report.comparison_reason ? etfReason(report.comparison_reason) : '按持有份额比较'}</p>
        <p>{report.comparison_note}</p></div>
      <details className="etf-holder-sources"><summary>来源、原始值与统计说明</summary>
        <p>报告期末 {report.report_date} · 披露日 {report.published_date} · 版本 {report.version} · {report.locator}</p>
        <p>分母：{report.denominator_basis ?? '资料缺失'} · {report.total_shares ?? '未知'} 份。</p>
        <p>可比性依据：{report.comparability_basis ?? '待确认'}</p><p>{report.classification_note}</p>
        <p>灰色圆环为未计入该合计的份额，不直接等同非国家队持仓。未进入前十名不代表持仓为零。</p>
        <p>资料确认 {etfTime(result!.value!.confirmed_at)}（北京时间）：{result!.value!.confirmation}</p>
        {report.rows.map(row=><article className="etf-record" key={row.subject_id}><strong>{row.name}</strong>
          <p>原始份额 {row.shares} 份 · 主体ID {row.subject_id}</p><p>身份依据：{row.identity_basis ?? '未确认'}</p>
          <p>归类依据：{row.classification_basis ?? '未确认'}</p></article>)}
        {report.sources.map(source=><p key={source.object_id}>{source.publisher} · {source.locator}
          <button onClick={()=>setSourceId(source.object_id)}>核对报告证据</button></p>)}
      </details>
    </>}
    {sourceId && <EtfEvidenceDialog key={sourceId} client={client} view={view} sourceId={sourceId} close={()=>setSourceId(undefined)}/>}
  </EtfDialog>;
}
