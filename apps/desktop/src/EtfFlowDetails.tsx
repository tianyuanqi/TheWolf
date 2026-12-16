import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { components } from '../../../contracts/generated/http';
import { EtfFlowClient, type EtfCurrent, type EtfView } from './etfFlowClient';
import { etfDate, etfViewSigned as etfSignedNumber,  etfViewNumber as etfNumber, etfViewTone, etfState, etfTime } from './etfFlowDisplay';

type Member = EtfView['members'][number];
type Evidence = components['schemas']['EtfEvidence'];

/** 原生模态框负责焦点约束；关闭或卸载恢复触发按钮，不修改URL或服务状态。 */
export function EtfDialog({ title, children, close, module, eyebrow, subtitle }: { title: string; children: ReactNode; close: () => void; module?: string; eyebrow?: string; subtitle?: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const trigger = document.activeElement as HTMLElement | null;
    const dialog = ref.current!; dialog.showModal();
    return () => { dialog.close(); if (trigger?.isConnected) trigger.focus(); };
  }, []);
  return <dialog ref={ref} className={`etf-dialog ${module === 'fund-flows.15' ? 'etf-holders-dialog' : ''}`} data-module={module} aria-labelledby={titleId} onCancel={event => { event.preventDefault(); event.stopPropagation(); close(); }}>
    <header><div>{eyebrow && <p className="etf-eyebrow">{eyebrow}</p>}<h2 id={titleId}>{title}</h2>{subtitle && <p className="etf-muted">{subtitle}</p>}</div><button className="outline-button" autoFocus onClick={close}>关闭 ×</button></header>{children}</dialog>;
}

/** 证据按固定快照取得校验结果，只展示来源元数据及原文链接，不伪称已在浏览器阅读原件。 */
/** 只重读当前固定版本的本地附件。切换报告时取消等待，契约/身份不符时停止。 */
export function readDocument<T>(read: (signal: AbortSignal) => Promise<T>, accept: (value: T) => void) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const attempt = async (remaining: number) => {
    if (controller.signal.aborted) return;
    try {
      const value = await read(controller.signal);
      if (!controller.signal.aborted) accept(value);
    } catch (error) {
      if (!controller.signal.aborted && remaining && (error instanceof TypeError ||
          error instanceof DOMException && error.name === "TimeoutError")) {
        timer = setTimeout(() => void attempt(remaining - 1), remaining === 2 ? 1000 : 3000);
      }
    }
  };
  queueMicrotask(() => void attempt(2));
  return () => { controller.abort(); clearTimeout(timer); };
}

export function EtfEvidenceDialog({ client, view, sourceId, close }: { client: EtfFlowClient; view: EtfView; sourceId: string; close: () => void }) {
  const [result, setResult] = useState<Evidence>();
  useEffect(() => {
    setResult(undefined);
    return readDocument(signal => client.evidence(view.snapshot_id, sourceId, signal), setResult);
  }, [client, view.snapshot_id, sourceId]);
  return <EtfDialog title="证据与来源" close={close}>
    {result && <>
      <p>服务已核对保存原件的摘要及归属；大小 {result.bytes.toLocaleString()} 字节。</p>
      <p className="etf-digest">原件 SHA-256：{result.object_id}</p>
      {result.references.map((source, index) => <article className="etf-record" key={index}>
        <strong>{source.publisher} · {source.channel}</strong><p>定位：{source.locator}</p>
        <p>原始单位：{source.original_unit} · 披露精度：{source.precision}</p>
        <p>公开时间：{etfTime(source.published_at)} · 获取时间：{etfTime(source.retrieved_at)}（北京时间）</p>
        <a href={source.url} target="_blank" rel="noreferrer">打开来源原文 ↗</a>
      </article>)}
    </>}
  </EtfDialog>;
}

