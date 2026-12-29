import { useEffect, type ReactNode } from "react";
import type { Model, Period } from "./client";
import { num } from "./shared";
import {
  amount, flow, percent, periods, periodUnit, slots, slotNames, tone,
  type ChartRow, type Dates, type Slot,
} from "./overviewView";

export type Save = (change: Model["AnchorInput"]) => void;

/** 浮层靠近屏幕边缘时只平移面板，按钮和图表位置不变。 */
function position(el: HTMLDetailsElement) {
  if (!el.open) return;
  const panel = el.querySelector<HTMLElement>(".tool-popover-panel, .ma-settings-panel")!;
  panel.style.setProperty("--ma-panel-shift", "0px");
  const box = panel.getBoundingClientRect();
  const shift = Math.max(12 - box.left, Math.min(0, document.documentElement.clientWidth - 12 - box.right));
  panel.style.setProperty("--ma-panel-shift", shift + "px");
}

export function useToolbar() {
  useEffect(() => {
    const current = () => document.querySelector<HTMLDetailsElement>(".cockpit-toolbar details[open]");
    const closeOutside = (e: Event) => {
      const panel = current();
      if (panel && e.target instanceof Node && !panel.contains(e.target)) panel.open = false;
    };
    const resize = () => {
      const panel = current();
      if (panel) position(panel);
    };
    document.addEventListener("click", closeOutside);
    document.addEventListener("focusin", closeOutside);
    window.addEventListener("resize", resize);
    return () => {
      document.removeEventListener("click", closeOutside);
      document.removeEventListener("focusin", closeOutside);
      window.removeEventListener("resize", resize);
    };
  }, []);
}

function collapse(button: HTMLButtonElement) {
  const popover = button.closest("details")!;
  popover.open = false;
  popover.querySelector("summary")?.focus({preventScroll: true});
}

function Heading({children, ma = false}: {children: ReactNode; ma?: boolean}) {
  return <div className={ma ? "ma-settings-heading" : "popover-head"}>
    <span>{children}</span><button type="button" onClick={e => collapse(e.currentTarget)}>收起</button>
  </div>;
}

export function RangeControls({preset, dates, all, apply, choose}: {
  preset: number | null; dates: Dates; all: Dates; apply: (dates: Dates) => boolean; choose: (n: number) => void;
}) {
  return <div className="range-group" id="range-control" role="group" aria-label="图表显示范围">
    {[1, 3, 6, 12].map(n => <button key={n} data-range={n} aria-pressed={preset === n}
      onClick={() => choose(n)}>{n === 12 ? "1年" : n + "月"}</button>)}
    <details id="range-popover" name="ov-tool" className={"tool-popover" + (preset ? "" : " has-active")}
      onToggle={e => position(e.currentTarget)}>
      <summary id="range-custom-label" title={preset ? "手动选择图表起止日期" : `当前自选区间：${dates.start} 至 ${dates.end}`}>自选 ▾</summary>
      <form className="tool-popover-panel align-left" key={dates.start + dates.end} noValidate onSubmit={e => {
        e.preventDefault();
        const values = new FormData(e.currentTarget);
        if (apply({start: String(values.get("start")), end: String(values.get("end"))})) {
          e.currentTarget.closest("details")!.open = false;
        }
      }}>
        <Heading>手动选择图表区间</Heading>
        <div className="popover-date-row">
          <input type="date" id="range-start" name="start" aria-label="开始日期" min={all.start} max={all.end} defaultValue={dates.start}/>
          <span>—</span>
          <input type="date" id="range-end" name="end" aria-label="结束日期" min={all.start} max={all.end} defaultValue={dates.end}/>
        </div>
        <div className="popover-actions">
          <button type="button" className="outline-button" id="range-all-btn" onClick={e => {
            if (apply(all)) collapse(e.currentTarget);
          }}>全部历史</button>
          <button type="submit" className="popover-primary-btn" id="apply-range">应用区间</button>
        </div>
      </form>
    </details>
  </div>;
}

