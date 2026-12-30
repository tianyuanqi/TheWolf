import { lazy, Suspense, useEffect, useState } from "react";
import { Workspace, type Page } from "./Workspace";
import { useRead, type Model } from "./web/client";
import { JobProvider } from "./web/Jobs";
import { ReadState } from "./web/shared";
import "./web/web.css";

const Overview = lazy(() => import("./web/Overview"));
const Flows = lazy(() => import("./web/Flows"));
const Lookup = lazy(() => import("./web/Lookup"));
const Console = lazy(() => import("./web/Console"));

function requestedPage(): Page {
  const name = new URLSearchParams(location.search).get("page") || location.hash.slice(1);
  return name === "fund-flows" || name === "stock-query" || name === "data-console" ? name : "overview";
}

export function App() {
  const [page, setPage] = useState<Page>(requestedPage);
  const health = useRead("/api/health");
  useEffect(() => {
    const changed = () => setPage(requestedPage());
    window.addEventListener("popstate", changed);
    return () => window.removeEventListener("popstate", changed);
  }, []);
  function navigate(next: Page, security?: Model["Security"]) {
    history.pushState(security ? {security} : null, "", next === "overview" ? "/" : "/?page=" + next);
    setPage(next);
  }
  return <JobProvider><Workspace page={page} navigate={navigate}>
    <div className="web">
      <ReadState result={health}/>
      {health.data && <>
        {!health.data.writable && <p role="alert">本地库不可写，请检查目录权限。</p>}
        <Suspense fallback={<p>正在打开…</p>}>
          {page === "overview" && <Overview openFlows={() => navigate("fund-flows")}/>}
          {page === "fund-flows" && <Flows openEtf={security => navigate("stock-query", security)}/>}
          {page === "stock-query" && <Lookup initial={history.state?.security}/>}
          {page === "data-console" && <Console/>}
        </Suspense>
      </>}
    </div>
  </Workspace></JobProvider>;
}
