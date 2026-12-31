import { createElement, type ReactNode } from "react";
import type { Model } from "./client";

export type Tone = "ok" | "active" | "warn" | "muted";

export const PART_LABELS: Record<string, string> = {
  price: "日行情",
  capital: "股本变动",
  shares: "日终份额",
  nav: "单位净值",
  cumulative_nav: "累计净值",
  profile: "基金档案",
  income: "利润表",
  balance: "资产负债表",
  cashflow: "现金流量表",
  pershareindex: "每股指标",
  notice: "公告索引",
  dividends: "近年分红",
  holders: "持有人结构",
  positions: "前十大重仓",
  industries: "行业分布",
  assets: "资产配置",
  product: "经营·按产品",
  industry: "经营·按行业",
  region: "经营·按地区",
  industry_members: "行业成员",
  peers: "行业对比",
};

const SOURCE_INFO: Record<string, [string, string]> = {
  "mairui.hsstock.history": ["日行情", "麦蕊日线"],
  "mairui.hsstock.financial.capital": ["股本变动", "麦蕊股本"],
  "mairui.hsstock.financial.income": ["利润表", "麦蕊财务"],
  "mairui.hsstock.financial.balance": ["资产负债表", "麦蕊财务"],
  "mairui.hsstock.financial.cashflow": ["现金流量表", "麦蕊财务"],
  "mairui.hsstock.financial.pershareindex": ["每股指标", "麦蕊财务"],
  "mairui.hscp.jnfh": ["近年分红", "麦蕊分红"],
  "mairui.hsindex.history": ["指数日线", "麦蕊指数"],
  "mairui.jj.lsjz": ["基金净值", "麦蕊净值"],
  "mairui.jj.jjgk": ["基金档案", "麦蕊档案"],
  "mairui.hslt.list": ["A 股目录", "麦蕊目录"],
  "mairui.fd.list.etf": ["ETF 目录", "麦蕊目录"],
  "sse.yunhq": ["场内行情", "上交所"],
  "sse.JJGM_SEARCH_L": ["日终份额", "上交所"],
  "szse.1815_stock_snapshot": ["场内行情", "深交所实时"],
  "szse.1815_stock": ["场内行情", "深交所历史"],
  "szse.scsj_fund_jjgm": ["日终份额", "深交所"],
  "sh.turnover": ["沪市成交额", "上交所日报"],
  "sz.turnover": ["深市成交额", "深交所日报"],
  "bj.turnover": ["北交所成交额", "北交所日报"],
  "sh.notices": ["公告索引", "上交所"],
  "sz.notices": ["公告索引", "深交所"],
  "sh.etf.report": ["定期报告", "上交所 PDF"],
  "sz.etf.report": ["定期报告", "深交所 PDF"],
  "sh.etf.conversion": ["折算公告", "上交所 PDF"],
  "sz.etf.conversion": ["折算公告", "深交所 PDF"],
  "ths.business": ["经营分析", "同花顺 F10"],
  "eastmoney.business": ["经营分析", "东财 F10"],
  "ths.industry": ["行业分类", "同花顺 F10"],
  "ths.peers": ["行业对比", "同花顺 F10"],
  "chinaamc.nav": ["净值补缺", "华夏官网"],
  "harvest.nav": ["净值补缺", "嘉实官网"],
  "harvest.product": ["产品映射", "嘉实官网"],
  "huatai.nav": ["净值补缺", "华泰柏瑞官网"],
  "southern.nav": ["净值补缺", "南方官网"],
};

export const STATUS_META: Record<string, {label: string; tone: Tone; active?: boolean; attention?: boolean}> = {
  queued:        {label: "排队中",     tone: "active", active: true},
  running:       {label: "更新中",     tone: "active", active: true},
  cancelling:    {label: "取消中",     tone: "active", active: true},
  succeeded:     {label: "已补入",     tone: "ok"},
  no_change:     {label: "无新增",     tone: "muted"},
  partial:       {label: "部分完成",   tone: "warn",   attention: true},
  failed:        {label: "失败",       tone: "warn",   attention: true},
  quota_paused:  {label: "额度暂停",   tone: "warn",   attention: true},
  not_published: {label: "尚未发布",   tone: "muted"},
  incomplete:    {label: "未完成",     tone: "warn",   attention: true},
  cancelled:     {label: "已取消",     tone: "muted"},
  unconfirmed:   {label: "结果待确认", tone: "warn",   attention: true},
};

export const isActiveStatus = (st?: string | null) => Boolean(st && STATUS_META[st]?.active);
export const isAttentionStatus = (st?: string | null) => Boolean(st && STATUS_META[st]?.attention);
export const statusInfo = (st: string) => STATUS_META[st] ?? {label: st, tone: "muted" as Tone};

export function partLabel(key: string) {
  return PART_LABELS[key] ?? SOURCE_INFO[key]?.[0] ?? key;
}

export function formatSource(kind: string): [string, string] {
  if (SOURCE_INFO[kind]) return SOURCE_INFO[kind];
  if (PART_LABELS[kind]) return [PART_LABELS[kind], kind];
  return [kind, ""];
}