function ConfigurationMember({ member }: { member: EtfCurrent['members'][number] }) {
  return <article className="etf-record"><h3>{member.name} · {member.code}</h3>
    <dl className="etf-definitions"><dt>管理人</dt><dd>{member.manager}</dd><dt>交易所</dt><dd>{member.exchange}</dd>
      <dt>跟踪指数</dt><dd>{member.tracking_index}</dd><dt>所属分组</dt><dd>{member.group}</dd>
      <dt>启用日期（含）</dt><dd>{member.enabled_date}</dd><dt>停用日期（不含）</dt><dd>{member.disabled_date ?? '未停用'}</dd>
      <dt>加入依据</dt><dd><a href={member.basis.url} target="_blank" rel="noreferrer">{member.basis.locator} ↗</a>
        <br />报告期 {member.basis.report_date ?? '未提供'} · 披露日 {member.basis.published_date}</dd></dl></article>;
}

/** 已发布口径与运行配置分列，未发布配置不能静默混入结果。 */
export function EtfConfiguration({ view, current, currentError, close }: { view: EtfView; current?: EtfCurrent; currentError?: string; close: () => void }) {
  return <EtfDialog title="观察池配置与版本" close={close}>
    <h3>本次结果的观察池 · {view.pool.version}</h3>
    <p>按本次已发布观察池事后回算，输入选定 {etfTime(view.selection_at)}（北京时间）。</p>
    <p>生效日 {view.pool.effective_date} · 确认时间 {etfTime(view.pool.confirmed_at)}（北京时间）</p>
    <p>变更：{view.pool.change}</p><p className="etf-digest">配置摘要：{view.pool.hash}</p>
    {view.members.map(member => <ConfigurationMember key={member.id} member={member} />)}
    <h3 aria-busy={!current && !currentError}>现行完整目录{current && ` · ${current.pool_version}`}</h3>
    <p>此目录单独展示，包括停用成员；待发布配置不替换本次固定输入。增删、分组和启停只通过受控配置追加版本。</p>
    {current?.members.map(member => <ConfigurationMember key={member.id} member={member} />)}
    <h3>规则版本 · {view.rule.version}</h3><p>生效日 {view.rule.effective_date} · {view.data_status.parameters_confirmed ? '参数已确认' : '参数待确认'}</p>
    <dl className="etf-definitions"><dt>比较窗口</dt><dd>{view.rule.window} 个交易日（不含当日）</dd>
      <dt>标准差倍数</dt><dd>{view.rule.k == null ? '待确认' : etfNumber(view.rule.k)}</dd><dt>净申购下限</dt><dd>{etfNumber(view.rule.min_in,1e8)} 亿元</dd>
      <dt>净赎回下限</dt><dd>{etfNumber(view.rule.min_out,1e8)} 亿元</dd><dt>同步比例</dt><dd>{etfNumber(view.rule.direction_ratio,.01)}%</dd>
      <dt>连续日数</dt><dd>{view.rule.streak_days ?? '待确认'}</dd><dt>参数确认</dt><dd>{view.rule.confirmation ?? '未确认'}</dd></dl>
  </EtfDialog>;
}

