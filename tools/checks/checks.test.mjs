/** 只在内存中修改地图副本，确保错误引用会被发现。 */
import assert from "node:assert/strict";
import test from "node:test";
import { checkAcceptance, linkChecker } from "./docs.mjs";
import { checkMap, loadMap, mapFile, localFile, read } from "./map.mjs";

const map = loadMap();

test("只允许仓库内的测试和代码位置", () => {
  assert.throws(() => map.testFile("../../other.py"));
  assert.throws(() => localFile("../private"));
});

test("本地书签只接受存在的片段，私有证据和外部地址均不打开", () => {
  const link = linkChecker();
  assert.equal(link("README.md","docs/status.md#progress"), true);
  assert.equal(link("README.md","https://example.invalid"), false);
  assert.equal(link("docs/status.md","../.local-data/never-read.md"), false);
  assert.throws(() => link("README.md","docs/status.md#unknown"), /书签/);
  assert.throws(() => link(mapFile,"#source/invalid/flow",new Set()), /书签/);
});

test("验收表可额外列出来源细项，逐功能缺行、串页或重名错链会报错", () => {
  const text = read("docs/Acceptance-Checklist.md");
  checkAcceptance(map, text);
  assert.throws(() => checkAcceptance(map, text.replace(/^\| .*#stock-query\/etf-shares\).*$/m, "")), /缺少功能/);
  assert.throws(() => checkAcceptance(map, text.replace('id="console"', 'id="lookup"')), /功能不符/);
  assert.throws(() => checkAcceptance(map, text.replace("#overview/index)", "#overview/refresh)")), /功能不符/);
});

test("错误的源码位置、来源、字段、指标和功能关联不能被默认页面掩盖", () => {
  const bad = (mutate, expected) => {
    const copy = loadMap();
    mutate(copy);
    assert.throws(() => checkMap(copy, linkChecker()), expected);
  };
  bad(m => m.evidenceFiles.r3Chart[1] = "symbol_that_is_not_here", /源码引用失效/);
  bad(m => m.sourceList[0].links = ["missing_code_link"], /未知源码标识/);
  bad(m => m.sourceList[0].refs.price = "R999a", /来源清单/);
  bad(m => m.sourceList[1].fields[0].store = "missing", /存储/);
  bad(m => m.metricList.push(m.metricList[0]), /指标 编号/);
  bad(m => m.metricList[0].field = "missing", /主字段/);
  bad(m => m.metricList.find(x=>x.id==="fund-flow").inputs.push("etf-nav:wrong"), /溯源失败/);
  bad(m => m.routes.get("overview/index").feature.alsoCheck.push("bad/link"), /关联路径/);
  bad(m => m.routes.get("overview/index").feature.tests = ["test_not_present.py"], /本地路径缺失/);
});
