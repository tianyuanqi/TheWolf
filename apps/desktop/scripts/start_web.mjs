/** 仅管理自己启动的两个进程。端口冲突直接退出，不切换端口。 */
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const backend = spawn("../../python/.venv/bin/python", ["-B", "../../python/run_web.py"], {cwd, stdio: "inherit"});
const frontend = spawn(process.execPath, ["node_modules/vite/bin/vite.js"], {cwd, stdio: "inherit"});
function stop() {
  for (const child of [frontend, backend]) {
    if (child.exitCode === null && !child.killed) child.kill("SIGTERM");
  }
}
for (const child of [backend, frontend]) {
  child.on("error", error => { console.error(error.message); process.exitCode = 1; stop(); });
  child.on("exit", code => { if (code) process.exitCode = code; stop(); });
}
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