export function EtfConditions({ view }: { view?: EtfView }) {
  const evaluation = view?.summary.evaluation, c1 = evaluation?.c1, c2 = evaluation?.c2;
  const conditionState = (value: typeof c1, synchronization = false) => !value || value.state === 'insufficient' ? '—'
    : value.state === 'parameters_pending' ? '—' : synchronization
      ? value.incoming ? '净申购同步' : value.outgoing ? '净赎回同步' : '未达同步比例'
      : value.incoming || value.outgoing ? '达到条件' : '未达条件';
  const streak = view?.summary.streak;
  return <section className="etf-panel etf-condition-panel" aria-labelledby="etf-conditions" data-module="fund-flows.08">
    <header className="etf-panel-head"><h2 id="etf-conditions">当日观察</h2><span className="etf-tag">{view?.data_status.parameters_confirmed ? '已确认规则' : '—'}</span></header>
    <div className="etf-signal"><span className="etf-signal-label">{view ? etfState(view.data_status.state) : "—"}</span><p>C1 与 C2 需在同一方向同时成立。</p></div>
    <div className="etf-condition"><div className="etf-condition-title"><span className="etf-condition-id">C1</span><strong>净申赎量级</strong><span className="etf-condition-state">{conditionState(c1)}</span></div>
      <p>当日 <b className={`numeric ${etfViewTone(evaluation?.amount,1e8)}`}>{etfSignedNumber(evaluation?.amount, 1e8)}</b> 亿元</p>
      <div className="etf-condition-values"><span>净申购门槛 <b className="numeric">{etfSignedNumber(c1?.upper,1e8)}</b></span><span>净赎回门槛 <b className="numeric">{etfSignedNumber(c1?.lower,1e8)}</b></span></div>
      <small>此前 {view?.rule.window ?? "—"} 日，同一成员集 · 门槛单位：亿元</small></div>
    <div className="etf-condition"><div className="etf-condition-title"><span className="etf-condition-id">C2</span><strong>有效成员同步</strong><span className="etf-condition-state">{conditionState(c2, true)}</span></div>
      <div className="etf-sync-row"><span>增加 <b className="numeric">{c2?.positive_count ?? '—'} / {c2?.denominator ?? '—'}</b></span><span>减少 <b className="numeric">{c2?.negative_count ?? '—'} / {c2?.denominator ?? '—'}</b></span></div>
      <div className="etf-sync-track" aria-hidden="true"><span className="etf-sync-in" style={{width: `${c2?.positive_ratio == null ? 0 : Number(c2.positive_ratio)*100}%`}}/><span className="etf-sync-out" style={{width: `${c2?.negative_ratio == null ? 0 : Number(c2.negative_ratio)*100}%`}}/></div>
      <small>{(evaluation?.valid_count ?? 0) < 2 ? '—' : view?.rule.direction_ratio == null ? '—' : `同向达到 ${etfNumber(view.rule.direction_ratio,.01)}% 才成立；零变化只计分母`}</small></div>
    <div className="etf-streak">{!streak || !view || streak.state === 'insufficient' ? '—' : streak.state === 'parameters_pending' ? '—'
      : streak.state === 'not_met' ? `连续 ${view.rule.streak_days} 日同向：未满足` : `连续 ${streak.days} 日净${streak.direction === 'subscription' ? '申购' : '赎回'}（方向描述）`}</div>
    <p className="etf-rule-note">收盘低溢价不能排除盘中套利。</p>
  </section>;
}

export function EtfEvents({ view, member, evidence }: { view: EtfView; member?: Member; evidence: (id: string) => void }) {
  const items = view.events.filter(item => item.member_ids.includes(member?.id ?? ''));
  const [selectedId, setSelectedId] = useState<string>();
  const selected = items.find(item => item.id === selectedId);
  return <section className="etf-panel" data-module="fund-flows.13" aria-labelledby="etf-events">
    <header className="etf-panel-head"><h2 id="etf-events">事件时间线</h2><span className="etf-muted">所选 ETF</span></header>
    {items.map(item => <article className="etf-event" key={item.id}>
      <div className="etf-event-date numeric">{etfDate(item.published_date ?? item.known_date)}<small>{item.publication_unknown ? '公开日未知' : '公告 / 披露日'}</small></div>
      <div><button className="etf-text-button" onClick={() => setSelectedId(item.id)}>{item.description} ↗</button>
        <p>{item.subjects.join('、')}</p><small>{item.occurred_start ? `发生 / 所属日 ${etfDate(item.occurred_start)}${item.occurred_end !== item.occurred_start ? ' — ' + etfDate(item.occurred_end) : ''}` : '发生日期未知'}</small>
        {item.knowledge === 'later_comparison' && <small>事后对照</small>}</div>
    </article>)}
    {selected && <EtfDialog title={selected.description} close={() => setSelectedId(undefined)}>
      <dl className="etf-definitions"><dt>涉及主体</dt><dd>{selected.subjects.join('、') || '未提供'}</dd>
        <dt>发生 / 所属日</dt><dd>{selected.occurred_start ?? '未知'} 至 {selected.occurred_end ?? '未知'}</dd>
        <dt>公开日期</dt><dd>{selected.published_date ?? '未知'}</dd><dt>来源定位</dt><dd>{selected.locator}</dd></dl>
      {selected.knowledge === 'later_comparison' && <p>后来资料，仅作事后对照。</p>}
      {selected.publication_unknown && <p>公开日未知；已知时间 {selected.known_date}。</p>}
      <button className="outline-button" onClick={() => evidence(selected.source_id)}>查看事件证据</button>
    </EtfDialog>}
  </section>;
}
