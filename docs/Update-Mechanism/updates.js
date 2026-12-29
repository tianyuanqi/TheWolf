"use strict";

// 时间轴解释用户点击时的日期边界。时钟本身不会启动任务。
(() => {
  const {get,esc,link,map} = reader;
  const source = id => sourceList.find(item => item.id === id);
  const tasks = [
    {id:"catalog",title:"股票与 ETF 目录",icon:"list",tags:["手动"],when:"点击更新目录",scope:"两份全市场目录",cost:"按麦蕊实发计",
      notes:[["请求","沪深普通 A 股与 ETF 目录各一份。北交所个股暂关。"],["复用","搜索、自选和最近浏览只使用本地记录。"]],
      sources:["catalog","fund-list"],feature:["stock-query/search","搜索与自选"]},
    {id:"index",title:"四个指数日 K",icon:"chart",tags:["手动"],when:"总览下载或更新",scope:"按指数查交易日缺段",cost:"麦蕊按缺段计",
      notes:[["总览一键更新",source("overview-run").policy[0][1]],
        ["范围","按配置年限、交易日历和指数起点裁剪。日线价格和量额同源。"],["未发布","各指数按自身最新收盘日计算涨跌、锚点和周月线。分位与国家队动向各自标日期。重试只续缺项。"]],
      feature:["overview/index","指数日 K"],sources:indices.map(row=>row[0])},
    {id:"turnover",title:"三市成交额",icon:"bars",tags:["手动"],when:"总览下载或更新",scope:"按交易所和缺日",cost:"不扣麦蕊额度",
      notes:[["口径","同日沪深 A 股板块汇总，北交所开市后再加股票日报。缺分项保留空缺。"],
        ["节奏",source("market-daily").policy[0][1]],["暂停",source("overview-run").policy[1][1]]],
      sources:["market-daily"],feature:["overview/turnover","三市合计"]},
    {id:"stock",title:"个股行情与股本",icon:"lines",tags:["手动"],when:"下载或更新个股",scope:"不复权日线、股本",cost:"按麦蕊实发计",
      notes:[["首次","在年限和上市范围内查缺，股本保留首日前的有效基准。"],["续办","停牌标记与缺线分开。市值按有效股本乘同日收盘。"]],
      sources:["mairui-stock","capital"],feature:["stock-query/market-cap","总市值依据"]},
    {id:"finance",title:"财务、经营与行业",icon:"report",tags:["手动"],when:"勾选所需资料",scope:"四表、分红或 F10",cost:"仅麦蕊计额",
      notes:[["财报","按报告期读四表，披露日单列。交易所公告索引补正式链接，不扫描个股 PDF。"],
        ["独立补充","同花顺经营分项缺维度时尝试东财。行业对比按同花顺三级行业和指标核对。补充项失败不撤销主源结果。"]],
      sources:["finance","filings","business","peers"],feature:["stock-query/finance","财务趋势"]},
    {id:"etf",title:"单只 ETF",icon:"pie",tags:["手动"],when:"下载或更新 ETF",scope:"日线、份额、净值、档案",cost:"净值和档案计额",
      notes:[["价格与份额","按交易所适配器的区间和分页处理。深市现行行情每段最多五个自然日。"],
        ["净值","先麦蕊，再由支持的管理人补缺。已核实日期不重复查。日常更新不抓取报告。"]],
      sources:["etf-quotes","etf-nav","etf-shares","etf-profile"],feature:["stock-query/etf-shares","份额与申赎"]},
    {id:"reports",title:"ETF 报告",icon:"book",tags:["手动"],when:"单独点击加载报告",scope:"公告、定期报告和折算",cost:"不扣麦蕊额度",
      notes:[["公告","沪市每页 100 条，深市每页 50 条。按已存页和区间复用，未完成页可续办。"],
        ["报告","按需处理正式 PDF。资料尚未发布或解析失败时已存日值仍可读。"]],
      sources:["etf-portfolio","etf-holders","etf-review"],feature:["stock-query/etf-portfolio","报告持仓"]},
    {id:"pool",title:"大资金动向",icon:"flow",tags:["手动","本地"],when:"更新四只核心 ETF",scope:"共用单只 ETF 日值",cost:"只计实际麦蕊发送",
      notes:[["复用","固定四只核心 ETF，可先于目录更新。切换成员和图表日期只读本地。"],
        ["缺项","按日汇总有依据的成员，并标注有效只数。机构持仓另行加载报告。"]],
      sources:["pool-flow","pool-member"],feature:["fund-flows/flow","申赎估算"]},
    {id:"console",title:"数据控制台",icon:"console",tags:["手动","本地"],when:"预览后确认批量或历史补缺",scope:"可更新的缓存标的",cost:"预览不扣额",
      notes:[["范围","单行更新接续近期缺口，历史补缺按完整设置窗口预览。确认时复查标的和日期。"],
        ["额度","按别名和北京日期从零自动计数。校准仅修正偏移，余额不足或已到期时切换可用证书。"]],
      sources:["inventory","preview","history","quota"],feature:["data-console/preview","更新预览"]},
    {id:"local",title:"进度和恢复",icon:"refresh",tags:["本地","手动"],when:"查看、取消或重试",scope:"原任务和分项",cost:"重试按实发计",
      notes:[["回执","202 代表已受理。点页头任务胶囊看原因和明细，关窗后更新继续。已补入或无新增时给出短暂提示，可在更新记录回看。"],
        ["取消","停止排队任务或等待在途请求完成。重启保留进度和实发次数，不自动补跑。"],
        ["重试","只点击重试才会重新规划原范围，绕过失败缓存，已成功资料继续复用。"]],
      sources:["runs"],feature:["data-console/runs","更新记录"]}
  ];
  const hours = [
    ["00:00","额度换日","console","按北京时间自然日区分额度。新一天默认从零计数，历史实发记录保留。",true],
    ["09:30","盘中","stock","手动请求完整日线时，仍以最近已收盘的交易日为止。",false,"休市日沿用最近已收盘的交易日。"],
    ["15:00","收盘边界","index","此时起，可把当天纳入日线范围。来源可能尚未发布。",true,"休市日没有新的收盘日，仍按最近已收盘的交易日查缺。"],
    ["18:00","盘后","etf","需要时手动更新，已取得的场内价格与待发布的净值分开处理。"]
  ];
  let selected=2, trading=true;
  const filters=["全部","手动","本地"];
  function drawHours() {
    get("#hours").innerHTML = hours.map(([time,label,, ,limit,off],i)=>{
      const idle = !trading && off;
      const form = limit ? '<rect class="core" x="-4" y="-4" width="8" height="8" transform="rotate(45)"/>' : '<circle class="core" r="4.5"/>';
      return `<button type="button" class="${limit?"limit":""} ${idle?"idle":""}" aria-pressed="${selected===i}" aria-controls="explain">
        <strong>${time}</strong><svg aria-hidden="true">
          <line class="rail" x1="0%" x2="50%" y1="9" y2="9"/><line class="rail" x1="50%" x2="100%" y1="9" y2="9"/>
          <svg x="50%" y="9" overflow="visible">${form}</svg></svg><span>${idle ? "休市" : label}</span></button>`;
    }).join("");
    const [time,label,id,normal,,off] = hours[selected];
    get("#explain").innerHTML=`<h3>${time}　${label}</h3><p>${esc(!trading && off || normal)}</p>
      <div class="links">${link("#"+id,"展开规则")}</div>`;
  }
  function details(item) {
    const {id,title,icon:symbol,when,scope,cost,notes,sources=[],feature,refs=[]} = item;
    const related = [
      feature && map(...feature),
      ...sources.map(key=>map("source/"+key+"/request",source(key).title)),
      ...refs.map(ref=>link(...ref))
    ];
    return `<details id="${id}"><summary class="columns"><strong>${icon(symbol)}${esc(title)}</strong>
        <span>${esc(when)}</span><span>${esc(scope)}</span><span>${esc(cost)}</span>${icon("chevron")}</summary>
      <div class="details-body"><dl class="grid-list">${notes.map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
        <div class="links rule">${related.filter(Boolean).join("")}</div>
      </div></details>`;
  }
  function group(element,fn) {
    element.querySelectorAll("button").forEach((b,i)=>b.onclick=()=>fn(i));
  }
  function press(element,index) {
    element.querySelectorAll("button").forEach((button,i)=>button.setAttribute("aria-pressed",i===index));
  }
  function clock() {
    drawHours();
    group(get("#hours"),i=>{
      selected=i;
      clock();
      get("#hours [aria-pressed=true]").focus({preventScroll:true});
    });
  }
  function show(index) {
    press(get("#filter"),index);
    tasks.forEach(t=>get("#"+t.id).hidden=!!index && !t.tags.includes(filters[index]));
  }
  function reveal() {
    const row=tasks.find(t=>"#"+t.id===location.hash);
    if (!row) return;
    const element=get("#"+row.id);
    if (element.hidden) show(0);
    element.open=true;
    element.scrollIntoView({block:"start"});
    element.querySelector("summary").focus({preventScroll:true});
  }
  get("#schedule").insertAdjacentHTML("afterbegin",icon("time"));
  get("#policies").insertAdjacentHTML("afterbegin",icon("list"));
  get("#schedule-hint").innerHTML=icon("book")+"时间用于演示日期边界。没有定时下载、盘后补跑或跨日自动更新。";
  get("#rules").innerHTML=tasks.map(details).join("");
  get("#filter").innerHTML=filters.map((f,i)=>`<button type="button">${f} ${i?tasks.filter(t=>t.tags.includes(f)).length:tasks.length}</button>`).join("");
  get("#related").innerHTML=[map("overview/refresh","查看缺项判断"),link("../Troubleshooting.md","更新异常排查"),
    link("../Data-Sources-V0.1.md#取数规范","取数规范"),link("../status.md","实际范围与授权")].join("");
  group(get("#filter"),show);
  group(get("#calendar"),i=>{
    trading=i===0;
    press(get("#calendar"),i);
    clock();
  });
  get("#explain").onclick = e=>{
    const target=e.target.closest("a");
    if (target && target.hash===location.hash) { e.preventDefault(); reveal(); }
  };
  window.addEventListener("hashchange",reveal);
  show(0);
  clock();
  reveal();
})();
