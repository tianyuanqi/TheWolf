import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { init, use } from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, AxisPointerComponent, TooltipComponent, MarkLineComponent, GraphicComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { Theme } from './OverviewCharts';
import { placeEtfMarkers } from './etfFlowMarkers';
import { etfDate, etfViewNumber, etfScaledText, etfScaled } from './etfFlowDisplay';

use([BarChart, LineChart, GridComponent, AxisPointerComponent, TooltipComponent, MarkLineComponent, GraphicComponent, CanvasRenderer]);
export type EtfChartPoint = { date: string; bar: string | null; line: string | null; price?: string | null; delta?: string | null; amount?: string | null; turnover?: string | null; readout: () => ReactNode };
export type EtfChartMarker = { id: string; date: string; label: string; description?: string; detail: ReactNode };
const NO_MARKERS: EtfChartMarker[] = [];

/** 等本轮挂载完成后再画图。立即卸载或切换的旧视图不会创建再销毁两张画布。 */
function mountChart(draw: () => () => void) {
  let active = true;
  let release: (() => void) | undefined;
  queueMicrotask(() => { if (active) release = draw(); });
  return () => { active = false; release?.(); };
}

/** 仅把服务端的元/份换成亿用于坐标显示；不计算金额、累计或跨日差值。 */
export function EtfFlowChart({ points, theme, label, barLabel, lineLabel, markers = NO_MARKERS, single = false, neutralBars = false, readoutAction, subhead }: {
  points: EtfChartPoint[]; theme: Theme; label: string; barLabel: string; lineLabel: string;
  markers?: EtfChartMarker[]; single?: boolean; neutralBars?: boolean; readoutAction?: ReactNode; subhead?: ReactNode;
}) {
  const chartRef = useRef<ReturnType<typeof init> | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const [cursor, setCursor] = useState(points.length - 1);
  const cursorRef = useRef(cursor); cursorRef.current = cursor;
  const [markerId, setMarkerId] = useState<string>();
  const located = useMemo(() => placeEtfMarkers(points.map(point => point.date), markers), [points, markers]);
  const selectedMarker = located.find(item => item.marker.id === markerId);
  useEffect(() => setMarkerId(undefined), [points, markers]);
  useEffect(() => mountChart(() => {
    if (!host.current) return () => {};
    setCursor(points.length - 1);
    const style = getComputedStyle(host.current);
    const css = (name: string) => style.getPropertyValue('--' + name).trim();
    const axisText = { color: css('muted'), fontFamily: css('font'), fontSize: 11 };
    const chart = init(host.current, undefined, { renderer: 'canvas' });
    chartRef.current = chart;
    const category = { type: 'category', data: points.map(p => p.date), axisTick: { show: false },
      axisLine: { lineStyle: { color: css('line') } }, axisLabel: { ...axisText, hideOverlap: true, formatter: (date: string) => date.slice(5).replace('-', '/') } };
    // 保持设计稿的绘图区边距。大刻度只去掉多余的尾零，避免小数碰到画布边界。
    const tick = (value:number) => String(Number(value.toFixed(2)));
    const gridLines = { lineStyle: { color: css('line'), type: 'dashed' } };
    const bars = { type: 'bar', name: single ? neutralBars ? '成交额' : '份额增减' : '每日净申赎', xAxisIndex: single ? 1 : 0, yAxisIndex: single ? 1 : 0,
      barMaxWidth: single ? 9 : 10, data: points.map(p => ({ value: p.bar === null ? null : Number(p.bar) / 1e8,
        itemStyle: { color: css(neutralBars ? 'bar' : p.bar === null || Number(p.bar) === 0 ? 'flat' : Number(p.bar) < 0 ? 'down' : 'up') } })),
      ...(!single ? {markLine: {silent:true, symbol:'none',label:{show:false},data:[{yAxis:0}],lineStyle:{color:css('subtle'),width:1,type:'solid'}}} : {}) };
    const shares = { type: 'line', name: single ? '总份额' : '区间累计', yAxisIndex: single ? 0 : 1, connectNulls: false, showSymbol: false,
      lineStyle: { width: 2, color: css('accent') }, itemStyle: {color:css('accent')},
      data: points.map(p => p.line === null ? null : Number(p.line) / 1e8) };
    chart.setOption({ animation: false, textStyle: {fontFamily:css('font')},
      grid: single ? [{ top: 22, left: 76, right: 48, height: 121 }, { top: 206, left: 76, right: 48, bottom: 24 }]
        : { top: 16, left: 48, right: 48, bottom: 28 },
      tooltip:{trigger:'axis',confine:true,backgroundColor:css('surface'),borderColor:css('line'),textStyle:{color:css('text'),fontSize:12},formatter:(params:unknown)=>{
        const entries = Array.isArray(params) ? params : [params];
        const point = points[(entries[0] as {dataIndex?:number})?.dataIndex ?? -1];
        if (!point) return '';
        const escape = (value:string) => value.replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]!));
        const fields = single ? [
          ['总份额',etfViewNumber(point.line,1e8)+' 亿份',''],
          ['份额增减',etfScaledText(point.delta,'份'),etfScaled(point.delta,'份').tone],
          ['申购净流入（估算）',etfScaledText(point.amount,'元'),etfScaled(point.amount,'元').tone],
          ['收盘价',etfViewNumber(point.price)+' 元','etf-price-value'],
          ['成交额',etfViewNumber(point.turnover,1e8)+' 亿元','']
        ] : [['每日净申赎',etfViewNumber(point.bar,1e8)+' 亿元',''],['区间累计',etfViewNumber(point.line,1e8)+' 亿元','']];
        return `<div class="etf-chart-tooltip"><time class="numeric">${escape(etfDate(point.date))}</time>${fields.map(([name,value,color])=>`<div class="etf-tooltip-row"><span>${name}</span><strong class="numeric ${color}">${escape(value)}</strong></div>`).join('')}${single?'<small>份额变化 × 同日净值；负值为净赎回</small>':''}</div>`;
      }},
      axisPointer: { show: true, triggerTooltip: true, type: 'line', label: { show: false }, link: [{ xAxisIndex: 'all' }] },
      xAxis: single ? [{ ...category, axisLine:{show:false},axisLabel: { show: false } }, { ...category, gridIndex: 1 }] : category,
      yAxis: single ? [
        {type:'value',gridIndex:0,position:'left',scale:true,splitNumber:2,axisLabel:{...axisText,color:css('accent'),formatter:(value:number)=>value.toFixed(2)},splitLine:gridLines},
        {type:'value',gridIndex:1,position:'left',splitNumber:2,axisLabel:{...axisText,formatter:(value:number)=>neutralBars?value.toFixed(2):etfScaledText((value*1e8).toLocaleString('en-US',{useGrouping:false,maximumFractionDigits:20}),'份').replace('份','')},splitLine:gridLines},
        {type:'value',gridIndex:0,position:'right',scale:true,splitNumber:2,minInterval:.01,show:points.some(p=>p.price!=null),axisLabel:{...axisText,color:css('flow-price'),formatter:(value:number)=>value.toFixed(2)},splitLine:{show:false}}
      ] : [0,1].map(axis=>({type:'value',position:axis?'right':'left',splitNumber:4,axisLabel:{...axisText,formatter:tick},splitLine:{show:!axis,...gridLines}})),
      graphic:single?[
        {type:'text',top:0,left:0,style:{text:'总份额 · 亿份',fill:css('accent'),font:`11px ${css('font')}`}},
        {type:'text',top:0,right:0,style:{text:'收盘价 · 元',fill:css('flow-price'),font:`11px ${css('font')}`}}
      ]:[],
      series: single ? [shares, bars, { type: 'line', name: '收盘价', yAxisIndex: 2, connectNulls: false, showSymbol: false,
        lineStyle: { width: 2, color: css('flow-price') },itemStyle:{color:css('flow-price')},
        data: points.map(p => p.price == null ? null : Number(p.price)) }] : [bars, shares] });
    chart.on('updateAxisPointer', (event: unknown) => {
      const index = (event as { axesInfo?: { value?: unknown }[] }).axesInfo?.[0]?.value;
      if (typeof index === 'number' && Number.isInteger(index) && index >= 0 && index < points.length) setCursor(index);
    });
    const resize = new ResizeObserver(() => {
      if (chart.isDisposed()) return;
      if (host.current && (host.current.clientWidth !== chart.getWidth() || host.current.clientHeight !== chart.getHeight())) chart.resize();
    }); resize.observe(host.current);
    return () => { resize.disconnect(); chartRef.current = null; chart.dispose(); };
  }), [points, theme, barLabel, lineLabel, single, neutralBars]);
  const selected = points[Math.min(cursor, points.length - 1)];
  return <><div className={`etf-chart-frame ${single ? 'etf-single-frame' : ''}`}><div ref={host} className={single ? 'etf-single-chart etf-chart-single' : 'etf-chart'} role="region" tabIndex={0}
    aria-label={`${label}。左右键逐日查看，Home和End跳到首尾。`} onKeyDown={event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? points.length - 1
        : cursorRef.current + (event.key === 'ArrowLeft' ? -1 : 1);
      const index = Math.max(0, Math.min(points.length - 1, next));
      setCursor(index);
      chartRef.current?.dispatchAction({type:'showTip',seriesIndex:0,dataIndex:index});
    }} />{subhead && <div className="etf-single-subhead">{subhead}</div>}{located.length > 0 && <svg className="etf-chart-marker-lines" aria-hidden="true">
      {located.map(({ marker, position }) => <g key={marker.id}>
        <line x1={`${position * 100}%`} x2={`${position * 100}%`} y1="8" y2="100%" />
        <circle cx={`${position * 100}%`} cy="5" r="3" />
      </g>)}
    </svg>}</div>
    {located.length > 0 && <div className="etf-chart-marker-list" role="group" aria-label={`${label}图上标记`}>
      {located.map(({ marker, nonTrading }) => <button className="etf-text-button" key={marker.id} aria-pressed={markerId === marker.id}
        title={marker.description} aria-label={`${marker.date} · ${marker.label}${nonTrading ? '（非交易日）' : ''}${marker.description ? '：' + marker.description : ''}`}
        onClick={() => setMarkerId(marker.id)}>{marker.date} · {marker.label}{nonTrading ? '（非交易日）' : ''}</button>)}
    </div>}
    {selectedMarker && <div className="etf-marker-detail" role="region" aria-label="图上标记依据" aria-live="polite">
      <strong>{selectedMarker.marker.date} · {selectedMarker.marker.label}{selectedMarker.nonTrading ? '（非交易日，不对应交易数据点）' : ''}</strong>
      {selectedMarker.marker.detail}
    </div>}
    <div className={`etf-readout ${single ? 'etf-single-readout' : ''}`}>
      <div className="etf-readout-values" aria-live="off">
        {selected ? <><time className="numeric" dateTime={selected.date}>{etfDate(selected.date)}</time>{selected.readout()}</> : '—'}
      </div>
      {readoutAction}
    </div>
  </>;
}
