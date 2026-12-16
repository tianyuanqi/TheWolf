import type { components } from "../../../contracts/generated/http";
import * as validate from "../../../contracts/generated/validators.mjs";
import type { ApiClient } from "./apiClient";

type Schema = components["schemas"];
export type ReportAction = NonNullable<Schema["StockDownloadBody"]["report_kind"]>;
export type Stock = Schema["StockIdentity"];
export type Catalog = Schema["StockCatalog"];
export type ListQuote = Schema["StockListQuote"];
export type EtfView = Schema["EtfQueryView"];
export type EtfJob = Schema["EtfQueryJob"];
export type Detail = Schema["StockDetail"];
export type Research = Schema["StockResearch"];
export type PeerDownload = Schema["StockPeerDownload"];
export type FinancialReport = Schema["StockFinancialReport"];
export type Candle = Schema["StockCandle"];
export type Kind = Schema["StockMaterialKind"];

/** 业务请求使用已握手的本地实例。只有显式操作才附带写入意图。 */
export class StockApiError extends Error {
  constructor(readonly code: string, message: string) { super(message); }
}

// 读写中断或存储提交结果不明时，不能把未知状态当作明确拒绝。
export const rejected = (error: unknown) => error instanceof StockApiError &&
  error.code !== "stock_store_unavailable" && error.code !== "stock_service_unavailable";

export class StockClient {
  constructor(private readonly connection: ApiClient, private readonly onQuote?: (quote: ListQuote) => void) {}

  private async request<T>(path: string, check: (data: unknown) => data is T, signal: AbortSignal,
                           write?: { body: object; id: string; keepalive?: boolean }): Promise<T> {
    if (this.connection.closed) throw new Error("本地连接已关闭，请重新连接");
    const headers: Record<string,string> = {};
    if (check === validate.EtfQueryView)
      headers.Accept = "application/json;profile=etf-estimates-v3";
    else if (check === validate.EtfQueryJob)
      headers.Accept = "application/json;profile=etf-estimates-v2";
    if (check === validate.StockDetail && "StockFilingCoverage" in validate)
      headers.Accept = "application/json;profile=stock-structured-v1";
    if (check === validate.StockResearch && "StockBusinessSourceTotals" in validate)
      headers.Accept = "application/json;profile=stock-business-v1";
    else if (check === validate.StockResearch && "StockQuarterMethod" in validate)
      headers.Accept = "application/json;profile=stock-finance-v2";
    else if (check === validate.StockResearch && "StockFilingLink" in validate)
      headers.Accept = "StockDividendYield" in validate ? "application/json;profile=stock-finance-v1" : "application/json;profile=stock-structured-v2";
    if (write) Object.assign(headers, { "Content-Type": "application/json", "X-Wolf-Request-Id": write.id });
    // 写请求可能先排队一分钟，提交时再等慢读取，另留返回结果的时间。
    const timeoutMs = write ? 150_000 : 30_000;
    const response = await this.connection.fetchBound("/api/stocks/" + path, {
      method: write ? "POST" : "GET", headers, body: write && JSON.stringify(write.body),
      signal: AbortSignal.any([signal, AbortSignal.timeout(timeoutMs)]),
      keepalive: write?.keepalive,
    });
    if (response.status >= 500) throw new StockApiError("stock_service_unavailable", "本地服务暂时不可用");
    if (!response.headers.get("Content-Type")?.startsWith("application/json")) throw new Error("本地服务未返回有效资料");
    const data: unknown = await response.json();
    if (signal.aborted || this.connection.closed) throw new DOMException("读取已取消", "AbortError");
    if (!response.ok && validate.BusinessError(data)) throw new StockApiError(data.detail.code, data.detail.message);
    if (!response.ok || !check(data)) throw new Error("收到的标的资料未通过校验");
    return data;
  }

  /** 仅对列表 GET 的短时网络或存储故障重读。提交、校验失败和被取消的旧搜索均不重发。 */
  private async list<T>(path: string, check: (data: unknown) => data is T, signal: AbortSignal) {
    const current = AbortSignal.any([signal, this.connection.signal]);
    const delays = [600, 1800];
    for (let index = 0;; index++) {
      current.throwIfAborted();
      try {
        return await this.request(path, check, current);
      } catch (error) {
        const temporary = error instanceof StockApiError ? !rejected(error) :
          error instanceof TypeError || (error instanceof DOMException && error.name === "TimeoutError");
        if (!temporary || current.aborted || index === delays.length) throw error;
        await new Promise<void>(resolve => {
          const done = () => { clearTimeout(timer); current.removeEventListener("abort", done); resolve(); };
          const timer = setTimeout(done, delays[index]);
          current.addEventListener("abort", done, { once: true });
        });
      }
    }
  }

