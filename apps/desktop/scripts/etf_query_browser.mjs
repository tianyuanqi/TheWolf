/** 全部读写由内存夹具接管。核对正式组件的下载、回看和五个页签。 */
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'vite';
import react from '@vitejs/plugin-react';

const root=fileURLToPath(new URL('../',import.meta.url));
const entry=path.join(root,'scripts/etf-query-fixture.js');
const fixture=`
  import {createElement as h,StrictMode} from "react";
  import {createRoot} from "react-dom/client";
  import {getInstanceByDom} from "echarts/core";
  import "../src/styles.css";
  import {EtfQueryDetail} from "../src/EtfQueryDetail";
  import {StockLookupPage} from "../src/StockLookupPage";
  import {ApiClient} from "../src/apiClient";
  import {StockApiError} from "../src/stockLookupClient";
  window.unknownCommit = () => new StockApiError("stock_store_unavailable", "隔离提交结果不明");
  import {stockQueryEntry} from "../src/browserHost";
  import {Workspace} from "../src/Workspace";
  import "../src/stockLookup.css";
  const root=createRoot(document.getElementById("app"));
  window.bookmark=stockQueryEntry();
  window.series=()=>{const host=document.querySelector(".eq-price-chart,.eq-track-chart");return host?getInstanceByDom(host)?.getOption().series??[]:[]};
  window.plotted=()=>window.series().map(s=>s.name);
  const shell=body=>h(Workspace,{page:"stock-query",navigate:()=>{}},body);
  window.workbench=connection=>root.render(shell(h(StockLookupPage,{
    connection:new ApiClient(connection.expected,connection.instance),homeRequest:0
  })));
  window.mount=(props)=>root.render(h(StrictMode,null,shell(h("div",{className:"sk-workspace"},
    h("aside",{className:"sk-watchlist"}),h("main",{className:"sk-content"},h(EtfQueryDetail,{...props,key:props.id}))))));
`;
const result=await build({root,configFile:false,logLevel:'error',plugins:[react(),{
  name:'etf-query-fixture',resolveId:id=>id===entry?entry:null,load:id=>id===entry?fixture:null
}],define:{'process.env.NODE_ENV':'"production"'},build:{write:false,lib:{entry,formats:['iife'],name:'EtfQueryFixture'}}});
const output=[result].flat().flatMap(b=>b.output);
const script=output.find(item=>item.type==='chunk').code;
const css=output.find(item=>item.type==='asset'&&item.fileName.endsWith('.css')).source;
const {chromium}=await import(pathToFileURL(path.join(process.env.WOLF_PLAYWRIGHT_MODULE,'index.mjs')).href);
const browser=await chromium.launch({executablePath:process.env.WOLF_BROWSER_EXECUTABLE,chromiumSandbox:true});
try {
  const page=await browser.newPage({viewport:{width:1150,height:850}});
  const url='http://127.0.0.1:5173/?etf=510300';
  page.setDefaultTimeout(6000);
  const errors=[],requests=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    if(route.request().url()===url)return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><div id="app"></div>'});
    requests.push(route.request().url()); return route.abort();
  });
  await page.goto(url);await page.addStyleTag({content:css});await page.addScriptTag({content:script});
  assert.deepEqual(await page.evaluate(()=>window.bookmark),{etf:'510300'});
  await page.evaluate(()=>{
    const sid='510300.SH', second='159999.SZ';
    const identity=id=>({id,code:id.slice(0,6),name:id===sid?'隔离样本甲':'隔离样本乙',kind:'etf',market:id.slice(7),pinyin:null});
    const date='2026-08-28',disclosed='2026-08-29';
    const notice={title:'模拟中期报告',date:'2026-06-30',public:disclosed,source:'https://www.sse.com.cn/sample.pdf#page=3'};
    const row={date,close:2.04,nav:2,shares:1100000,amount:370000,volume:160000,premium:2,size:2200000,
      raw_change:100000,change:100000,flow:200000,price_change:2,price_change_note:'较前收盘',fund_return:-1,benchmark_return:2};
    const state={sent:0,until:0,reads:[],switchTo:null,currencyCase:'same',gapCase:null,
      rejectSubmission:false,workerFailed:false,noNewData:false,updateDelay:500,tokens:[]};
    const getJob=id=>({after_close:id===sid && Boolean(state.afterClose),attempted:id===sid && state.sent>0,active:id===sid && Date.now()<state.until,
      result:{state:state.workerFailed?'failed':state.archivePartial?'partial':state.noNewData?'current':'updated'},
      note:state.archivePartial?'近期行情 · 目标收盘日 2026-08-28 已入库\n历史行情 · 待补 1 个交易日（2026-08-25）\n\n模拟归档连接中断':
        state.workerFailed?'下载未完成，已新增 137 条。来源未通过核对。':state.noNewData?
        '已新增 0 条字段或资料版本。待补：单位净值缺 1 个交易日。':'已新增 137 条字段或资料版本。'});
    const client={
      async etfView(id,days,obs,report,_signal,navPage=1) {
        state.reads.push([id,days,obs,report]);
        if(state.failNextHistory && navPage===2) {
          state.failNextHistory=false;
          throw new Error('隔离样本翻页读取失败');
        }
        const loaded=id===sid && state.sent>0 && !getJob(id).active;
        const hasReport=loaded && (!obs||obs>=disclosed);
        const conflict=state.currencyCase==='conflict', foreign=state.currencyCase==='different';
        const sample={...row,open:2.1,high:2.3,low:1.9,cumulative_nav:2.5,trade_currency:conflict ? null : 'CNY',
          nav_currency:conflict ? null : foreign ? 'USD' : 'CNY', premium:conflict || foreign ? null : row.premium};
        const previous={...sample,date:'2026-08-27',close:2};
        if(state.gapCase==='nav-only')
          for(const r of [previous,sample]) Object.assign(r,{close:null,open:null,high:null,low:null,volume:null,amount:null,premium:null});
        if(state.gapCase==='nav') Object.assign(sample,{nav:null,premium:null,size:null,flow:null});
        if(state.gapCase==='previous-shares'){
          previous.shares=null; Object.assign(sample,{flow:null,change:null,raw_change:null,raw_issue:'缺前一交易日日终份额'});
        }
        if(state.gapCase==='conversion') Object.assign(sample,{flow:null,change:null,change_issue:'公告请求失败',flow_issue:'公告请求失败',
          price_change:null,price_change_note:'分红或折算待核'});
        if(state.gapCase==='zero-flow') Object.assign(sample,{raw_change:0,flow:0,change:0,conversion_status:'estimated'});
        if(state.gapCase==='dated') Object.assign(sample,{flow:null,price_change:-4,price_change_note:'较交易所参考价 2.125'});
        const historyDays=state.showHistory && loaded ? ['2026-08-27','2026-08-26','2026-08-25','2026-08-24',
          '2026-08-21','2026-08-20','2026-08-19','2026-08-18','2026-08-17','2026-08-14','2024-03-31'] : [];
        const historyRows=historyDays.map((date,i)=>({date,source:i===10?'基金定期报告':'管理人官网',nav:2,
          cumulative_nav:null,nav_currency:'CNY',premium:i===10?null:2,size:i===10?null:2200000,
          shares:i===10?null:1100000,raw_change:i===10?null:100000,change:i===10?null:100000,flow:i===10?null:200000,flow_issue:null}));
        return {stock:identity(id),as_of:obs||disclosed,latest:disclosed,dates:[date,disclosed],trade_date:loaded?date:null,job:getJob(id),
          ...(loaded && state.gapCase==='dated' && {latest_rows:{quote:sample,shares:sample,flow:previous}}),
          ...(historyRows.length && {nav_history:{page:navPage,pages:2,total:11,latest:historyRows[0],rows:historyRows.slice((navPage-1)*10,navPage*10)}}),
          issues:[],currency:'HKD',profile:[{name:'基金类型',value:id===sid?'股票型':'债券型'}],benchmark_name:'模拟基准',
          rows:loaded?[previous,sample]:[],totals:[5,20,60].map(days=>state.gapCase==='conversion'?
            {days,value:null,start:'2026-08-03',end:date,base_date:'2026-07-31',valid_days:days-1,gaps:[date+' 公告请求失败']}:
            state.gapCase==='zero-flow'?{days,value:0,status:'partial',currency:'CNY',valid_days:days-1,estimated_dates:[date]}:{days,value:null}),
          performance:{fund:loaded?-1:null,benchmark:loaded?2:null,difference:loaded?-3:null,drawdown:loaded?10:null,
            fund_estimated:loaded,drawdown_estimated:loaded,
            periods:loaded?{fund:{start:'2026-08-03',end:previous.date},benchmark:{start:'2026-08-04',end:date}}:{}},
          periods:hasReport?[notice.date]:[],portfolio:hasReport?{period:notice.date,public:disclosed,source:notice.source,
            positions:[{name:'模拟股票',code:'999999',rank:1,group:'指数投资',sector:null,weight:4},
              {name:'示例长名称股份有限公司',code:'990001',rank:3,group:'指数投资',sector:'信息传输、软件和信息技术服务业',weight:2.5}],
            field_sources:[{field:'assets',period:'2026-03-31',public:'2026-04-23',source:notice.source}],
            assets:[{name:'股票',weight:75},{name:'债券',weight:30}],
            industries:[],note:'分组披露',top_weight:null}:null,holders:hasReport?{period:notice.date,public:disclosed,source:notice.source,
            field_sources:[{field:'personal',period:'2025-12-31',public:'2026-03-30',source:notice.source}],
            institution:75,personal:25,shares:750000,points:5,change:null}:null,notices:hasReport?[notice]:[]};
      },
      async etfDownload(id,token,afterClose){
        if(id!==sid)throw Error('不该请求另一只');
        state.tokens.push(token);
        if(state.rejectSubmission){state.rejectSubmission=false;throw Error('模拟连接中断');}
        if(state.unknownCommit){state.unknownCommit=false;throw window.unknownCommit();}
        if(afterClose !== undefined) state.afterClose = afterClose;
        if(getJob(id).active)return getJob(id);
        state.sent++;state.until=Date.now()+state.updateDelay;return getJob(id);
      }
    };
    const render=id=>window.mount({id,client,theme:'light',favorites:[identity(sid),identity(second)],favoriteDisabled:false,
      toggle:()=>{},select:s=>render(s.id)});
    state.client=client; state.switchTo=render;window.check=state;render(sid);
  });
  await page.getByRole('heading',{name:'隔离样本甲'}).waitFor();
  const notes=page.getByRole("switch",{name:"数据说明"});
  const coverage=page.getByText('同步记录与历史覆盖',{exact:true});
  const evidence=page.getByRole('region',{name:'份额与申赎核对'});
  const silent=async({emptyStock=false}={})=>{
    // 股票无缓存时原型有且只有一个下载区标题。ETF 各状态不允许带入该标题。
    const live = page.locator('[role="alert"],[role="status"],[aria-live]');
    if (emptyStock) {
      const heading = page.locator('#sk-download[data-phase="none"] h2#sk-download-title[aria-live="polite"]');
      await heading.waitFor();
      assert.equal(await heading.innerText(),'尚未下载数据');
      assert.equal(await page.locator('[role="alert"],[role="status"]').count(),0);
    }
    assert.equal(await live.count(),emptyStock ? 1 : 0);
    const text=await page.locator("body").innerText();
    assert.doesNotMatch(emptyStock ? text.replace("尚未下载数据","") : text,/缺同日|尚未下载|模拟连接中断|已新增|下载未完成|本次检查结束|净值待补|待核|读取失败|本地资料库正忙/);
  };
  assert.match(await page.locator('.sk-identity-subtitle').textContent(),/股票型.*上海证券交易所/);
  assert.equal(await page.locator('#sk-top-action').getByRole('button',{name:'下载数据'}).count(),1);
  await silent();
  assert.equal(await page.getByText(/本地下载记录|尚未下载数据|已新增 137/).count(),0);
  assert.equal(await page.getByRole('tab').count(),5);
  await page.getByRole('tab',{name:'基金档案',exact:true}).click();
  await page.getByText('股票型',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.check.sent),0);
  await notes.check();
  await page.getByRole('checkbox',{name:'盘后自动更新'}).check();
  await page.evaluate(()=>{window.check.rejectSubmission=true;window.check.updateDelay=60000;});
  await page.getByRole('button',{name:'下载数据',exact:true}).click();
  await page.waitForFunction(()=>window.check.tokens.length===1);
  await page.evaluate(()=>{window.check.unknownCommit=true;});
  await page.getByRole('button',{name:'下载数据',exact:true}).click();
  await page.waitForFunction(()=>window.check.tokens.length===2);
  assert.equal(await page.getByRole('checkbox',{name:'盘后自动更新'}).isDisabled(),true);
  assert.equal(await page.evaluate(()=>window.check.sent),0);
  await silent();
  await page.getByRole('button',{name:'下载数据',exact:true}).click();
  await page.getByRole('button',{name:'下载中',exact:true}).waitFor();
  assert.equal(await page.getByRole('alert').count(),0);
  assert.equal(await page.evaluate(()=>new Set(window.check.tokens).size),1);
  const schedule=page.getByRole('checkbox',{name:'盘后自动更新'});
  for (const enabled of [false, true]) {
    assert.equal(await schedule.isChecked(),!enabled);
    await schedule.setChecked(enabled);
    await page.getByRole('button',{name:'保存盘后设置',exact:true}).click();
    await page.getByRole('button',{name:'下载中',exact:true}).waitFor();
    assert.equal(await page.evaluate(()=>window.check.afterClose),enabled);
    assert.equal(await page.evaluate(()=>window.check.sent),1);
  }
  assert.equal(await page.evaluate(()=>new Set(window.check.tokens).size),3);
  await notes.uncheck();
  await page.evaluate(()=>{window.check.updateDelay=500;window.check.until=Date.now()+500;});
  await page.getByRole('button',{name:'下一只自选'}).click();
  await page.getByRole('heading',{name:'隔离样本乙'}).waitFor();
  await page.waitForFunction(()=>Date.now()>window.check.until);
  await page.getByRole('button',{name:'上一只自选'}).click();
  await page.getByRole('button',{name:'更新数据'}).waitFor();
  assert.equal(await page.getByText(/本地下载记录|已新增 137/).count(),0);
  await page.getByText('+2.00',{exact:true}).waitFor();
  assert.match(await page.locator('.eq-quotes > div').first().textContent(),/\+2\.00% 较前收盘/);
  const chart=page.getByRole('img',{name:/场内收盘价、单位净值与成交图/});
  await chart.press('Home'); await page.getByText(/2026-08-27.*收盘 2.000/).waitFor();
  await page.getByRole('button',{name:'成交量',exact:true}).click();
  await page.getByRole('button',{name:'120日',exact:true}).click();
  await page.waitForFunction(()=>window.check.reads.at(-1)[1]===120);
  assert.ok((await page.evaluate(()=>window.plotted())).includes('单位净值'));
  assert.equal(await page.getByRole('button',{name:'成交量',exact:true}).getAttribute('aria-pressed'),'true');
  await page.getByRole('button',{name:'成交额',exact:true}).click();
  await page.evaluate(()=>{window.check.currencyCase='different';});
  await page.getByRole('button',{name:'250日',exact:true}).click();
  await page.waitForFunction(()=>window.plotted().length===2);
  await silent();
  await notes.check();await coverage.click();
  await evidence.getByText('场内价与净值币种不同',{exact:true}).waitFor();
  await notes.uncheck();
  assert.deepEqual(await page.evaluate(()=>window.plotted()),['场内收盘价','成交额']);
  let cards=await page.locator('.eq-quotes > div').allTextContents();
  assert.ok(cards[0].includes('元') && cards[1].includes('美元 / 份') && cards[3].includes('万元') && cards[4].includes('万美元'));
  assert.match(await page.locator('.eq-flow-value').textContent(),/万美元/);
  await chart.press('Home');
  await page.locator('.eq-chart-tail').getByText(/收盘 2.000 元.份.*单位净值 2.0000 美元.份/).waitFor();
  await page.evaluate(()=>{window.check.currencyCase='conflict';});
  await page.getByRole('button',{name:'60日',exact:true}).click();
  await notes.check();await coverage.click();
  await evidence.getByText('场内计价币种待核',{exact:true}).waitFor();
  await notes.uncheck();
  await silent();
  assert.deepEqual(await page.evaluate(()=>window.plotted()),['场内收盘价','成交额']);
  cards=await page.locator('.eq-quotes > div').allTextContents();
  for(const i of [0,1,3,4])assert.doesNotMatch(cards[i],/港元|美元|人民币|币种待核/);
  assert.ok(cards.every(text=>!text.includes('港元')));
  await page.evaluate(()=>{window.check.currencyCase='default';window.check.gapCase='nav-only';});
  await page.getByRole('button',{name:'120日',exact:true}).click();
  await page.waitForFunction(()=>window.check.reads.at(-1)[1]===120 && window.plotted().includes('单位净值'));
  cards=await page.locator('.eq-quotes > div').allTextContents();
  assert.match(cards[1],/2\.0000元 \/ 份/);
  assert.ok(cards.every(text=>!text.includes('币种待核')));
  await page.evaluate(()=>{window.check.currencyCase='same';window.check.gapCase='nav';});
  await page.getByRole('button',{name:'20日',exact:true}).click();
  const quotes=page.locator('.eq-quotes > div'), flow=page.locator('.eq-flow-body');
  const navCard=quotes.filter({has:page.getByText('单位净值',{exact:true})});
  await navCard.getByText('2026-08-27',{exact:true}).waitFor();
  assert.equal(await navCard.locator('strong').textContent(),'2.0000');
  const navSeries=await page.evaluate(()=>window.series().find(series=>series.name==='单位净值'));
  assert.equal(navSeries?.showSymbol,true);
  assert.equal(navSeries?.connectNulls,false);
  assert.deepEqual(navSeries?.data,[2,null]);
  for(const label of ['收盘折溢价率','基金规模估算'])
    assert.equal(await quotes.filter({hasText:label}).locator('strong').textContent(),'—');
  await silent();
  assert.equal(await flow.locator('.eq-flow-value').textContent(),'—');
  assert.match(await flow.locator('.eq-share-totals').textContent(),/日终总份额110.00 万份份额日变化\+10.00 万份/);
  assert.deepEqual(await flow.locator('dd').allTextContents(),['—','—','—']);
  await notes.check();await coverage.click();
  assert.match(await evidence.textContent(),/原始份额差 \+10.00 万份可比份额差 \+10.00 万份/);
  await evidence.getByText(/2026-08-28 缺同日单位净值/).waitFor();
  await page.evaluate(()=>{window.check.gapCase='previous-shares';});
  await page.getByRole('button',{name:'60日',exact:true}).click();
  await evidence.getByText(/2026-08-28 缺前一交易日日终份额/).waitFor();
  assert.match(await flow.locator('.eq-share-totals').textContent(),/日终总份额110.00 万份/);
  assert.doesNotMatch(await flow.textContent(),/缺当日日终份额|缺同日单位净值/);
  await page.evaluate(()=>{window.check.gapCase='conversion';});
  await page.getByRole('button',{name:'120日',exact:true}).click();
  await evidence.getByText('原始份额差未剔除折算影响',{exact:true}).waitFor();
  await evidence.getByText('分红或折算待核',{exact:true}).waitFor();
  assert.doesNotMatch(await quotes.first().textContent(),/待核|较前收盘/);
  await evidence.getByText(/近 60 日累计.*59\/60 日有效/).click();
  await evidence.locator('details[open]').getByText('2026-08-28 公告请求失败',{exact:true}).waitFor();
  assert.doesNotMatch(await flow.textContent(),/公告|待核|缺|有效|剔除/);
  assert.equal(await flow.locator('details').count(),0);
  await notes.uncheck();
  await silent();
  await page.evaluate(()=>{window.check.gapCase='zero-flow';});
  await page.getByRole('button',{name:'60日',exact:true}).click();
  assert.match(await flow.locator('.eq-flow-value').textContent(),/0\.00 元/);
  await flow.getByText(/近 60 日小计（59\/60 日）/).waitFor();
  assert.equal(await flow.getByText('含估算',{exact:true}).count(),3);
  await page.evaluate(()=>{window.check.gapCase='dated';});
  await page.getByRole('button',{name:'20日',exact:true}).click();
  await flow.locator('.eq-bar-labels').getByText('2026-08-28',{exact:true}).waitFor();
  await flow.getByText(/净申赎估算 · 2026-08-27/).waitFor();
  assert.match(await quotes.first().textContent(),/-4\.00% 较交易所参考价 2\.125/);
  assert.match(await flow.locator('.eq-flow-value').textContent(),/万元/);
  await page.evaluate(()=>{window.check.gapCase=null;});

  assert.equal(await page.evaluate(()=>window.check.afterClose),true);
  await notes.check();await coverage.click();
  await page.getByText('已新增 137 条字段或资料版本。',{exact:true}).waitFor();
  await notes.uncheck();
  await page.getByRole('tab',{name:'投资组合'}).click();await page.getByText('75.00%',{exact:true}).waitFor();
  assert.equal(await page.getByText('前十大合计').count(),0);
  const holdings=page.getByRole('table',{name:'指数投资'});
  await page.getByText(/资产配置采用 2026-03-31 期报告/).waitFor();
  assert.equal(await holdings.locator('tbody tr').nth(1).locator('td').first().textContent(),'3');
  const desktopHeight=await holdings.locator('tbody tr').first().evaluate(row=>row.getBoundingClientRect().height);
  const padding = await holdings.locator('tbody td').first().evaluate(td=>getComputedStyle(td).paddingTop);
  assert.ok(desktopHeight > 0 && padding==='8px','行内间距遵循设计稿的 --space-2');
  for(const width of [1150,768,390,320]) {
    await page.setViewportSize({width,height:850});
    const fits=await holdings.evaluate(table=>{
      const card=table.closest('article');
      const bounds=card.getBoundingClientRect();
      return card.scrollWidth<=card.clientWidth && bounds.left>=0 && bounds.right<=innerWidth+1 &&
        [...table.querySelectorAll('th,td')].every(cell=>{
          const rect=cell.getBoundingClientRect();
          return rect.left>=bounds.left && rect.right<=bounds.right && cell.scrollWidth<=cell.clientWidth+1;
        });
    });
    assert.ok(fits, width+' 像素时重仓表四列均应完整可见');
  }
  await page.setViewportSize({width:1150,height:850});
  await page.getByLabel('观察日',{exact:true}).selectOption('2026-08-28');
  await holdings.waitFor({state:"detached"});
  await page.waitForFunction(()=>window.check.reads.at(-1)[2]==='2026-08-28');
  assert.equal(await page.getByText('尚无本地可核实的组合报告。').count(),0);
  await page.getByLabel('观察日',{exact:true}).selectOption('2026-08-29');
  await page.getByText('模拟股票',{exact:false}).waitFor();
  await page.getByRole('tab',{name:'持有人与公告'}).click();
  await page.getByText('25.00%',{exact:true}).waitFor();
  await page.getByText(/个人持有比例采用 2025-12-31 期报告/).waitFor();
  await page.getByRole('button',{name:/模拟中期报告/}).click();
  assert.equal(await page.getByRole('dialog').getByRole('link').getAttribute('href'),'https://www.sse.com.cn/sample.pdf#page=3');
  await page.keyboard.press('Escape'); await page.getByRole('dialog').waitFor({state:'hidden'});
  await page.setViewportSize({width:390,height:720});
  await page.locator('#theme-toggle').click();
  assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
  await page.getByRole('tab',{name:'跟踪表现'}).click();await page.getByText('-3.00 个百分点',{exact:true}).waitFor();
  await page.getByText('区间基金收益 · 估算',{exact:true}).waitFor();
  await page.locator('.eq-track-stats > div').filter({hasText:'区间基金收益'}).getByText('2026-08-03 至 2026-08-27').waitFor();
  await page.locator('.eq-track-stats > div').filter({hasText:'区间基准收益'}).getByText('2026-08-04 至 2026-08-28').waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.equal(await page.evaluate(()=>window.check.sent),1);
  await page.evaluate(()=>{window.check.workerFailed=true;});
  await page.getByRole('button',{name:'更新数据',exact:true}).click();
  await page.getByRole('button',{name:'下载中'}).waitFor();
  await page.getByRole('button',{name:'更新数据',exact:true}).waitFor();
  await silent();
  await notes.check();await coverage.click();
  await page.getByText(/下载未完成，已新增 137 条/).waitFor();
  await notes.uncheck();
  await page.getByRole('button',{name:'下一只自选'}).click();
  await page.getByRole('heading',{name:'隔离样本乙'}).waitFor();
  await page.getByRole('button',{name:'上一只自选'}).click();
  await page.getByRole('button',{name:'更新数据'}).waitFor();
  assert.equal(await page.getByRole('alert').count(),0);
  await page.evaluate(()=>Object.assign(window.check,{workerFailed:false,noNewData:true,gapCase:'nav'}));
  await page.getByLabel('观察日',{exact:true}).selectOption('2026-08-28');
  await navCard.getByText('2026-08-27',{exact:true}).waitFor();
  await page.getByLabel('观察日',{exact:true}).selectOption('');
  for(const delay of [500,0]) {
    await page.evaluate(updateDelay=>{window.check.updateDelay=updateDelay;},delay);
    await page.getByRole('button',{name:'更新数据',exact:true}).click();
    if(delay) await page.getByRole('button',{name:'下载中',exact:true}).waitFor();
    await page.getByRole('button',{name:'更新数据',exact:true}).waitFor();
    await navCard.getByText('2026-08-27',{exact:true}).waitFor({timeout:4000});
    assert.equal(await navCard.locator('strong').textContent(),'2.0000');
    assert.match(await page.locator('.eq-legend').textContent(),/2026-08-28/);
    await silent();
  }
  await page.getByLabel('观察日',{exact:true}).selectOption('2026-08-28');
  await navCard.getByText('2026-08-27',{exact:true}).waitFor();
  await page.evaluate(()=>{window.check.showHistory=true;});
  await page.getByLabel('观察日',{exact:true}).selectOption('');
  const openHistory=page.getByRole('button',{name:'查看历史净值与估算'});
  await openHistory.waitFor();
  const sentBeforeHistory=await page.evaluate(()=>window.check.sent);
  assert.equal(await page.locator('table[aria-label="历史单位净值及同日估算"]').count(),0);
  await openHistory.click();
  const history=page.getByRole('dialog',{name:'历史净值与估算'});
  assert.equal(await history.locator('tbody tr').count(),10);
  await page.evaluate(()=>{window.check.failNextHistory=true;});
  await history.getByRole('button',{name:'更早日期'}).click();
  await page.waitForFunction(()=>!window.check.failNextHistory);
  assert.equal(await history.locator('tbody tr').count(),10);
  await silent();
  await history.getByRole('row',{name:/2024-03-31.*基金定期报告/}).waitFor();
  assert.equal(await history.locator('tbody tr').count(),1);
  assert.equal(await navCard.locator('strong').textContent(),'2.0000');
  assert.equal(await flow.locator('.eq-flow-value').textContent(),'—');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.keyboard.press('Escape');
  await history.waitFor({state:'detached'});
  assert.ok(await openHistory.evaluate(el=>el===document.activeElement));
  assert.equal(await page.locator('table[aria-label="历史单位净值及同日估算"]').count(),0);
  await openHistory.click();
  await history.getByRole('button',{name:'较近日期'}).click();
  await history.getByRole('row',{name:/2026-08-27/}).waitFor();
  await history.getByRole('button',{name:'关闭'}).click();
  await history.waitFor({state:'detached'});
  assert.equal(await page.evaluate(()=>window.check.sent),sentBeforeHistory);
  await page.evaluate(()=>Object.assign(window.check,{showHistory:false,archivePartial:true,updateDelay:0}));
  await page.getByRole('button',{name:'更新数据',exact:true}).click();
  await silent();
  await notes.check();await coverage.click();
  const summary=page.locator('.eq-detail .data-notes details').first();
  await summary.getByText(/目标收盘日 2026-08-28 已入库/).waitFor();
  assert.match(await summary.innerText(),/历史行情 · 待补 1 个交易日/);
  assert.equal(await page.getByRole('alert').count(),0);
  await page.getByText('模拟归档连接中断',{exact:true}).waitFor();
  // 模拟首次进入时的旧报告，先显示经过核对的收盘，再取完整收益。切换标的会废弃原请求。
  await notes.uncheck();
  await page.evaluate(()=>{
    const state=window.check, base=state.client.etfView;
    state.client.etfView=async(...args)=>{
      const result=await base(...args);
      if(args[0]!=="510300.SH"||!state.delayReport)return result;
      if(args[6])return {...result,reports_pending:true,rows:result.rows.map(row=>({...row,price_change:null}))};
      await new Promise(resolve=>state.finishReport=resolve);
      state.delayReport=false;
      return result;
    };
    Object.assign(state,{delayReport:true,gapCase:null,archivePartial:false});
  });
  await page.getByRole('button',{name:'下一只自选'}).click();
  await page.getByRole('heading',{name:'隔离样本乙'}).waitFor();
  await page.getByRole('button',{name:'上一只自选'}).click();
  await page.waitForFunction(()=>!!window.check.finishReport);
  await page.locator('.eq-price-chart canvas').waitFor();
  assert.equal(await quotes.first().locator("strong").textContent(),"2.040");
  assert.doesNotMatch(await quotes.first().textContent(),/较前收盘/);
  await silent();
  await page.evaluate(()=>window.check.finishReport());
  await quotes.first().getByText('较前收盘',{exact:false}).waitFor();
  assert.match(await quotes.first().textContent(),/\+2\.00%/);
  // 生产工作台和真实客户端通过同一个内存响应边界，验证混合列表、收藏、最近浏览和个股详情。
  await page.setViewportSize({width:1360,height:900});
  await page.evaluate(()=>{
    const etf={id:'510300.SH',code:'510300',name:'隔离样本甲',market:'SH',kind:'etf',pinyin:null};
    const stock={id:'000001.SZ',code:'000001',name:'隔离股票',market:'SZ',pinyin:null};
    const instruments=[etf,stock], favorite=[], recent=[], calls=[];
    const selectId=path=>instruments.find(s=>path.includes(s.id));
    window.fixtureCalls=calls;
    const interruptOnce = new Set(["catalog:510300","catalog:隔离","favorites","recent","quotes"]);
    window.fetch=async(input,init)=>{
      const u=new URL(input,location.origin), key=u.pathname.replace('/api/stocks/',''), m=init.method;
      const actor=selectId(key),query=u.searchParams;let data;
      if(init.headers.get("X-Wolf-Expected-Instance")!=="fixture" || init.headers.get("X-Wolf-Expected-Config")!=="fixture")
        throw Error("请求未绑定连接");
      calls.push([key,query.toString(),m]);
      if(['catalog','favorites','recent','default'].includes(key)||/\/(visit|favorite)$/.test(key)) {
        if(query.get('include_etf')!=='1')throw Error('混合目录请求缺 include_etf');
      }
      const read = key==='catalog' ? key+':'+query.get('query') : key;
      if (m==='GET' && interruptOnce.delete(read)) {
        if (key==='favorites') throw new TypeError('隔离连接中断');
        return new Response(JSON.stringify({detail:{code:'stock_store_unavailable',message:'本地资料库正忙'}}),
          {status:key==='recent'?503:409,headers:{'Content-Type':'application/json','X-Wolf-Instance':'fixture','X-Wolf-Config':'fixture'}});
      }
      if (key==='catalog') {
        const term=query.get('query');const ids=instruments.filter(s=>!term||s.code.includes(term)||s.name.includes(term));
        data={items:ids,total:ids.length,offset:0,catalog_count:1,complete:true,updated_at:'2026-08-29T00:00:00Z',issue:null,
          etf_count:1,etf_as_of:'2026-08-28',etf_complete:true};
      } else if(key==='quotes')data={items:[]};
      else if(key==='favorites')data={items:favorite};
      else if(key==='recent')data={items:recent};
      else if(key==='default')data={stock:null};
      else if(key.endsWith('/visit')){const i=recent.findIndex(s=>s.id===actor.id);if(i>=0)recent.splice(i,1);recent.unshift(actor);data={items:recent};}
      else if(key.endsWith('/favorite')){if(JSON.parse(init.body).selected)favorite.unshift(actor);else favorite.splice(favorite.findIndex(s=>s.id===actor.id),1);data={items:favorite};}
      else if(key.endsWith('/etf-query')) {
        if(init.headers.get('Accept')!=='application/json;profile=etf-estimates-v3') throw Error('缺少涨跌幅比较基数');
        data=await window.check.client.etfView(actor.id,Number(query.get('days')),query.get('as_of'),query.get('report'));
      }
      else if(key.endsWith('/details'))data={requested_id:stock.id,stock,as_of:'2026-08-28',enabled:true,reason:null,plan_id:null,request_id:null,materials:[]};
      else if(key.endsWith('/peer-status'))data={requested_id:stock.id,as_of:'2026-08-28',active:false,enabled:false,note:'',request_id:null};
      else if(key.endsWith('/research'))data={requested_id:stock.id,prices:{source:'',version:null,note:'',daily:[],weekly:[],monthly:[]},
        valuation:{date:null,close:null,shares:null,share_note:'',cap:null,cap_note:'',items:[]},business:[],finance:[],peers:null,
        issues:{prices:'',finance:'',annual:'',interim:'',peers:''}};
      else throw Error('意外业务请求 '+key);
      return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json','X-Wolf-Instance':'fixture','X-Wolf-Config':'fixture'}});
    };
    history.replaceState(null,'','/#page=stock-query&etf=510300');
    window.workbench({instance:'fixture',closed:false,signal:new AbortController().signal,
      expected:{endpoint:location.origin,config_id:'fixture',data_scope_id:'fixture'}});
  });
  await page.getByRole('heading',{name:'隔离样本甲'}).waitFor();
  await page.waitForFunction(()=>new URLSearchParams(location.hash.slice(1)).get('etf')==='510300.SH');
  const search=page.getByRole('searchbox',{name:'搜索个股或 ETF'});
  await search.fill('隔离');
  await page.waitForFunction(()=>window.fixtureCalls.some(([key,qs])=>key==="catalog" && new URLSearchParams(qs).get("query")==="隔离"));
  await silent();
  await page.waitForFunction(()=>window.fixtureCalls.filter(([key])=>key==="quotes").length>=2);
  await page.locator('[data-stock="000001.SZ"]').click();
  await page.getByRole('heading',{name:'隔离股票'}).waitFor();
  await silent({emptyStock:true});
  await page.locator('.sk-stock-row').filter({hasText:'隔离样本甲'}).click();
  await page.getByRole('heading',{name:'隔离样本甲'}).waitFor();
  await silent();
  await page.locator('.sk-identity-actions').getByRole('button',{name:'加入自选 隔离样本甲'}).click();
  await page.locator('.sk-stock-entry').getByRole('button',{name:'取消自选 隔离样本甲'}).waitFor();
  assert.deepEqual(await page.locator('.sk-recent button').allTextContents(),['隔离样本甲当前','隔离股票↗']);
  const calls=await page.evaluate(()=>window.fixtureCalls);
  assert.equal(calls.filter(([key])=>key.endsWith('download')).length,0);
  for(const key of ["favorites","recent","quotes"]) assert.ok(calls.filter(c=>c[0]===key).length>=2,key);
  for(const q of ["510300","隔离"]) assert.equal(calls.filter(([op,qs])=>op==="catalog" && new URLSearchParams(qs).get("query")===q).length,2);
  assert.deepEqual(calls.filter(([, ,method])=>method==='POST').map(([key])=>key),
    ['000001.SZ/visit','510300.SH/visit','510300.SH/favorite']);
  assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);
  console.log('ETF 正式组件隔离回放通过：混合搜索、自选、最近浏览、股票切换、书签、五页签、页头下载与失败重试、静默缺数与按需核对、观察日、报告、币种与图表、键盘读图、窄窗口、深色及零额外请求。');
} finally { await browser.close(); }
