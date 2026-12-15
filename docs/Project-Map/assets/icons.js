"use strict";

// 地图、采集流程和溯源路径共用的内联 SVG。
const paths = {
  panel: '<rect x="3" y="4" width="18" height="16" rx="2.4"/><path d="M9 4v16"/>',
  tree: '<rect x="9" y="3" width="6" height="5" rx="1.3"/><rect x="2.5" y="16" width="6" height="5" rx="1.3"/><rect x="15.5" y="16" width="6" height="5" rx="1.3"/><path d="M12 8v4M5.5 16v-4h13v4"/>',
  db: '<ellipse cx="12" cy="5.8" rx="8" ry="3.2"/><path d="M4 5.8v12.4c0 1.76 3.58 3.2 8 3.2s8-1.44 8-3.2V5.8M4 12c0 1.76 3.58 3.2 8 3.2s8-1.44 8-3.2"/>',
  trace: '<circle cx="6" cy="18" r="2.8"/><circle cx="18" cy="6" r="2.8"/><path d="M8.8 18h8.7a3 3 0 0 0 0-6h-11a3 3 0 0 1 0-6h8.7"/>',
  lines: '<path d="M3.5 3.5v15.2a1.8 1.8 0 0 0 1.8 1.8h15.2M7 14l4-4 3.6 2.6L21 5.7"/>',
  flow: '<path d="M3 7h17l-4-4M21 17H4l4 4M7 11v2m5-3v4m5-3v2"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.4"/><path d="M16 16l5 5"/>',
  console: '<rect x="3" y="3.5" width="18" height="7" rx="2"/><rect x="3" y="13.5" width="18" height="7" rx="2"/><path d="M6.5 7h1m-1 10h1m4-10h5.5m-5.5 10h5.5"/>',
  chevron: '<path d="M9 5.5l6.5 6.5L9 18.5"/>',
  right: '<path d="M4 12h16m-6.5-6.5L20 12l-6.5 6.5"/>',
  book: '<path d="M12 6c-2-1.65-5-2.32-10-1.5v14c4-.69 7.8-.39 10 1.3 2.2-1.69 6-1.99 10-1.3v-14c-5-.82-8-.15-10 1.5Zm0 0v13.5"/>',
  moon: '<path d="M21 13.4A9.25 9.25 0 0 1 10.6 3 9.25 9.25 0 1 0 21 13.4Z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 1.8v2.1m0 16.2v2.1M1.8 12h2.1m16.2 0h2.1M4.8 4.8l1.5 1.5m11.4 11.4 1.5 1.5m0-14.4-1.5 1.5M6.3 17.7l-1.5 1.5"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  minus: '<path d="M5 12h14"/>',
  focus: '<path d="M8.5 3.5h-5v5m12-5h5v5m0 7v5h-5m-7 0h-5v-5"/>',
  unfit: '<path d="M3.5 8.5h5v-5m12 5h-5v-5m0 17v-5h5m-17 0h5v5"/>',
  candle: '<path d="M5 4v4m0 8v4m7-18v3m0 8v4m7-10v4m0 7v4"/><rect x="3" y="8" width="4" height="8" rx=".8"/><rect x="10" y="5" width="4" height="8" rx=".8"/><rect x="17" y="11" width="4" height="7" rx=".8"/>',
  bars: '<path d="M4 20V10m5.3 10V4m5.4 16v-7m5.3 7V7" stroke-width="2.5"/>',
  average: '<path d="M2 17c4-1 5-9 9-9s3 6 6.5 5S20 7 22 5M2 12c4-1 5-6.5 8.5-6.5M9 18.5c4-4 6 2 10-2"/>',
  pie: '<path d="M10 3a9 9 0 1 0 11 11H10V3ZM14 2.4V10h7.6A9 9 0 0 0 14 2.4Z"/>',
  refresh: '<path d="M3 11a9 9 0 0 1 15.5-5L21 8.5M21 3v5.5h-5.5M21 13a9 9 0 0 1-15.5 5L3 15.5M3 21v-5.5h5.5"/>',
  exchange: '<path d="M2.2 8 12 2.5 21.8 8H2.2ZM4 18.2h16M2 21h20M5 10.8v5M9.7 10.8v5m4.6-5v5m4.7-5v5"/>',
  check: '<path d="M12 2.1c2.8 2.2 5.3 3 8.1 3.6v5.8c0 5.4-3.9 8.2-8.1 10.3-4.2-2.1-8.1-4.9-8.1-10.3V5.7C6.7 5.1 9.2 4.3 12 2.1Z"/><path d="m8.4 11.9 2.4 2.4 4.9-5"/>',
  chart: '<rect x="2.6" y="4" width="18.8" height="16" rx="2.4"/><path d="m6 15 4-4 3.2 2.4L18.5 8"/>',
  report: '<path d="M13 2.8H6A1.6 1.6 0 0 0 4.4 4.4v15.2A1.6 1.6 0 0 0 6 21.2h12a1.6 1.6 0 0 0 1.6-1.6V9.4L13 2.8Zm0 0v6.6h6.6M8 13h8m-8 4h5"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2.2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h2m4 0h2m-8 3h2"/>',
  calc: '<rect x="4.4" y="2.3" width="15.2" height="19.4" rx="2.2"/><path d="M8 7h8m-8 5h.1m4 0h.1m3.9 0h.1m-8.2 4h.1m4 0h.1m3.9 0h.1"/>',
  menu: '<path d="M3 5h18M3 12h18M3 19h18"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  download: '<path d="M12 2v13m-5-5 5 5 5-5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
  history: '<path d="M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2"/>',
  terminal: '<path d="M4 6l6 6-6 6m9 0h7"/>',
  list: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14.5h18M10 9v11"/>',
  send: '<path d="M21 3 10.6 13.4M21 3 14.7 21 10.5 13.5 3 9.2Z"/>',
  filecheck: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z M14 3v6h6 M8.5 14l2.4 2.4 4.8-4.8"/>',
  time: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  error: '<path d="m10.2 4.1-8 13.8a2 2 0 0 0 1.8 3h16a2 2 0 0 0 1.8-3l-8-13.8a2.1 2.1 0 0 0-3.6 0ZM12 9v4m0 4v.1"/>',
  skip: '<circle cx="12" cy="12" r="9"/><path d="m8 12 2.6 2.6L16.5 9"/>',
  minusCircle: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
};
const wolf = '<svg viewBox="0 0 36 36" class="wm-logo" fill="currentColor" aria-hidden="true"><path d="M1.6 2.8 11 8.2l7-2.5 7 2.5 9.4-5.4L31 19.7 18 33.4 5 19.7ZM6.9 9.5l3.8 8.2 5 2.1L13 14Zm22.2 0L23 14l-2.7 5.8 5-2.1ZM14.3 23.4 18 28.6l3.7-5.2-3.7 1Z" fill-rule="evenodd"/></svg>';

const palette = ["blue", "teal", "violet", "amber"];
const art = {
  "price-screen": "chart", "fund-screen": "bars", "donut-screen": "pie",
  "table-screen": "console", "lookup-screen": "search"
};

function icon(key) {
  if (key === "wolf") return wolf;
  const path = paths[art[key] || key] || paths.lines;
  return `<svg class="wm-i" viewBox="0 0 24 24" aria-hidden="true">${path}</svg>`;
}

function glyph(key, color) {
  return `<span class="wm-glyph" style="--tone:var(--wm-${color})">${icon(key)}</span>`;
}
