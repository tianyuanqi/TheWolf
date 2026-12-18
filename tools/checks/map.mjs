/** 只加载项目地图的离线清单和纯展示函数。复用页面的路由、字段及代码定位规则。 */
import { readFileSync, realpathSync, statSync } from "node:fs";
import { posix as path } from "node:path";
import { createContext, runInContext } from "node:vm";

export const mapFile = "docs/Project-Map/index.html";
export const read = file => readFileSync(file, "utf8");

export function requireItem(ok, label) {
  if (!ok) throw new Error(label);
}

/** 只核对仓库内部文档和源码，链接不作为读取本机配置或外部文件的入口。 */
export function localFile(file) {
  const name = path.normalize(file);
  requireItem(!path.isAbsolute(name) && !name.startsWith("../") &&
    !/(^|\/)\.(?!vscode\/|run\/)/.test(name), "不检查仓库外或私有路径");
  const stat = statSync(name, {throwIfNoEntry:false});
  requireItem(stat && realpathSync(name) === path.resolve(name), "本地路径缺失或指向别处 " + name);
  return name;
}

/** 加载站内现有清单及纯展示函数，不启动页面或处理外部请求。 */
export function loadMap() {
  const context = createContext({URL, URLSearchParams}, {codeGeneration:{strings:false, wasm:false}});
  // 只运行受版本管理的本地脚本，不执行链接指向的文件和浏览器事件绑定。
  for (const script of ["data/features", "data/sources", "data/metrics", "assets/icons", "assets/links",
    "assets/map", "assets/source", "assets/charts", "assets/guide", "assets/metric", "assets/index-dayk",
    "assets/overview", "assets/feature-guide"]) {
    const filename = localFile("docs/Project-Map/" + script + ".js");
    runInContext(read(filename), context, {filename, timeout:2000});
  }
  return runInContext(`({routes, byPage, sourceList, metricList, evidenceFiles, evidencePath, testFile,
    sourcesForRoute, allMetricFields, traceInputs, traceSteps, sampleOf, checkDetails, acceptanceAnchor, sourceView,
    dailyView, overviewGuide, featureDetail, projectDocs})`, context);
}

function unique(rows, label) {
  const result = new Map();
  for (const row of rows) {
    requireItem(row.id && !result.has(row.id), label + " 编号为空或重复 " + row.id);
    result.set(row.id, row);
  }
  return result;
}

/** 含例外分支、接口、入库位置及跨来源指标。只取显式声明的实现依据。 */
function codeKeys(row) {
  return [row, ...(row.calls ?? []), ...(row.stores ?? []),
    ...(row.flow ?? []).flatMap(step => step.branch ? [step, step.branch] : [step])]
    .flatMap(node => node.links ?? []);
}

function sourceParts(source) {
  return {
    request: source.calls ?? [], fields: source.fields, storage: source.stores ?? [{id:"price"}, {id:"metric"}],
    flow: source.flow.flatMap(step => step.branch ? [step, step.branch] : [step])
  };
}

/** 请求头、周期说明等实现依据由页面动态补出。反查和校验遍历同一组详情。 */
function* sourceViews(map, source, parts) {
  for (const [part, rows] of Object.entries(parts)) {
    for (const {id} of rows.length ? rows : [{id:""}]) yield map.sourceView(source, part, id);
  }
}

function* readingViews(map, route, readings) {
  for (const m of readings) {
    if (route.feature.indexDaily && m.dailyKey) yield map.dailyView(route, m);
    if (route.feature.guide) yield map.overviewGuide(route, m);
  }
}

