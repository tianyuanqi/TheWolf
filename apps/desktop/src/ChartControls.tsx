import { useEffect, useRef } from "react";
import { MA_PERIODS, percentDisplay } from "./indexCalculationTypes";

export function changeText(value: string | null | undefined) {
  if (value == null) return { text: "—", color: "flat" };
  const pct = percentDisplay(value);
  return { text: pct.text.replace(/^-/, "−"), color: pct.className.replace(/^m-/, "") };
}

export function Sparkline({ values, color, label }: {values: (number | null)[]; color: string; label: string}) {
  const known = values.filter((v): v is number => v != null && Number.isFinite(v));
  const low = Math.min(...known), height = Math.max(...known) - low || 1;
  if (!known.length) return null;
  const path = values.map((v, i) => v == null ? "" :
    (i === 0 || values[i - 1] == null ? "M" : "L") + (2 + i / Math.max(1, values.length - 1) * 116).toFixed(2)
      + "," + (29 - (v - low) / height * 25).toFixed(2)).join("");
  return <svg className="sparkline" viewBox="0 0 120 32" role="img" aria-label={label}>
    <path d="M2 29H118" stroke="var(--line)" fill="none"/>
    <path d={path} stroke={`var(--${color})`} strokeWidth="1.5" strokeLinejoin="round" fill="none" vectorEffect="non-scaling-stroke"/>
  </svg>;
}

export type AverageGroup = { label: string; selected: number[]; toggle: (period: number) => void; enabled: (period: number) => boolean };
export function AverageSettings({ unit, groups }: { unit: string; groups: AverageGroup[] }) {
  const settings = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function pointer(event: PointerEvent) {
      const el = settings.current;
      if (el?.open && !el.contains(event.target as Node)) el.open = false;
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape" && settings.current?.open) {
        settings.current.open = false;
        settings.current.querySelector("summary")?.focus();
      }
    }
    document.addEventListener("pointerdown", pointer);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", pointer); document.removeEventListener("keydown", escape); };
  }, []);
  return <details className="ma-settings" ref={settings}>
    <summary>均线设置<span className="ma-settings-chevron" aria-hidden="true"/></summary>
    <div className="ma-settings-panel">
      <div className="ma-settings-heading"><span>勾选要显示的均线</span>
        <button onClick={() => { settings.current!.open = false; settings.current!.querySelector("summary")?.focus(); }}>收起</button>
      </div>
      <div className="ma-settings-groups">{groups.map(({label, selected, enabled, toggle}) =>
        <fieldset key={label}><legend>{label}均线</legend><div className="ma-controls">{MA_PERIODS.map(period => {
          const available = enabled(period);
          return <label key={period} className={"ma-" + period + (available ? "" : " disabled")}>
            <input type="checkbox" aria-label={`${label} MA${period}${unit}`} disabled={!available}
              checked={available && selected.includes(period)} onChange={() => toggle(period)}/>
            <i aria-hidden="true"/>MA{period}{unit}</label>;
        })}</div></fieldset>)}</div>
    </div>
  </details>;
}

export function toggled(previous: number[], period: number): number[] {
  return MA_PERIODS.filter(item => previous.includes(item) !== (item === period));
}
