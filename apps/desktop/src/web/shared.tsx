import { useState, type ReactNode } from "react";
import { useDisplay } from "../Workspace";
import { message, type Model } from "./client";

export function ReadState({result}: {result: {error?: string; reload: () => void; data?: unknown}}) {
  if (result.error) return <p role="alert">{result.error} <button className="outline-button" onClick={result.reload}>重试</button></p>;
  return result.data === undefined ? <p className="subtitle">正在读取本地数据…</p> : null;
}

export function useAction() {
  const [error, setError] = useState("");
  async function act(work: () => Promise<void>) {
    setError("");
    try { await work(); } catch (e) { setError(message(e)); }
  }
  return {act, error: error && <p role="alert">{error}</p>};
}

export function num(n?: string | number | null, digits = 2) {
  return n == null ? "—" : Number(n).toLocaleString("zh-CN", {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
export function unit(n?: string | null, suffix = "", digits = 2) {
  return n == null ? "—" : num(n, digits) + suffix;
}
export function Change({value, suffix = "%"}: {value?: string | null; suffix?: string}) {
  const sign = Math.sign(Number(value));
  return <span className={sign > 0 ? "up" : sign < 0 ? "down" : "flat"}>{unit(value, suffix)}</span>;
}
export function Notes({children}: {children: ReactNode}) {
  return useDisplay().notes ? <aside className="data-notes">{children}</aside> : null;
}
export function Sources({items}: {items: (Model["Evidence"] | null | undefined)[]}) {
  return <Notes>{items.map((r, i) => r && <p key={i}>{r.date}　{r.source} · 版本 {r.version} · 原件 {r.original_id}
    {r.published_at && " · 披露 " + r.published_at} · 取得 {r.fetched_at}</p>)}</Notes>;
}
export function Link({url, children}: {url?: string | null; children: ReactNode}) {
  return url?.startsWith("https://") ? <a className="web-link" href={url} target="_blank" rel="noreferrer">{children}</a> : <>{children}</>;
}
export function Cards({items}: {items: [string, ReactNode][]}) {
  return <div className="web-cards">{items.map(([label, value]) => <div key={label}><span className="subtitle">{label}</span>
    <strong>{value ?? "—"}</strong></div>)}</div>;
}
export function Table({columns, children}: {columns: string[]; children: ReactNode}) {
  return <div className="web-scroll"><table className="web-table"><thead><tr>
    {columns.map(label => <th key={label}>{label}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}
export function Segments<T extends string>({items, value, change, label}: {
  items: readonly T[]; value: T; change: (value: T) => void; label: string;
}) {
  return <div className="segmented" role="group" aria-label={label}>
    {items.map(key => <button key={key} aria-pressed={key === value} onClick={() => change(key)}>{key}</button>)}
  </div>;
}
export function ReportPeriod({periods, selected, change}: {periods: string[]; selected: string; change: (date: string) => void}) {
  return <label>报告期　<select aria-label="报告期" value={selected} onChange={e => change(e.target.value)}>
    {periods.map(date => <option key={date}>{date}</option>)}</select></label>;
}
