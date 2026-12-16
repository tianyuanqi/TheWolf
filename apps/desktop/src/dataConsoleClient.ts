import type { components } from "../../../contracts/generated/http";
import * as check from "../../../contracts/generated/validators.mjs";
import type { ApiClient } from "./apiClient";

type Schemas = components["schemas"];
export type ConsoleSnapshot = Schemas["DataConsoleSnapshot"];
export type ConsoleAsset = Schemas["DataConsoleAsset"];
export type ConsoleCoverage = Schemas["DataConsoleCoverage"];
export type ConsoleKind = Schemas["DataConsoleKind"];
export type ConsolePreview = Schemas["DataConsolePreview"];
export type ConsoleRun = Schemas["DataConsoleRun"];

export class ConsoleError extends Error {
  constructor(readonly code: string, message: string) { super(message); }
}

const receipts = new WeakMap<ApiClient, Map<string, string>>();
export class DataConsoleClient {
  constructor(private connection: ApiClient) {}

  private async request<T>(path: string, valid: (value: unknown) => value is T, signal: AbortSignal,
    body?: Schemas["DataConsoleRequest"], id?: string): Promise<T> {
    const headers: Record<string, string> = {};
    if (body && id) Object.assign(headers, { "Content-Type": "application/json", "X-Wolf-Request-Id": id });
    if (path.startsWith("/preview")) headers.Accept = "application/json;profile=console-scope-v1";
    const response = await this.connection.fetchBound("/api/data-console" + path, {
      method: body ? "POST" : "GET", body: body && JSON.stringify(body), headers,
      signal: AbortSignal.any([signal, AbortSignal.timeout(body || path.startsWith("/preview") ? 180_000 : 90_000)]),
    });
    if (!response.headers.get("Content-Type")?.startsWith("application/json"))
      throw new Error("数据控制台暂不可用，请重新读取");
    const value: unknown = await response.json();
    if (!response.ok && response.status < 500 && check.BusinessError(value)) throw new ConsoleError(value.detail.code, value.detail.message);
    if (!response.ok || !valid(value)) throw new Error("数据控制台响应未通过校验");
    return value;
  }

  async read(signal: AbortSignal, quick = false) {
    const value = await this.request(quick ? "?quick=1" : "", check.DataConsoleSnapshot, signal);
    if (value.inventory_pending && !quick) throw new Error("完整盘点返回了首批清单");
    const pending = receipts.get(this.connection);
    if (pending?.size) {
      const confirmed = new Set(value.runs.map(run => run.id));
      for (const [key, id] of pending) if (confirmed.has(id)) pending.delete(key);
    }
    return value;
  }

  preview(asset: string | null, kinds: ConsoleKind[], scope: "daily" | "history", signal: AbortSignal) {
    const query = new URLSearchParams({ kinds: kinds.join(","), price_scope: scope });
    if (asset) query.set("asset", asset);
    return this.request("/preview?" + query, check.DataConsolePreview, signal);
  }

  /** 同一意图在回执不明时先查原单，保留请求号供用户手动重试。 */
  async start(intent: Schemas["DataConsoleRequest"]) {
    const pending = receipts.get(this.connection) ?? new Map<string, string>();
    receipts.set(this.connection, pending);
    const key = JSON.stringify(intent);
    const id = pending.get(key) ?? crypto.randomUUID();
    pending.set(key, id);
    try {
      const accepted = await this.request("/update", check.DataConsoleAccepted, this.connection.signal, intent, id);
      if (accepted.id !== id) throw new Error("回执与原请求不一致");
      pending.delete(key);
      return accepted;
    } catch (error) {
      // 409 也可能是写入后无法确认提交结果，不能仅凭状态码换号。
      if (error instanceof ConsoleError && error.code !== "stock_store_unavailable") {
        pending.delete(key);
        throw error;
      }
      const snapshot = await this.read(this.connection.signal).catch(() => undefined);
      if (snapshot?.runs.some(run => run.id === id)) return { id };
      throw new Error("尚未确认是否受理。请核对更新记录，再次提交相同操作会沿用原请求号。");
    }
  }
}
