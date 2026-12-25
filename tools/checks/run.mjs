/** 全量检查只跑合成测试。文档入口可以单独运行，无需 Python 环境。 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

process.chdir(fileURLToPath(new URL("../../", import.meta.url)));
const desktop = "apps/desktop";
const env = { ...process.env, PYTHONPATH: "python/src", PYTHONNOUSERSITE: "1", GIT_NO_LAZY_FETCH: "1" };

function run(command, ...args) {
  console.log("\n›", command, ...args);
  const result = spawnSync(command, args, { env, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}

// 先使用显式配置，再找项目已有的 Playwright 包和系统浏览器。绝不自动下载。
function browserReady() {
  const require = createRequire(resolve(desktop, "package.json"));
  const module = env.WOLF_PLAYWRIGHT_MODULE || require.resolve.paths("playwright")
    .map(dir => join(dir, "playwright")).find(dir => existsSync(join(dir, "index.mjs")));
  if (!module || !existsSync(join(module, "index.mjs"))) return false;
  const chrome = env.WOLF_BROWSER_EXECUTABLE || [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ...(env.PATH || "").split(":").flatMap(dir => ["google-chrome", "chromium"].map(name => join(dir, name))),
    require(resolve(module)).chromium.executablePath(),
  ].find(path => existsSync(path));
  if (!chrome || !existsSync(chrome)) return false;
  env.WOLF_PLAYWRIGHT_MODULE = resolve(module);
  env.WOLF_BROWSER_EXECUTABLE = resolve(chrome);
  return true;
}

const browser = browserReady();
if (process.argv[2] === "docs") {
  const { checkDocs } = await import("./docs.mjs");
  console.log("文档核对通过", checkDocs());
  run(process.execPath, "--test", "tools/checks/checks.test.mjs");
  if (browser) run(process.execPath, "tools/checks/browser.mjs");
  else console.log("跳过离线地图浏览器检查，未定位 Playwright 或 Chrome。");
} else {
  for (const group of ["store", "sources", "services", "web"]) {
    run("python/.venv/bin/python", "-B", ...(group === "store" ? ["-S"] : []),
      "-m", "unittest", "discover", "-s", "python/tests", "-p", "test_" + group + "*.py");
  }
  run("npm", "run", "check:web");
  for (const step of ["typecheck", "build"]) run("npm", "--prefix", desktop, "run", step);
  if (browser) run("npm", "--prefix", desktop, "run", "test:web");
  else console.log("跳过 test:web，未定位 Playwright 或 Chrome。可设置 WOLF_PLAYWRIGHT_MODULE 和 WOLF_BROWSER_EXECUTABLE。");
  run("npm", "run", "check:docs");
  run("git", "diff", "--check");
  run("git", "diff", "--cached", "--check");
  console.log("本次已执行的检查全部通过。");
}
