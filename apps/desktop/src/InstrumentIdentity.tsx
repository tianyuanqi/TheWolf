import type { ReactNode } from "react";
import { createPortal } from "react-dom";
import type { Stock } from "./stockLookupClient";

export const stockName = (stock: Stock) => stock.name ?? stock.code;
export const exchanges = { SH: "上海证券交易所", SZ: "深圳证券交易所", BJ: "北京证券交易所" };
export type WatchActions = {
  favorites?: Stock[];
  favoriteDisabled: boolean;
  toggle: (stock: Stock) => void;
  select: (stock: Stock) => void;
};

export function InstrumentAction({ children }: { children: ReactNode }) {
  const slot = document.getElementById("sk-top-action");
  return slot && createPortal(children, slot);
}

export function Star({stock, selected, disabled, toggle, showLabel = false}: {
  stock: Stock; selected: boolean; disabled: boolean; toggle: () => void; showLabel?: boolean;
}) {
  const label = (selected ? "取消自选 " : "加入自选 ") + stockName(stock);
  return <button className={"sk-favorite" + (showLabel ? "" : " sk-favorite-icon")} type="button"
    aria-pressed={selected} aria-label={label} disabled={disabled} onClick={toggle}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.3.9-4.55 4.45 1.07 6.3L12 17.4l-5.62 2.95 1.07-6.3L2.9 9.6l6.3-.9z"/></svg>
    {showLabel && <span>{selected ? "已自选" : "加入自选"}</span>}
  </button>;
}

/** 股票和 ETF 共用页面身份、自选顺序和收藏动作。 */
export function InstrumentIdentity({ stock, subtitle, favorites, favoriteDisabled, toggle, select, children }:
  WatchActions & { stock: Stock; subtitle?: ReactNode; children?: ReactNode }) {
  const index = favorites?.findIndex(s => s.id === stock.id) ?? -1;
  const previous = index > 0 ? favorites?.[index - 1] : undefined;
  const next = index >= 0 ? favorites?.[index + 1] : undefined;
  return <div className="sk-identity" id="sk-identity">
    <div className="sk-identity-top"><div>
      <div className="sk-name-line"><h1>{stockName(stock)}</h1><code>{stock.code}</code>
        {favorites && <span className="sk-tag">{index < 0 ? "临时浏览" : "自选"}</span>}</div>
      <p className="sk-identity-subtitle">{subtitle ?? exchanges[stock.market]}</p>
    </div><div className="sk-identity-actions">
      <Star stock={stock} selected={index >= 0} disabled={favoriteDisabled} toggle={() => toggle(stock)} showLabel/>
      <div className="sk-stock-step">
        <button aria-label="上一只自选" disabled={!previous} onClick={() => previous && select(previous)}>‹</button>
        <button aria-label="下一只自选" disabled={!next} onClick={() => next && select(next)}>›</button>
      </div>
    </div></div>
    {children}
  </div>;
}
