/** 主表/图表数字精度及原值单位边界；暂缓的旧明细格式保持。 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';
const module={exports:{}};
vm.runInNewContext(ts.transpileModule(fs.readFileSync(new URL('../src/etfFlowDisplay.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,{module,exports:module.exports});
const f=module.exports;
test('万/亿按原值选择，包含负值、接近边界、零及缺失',()=>{
 for(const [value,expected] of [['99999999.99999999','+10000.00 万元'],['100000000','+1.00 亿元'],['-100000000','−1.00 亿元'],['-50000000','−5000.00 万元'],['0','0.00 万元'],[null,'—']])assert.equal(f.etfScaledText(value,'元'),expected);
 assert.equal(f.etfScaledText('128000000','份'),'+1.28 亿份');
 assert.equal(f.etfScaled('-1','元').tone,'m-flat');
});
test('圈内取整，变化两位，舍入零不显示方向；旧明细保持',()=>{
 assert.equal(f.etfRingPercent('0.675'),'68%');assert.equal(f.etfRingPercent(null),'—');
 assert.equal(f.etfViewNumber('4.1909'),'4.19');assert.equal(f.etfViewSigned('-0.004'),'0.00');
 assert.equal(f.etfViewTone('-0.004'),'m-flat');assert.equal(f.etfViewSigned('0.00004',.01),'0.00');
 assert.equal(f.etfNumber('0'),'0');assert.equal(f.etfCompactPercent('0.675'),'67.5%');
});

test('十进制中点四舍五入不受浮点误差影响，整数圆环不提前舍入',()=>{
 assert.equal(f.etfViewNumber('1.005'),'1.01');assert.equal(f.etfViewSigned('-1.005'),'−1.01');
 assert.equal(f.etfRingPercent('0.674999999999999999'),'67%');
 assert.equal(f.etfViewNumber('100000000000000000001'),'100000000000000000001.00');
 assert.equal(f.etfScaledText('1005000','元'),'+100.50 万元');
});
