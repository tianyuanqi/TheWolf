/** 从仓库根目录执行 npm run check，--plan 只显示选择结果。 */
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { checkDocs } from "./docs.mjs";
import { execute } from "./execute.mjs";
import { loadMap } from "./map.mjs";
import { changes, describe, makePlan, options } from "./plan.mjs";

process.chdir(fileURLToPath(new URL("../../", import.meta.url)));
try {
  const {mode, preview, files, base} = options(process.argv.slice(2));
  const includeChangedDocs = (mode === "docs" || mode === "full") && !preview && existsSync(".git");
  const diff = (mode === "auto" && !files.length) || includeChangedDocs ? changes(base) : {files};
  const map = mode === "fixed" ? null : loadMap();
  const plan = makePlan(map, mode, diff.files);
  console.log(describe(plan, map, preview));
  if (preview) {
    console.log("仅预览，未执行测试或端口检查。");
  } else {
    if (map) console.log("文档核对通过  " + checkDocs(map, diff.files));
    await execute(plan, diff.ref);
    console.log("\n所选检查通过。");
  }
} catch (error) {
  console.error("检查未完成  " + error.message);
  process.exitCode = 1;
}
