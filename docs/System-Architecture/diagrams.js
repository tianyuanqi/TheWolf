"use strict";

// 三张图分别说明调用、数据关系和任务生命周期。节点只链接到当前源码。
(() => {
  const {get,esc,link}=reader;
  const app=(file,title)=>["../../apps/desktop/src/"+file,title];
  const service=(file,title)=>["../../python/src/pmi/"+file,title];
  const fix=(anchor,title)=>["../Troubleshooting.md#"+anchor,title];
  const policy=(anchor,title)=>["../Update-Mechanism/index.html#"+anchor,title];
  const guide=(anchor,title)=>["../Project-Map/index.html#"+anchor,title];
  const schema=service("store/schema.py","18 张表定义");
  const node=(id,name,sub,symbol,about,check,refs,shade="blue")=>({id,name,sub,symbol,about,check,refs,shade});
  const diagrams = [
    {
      id:"system",title:"系统架构",cols:3,focus:"api",
      legend:"页面只请求本机服务。只有主动更新会进入取数流程。",keys:["本机调用","按需取数"],
      nodes:[
        node("ui","四页工作台","React · 5173","panel","行情总览、大资金动向、标的查询和数据控制台共用工作台。","检查连接、页面选择和当前标的。",
          [app("App.tsx","页面入口"),app("Workspace.tsx","导航与主题")]),
        node("client","公共客户端","同源 /api","send","浏览器经 Vite 代理访问本机。健康检查返回服务实例、库标识、结构版本和可写状态。","接口类型从 FastAPI 导出。",
          [app("web/client.ts","客户端"),app("web.d.ts","类型"),["../../contracts/web.openapi.json","OpenAPI"]]),
        node("api","FastAPI","127.0.0.1 · 8000","terminal","检查本机来源、请求参数和响应模型。请求更新返回 HTTP 202 和记录号。","受理后须按记录号查看结果。",
          [service("web/__init__.py","路由"),service("web/models.py","模型"),["../../python/run_web.py","后端入口"]]),
        node("sources","来源适配器","麦蕊与保留渠道","exchange","核对响应身份、日期、单位与字段，按数据类型形成记录。","明细资料独立保存。公告或管理人补缺失败不撤销合格主源。",
          [service("sources/core.py","响应处理"),["../Data-Sources-V0.1.md#数据源清单","来源表"]],"amber"),
        node("queue","单任务队列","计划与执行","time","提交时保存计划。执行时逐项核对缺口、证书和发送节奏。","重启只回收中断任务。手动重试续办未完成项。",
          [service("services/runner.py","执行器"),["#task","任务执行"]]),
        node("services","本地业务服务","查询、计算与预览","calc","同一套服务完成行情、估值、申赎和缓存盘点。查询与预览不自动取数。","四页共用日期窗口。单只 ETF 与观察池共用日值。",
          [service("services/__init__.py","服务入口"),guide("stock-query/market-cap","市值依据")]),
        node("store","SQLite","WAL · 版本 3","db","18 张表。版本 2 升级时以单事务增加观察池、成员和大事记，保留原有业务数据。","页面只能通过本机接口读取。",
          [schema,["#database","数据库关系"]],"teal"),
        node("receipt","结果与重试","更新记录","refresh","页头任务胶囊和更新记录读取同一份进度，按需查看分项。","关闭弹窗后任务继续。取消保留已完成数据、进度和实发次数。",
          [app("web/Jobs.tsx","任务胶囊与明细"),guide("data-console/runs","更新记录")],"teal"),
        node("views","本地视图","已存版本","chart","行情、经营资料与 ETF 报告可以独立查看。","缺值留空，核对所选日期和版本。",
          [app("web/Lookup.tsx","标的查询"),fix("display","排查显示问题")],"teal")
      ],
      edges:[["ui","client","用户操作"],["client","api","请求"],["api","services","业务调用"],
        ["services","queue","确认更新"],["queue","sources","仅缺项",true],["sources","store","合格响应"],
        ["queue","receipt","保存进度"],["services","views","本地查询"],["store","receipt","读取记录"]],
      refs:[guide("overview/index","行情总览"),["../Architecture-V0.1.md","架构正文"],["#task","查看执行过程"]]
    },
    {
      id:"database",title:"数据库关系",cols:3,focus:"facts",
      legend:"实线指向外键目标，虚线表示应用按身份、日期或范围关联。",keys:["外键","业务关联"],
      nodes:[
        node("catalog","两张目录表","股票 / ETF","list","stock_catalog、etf_catalog 按市场与代码定位，保留本次来源批次及原件号。","仅目录不计入已缓存标的。",
          [service("services/catalog.py","目录与自选"),guide("stock-query/search","本地搜索")]),
        node("original","响应原件","original_object","filecheck","合格响应按内容去重，压缩字节和公开参数留底，重复取得另作记录。","按 original_id 核对来源与取得时间。",
          [service("store/originals.py","保存原件"),schema]),
        node("facts","八张事实表","版本与所属日","db","个股四表、ETF 两表、指数日线和市场成交额保留日期、来源、版本和原件号。","报告期、披露时间和取得时间分别保存。金额按十进制文本存储。",
          [service("store/facts.py","版本选择"),["../Data-Model-V0.1.md#facts","事实表清单"]]),
        node("prefs","个人偏好","user_prefs","book","自选、最近浏览、历史年限、总览锚点与个股单股锚点保存在本机。","修改年限只改变后续范围，不删历史。",
          [service("services/catalog.py","偏好读写"),service("services/stock.py","单股锚点"),guide("overview/anchors","图上锚点"),guide("data-console/history","历史范围")],"teal"),
        node("quota","额度账本","quota_usage","calc","按证书别名与北京日期记录上限、实发、调整和预扣。","校准只修正偏移，账本不含凭据正文。",
          [service("store/quota.py","额度计量"),guide("data-console/quota","查看额度")],"teal"),
        node("jobs","任务与分项","jobs","time","父任务与子项同表。parent_id 标记归属，retry_of 关联上次尝试。","未发送的预扣在中断回收时释放。",
          [service("store/jobs.py","任务状态"),["#task","执行流程"]],"teal"),
        node("meta","库身份","store_meta","check","数据库 ID、结构版本 3 与创建时间用于识别当前库。","通过健康检查查看库标识和可写状态。",
          [service("store/database.py","初始化与只读访问"),schema]),
        node("pools","观察池与成员","首页单池绑定","list","flow_pools 保存池名和唯一首页，flow_pool_members 按市场和代码保存成员。","删池只级联删除成员关系。总览读取绑定池，大资金动向读取当前池。",
          [service("services/pools.py","池与成员"),guide("fund-flows/flow","资金汇总")],"teal"),
        node("events","政策与新闻","market_events","book","手记按原发布日期保存，全部观察池共用。","按交易日历在图上顺延，保留原始日期、备注、链接与复盘标星。",
          [service("services/events.py","大事记"),guide("fund-flows/events","大事与折算")],"teal")
      ],
      edges:[["catalog","original","original_id"],["facts","original","original_id"],["prefs","catalog","标的身份",true],
        ["jobs","quota","预扣别名和日期"],["jobs","facts","范围与结果",true],["meta","prefs","同一工作库",true],
        ["pools","facts","当前成员",true],["events","facts","交易日",true]],
      refs:[schema,["../Data-Model-V0.1.md","读取规则"],guide("data-console/inventory","盘点入口")]
    },
    {
      id:"task",title:"任务执行",cols:3,focus:"accept",
      legend:"逐项保存，失败时保留其他已完成结果。",keys:["正常执行","中断与恢复"],
      nodes:[
        node("submit","用户发起","下载 / 更新 / 报告","send","按选择范围预览缺口。控制台批量和历史补缺确认时复核日期和标的。","预览没有外部请求。",
          [policy("console","控制台预览"),guide("data-console/preview","预计次数")]),
        node("accept","受理与排队","HTTP 202","time","范围和预计次数入库，单个工作线程顺序办理。","先保留任务号，回执不明先查原单。",
          [service("web/__init__.py","受理入口"),fix("waiting","无回执")]),
        node("plan","按缺项计划","实际覆盖","search","执行时重查缺口。后续分项可能因分页、公告或补缺增加。","已完成项不重复请求。",
          [service("services/planning.py","计划"),policy("stock","个股更新")]),
        node("save","逐项保存","短事务","db","独立保存原件、事实与任务结果，前端重读已存版本。","失败与尚未发布分别显示。",
          [service("sources/core.py","保存过程"),fix("save","未见新记录")],"teal"),
        node("check","适配与核对","时间、单位、身份","check","响应通过对应来源的校验后才写入业务事实。","辅助项失败不影响合格主源。",
          [service("sources/fields.py","字段校验"),guide("overview/index","指数口径")],"teal"),
        node("send","按来源发送","额度和间隔","exchange","麦蕊在实发前记账。大批深交所请求按节奏发起，断连不自动重发。","同来源连续三次指定传输失败会暂停其余请求。",
          [service("services/runner.py","任务执行器"),policy("turnover","三市日报")]),
        node("retry","重试","仅续缺口","refresh","明确失败可随时手动重试，按原范围复查。","重试新建关联记录，保留原始原因。",
          [fix("gap","核对缺日"),guide("data-console/runs","更新记录")],"amber"),
        node("stop","取消或退出","保留已完成项","minusCircle","排队取消立即生效，运行中等在途请求保存后停止，重启不补跑。","取消中结束后再重试。",
          [app("web/Jobs.tsx","任务胶囊与明细"),service("store/jobs.py","回收中断项")],"amber")
      ],
      edges:[["submit","accept","入队"],["accept","plan","领取"],["plan","send","有缺口"],["send","check","响应"],
        ["check","save","通过"],["save","retry","有未完成项",true],["check","stop","停止后续请求",true],["stop","retry","手动续办",true]],
      refs:[guide("overview/refresh","总览更新"),policy("console","控制台"),fix("evidence","查看记录")]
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
