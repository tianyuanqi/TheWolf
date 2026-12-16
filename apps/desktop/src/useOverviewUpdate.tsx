import { ActionDialog, usePageVisible } from "./Workspace";
import { useEffect, useRef, useState } from "react";
import type { components } from "../../../contracts/generated/http";
import { IndexReadError, type IndexSeriesClient } from "./indexSeriesClient";

type Run = components["schemas"]["OverviewRun"];

/** 只有确认按钮会发出 POST。离开页面、重新连接或丢失回执后只按原编号查询。 */
export function useOverviewUpdate(client: IndexSeriesClient | undefined, reload: () => void) {
  const pageVisible = usePageVisible();
  const grant = client?.expected.policy.periodic?.manual;
  const key = client && grant ? "wolf.overview." + client.instance + "." + client.expected.config_id : "";
  const [visible, show] = useState(false);
  const [run, setRun] = useState<Run>();
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState("");
  const latest = useRef(reload);
  latest.current = reload;
  const owner = useRef("");
  const previewed = useRef("");
  const post = useRef<AbortController | null>(null);
  const [poll, setPoll] = useState(0);
  useEffect(() => {
    if (!key || owner.current === key) return;
    owner.current = key;
    setRun(undefined);
    setNotice("");
    try {
      const saved = sessionStorage.getItem(key) ?? "";
      setPending(saved);
      show(false);
    } catch { setNotice("当前浏览器无法记录更新编号，请允许本地会话存储。"); }
  }, [key]);
  useEffect(() => () => post.current?.abort(), [client]);

  useEffect(() => {
    if (!pageVisible || post.current || !client || !key || !pending || owner.current !== key) return;
    const connected = client;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let previous = "", delay = 800;
    async function inspect() {
      try {
        const result = await connected.overviewRun(pending, controller.signal);
        if (controller.signal.aborted) return;
        // 等待指数和量额时，同一份回执无需让整张行情页反复渲染。
        const serialized = JSON.stringify(result);
        if (serialized !== previous) {
          previous = serialized;
          delay = 800;
          setRun(result);
          setNotice("");
        } else {
          // 收起进度后只低频查原单。再次打开时立即读取，页面隐藏时仍暂停查询。
          delay = Math.min(visible ? 3000 : 30000, delay * 2);
        }
        if (result.state === "running") {
          if (previewed.current !== pending && result.results.length >= 5 && result.results.some(item => item.state === "success")) {
            previewed.current = pending;
            latest.current();
          }
          timer = setTimeout(inspect, visible ? delay : Math.max(delay, 5000));
        } else if (result.state === "unknown") {
          setNotice("暂未查到原请求，请核对进度。系统不会自动再提交。");
        } else {
          sessionStorage.removeItem(key);
          setPending("");
          latest.current();
        }
      } catch {
        if (!controller.signal.aborted) timer = setTimeout(inspect, 5000);
      }
    }
    void inspect();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [client, key, pending, poll, pageVisible, visible]);

  async function start() {
    if (!client || !key || pending || post.current) return;
    const id = crypto.randomUUID();
    try { sessionStorage.setItem(key, id); }
    catch { setNotice("无法保存请求编号，尚未开始更新。"); return; }
    const controller = new AbortController();
    post.current = controller;
    setNotice("");
    setRun(undefined);
    setPending(id);
    try {
      await client.overviewRun(id, controller.signal, true);
    } catch (error) {
      if (!controller.signal.aborted && error instanceof IndexReadError && error.status < 500) {
        sessionStorage.removeItem(key);
        setPending("");
        setNotice(error.message);
      }
    } finally {
      post.current = null;
      setPoll(n => n + 1);
    }
  }
  const running = Boolean(pending);
  const open = () => { if (!running) { setRun(undefined); setNotice(""); } show(true); };
  const panel = visible && key && owner.current === key && grant && <ActionDialog label="更新行情总览" close={() => show(false)}>
    <div className="section-line">
      <h2 aria-live="polite">{run?.stage ?? (running ? "正在提交更新…" : "更新行情总览")}</h2>
      <button onClick={() => show(false)}>{running ? "收起进度" : "关闭"}</button>
    </div>
    {!run && !running && <p>补齐四只指数的日行情、成交量和成交额，以及沪深北三市成交额。截至最近收盘日，只补近 {client?.expected.policy.window_years} 年的缺口。</p>}
    {run?.results.map(item => <p key={item.name} className={item.state === "failed" ? "m-warning" : ""}>
      <strong>{item.name}</strong>　{item.message}
    </p>)}
    {notice && <p role="alert" className="m-warning">{notice}</p>}
    {!run && !running && <button className="m-primary" onClick={start}>开始更新</button>}
    {notice && running && <button onClick={() => setPoll(n => n + 1)}>查询原请求</button>}
    {run?.state === "unknown" && <button onClick={() => {
      sessionStorage.removeItem(key); setPending(""); setRun(undefined); setNotice(""); show(false); reload();
    }}>结束跟踪并重读本地数据</button>}
  </ActionDialog>;
  return { enabled: Boolean(key), running, visible, open, panel };
}