  catalog(query: string, offset: number, signal: AbortSignal) {
    return this.list("catalog?" + new URLSearchParams({ query, offset: String(offset), include_etf: "1" }), validate.StockCatalog, signal);
  }
  async quotes(ids: string[], signal: AbortSignal, quick = false) {
    const expected = new Set(ids);
    if (!ids.length || expected.size !== ids.length || ids.length > 20) throw new Error("列表标的范围无效");
    const response = await this.list("quotes?" + new URLSearchParams({ ids: ids.join(","), ...(quick ? { quick: "1" } : {}) }), validate.StockQuotes, signal);
    if (response.items.some(item => !expected.delete(item.id))) throw new Error("列表行情归属无效");
    return response.items;
  }
  /** 读取指定观察日可见的本地资料；浏览和轮询均不触发更新。 */
  async etfView(id: string, days: number, asOf: string, report: string, signal: AbortSignal, navPage = 1, quick = false) {
    const params = new URLSearchParams({days: String(days), nav_page: String(navPage)});
    if (quick) params.set("quick", "1");
    if (asOf) params.set("as_of", asOf);
    if (report) params.set("report", report);
    const view = await this.request(id + "/etf-query?" + params, validate.EtfQueryView, signal);
    if (view.reports_pending && !quick) throw new Error("完整请求返回了首屏预览");
    if (view.stock.id !== id) throw new Error("本地 ETF 资料与所选基金不一致");
    const row = view.latest_rows?.quote;
    if (!asOf && row && row.close != null) this.onQuote?.({ id, date: row.date, close: String(row.close),
      change_pct: row.price_change == null ? null : String(row.price_change) });
    return view;
  }
  etfDownload(id: string, token: string, afterClose?: boolean) {
    return this.request(id + "/etf-download", validate.EtfQueryJob, this.connection.signal,
      {body: afterClose===undefined ? {} : {after_close:afterClose}, id: token});
  }
  favorites(signal: AbortSignal) { return this.list("favorites?include_etf=1", validate.StockFavorites, signal); }
  recent(signal: AbortSignal) { return this.list("recent?include_etf=1", validate.StockRecent, signal); }
  defaultStock(signal: AbortSignal) { return this.list("default?include_etf=1", validate.StockDefault, signal); }
  recordVisit(id: string, token: string) {
    return this.request(id + "/visit?include_etf=1", validate.StockRecent, this.connection.signal, { id: token, body: {}, keepalive: true });
  }
  favorite(id: string, selected: boolean, token: string, signal: AbortSignal) {
    return this.request(id + "/favorite?include_etf=1", validate.StockFavorites, signal, { id: token, body: { selected } });
  }
  async details(id: string, signal: AbortSignal, token?: string, planId?: string | null, reportKind?: ReportAction) {
    const result = token
      ? await this.request(id + "/download", validate.StockDetail, this.connection.signal,
          { id: token, body: {plan_id: planId, ...(reportKind && {report_kind: reportKind})} })
      : await this.request(id + "/details", validate.StockDetail, signal);
    if (result.requested_id !== id) throw new Error("所读资料的证券身份不一致");
    return result;
  }
  async research(id: string, signal: AbortSignal) {
    const result = await this.request(id + "/research", validate.StockResearch, signal);
    if (result.requested_id !== id) throw new Error("详情资料与所选股票不一致");
    const row = result.prices.daily.at(-1);
    if (row) this.onQuote?.({ id, date: row.end, close: row.close, change_pct: row.change_pct });
    return result;
  }
  async peerDownload(id:string, signal:AbortSignal, token?:string) {
    const result = await this.request(id + (token ? "/peer-download" : "/peer-status"),
      validate.StockPeerDownload, signal, token ? {id:token,body:{}} : undefined);
    if(result.requested_id !== id) throw new Error("同行任务与所选股票不一致");
    return result;
  }
  async saveOriginal(id: string, kind: Kind, objectId: string, signal: AbortSignal) {
    const file = await this.request(id + "/materials/" + kind + "/" + objectId, validate.StockFile, signal);
    if (file.stock_id !== id || file.kind !== kind || file.object_id !== objectId) throw new Error("原件版本不一致");
    const bytes = Uint8Array.from(atob(file.content), char => char.charCodeAt(0));
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    if (Array.from(hash, b => b.toString(16).padStart(2, "0")).join("") !== objectId) throw new Error("原件摘要不一致");
    if (signal.aborted || this.connection.closed) return;
    const href = URL.createObjectURL(new Blob([bytes], { type: file.media_type }));
    const a = document.createElement("a");
    a.href = href; a.download = [id, kind, objectId.slice(0, 12)].join("-") + (file.media_type === "application/pdf" ? ".pdf" : ".json");
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
}
