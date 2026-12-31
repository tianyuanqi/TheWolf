import { useEffect, useState } from "react";
import type { components, paths } from "../web";

export type Model = components["schemas"];
export type Period = NonNullable<paths["/api/overview"]["get"]["parameters"]["query"]>["period"] & string;
type ReadPath = { [K in keyof paths]: paths[K]["get"] extends undefined ? never : K }[keyof paths];
type ResponseOf<K extends ReadPath> = NonNullable<paths[K]["get"]>["responses"][200]["content"]["application/json"];
type Query<K extends ReadPath> = NonNullable<NonNullable<paths[K]["get"]>["parameters"]["query"]>;

export function message(error: unknown) {
  return error instanceof Error ? error.message : "本地服务未连接";
}

/** 服务端 Pydantic 负责响应校验。前端只接受本机 JSON，不缓存失败或自动重发写操作。 */
async function request<T>(url: string, init: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, cache: "no-store" }).catch(() => {
    throw new Error("未连接本地服务，请检查后端是否已启动");
  });
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("本地服务没有返回数据，请检查后端是否已启动");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "本地请求失败");
  return data;
}

function endpoint(path: keyof paths, id?: string | number) {
  return path.replace(/\{\w+\}/, encodeURIComponent(String(id)));
}

function write<T>(path: keyof paths, body?: object, id?: string | number, method = "POST") {
  return request<T>(endpoint(path, id), {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
}

export const api = {
  overview: () => write<Model["Receipt"]>("/api/overview/update"),
  anchors: (body: Model["AnchorInput"]) => write<Model["Anchors"]>("/api/overview/anchors", body, undefined, "PUT"),
  stockAnchors: (sid: string, body: Model["StockAnchorInput"]) => write<Model["StockAnchors"]>("/api/stocks/{sid}/anchors", body, sid, "PUT"),
  flows: (pool_id: number) => write<Model["Receipt"]>("/api/flows/update", {pool_id}),
  poolReports: (pool_id: number) => write<Model["Receipt"]>("/api/flows/reports", {pool_id}),
  catalog: (kind?: Model["CatalogSelection"]["kind"]) => write<Model["Receipt"]>("/api/catalog/update", kind ? {kind} : undefined),
  newPool: (body: Model["NewPool"]) => write<Model["FlowPool"]>("/api/flow-pools", body),
  editPool: (id: number, body: Model["PoolEdit"]) => write<Model["FlowPool"]>("/api/flow-pools/{pool_id}", body, id, "PATCH"),
  homePool: (id: number) => write<Model["FlowPool"][]>("/api/flow-pools/{pool_id}/home", undefined, id, "PUT"),
  deletePool: (id: number) => write<Model["FlowPool"][]>("/api/flow-pools/{pool_id}", undefined, id, "DELETE"),
  newEvent: (body: Model["NewEvent"]) => write<Model["MarketEvent"]>("/api/market-events", body),
  editEvent: (id: number, body: Model["EventEdit"]) => write<Model["MarketEvent"]>("/api/market-events/{event_id}", body, id, "PATCH"),
  deleteEvent: (id: number) => write<Model["DeletedEvent"]>("/api/market-events/{event_id}", undefined, id, "DELETE"),
  update: (sid: string, options?: Model["Options"]) => write<Model["Receipt"]>("/api/securities/{sid}/update", options, sid),
  reports: (sid: string) => write<Model["Receipt"]>("/api/etfs/{sid}/reports", undefined, sid),
  visit: (sid: string) => write<Model["Security"][]>("/api/recent/{sid}", undefined, sid),
  favorite: (sid: string, enabled: boolean) => write<Model["Security"][]>("/api/favorites/{sid}", {enabled}, sid, "PUT"),
  years: (years: Model["Settings"]["years"]) => write<Model["Settings"]>("/api/settings", {years}, undefined, "PUT"),
  calibrate: (body: Model["Calibration"]) => write<Model["Balance"][]>("/api/balances/calibrate", body),
  preview: (body: Model["Selection"]) => write<Model["Estimate"]>("/api/updates/preview", body),
  execute: (body: Model["Confirm"]) => write<Model["Receipt"]>("/api/updates", body),
  cancel: (id: number) => write<Model["Receipt"]>("/api/updates/{job_id}/cancel", undefined, id),
  retry: (id: number) => write<Model["Receipt"]>("/api/updates/{job_id}/retry", undefined, id),
  deleteRecord: (id: number) => write<Model["DeleteResult"]>("/api/updates/{job_id}", undefined, id, "DELETE"),
  deleteRecords: (job_ids: number[]) => write<Model["DeleteResult"]>("/api/updates/delete", {job_ids}),
  record: (id: number) => request<Model["Receipt"]>(endpoint("/api/updates/{job_id}", id), {}),
};

/** 图表切换参数时可保留同一资源的上次结果，换标的立即清空。 */
export function useRead<K extends ReadPath>(path: K, revision: number | string = 0, id?: string | number, query?: Query<K>,
                                           {keepPrevious = false, enabled = true} = {}) {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v != null && v !== "") params.set(k, String(v));
  }
  const resource = endpoint(path, id);
  const url = resource + (params.size ? "?" + params : "");
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{resource: string; url: string; query?: Query<K>; data?: ResponseOf<K>; error?: string}>();
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const {signal} = controller;
    queueMicrotask(() => {
      if (signal.aborted) return;
      request<ResponseOf<K>>(url, {signal}).then(
        data => { if (!signal.aborted) setState({resource, url, query, data}); },
        error => { if (!signal.aborted) setState({resource, url, error: message(error)}); },
      );
    });
    return () => controller.abort();
  }, [url, revision, attempt, enabled]);
  const current = !enabled ? undefined
    : state?.url === url || (keepPrevious && state?.resource === resource && state.data !== undefined)
      ? state : undefined;
  return {data: current?.data, query: current?.query, error: current?.error, reload: () => setAttempt(n => n + 1)};
}