export function AnchorControls({sid, anchors, save, saving}: {
  sid: string; anchors: Model["Anchors"]; save: Save; saving: boolean;
}) {
  const {sync} = anchors;
  const item = anchors.items[sid];
  const count = slots.filter(slot => item[`${slot}_date`]).length;
  return <details id="anchor-popover" name="ov-tool" className={"tool-popover" + (count ? " has-active" : "")}
    onToggle={e => position(e.currentTarget)}>
    <summary id="anchor-summary-label">{count ? `锚点 (${count}) ▾` : "锚点 ▾"}</summary>
    <div className="tool-popover-panel">
      <Heading>基准锚点（取当日收盘价）</Heading>
      {slots.map(slot => {
        const date = item[`${slot}_date`], base = item[`${slot}_close`], change = item[`${slot}_return_pct`];
        return <div className="anchor-pop-row" key={slot}>
          <div className="anchor-pop-top">
            <span className="anchor-pop-title"><i className={"anchor-dot anchor-dot-" + slot}/>
              {slot === "low" ? "起点（低点）" : "高点（顶点）"}</span>
            <strong className="numeric" id={`pop-${slot}-return`}>
              {!date ? "未设置" : base == null ? "无收盘价" : <>收 {num(base)} · <span className={tone(change)}>{percent(change)}</span></>}
            </strong>
          </div>
          <div className="anchor-pop-controls">
            <input type="date" id={`pop-${slot}-date`} aria-label={slotNames[slot] + "交易日"}
              disabled={saving} value={date ?? ""} onChange={e => {
                if (!e.target.validity.badInput) save({sid, sync, slot, date: e.target.value || null});
              }}/>
            <button className="anchor-pop-clear" id={`pop-${slot}-clear`} disabled={saving || !date}
              onClick={() => save({sid, sync, slot, date: null})}>清除</button>
          </div>
        </div>;
      })}
      <label className="anchor-sync-label"><input type="checkbox" id="anchor-sync-all"
        checked={sync} disabled={saving} onChange={e => save({sync: e.target.checked})}/>同步到其他指数</label>
      <p className="popover-hint">单击主图任意交易日锁定后可一键设为起点或高点。</p>
    </div>
  </details>;
}

export type Averages = {price: number[]; mid: number[]};
export function AverageControls({period, volume, chosen, available, change}: {
  period: Period; volume: boolean; chosen: Averages; available: Averages; change: (next: Averages) => void;
}) {
  const unit = periodUnit[period];
  const kinds = {price: "价格", mid: volume ? "成交量" : "成交额"};
  return <details name="ov-tool" className="ma-settings" onToggle={e => position(e.currentTarget)}>
    <summary>均线设置<span className="ma-settings-chevron" aria-hidden="true"/></summary>
    <div className="ma-settings-panel">
      <Heading ma>勾选要显示的均线</Heading>
      <div className="ma-settings-groups">{(["price", "mid"] as const).map(kind =>
        <fieldset key={kind}>
          <legend>{kinds[kind]}均线</legend>
          <div className="ma-controls">{periods.map(n => {
            const enabled = available[kind].includes(n);
            const label = `MA${n}${unit}`;
            return <label key={n} className={`ma-${n}` + (enabled ? "" : " disabled")}
              title={enabled ? `含当前周期的${n}${unit}简单移动平均` : `样本不足：需要${n}个${unit}周期`}>
              <input type="checkbox" data-ma={n} aria-label={kinds[kind] + " " + label}
                checked={enabled && chosen[kind].includes(n)} disabled={!enabled} onChange={e => {
                  const selected = e.target.checked ? [...chosen[kind], n] : chosen[kind].filter(k => k !== n);
                  change({...chosen, [kind]: selected});
                }}/>
              <i aria-hidden="true"/>{label}
            </label>;
          })}</div>
        </fieldset>)}
      </div>
    </div>
  </details>;
}

export function Readout({row, pinned, saving, setAnchor, unlock, ma, period, volume}: {
  row?: ChartRow; pinned: boolean; saving: boolean; setAnchor: (slot: Slot) => void;
  unlock: () => void; ma: Averages; period: Period; volume: boolean;
}) {
  const bar = row?.bar;
  function values(list: number[], averages?: Model["IndexBar"]["averages"], divisor = 1) {
    return list.map(n => {
      const value = averages?.[n];
      return <span key={n} className={"ma-value ma-" + n} data-ma-value={n}>
        MA{n}{periodUnit[period]} {value == null ? "—" : num(Number(value) / divisor)}
      </span>;
    });
  }
  return <>
    <div className="pin-bar" id="pin-bar" role="status" data-pinned={pinned}>
      {!bar ? "—" : <>
        <div className="pin-bar-info numeric">
          {pinned ? <span className="pin-tag">● 已锁定 {bar.date}</span> : <span className="pin-date-muted">{bar.date}</span>}
          <span>收 <strong>{num(bar.close)}</strong> <b className={tone(bar.change_pct)}>{percent(bar.change_pct)}</b></span>
          <span>全市场 <strong>{amount(row.amount)}</strong></span>
          <span>国家队 <strong className={tone(row.flow)}>{flow(row.flow)}</strong></span>
        </div>
        {pinned ? <div className="pin-bar-actions">
          {slots.map(slot => <button key={slot} className="pin-btn" disabled={saving}
            onClick={() => setAnchor(slot)}>设为{slotNames[slot]}</button>)}
          <button className="pin-btn-ghost" onClick={unlock}>解锁 (Esc)</button>
        </div> : <span className="pin-idle-hint">单击图中任意交易日锁定</span>}
      </>}
    </div>
    <div className="ov-ma-strip" id="overview-ma-readout" aria-live="off">
      {bar && <>
        <span className="ma-values">{values(ma.price, bar.averages)}</span>
        <span className="ma-values"><b>{volume ? "成交量" : "成交额"}({row.unit})</b>
          {values(ma.mid, row.averages, row.divisor)}</span>
      </>}
    </div>
  </>;
}
