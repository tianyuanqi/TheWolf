import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { ActionDialog } from "../Workspace";
import { api, message, useRead, type Model } from "./client";
import { ReadState, Table } from "./shared";

type Ticket = Model["Receipt"];
const names: Record<string, string> = {
  queued: "排队中", running: "更新中", succeeded: "已补入", no_change: "无新增", failed: "失败",
  cancelling: "取消中", cancelled: "已取消",
  partial: "部分完成", not_published: "尚未发布", incomplete: "未完成", quota_paused: "额度暂停", unconfirmed: "结果待确认",
};
export const status = (key: string) => names[key] ?? key;
const cancellable = (job?: Ticket) => job?.status === "queued" || job?.status === "running";
export const active = (job?: Ticket) => cancellable(job) || job?.status === "cancelling";

function pillTone(job: Ticket) {
  if (active(job)) return "active";
  if (job.status === "not_published" || job.status === "cancelled") return "muted";
  if (job.status === "partial" && job.reason === "来源暂无所请求区间的数据") return "muted";
  return "warn";
}

const Jobs = createContext<{
  revision: number; sending: boolean; current?: Ticket; error: string;
  run: (start: () => Promise<Ticket>) => Promise<boolean>;
  notify: (text: string) => void; show: () => void; dismiss: () => void; resume: () => void;
} | null>(null);
export const useJobs = () => useContext(Jobs)!;

/** 只查询用户已提交的任务，轮询失败时只重读记录，绝不自动重发更新。 */
export function JobProvider({children}: {children: ReactNode}) {
  const [current, setCurrent] = useState<Ticket>();
  const [revision, refresh] = useState(0);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState<{text: string}>();
  const notify = (text: string) => setNotice({text});
  function dismiss() {
    setOpen(false);
    setError("");
    setCurrent(undefined);
  }
  function receive(ticket: Ticket) {
    const firstResult = ticket.job_id === current?.job_id && !current.completed && ticket.completed > 0;
    if (!active(ticket) || firstResult) refresh(n => n + 1);
    if (ticket.status === "succeeded" || ticket.status === "no_change") {
      dismiss();
      notify(`#${ticket.job_id} ${ticket.status === "succeeded" ? "已补入最新数据" : "数据已是最新，无新增"}`);
    } else {
      setCurrent(ticket);
    }
  }
  async function run(start: () => Promise<Ticket>) {
    setSending(true);
    setError("");
    setNotice(undefined);
    if (!open && !active(current)) setCurrent(undefined);
    try {
      receive(await start());
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally { setSending(false); }
  }
  useEffect(() => {
    if (!current || !active(current) || error || sending) return;
    let live = true;
    const timer = setTimeout(async () => {
      try {
        const next = await api.record(current.job_id);
        if (live) receive(next);
      } catch (e) { if (live) setError(message(e)); }
    }, current.status === "queued" ? 200 : 1200);
    return () => { live = false; clearTimeout(timer); };
  }, [current, error, sending]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(undefined), 3500);
    return () => clearTimeout(timer);
  }, [notice]);
  return <Jobs.Provider value={{revision, sending, current, run, error, notify, show: () => setOpen(true),
    dismiss, resume: () => setError("")}}>
    {children}
    {open && <JobDialog close={() => setOpen(false)}/>}
    {notice && <div className="toast" role="status"><button onClick={() => setNotice(undefined)}>{notice.text}</button></div>}
  </Jobs.Provider>;
}

export function JobStatusPill() {
  const {current: job, sending, error, show, dismiss, resume, run} = useJobs();
  if (!job && !error) return null;
  const running = active(job);
  const tone = error || !job ? "warn" : pillTone(job);
  return <div className={"job-pill is-" + tone} role={error ? "alert" : "status"} title={error || job?.reason || undefined}>
    <button className="job-summary" aria-haspopup="dialog" onClick={show}>
      {error || (job && `#${job.job_id} ${status(job.status)}`)}
      {!error && running && job && job.total > 0 && ` ${job.completed}/${job.total}`}
      {!error && !running && <span>详情</span>}
    </button>
    {running && error && <button onClick={resume}>重读进度</button>}
    {!error && job && cancellable(job) && <button disabled={sending} onClick={event => {
      event.stopPropagation();
      run(() => api.cancel(job.job_id));
    }}>取消</button>}
    {!running && <button aria-label="关闭任务提醒" onClick={dismiss}>×</button>}
  </div>;
}

function JobDialog({close}: {close: () => void}) {
  const {current: job, error, dismiss, resume} = useJobs();
  return <ActionDialog label="更新任务明细" className="job-dialog" close={close}>
    <header><h2>{job ? `#${job.job_id} ${status(job.status)}` : "更新任务明细"}</h2>
      <button className="outline-button" onClick={close}>关闭</button></header>
    {error && <p className="m-warning">{error}</p>}
    {job?.reason && <p>{job.reason}</p>}
    <div className="web-line">
      {job && <><span>已完成 {job.completed} / {job.total} 项 · 麦蕊已发送 {job.sent_requests} 次</span>
        <JobActions job={job}/></>}
      {error && active(job) && <button onClick={resume}>重读进度</button>}
      {!active(job) && <button onClick={dismiss}>清除提醒</button>}
    </div>
    {job && <Details key={job.status} job={job}/>}
  </ActionDialog>;
}

function JobActions({job}: {job: Ticket}) {
  const {run, sending} = useJobs();
  return <>
    {cancellable(job) && <button className="outline-button" disabled={sending} onClick={() => run(() => api.cancel(job.job_id))}>取消</button>}
    {job.retryable && <button className="web-primary" disabled={sending} onClick={() => run(() => api.retry(job.job_id))}>重试</button>}
  </>;
}

export function Job({job}: {job: Ticket}) {
  const [open, setOpen] = useState(false);
  return <div className="web-job">
    <div className="web-line" role="status">
      <strong>#{job.job_id} {status(job.status)}</strong>
      {job.reason && <span className="web-reason">{job.reason}</span>}
      <JobActions job={job}/>
      <button className="outline-button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起明细" : "查看明细"}</button>
    </div>
    {open && <div><p>已完成 {job.completed} / {job.total} 项　麦蕊已发送 {job.sent_requests} 次</p>
      <Details key={job.status} job={job}/></div>}
  </div>;
}
function Details({job}: {job: Ticket}) {
  const detail = useRead("/api/updates/{job_id}/details", job.completed + job.sent_requests, job.job_id);
  return <><ReadState result={detail}/><Table columns={["分项", "标的", "状态", "原因", "麦蕊次数", "证书", "范围"]}>
    {detail.data?.map(row => <tr key={row.job_id}><td>#{row.job_id} {row.kind}{row.retry_of && " · 重试 #" + row.retry_of}</td>
      <td>{row.target}</td><td>{status(row.status)}</td><td>{row.reason}</td><td>{row.sent_requests}</td>
      <td>{row.cert_alias}</td><td>{row.scope}</td></tr>)}</Table></>;
}
