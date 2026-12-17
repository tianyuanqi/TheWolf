"use strict";

// 只维护容易混淆的组合与阅读提示。名称、值、公式、原始字段和缺项说明由项目地图提供。
(() => {
  const {get,esc,link,map}=reader;
  const groups = [
    ["个股",[
      ["cap","总市值","个股市值和行业对比里的市值为什么不同？",
        "个股页用本地收盘与总股数计算，行业对比沿用 F10 同行批次。先对齐交易日、证券身份、股本范围和原始单位。某一边有值，不能据此补另一边。",["stock-cap","peer-market_value"],"capital"],
      ["pe","市盈率 TTM","同行表里有 PE，个股页为什么还会留空？",
        "个股估值需要观察日已能取得的财务数据。同行表保留来源当时的比值，负值的呈现也可能不同。先看批次日期，再查利润分母。",["stock-pe","peer-pe_ttm"],"pe"],
      ["shares","三市总股本","三个市场的股数能直接乘股价吗？",
        "先确认每个来源的原始单位和适用范围，统一换算成股。检查股本日与收盘日是否一致。展示单位可以与原表不同。",["sse-stock-shares","szse-stock-shares","bse-stock-shares"],"capital"],
      ["income","营业收入","经营分析、财务趋势和同行表的收入能合并吗？",
        "先区分经营分项所属维度、合并报表和同行批次。对齐报告期、披露日与币种后再比较，防止把同一笔收入重复相加。",["business-total","finance-revenue","peer-operating_income_total"]],
      ["quarter","累计和单季","年度累计值可以当成第四季度收入吗？",
        "先看报表覆盖的月份。只有相同会计年度、同一范围的可比累计值，才可以相减得到单季。",["finance-revenue","finance-quarter"]],
      ["watch","自选与走势","列表和详情是不是在看同一根日 K？",
        "核对证券、列表行对应的实际交易日和图表选中日。列表展示本地返回值，切到历史日期不会改变列表对应的日期。",["watch-close","szse-stock-close"],"display"]
    ]],
    ["ETF",[
      ["flow","单日申赎","单只页有申赎估算，大资金动向为什么可能缺值？",
        "依次核对单只估算、观察池中的同一成员、全池汇总。两页按同一观察日判断切换，切换后只用单只日值。旧池份额不能补缺、覆盖新值或抵扣单只下载缺口。再核对折算凭据、净值日期和有效名单。单只页的暂估不能直接进入全池。",["fund-flow","member-day","pool-day"],"etf"],
      ["five","近 5 日申赎","同是近 5 日，为什么一处有小计，另一处为空？",
        "先看这五个交易日里有效了几天。单只查询可标明有效日小计，池中成员和全池的完整区间各有自己的要求。另查窗口前一日的基准份额。",["fund-total-5","member-days-5","pool-five"],"etf"],
      ["delta","份额变化","份额变多就一定是净申购吗？",
        "先查折算公告和证据，再看前日份额是否已经调到同一口径。例如份额翻倍、净值减半，只有普通日证明时，保留原始份额差，单只和观察池的金额都留空。确认折算后，观察池还会核对尾差。",["fund-raw","fund-change","member-delta"],"etf"],
      ["scale","基金规模","报价卡与走势图出现相同数字，来源相同吗？",
        "两处可能恰好相等。报价卡按当日份额和净值估算，走势图还可以使用交易所披露的规模。核对规模日期与币种后再比较。",["fund-size","fund-reported"]],
      ["nav","价格和净值","场内收盘、单位净值和累计净值分别回答什么？",
        "成交价格对应场内交易，单位净值对应每份资产，累计净值取管理人披露列。对齐净值归属日，留意披露可能晚于交易日。",["fund-close","fund-nav","fund-cumulative"]],
      ["discount","涨跌与折溢价","两个百分数的比较基准是什么？",
        "涨跌幅要核对交易所参考价或可比前收。折溢价率要核对同一天的每份净值。分母不同，数值相等也不能替换。",["fund-price-change","fund-premium"]],
      ["return","收益和基准","基金、基准和收益差该怎样一起看？",
        "先把两个区间的首末日、币种和基准身份对齐。再看分红、折算和期间缺口。收益差按百分点理解。",["fund-return","base-return","fund-minus-base"]]
    ]],
    ["观察池",[
      ["members","启用与有效","启用的 ETF 都进入今天的合计了吗？",
        "先看所选日、分组和成员启用区间，再看当天可用材料和比较基线。两项计数相同也要核对具体名单。",["pool-active","pool-valid"],"etf"],
      ["holders","机构占比","两处机构持仓占比可以怎么核对？",
        "先找同一报告期、同一份额范围和联接基金脚注。再核对分子是否已含联接、分母是否一致。报告期末和对外披露日分开看。",["fund-institution","pool-institution"]],
      ["holding-change","份额和占比变化","机构份额增长和占比上升为何不同步？",
        "前两列看持有份额的相对增长，最后一列看比例变化了多少个百分点。基金总份额也在变化，方向可能不同。",["fund-held-change","pool-institution-delta","pool-institution-points"]],
      ["index-return","跟踪指数涨跌","观察池里的 5 日涨跌能直接对照总览吗？",
        "这两列用于对比计算窗口。先核对指数身份、观察日和发布时选用的价格版本。观察池会保留当时的背景，总览可以更新到新版本。",["sse-day_5","context-five"]]
    ]],
    ["行情",[
      ["turnover","指数与三市成交额","指数副图的成交额为什么和全市场不同？",
        "先看包含的证券范围。指数日 K、沪深北日报和观察池发布时保存的市场背景各有范围。背景还可能只覆盖沪深两市，须按范围标识解读。",["amount","market-total","context-market"],"gap"],
      ["mean","相对均额","比均值多多少和是均值的几倍有何区别？",
        "先确认均值取了几个交易日和市场范围。百分比用零表示持平，倍数用一表示持平。两个窗口不同，不能直接把页面上的倍数转成另一个页面的涨幅。",["market-mean","context-mean"]],
      ["windows","均线与区间","MA5 和 5 日涨跌都要五个收盘点吗？",
        "均线取含当天的五个连续样本。5 日涨跌要找到向前第五个交易日的收盘，连同今天跨六个交易日。遇到节假日按交易日历走。",["ma5","sse-day_5"]],
      ["amount-volume","成交量与成交额","量和额都来自日 K，为什么单位不同？",
        "成交量描述数量，成交额描述金额。切换副图时同时核对单位和日期。只拿收盘价乘全天成交量无法还原逐笔成交额。",["sse-volume","amount"]],
      ["szse","深市近段与历史","深证成指的早期和近期成交额取自同一份记录吗？",
        "看日期落在目标窗口的哪一段，再查原始单位和来源。早期价格可先核实，量额后补。",["szse-amount","szse-oldamt"],"gap"]
    ]],
    ["控制台",[
      ["quota","额度与旧账","界面还有余额，为什么下一次发送仍可能被暂停？",
        "先看当日选用的证书。显示余额、未归属的旧账、实际可再发的量要分开。其他证书的余额不能直接分配给这一单。",["quota-remaining","quota-legacy","quota-reserved"],"quota"],
      ["cost","预计与实发","预览的请求数和实际消耗为什么不同？",
        "预览估算将要发送的分表请求。完成后对照本单实际用量和同一证书今日所有任务的累计，注意重试与本地复用。",["preview-cost","run-usage","quota-used"],"quota"],
      ["gaps","本次与历史","点完日常补缺后，更早的空白为什么还在？",
        "先在同一次盘点里固定一只标的和一种资料。区分这次会补的日期、窗口中更早的缺口和完整历史范围。",["history-daily","history-early","history-all"],"gap"],
      ["items","标的与资料项","选了两只标的，为什么有四项任务？",
        "标的按身份去重，资料项按标的和类型分开，外发次数还取决于来源、分页和可复用资料。",["preview-assets","preview-items","preview-cost"]],
      ["run","处理与成功","进度走完，为什么还会有可重试项？",
        "先看任务保存的资料项，再看已处理和允许重试的范围。失败也可能已经处理完。已补日期要另查，不能根据进度条推断。",["run-items","run-processed","run-retry"],"waiting"]
    ]]
  ];
  const index=new Map(metricList.map(m=>[m.id,m]));
  const cases=groups.flatMap(([group,topics])=>topics.map(([id,title,heading,note,fields,issue])=>
    ({group,id,title,heading,note,fields,issue})));
  const position=m=>{
    const {page,group,feature}=routes.get(m.feature);
    return [page.name,group==="个股" || group==="ETF"?group:null,feature.name].filter(Boolean).join(" › ");
  };
  const rows=metricList.map(m=>{
    const source=sourceFor(m);
    const option=`${m.name} · ${source.title}`;
    return {id:m.id,option,keywords:[option,position(m),source.exchange,m.id,m.selector,m.unit,m.kind,
      ...traceInputs(source,m).flatMap(i=>[i.raw,i.field.name,i.store?.table])].join(" ").toLowerCase()};
  }).sort((a,b)=>a.option.localeCompare(b.option,"zh-Hans-CN"));
  const pickers=[get("#left"),get("#right")];
  let picked=["stock-cap","peer-market_value"];
  const tones=["blue","teal","violet"];
  function inputs(m) {
    const seen=new Set();
    const entries=traceInputs(sourceFor(m),m).filter(i=>{
      const key=i.origin.id+"/"+i.field.id;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    return `<details class="refs"><summary>原始字段与存储 · ${entries.length}</summary>
      <ul>${entries.map(({origin,field,raw,store})=>`<li>
        <a href="../Project-Map/index.html${sourceURL(origin,"fields",field.id)}">${esc(origin.title)} · ${esc(field.name)}</a>
        <code>${esc(raw)}</code><code>${esc(store?.table || field.target || "见来源的本地存储页")}</code>
      </li>`).join("")}</ul></details>`;
  }
  function compare(c) {
    const metrics=c.fields.map(id=>index.get(id));
    const line=(label,cell,main=false)=>`<div class="matrix-row" role="row">
      <div class="row-name" role="rowheader">${esc(label)}</div>
      ${metrics.map((m,i)=>{
        const s=sourceFor(m);
        return `<div role="${main?"columnheader":"cell"}" style="--tone:var(--wm-${tones[i]})" ${main?'class="cell-top"':""}>
          ${main?"":`<span aria-hidden="true" class="cell-title">${esc(routes.get(m.feature).feature.name+" · "+m.name)}</span>`}
          ${cell(m,s,i)}</div>`;
      }).join("")}</div>`;
    get("#matrix").innerHTML=`<div class="answer">${icon("calc")}<div><h2 id="question">${esc(c.heading)}</h2><p>${esc(c.note)}</p></div></div>
      <div class="compare-table" role="table" aria-labelledby="question" style="--items:${metrics.length}">
      ${line("合成示例",(m,s)=>`<span class="place">${esc(position(m))}</span><h3>${esc(m.name)}</h3>
        <div class="readout"><span class="num">${esc(sampleOf(s,m).shown)}</span><small>${esc(m.unit || "")}</small></div>`,true)}
      ${line("取数位置",(m,s)=>`<span class="source-name">${esc(s.title)}</span>${esc(s.exchange)}${m.place?`<p>${esc(m.place)}</p>`:""}`)}
      ${line("计算规则",m=>esc(m.operation))}
      ${line("缺项处理",m=>esc(m.missing))}
      ${line("页面字段",m=>`<code>${esc(m.selector)}</code>${inputs(m)}`)}
      ${line("继续追溯",(m,s)=>`<div class="links">${map(metricURL(m).slice(1),"指标溯源")}${map(sourceURL(s).slice(1),"数据来源")}${map(m.feature,"功能说明")}</div>`)}
      </div>`;
    get("#go").innerHTML=[
      link("../Troubleshooting.md"+(c.issue?"#"+c.issue:""),"异常排查"),
      link("../Data-Model-V0.1.md#data-reading","数据目录与字段"),
      link("../Business-Constraints.md#2-金融口径","金融口径"),
      link("../Data-Sources-V0.1.md#数据源清单","来源清单")
    ].join("");
  }
  function options() {
    const words=get("#query").value.toLowerCase().trim().split(/\s+/);
    const filtered=rows.filter(r=>words.every(word=>r.keywords.includes(word)));
    get("#matches").textContent=`找到 ${filtered.length} / ${rows.length} 项 · 保留已选项`;
    pickers.forEach((sel,i)=>{
      const other=picked[1-i];
      const choices=filtered.filter(r=>r.id!==other);
      if(!choices.some(r=>r.id===picked[i])) choices.unshift(rows.find(r=>r.id===picked[i]));
      sel.innerHTML=choices.map(r=>`<option value="${r.id}">${esc(r.option)}</option>`).join("");
      sel.value=picked[i];
    });
  }
  function render() {
    const [id,a,b]=location.hash.slice(1).split("/");
    const custom=id==="custom";
    const active=cases.find(t=>t.id===id) || cases[0];
    get("#groups").innerHTML=groups.map(([name,examples])=>
      `<a href="#${examples[0][0]}" ${!custom && active.group===name?'aria-current="true"':""}>${esc(name)}</a>`).join("");
    get("#topics").hidden=custom;
    get("#customise").hidden=!custom;
    get("#choose").toggleAttribute("aria-current",custom);
    if (custom) {
      if (index.has(a)&&index.has(b)&&a!==b) picked=[a,b];
      get("#choose").setAttribute("aria-current","true");
      options();
      compare({heading:"自选指标对照",note:"对照前先确认统计对象、时点、单位和缺项规则。两个示例各自独立，页面不会合并或重算这两个数值。",fields:picked});
    } else {
      get("#topics").innerHTML=cases.filter(t=>t.group===active.group).map(t=>
        `<a href="#${t.id}" ${t===active?'aria-current="true"':""}>${esc(t.title)}</a>`).join("");
      picked=active.fields.slice(0,2);
      get("#query").value="";
      compare(active);
    }
    document.title=(custom?"自选指标":active.title)+" · 指标口径对照 · TheWolf";
  }
  get("#choose").innerHTML=icon("flow")+"自选对照";
  get("#query").oninput=options;
  pickers.forEach((sel,i)=>sel.onchange=()=>{
    picked[i]=sel.value;
    location.hash="custom/"+picked.join("/");
  });
  window.addEventListener("hashchange",render);
  render();
})();
