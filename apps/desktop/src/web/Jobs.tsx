import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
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

const Jobs = createContext<{
  revision: number; sending: boolean; current?: Ticket;
  run: (start: () => Promise<Ticket>) => Promise<boolean>;
} | null>(null);
export const useJobs = () => useContext(Jobs)!;

/** 只查询用户已提交的任务，轮询失败时只重读记录，绝不自动重发更新。 */
export function JobProvider({children}: {children: ReactNode}) {
  const [current, setCurrent] = useState<Ticket>();
  const [revision, refresh] = useState(0);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  async function run(start: () => Promise<Ticket>) {
    setSending(true);
    setError("");
    try {
      const ticket = await start();
      setCurrent(ticket);
      if (!active(ticket)) refresh(n => n + 1);
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally { setSending(false); }
  }
  useEffect(() => {
    if (!current || !active(current) || error) return;
    let live = true;
    const timer = setTimeout(async () => {
      try {
        const next = await api.record(current.job_id);
        if (!live) return;
        setCurrent(next);
        if (!active(next) || !current.completed && next.completed) refresh(n => n + 1);
      } catch (e) { if (live) setError(message(e)); }
    }, current.status === "queued" ? 200 : 1200);
    return () => { live = false; clearTimeout(timer); };
  }, [current, error]);
  return <Jobs.Provider value={{revision, sending, current, run}}>
    {error && <p role="alert" className="web-line">{error}
      <button className="outline-button" onClick={() => setError("")}>{active(current) ? "重读进度" : "关闭"}</button></p>}
    {current && <div className="web-result"><Job job={current}/>
      {!active(current) && <button className="outline-button" onClick={() => setCurrent(undefined)}>关闭</button>}</div>}
    {children}
  </Jobs.Provider>;
}

export function Job({job}: {job: Ticket}) {
  const {run, sending} = useJobs();
  const [open, setOpen] = useState(false);
  return <div className="web-job">
    <div className="web-line" role="status">
      <strong>#{job.job_id} {status(job.status)}</strong>
      {job.reason && <span className="web-reason">{job.reason}</span>}
      {cancellable(job) && <button className="outline-button" disabled={sending} onClick={() => run(() => api.cancel(job.job_id))}>取消</button>}
      {job.retryable && <button className="web-primary" disabled={sending} onClick={() => run(() => api.retry(job.job_id))}>重试</button>}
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
