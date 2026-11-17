# 标的查询｜七品种数据源调研

2026-11-15 · STOCK-QUERY／DEFER-STOCK · 小任务，自检。样本摘自公开页面，每个品种只核少量记录。时间均为北京时间，另有标注时采用来源当地时区。

**现行引用（2026-11-17整理，保留11-16免费筛选决定）：** 本文只保存11-15调研事实和当时建议；下文“推荐”“备选”“需要决定”“未验证项”均为当时记录，不是一份现行取数清单，也不替代后来的美债接入结论。当前主源、核对源、条件、来源状态及流程唯一见[取数规范与清单](../Data-Sources-V0.1.md)，当前授权与行动见[status](../status.md)。付费、会员或积分来源已按11-16决定排除；未核明条件不因原调研用词而成为可用候选。本次不修改原样本、历史判断或启动后续研究。

## 给用户看的摘要

「已验证」表示看到了实际记录。文档给出的发布时间均未实测。四价指开盘、最高、最低、收盘，量额指成交量和成交额。难度包含数据整理和授权。

| 品种 | 推荐来源 | 可得字段 | 历史能查到哪天 | 何时可取 | 难度 | 主要风险 |
|---|---|---|---|---|---|---|
| [黄金 T+D](#1-黄金-td) | 上金所日报 | 四价、量额、持仓、均价 | 最早样本 2008-08-12，2024 起可按日期查 | 15:30 收盘，建议 17:00 起查（未验证） | 中 | 存储许可、早期档案 |
| [白银 T+D](#2-白银-td) | 上金所日报 | 四价、量额、持仓、均价 | 最早样本 2008-08-12，2024 起可按日期查 | 15:30 收盘，建议 17:00 起查（未验证） | 中 | 存储许可、早期档案 |
| [布伦特原油](#3-布伦特原油) | ICE 布伦特逐月期货日报 | 四价、结算价、量、持仓（文档） | 期货可购起日未验证，现货样本自 1987-05-20 | ICE 日报次晨，持仓下一营业日傍晚（文档时间） | 大 | 付费、换月价差 |
| [10 年期美债收益率](#4-10-年期美国国债收益率) | 美国财政部 | 年化收益率 | 财政部 1990-01-02，FRED 1962-01-02（已验证） | 通常次晨 06:00 夏令／07:00 冬令（文档） | 小 | 中国当日晚间仍等美国数据 |
| [30 年期美债收益率](#5-30-年期美国国债收益率) | 美国财政部 | 年化收益率 | 财政部 1990-01-02，FRED 1977-02-15（已验证） | 通常次晨 06:00 夏令／07:00 冬令（文档） | 小 | 2002–2006 年停发过 |
| [美元指数 DXY](#6-美元指数-dxy) | ICE 官方现货指数 | 官方收盘点位，第三方有四价 | ICE 产品目录列 1996 年，可购起日未验证 | 美东周一至周四对应次晨 07:15／08:15，周五对应次晨 05:00／06:00（文档） | 大 | 免费网页仅宜核对，长期使用需许可 |
| [美元/离岸人民币](#7-美元离岸人民币-usdcnh) | 香港财资市场公会（TMA） | 每日一笔参考汇率 | 2011-06-27 推出，已核 2026-11-09 至 13 | 授权渠道约 11:30，公开页延迟至少 24 小时（文档） | 中 | 免费页仅供查看，回补与许可待核 |

**建议先接两条美债。** 同一张官方表就能取得两条数据，历史可回补。金银列第二批，先确认上金所的使用许可和可补起日。布伦特期货、DXY、离岸人民币暂缓，等数据口径和使用条件确定。

**需要你决定的事项**

1. **金银历史要多长。** 可从 2024 年起，或把更早日报也纳入首批。建议先选 2024 年起，许可明确后再核补旧档。
2. **原油看哪条价格。** 建议选 ICE 近月期货结算价，能看每日结算和换月。只需油价趋势、能接受每周一次更新时，可选美国能源信息署（EIA）的「布伦特现货」。
3. **美元指数选哪一种。** 建议等 ICE 授权后接 DXY。若想先看免费指标，可单独加入美联储广义美元指数。它包含更多货币，每周才更新一次。
4. **离岸人民币选哪个时点。** 建议选香港上午 11 点参考价，按香港工作日发布。需要与国际资产收盘对照时可选伦敦当地 16:00 基准。

## 详细调研

「有／无／部分有」只针对所列来源。本轮从公开网页核对实际行情表和缺值，涉及的具体日期和数值标为「已验证」。合约规则、发布时点、授权条款和付费字段按所引资料记录，实际交付、连续历史和定时可用性均为「未验证」。建议查数时间用于后续试运行。

### 1. 黄金 T+D

1. **来源。** 主推荐上金所官方每日行情及旧日报。公开网页免费查看，无需注册或密钥。交易所对使用、传播交易信息设许可，历史产品另行申请，授权价格未核到。备选万得 Wind（第三方，上金所列名信息服务商）。通过签约账号和权限取得历史数据，按服务方案付费，具体字段、标的代码、密钥形式、存储及展示权利待核。上金所能直接追到原值，Wind 可询问更早历史或统一交付。 [上金所日报](https://www.sge.com.cn/sjzx/quotation_daily_new) · [行情产品和授权名单](https://www.sge.com.cn/sjzx/rzxxs) · [Wind 数据服务](https://www.wind.com.cn/mobile/ClientApi/zh.html)
2. **字段。** 样本已验证。开、高、低、收均有，成交量有（千克），成交额有（人民币元），市场持仓有（手），加权平均价有，单列结算价无，收益率无，涨跌额有，涨跌幅部分有，交收方向及交收量部分有。四价和均价单位为元/克，合约 1 千克/手，见合约规格。现代日报注明量额双向，且排除现货实盘大宗交易，建议保留此口径及原单位。Wind 的各字段未验证。 [上金所合约规格](https://www.sge.com.cn/cpfw/yqjy) · [2026-11-13 日报](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-11-13&end_date=2026-11-13) · [2008-08-12 日报](https://www.sge.com.cn/sjzx/mrhqsj/509677?top=789398439266459648)
3. **历史。** 最早已核到 2008-08-12，另有 2024-01-02 和近期样本。合约参数记载 2004-08-16 上市。上市到最早样本之间的覆盖、旧档实际首日和付费包覆盖未验证。2024 年起新页有日期区间和下载入口，更早数据见逐日报道。上金所另有行情走势图，可询问四价历史范围。单次下载上限、图表实际可取起日、旧档批量导出与访问限制未验证。 [合约参数表](https://www.sge.com.cn/upload/resources/file/2015/01/26/29483.pdf) · [2024-01-02 日报](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2024-01-02&end_date=2024-01-02) · [历史页](https://www.sge.com.cn/sjzx/mrhqsj) · [上金所行情走势](https://www.sge.com.cn/sjzx/mrhq)
4. **更新与修订。** 日盘 15:30 结束。公开日报首次可取时间、修订频率和更正通知机制未验证。建议后续从交易日 17:00 核对日报上的交易日期，再在下一交易日抽查是否改值，按首次取得及更正时间分别留证。 [交易时段](https://www.sge.com.cn/cpfw/yqjy)
5. **日线。** 建议用日报「收盘价」画日线，全天加权均价另列。历史规则用当日最后五笔成交的加权价作为收盘，用全天按量加权价作结算并用于清算和限价。逐笔算法的现行版本及单独结算字段尚未验证。夜盘集合竞价通常 19:50 起，连续交易 20:00 至次日 02:30，归入下一交易日。日盘分 09:00–11:30、13:30–15:30。正常周五夜盘归下周一，节前按公告，保存日报交易日期。已验证 2026-09-18 源涨跌 16.31 等于当日收盘 947.11 减 09-17 均价 930.80，两日收盘之差为 12.52。2011-08-31 旧日报注明用昨收计算。建议保留源字段定义，可比涨跌按同口径昨收计算。 [上金所交易规则历史文本第 42–43 条](https://www.sge.com.cn/upload/resources/file/2015/01/26/29483.pdf) · [夜市调整公告](https://www.sge.com.cn/searchxq/505324) · [工行夜盘归属说明](https://www.icbc.com.cn/page/721853675948769298.html) · [2011-08-31 日报](https://www.sge.com.cn/sjzx/mrhqsj/510420?top=789398439266459648) · [2026-09-17](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-09-17&end_date=2026-09-17) · [2026-09-18](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-09-18&end_date=2026-09-18)
6. **日历。** 上金所与 A 股休市公告各自生效，2026 年常规节日相近，上金所另有节前夜盘及临时安排。上金所休市显示「休市」，正常交易日则按发布窗口显示「待发布」或「该日暂无数据」。节前取消夜盘时以实际日盘或官方日报为准。 [上金所 2026 休市安排](https://www.sge.com.cn/jjsnotice/10007108) · [上交所 2026 休市安排](https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)
7. **风险。** 网页结构、访问限频和下载方式可能改变。旧档出现 `AuT+D` 写法，须固定已核别名，`mAu(T+D)` 另有身份。回补时核对原值精度、旧版单位、成交额口径和缺日期。许可须覆盖本地保存和页面展示。 [2008-08-12 日报](https://www.sge.com.cn/sjzx/mrhqsj/509677?top=789398439266459648) · [上金所行情服务](https://www.sge.com.cn/sjzx/rzxxs)

### 2. 白银 T+D

1. **来源。** 主推荐上金所官方日报及旧档，与黄金共享公开入口。免费查看，无账号或密钥，系统使用按上金所许可。备选 Wind（第三方，上金所列名，付费签约，用账号及套餐权限，密钥形式待核）。历史公告曾用 Wind 白银 T+D 结算价做图，当前交付字段、覆盖和许可未验证。优先官方日报，因为它给出白银四价和持仓原值。 [上金所日报](https://www.sge.com.cn/sjzx/quotation_daily_new) · [上金所授权名单](https://www.sge.com.cn/sjzx/rzxxs) · [Wind 数据服务](https://www.wind.com.cn/mobile/ClientApi/zh.html) · [历史公告白银结算价图](https://static.cninfo.com.cn/finalpage/2015-07-04/1201236063.PDF)
2. **字段。** 样本已验证。开、高、低、收均有，成交量有（千克），成交额有（人民币元），市场持仓有（手），加权平均价有，单列结算价无，收益率无，涨跌额有，涨跌幅部分有，交收量及方向部分有。2008 样本的交收量为空。官方报价单位元/千克，交易单位 1 千克/手，现代量额双向。Wind 字段未验证。 [白银合约参数](https://www.sge.com.cn/h5_cpfw/xhyqjshy_xq?cplx=9&parent_cplx=0&pro_id=793742434475237376) · [2026-11-13 日报](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-11-13&end_date=2026-11-13) · [2008-08-12 日报](https://www.sge.com.cn/sjzx/mrhqsj/509677?top=789398439266459648)
3. **历史。** 最早已核到 2008-08-12，另有 2024-01-02 和近期样本。官方上市日为 2006-10-30，当天日线及之后至最早样本的连续覆盖未验证。2024 起用日期区间查询，旧档可按日报回补。整段一次下载、行情走势图覆盖、访问限量及 Wind 首个可交付日待核。 [白银合约参数](https://www.sge.com.cn/h5_cpfw/xhyqjshy_xq?cplx=9&parent_cplx=0&pro_id=793742434475237376) · [2024-01-02 日报](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2024-01-02&end_date=2024-01-02) · [历史页](https://www.sge.com.cn/sjzx/mrhqsj) · [上金所行情走势](https://www.sge.com.cn/sjzx/mrhq)
4. **更新与修订。** 日盘 15:30 结束，建议 17:00 起查并在次交易日核对。实际稳定上线时刻和事后修订机制未验证。缺行先核交易日期和公告。 [交易时段](https://www.sge.com.cn/cpfw/yqjy)
5. **日线。** 建议取日报收盘价，全天加权平均价另存。结算及涨跌停板参考值按已核的字段和规则另行记录。夜盘归下一上金所交易日，集合竞价 19:50 起，连续交易通常 20:00–02:30，接当日 09:00–15:30 的分段日盘。节前按公告。已验证 2026-09-18 源涨跌 738 等于收盘 16,248 减上一日均价 15,510，两日收盘之差为 633。历史源涨跌需按对应日报定义核对。 [交易规则历史文本第 42–43 条](https://www.sge.com.cn/upload/resources/file/2015/01/26/29483.pdf) · [夜市调整公告](https://www.sge.com.cn/searchxq/505324) · [2026-09-17](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-09-17&end_date=2026-09-17) · [2026-09-18](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-09-18&end_date=2026-09-18)
6. **日历。** 使用上金所版本化交易日历，和 A 股各自判断。休市显示「休市」，正常日缺行显示「该日暂无数据」。节前夜盘停开只影响相应交易日的会话。 [上金所 2026 公告](https://www.sge.com.cn/jjsnotice/10007108) · [上交所 2026 公告](https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)
7. **风险。** 新旧网页的列名、可用字段和访问条件有变化风险。核对白银为 `Ag(T+D)`、单位为元/千克，上海银基准价及其他现货合约有独立身份。公开日报的中英版本共用交易所原值。 [上金所行情产品](https://www.sge.com.cn/sjzx/rzxxs) · [同日英文日报](https://en.sge.com.cn/data/data_daily_international_new?start_date=2026-11-13&end_date=2026-11-13)

### 3. 布伦特原油

1. **来源。** 主推荐 ICE Futures Europe 布伦特期货逐月合约原始日报，买历史包、订日终报告，需 ICE 账户与报告访问凭据，授权范围及价格按合同。优点是交易所结算及到期日可追溯。同期货备选 Databento 的 `IFEU.IMPACT`／`BRN`，第三方、注册及密钥、历史按用量或方案收费，须核 ICE 授权和使用范围。另一个候选是美国能源信息署 EIA 的 Europe Brent Spot Price FOB（`PET.RBRTED.D`，FRED 镜像 `DCOILBRENTEU`），政府公开发布第三方现货序列，网页与 XLS 免费、无密钥，EIA 接口免费但需注册及密钥。EIA 适合看现货走势，采纳时使用「布伦特现货」独立标识。 [ICE 订阅及历史包](https://www.ice.com/report-center/data-subscription) · [Databento 品种与访问](https://databento.com/catalog/ifeu/IFEU.IMPACT/futures/BRN) · [EIA 日度现货](https://www.eia.gov/dnav/pet/hist/RBRTED.htm) · [EIA 接口条件](https://www.eia.gov/opendata/register.php)
2. **字段。** ICE 日终期货文件按文档有开、高、低、收、每日结算价（美元/桶）、成交量（手）、持仓（手，第二版），成交额及收益率无。付费文件字段未取样验证。Databento 文档列四价、成交量和交易所统计，成交额及收益率无标准字段。已验证其公开目录有合约、最近价格、成交量和持仓样例，付费日终四价、结算及持仓归属日期未验证。EIA 已验证有日度现货价（美元/桶）。开、高、低均无，收部分有（每日现货收市报价这个单值），量、额、持仓、期货结算和收益率均无。 [ICE MFT 指南 §§2.1–2.2](https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf) · [Databento 交易所数据说明](https://databento.com/docs/datasets/ifeu-impact) · [EIA 现货说明](https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm)
3. **历史。** ICE 期货 1988 年推出，首日和具体套餐最早可交付日未验证。ICE 手册称订阅能取上一自然年首个营业日起的日终报告（按 2026 年为 2025 年 1 月初），更早报告另购。结算快照历史覆盖同一窗口，更早报告是否含足够的原结算价需要核对。Databento 目录标最早 2018-12-23 UTC，单合约首个交易日和各字段历史起日未验证，可按期间回补。EIA 和 FRED 已验证首个现货样本为 1987-05-20，公开 XLS 提供整段回补入口，全量未取。 [ICE 历史 FAQ](https://www.theice.com/publicdocs/futures/ICE_Brent_FAQ.pdf) · [ICE MFT 指南 §§2.1–2.2](https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf) · [Databento 目录](https://databento.com/catalog/ifeu/IFEU.IMPACT/futures/BRN) · [FRED 现货起始行](https://fred.stlouisfed.org/data/DCOILBRENTEU)
4. **更新与修订。** 未实测交付时刻。按文档，常规结算窗为伦敦 19:28–19:30，对应次日约 02:30 英国夏令／03:30 冬令。英美换时错开的周和假日按 ICE 排期，例如 2026-10-25 至 30 的临时表列能源结算窗 18:28–18:30 GMT。ICE MFT 指南的新加坡栏与北京同为 UTC+8，列次日约 05:30 首份结算快照、06:45 版含最终结算，08:30–10:00 出首份日终文件，下一 ICE 营业日约 18:00–19:00 的第二版补持仓。周五的持仓通常要等到下周首个 ICE 营业日。实际换时及延迟需复核，保留初版、最终版及更正。Databento 应核交易所正式结算标志与交付延迟。EIA 现货成批发布日值，已验证日表标 2026-11-12 更新、11-18 下次发布。FRED 日历列常见为美国中部周三 12:00（北京时间周四 01:00 夏令／02:00 冬令），假日可顺延。日历时刻是发布计划，网页实际到达和修订频率未验证，建议在对应次晨核对。 [ICE 合约页](https://www.ice.com/products/219/Brent-Crude-Oil-Futures) · [ICE 临时时段](https://www.ice.com/publicdocs/futures/Trading_Schedule_Temporary_Trading_Hours_for_DST.pdf) · [ICE MFT 发布表](https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf) · [EIA 日表](https://www.eia.gov/dnav/pet/hist/RBRTED.htm) · [FRED 现货发布日历](https://fred.stlouisfed.org/releases/calendar?rid=212&y=2026)
5. **日线。** 建议使用「布伦特近月连续（未调整）」。每个交易日选择最早到期、开场仍可交易的标准单月合约，一直选到它的最后交易日，下一交易日切换。用交易所的实际历史到期表。现行一般在交割月前第二个月的最后营业日到期，节日可能提前。2016 年 3 月合约起采用新规则。主折线取官方日结算价，四价另留，同一天关联同一合约。切换日保留原值并标记换月，可比日涨跌留空。若以后需要平滑收益，可将计算方法及结果另行登记。已验证 Databento 一期快照中相邻两个月的最新价差为 2.04 美元/桶，换月当天的实际结算价差仍待取样。到期后的 ICE Brent Index 用于现金交割。EIA 现货按原日期保存每日评估值，具体现货评估时点未验证。 [ICE 合约页](https://www.ice.com/products/219/Brent-Crude-Oil-Futures) · [历史换月规则通知](https://www.ice.com/publicdocs/circulars/15235.pdf) · [官方到期表](https://status.ice.com/products/219/Brent-Crude-Futures/expiry) · [Databento 合约列表](https://databento.com/catalog/ifeu/IFEU.IMPACT/futures/BRN) · [ICE Brent Index 说明](https://www.ice.com/brent-crude)
6. **日历。** 期货按 ICE Europe 能源合约的交易日、节假日和缩短时段，归交易所的 `TRADE_DATE`。EIA 分别记录现货观察日及各期发布日。A 股休市与两边独立。已知市场关闭显示「休市」，第二版前可显示「持仓待发布」，日历证据不足时显示「该日暂无数据」。 [ICE 休市与临时安排](https://www.ice.com/holiday-hours) · [EIA 日度历史](https://www.eia.gov/dnav/pet/hist/RBRTED.htm)
7. **风险。** 付费授权、权限到期、合约别名、换月以及日结算与收盘时点的差异是主要成本。EIA 说明历史现货购自 Refinitiv 并获准发布。FRED 系列页同时显示公共领域标签和图表版权提示，因此使用 EIA 现货前需核适用的本地保存及展示条款。 [ICE 网站使用条款](https://www.ice.com/privacy-security-center/terms-of-use) · [Databento 的 ICE 授权文件](https://api.databento.com/v0/licensing/documents/ice/ice-exchange-vendor-agreement.pdf) · [EIA 历史来源](https://www.eia.gov/analysis/handbook/pdf/STEO_Crude_Oil_Price.pdf) · [FRED 现货系列页](https://fred.stlouisfed.org/series/DCOILBRENTEU)

### 4. 10 年期美国国债收益率

1. **来源。** 主推荐美国财政部 Daily Treasury Par Yield Curve Rates 的 `10 Yr`。官方免费，无注册或密钥，有公开表、历史 CSV 和按期 XML，专属访问用量未查到。备选圣路易斯联储 FRED 的 `DGS10`，收录联储 H.15 公布的财政部收益率。公开图表和下载免费，编程接口需免费账户和密钥，按系列说明及条款注明来源。财政部适合日常，FRED 适合核对或单列更早历史。 [财政部数据说明](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed) · [FRED DGS10](https://fred.stlouisfed.org/series/DGS10) · [FRED 密钥](https://fred.stlouisfed.org/docs/api/api_key.html) · [FRED 条款](https://fred.stlouisfed.org/legal/terms/)
2. **字段。** 开、高、低、收（价格字段）、量、额、持仓均无。收益率有，固定 10 年名义期限，单位为年化百分数。财政部、H.15 和 FRED 公共样本已验证日期及单值字段。 [财政部 2026 年 11 月数据](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202611) · [FRED 样本](https://fred.stlouisfed.org/data/DGS10)
3. **历史。** 已验证财政部 1990-01-02 有值（7.94%），FRED 1962-01-02 有值（4.06%）。财政部可用静态历史档及按年／月或分页回补，FRED 支持按观察范围导出。全量文件、字段键、最大可下载区间和两边重合边界未验证。 [财政部 1990 年表](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?page=0&type=daily_treasury_yield_curve) · [财政部归档](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives) · [FRED 导出说明](https://fred.stlouisfed.org/help/graphs/share-my-fred-graph/export-options/)
4. **更新与修订。** 财政部方法说明通常在美东工作日 18:00 前出数，即北京时间次日 06:00（夏令）或 07:00（冬令）。实际准点率未验证，建议 07:30 起查。联储 H.15 定时美东 16:15（北京时间次日 04:15／05:15）。已验证 11-13 版表内最新国债值为 11-12，发布时点和数据归属日需分别检查。H.15 曾公告修订 2014-01-14 的 10 年期值，FRED 可用 ALFRED 查旧版。本轮未连续观测修订。 [财政部方法及发布时间](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology) · [H.15 发布](https://www.federalreserve.gov/releases/h15/) · [H.15 更正通知](https://www.federalreserve.gov/feeds/h15.html) · [FRED 更新方式](https://fred.stlouisfed.org/help/data/understanding-the-data/how-does-fred-update-its-database/)
5. **日线。** 建议按美国当地观察日保存财政部名义固定期限平价收益率。输入为美东约 15:30 的国债买方指示报价，约北京时间次日 03:30／04:30。财政部据此拟合收益率曲线。中国当日晚间使用已发布的最新观察值并标明日期。跨市场对齐按当时已公开的时间，收益率变化用基点。 [财政部方法](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology)
6. **日历。** 独立按财政部观察日及美国债市假日核对。SIFMA 建议 2026-11-11 休市，当日财政部无行、H.15 同日栏空，前后观察日有值，已验证。已知休市显示「美国债市休市」，正常日按发布窗口显示「待发布」或「该日暂无数据」。A 股日历单独使用。 [财政部 11 月数据](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202611) · [SIFMA 美国债市假日](https://www.sifma.org/resources/general/holiday-schedule)
7. **风险。** 财政部可能延迟发布，过去曾更换接口，2021-12-06 更换收益率曲线方法。FRED 另有转发延迟并受服务条款约束。出现渠道差异时保留两边原值、归属日和发布时间，核对修订情况再决定来源。 [财政部接口变更](https://home.treasury.gov/developer-notice-xml-changes) · [财政部方法](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology)

### 5. 30 年期美国国债收益率

1. **来源。** 主推荐美国财政部同表 `30 Yr`。官方免费，公开表、历史 CSV 和 XML 无需账户和密钥，专属访问用量未查到。备选 FRED 的 `DGS30`，收录联储 H.15 公布的财政部收益率。网页及手工导出免费，编程接口需免费注册及密钥，按 FRED 条款及系列备注注明来源。财政部适合与 10 年期同批观察，FRED 提供较早历史。 [财政部数据说明](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed) · [FRED DGS30](https://fred.stlouisfed.org/series/DGS30/) · [FRED 密钥](https://fred.stlouisfed.org/docs/api/api_key.html) · [FRED 条款](https://fred.stlouisfed.org/legal/terms/)
2. **字段。** 开、高、低、收（价格字段）、量、额、持仓均无。收益率部分有，单位为 30 年名义固定期限的年化百分数，停发区间为空。公共样本已验证日期和单值。 [财政部 2026 年 11 月数据](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202611) · [FRED 样本](https://fred.stlouisfed.org/data/DGS30)
3. **历史。** 已验证财政部 1990-01-02（8.00%）、FRED 1977-02-15（7.70%）有值。官方文档记录 2002-02-18 至 2006-02-08 停发，2006-02-09 恢复。已验证美联储历史图表的 30 年列 2006-02-08 为 `ND`，次日为 4.51%。期间长期平均收益率及外推估计应维持各自指标身份，30 年 CMT 留空。可按静态归档和期间下载回补，整个停发区间及财政部与 FRED 的历史重合未逐日验证。 [财政部 1990 年表](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?page=0&type=daily_treasury_yield_curve) · [财政部利率说明](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/) · [美联储 2012-07 报告图 40 历史表](https://www.federalreserve.gov/monetarypolicy/mpr-20120717-part2-accessible.htm) · [财政部归档](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives)
4. **更新与修订。** 与 10 年期用同一官方批次，按文档通常北京时间次日 06:00 夏令／07:00 冬令可见，具体时点未验证。H.15 美东 16:15 发布新版，FRED 可能有滞后。建议记录初次取得的版本，出现更正另存。修订实际发生率未验证。 [财政部方法及发布时间](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology) · [H.15 发布](https://www.federalreserve.gov/releases/h15/) · [FRED 版本说明](https://fred.stlouisfed.org/help/data/understanding-the-data/how-does-fred-update-its-database/)
5. **日线。** 建议取美东约 15:30 报价推导出的官方 30 年名义平价收益率，存美国当地观察日、单位 `%/年`。北京时间当日晚间显示当时已发布的最新观察及其日期，跨过停发期的图形留断点。 [财政部方法](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology) · [H.15 名义收益率注 9](https://www.federalreserve.gov/releases/h15/)
6. **日历。** 复用 10 年期的美国债市与财政部发布日历。已验证 2026-11-11 无行／空值。2002–2006 年应开市而品种停发的日期显示「该序列停发」。已知市场关闭显示「休市」，发布窗口后正常日缺值显示「该日暂无数据」。 [财政部 11 月数据](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202611) · [SIFMA 美国债市假日](https://www.sifma.org/resources/general/holiday-schedule)
7. **风险。** 历史替代值名称相近，易将长期平均、实际收益率或单只债券报价混入。财政部的发布延迟、FRED 转发延迟及数据修订均需观察。用 FRED 补更早历史前先核重叠期和口径。 [财政部利率统计](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/) · [FRED 系列说明](https://fred.stlouisfed.org/series/DGS30/)

### 6. 美元指数 DXY

1. **来源。** 主推荐指数管理方 ICE Data Indices 的 DXY 指数日终数据。公开指数资料可看，历史或日终文件需联系 ICE 获取商业订阅、账号及相应访问凭据，存储、内部计算、页面展示和派生用途看合同。备选第三方 Barchart `$DXY`／OnDemand，日终历史能力有产品说明，正式接口按用量付费、需签约和密钥，须确认有对应 ICE 指数的历史与展示权。第三个候选 Investing.com DXY 历史页，可免费查看，无需注册或密钥，使用、存储或再展示按条款要求事先书面同意。未找到同时满足免费、可持续获取、可本地存储三个条件的 DXY 来源。 [ICE 数据目录](https://developer.ice.com/fixed-income-data-services/catalog/ice-data-indices-currency-indices) · [ICE 指数平台条款](https://indices.ice.com/termsAndDisclaimers) · [Barchart 历史产品](https://www.barchart.com/forex/quotes/%24DXY/price-history/historical) · [OnDemand 计费](https://www.barchart.com/ondemand) · [Investing.com 条款](https://www.investing.com/about-us/terms-and-conditions/)
2. **字段。** ICE 方法文档列官方收盘点位，开部分有（定义开盘点位），高、低部分有（支持日内序列）。付费日线是否直接交四价未验证。指数成交量、成交额、持仓及收益率均无，点位可算涨跌。Barchart 通用历史接口支持日四价，`$DXY` 的实际输出字段未验证。Investing.com 样本已验证开、高、低、收及涨跌幅均有，量列为空，成交额、持仓及收益率无。其截点与 ICE 是否一致未验证。单位为指数点。 [ICE 方法 §4](https://www.ice.com/publicdocs/data/ICE_FX_Indexes_Methodology.pdf) · [Barchart 历史接口](https://www.barchart.com/ondemand/api/getHistory) · [Investing.com 日线样本](https://de.investing.com/indices/usdollar-historical-data)
3. **历史。** ICE 资料记载指数于 1973 年 3 月推出。ICE 外汇指数目录列历史自 1996 年，DXY 实际可购的首日及四价起点未验证。Barchart 公共产品页说明日线查阅两年，下载功能可回溯至 1980-01-01。`$DXY` 实际首日、数据是否回算及分档下载能力未验证。Investing.com 已见近期日值，实际首日与历史下载权限未验证。可向授权渠道询问批量历史包。 [ICE 指数推出时间](https://status.ice.com/forex/usdx) · [ICE 数据目录](https://developer.ice.com/fixed-income-data-services/catalog/ice-data-indices-currency-indices) · [Barchart 历史产品](https://www.barchart.com/forex/quotes/%24DXY/price-history/historical)
4. **更新与修订。** ICE 资料规定美东周一到周四 19:15 结束计算，折合北京时间次日 07:15 夏令／08:15 冬令。美东周五 17:00 结束，对应次日 05:00／06:00。可试次晨 09:00 核对官方收盘，实际交付延迟和第三方刷新时刻未验证。指数管理方会视错误的影响等情况决定是否重发。 [ICE 方法 §§4.1–4.2](https://www.ice.com/publicdocs/data/ICE_FX_Indexes_Methodology.pdf)
5. **日线。** 建议用 ICE 发布的 DXY 现货指数当日最后计算点位，按指数交易日保存。ICE 的 DX 期货结算取美东 14:59 至 15:00 的交易数据，有独立价格及量额。DXY 使用六个货币固定权重，欧元占 57.6%。下列免费替代各有一个日观测值。美联储在美东周一 16:15 发布上一工作周的逐日数据，遇美国联邦假日顺延，折合北京时间通常周二 04:15／05:15。年度权重调整可能改变历史。 [ICE 指数方法](https://www.ice.com/publicdocs/data/ICE_FX_Indexes_Methodology.pdf) · [DX 期货规范](https://www.ice.com/products/194/US-Dollar-Index-Futures) · [美联储 H.10 发布](https://www.federalreserve.gov/releases/h10/) · [权重及修订](https://www.federalreserve.gov/releases/h10/summary/default.htm)

   | 可选指数 | 与 DXY 的差别 | 历史和来源 |
   |---|---|---|
   | 美联储名义广义美元指数 `DTWEXBGS` | 货物及服务贸易加权，覆盖更多贸易伙伴，含中国、墨西哥等。基期为 2006 年 1 月 | 已验证 2006-01-02 有值。官方免费，FRED 提供下载，接口需密钥。 [样本](https://fred.stlouisfed.org/data/DTWEXBGS) · [美联储权重](https://www.federalreserve.gov/releases/h10/Weights/) |
   | 美联储名义发达经济体美元指数 `DTWEXAFEGS` | 只取广义指数中的发达经济体，货币组合及年度贸易权重仍与 DXY 不同。基期同上 | 已验证 2006-01-02 有值。官方免费，FRED 提供下载，接口需密钥。 [样本](https://fred.stlouisfed.org/data/DTWEXAFEGS) · [指数定义](https://www.federalreserve.gov/releases/h10/summary/default.htm) |

   选用任一替代指数时，建议显示其全名和发布时间，用单独序列保存，DXY 继续等待其自身授权来源。

6. **日历。** 按 ICE 指数营业日。方法文件列平日计算，圣诞、元旦及补休例外，运行时查指数公告。A 股有自己的日历。指数休市显示「休市」，应出未出按时间标注「待发布」或「该日暂无数据」。美联储替代指数按 H.10 的观察日及批量发布周期判断。 [ICE 方法 §4](https://www.ice.com/publicdocs/data/ICE_FX_Indexes_Methodology.pdf) · [美联储 H.10](https://www.federalreserve.gov/releases/h10/)
7. **风险。** 页面和商业数据的刷新、结算截点、覆盖、授权各异，网页可能限频、下线或换格式。供应商与 ICE 官方收盘的同日一致性未验证。ICE 指数平台的查看权限、自动获取和本地展示许可需要分别核对。 [ICE 平台条款](https://indices.ice.com/termsAndDisclaimers) · [Barchart 服务条款](https://www.barchart.com/legal/media/pdfs/Barchart-Master-Terms-of-Service.pdf)

### 7. 美元/离岸人民币 USDCNH

1. **来源。** 主推荐 USD/CNY(HK) Spot Rate。按 2026-08-17 版规范，香港金管局管理，香港财资市场公会 TMA 日常运作，LSEG 计算。TMA 公开页免费，无登录或密钥，发布方明确延迟至少 24 小时，非商业仅供查看。持续下载或本地展示需确认 LSEG `CNHFIX` 的授权、价格和交付凭据。备选 LSEG／FTSE Russell WMR 伦敦 16:00 即期基准，第三方基准，付费订阅、账号及相应交付凭据，具体授权范围和报价待核。TMA 的优点是固定北京时间的官方参考值。WMR 适合需要与国际资产使用相同估值时点的情况。 [TMA 规范 2026-08-17 版](https://benchmark-api.tma.org.hk/listing/6/listing_file1/Specifications%20of%20Spot%20USDCNY%28HK%29%20Rate.pdf) · [TMA 授权公告和 FAQ](https://www.tma.org.hk/TMA%20Notice%20on%20Licensing%20Regime%20with%20FAQ.pdf) · [WMR 产品](https://www.lseg.com/en/ftse-russell/benchmarks/wmr-fx-benchmarks)
2. **字段。** TMA 样本已验证有日期、单个汇率（每 1 美元折合离岸人民币，四位小数）。开、高、低均无，收部分有（固定上午参考值），量、额、持仓、收益率均无。计算用的成交量未在日表发布。WMR 按文档有固定时点即期基准，开、高、低均无，收部分有（16:00 定盘单值），量、额、持仓、收益率均无。WMR 付费数据未取样验证。 [TMA 历史页面](https://benchmark.tma.org.hk/benchmark/history/usd-cny-spot-rate) · [TMA 规范](https://benchmark.tma.org.hk/benchmark/governance/specifications) · [WMR 方法 v30](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/wmr-fx-methodology.pdf)
3. **历史。** TMA 2011-06-27 推出，2016-08-01 起改为以成交数据确定参考价。已验证公开页面最近 5 个工作日（2026-11-09 至 13）。最早可取日、日历跳转和授权历史包覆盖未验证，按区间回补的可行性待确认。WMR 即期文档列 CNH 从 2011-02-28 起，实际获准的 16:00 系列起日未验证，可向供应商询问批量历史。 [TMA 推出公告](https://www.tma.org.hk/information/news-press-releases/press-release-launch-of-spot-usdcny-hk-fixing-186) · [TMA 2016 方法变更](https://www.tma.org.hk/information/news-press-releases/transiting-tma-usdhkd-and-usdcnyhk-spot-rates-to-transactionbased-regime-282) · [WMR Spot Rates 起止表](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/methodology/wmr-spot-forward-start-and-end-dates.pdf)
4. **更新与修订。** TMA 规范写约 11:30 首发，考虑首发后 60 分钟内发现的错误。若重算，在计划发布时点后 90 分钟内公布，普通日约至 13:00。公开页按公告至少延迟 24 小时，建议次日 11:30 后核对。具体上线、特殊日安排与更正时刻未实测。WMR 伦敦 16:00 对应北京 23:00 夏令／次日 00:00 冬令。文档目标约 15 分钟后发布，遇更正可重发，实际交付时刻未验证。 [TMA 规范及更正规则](https://benchmark.tma.org.hk/benchmark/governance/specifications) · [TMA 授权公告](https://www.tma.org.hk/TMA%20Notice%20on%20Licensing%20Regime%20with%20FAQ.pdf) · [WMR 方法与发布时间](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/wmr-fx-methodology.pdf) · [WMR 重发规则](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/wmr-republication-rates-policy.pdf)
5. **日线。** 离岸现货是跨时区的场外市场，工作周内持续交易，没有统一交易所收盘。建议固定取北京 11:00 附近的香港基准，按香港日期记为「离岸人民币 11:00 参考汇率」。现行方法取 10:45–11:15 合资格成交的成交量加权中位数。若选 WMR，固定伦敦 16:00，按伦敦观察日另立序列。两个来源都保留每 1 美元折合多少离岸人民币及原精度。 [TMA 规范](https://benchmark.tma.org.hk/benchmark/governance/specifications) · [WMR 收盘基准](https://www.lseg.com/en/ftse-russell/benchmarks/wmr-fx-benchmarks)
6. **日历。** TMA 按香港工作日及基准公告，周末、香港公众假期无预期值，例如 7 月 1 日是香港公众假期。A 股单独按交易所日历判定。无合资格交易时官方可能缺值。已验证 2026-11-11 TMA 有值，当日美债无值。遇特别天气查当期安排，历史天气规则的现行适用性未验证。WMR 按自己的计算日历及特别公告。已知基准休市显示「香港参考价休市」，营业日缺值显示「该日暂无参考价」。 [香港政府公众假期](https://www.info.gov.hk/gia/general/202505/16/P2025051300353p.htm) · [上交所休市日历](https://www.sse.com.cn/disclosure/dealinstruc/closed/) · [TMA 规则与天气资料](https://benchmark.tma.org.hk/benchmark/governance/specifications) · [TMA 样本](https://benchmark.tma.org.hk/benchmark/history/usd-cny-spot-rate)
7. **风险。** 免费查看的许可范围有限，历史入口、格式和交付时刻也可能变化。不同时间的基准可能有价差，切换前应核对用途、历史覆盖和差异。2011 年推出时约 11:15 发布，和现行约 11:30 不同。历史时间应按当期规则或实际发布证据标注。 [TMA 授权公告与 FAQ](https://www.tma.org.hk/TMA%20Notice%20on%20Licensing%20Regime%20with%20FAQ.pdf) · [2011 年推出公告](https://www.tma.org.hk/information/news-press-releases/press-release-launch-of-spot-usdcny-hk-fixing-186) · [TMA 现行规格](https://benchmark.tma.org.hk/benchmark/governance/specifications)

## 通用日线记录建议

一条记录对应「同一序列、来源交易日和行版本」。同一品种可以有多个序列，例如布伦特期货日结算和现货评估。`series_id` 对应标的、取值口径及必要规则版本，来源及日历可以经固定引用读取。正式入库结构留给后续任务确定。

| 字段 | 最小含义 |
|---|---|
| `series_id`, `trade_date`, `row_version` | 标的及序列身份、来源当地交易／观察日、不可变行版本。发布版本引用具体行。 |
| `calendar_id`, `calendar_version` | 所属市场或基准日历及版本，含市场时区、夜盘归属、节假日和临时公告。 |
| `data_at`, `time_precision` | 已知的价格截点、基准时间或会话结束，存 UTC，保留证据所支持的精度。仅知日期时以 `trade_date` 和日粒度表达，时间戳允许空。 |
| `source_id`, `published_at`, `retrieved_at`, `evidence_ref` | 来源及交付渠道、实际发布时间（未知留空）、取得时间、原件指纹和行定位。可引用既有来源观察和原件，分次交付的字段关联各自的观察。 |
| `open`, `high`, `low`, `close` | 原始四价，均可空，单位由序列声明。DXY 有官方收盘点位时可只填 `close`。 |
| `value`, `value_type`, `value_unit` | 单数值系列，例如年化收益率 `%/年`、汇率 `CNH/USD`、现货评估 `USD/桶`。类型和单位可由固定序列定义读取，数值可空。 |
| `volume`, `amount`, `open_interest` | 成交量、成交额和持仓，可空。每个数记录量纲、计量范围及适用的单双边口径，成交额保留币种。 |
| `status` | 有效、待发布、缺数、撤回或停发等。字段不适用与应有字段缺失分开，市场休市可由日历推导，无需造一条价格行。 |

按口径附加 `settlement_price`、`weighted_avg_price`、`contract_id` 和换月关联。权重、截点、换月规则或单位改变时保存定义版本，量额口径须可查。原始值用精确十进制，修订追加变化行并保留旧版。每个序列声明显示主值。金银和有独立收盘字段的 DXY 用 `close`，布伦特近月用 `settlement_price`，收益率、参考汇率和现货评估用 `value`。按各自日历标注「休市／待发布／该日暂无数据／历史停发」，缺口留断点。最新已知值可附原归属日及可用时间。实际发布时间未知时，以首次实际取得作为可确认的时间证据，历史回补记录实际获取日期。 [现有数据模型](../Data-Model-V0.1.md) · [业务时间与金融口径约束](../Business-Constraints.md)

**与个股、指数共用的范围。** 建议共用逻辑记录、标的登记、十进制、来源观察、行版本和固定发布。现行 `price_row` 和 `source_price_value` 要求四价齐全，`price_type` 只允许 `unadjusted` 和 `index_points`。标的查询工作区的股票 `Price` 要求四价、成交量及成交额齐全，并校验 A 股日历。这些约束限制了现有价格事实表与入口的直接复用。建议沿用个股和指数的价格事实，收益率、固定时点汇率及仅有单点的指数用 `daily_metric` 做指标事实，有四价的新序列按各自单位、会话、换月及结算要求存储。在读取层统一映射。上述约束已静态核对仓库源码。 [当前 SQLite 定义](../../python/src/pmi/market_data/storage/schema.py#L11) · [数据模型](../Data-Model-V0.1.md)

## 少量取样记录

以下例子取自 2026-11-15 查阅的公开网页。同一上游的样本用于核对不同渠道的输出。两种语言的上金所日报在 2026-11-13 的金银各一行量价及持仓一致。 [中文日报](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-11-13&end_date=2026-11-13) · [英文日报](https://en.sge.com.cn/data/data_daily_international_new?start_date=2026-11-13&end_date=2026-11-13)

| 已验证的样本 | 核对结果 | 证据定位 |
|---|---|---|
| 黄金 T+D，2026-11-13 | 开／高／低／收 `847.20 / 847.97 / 829.00 / 837.45`，均价 `838.77`，量 `59700`、额 `50074999080`、持仓 `210300`。 | [官方日报 Au(T+D) 行](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-11-13&end_date=2026-11-13) |
| 白银 T+D，2026-11-13 | 开／高／低／收 `12194.00 / 12237.00 / 11835.00 / 11916.00`，均价 `12012.00`，量 `314314`、额 `3775548498`、持仓 `2503446`。 | [官方日报 Ag(T+D) 行](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-11-13&end_date=2026-11-13) |
| 金银早期档案 | 2008-08-12 `AuT+D` 收 `178.99`，`Ag(T+D)` 收 `3343.00`，两条均有均价、量额、持仓。2024-01-02 两条均见于新表。 | [旧日报](https://www.sge.com.cn/sjzx/mrhqsj/509677?top=789398439266459648) · [新日报起始样本](https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2024-01-02&end_date=2024-01-02) |
| 布伦特期货和现货 | Databento 目录更新时间标 2026-11-11 00:00 UTC，2027-01／02 合约最近价分别为 `92.02`、`89.98`，首个合约列量 `253564`、持仓 `400224`。EIA 1987-05-20 至 22 现货日值为 `18.63 / 18.45 / 18.55`。 | [Databento 合约快照](https://databento.com/catalog/ifeu/IFEU.IMPACT/futures/BRN) · [EIA 历史首周](https://www.eia.gov/dnav/pet/hist/RBRTED.htm) |
| 10 年、30 年美债 | 财政部 2026-11-10 为 `4.98% / 5.35%`，11-12 为 `5.10% / 5.43%`，H.15 对应日相同。11-11 财政部无行，H.15 空值。已读财政部起始行及 FRED 两条更早起始行。 | [财政部 11 月](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202611) · [联储 H.15，2026-11-13 版](https://www.federalreserve.gov/releases/h15/) · [DGS10](https://fred.stlouisfed.org/data/DGS10) · [DGS30](https://fred.stlouisfed.org/data/DGS30) |
| 30 年美债停发边界 | 美联储 2012 年报告图 40，`2006-02-08` 30 年列 `ND`，`2006-02-09` 为 `4.51%`。 | [美联储历史表](https://www.federalreserve.gov/monetarypolicy/mpr-20120717-part2-accessible.htm) |
| DXY 与替代指数 | Investing.com 2026-11-13 开／高／低／收 `103.23 / 103.44 / 103.06 / 103.41`，量空白。两条联储替代指数的 2006-01-02 首行均有值。 | [DXY 历史表](https://de.investing.com/indices/usdollar-historical-data) · [广义](https://fred.stlouisfed.org/data/DTWEXBGS) · [发达经济体](https://fred.stlouisfed.org/data/DTWEXAFEGS) |
| USDCNH | TMA 公共历史表 2026-11-09 至 13 共 5 条，11-11 `6.6738`，11-13 `6.6721`，字段为日期和单个汇率。 | [TMA 历史表](https://benchmark.tma.org.hk/benchmark/history/usd-cny-spot-rate) |

## 未验证项清单

| 范围 | 正式接入前仍需确认 |
|---|---|
| 黄金、白银 | 上金所或授权商对个人工作库、持续获取及页面展示的许可。旧档首日、缺口、下载上限、单位和涨跌规则变化。实际发布及更正时刻、独立结算字段及 Wind 交付。 |
| 布伦特 | ICE／Databento 获取小段日终历史后，核合约身份、首个可用日、完整四价和结算、跨月价差、持仓所属日期、两次交付和修订。若选 EIA，核确定时交付、确切评估时点、节假日数据日历和适用的存储展示条款。 |
| 两条美债 | 本次验证采用官方网页样本，财政部 XML 和 FRED CSV 下载未取得响应内容。待核下载边界、历史批量文件与列名、完整历史重合、30 年停发两端财政部及 FRED 原值、实际延迟和修订。 |
| DXY | ICE 的具体授权价、历史起日和四价字段。Barchart `$DXY` 付费输出首日、时段、获准用途及和 ICE 的差异。免费网页实际更新与稳定性。若选 H.10，核批量下载和修订记录。 |
| USDCNH | TMA 公开页历史日期查询未取得早期样本。授权后的历史交付、首日、延迟、特别天气和更正待核。若选 WMR，核 16:00 系列、交易日历、历史起日及两种参考值的差异。 |

本轮交付为来源调研与候选口径。产品首批范围、来源合约及日线口径待本人决定。
