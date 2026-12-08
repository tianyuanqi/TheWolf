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

export class DataConsoleClient {
  constructor(private connection: ApiClient) {}

  private async request<T>(path: string, valid: (value: unknown) => value is T, signal: AbortSignal,
    body?: Schemas["DataConsoleRequest"]): Promise<T> {
    const headers = body ? { "Content-Type": "application/json", "X-Wolf-Request-Id": crypto.randomUUID() } : undefined;
    const response = await this.connection.fetchBound("/api/data-console" + path, {
      method: body ? "POST" : "GET", body: body && JSON.stringify(body), headers,
      signal: AbortSignal.any([signal, AbortSignal.timeout(body ? 150_000 : 30_000)]),
    });
    if (!response.headers.get("Content-Type")?.startsWith("application/json"))
      throw new Error("数据控制台暂不可用，请重新读取");
    const value: unknown = await response.json();
    if (!response.ok && check.BusinessError(value)) throw new Error(value.detail.message);
    if (!response.ok || !valid(value)) throw new Error("数据控制台响应未通过校验");
    return value;
  }

  read(signal: AbortSignal) {
    return this.request("", check.DataConsoleSnapshot, signal);
  }

  preview(asset: string | null, kinds: ConsoleKind[], scope: "daily" | "history", signal: AbortSignal) {
    const query = new URLSearchParams({ kinds: kinds.join(","), price_scope: scope });
    if (asset) query.set("asset", asset);
    return this.request("/preview?" + query, check.DataConsolePreview, signal);
  }

  start(intent: Schemas["DataConsoleRequest"]) {
    return this.request("/update", check.DataConsoleAccepted, this.connection.signal, intent);
  }
}