export function formatScope(scope: string): string {
  try {
    const data = JSON.parse(scope);
    if (!data || typeof data !== "object" || Array.isArray(data)) return scope;
    const parts: string[] = [];
    if (typeof data.start === "string" && typeof data.end === "string") {
      parts.push(data.start === data.end ? data.start : `${data.start} ~ ${data.end}`);
    } else if (typeof data.date === "string") {
      parts.push(data.date);
    } else if (typeof data.period === "string") {
      parts.push(data.period);
    } else if (typeof data.end === "string") {
      parts.push(`截至 ${data.end}`);
    }
    if (typeof data.page === "number") {
      parts.push(typeof data.pages === "number" && data.pages > 1 ? `第 ${data.page}/${data.pages} 页` : `第 ${data.page} 页`);
    }
    if (typeof data.metric === "string") parts.push(data.metric);
    if (typeof data.url === "string") parts.push("公告原文 PDF");
    if (parts.length) return parts.join(" · ");
    return Object.keys(data).length ? scope : "全量";
  } catch {
    return scope || "—";
  }
}

const bjStampFmt = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", hour12: false,
});

const bjDateFmt = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
});

export function beijingStamp(iso?: string | null): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  return Number.isNaN(dt.getTime()) ? iso : bjStampFmt.format(dt);
}

export function beijingToday(): string {
  return bjDateFmt.format(new Date());
}

export function durationText(createdAt?: string | null, updatedAt?: string | null, running?: boolean): string {
  if (running) return "进行中";
  if (!createdAt || !updatedAt) return "—";
  const ms = Date.parse(updatedAt) - Date.parse(createdAt);
  if (!Number.isFinite(ms) || ms < 0) return "—";
  const sec = Math.max(0, Math.round(ms / 1000));
  if (sec < 60) return `${sec}s`;
  const min = Math.floor(sec / 60);
  const rem = sec % 60;
  return rem ? `${min}m ${rem}s` : `${min}m`;
}

export function formatStorageGB(bytes: number): string {
  const gb = bytes / 1e9;
  if (gb === 0) return "0.00 GB";
  if (gb < 0.01) return gb.toFixed(4) + " GB";
  return gb.toFixed(2) + " GB";
}

export function certTone(status: string): Tone {
  if (status === "当前") return "ok";
  if (status === "额度用尽") return "warn";
  return "muted";
}

export interface CoverageChip {
  label: string;
  warn: boolean;
}

const FIN_KEYS = ["income", "balance", "cashflow", "pershareindex"] as const;

export function coverageChips(item: Model["Cache"]): CoverageChip[] {
  const cov = item.coverage;
  if (!Object.keys(cov).length) return [];
  const gapParts = new Set(item.gaps.map(g => g.part));
  const chips: CoverageChip[] = [];
  if (item.kind === "stock") {
    if (cov.price) chips.push({label: "行情", warn: gapParts.has("price")});
    if (cov.capital) chips.push({label: "股本", warn: gapParts.has("capital")});
    else if (gapParts.has("capital")) chips.push({label: "股本(缺)", warn: true});
    const finCount = FIN_KEYS.filter(k => cov[k]).length;
    if (finCount) {
      chips.push({label: `财报${finCount}表`, warn: FIN_KEYS.some(k => gapParts.has(k))});
    }
    if (cov.dividends) chips.push({label: "分红", warn: gapParts.has("dividends")});
    if (cov.product || cov.industry || cov.region) chips.push({label: "经营", warn: false});
    if (cov.peers || cov.industry_members) chips.push({label: "同行", warn: false});
  } else {
    if (cov.price) chips.push({label: "行情", warn: gapParts.has("price")});
    if (cov.shares) chips.push({label: "份额", warn: gapParts.has("shares")});
    if (cov.nav || cov.cumulative_nav) chips.push({label: "净值", warn: gapParts.has("nav") || gapParts.has("cumulative_nav")});
    if (cov.profile) chips.push({label: "档案", warn: false});
    if (cov.positions || cov.holders || cov.assets || cov.industries || cov.notice) {
      chips.push({label: "定期报告", warn: gapParts.has("notice")});
    }
  }
  return chips;
}

export function highlightText(text: string | null | undefined, query: string): ReactNode {
  const raw = text ?? "";
  const q = query.trim();
  if (!q || !raw) return raw;
  const lower = raw.toLowerCase();
  const needle = q.toLowerCase();
  const parts: ReactNode[] = [];
  let start = 0;
  let idx = lower.indexOf(needle, start);
  let key = 0;
  while (idx >= 0) {
    if (idx > start) parts.push(raw.slice(start, idx));
    parts.push(createElement("mark", {className: "dc-hl", key: key++}, raw.slice(idx, idx + q.length)));
    start = idx + q.length;
    idx = lower.indexOf(needle, start);
  }
  if (start < raw.length) parts.push(raw.slice(start));
  return parts.length ? parts : raw;
}
