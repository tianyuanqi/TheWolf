"use strict";

// 图解仅展示关键路径。表、字段和外键以实际建表语句为准，图中单列逻辑关联。
(() => {
  const {get,esc,link,map}=reader;
  const app=(file,title)=>["../../apps/desktop/src/"+file,title];
  const service=(file,title)=>["../../python/src/pmi/"+file,title];
  const data=(file,title)=>service("market_data/"+file,title);
  const db=(file,title)=>data("storage/"+file+".py",title);
  const explain=(anchor,title)=>["../Architecture-V0.1.md#"+anchor,title];
  const fix=(anchor,title)=>["../Troubleshooting.md#"+anchor,title];
  const policy=(anchor,title)=>["../Update-Mechanism/index.html#"+anchor,title];
  const guide=(anchor,title)=>["../Project-Map/index.html#"+anchor,title];
  const node=(id,name,sub,symbol,about,check,refs,shade="blue")=>({id,name,sub,symbol,about,check,refs,shade});
  const diagrams = [
    {
      id:"system",title:"系统架构",cols:3,focus:"api",
      legend:"沿箭头看谁调用谁。查询与更新在本地服务分开。",keys:["本机调用","条件联网"],
      nodes:[
        node("web","浏览器页面","React · Vite · 5173","chart",
          "行情总览、大资金动向、标的查询和数据控制台共用浏览器入口。前端负责选择、展示和提交意图。图表只消费已核对的结果。",
          "浏览器从公开连接描述找到本机服务，不能直接打开工作库或读取私有来源配置。打开历史行情、切换日期和缩放主要读取本地。",
          [app("App.tsx","页面入口"),app("browserHost.ts","连接配置"),app("apiClient.ts","本机客户端")]),
        node("api","本地接口","FastAPI · 8000","exchange",
          "Python 服务接收本机请求，核对协议、配置与服务实例。读取交给业务查询，确认后的更新交给相应协调器。请求和返回字段由统一契约约束。",
          "浏览器能打开，只说明前端可访问。先核对后端实例和只读响应，再看数据是否齐全。请求被接受时，外部数据可能仍在等待。",
          [service("api.py","服务装配"),service("http_boundary.py","请求边界"),["../../contracts/openapi.yaml","HTTP 契约"],fix("display","连接问题")]),
        node("query","业务查询","日历 · 版本 · 计算","calc",
          "总览按价格版本对齐量额。股票按观察日选可用财报与股本。单只 ETF 和观察池可以复用同源日值，观察池还核对成员、事件和有效性。",
          "金融计算和关键校验在可信本地服务执行。缺项带原因返回，缓存须匹配输入版本。读取已存事实不自动发起行情采集。",
          [service("service.py","服务入口"),data("stock_lookup/structured_view.py","个股选择"),data("etf_flow/shared.py","ETF 日值"),guide("overview/averages","周期与均线")],"teal"),
        node("timers","定时与维护","服务时钟 · 到期条件","time",
          "总览周期、股票目录和已登记基金分别判断到期。美债采用独立入口。本地完整性维护定期核对存储，不发行情请求。",
          "后台服务启动可能触发已有配置。页面定时查询进度只读原任务。文档不读取机器配置，也不启动调度。",
          [policy("periodic","更新机制"),service("periodic_scheduler.py","总览时钟"),data("stock_lookup/service.py","目录与基金"),db("maintenance","本地维护")],"violet"),
        node("jobs","任务协调","查缺 · 去重 · 分项执行","list",
          "总览、单股、单只 ETF 和控制台各自保存或追踪操作身份。按日期、资料和版本查缺，再按模块安排工作。已有有效记录时可跳过外部发送。",
          "多个入口有不同的排队、限额和重试规则。个股页遇旧股本保留未完成，控制台可让同批股本单独等候。每个入口的回执都要回原处查询。",
          [service("update_service.py","总览协调"),data("data_console.py","控制台队列"),data("etf_query/download.py","单只 ETF"),["#task","执行过程"]],"violet"),
        node("store","本地工作库","SQLite · 事实与版本","db",
          "保存价格、日指标、文档、发布记录与操作状态。读事务选取可用版本，写入经过对应的锁和事务。不同模块发布粒度各有约束。",
          "配置中的工作库和来源原件保留在本机。历史记录、当前指针和运行日志用途不同。界面能查询哪个版本，要看发布或读取规则。",
          [db("database","读写事务"),db("schema","核心表结构"),["#database","表间关系"]],"teal"),
        node("remote","外部数据源","交易所 · 管理人 · 供应商","exchange",
          "行情、份额、净值、财报和公告按各自已确定的来源取得。同名字段可能有不同单位、统计范围和可用时间。",
          "只有获准的采集才可以联网。来源清单决定准入，任务授权决定本次对象与范围。外部响应不能直接送到页面作为有效事实。",
          [["../Data-Sources-V0.1.md#数据源清单","来源清单"],["../status.md","授权与限制"],guide("source/sse-dayk/request","日 K 接口")],"amber"),
        node("verify","适配与校验","请求 · 解析 · 业务核对","check",
          "按渠道收发资料，核对状态、大小、日期、身份、精度、单位及区间完整性，向任务返回已核事实、缺项或失败原因。可复用原件时先按原范围重放。",
          "短暂网络失败、来源未公布、口径冲突分开处理。HTTP 成功不能代替业务校验。金融计算、下载、清洗和入库代码沿用服务启动版本。",
          [data("overview_transport.py","总览传输"),data("stock_lookup/market_sources.py","个股来源"),data("etf_query/official.py","基金来源"),["../../README.md#热更新","代码生效范围"]]),
        node("objects","原件与凭据","内容指纹 · 来源定位","filecheck",
          "按保留规则保存原件字节或必要凭据。SQLite 保存原件身份和事实来源关联，取得字节和登记事实是两个步骤。",
          "同一内容可由多次观察引用。仅有指纹不能保证原件字节还可读。日志用于排查，不能代替来源证据。保留及恢复按业务约束执行。",
          [db("originals","原件管理"),db("observations","来源观察"),["../Business-Constraints.md#5-数据保留与恢复","数据保留与恢复"]],"teal")
      ],
      edges:[
        ["web","api","本机 HTTP"],["api","query","读取"],["query","store","按版本读"],
        ["api","jobs","接收更新"],["timers","jobs","到期检查"],["jobs","store","查缺与保存"],
        ["jobs","verify","调用适配器"],["verify","remote","获准才发送",true],["verify","objects","保留依据"],["store","objects","按身份定位"]
      ],
      refs:[explain("data-save-read-flow","保存与读取分工"),["../../README.md#启动","运行入口"],["../Business-Constraints.md#3-关键结论与证据","证据规则"]]
    },
    {
      id:"database",title:"数据库关系",cols:4,focus:"pubrows",
      legend:"实线从引用列指向被引用表。虚线表示程序匹配或经过中间表。",keys:["直接外键","逻辑关联"],
      nodes:[
        node("current","当前选择","current_publication","check",
          "由 domain_id、subject 和 binding 确定当前选择。publication_id 引用 publication.id。查询可以通过 current_row 加速读取当前行。",
          "先看绑定范围，再查发布身份。当前指针可以变化，旧发布仍有自己的覆盖范围和输入。",
          [db("publications","发布选择"),db("index_store","指数读取")]),
        node("pub","固定发布","publication","filecheck",
          "按主题固定发布版本，包含覆盖起止、校验凭据和可选的基础发布。publication_binding 把依赖的其他发布固定到相应角色。",
          "同一标的、同一天可以有多个版本。还原增量发布时要沿 base_publication 处理被继承的内容，单看当次增量行可能少读。",
          [db("publications","解析发布"),db("snapshots","快照读取")]),
        node("pubrows","发布行","publication_row","list",
          "publication_id 指向发布。行由发布、行种类、标的、交易日和指标共同区分。projection_id 直接引用 document.id。",
          "再按行种类匹配同一文档身份的价格或指标投影。这一步由程序选表，不能把 projection_id 直接当成价格事实的行号。",
          [db("schema","外键定义"),db("publications","发布行"),explain("data-relationships","关系说明")]),
        node("projection","投影与定位","price_projection · metric_projection","tree",
          "投影保留适合读取的日期、标的与元数据，两个投影表的 id 都引用文档身份。各自的 row_id 指向 price_row.id 或 daily_metric.id。",
          "投影、事实值与发布分别存放。上证收盘去价格行，量额去日指标行。查错时核对当前版本和指标名。",
          [db("facts","事实与投影"),guide("source/sse-dayk/storage","日 K 存储")]),
        node("state","业务指针","state","history",
          "domain_id 和 key 共同定位状态，revision 引用 document.id。个股行情分段可查 price-segment，按日核对的总股本可查 api-total-shares。",
          "个股市值需要同股同日选择证据。控制台记录和证书计数也可以通过状态键保存，计数不能当作行情值。键的命名由业务代码解释。",
          [db("state","状态读写"),data("stock_lookup/structured_view.py","股本取值"),guide("metric/stock-cap/display","总市值溯源")],"violet"),
        node("doc","结构化文档","document · node · node_edge","report",
          "document.root 指向 node，node_edge 保存父子顺序与键名。报告、业务配置、事件及部分证券资料通过这些结构还原。",
          "原件关系经过 document_original。并非每个文档都附有原件，报告明细也未必单独对应一列。现行字段位置应结合业务读取器检查。",
          [db("documents","文档还原"),db("schema","文档关系"),explain("stock-query-structured-db-read","单股字段")],"violet"),
        node("provenance","行与来源","row_provenance","trace",
          "kind 和 row_id 一起定位事实，observation_id 引用 source_observation.id。locator 记录原资料中的位置，一条事实可以关联多份来源观察。",
          "row_id 可能指向不同种类的行，故该段为逻辑关联。按事实种类、行身份和观察定位一起核对。",
          [db("observations","观察与来源"),db("facts","行身份")],"teal"),
        node("facts","价格与日指标","price_row · daily_metric","bars",
          "价格行保存 opening、high、low、closing 等原精度值。日指标按 metric 保存 value、unit 和缺失原因。两类行都用 instrument_id 关联标的。",
          "交易日不能单独确定行版本。先确定发布或业务选版，再查原精度值。指数成交额和全市场成交额分属不同统计对象。",
          [db("facts","写入事实"),guide("metric/close/display","收盘点位"),["../Metric-Comparison/index.html#turnover","成交额对照"]],"teal"),
        node("etf","单只 ETF 事实","etf_query_fact","pie",
          "单只基金下载模块建表。ordinal 为主键，fund 与 fingerprint 组合唯一。kind 区分资料，as_of 记录所属日期，public_day 记录可用日期，payload 保存具体值。",
          "original_id 可为空，有值时引用原件身份。单只和观察池按身份、日期、来源与证据选择日值。折算、尾差和持有人报告还需各自的记录。",
          [data("etf_query/download.py","单只建表"),data("etf_flow/shared.py","共用日值"),guide("source/etf-shares/storage","份额入库")],"violet"),
        node("original","原件登记","original_object","db",
          "主键 id 是内容指纹，另有字节长度和媒体类型。来源观察、ETF 事实或文档可以关联同一内容。",
          "原件字节按保留规则另存。历史上已释放字节的记录仍可能保留身份，不能根据表行推断可恢复性。",
          [db("originals","原件读取"),["../Business-Constraints.md#5-数据保留与恢复","保留范围"]],"teal"),
        node("observation","来源观察","source_observation","time",
          "按 id 区分取得资料的观察，source、locator、published_at、started_at、retrieved_at 区分来源位置、发布时间与本机取得时间，object_id 关联原件。",
          "同一内容可以多次取得。观察时间、资料归属日与正式披露日各有用途。历史回看不能借用当时尚未披露的内容。",
          [db("observations","观察记录"),["../Business-Constraints.md#1-时间正确性","时间规则"]],"teal"),
        node("asset","标的身份","instrument","search",
          "id 是业务身份，记录 kind、exchange、code、name 等属性。价格行和日指标行通过 instrument_id 绑定该身份。",
          "六位代码可能对应不同市场和种类。比较前先核对证券、指数或市场序列身份，再核对日期与计量单位。",
          [db("facts","身份核对"),data("index_catalog.py","指数目录")])
      ],
      edges:[
        ["current","pub","publication_id"],["pubrows","pub","publication_id"],
        ["pubrows","projection","按种类匹配 id",true],["pubrows","doc","projection_id"],
        ["projection","facts","row_id"],["facts","asset","instrument_id"],["provenance","facts","kind ＋ row_id",true],
        ["provenance","observation","observation_id"],["observation","original","object_id"],
        ["etf","original","original_id"],["state","doc","revision"],["doc","original","经 document_original",true]
      ],
      refs:[db("schema","SQLite 核心建表语句"),data("etf_query/download.py","ETF 补充表"),explain("data-relationships","完整关系与约束")]
    },
    {
      id:"task",title:"任务执行",cols:4,focus:"accept",
      legend:"以总览手动更新为主线，第一行向右、第二行向左。下方列出例外。",keys:["正常办理","条件分支"],
      nodes:[
        node("submit","确认范围","01 · 提交一次","send",
          "先看点击时对应的交易日和历史窗口，确认后用一个请求编号提交。刷新浏览器后，仍按相同实例和配置核对原编号。",
          "浏览器查询进度和向行情来源发送是两件事。收起进度、刷新或切换页面不会在同一服务上另开一单。",
          [app("useOverviewUpdate.tsx","提交与轮询"),guide("overview/refresh","缺项更新")]),
        node("accept","核对并受理","02 · 操作身份","check",
          "后端核对服务实例、配置、请求编号与写入条件。同一意图复查原记录。已有其他总览更新运行时拒绝并发新单，受理后启动后台工作线程。",
          "受理只说明开始办理。总览请求关联保存在当前服务实例内，重启后原号可能查不到。控制台和单只下载各自保留记录，生命周期有差别。",
          [service("update_service.py","总览受理"),app("apiClient.ts","请求身份"),data("data_console.py","控制台受理")]),
        node("plan","分项查缺","03 · 日历与版本","calendar",
          "计算已收盘的交易日范围，逐项核对四个指数、量额和交易所日报。区间完整则跳过，能复用本地原件就先核验原件。",
          "控制台还会区分日常补缺和补齐历史。预览只读本地，提交时重新核对版本和选择，不能擅自扩大用户预览范围。",
          [data("overview_update.py","总览计划"),data("overview_klines.py","价格来源"),guide("data-console/preview","更新预览")]),
        node("fetch","取回资料","04 · 有缺口才外发","download",
          "按来源、标的与连续缺日拆分，遵守对应的计量、频率和时限。没有外部缺口时直接复用已核内容。四个指数价格与各市场日报有各自的执行节奏。",
          "一次确认可能产生多次发送。记账渠道按真实发送处理，HTTP 成功只代表收到响应。网络故障与业务校验失败走不同分支。",
          [data("overview_transport.py","请求与限流"),data("activity/fetch.py","日报通道"),policy("index","请求策略")]),
        node("status","按原号重读","08 · 显示已保存结果","chart",
          "前端按原请求号读取状态，显示各分项和原因。满足进度条件时可提前重读一次，结束后重新读取已保存行情。控制台的已处理可以包含失败和暂停。",
          "收起后轮询放慢，隐藏页面可暂停轮询。核对交易日与覆盖范围，再看最新图表。不能只按进度条判定全部成功。",
          [app("useOverviewUpdate.tsx","原单进度"),app("useStoredOverview.ts","读取行情"),["../Metric-Comparison/index.html#run","已处理与可重试"]],"teal"),
        node("publish","保存与发布","07 · 本地事务","db",
          "保存通过校验的事实、来源及版本，按模块切换当前选择。总览四个指数价格要成批通过，独立量额和日报分别核对。单只 ETF 和控制台允许留下已核实分项。",
          "同日同值可能复用原行。事务失败时保留已有可用资料，提交结果未确认时先回查，不能把暂存的字节直接当作已发布。",
          [db("database","事务"),db("index_store","价格发布"),db("activity_store","量额保存"),["#database","数据库关系"]],"teal"),
        node("validate","业务校验","06 · 身份、日历与单位","filecheck",
          "核对证券身份、重复与越界日期、交易日连续性、四价关系和原始单位。缺少应有输入时保留原因。不能因外部响应成功就填补缺值。",
          "仅最后一个目标收盘日尚未发布时可以进入等候。乱序、区间中间断档或口径冲突不能按迟到日放行。",
          [data("index_series_contract.py","指数契约"),data("activity/facts.py","量额事实"),guide("source/sse-dayk/fields","字段校验")],"teal"),
        node("parse","解析与辨别","05 · 响应状态与内容","report",
          "先查状态、正文大小和格式，再识别目标日与有效行。连接超时、合法空表、整段日期不符需要分别判断。复用原件也必须重新检查适用范围。",
          "查看 source.failed 的 status、code、count 与 reported，区分传输故障和来源仍在返回上一日的情况。",
          [data("overview_klines.py","日 K 解析"),data("activity/sources.py","日报解析"),fix("save","成功但未入库")],"teal"),
        node("unknown","回执不明","只查原单","search",
          "先检查原服务实例和请求号，确认任务是否仍在处理。浏览器超时不能证明后端失败。控制台等待提交结果超时后查看更新记录。",
          "后端停止后总览本次工作终止。重新读取已保存范围并确定没有在途写入后，才能按实际缺口和现有授权重新确认。",
          [fix("waiting","回执排查"),app("DataConsolePage.tsx","控制台记录")],"amber"),
        node("storage","保存受阻","核对是否已提交","minusCircle",
          "写入冲突、磁盘异常或提交状态不确定时，记录出错阶段、原请求号和已知的分项。先复查原任务回执和当前发布。",
          "提交未确认与已回滚是两种结果。保留现场，避免改表或强制重跑。数据恢复须按原有保留和授权规则处理。",
          [db("database","存储异常"),fix("save","保存排查"),["../Business-Constraints.md#5-数据保留与恢复","恢复边界"]],"amber"),
        node("late","资料迟到","同一单等待缺项","time",
          "仅缺目标收盘日时，释放写锁，先做独立项目，之后按原目标复查。最迟在目标日次日北京时间 10:00 做最后一轮。其他历史缺口单独处理。",
          "不要把该截止时间套到个股股本或已登记的 ETF。个股页、控制台、ETF 自动更新的等待方式各不相同。",
          [policy("index","总览等待"),policy("stock","个股页"),policy("console","控制台"),policy("etf","ETF 检查")],"amber"),
        node("retry","请求失败","短重试或停止","refresh",
          "仅对来源允许的临时错误做有限重试。遇限流时检查服务端等待要求。超限、拒绝访问、证书错误或业务结构异常按各通道规则停止。",
          "看 source.retry 的 wait_ms 和当前 attempt。仅对有额度的原渠道继续，不能借用其他证书。失败保留原因与已核部分。",
          [guide("source/sse-dayk/flow","指数分支"),guide("source/market-daily/flow","日报分支"),fix("quota","额度排查")],"amber")
      ],
      edges:[
        ["submit","accept","原请求号"],["accept","plan","后台办理"],["plan","fetch","取数或复用"],
        ["fetch","parse","响应或原件"],["parse","validate","解析结果"],["validate","publish","校验通过"],["publish","status","重读本地"],
        ["parse","retry","传输故障",true],["validate","late","仅缺目标日",true],["publish","storage","写入异常",true],["status","unknown","回执未知",true]
      ],
      refs:[policy("index","各类更新时间"),fix("evidence","按日志排查"),guide("overview/refresh","总览业务步骤"),["../Acceptance-Checklist.md","验收清单"]]
    }
  ];

  let current,chosen;
  const byId=id=>current.nodes.find(n=>n.id===id);
  const address=id=>"#"+current.id+"/"+id;
  const adjacent=edge=>edge.slice(0,2).includes(chosen.id);
  const refs=items=>items.map(pair=>link(...pair)).join("");
  const canvas=get("#arrows");
  function wires() {
    if(!current) return;
    const area=canvas.getBoundingClientRect();
    if(!area.width || !area.height) return;
    const rect=id=>get('[data-node="'+id+'"]').getBoundingClientRect();
    const heads=["quiet","blue","amber"].map(color=>`<marker id="end-${color}" markerWidth="7" markerHeight="8" refX="6.5" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L7 4 L0 8 L1.8 4 Z" fill="var(--wm-${color})"/></marker>`);
    const lines=current.edges.map(edge=>{
      const [a,b,,special]=edge;
      const left=rect(a),right=rect(b);
      const dx=Math.sign(Math.round(right.x-left.x)), dy=Math.sign(Math.round(right.y-left.y));
      const x0=left.x-area.x+left.width/2, y0=left.y-area.y+left.height/2;
      const x1=right.x-area.x+right.width/2, y1=right.y-area.y+right.height/2;
      const startX=x0+dx*(dy?left.width*.32:left.width/2+1);
      const startY=y0+dy*(left.height/2+1);
      const endX=x1-dx*(dy?right.width*.32:right.width/2+2);
      const endY=y1-dy*(right.height/2+2);
      const bend=Math.min(20,Math.abs(endY-startY)*.6);
      const path=dx && dy ? `M${startX} ${startY} C${startX} ${startY+dy*bend},${endX} ${endY-dy*bend},${endX} ${endY}`
        : `M${startX} ${startY} L${endX} ${endY}`;
      const color=special?"amber":adjacent(edge)?"blue":"quiet";
      return `<path d="${path}" fill="none" stroke="var(--wm-${color})" stroke-width="${adjacent(edge)?2.15:1.45}"
        ${special?'stroke-dasharray="5 3"':""} opacity="${adjacent(edge)?1:.76}" marker-end="url(#end-${color})"/>`;
    });
    canvas.innerHTML=`<defs>${heads.join("")}</defs>${lines.join("")}`;
  }
  function select(id){
    chosen=byId(id) || byId(current.focus);
    const edges=current.edges.filter(adjacent);
    const nav=edges.map(([a,b,label,dashed])=>{
      const next=a===chosen.id?b:a;
      const line=a===chosen.id? "指向 "+byId(b).name : "来自 "+byId(a).name;
      const description=byId(a).name+" → "+byId(b).name+" · "+label;
      return `<a href="${address(next)}" aria-label="${esc(description)}" data-type="${dashed?"branch":"main"}">
          ${esc(line)}<small>${esc(label)}</small></a>`;
    });
    get("#nodes").querySelectorAll("button").forEach(b=>{
      b.setAttribute("aria-pressed",b.dataset.node===chosen.id);
      b.classList.toggle("near",edges.some(([a,z])=>a===b.dataset.node||z===b.dataset.node));
    });
    get("#info").innerHTML=`<h2>${icon(chosen.symbol)}${esc(chosen.name)} <small>${esc(chosen.sub)}</small></h2>
      <dl class="grid-list">
        <dt>${current.id==="database"?"存储关系":"在这里做什么"}</dt><dd>${esc(chosen.about)}</dd>
        <dt>核对重点</dt><dd>${esc(chosen.check)}</dd>
        <dt>相邻节点</dt><dd class="neighbors">${nav.join("")}</dd>
        <dt>查看依据</dt><dd class="links">${refs(chosen.refs)}</dd>
      </dl>`;
    document.title=chosen.name+" · "+current.title+" · TheWolf";
    wires();
  }
  function render(){
    const [name,id]=location.hash.slice(1).split("/");
    const next=diagrams.find(t=>t.id===name)||diagrams[0];
    if(next!==current) {
      current=next;
      get("#diagrams").innerHTML=diagrams.map(t=>`<a href="#${t.id}" ${t===current?'aria-current="page"':""}>${esc(t.title)}</a>`).join("");
      get("#legend").innerHTML=`<span>${esc(current.legend)}</span>
        <div class="key">${current.keys.map(k=>`<span>${esc(k)}</span>`).join("")}</div>`;
      get("#nodes").style.setProperty("--cols",current.cols);
      get("#nodes").innerHTML=current.nodes.map(n=>`<button type="button" data-node="${n.id}" data-shade="${n.shade}" aria-controls="info">
        <span class="node-main">${icon(n.symbol)}${esc(n.name)}</span><small>${esc(n.sub)}</small></button>`).join("");
      get("#context").innerHTML=refs(current.refs);
    }
    select(id);
  }
  get("#nodes").onclick=e=>{
    const target=e.target.closest("button[data-node]");
    if(target) location.hash=address(target.dataset.node);
  };
  window.addEventListener("hashchange",render);
  new ResizeObserver(wires).observe(get("#plot"));
  render();
})();
