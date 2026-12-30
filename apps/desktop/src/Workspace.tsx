import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { JobStatusPill } from "./web/Jobs";

const names = { overview: "行情总览", "fund-flows": "大资金动向", "stock-query": "标的查询", "data-console": "数据控制台" };
export type Page = keyof typeof names;
type Link = [Page, string];
const research: Link[] = [
  ["overview", "M3 14l5-5 4 3 6-8M15 4h3v3"],
  ["fund-flows", "M4 5v14h16M8 15V9m5 6V5m5 10v-4"],
  ["stock-query", "M16 16l5 5M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0"],
];
const display = createContext<{
  theme: "light" | "dark"; notes: boolean;
  navToggle?: ReactNode; notesToggle?: ReactNode; themeToggle?: ReactNode; jobPill?: ReactNode;
}>({theme: "light", notes: false});
export const useDisplay = () => useContext(display);

function observeVisibility(refresh: () => void) {
  document.addEventListener("visibilitychange", refresh);
  return () => document.removeEventListener("visibilitychange", refresh);
}

/** 仅暂停隐藏页的本地读取。回到前台后重新读库，已经受理的任务仍由后台执行。 */
export function usePageVisible() {
  return useSyncExternalStore(observeVisibility, () => !document.hidden);
}

export function RefreshIcon() {
  return <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M16 7A6 6 0 1 0 16 13M16 3v4h-4"/></svg>;
}

export function Workspace({ page, navigate, children }: { page: Page; navigate: (next: Page) => void; children: ReactNode }) {
  const [dark, setDark] = useState(() => localStorage.getItem("thewolf.theme") === "dark");
  const [notes, setNotes] = useState<Page>();
  const [menu, setMenu] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const overview = page === "overview", stock = page === "stock-query", consolePage = page === "data-console";
  const flows = page === "fund-flows";
  const heading = names[page], target = stock ? "sk-main" : consolePage ? "dc-main" : "main";
  const Shell = stock || consolePage ? "div" : "main";
  const theme = dark ? "dark" : "light";

  useLayoutEffect(() => {
    document.body.dataset.page = page;
    if (stock) document.body.dataset.sketch = "stock-query-v1";
    else delete document.body.dataset.sketch;
    document.title = heading + " · TheWolf";
    setNotes(undefined);
    setMenu(false);
    window.scrollTo(0, 0);
  }, [page, heading, stock]);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("thewolf.theme", theme);
  }, [theme]);
  useEffect(() => {
    if (!menu) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setMenu(false); trigger.current?.focus(); }
    };
    document.body.classList.add("nav-open");
    document.addEventListener("keydown", escape);
    return () => { document.body.classList.remove("nav-open"); document.removeEventListener("keydown", escape); };
  }, [menu]);

  const go = (next: Page) => (event: React.MouseEvent) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    setMenu(false);
    navigate(next);
  };
  const link = ([id, path]: Link) => <a key={id} href={"/?page=" + id} onClick={go(id)}
    aria-current={page === id ? "page" : undefined}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d={path}/></svg><span>{names[id]}</span>{page === id && <i aria-hidden="true"/>}
  </a>;
  const navToggle = <button ref={trigger} id="nav-toggle" className="mobile-toggle" aria-controls="site-nav"
    aria-expanded={menu} aria-label="展开或收起导航" onClick={() => setMenu(value => !value)}>☰</button>;
  const notesToggle = <label className="switch-label"><input id={stock ? "sk-notes-toggle" : consolePage ? "dc-notes" : "notes-toggle"}
    type="checkbox" role="switch" checked={notes === page} onChange={event => setNotes(event.target.checked ? page : undefined)}/>数据说明</label>;
  const themeToggle = <button id="theme-toggle" className="outline-button" aria-label="深色备选主题" aria-pressed={dark}
    onClick={() => setDark(value => !value)}>{dark ? "浅色模式" : "深色模式"}</button>;
  const jobPill = <JobStatusPill/>;
  return <display.Provider value={{theme, notes: notes === page, navToggle, notesToggle, themeToggle, jobPill}}>
    <a className="skip-link" href={"#" + target} onClick={event => {
      event.preventDefault(); document.getElementById(target)?.focus();
    }}>{stock ? "跳到标的详情" : "跳到页面内容"}</a>
    <aside className="sidebar" id="site-nav" aria-label="全站导航">
      <a className="brand" href="/" aria-label="TheWolf 行情总览" onClick={go("overview")}>
        <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
          <path d="M3 5l8 5 5-4 5 4 8-5-4 17-9 6-9-6z"/><path d="M8 13l8 10 8-10M16 23v5"/>
        </svg>
        <span>THE WOLF<small>个人研究工作台</small></span>
      </a>
      <p className="nav-group">市场研究</p><nav aria-label="市场研究">{research.map(link)}</nav>
      <nav className="console-nav" aria-label="工作台">{link(["data-console", "M3 4h18v16H3zM3 9h18M9 9v11"])}</nav>
      <div className="nav-bottom" aria-hidden="true"/>
    </aside>
    <button className="nav-backdrop" id="nav-backdrop" aria-label="关闭导航" tabIndex={-1}
      onClick={() => { setMenu(false); trigger.current?.focus(); }}/>
    <Shell className={stock ? "sk-shell" : consolePage ? "main dc-shell" : flows ? "main ov-main ff-main" : "main ov-main"}
      id={Shell === "main" ? "main" : undefined} tabIndex={Shell === "main" ? -1 : undefined}>
      {!overview && !flows && <header className={"topbar" + (stock ? " sk-topbar" : consolePage ? " dc-topbar" : "")}>
        <div className="breadcrumbs">{navToggle}
          <span>{consolePage ? "工作台" : "市场研究"}</span><span aria-hidden="true">/</span><strong>{heading}</strong>
        </div>
        <div className="top-actions">{jobPill}{stock && <div id="sk-top-action" style={{ display: "contents" }}/>}
          {notesToggle}{themeToggle}
        </div>
      </header>}
      {children}
    </Shell>
  </display.Provider>;
}

/** 只有用户主动打开操作时才挂载，关闭不取消已受理的后台任务。 */
export function ActionDialog({ label, close, children, className }: {
  label: string; close: () => void; children: ReactNode; className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return <dialog className={className ? "action-dialog " + className : "action-dialog"} ref={ref} aria-label={label}
    onCancel={event => { event.preventDefault(); close(); }}>{children}</dialog>;
}
