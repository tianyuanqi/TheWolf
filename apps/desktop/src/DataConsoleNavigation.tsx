export function DataConsoleNavigation({ navigate, current = false }: { navigate?: (page: string) => void; current?: boolean }) {
  return <div className="dc-nav">
    <p className="m-nav-group">工作台</p>
    <nav aria-label="工作台"><button aria-current={current ? "page" : undefined}
      disabled={!navigate} onClick={() => navigate?.("data-console")}><span aria-hidden="true">▤</span>数据控制台</button></nav>
  </div>;
}
