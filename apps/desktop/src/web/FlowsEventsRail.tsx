import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ActionDialog } from "../Workspace";
import { api, message, type Model, type useRead } from "./client";
import type { MarketEvent } from "./flowsView";
import type { Dates } from "./overviewView";
import { ReadState } from "./shared";

const tags = ["政策/会议", "汇金/官方", "监管规则", "市场观察", "其他"] as const;
type Props = {
  result: ReturnType<typeof useRead<"/api/market-events">>;
  visible: Dates; asOf: string | null; pinned?: string; locate: (date: string | null) => void;
  detail?: string; setDetail: (date?: string) => void;
};

function TradingDate({item}: {item: MarketEvent}) {
  if (!item.trading_date) return <span>—</span>;
  return item.shifted ? <span className="ff-event-offday">休市 · 顺延至 {item.trading_date}</span>
    : <span>对应交易日 {item.trading_date}</span>;
}

function EventLink({item}: {item: MarketEvent}) {
  return item.url ? <a className="ff-event-link" href={item.url} target="_blank" rel="noreferrer">查看原文 ↗</a>
    : <span>无链接</span>;
}

function EventEditor({item, initial, save, remove, close, busy, error}: {
  item: MarketEvent | null; initial: string; save: (body: Model["NewEvent"]) => void;
  remove: (event: MarketEvent) => void; close: () => void; busy: boolean; error: string;
}) {
  const title = item ? "编辑政策 / 新闻大事" : "记录政策 / 新闻大事";
  const [tag, setTag] = useState<MarketEvent["tag"]>(item?.tag ?? "政策/会议");
  const [invalid, setInvalid] = useState("");
  return <ActionDialog className="ff-dialog ff-dialog-sm" label={title} close={close}>
    <header className="ff-dialog-head"><h2>{title}</h2><button className="outline-button" onClick={close}>取消</button></header>
    <form id="event-form" onSubmit={e => {
      e.preventDefault();
      const form = new FormData(e.currentTarget);
      const get = (key: string) => String(form.get(key) ?? "").trim();
      const url = get("url");
      if (!get("title")) return setInvalid("请填写标题");
      if (url && (!/^https?:\/\//i.test(url) || !URL.canParse(url) || /\s/.test(url))) {
        return setInvalid("原文链接须以 http:// 或 https:// 开头");
      }
      setInvalid("");
      save({event_date: get("date"), title: get("title"), tag, note: get("note") || null, url: url || null,
        starred: form.has("starred")});
    }}>
      <div className="ff-dialog-body ff-form">
        <div className="ff-form-row">
          <label className="ff-field">日期（必填）<input id="ev-date" name="date" type="date" required defaultValue={item?.event_date ?? initial}/></label>
          <label className="ff-field">来源类型（客观分类，选填）
            <select id="ev-tag" value={tag} onChange={e => setTag(tags[e.target.selectedIndex])}>
              {tags.map(t => <option key={t}>{t}</option>)}
            </select>
          </label>
        </div>
        <label className="ff-field">标题（必填）<input id="ev-title" name="title" defaultValue={item?.title} required maxLength={60}/></label>
        <label className="ff-field">原文链接（选填，http/https）
          <input type="url" id="ev-url" name="url" defaultValue={item?.url ?? ""} placeholder="https://…"/></label>
        <label className="ff-field">备注（选填）<textarea id="ev-note" name="note" defaultValue={item?.note ?? ""}
          placeholder="记录关键表态摘录或个人观察要点…"/></label>
        <label className="anchor-sync-label"><input type="checkbox" name="starred" defaultChecked={item?.starred}/>事后复盘标星（★）</label>
        {(invalid || error) && <p role="alert">{invalid || error}</p>}
      </div>
      <footer className="ff-dialog-foot">
        {item && <button type="button" className="ff-danger-btn" disabled={busy} onClick={() => remove(item)}>删除此条</button>}
        <div className="ff-dialog-actions">
          <button className="outline-button" type="button" onClick={close}>取消</button>
          <button className="popover-primary-btn" disabled={busy}>保存大事记</button>
        </div>
      </footer>
    </form>
  </ActionDialog>;
}

/** 年份按原发布日期筛，图区间按服务给出的交易日筛。图上标点始终能跨年定位到原记录。 */
export function FlowsEventsRail({result, visible, asOf, pinned, locate, detail, setDetail}: Props) {
  const today = new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Shanghai"}).format(new Date());
  const [chosenYear, chooseYear] = useState<number>();
  const year = chosenYear ?? result.data?.years[0] ?? Number((asOf ?? today).slice(0, 4));
  const [tag, setTag] = useState("");
  const [starred, onlyStars] = useState(false);
  const [inWindow, setInWindow] = useState(false);
  const [month, focusMonth] = useState("");
  const [editor, edit] = useState<MarketEvent | null>();
  const [deleted, setDeleted] = useState<MarketEvent>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const feed = useRef<HTMLDivElement>(null);
  const scrollLock = useRef(0);
  const [target, setTarget] = useState<MarketEvent>();
  const all = result.data?.events ?? [];
  const list = all.filter(e => Number(e.event_date.slice(0, 4)) === year && (!tag || e.tag === tag)
    && (!starred || e.starred) && (!inWindow || e.trading_date && e.trading_date >= visible.start && e.trading_date <= visible.end));
  const groups = new Map<string, MarketEvent[]>();
  for (const item of list) {
    const ym = item.event_date.slice(0, 7);
    if (!groups.has(ym)) groups.set(ym, []);
    groups.get(ym)!.push(item);
  }
  const active = groups.has(month) ? month : list[0]?.event_date.slice(0, 7);
  const related = detail ? all.filter(e => e.trading_date === detail) : [];

  function reset() {
    focusMonth("");
    if (feed.current) feed.current.scrollTop = 0;
  }
  function scrollToCard(ym: string, card?: HTMLElement) {
    const root = feed.current;
    const group = root?.querySelector<HTMLElement>(`[data-group-ym="${ym}"]`);
    if (!root || !group) return;
    focusMonth(ym);
    scrollLock.current = performance.now() + 700;
    const el = card ?? group;
    root.scrollTo({top: el.getBoundingClientRect().top - root.getBoundingClientRect().top + root.scrollTop - 4, behavior: "smooth"});
    const first = card ?? group.querySelector(".ff-event-card");
    first?.animate([{boxShadow: "0 0 0 2px var(--accent)"}, {boxShadow: "none"}], 850);
  }
  function followScroll() {
    const el = feed.current;
    if (!el || performance.now() < scrollLock.current) return;
    const sections = [...el.querySelectorAll<HTMLElement>(".ff-month-group")];
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight < 2;
    const found = bottom ? sections.at(-1) : sections.filter(g => g.offsetTop <= el.scrollTop + 34).at(-1);
    focusMonth(found?.dataset.groupYm ?? "");
  }
  function reveal(item: MarketEvent) {
    chooseYear(Number(item.event_date.slice(0, 4)));
    if (tag && tag !== item.tag) setTag("");
    if (!item.starred) onlyStars(false);
    if (!item.trading_date || item.trading_date < visible.start || item.trading_date > visible.end) setInWindow(false);
    setTarget(item);
  }
  useEffect(() => {
    if (detail && related[0]) reveal(related[0]);
  }, [detail]);
  useLayoutEffect(() => {
    if (!target) return;
    const card = feed.current?.querySelector<HTMLElement>(`[data-jump-event="${target.event_id}"]`);
    if (card) {
      scrollToCard(target.event_date.slice(0, 7), card);
      setTarget(undefined);
    }
  }, [target, result.data]);
  useEffect(() => {
    if (!deleted) return;
    const timer = setTimeout(() => setDeleted(undefined), 5000);
    return () => clearTimeout(timer);
  }, [deleted]);

  async function change(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
      result.reload();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function close() { setDetail(); edit(undefined); setError(""); }
  function remove(item: MarketEvent) {
    change(async () => {
      const response = await api.deleteEvent(item.event_id);
      setDeleted(response.deleted);
      close();
    });
  }
  function actions(item: MarketEvent) {
    return <span className="ff-event-ops">
      <button className={"ff-icon-btn star-btn" + (item.starred ? " on" : "")} aria-pressed={item.starred}
        title={item.starred ? "取消复盘标星" : "复盘标星"} disabled={busy} onClick={() => change(async () => {
          await api.editEvent(item.event_id, {starred: !item.starred});
        })}>{item.starred ? "★" : "☆"}</button>
      <button className="ff-icon-btn" disabled={busy} onClick={() => {close(); edit(item);}}>编辑</button>
      <button className="ff-icon-btn" disabled={busy} onClick={() => remove(item)}>删除</button>
    </span>;
  }

  return <aside className="ff-events-column" aria-labelledby="events-title">
    <header className="ff-ev-col-head">
      <h2 id="events-title">政策与新闻大事记 <span className="rail-sub">{year}年 · {list.length} 条</span></h2>
      <button className="popover-primary-btn" onClick={() => {setError(""); edit(null);}}>+ 记大事</button>
    </header>
    <div className="ff-tag-filters" role="group" aria-label="按来源类型筛选大事记">
      {["", ...tags.slice(0, 4)].map(t => <button className="ff-tag-pill" key={t} aria-pressed={tag === t}
        onClick={() => {setTag(t); reset();}}>{t || "全部"}</button>)}
      <button className="ff-tag-pill ff-star-pill" aria-pressed={starred} onClick={() => {onlyStars(!starred); reset();}}>★ 仅标星</button>
    </div>
    <div className="ff-year-box">
      <div className="ff-year-nav">
        <div className="ff-year-title">
          <span className="numeric">{year} 年</span>
          <span className="ff-year-legend"><span><i className="ff-dot-star"/>含标星</span><span><i className="ff-dot-plain"/>有记录</span></span>
        </div>
        <div className="ff-cal-nav-btns">
          <button className="ff-cal-btn" aria-label="上一年" onClick={() => {chooseYear(year - 1); reset();}}>◀</button>
          <button className="ff-cal-btn" onClick={() => {chooseYear(undefined); reset();}}>最新</button>
          <button className="ff-cal-btn" aria-label="下一年" onClick={() => {chooseYear(year + 1); reset();}}>▶</button>
        </div>
      </div>
      <div className="ff-month-grid" role="group" aria-label="年度月份索引">
        {Array.from({length: 12}, (_, i) => {
          const ym = year + "-" + String(i + 1).padStart(2, "0");
          const entries = groups.get(ym);
          const hasStar = entries?.some(e => e.starred);
          const classes = (entries ? " has-event" : " empty") + (hasStar ? " has-star" : "") + (active === ym ? " active" : "");
          return <button key={ym} data-month-ym={ym} className={"ff-month-cell numeric" + classes} aria-pressed={active === ym}
            title={entries?.map(e => e.event_date + " " + e.title).join("\n")} disabled={!entries} onClick={() => scrollToCard(ym)}>
            {i + 1}月{entries && <i className={hasStar ? "ff-dot-star" : "ff-dot-plain"}/>}
          </button>;
        })}
      </div>
    </div>
    <div className="ff-event-feed-head">
      <span>倒序时间轴 · 点月跳转 · 滑动联动</span>
      <div className="rail-seg" role="group" aria-label="时间范围">
        <button aria-pressed={!inWindow} onClick={() => {setInWindow(false); reset();}}>全年</button>
        <button aria-pressed={inWindow} onClick={() => {setInWindow(true); reset();}}>图区间</button>
      </div>
    </div>
    <div className="ff-event-feed" id="event-list" ref={feed} onScroll={followScroll}
      onWheel={() => scrollLock.current = 0} onTouchStart={() => scrollLock.current = 0} onPointerDown={() => scrollLock.current = 0}>
      <ReadState result={result}/>
      {error && editor === undefined && !detail && <p role="alert">{error}</p>}
      {result.data && !list.length && <div className="ff-event-empty">当前筛选条件下暂无记录，点右上角「+ 记大事」录入</div>}
      {[...groups].map(([ym, items]) => <section className="ff-month-group" data-group-ym={ym} key={ym} aria-label={ym + " 大事记"}>
        <div className="ff-month-heading numeric">
          <span>{Number(ym.slice(5))}月</span><small>{items.length} 条</small><span className="ff-month-heading-line"/>
        </div>
        <div className="ff-month-cards">{items.map(item => <article data-jump-event={item.event_id} key={item.event_id}
          className={"ff-event-card" + (item.starred ? " starred" : "") + (item.trading_date === pinned ? " active" : "")}
          onClick={e => {if (!(e.target instanceof Element && e.target.closest("a,button"))) locate(item.trading_date);}}>
          <div className="ff-event-top">
            <span className="ff-event-date numeric">{item.event_date}</span><span className="ff-event-tag">{item.tag}</span>{actions(item)}
          </div>
          <button className="ff-event-title" onClick={() => locate(item.trading_date)}>{item.title}</button>
          {item.note && <div className="ff-event-note">{item.note}</div>}
          <div className="ff-event-foot"><TradingDate item={item}/><EventLink item={item}/></div>
        </article>)}</div>
      </section>)}
    </div>
    <div className="nt-foot-note"><span>全市场共用 · 休市自动顺延</span>{active && <span>当前浏览 {year}年{Number(active.slice(5))}月</span>}</div>
    {editor !== undefined && <EventEditor item={editor} initial={pinned ?? asOf ?? today} {...{close, busy, error, remove}}
      save={body => change(async () => {
        const saved = editor ? await api.editEvent(editor.event_id, body) : await api.newEvent(body);
        close();
        reveal(saved);
      })}/>}
    {detail && <ActionDialog label="大事记详情" className="ff-dialog ff-dialog-sm" close={close}>
      <header className="ff-dialog-head"><h2>{detail} 关联大事（{related.length} 条）</h2><button className="outline-button" onClick={close}>关闭</button></header>
      <div className="ff-dialog-body">
        {error && <p role="alert">{error}</p>}
        {related.map(item => <article className="ff-event-detail" key={item.event_id}>
          <div className="ff-ev-detail-meta"><strong>{item.event_date}</strong><span className="ff-event-tag">{item.tag}</span>
            <TradingDate item={item}/>{actions(item)}</div>
          <h3 className="ff-ev-detail-title">{item.title}</h3>{item.note && <p className="ff-ev-detail-note">{item.note}</p>}
          <EventLink item={item}/>
        </article>)}
      </div>
    </ActionDialog>}
    {deleted && <div className="toast ff-delete-toast" role="status">
      <span>已删除「{deleted.title.slice(0, 16)}{deleted.title.length > 16 && "…"}」</span>
      <button className="ff-toast-undo" disabled={busy} onClick={() => change(async () => {
        const {event_date, tag, title, url, note, starred} = deleted;
        const restored = await api.newEvent({event_date, tag, title, url, note, starred});
        setDeleted(undefined);
        reveal(restored);
      })}>撤销</button>
    </div>}
  </aside>;
}