function renderedFiles(views) {
  const files = new Set();
  for (const html of views) {
    for (const [, file] of html.matchAll(/\bhref="\.\.\/\.\.\/((?:python\/src|apps\/desktop\/src|contracts)\/[^"#?]+)"/g)) files.add(file);
  }
  return files;
}

/** 路径到功能的反向索引。保留测试文件与源码的多对多关系。 */
export function featureIndex(map) {
  const index = new Map();
  const add = (name, key) => {
    const file = path.normalize(name);
    if (!index.has(file)) index.set(file, new Set());
    index.get(file).add(key);
  };
  const sourcesById = unique(map.sourceList, "来源");
  const filesBySource = new Map(map.sourceList.map(s => [s.id, renderedFiles(sourceViews(map, s, sourceParts(s)))]));
  for (const [key, route] of map.routes) {
    const metrics = map.metricList.filter(m => m.feature === key);
    const sources = map.sourcesForRoute(key);
    const ids = new Set([...metrics, ...sources].flatMap(codeKeys));
    for (const metric of metrics) {
      const source = sourcesById.get(metric.source);
      for (const step of map.traceSteps(source, metric, map.sampleOf(source, metric))) {
        for (const id of step.links) ids.add(id);
      }
    }
    for (const id of ids) {
      const ref = map.evidenceFiles[id];
      requireItem(ref, key + " 引用不存在的源码标识 " + id);
      add(map.evidencePath(ref[0]), key);
    }
    for (const s of sources) for (const file of filesBySource.get(s.id)) add(file, key);
    for (const file of renderedFiles(readingViews(map, route, metrics))) add(file, key);
    for (const name of route.feature.tests) add(map.testFile(name), key);
  }
  return index;
}

function checkCode(map) {
  const files = new Map();
  for (const [key, [file, symbol]] of Object.entries(map.evidenceFiles)) {
    const name = path.normalize(map.evidencePath(file));
    requireItem(/^(python\/src\/pmi\/|contracts\/|apps\/desktop\/src\/)/.test(name), "实现依据越界 " + key);
    if (!files.has(name)) files.set(name, read(localFile(name)));
    requireItem(symbol.trim() && files.get(name).includes(symbol), `源码引用失效 ${key} → ${name} · ${symbol}`);
  }
}

function checkGuide(key, feature, sources, metrics) {
  const guide = feature.guide;
  if (!guide || guide === true) return;
  requireItem(metrics.get(guide.focus)?.feature === key, key + " 默认指标无效 " + guide.focus);
  for (const [, id, calls] of guide.rows ?? []) {
    for (const call of calls) requireItem(sources.get(id)?.calls?.some(c => c.id === call),
      `${key} 接口不存在 ${id}/${call}`);
  }
  const checkSteps = (id, steps) => {
    for (const step of steps) requireItem(sources.get(id)?.flow.some(s => s.id === step),
      `${key} 流程节点不存在 ${id}/${step}`);
  };
  if (guide.rules) checkSteps(guide.rules[1], guide.rules.slice(2));
  for (const [id, rules] of Object.entries(guide.rulesBySource ?? {})) checkSteps(id, rules.slice(1));
  if (guide.process) {
    const src = sources.get(guide.process);
    requireItem(src, key + " 来源不存在 " + guide.process);
    for (const name of guide.policies ?? []) {
      requireItem(src.policy.some(([label]) => label === name), key + " 策略不存在 " + name);
    }
  }
}

function checkSource(source, sources, routes, registry) {
  const id = source.id;
  for (const key of [source.feature, ...source.related]) {
    requireItem(routes.has(key), id + " 功能路径无效 " + key);
  }
  for (const other of source.see ?? []) requireItem(sources.has(other), id + " 关联来源无效 " + other);
  for (const label of Object.values(source.refs)) {
    for (const [, prefix, from, to] of label.matchAll(/\b([RP]\d+)([a-z]?)(?:[–—-]([a-z]))?/g)) {
      const names = to ? "abcdefghijklmnopqrstuvwxyz".slice(from.charCodeAt() - 97, to.charCodeAt() - 96) : [from];
      requireItem(names.length, id + " 来源编号区间无效 " + label);
      for (const suffix of names) requireItem(registry.has(prefix + suffix), id + " 来源清单无此编号 " + prefix + suffix);
    }
  }
  const parts = sourceParts(source);
  for (const [part, rows] of Object.entries(parts)) unique(rows, id + "/" + part);
  for (const f of source.fields) {
    if (source.calls) requireItem(source.calls.some(c => c.id === f.call), id + " 字段接口无效 " + f.id);
    if (source.stores) requireItem(source.stores.some(t => t.id === f.store), id + " 字段存储无效 " + f.id);
  }
  return parts;
}

/** 逐个验证功能、来源和溯源步骤，返回真实片段集合，避免页面回退到默认项掩盖错链。 */
export function checkMap(map, link) {
  const {routes, sourceList, metricList} = map;
  const sources = unique(sourceList, "来源");
  const metrics = unique(metricList, "指标");
  const registry = new Set(Array.from(read("docs/Data-Sources-V0.1.md").matchAll(/^(?:\|\s*|\*\*)([RP]\d+[a-z]?)\b/gm), m=>m[1]));
  const hashes = new Set(routes.keys());
  const links = new Set();
  function collect(html) {
    for (const [, href] of html.matchAll(/\bhref="([^"]+)"/g)) links.add(href);
  }
  checkCode(map);
  for (const s of sources.values()) {
    const parts = checkSource(s, sources, routes, registry);
    requireItem(metricList.some(m => m.source === s.id), "来源缺少对应指标 " + s.id);
    for (const [part, rows] of Object.entries(parts)) {
      const base = "source/" + s.id + "/" + part;
      hashes.add(base);
      for (const {id} of rows) hashes.add(base + "/" + id);
    }
    for (const html of sourceViews(map, s, parts)) collect(html);
  }
  for (const m of metrics.values()) {
    const s = sources.get(m.source);
    requireItem(routes.has(m.feature) && s, m.id + " 功能或来源无效 " + m.feature + " / " + m.source);
    requireItem(s.fields.some(f => f.id === m.field), m.id + " 主字段不存在 " + m.field);
    for (const id of m.via ?? []) requireItem(metrics.has(id), m.id + " 引用指标不存在 " + id);
    for (const key of m.links) requireItem(Object.hasOwn(map.evidenceFiles, key), m.id + " 未知源码标识 " + key);
    try {
      const inputs = map.traceInputs(s, {inputs:map.allMetricFields(m)});
      requireItem(inputs.every(i => i.field && i.value != null), "输入字段或样例缺失");
      const steps = map.traceSteps(s, m, map.sampleOf(s, m));
      for (const step of steps) {
        hashes.add("metric/" + m.id + "/" + step.id);
        for (const key of step.links) requireItem(Object.hasOwn(map.evidenceFiles, key), "未知源码标识 " + key);
        collect(step.body());
      }
      if (routes.get(m.feature).feature.guide) hashes.add(m.feature + "/" + m.id);
      if (m.dailyKey) {
        hashes.add(s.feature + "/" + m.id);
        hashes.add(s.feature + "/structure/" + m.id);
      }
    } catch (error) {
      throw new Error(`指标 ${m.id} 溯源失败（${map.allMetricFields(m)}）${error.message}`);
    }
  }
  const tests = new Set();
  for (const [key, route] of routes) {
    const f = route.feature;
    requireItem(Array.isArray(f.tests) && f.tests.length && Array.isArray(f.alsoCheck), key + " 没有关联检查");
    requireItem(new Set(f.tests).size === f.tests.length && new Set(f.alsoCheck).size === f.alsoCheck.length,
      key + " 检查项重复");
    for (const name of f.tests) tests.add(localFile(map.testFile(name)));
    for (const other of f.alsoCheck) requireItem(other !== key && routes.has(other), key + " 关联路径无效 " + other);
    checkGuide(key, f, sources, metrics);
    const readings = metricList.filter(m => m.feature === key);
    requireItem(readings.length, key + " 缺少对应指标");
    if (f.activity) hashes.add(route.page.id + "/" + f.activity.id);
    if (f.indexDaily) hashes.add(key + "/structure");
    collect(map.featureDetail(route));
    collect(map.checkDetails(route));
    for (const html of readingViews(map, route, readings)) collect(html);
  }
  collect(map.projectDocs());
  for (const href of links) link(mapFile, href, hashes);
  return {hashes, tests, code:Object.keys(map.evidenceFiles).length};
}
