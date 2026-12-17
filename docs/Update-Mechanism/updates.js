"use strict";

// 触发条件来自各自的调度器。接口策略只取项目地图中的同名行。
(() => {
  const {get,esc,link,map} = reader;
  const source = id => sourceList.find(item => item.id === id);
  const rule = (id,label) => source(id).policy.find(row => row[0] === label)[1];
  const root = "../../python/src/pmi/";
  const code = (name,file) => [root + (file.startsWith("/") ? file.slice(1) : "market_data/"+file),name];
  const manual = (name,anchor) => ["../../README.md#"+anchor,name];
  const history = manual("配置历史年限","配置历史下载年限");
  const tasks = [
    {
      id:"index", title:"四个指数日 K", icon:"chart", tags:["手动"],
      when:"总览确认更新", scope:"逐段补价格，按日核对量额", cost:"按缺口实发",
      notes:[
        ["首次范围",indexRange+"。"+indexWindow],
        ["首次与增量","上证指数、科创 50 用上交所日 K。深证成指、创业板指按日期选择来源。"+rule("szse-dayk","单次范围").replace(indexRange+"。","")+" 旧区间有缺口时，日常更新也可能用到补充接口。"],
        ["保存条件","四个指数的价格一起核对，未齐保留上版。日 K 中的量额分开检查和保存。早期深市补充量额失败不会撤销合格的官方价格。"],
        ["用量",rule("sse-dayk","频率与上限")+"已有可复用证据时跳过发送。"],
        ["单次时限",rule("sse-dayk","响应与时限")],
        ["短暂失败",rule("sse-dayk","可以重试")+rule("sse-dayk","上游限流")],
        ["仅收盘迟到",rule("overview-run","收盘数据迟到")],
        ["刷新与中断",rule("overview-run","结果不明")+"刷新浏览器用原编号恢复进度，已核实原件可复用。"]
      ],
      sources:["sse-dayk","star-dayk","szse-dayk","chinext-dayk","overview-run"],
      feature:["overview/index","指数与接口"], refs:[history,code("按缺项更新","overview_update.py")]
    },
    {
      id:"turnover", title:"三市成交额", icon:"bars", tags:["手动"],
      when:"同一笔总览更新",scope:"沪深北分站补日报，按日合计",cost:"每站每日一份",
      notes:[
        ["首次与增量",indexRange+"。北市统计从开市日 2021-11-15 起。"+rule("market-daily","单次范围")],
        ["完整性","先看各交易所对应日期和 A 股类别，再按日历核对。北市开市后缺任一应有分项，三市合计留缺，不用指数成交额或零填补。"],
        ["速度",rule("market-daily","请求间隔")],
        ["单次时限",rule("market-daily","传输")],
        ["临时故障",rule("market-daily","重试")],
        ["停止和续查",rule("market-daily","停止")+"中断后保留已核实的日报，下次重新按缺口计算。收盘迟到的复查时限与同单指数一致。"]
      ],
      sources:["market-daily","overview-run"],feature:["overview/turnover","三市计算"],refs:[code("日报采集","activity/fetch.py")]
    },
    {
      id:"stock",title:"个股行情与股本",icon:"lines",tags:["手动"],
      when:"单股下载或更新",scope:"按上市日查缺，股本核到同日",cost:"行情与股本分计",
      notes:[
        ["首次与增量",indexRange+"。新股从核实的上市日起算。首次下载中断时，盘点和预览也核对已存分段和本版补缺记录，排除有凭据的上市前日期及停牌日。已存天数只看现行口径的发布行情和实存分段，旧回执和补缺记录不能单独抵扣缺日。沪深补缺日，深市现行表每段最多五个自然日，归档按日。北市首次截取整段，更新先复用原件，仍缺时按最近缺段请求一次。即使返回整段，也只补本次允许的缺日。"],
        ["股本晚到",rule("stock-job","股本晚到")+"当日收盘和同日核准股本同时具备才可算总市值。控制台的批次等待只适用于控制台。"],
        ["请求节奏",rule("szse-stock","间隔与时限")],
        ["临时故障",rule("szse-stock","短暂失败")],
        ["限流与校验",rule("szse-stock","限流和暂停")],
        ["中断","新订单未取得更新的收盘时，个股页和自选保留最近核实的收盘日与价格。新补入的中间日期留给续传。下一笔按已确认资料查缺，行情、财报各自保留可用部分。"]
      ],
      sources:["sse-stock","szse-stock","bse-stock","stock-job"],feature:["stock-query/market-cap","市值与股本"],refs:[history,code("股本核对","stock_lookup/share_capital.py")]
    },
    {
      id:"finance",title:"个股财务与公告",icon:"report",tags:["手动"],
      when:"单股或控制台选取",scope:"按分表和披露日补缺或核对更正",cost:"按证书逐次计数",
      notes:[
        ["首次与增量",rule("finance","一次多少")+"任务固定行情日与披露截止时间。公告走交易所渠道，正文链接和已核财务字段各有来源。"],
        ["证书",rule("quota","计量")+"旧单证书默认上限为每天 500 次，多证书各用配置上限。展示余额未扣旧账，实际发送前还会预留无法归属的旧账。"],
        ["麦蕊传输",rule("finance","频率与计数")],
        ["临时故障",rule("finance","短暂失败")],
        ["额度不足",rule("quota","额度不足")+"已保存分表按原目标和时点判断能否复用。"],
        ["公告",rule("filings","每页多少")+" "+rule("filings","间隔与上限")]
      ],
      sources:["finance","quota","filings","business","peers"],feature:["data-console/quota","额度显示"],refs:[manual("证书配置","数据控制台与麦蕊证书"),code("本机账本","stock_lookup/mairui_quota.py")]
    },
    {
      id:"etf",title:"单只 ETF",icon:"pie",tags:["手动","定时"],
      when:"明确下载或已登记",scope:"行情、份额、净值、报告分项续传",cost:"按渠道与缺口",
      notes:[
        ["首次与增量",indexRange+"。新任务按当前年限重算起点，旧任务重放沿用原范围。基金净值不早于成立日，日 K 与交易份额不早于上市日。查缺与去重只认单只原件，旧池同日同值也不能抵作已下载。"+rule("etf-quotes","沪市")+rule("etf-quotes","深市")],
        ["份额",rule("etf-shares","每次")+" 披露、份额确认和净值分别查缺，在「数据说明」中查看覆盖。份额和净值反向跳变、折算待核时，普通日证明不能让回执增加已核实天数。"],
        ["登记方式","在「数据说明」勾选盘后自动更新，随下载或更新保存。运行中可单独保存设置。取消后在途任务继续，后续自动重试停止。"],
        ["到点检查",rule("stock-job","盘后时段")+"后端约每 20 秒检查一次到期条件。已完成的时段不重复执行。"],
        ["时限与计量",rule("etf-quotes","间隔")+"常规直连连接或空闲读 10 秒，总传输时限 90 秒。"],
        ["请求级重试",rule("etf-quotes","短暂错误")],
        ["时段级重试",rule("stock-job","基金中断")+"停机期间不执行，重启后按登记状态和最近到期时段核对。"],
        ["部分失败",rule("etf-quotes","区间失败")]
      ],
      sources:["etf-quotes","etf-shares","etf-nav","etf-review","etf-portfolio","etf-holders","etf-return","etf-profile"],
      feature:["stock-query/download","下载与更新"],refs:[history,code("时段与重试","etf_query/download.py")]
    },
    {
      id:"console",title:"数据控制台",icon:"console",tags:["手动","本地"],
      when:"盘点、预览后确认",scope:"日常补缺与补齐历史分别预览",cost:"预览 0 次",
      notes:[
        ["读本地",rule("inventory","超时")+rule("preview","范围")],
        ["预览时限",rule("preview","重读")+rule("preview","版本")],
        ["提交范围",rule("history","范围")+rule("history","发送")+"深市 ETF 有原表前收时随行情保存。更正后只从当前版本同基金、同日、同收盘的原件补读。高低价校验未通过的原件不能恢复前收。错配的旧补写不参与去重。新原件再次确认同一前收时，沿用新原件的可知日。"],
        ["发出后",rule("runs","每次")+"来源超时和额度沿用对应通道。预计数与实发数可能因复用或重试不同。"],
        ["股本晚到",rule("runs","股本等待")+"单股股本含网络重试最多发送 5 次。个股页遇到旧日期则保留未完成，稍后手动处理。"],
        ["回执不明",rule("runs","回执不明")+"明确结束后只重试标记可重试的未完成项。受理后移出挂牌目录的 ETF 停止办理，不能转到股票渠道。"],
        ["查进度",rule("runs","轮询")]
      ],
      sources:["inventory","preview","history","runs","quota"],feature:["data-console/runs","更新记录"],refs:[code("执行队列","data_console.py")]
    },
    {
      id:"catalog",title:"股票与 ETF 目录",icon:"list",tags:["手动","定时"],
      when:"股票按天，ETF 按批",scope:"股票核对三市，ETF 核对沪深",cost:"按站点与分页",
      notes:[
        ["股票","配置了正式目录日更才会取数。"+rule("catalog","频率")+"当天已有尝试记录时不反复拉取。旧离线模式只按配置时刻检查预置三市文件。"],
        ["ETF",rule("fund-list","触发")+"同一统计日的一批沪深目录原件可在本地重放。"],
        ["传输",rule("catalog","单次范围")],
        ["失败与中断",rule("catalog","失败")+"先核对目录日期和完整性，再查单只行情。名录中出现证券并不代表已有行情。"]
      ],
      sources:["catalog","fund-list"],feature:["stock-query/search","搜索与目录"],refs:[manual("标的查询","标的查询"),code("调度入口","stock_lookup/service.py"),code("股票目录","stock_lookup/daily.py")]
    },
    {
      id:"pool",title:"观察池与自选",icon:"trace",tags:["本地"],
      when:"切日期、分组或标的",scope:"复用本地日值，核对版本",cost:"行情外发 0 次",
      notes:[
        ["大资金动向",rule("pool-flow","每次")+rule("pool-flow","版本变化")],
        ["资料变化","观察池按固定名单的交易所和代码核对上市日、交易日和可知日。目录移除成员或取消自选不影响池内身份。覆盖期内有有效份额、净值或收盘时才改用单只 ETF 日值。只有档案、公告或上市前净值时保留原发布。单只详情与观察池按相同条件切换，切换后旧份额不能补缺或覆盖新值。两页和单只下载回执另核对已确认的折算凭据，已清空的行情不恢复。旧批次的市场背景按原发布版本读取。"],
        ["自选与最近",rule("watch","每次")+"操作只改本地记录。"+rule("watch","失败")],
        ["单独的旧批次","只有另行明确范围才能采集观察池原件。"+rule("pool-batch","间隔与限额")+rule("pool-batch","失败")]
      ],
      sources:["pool-flow","pool-context","pool-member","pool-batch","watch"],feature:["fund-flows/flow","观察池计算"],refs:[code("共用日值","etf_flow/shared.py")]
    },
    {
      id:"periodic",title:"总览周期检查",icon:"time",tags:["定时"],
      when:"启动、每日 07:00",scope:"仅限配置的指数和量额，排除当天",cost:"日、月双重限制",
      notes:[
        ["生效条件","后端运行并配置周期模式，且未限定为手动。启动时先合并检查一次，07:00 之后启动会一并记为当日检查。只配置启动项时，按已选项目启动一次。"],
        ["范围","按配置的指数和量额先核对本地版本，再用当次固定窗口估算缺口。自动检查不含当天，收盘后也不会自动把当天加入该窗口。"],
        ["检查间隔","约每 15 秒判定是否到期。批次忙时稍后再查，跨过多个日期只合并一次。服务退出即停止。"],
        ["额度与异常","周期配置最高每天 80 次和 32 MiB，每月 500 次和 512 MiB，可设得更低。先核对整批预算，失败保留旧版。连接与校验按各通道执行。总览页面手动补缺另有规则。"]
      ],
      refs:[code("启动条件","/update_service.py"),code("调度","/periodic_scheduler.py"),code("范围","periodic_runtime.py"),code("额度","periodic_budget.py")]
    },
    {
      id:"treasury",title:"美债与 FRED",icon:"exchange",tags:["定时"],
      when:"每日、每月 5 日 08:00",scope:"财政部日更，FRED 核对新增日期",cost:"两来源共 60 次/月",
      notes:[
        ["生效条件","独立任务默认关闭。须在已授权范围完成首次原件清理、配置启用并显式执行写入。已安装的登录任务每 60 秒检查到期条件。"],
        ["首次与日更","历史导入另有入口。日更按月读美国财政部 10 年和 30 年名义平价收益率，只追加各序列末条之后的新日期，不改旧值。美国观察日期与北京时间的调度日分开。"],
        ["每月核对","每月 5 日 08:00 起核对切换边界后新增的待核日期。FRED 只作对照，差异不覆盖主源。超时结束的轮次可从次日 08:00 再试。"],
        ["上限","同轮同一地址最多两次，网络超时参数为 25 秒。发送前记账，失败与重试都计入每月 60 次。月核未关闭时，为 FRED 留 4 次。"],
        ["中断","休眠后查最新到期目标，按保存的月份进度及已核回执续办。达到预算边界保留进度，提交结果不明时先核对事实与记录，暂停追加。"]
      ],
      refs:[manual("美债日常更新","美债日常更新"),code("检查时间","treasury_yields/daily.py"),code("持久化计数","treasury_yields/daily_state.py")]
    },
    {
      id:"cli",title:"盘后补数工具",icon:"terminal",tags:["手动"],
      when:"命令行单次执行",scope:"指数、原观察池份额、已下载股票",cost:"按原配置",
      notes:[
        ["入口","命令行默认处理已启用指数，可单选 ETF 份额、股票日 K，或按顺序执行全部。需原有写入权限和额度。名称中的「盘后」不会创建自动任务。"],
        ["首次与补缺","指数按已配置历史窗口和交易日检查。原观察池份额先确认上市日或已有覆盖，股票只处理已下载的标的。"],
        ["失败与中断","来源、时限和重试以所选模块为准。看每个模块的已补、已齐或失败原因。指数未全部通过保留整批原价格，份额上市日无法核对则保留原份额。中断后先检查已保存部分。"]
      ],
      refs:[manual("适用范围与命令","指数日-k-盘后补数"),code("处理入口","after_close.py")]
    },
    {
      id:"local",title:"本地完整性检查",icon:"check",tags:["本地","定时"],
      when:"后端存活时检查",scope:"到期检查结构或全库完整性",cost:"行情外发 0 次",
      notes:[
        ["频率","约每 60 秒判断是否到期。结构检查间隔 24 小时，全检间隔 7 天。两项同时到期时优先全检。"],
        ["影响","维护可能清缓存、更新本地检查状态。与金融来源采集独立。没有行情请求、外部超时或额度消耗。"],
        ["异常","服务停止时停止轮询。隔离状态下清缓存并停止正常检查流程，保留现场，依照数据保护规则核对后处理。"]
      ],
      refs:[code("维护线程","storage/maintenance.py"),code("判断到期","storage/integrity.py"),["../Business-Constraints.md#5-数据保留与恢复","保留与恢复"]]
    }
  ];

  const hours = [
    ["07:00","总览周期","periodic","周期模式启用后，在启动和每天早间检查配置的项目，范围截至前一已收盘交易日。手动模式不会启动这项定时检查。"],
    ["08:00","美债日更","treasury","独立美债任务满足启用条件才检查 10 年和 30 年收益率。每月 5 日还检查新增待核日期。国内休市不改变这一时钟。"],
    ["09:30","ETF 早间","etf","只处理已登记且达到检查条件的基金。即使当天休市，也可继续核对尚未补齐的历史资料。"],
    ["10:00","上单截止","index","仅当上一目标收盘日的更新单还在等待，才做最后一轮复查。休市也可能遇到这一截止时间。到点无待办就不发请求。",true],
    ["15:00","收盘边界","index","此时起，手动确认更新可把当日纳入目标窗口。是否已有数据取决于来源的实际披露时间。",true,"休市日没有当日收盘可纳入。手动更新仍以最近已收盘的交易日为止。"],
    ["18:00","ETF 盘后","etf","交易日检查已登记的单只 ETF。任务已在办理或控制台正在更新时先跳过，之后按到期规则重查。",false,"今天跳过 18:00 这个时段。每日的 09:30 和 23:30 仍可检查，已有单的失败重试另计。"],
    ["23:30","ETF 晚间","etf","每天检查登记的 ETF。电脑休眠跨过几个时段时，下次运行按最近到期的时段检查，不逐个补跑。"]
  ];
  let selected = 4, trading = true;
  const filters = ["全部","手动","定时","本地"];
  function drawHours() {
    get("#hours").innerHTML = hours.map(([time,label,, ,limit,off],i)=>{
      const idle = !trading && off;
      const form = limit ? '<rect class="core" x="-4" y="-4" width="8" height="8" transform="rotate(45)"/>' : '<circle class="core" r="4.5"/>';
      return `<button type="button" class="${limit?"limit":""} ${idle?"idle":""}" aria-pressed="${selected===i}" aria-controls="explain">
        <strong>${time}</strong><svg aria-hidden="true">
          <line class="rail" x1="0%" x2="50%" y1="9" y2="9"/><line class="rail" x1="50%" x2="100%" y1="9" y2="9"/>
          <svg x="50%" y="9" overflow="visible">${form}</svg></svg><span>${idle ? (limit?"休市":"跳过") : label}</span></button>`;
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
  get("#schedule-hint").innerHTML=icon("book")+"这里只展示程序规则，不读取本机设置。股票目录按启动或跨日检查，手动补缺随确认发起，两者都没有固定钟点。";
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
