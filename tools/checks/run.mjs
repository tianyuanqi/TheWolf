/** 从仓库根目录执行 npm run check，--plan 只显示选择结果。 */
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { execute } from "./execute.mjs";
import { changes, describe, makePlan, options } from "./plan.mjs";

process.chdir(fileURLToPath(new URL("../../", import.meta.url)));
try {
  const {mode, preview, files, base} = options(process.argv.slice(2));
  const includeChangedDocs = (mode === "docs" || mode === "full") && !preview && existsSync(".git");
  const diff = (mode === "auto" && !files.length) || includeChangedDocs ? changes(base) : {files};
  const plan = makePlan(mode, diff.files);
  console.log(describe(plan, preview));
  if (preview) {
    console.log("仅预览，未执行测试或端口检查。");
  } else {
    await execute(plan, diff.ref);
    console.log("\n所选检查通过。");
  }
} catch (error) {
  console.error("检查未完成  " + error.message);
  process.exitCode = 1;
}
