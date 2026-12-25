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
      ["shares","股本与收盘","计算市值要对齐哪两天？",
        "按收盘日找已经生效的股本。核对股数单位与变动日期，再看股本披露日，分清事后确认和当日已知。",["stock-shares","stock-effective","stock-close"],"capital"],
      ["income","营业收入","经营分析、财务趋势和同行表的收入能合并吗？",
        "先区分经营分项所属维度、合并报表和同行批次。对齐报告期、披露日与币种后再比较，防止把同一笔收入重复相加。",["business-income","finance-revenue","peer-operating_income_total"]],
      ["quarter","累计和单季","年度累计值可以当成第四季度收入吗？",
        "先看报表覆盖的月份。只有相同会计年度、同一范围的可比累计值，才可以相减得到单季。",["finance-revenue","finance-quarter"]],
      ["watch","自选与走势","列表和详情是不是在看同一根日 K？",
        "核对证券、列表行对应的实际交易日和图表选中日。列表展示本地返回值，切到历史日期不会改变列表对应的日期。",["watch-close","stock-close"],"display"]
    ]],
    ["ETF",[
      ["flow","单日申赎","单只和观察池里哪两个数应该相同？",
        "核对同一只 ETF 和同一交易日。两页共用日值，观察池总额只汇总当天有有效估算的成员。",["fund-flow","member-day","pool-day"],"etf"],
      ["five","近 5 日申赎","五日小计是否包含五天？",
        "先对齐窗口末日，再比较有效天数。缺资料的日期不计作零，全缺时不填金额。",["fund-total-5","member-days-5","member-valid-5"],"etf"],
      ["delta","份额变化","份额变多就一定是净申购吗？",
        "先核实折算倍率，再把前日份额调到可比口径。折算不明时保留原始差，缺同日净值时也不能估算金额。",["fund-raw","fund-change","fund-flow"],"etf"],
      ["scale","基金规模","估算规模用哪个价格？",
        "把份额单位统一成份，乘同一天的单位净值。留意币种和净值所属日。",["fund-shares","fund-nav","fund-size"],"etf"],
      ["nav","价格和净值","场内收盘、单位净值和累计净值分别回答什么？",
        "成交价格对应场内交易，单位净值对应每份资产，累计净值取管理人披露列。对齐净值归属日，留意披露可能晚于交易日。",["fund-close","fund-nav","fund-cumulative"]],
      ["discount","折溢价","价格高于哪一个净值才是溢价？",
        "比较同日场内收盘和单位净值。累计净值含历史分配信息，不能替代当日单位净值。",["fund-close","fund-nav","fund-premium"]],
      ["return","收益和基准","有区间收益，为什么收益差仍可能留空？",
        "区间收益和最大回撤描述不同风险。当前 ETF 详情未传入基准行情，仅有基金档案里的基准名称也算不出收益差。",["fund-return","fund-drawdown","base-reason"]]
    ]],
    ["观察池",[
      ["members","有效成员","四只核心 ETF 都进入当天合计了吗？",
        "看当天有有效估算的只数，再逐只核对日值。只有部分可用时，合计只表示有效成员的小计。",["pool-valid","pool-day","member-day"],"etf"],
      ["holders","机构占比","两处机构持仓占比可以怎么核对？",
        "先找同一报告期、同一份额范围和联接基金脚注。再核对分子是否已含联接、分母是否一致。报告期末和对外披露日分开看。",["fund-institution","pool-institution"]],
      ["holding-change","机构持有份额","机构份额增减能直接当占比变化吗？",
        "单只和观察池共用相邻可比期的持有份额差。机构占比还取决于当期总份额。",["fund-held-change","pool-institution-delta","pool-institution"]]
    ]],
    ["行情",[
      ["turnover","指数与三市成交额","指数副图的成交额为什么和全市场不同？",
        "指数日 K 来自麦蕊。三市成交额按沪深北交易所日报汇总，两者的证券范围不同。",["amount","market-total"],"gap"],
      ["mean","各市成交额","哪些数可以合计？",
        "先对齐交易日与金额单位。北交所开市后合计需要三市齐全，单市缺数时保留其余市场结果。",["market-sh","market-sz","market-bj"],"gap"],
      ["windows","均线与收盘","有当日收盘为什么没有 MA5？",
        "均线取含当日在内的五个有效样本。窗口起点附近样本不足时留空。",["close","ma5"]],
      ["amount-volume","成交量与成交额","量和额都来自日 K，为什么单位不同？",
        "成交量描述数量，成交额描述金额。切换副图时同时核对单位和日期。只拿收盘价乘全天成交量无法还原逐笔成交额。",["sse-volume","amount"]],
      ["szse","深市量额","深市两指数的量额与深市日报如何核对？",
        "两个指数分别保留麦蕊原值。早期 546 日已有数据，统计范围仍待独立核对，不能相加替代市场日报。",["szse-amount","chinext-amount","market-sz"],"gap"]
    ]],
    ["控制台",[
      ["quota","额度与校准","预计剩余怎样计算？",
        "同一证书、同一北京日期的上限扣除实发、校准偏移和预扣。校准可选，不会改写实发次数。",["quota-remaining","quota-adjustment","quota-reserved"],"quota"],
      ["cost","预计与实发","预览的请求数和实际消耗为什么不同？",
        "预览估算将要发送的分表请求。完成后对照本单实际用量和同一证书今日所有任务的累计，注意重试与本地复用。",["preview-cost","run-usage","quota-used"],"quota"],
      ["gaps","本次与历史","点完日常补缺后，更早的空白为什么还在？",
        "先在同一次盘点里固定一只标的和一种资料。区分这次会补的日期、窗口中更早的缺口和完整历史范围。",["history-daily","history-early","history-all"],"gap"],
      ["items","标的与资料项","选了两只标的，为什么有四项任务？",
        "标的按身份去重，资料项按标的和类型分开，外发次数还取决于来源、分页和可复用资料。",["preview-assets","preview-items","preview-cost"]],
      ["run","完成与重试","任务结束后，为什么已完成数可能小于总数？",
        "每个分项按最后一次尝试计数，只有已补入和无新增算完成。失败或暂停的分项查原因和重试按钮，已补日期另查清单。",["run-items","run-processed","run-retry"],"waiting"]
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
