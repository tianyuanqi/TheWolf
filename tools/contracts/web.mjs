/** 直接使用 FastAPI 输出与已安装的 openapi-typescript，生成过程不启动应用。 */
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";

const root = fileURLToPath(new URL("../../", import.meta.url));
const schema = JSON.parse(execFileSync("python/.venv/bin/python", ["-B", "-c",
  "import json; from pmi.web import create_app; print(json.dumps(create_app().openapi()))"],
  { cwd: root, env: { ...process.env, PYTHONPATH: "python/src" }, encoding: "utf8" }));
const files = {
  "contracts/web.openapi.json": JSON.stringify(schema, null, 2) + "\n",
  "apps/desktop/src/web.d.ts": "/** 自动生成，修改 pmi.web 后运行 npm run generate:web。 */\n" +
    astToString(await openapiTS(schema, { defaultNonNullable: false })),
};
for (const [file, data] of Object.entries(files)) {
  if (!process.argv.includes("--check")) writeFileSync(root + file, data);
  else if (readFileSync(root + file, "utf8") !== data) throw new Error(file + " 与 FastAPI 不一致");
}
console.log(Object.keys(schema.paths).length + " 条路径，OpenAPI 与 TypeScript 已同步");
