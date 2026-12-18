/** 文档检查不打开外部地址。离线页片段按地图清单核对，不能用“文件存在”代替。 */
import { existsSync, readdirSync } from "node:fs";
import { posix as path } from "node:path";
import { checkMap, loadMap, localFile, mapFile, read, requireItem } from "./map.mjs";

export const guides = ["Project-Map", "Update-Mechanism", "Metric-Comparison", "System-Architecture"]
  .map(name => "docs/" + name + "/index.html");

/** 正向链接能打开还不够，验收表中也须有同一功能的对应行。 */
export function checkAcceptance(map, text) {
  const matched = new Set();
  let section;
  for (const line of text.split("\n")) {
    const anchor = line.match(/^<a id="([^"]+)"/);
    if (anchor) section = anchor[1];
    const row = line.match(/^\|\s*\[([^\]]+)\]\(Project-Map\/index\.html#([^)]+)\)/);
    if (!row) continue;
    const [, label, key] = row;
    // 另有从验收表直达来源或指标的细项，交给片段校验。
    if (/^(source|metric)\//.test(key)) continue;
    const route = map.routes.get(key);
    requireItem(route && map.acceptanceAnchor(route.page) === section && route.feature.name === label,
      "验收清单与地图功能不符 " + label + " → " + key);
    requireItem(!matched.has(key), "验收清单重复关联 " + key);
    matched.add(key);
  }
  for (const key of map.routes.keys()) requireItem(matched.has(key), "验收清单缺少功能 " + key);
}

function anchors(file) {
  const body = read(file);
  const ids = new Set();
  for (const [, id] of body.matchAll(/<a\s+(?:id|name)=["']([^"']+)["']/gi)) {
    requireItem(!ids.has(id), file + " 重复书签 " + id);
    ids.add(id);
  }
  for (const [, heading] of body.matchAll(/^#{1,6}[ \t]+(.+)$/gm)) {
    const key = heading.trim().toLowerCase().replace(/\[([^\]]+)\]\([^)]+\)/g,"$1")
      .replace(/[^\p{L}\p{N}_ -]/gu, "").replaceAll(" ", "-");
    ids.add(key);
  }
  return ids;
}

/** 检查目标文件、Markdown 标题与手写书签，包括中文和跨目录引用。 */
export function linkChecker() {
  const cache = new Map();
  return (from, href, hashes) => {
    if (/^(?:https?:|mailto:|data:)/i.test(href)) return false;
    requireItem(!/^(?:[a-z]+:|\/)/i.test(href), from + " 本地链接应使用相对路径");
    const [url, id] = href.split("#");
    const file = url.split("?")[0];
    const target = file ? path.join(path.dirname(from), decodeURIComponent(file)) : from;
    // 历史文档可定位本机证据。扫描不探测它是否存在，也不将它算作已验证的仓库链接。
    if (from.endsWith(".md") && /^(?:\.local-data|\.local-releases|review-artifacts|docs\/test-reports)\//.test(target)) return false;
    try {
      if (!cache.has(target)) cache.set(target, localFile(target).endsWith(".md") ? anchors(target) : null);
      if (!id) return true;
      const ids = target === mapFile ? hashes : cache.get(target);
      if (ids) requireItem(ids.has(decodeURIComponent(id)), "找不到书签 " + id);
      return true;
    } catch (error) {
      throw new Error(`${from} → ${href}（${error.message}）`);
    }
  };
}

/** 核对现行文档和本次改动的历史页，避免每次扫描全部历史记录。 */
export function checkDocs(changed = []) {
  const map = loadMap();
  const checkLink = linkChecker();
  let links = 0;
  const link = (file, href, ids) => {
    if (checkLink(file, href, ids)) links++;
  };
  const {hashes, tests, code} = checkMap(map, link);
  const documents = new Set(["AGENTS.md", "README.md", ...readdirSync("docs").filter(n => n.endsWith(".md"))
    .map(name => "docs/" + name), ...changed.filter(f => /^(docs|design)\/.*\.md$/.test(f) && existsSync(f))]);
  for (const file of documents) {
    const text = read(localFile(file)).replace(/^```.*?^```[ \t]*$/gms, "");
    if (file === "docs/Acceptance-Checklist.md") checkAcceptance(map, text);
    for (const [, href] of text.matchAll(/\]\(([^)\s]+)\)/g)) link(file, href, hashes);
  }
  for (const file of guides) {
    for (const [, href] of read(localFile(file)).matchAll(/(?:href|src)="([^"]+)"/g)) link(file, href, hashes);
  }
  return `${map.byPage.size} 页、${map.routes.size} 条功能路径、${map.sourceList.length} 组来源与流程、` +
    `${map.metricList.length} 项指标、${code} 处源码引用、${tests.size} 个关联测试文件、${links} 处本地链接`;
}
