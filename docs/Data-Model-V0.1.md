# 数据模型与读取方法

2026-12-26 修订（R5）。[关系图](System-Architecture/index.html#database) · [架构](Architecture-V0.1.md#data-relationships) · [清理前正文](archive/r5-20261226/Data-Model-V0.1.md.txt)

<a id="data-reading"></a>

## 从页面读数找到原件

以总市值为例。在[项目地图](Project-Map/index.html#stock-query/market-cap)选中指标，先看交易日和单位，再追到不复权收盘和已经生效的股本。用各自的 `original_id` 找原始响应。股本变动日和公告日可能不同，事后确认的股本不能当成当时已经知道的信息。

- [存储入口](../python/src/pmi/store/database.py)接收明确指定的目录，使用 SQLite WAL。当前[表定义](../python/src/pmi/store/schema.py)为版本 2，共 15 张表。新服务不扫描旧工作库和验收库。
- 代码用文本保留前导零，市场与代码一起标识证券。金融数值使用十进制文本，缺值用 `NULL`。单位按字段记录或由字段名指定。空白、停牌和真实零值分别处理。
- 每个业务事实保留所属日或报告期 `as_of_date`、披露时间 `published_at`、取得时间 `fetched_at`、来源 `source`、版本 `version` 和原件引用 `original_id`。
- [选版规则](../python/src/pmi/store/facts.py)按实体、日期、来源和指标区分记录。更正追加版本。同一组优先取披露时间较晚的记录，同一披露时间再取最高版本。无截止时间且披露时间全缺时取最高版本。指定历史时点时，先排除披露时间未知或晚于该时点的记录。日常四页展示最新入库结果。

## 目录和基础记录

| 表 | 用途 |
|---|---|
| `stock_catalog` | 沪深股票名称、拼音、上市状态与日期。以市场和代码定位，保留来源批次及原件 |
| `etf_catalog` | ETF 原名与可用的简称、拼音、管理人、跟踪指数和上市日期。字段缺失时允许留空 |
| `store_meta` | 库标识、结构版本、创建时间和可选配置摘要 |
| `original_object` | [原件](../python/src/pmi/store/originals.py)按原始字节的 SHA-256 去重。压缩正文存于 `body_zlib`，另存来源、公开参数和取得时间，重复取得记入 `other_fetches` |
| `jobs` | [任务](../python/src/pmi/store/jobs.py)的目标、范围、状态、进度、原因与请求数。`parent_id` 关联父单，`retry_of` 关联重试前的记录 |
| `quota_usage` | [额度](../python/src/pmi/store/quota.py)按证书别名和北京日期记录上限、有效期、实发 `used`、预扣 `reserved` 和校准偏移 `adjustment`。不保存密钥 |
| `user_prefs` | 自选 `favorites`、最近浏览 `recent`、下载年限 `history_years`。默认 3 年，可选 5 或 10 年 |

<a id="facts"></a>

## 八张业务事实表

| 表 | 一条记录代表什么 | 读数时要注意什么 |
|---|---|---|
| `stock_daily_price` | 一只股票一天的不复权行情 | 四价、前收、成交量（手）、成交额（元）和停牌标记 `sf` |
| `stock_capital` | 一次股本变动 | 股数以股为单位。变动日取 `bdrq`，披露日取 `plrq`，窗口前的有效股本也可作基准 |
| `stock_finance_fact` | 财务四表、分红或披露链接的一项 | `kind` 和 `item` 区分项目。数值、事件文本和正式披露链接分列，个股财报不保存全文 |
| `stock_supplement` | 经营分析或行业对比的一项 | 按维度、指标、报告期和批次核对，避免把不同维度的收入重复相加 |
| `etf_daily_fact` | 一只 ETF 某日的一类资料 | 场内行情、份额、净值、折算和分红可分别更新。单只查询与四只核心 ETF 共用。币种未知时留空 |
| `etf_report_fact` | 基金档案、公告或定期报告的一项 | 区分报告所属期、公告日和指标，按需读取持仓、行业、配置与持有人结构 |
| `index_daily_price` | 一条指数日 K | 成交量与单位一起读，成交额为元。与市场日报分开 |
| `market_turnover` | 一个市场一个交易日的 A 股成交额 | 按沪、深、北适用日期汇总，缺分项时不能用指数成交额替代 |

## 从更新记录看写入结果

[执行器](../python/src/pmi/services/runner.py)先查缺口，实际发送麦蕊请求才计入实发。合格响应的原件、事实和分项结果一起保存。补充渠道失败不撤销主源结果。重试沿用原任务范围重新查缺，已保存资料可复用。

[更新机制](Update-Mechanism/index.html) · [指标对照](Metric-Comparison/index.html) · [来源清单](Data-Sources-V0.1.md#数据源清单) · [排查记录](Troubleshooting.md#evidence)
