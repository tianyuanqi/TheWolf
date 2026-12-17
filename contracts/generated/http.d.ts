/** 自动生成：只修改 contracts/openapi.yaml，禁止手工修补。 */
export interface paths {
    "/api/data-console": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 从本地读取缓存、逐证书额度和任务记录。 */
        get: operations["dataConsole"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightdataConsole"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-console/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 只读预览单只或全部已缓存标的的更新范围与用量。 */
        get: operations["dataConsolePreview"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightdataConsolePreview"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-console/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description 手动开始数据控制台的更新或重试。 */
        post: operations["startDataConsole"];
        delete?: never;
        options: operations["preflightstartDataConsole"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["health"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflighthealth"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/session/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["sessionReady"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightsessionReady"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["indexSeriesReady"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesReady"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/catalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["indexSeriesCatalog"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesCatalog"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/operations/{request_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        get: operations["indexSeriesOperationResult"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesOperationResult"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        get: operations["currentIndexSeries"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightcurrentIndexSeries"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/snapshots/{snapshot_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["fixedIndexSeries"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightfixedIndexSeries"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/snapshots/{snapshot_id}/evidence/{object_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["indexSeriesEvidence"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesEvidence"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/range": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        get: operations["indexSeriesRange"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesRange"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/update": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        get: operations["indexSeriesStatus"];
        put?: never;
        /** @description POST必须携带精确许可Origin；空JSON对象且最多4096字节。五元身份(instance/config/request/operation/index)重复只回放首次回执，跨身份复用409，不透明重试写入。 */
        post: operations["startIndexSeries"];
        delete?: never;
        options: operations["preflightindexSeriesStatus"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/snapshots/{snapshot_id}/calculations": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["indexSeriesCalculations"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesCalculations"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["marketActivityReady"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketActivityReady"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/operations/{request_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        get: operations["marketActivityOperation"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketActivityOperation"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        get: operations["currentMarketActivity"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightcurrentMarketActivity"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}/snapshots/{activity_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["fixedMarketActivity"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightfixedMarketActivity"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}/snapshots/{activity_id}/calculations": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["marketActivityCalculations"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketActivityCalculations"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}/snapshots/{activity_id}/evidence/{object_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        get: operations["marketActivityEvidence"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketActivityEvidence"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}/update": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["startMarketActivity"];
        delete?: never;
        options: operations["preflightstartMarketActivity"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview-update/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["overviewRun"];
        put?: never;
        /** @description 仅手动更新配置内的总览指数与量额。请求号绑定本次任务，重复请求仅重放首次回执。 */
        post: operations["startOverviewRun"];
        delete?: never;
        options: operations["preflightOverviewRun"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview-update/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["overviewUpdateStatus"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightOverviewUpdateStatus"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["etfFlowReady"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightetfFlowReady"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["currentEtfFlow"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightcurrentEtfFlow"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/snapshots/{snapshot_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        get: operations["etfFlowView"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightetfFlowView"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/snapshots/{snapshot_id}/evidence/{object_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        get: operations["etfFlowEvidence"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightetfFlowEvidence"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["startEtfFlow"];
        delete?: never;
        options: operations["preflightstartEtfFlow"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/operations/{request_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        get: operations["etfFlowOperation"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightetfFlowOperation"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/index-series/{index_id}/view": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        /** @description 按固定发布/观察返回概况或所请求范围，普通读取仅查询SQLite。 */
        get: operations["indexSeriesView"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightindexSeriesView"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-activity/{series_id}/view": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        /** @description 固定价格/anchor与活动版本绑定，按需读取单字段单周期；普通读取不重验原件。 */
        get: operations["marketActivityView"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketActivityView"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/storage/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 按固定发布/观察返回概况或所请求范围，普通读取仅查询SQLite。 */
        get: operations["marketVersions"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightmarketVersions"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/storage/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 按固定发布/观察返回概况或所请求范围，普通读取仅查询SQLite。 */
        get: operations["storageStatus"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstorageStatus"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etf-flow/snapshots/{snapshot_id}/members/{member_id}/reports/{report_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                member_id: string;
                report_id: string;
            };
            cookie?: never;
        };
        get: operations["etfFlowHolderReport"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightetfFlowHolderReport"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/catalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["stockCatalog"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockCatalog"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/quotes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["stockQuotes"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockQuotes"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/favorites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["stockFavorites"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockFavorites"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/favorite": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description POST必须携带精确许可Origin；空JSON对象且最多4096字节。五元身份(instance/config/request/operation/index)重复只回放首次回执，跨身份复用409，不透明重试写入。 */
        post: operations["setStockFavorite"];
        delete?: never;
        options: operations["preflightsetStockFavorite"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/details": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get: operations["stockDetails"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockDetails"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description POST必须携带精确许可Origin；空JSON对象且最多4096字节。五元身份(instance/config/request/operation/index)重复只回放首次回执，跨身份复用409，不透明重试写入。 */
        post: operations["startStockDownload"];
        delete?: never;
        options: operations["preflightstartStockDownload"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/materials/{kind}/{object_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
                kind: components["schemas"]["StockMaterialKind"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        get: operations["stockMaterialFile"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockMaterialFile"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/research": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get: operations["stockResearch"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockResearch"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/recent": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 按主动打开顺序读取本套本地系统的最近十家。 */
        get: operations["stockRecent"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockRecent"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/default": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description 先查最新添加的自选，再查最近浏览，返回首家有可展示详情的公司。 */
        get: operations["stockDefault"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockDefault"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/visit": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description 主动点开时按证券身份记录浏览。相同请求标识只记录一次，重放返回当前顺序。 */
        post: operations["recordStockVisit"];
        delete?: never;
        options: operations["preflightrecordStockVisit"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/peer-status": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        /** @description 读取该股同行任务状态 */
        get: operations["stockPeerDownload"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockPeerDownload"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/peer-download": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description 手动获取该股所属的一个同花顺三级行业。同股同日的进行中任务合并。 */
        post: operations["startStockPeerDownload"];
        delete?: never;
        options: operations["preflightstartStockPeerDownload"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/etf-query": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        /** @description 只读所选 ETF 在观察日可见的本地资料。默认返回基础视图。Accept 为 application/json;profile=etf-history-v1 时，另含开高低、累计净值、上交所人民币规模及盘后登记状态。相同媒体类型下，etf-shares-v1 包含历史版字段，另含原始份额差、份额与申赎核对说明和累计窗口的有效天数。etf-manager-v1 包含份额版字段，省略 as_of 且交易日历可确定目标区间时还返回 manager_coverage。 etf-availability-v1 沿用管理人版本，并提供可选的结构化下载结果。查询另含累计窗口的计算状态。 etf-report-fields-v1 提供逐字段的报告期。etf-estimates-v1 另含普通日估算标记、收益资料缺项以及同币种小计的有效日、目标日和估算日期。etf-estimates-v2 另含按指标独立定位的最新行和有效窗口。etf-estimates-v3 另含场内涨跌幅的比较基数或缺项原因。 */
        get: operations["stockEtfQuery"];
        put?: never;
        post?: never;
        delete?: never;
        options: operations["preflightstockEtfQuery"];
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{stock_id}/etf-download": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description 为所选 ETF 启动或续做下载。相同请求标识和相同操作返回该基金的任务状态。新任务可用 after_close 设置单只盘后更新登记。显式传入 after_close，或在 Accept 中使用 application/json 的 etf-history-v1、etf-shares-v1、etf-manager-v1 任一 profile 时，回执包含 after_close。 etf-availability-v1 沿用管理人版本，并提供可选的结构化下载结果。查询另含累计窗口的计算状态。 */
        post: operations["startStockEtfDownload"];
        delete?: never;
        options: operations["preflightstartStockEtfDownload"];
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** @enum {string} */
        DataConsoleKind: "price" | "shares" | "finance" | "nav" | "holdings";
        DataConsoleCoverage: {
            first: components["schemas"]["Day"] | null;
            last: components["schemas"]["Day"] | null;
            gaps: components["schemas"]["Day"][];
            issue: string;
            count: number;
            paused: boolean;
        };
        DataConsoleAsset: {
            id: components["schemas"]["StockLookupId"];
            name: string;
            /** @enum {string} */
            kind: "stock" | "etf";
            saved_at: string | null;
            cached: boolean;
            materials: {
                price?: components["schemas"]["DataConsoleCoverage"];
                shares?: components["schemas"]["DataConsoleCoverage"];
                finance?: components["schemas"]["DataConsoleCoverage"];
                nav?: components["schemas"]["DataConsoleCoverage"];
                holdings?: components["schemas"]["DataConsoleCoverage"];
            };
        };
        DataConsoleCertificate: {
            alias: string;
            account: string;
            limit: number;
            used: number;
            remaining: number;
            current: boolean;
        };
        DataConsoleItem: {
            asset: components["schemas"]["StockLookupId"];
            name: string;
            kind: components["schemas"]["DataConsoleKind"];
            /** @enum {string} */
            status: "queued" | "running" | "updated" | "current" | "failed" | "paused";
            note: string;
            dates: components["schemas"]["Day"][];
            reused?: number;
            used: number;
        };
        DataConsoleRun: {
            id: components["schemas"]["RequestId"];
            title: string;
            started: string;
            certificate: {
                alias: string;
                account: string;
            } | null;
            items: components["schemas"]["DataConsoleItem"][];
            used: number;
            active: boolean;
            retry: boolean;
            waiting: boolean;
        };
        DataConsoleSnapshot: {
            day: components["schemas"]["Day"];
            disk_bytes: number | null;
            disk_at: string | null;
            certificates: components["schemas"]["DataConsoleCertificate"][];
            certificate_notice: string;
            legacy_used: number;
            assets: components["schemas"]["DataConsoleAsset"][];
            runs: components["schemas"]["DataConsoleRun"][];
            /** @description 仅 quick=1 冷启动时可返回。清单只含首批已核实的标的，须随后完整读取，再计数或开启更新。 */
            inventory_pending?: boolean;
        };
        DataConsolePriceWindow: {
            asset: components["schemas"]["StockLookupId"];
            name: string;
            /** @enum {string} */
            kind: "price" | "shares";
            first: components["schemas"]["Day"];
            last: components["schemas"]["Day"];
            missing: components["schemas"]["Day"][];
            earlier: number;
        };
        DataConsolePreview: {
            /** @description console-scope-v1 客户端可见的更新范围说明，包括财报分表、净值、持仓及不在当前挂牌目录的 ETF 跳过原因 */
            scope_notes?: string[];
            price_windows?: components["schemas"]["DataConsolePriceWindow"][];
            assets: number;
            items: number;
            estimated: number;
            preview_id: components["schemas"]["ObjectId"];
            certificate: {
                alias: string;
                account: string;
                limit: number;
                used: number;
                remaining: number;
            } | null;
            legacy_used: number;
        };
        DataConsoleRequest: {
            retry: components["schemas"]["RequestId"];
        } | {
            asset: components["schemas"]["StockLookupId"] | null;
            preview_id: components["schemas"]["ObjectId"];
            /** @enum {string} */
            price_scope?: "daily" | "history";
            kinds: components["schemas"]["DataConsoleKind"][];
        };
        DataConsoleAccepted: {
            id: components["schemas"]["RequestId"];
        };
        Health: {
            /** @constant */
            status: "ok";
            /** @constant */
            service: "thewolf-local-service";
            /** @constant */
            storage: "sqlite";
        };
        /** @description 内容或观察SHA-256；不是job ID或Git提交。 */
        ObjectId: string;
        Day: string;
        /** @description 原十进制点位字符串；单位与精度引用既有指数数据约定，不作浮点转换。 */
        Point: string;
        Percent: string;
        EvidenceRef: {
            object_id: components["schemas"]["ObjectId"];
            locator: string;
        };
        Bar: {
            trade_date: components["schemas"]["Day"];
            open: components["schemas"]["Point"];
            high: components["schemas"]["Point"];
            low: components["schemas"]["Point"];
            close: components["schemas"]["Point"];
            evidence_refs: components["schemas"]["EvidenceRef"][];
        };
        SourceRow: {
            trade_date: components["schemas"]["Day"];
            open: components["schemas"]["Point"];
            high: components["schemas"]["Point"];
            low: components["schemas"]["Point"];
            close: components["schemas"]["Point"];
            locator: string;
            raw_values: {
                open: string;
                high: string;
                low: string;
                close: string;
            } & {
                [key: string]: string;
            };
        };
        /** @enum {string} */
        Source: "eastmoney" | "tencent" | "csindex";
        Evidence: {
            source: components["schemas"]["Source"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            rows: components["schemas"]["SourceRow"][];
        };
        TencentSourceContract: {
            /** @constant */
            date_selection: "exclude earlier rows; reject later, duplicate or unordered dates; retain original array index";
            /** @constant */
            identity_basis: "PLAN-P01 official factsheet; H00300/N00300 excluded";
            /** @constant */
            normalization: "decimal-two-places-v1";
            /** @constant */
            publication_time: "unknown";
            /** @constant */
            request_qfq_semantics: "SDK compatibility parameter; price index day only";
            sources: {
                csindex: string;
                tencent: string;
            };
            /** @constant */
            tencent_branch: "day";
            unused_fields: string[];
            /** @constant */
            version: "csi300-tencent-exact-ohlc-v2";
        };
        SourceContract: components["schemas"]["TencentSourceContract"];
        Summary: {
            close: components["schemas"]["Point"];
            trade_date: components["schemas"]["Day"];
            daily_change_pct: components["schemas"]["Percent"] | null;
            reason: "first_row_without_previous_close" | null;
            /** @constant */
            formula_version: "adjacent-expected-close-pct-half-up-v1";
            input_refs: {
                close: components["schemas"]["Point"];
                trade_date: components["schemas"]["Day"];
                evidence_refs: components["schemas"]["EvidenceRef"][];
            }[];
        };
        RetrievalSource: {
            source: components["schemas"]["Source"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            started_at: string;
            completed_at: string;
            published_at: null;
        };
        Retrieval: {
            observed_at: string;
            snapshot_id: components["schemas"]["ObjectId"];
            sources: components["schemas"]["RetrievalSource"][];
        };
        CompletionBasis: {
            coverage: string[];
            limits: string;
            rule: string;
            sources: {
                sha256: string;
                url: string;
            }[];
            version: string;
        };
        Instrument: {
            /** @constant */
            code: "000300";
            /** @constant */
            frequency: "daily";
            /** @constant */
            id: "csi:000300:price";
            /** @constant */
            name: "沪深300";
            /** @constant */
            provider: "中证";
            /** @constant */
            return_type: "price";
        };
        Window: {
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
            /** @constant */
            expected_count: 260;
            /** @constant */
            actual_count: 260;
        };
        IndexView: {
            bars: components["schemas"]["Bar"][];
            calendar_dates: components["schemas"]["Day"][];
            completion_basis: components["schemas"]["CompletionBasis"];
            evidence: components["schemas"]["Evidence"][];
            instrument: components["schemas"]["Instrument"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            schema_version: "csi300-price-snapshot-v1";
            source_contract: components["schemas"]["SourceContract"];
            summary: components["schemas"]["Summary"];
            /** @constant */
            timezone: "Asia/Shanghai";
            /** @constant */
            unit: "点";
            window: components["schemas"]["Window"];
            snapshot_id: components["schemas"]["ObjectId"];
            observation_id: components["schemas"]["ObjectId"];
            retrieval: components["schemas"]["Retrieval"];
        };
        UpdateRequest: Record<string, never>;
        Ready: {
            /** @constant */
            status: "ready";
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            instance_id: components["schemas"]["PublicInstanceId"];
            data_scope_id: components["schemas"]["PublicDigest"];
            config_id: components["schemas"]["PublicDigest"];
            /** @constant */
            identity_format: "wolf-config-v2";
        };
        /** @constant */
        InternalError: "Internal Server Error";
        IndexEvidence: {
            snapshot_id: components["schemas"]["ObjectId"];
            observation_id: components["schemas"]["ObjectId"];
            source: components["schemas"]["Source"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            rows: components["schemas"]["SourceRow"][];
            retrieval: components["schemas"]["RetrievalSource"];
            verification: string;
            unused_fields: string[];
            text_preview: string;
            preview_truncated: boolean;
        };
        PublicInstanceId: string;
        PublicDigest: string;
        RequestId: string;
        BoundaryError400: {
            detail: {
                /** @enum {string} */
                code: "invalid_headers" | "connection_context_required" | "connection_context_invalid" | "invalid_preflight";
                message: string;
            };
        };
        BoundaryError403: {
            detail: {
                /** @enum {string} */
                code: "bad_host" | "bad_origin" | "bad_fetch_metadata" | "client_marker_required" | "update_disabled" | "index_update_disabled";
                message: string;
            };
        };
        BoundaryError404: {
            detail: {
                /** @enum {string} */
                code: "route_not_found";
                message: string;
            };
        };
        BoundaryError405: {
            detail: {
                /** @enum {string} */
                code: "method_not_allowed";
                message: string;
            };
        };
        BoundaryError409: {
            detail: {
                /** @enum {string} */
                code: "connection_context_mismatch" | "request_id_conflict";
                message: string;
            };
        };
        BoundaryError415: {
            detail: {
                /** @enum {string} */
                code: "unsupported_media_type";
                message: string;
            };
        };
        BoundaryError422: {
            detail: {
                /** @enum {string} */
                code: "invalid_request";
                message: string;
            };
        };
        BoundaryError503: {
            detail: {
                /** @enum {string} */
                code: "operation_capacity_exceeded";
                message: string;
            };
        };
        /** @enum {string} */
        IndexSeriesId: "csi:000300:price" | "sse:000001:price" | "csi:000852:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price";
        /** @enum {string} */
        IndexSeriesSource: "csindex" | "cnindex" | "eastmoney" | "sse" | "szse";
        /** @enum {string} */
        IndexSeriesSourcePolicy: "index-csindex-eastmoney-exact-v1" | "index-cnindex-eastmoney-rounding-aware-v1" | "index-official-daily-v3";
        /** @description 官方原值以十进制字符串保留两位或四位；深圳四位值仅核验时HALF_UP到两位，不改写存储或计算输入。 */
        IndexSeriesPoint: string;
        IndexSeriesRawPoint: string;
        IndexSeriesRawPriceFields: {
            open: components["schemas"]["IndexSeriesRawPoint"];
            high: components["schemas"]["IndexSeriesRawPoint"];
            low: components["schemas"]["IndexSeriesRawPoint"];
            close: components["schemas"]["IndexSeriesRawPoint"];
        };
        IndexSeriesComparisonFields: {
            open: components["schemas"]["Point"];
            high: components["schemas"]["Point"];
            low: components["schemas"]["Point"];
            close: components["schemas"]["Point"];
        };
        /** @enum {string} */
        IndexSeriesField: "open" | "high" | "low" | "close";
        IndexSeriesNetworkPolicy: {
            max_attempts: number;
            max_bytes: number;
            /** @constant */
            max_response_bytes: 1048576;
            /** @constant */
            min_host_interval_seconds: 5;
            /** @constant */
            deadline_seconds: 45;
        };
        IndexSeriesPolicy: {
            /** @constant */
            feature_version: "index-series-v2";
            /** @constant */
            catalog_version: "index-catalog-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            /** @enum {integer} */
            window_years: 3 | 5 | 10;
            source_policy_versions: components["schemas"]["IndexSeriesSourcePolicy"][];
            network: components["schemas"]["IndexSeriesNetworkPolicy"];
            periodic?: components["schemas"]["OverviewPeriodicPolicy"];
        };
        IndexSeriesReady: {
            /** @constant */
            status: "ready";
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            instance_id: components["schemas"]["PublicInstanceId"];
            data_scope_id: components["schemas"]["PublicDigest"];
            config_id: components["schemas"]["PublicDigest"];
            /** @constant */
            identity_format: "wolf-index-config-v2";
            /** @constant */
            feature_version: "index-series-v2";
            write_indices: components["schemas"]["IndexSeriesId"][];
            startup_indices: components["schemas"]["IndexSeriesId"][];
            policy: components["schemas"]["IndexSeriesPolicy"];
        };
        IndexSeriesCatalogEntry: {
            index_id: components["schemas"]["IndexSeriesId"];
            code: string;
            name: string;
            full_name: string | null;
            /** @enum {string} */
            provider: "csindex" | "cnindex" | "sse" | "szse";
            /** @constant */
            return_type: "price";
            /** @constant */
            frequency: "daily";
            aliases: string[];
            /** @enum {integer} */
            storage_decimals: 2 | 4;
            source_policy_version: components["schemas"]["IndexSeriesSourcePolicy"];
            capabilities: {
                /** @constant */
                ohlc: "available";
                /** @constant */
                amount: "unavailable";
                /** @constant */
                valuation: "unavailable";
            };
            limitations: string[];
            writable: boolean;
        };
        IndexSeriesCatalog: {
            /** @constant */
            catalog_version: "index-catalog-v1";
            query: string | null;
            resolved_index_id: components["schemas"]["IndexSeriesId"] | null;
            indices: components["schemas"]["IndexSeriesCatalogEntry"][];
        };
        IndexSeriesInstrument: {
            id: components["schemas"]["IndexSeriesId"];
            code: string;
            name: string;
            full_name: string | null;
            /** @enum {string} */
            provider: "csindex" | "cnindex" | "sse" | "szse";
            /** @constant */
            return_type: "price";
            /** @constant */
            frequency: "daily";
        };
        IndexSeriesWindow: {
            /** @enum {string} */
            version: "three-natural-years-before-shanghai-day-v1" | "three-natural-years-through-shanghai-close-v1" | "overview-before-shanghai-day-v2" | "overview-through-shanghai-close-v2";
            anchor_date: components["schemas"]["Day"];
            natural_start: components["schemas"]["Day"];
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
            expected_count: number;
            actual_count: number;
        };
        IndexSeriesCalendarSource: {
            /** @enum {integer} */
            year: 2023 | 2024 | 2025 | 2026;
            /** @enum {string} */
            exchange: "sse" | "szse";
            url: string;
            /** @enum {string} */
            evidence_kind: "web_tool_text" | "http_original";
            evidence_sha256: components["schemas"]["ObjectId"];
        };
        IndexSeriesCompletionBasis: {
            /** @enum {string} */
            rule: "exchange_weekdays_excluding_announced_full_day_closures_before_shanghai_today" | "exchange_sessions_through_shanghai_close";
            /** @constant */
            timezone: "Asia/Shanghai";
            exclude_anchor_day: boolean;
            supported_years: (2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026)[];
            sources: components["schemas"]["IndexSeriesCalendarSource"][];
            limitations: string[];
        };
        IndexSeriesVerification: {
            /** @enum {string} */
            mode: "exact" | "rounding_aware" | "official_only";
            /** @enum {string} */
            primary_source: "csindex" | "cnindex" | "sse" | "szse";
            verification_source: "eastmoney" | null;
            comparison_decimals: 2 | null;
            comparison_rounding: "ROUND_HALF_UP" | null;
            /** @enum {string} */
            result: "matched" | "locally_validated";
            limitations: string[];
        };
        IndexSeriesEvidenceRef: {
            source: components["schemas"]["IndexSeriesSource"];
            object_id: components["schemas"]["ObjectId"];
            locator: string;
        };
        IndexSeriesBar: {
            trade_date: components["schemas"]["Day"];
            open: components["schemas"]["IndexSeriesPoint"];
            high: components["schemas"]["IndexSeriesPoint"];
            low: components["schemas"]["IndexSeriesPoint"];
            close: components["schemas"]["IndexSeriesPoint"];
            evidence_refs: components["schemas"]["IndexSeriesEvidenceRef"][];
        };
        IndexSeriesSourceRow: {
            trade_date: components["schemas"]["Day"];
            open: components["schemas"]["IndexSeriesPoint"];
            high: components["schemas"]["IndexSeriesPoint"];
            low: components["schemas"]["IndexSeriesPoint"];
            close: components["schemas"]["IndexSeriesPoint"];
            locator: string;
            raw_values: components["schemas"]["IndexSeriesRawPriceFields"];
            comparison_values: components["schemas"]["IndexSeriesComparisonFields"];
        };
        IndexSeriesEvidence: {
            source: components["schemas"]["IndexSeriesSource"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            rows: components["schemas"]["IndexSeriesSourceRow"][];
        };
        IndexSeriesSummaryInput: {
            trade_date: components["schemas"]["Day"];
            close: components["schemas"]["IndexSeriesPoint"];
            evidence_refs: components["schemas"]["IndexSeriesEvidenceRef"][];
        };
        IndexSeriesSummary: {
            trade_date: components["schemas"]["Day"];
            close: components["schemas"]["IndexSeriesPoint"];
            daily_change_pct: components["schemas"]["Percent"] | null;
            reason: "first_row_without_previous_close" | null;
            /** @constant */
            formula_version: "adjacent-expected-close-pct-half-up-v1";
            input_refs: components["schemas"]["IndexSeriesSummaryInput"][];
        };
        IndexSeriesRetrievalSource: {
            source: components["schemas"]["IndexSeriesSource"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            started_at: string;
            completed_at: string;
            published_at: null;
        };
        IndexSeriesRetrieval: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            sources: components["schemas"]["IndexSeriesRetrievalSource"][];
            observed_at: string;
        };
        IndexSeriesSnapshot: {
            /** @constant */
            schema_version: "index-series-price-snapshot-v2";
            /** @constant */
            catalog_version: "index-catalog-v1";
            instrument: components["schemas"]["IndexSeriesInstrument"];
            source_policy_version: components["schemas"]["IndexSeriesSourcePolicy"];
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            /** @constant */
            unit: "点";
            /** @constant */
            timezone: "Asia/Shanghai";
            /** @constant */
            pit_grade: "latest_only";
            /** @enum {integer} */
            storage_decimals: 2 | 4;
            window: components["schemas"]["IndexSeriesWindow"];
            calendar_dates: components["schemas"]["Day"][];
            completion_basis: components["schemas"]["IndexSeriesCompletionBasis"];
            verification: components["schemas"]["IndexSeriesVerification"];
            bars: components["schemas"]["IndexSeriesBar"][];
            summary: components["schemas"]["IndexSeriesSummary"];
            evidence: components["schemas"]["IndexSeriesEvidence"][];
            snapshot_id: components["schemas"]["ObjectId"];
            observation_id: components["schemas"]["ObjectId"];
            retrieval: components["schemas"]["IndexSeriesRetrieval"];
        };
        IndexSeriesView: {
            index_id: components["schemas"]["IndexSeriesId"];
            /** @constant */
            format: "v2";
            snapshot: components["schemas"]["IndexSeriesSnapshot"];
        } | {
            /** @constant */
            index_id: "csi:000300:price";
            /** @constant */
            format: "legacy_v1";
            snapshot: components["schemas"]["IndexView"];
        };
        IndexSeriesEvidenceDetail: {
            snapshot_id: components["schemas"]["ObjectId"];
            observation_id: components["schemas"]["ObjectId"];
            source: components["schemas"]["IndexSeriesSource"];
            object_id: components["schemas"]["ObjectId"];
            url: string;
            rows: components["schemas"]["IndexSeriesSourceRow"][];
            retrieval: components["schemas"]["IndexSeriesRetrievalSource"];
            verification: components["schemas"]["IndexSeriesVerification"];
            text_preview: string;
            preview_truncated: boolean;
        };
        IndexSeriesEvidenceView: {
            index_id: components["schemas"]["IndexSeriesId"];
            /** @constant */
            format: "v2";
            evidence: components["schemas"]["IndexSeriesEvidenceDetail"];
        } | {
            /** @constant */
            index_id: "csi:000300:price";
            /** @constant */
            format: "legacy_v1";
            evidence: components["schemas"]["IndexEvidence"];
        };
        IndexSeriesRangeRow: {
            trade_date: components["schemas"]["Day"];
            values: {
                open?: components["schemas"]["IndexSeriesPoint"];
                high?: components["schemas"]["IndexSeriesPoint"];
                low?: components["schemas"]["IndexSeriesPoint"];
                close?: components["schemas"]["IndexSeriesPoint"];
            };
        };
        IndexSeriesRange: {
            index_id: components["schemas"]["IndexSeriesId"];
            /** @enum {string} */
            format: "v2" | "legacy_v1";
            snapshot_id: components["schemas"]["ObjectId"];
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
            fields: components["schemas"]["IndexSeriesField"][];
            /** @constant */
            unit: "点";
            /** @constant */
            pit_grade: "latest_only";
            /** @enum {integer} */
            storage_decimals: 2 | 4;
            coverage: {
                start: components["schemas"]["Day"];
                end: components["schemas"]["Day"];
            };
            rows: components["schemas"]["IndexSeriesRangeRow"][];
        };
        IndexSeriesDifference: {
            date: components["schemas"]["Day"];
            field: components["schemas"]["IndexSeriesField"];
            official_raw: components["schemas"]["IndexSeriesRawPoint"];
            comparison_value: components["schemas"]["Point"];
            eastmoney_raw: components["schemas"]["IndexSeriesRawPoint"];
        };
        IndexSeriesUpdateStatus: {
            index_id: components["schemas"]["IndexSeriesId"];
            job_id: string | null;
            trigger: ("manual" | "startup") | null;
            /** @enum {string} */
            stage: "idle" | "preparing" | "fetching_csindex" | "fetching_cnindex" | "fetching_sse" | "fetching_szse" | "fetching_eastmoney" | "validating" | "publishing" | "completed" | "failed" | "interrupted";
            result: ("business_changed" | "evidence_changed" | "unchanged" | "source_not_ready" | "failed" | "interrupted") | null;
            started_at: string | null;
            finished_at: string | null;
            last_success_at: string | null;
            message: string | null;
            target_start: components["schemas"]["Day"] | null;
            target_end: components["schemas"]["Day"] | null;
            previous_snapshot_id: components["schemas"]["ObjectId"] | null;
            snapshot_id: components["schemas"]["ObjectId"] | null;
            observation_id: components["schemas"]["ObjectId"] | null;
            added_dates: components["schemas"]["Day"][];
            revised_dates: components["schemas"]["Day"][];
            differences: components["schemas"]["IndexSeriesDifference"][];
            enabled: boolean;
        };
        IndexSeriesError: {
            detail: {
                /** @enum {string} */
                code: "index_series_empty" | "index_series_snapshot_not_found" | "index_series_unavailable" | "index_series_invalid" | "index_series_evidence_not_found" | "index_range_invalid" | "coverage_insufficient" | "range_parameters_invalid" | "range_coverage_insufficient" | "storage_publication_not_found" | "storage_observation_not_member" | "storage_activity_binding_invalid" | "storage_quarantined" | "storage_integrity_check_due" | "storage_maintenance_failed";
                message: string;
            };
        };
        IndexSeriesRecordedRejection: {
            /** @constant */
            status: 409;
            body: components["schemas"]["IndexSeriesError"];
        };
        /** @constant */
        IndexSeriesOperationKind: "index.series.update";
        IndexSeriesAcceptedOperation: {
            instance_id: components["schemas"]["PublicInstanceId"];
            config_id: components["schemas"]["PublicDigest"];
            request_id: components["schemas"]["RequestId"];
            operation: components["schemas"]["IndexSeriesOperationKind"];
            /** @enum {string} */
            state: "accepted" | "running";
            job_id: string;
            reused_job: boolean;
            business_status: components["schemas"]["IndexSeriesUpdateStatus"];
            rejection: null;
            index_id: components["schemas"]["IndexSeriesId"];
        };
        IndexSeriesOperationResult: {
            instance_id: components["schemas"]["PublicInstanceId"];
            config_id: components["schemas"]["PublicDigest"];
            request_id: components["schemas"]["RequestId"];
            operation: components["schemas"]["IndexSeriesOperationKind"];
            /** @enum {string} */
            state: "accepted" | "running" | "completed" | "failed" | "interrupted" | "rejected" | "unknown";
            job_id: string | null;
            reused_job: boolean | null;
            business_status: components["schemas"]["IndexSeriesUpdateStatus"] | null;
            rejection: components["schemas"]["IndexSeriesRecordedRejection"] | null;
            index_id: components["schemas"]["IndexSeriesId"];
        };
        IndexSeriesCalculationInput: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            start: components["schemas"]["Day"] | null;
            end: components["schemas"]["Day"];
        };
        IndexSeriesCalculationParameters: {
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            /** @enum {string} */
            period: "1" | "5" | "10" | "20" | "30" | "60" | "120" | "180" | "250" | "1y";
        };
        IndexSeriesCalculationScalar: {
            value: string | null;
            reason: ("insufficient_samples" | "missing_previous_close" | "missing_year_baseline") | null;
            /** @enum {string} */
            unit: "%" | "点";
            /** @enum {string} */
            formula_version: "adjacent-expected-close-pct-half-up-v1" | "period-close-pct-half-up-v1" | "trading-window-close-pct-v1" | "natural-year-close-pct-v1" | "close-sma-half-up-4-v1";
            parameters: components["schemas"]["IndexSeriesCalculationParameters"];
            input_ref: components["schemas"]["IndexSeriesCalculationInput"];
        };
        IndexSeriesCalculationBar: {
            period_start: components["schemas"]["Day"];
            period_end: components["schemas"]["Day"];
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
            open: string;
            high: string;
            low: string;
            close: string;
            sample_count: number;
            complete: boolean;
            incomplete_reasons: ("window_start_truncated" | "period_in_progress" | "calendar_unknown")[];
            /** @enum {string} */
            formula_version: "raw-daily-price-v1" | "calendar-ohlc-v1";
            input_ref: components["schemas"]["IndexSeriesCalculationInput"];
            change_pct: components["schemas"]["IndexSeriesCalculationScalar"];
            ma: components["schemas"]["IndexSeriesCalculationScalar"][];
        };
        IndexSeriesCalculationAvailability: {
            /** @enum {integer} */
            period: 5 | 10 | 20 | 30 | 60 | 120 | 180 | 250;
            available: boolean;
            sample_count: number;
            /** @enum {integer} */
            required_count: 5 | 10 | 20 | 30 | 60 | 120 | 180 | 250;
            reason: "insufficient_samples" | null;
        };
        IndexSeriesCalculationSeries: {
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            ma_availability: components["schemas"]["IndexSeriesCalculationAvailability"][];
            rows: components["schemas"]["IndexSeriesCalculationBar"][];
        };
        IndexSeriesCalculations: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            daily: components["schemas"]["IndexSeriesCalculationSeries"];
            weekly: components["schemas"]["IndexSeriesCalculationSeries"];
            monthly: components["schemas"]["IndexSeriesCalculationSeries"];
            performance: {
                day_5: components["schemas"]["IndexSeriesCalculationScalar"];
                day_20: components["schemas"]["IndexSeriesCalculationScalar"];
                day_60: components["schemas"]["IndexSeriesCalculationScalar"];
                year_1: components["schemas"]["IndexSeriesCalculationScalar"];
            };
        };
        IndexSeriesCalculationError: {
            detail: {
                /** @enum {string} */
                code: "index_series_empty" | "index_series_snapshot_not_found" | "index_series_unavailable" | "index_series_invalid" | "index_series_evidence_not_found" | "index_range_invalid" | "coverage_insufficient" | "calculation_parameters_invalid" | "range_parameters_invalid" | "range_coverage_insufficient" | "storage_publication_not_found" | "storage_observation_not_member" | "storage_activity_binding_invalid" | "storage_quarantined" | "storage_integrity_check_due" | "storage_maintenance_failed";
                message: string;
            };
        };
        MarketActivityPolicy: {
            version: string;
            binding_version: string;
            /** @enum {integer} */
            window_years: 3 | 5 | 10;
            sources: {
                series: string;
                source: string;
                amount_unit: string;
                amount_quantum: string;
                volume_unit: string | null;
                scope: string;
                gaps: string[];
                admitted: boolean;
                version: string;
            }[];
            network: {
                max_attempts: number;
                max_bytes: number;
                max_response_bytes: number;
                timeout_seconds: number;
                deadline_seconds: number;
                minimum_interval_seconds: number;
                redirects: boolean;
                retries: number;
                max_operation_requests: number;
                budget_cycle: string;
                ledger_version: string;
                ledger_scope: components["schemas"]["ObjectId"] | null;
            };
            parser: {
                version: string;
                max_rows: number;
                xlsx_members: number;
                xlsx_expanded_bytes: number;
                xlsx_cells: number;
            };
        };
        MarketActivityFact: {
            value: string | null;
            /** @enum {string} */
            unit: "股" | "元";
            reason: string | null;
            raw_value: string | null;
            raw_unit: string;
            source_quantum: string;
            object_id: components["schemas"]["ObjectId"] | null;
            locator: string | null;
        };
        MarketActivitySnapshot: components["schemas"]["MarketActivityIndexSnapshot"] | components["schemas"]["MarketActivityMarketSnapshot"] | components["schemas"]["MarketActivityTwoMarketSnapshot"];
        MarketActivityCurrent: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            anchor_date: string;
            coverage_start: string;
            coverage_end: string;
            missing_dates: string[];
            observation_id: components["schemas"]["ObjectId"];
        };
        MarketActivityScalar: {
            value: string | null;
            reason: string | null;
            unit: string;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            parameters: {
                field: string;
                frequency: string;
                operation: string;
                period: string;
            };
            input_ref: {
                /** @enum {string} */
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
                price_snapshot_id: components["schemas"]["ObjectId"] | null;
                start: string | null;
                end: string;
            };
            complete: boolean;
            incomplete_reasons: string[];
        };
        MarketActivityCalculations: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            /** @constant */
            pit_grade: "latest_only";
            series: {
                /** @enum {string} */
                frequency: "daily" | "weekly" | "monthly";
                /** @enum {string} */
                field: "volume" | "amount";
                rows: {
                    start: string;
                    end: string;
                    period_start: string;
                    period_end: string;
                    sample_count: number;
                    total: components["schemas"]["MarketActivityScalar"];
                    change_pct: components["schemas"]["MarketActivityScalar"];
                    ma: components["schemas"]["MarketActivityScalar"][];
                }[];
                ma_availability: {
                    period: number;
                    available: boolean;
                    sample_count: number;
                    required_count: number;
                    reason: string | null;
                }[];
            }[];
            comparisons: {
                day_5: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                day_20: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                day_60: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                year_1: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
            } | null;
        };
        MarketActivityEvidence: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            object_id: components["schemas"]["ObjectId"];
            source: string;
            url: string;
            published_at: null;
            content_base64: string;
            byte_length: number;
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            observations: components["schemas"]["MarketActivityObservation"][];
        };
        MarketActivityOperation: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            request_id: components["schemas"]["RequestId"];
            config_id: components["schemas"]["PublicDigest"];
            instance_id: components["schemas"]["PublicInstanceId"];
            target: string;
            signature: components["schemas"]["ObjectId"];
            /** @enum {string} */
            state: "preparing" | "completed" | "failed" | "interrupted";
            activity_id: components["schemas"]["ObjectId"] | null;
            reason: string | null;
            recovered_from_instance: components["schemas"]["PublicInstanceId"] | null;
            observation_id: components["schemas"]["ObjectId"] | null;
        };
        MarketActivityUpdateBody: {
            price_snapshot_id: components["schemas"]["ObjectId"];
            expected_activity_id: components["schemas"]["ObjectId"] | null;
        } | {
            anchor_date: string;
            expected_activity_id: components["schemas"]["ObjectId"] | null;
        };
        MarketActivityError: {
            detail: {
                code: string;
                message: string;
            };
        };
        MarketActivityReady: {
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            data_scope_id: components["schemas"]["PublicDigest"];
            /** @constant */
            identity_format: "wolf-activity-config-v1";
            /** @constant */
            feature_version: "market-activity-v1";
            config_id: components["schemas"]["PublicDigest"];
            price_index_config_id: components["schemas"]["PublicDigest"];
            activity_scope_id: components["schemas"]["PublicDigest"];
            series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            write_series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            startup_series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            blocked_series: {
                /** @enum {string} */
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                evidence_id: components["schemas"]["ObjectId"];
                /** @constant */
                reason: "source_withdrawn";
            }[];
            policy: components["schemas"]["MarketActivityPolicy"];
            instance_id: components["schemas"]["PublicInstanceId"];
            /** @constant */
            status: "ready";
            market_anchor_date: string;
            market_anchors?: components["schemas"]["MarketActivityAnchors"];
        };
        MarketActivityIndexSnapshot: {
            /** @constant */
            schema_version: "activity-facts-v1";
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            anchor_date: string;
            window: components["schemas"]["IndexSeriesWindow"];
            calendar_version: string;
            calendar_dates: string[];
            source_policy_version: string;
            parser_version: string;
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            currency: "CNY";
            source_scope: string;
            /** @constant */
            source_revision_relation: "unknown";
            source_revision_id: null;
            binding: {
                version: string;
                price_object_id: components["schemas"]["ObjectId"];
                activity_object_id: components["schemas"]["ObjectId"];
                /** @enum {string} */
                relation: "same_source_object" | "different_source_objects";
                /** @enum {string} */
                comparison: "exact_available_values_match" | "instrument_and_date";
                rows: {
                    trade_date: string;
                    price_object_id?: components["schemas"]["ObjectId"];
                    activity_object_id?: components["schemas"]["ObjectId"];
                    price_locator: string;
                    activity_locator: string;
                }[];
            } | null;
            sources: {
                source: string;
                object_id: components["schemas"]["ObjectId"];
                url: string;
            }[];
            rows: {
                trade_date: string;
                volume: components["schemas"]["MarketActivityFact"];
                amount: components["schemas"]["MarketActivityFact"];
            }[];
            completion_basis: components["schemas"]["IndexSeriesCompletionBasis"];
            observations: components["schemas"]["MarketActivityObservation"][];
        };
        MarketActivityMarketSnapshot: {
            /** @constant */
            schema_version: "activity-facts-v1";
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            anchor_date: string;
            window: components["schemas"]["IndexSeriesWindow"];
            calendar_version: string;
            calendar_dates: string[];
            source_policy_version: string;
            parser_version: string;
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            currency: "CNY";
            source_scope: string;
            /** @constant */
            source_revision_relation: "unknown";
            source_revision_id: null;
            binding: {
                version: string;
                price_object_id: components["schemas"]["ObjectId"];
                activity_object_id: components["schemas"]["ObjectId"];
                /** @enum {string} */
                relation: "same_source_object" | "different_source_objects";
                /** @constant */
                comparison: "exact_available_values_match";
                rows: {
                    trade_date: string;
                    price_locator: string;
                    activity_locator: string;
                }[];
            } | null;
            sources: {
                source: string;
                object_id: components["schemas"]["ObjectId"];
                url: string;
            }[];
            rows: {
                trade_date: string;
                components: {
                    sse: components["schemas"]["MarketActivityFact"][];
                    szse: components["schemas"]["MarketActivityFact"][];
                    bse?: components["schemas"]["MarketActivityFact"][];
                };
            }[];
            completion_basis: components["schemas"]["IndexSeriesCompletionBasis"] | components["schemas"]["ThreeMarketCompletionBasis"];
            market_calendars: {
                sse: string[] | null;
                szse: string[] | null;
                bse: string[] | null;
            };
            observations: components["schemas"]["MarketActivityObservation"][];
        };
        MarketActivityObservedSource: {
            source: string;
            object_id: components["schemas"]["ObjectId"];
            url: string;
            started_at: string;
            completed_at: string;
            published_at: null;
        };
        MarketActivityObservation: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            observation_id: components["schemas"]["ObjectId"];
            request_id: components["schemas"]["RequestId"];
            sources: components["schemas"]["MarketActivityObservedSource"][];
        };
        MarketActivityTwoMarketSnapshot: {
            /** @constant */
            schema_version: "activity-facts-v1";
            /** @constant */
            series_id: "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: null;
            anchor_date: string;
            window: components["schemas"]["IndexSeriesWindow"];
            calendar_version: string;
            calendar_dates: string[];
            source_policy_version: string;
            parser_version: string;
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            currency: "CNY";
            source_scope: string;
            /** @constant */
            source_revision_relation: "unknown";
            source_revision_id: null;
            binding: null;
            sources: {
                source: string;
                object_id: components["schemas"]["ObjectId"];
                url: string;
            }[];
            rows: {
                trade_date: string;
                components: {
                    sse: components["schemas"]["MarketActivityFact"][];
                    szse: components["schemas"]["MarketActivityFact"][];
                };
            }[];
            completion_basis: components["schemas"]["IndexSeriesCompletionBasis"];
            market_calendars: {
                sse: string[] | null;
                szse: string[] | null;
            };
            observations: components["schemas"]["MarketActivityObservation"][];
        };
        OverviewPeriodicPolicy: {
            /** @constant */
            version: "overview-periodic-v1";
            /** @constant */
            timezone: "Asia/Shanghai";
            /** @constant */
            check_time: "07:00";
            daily_requests: number;
            daily_bytes: number;
            monthly_requests: number;
            monthly_bytes: number;
            /** @constant */
            charging: "response-limit-no-refund";
            /** @constant */
            ledger_version: "overview-periodic-ledger-v1";
            scope_id: string;
            manual?: {
                since: components["schemas"]["Day"];
                first_day: components["schemas"]["Day"];
                index_requests?: number;
                activity_requests?: number;
                daily_requests?: number;
            };
        };
        ThreeMarketCalendarSource: {
            /** @enum {integer} */
            year: 2023 | 2024 | 2025 | 2026;
            /** @enum {string} */
            exchange: "sse" | "szse" | "bse";
            url: string;
            /** @enum {string} */
            evidence_kind: "web_tool_text" | "http_original";
            evidence_sha256: components["schemas"]["ObjectId"];
        };
        ThreeMarketCompletionBasis: {
            /** @constant */
            rule: "exchange_weekdays_excluding_announced_full_day_closures_before_shanghai_today";
            /** @constant */
            timezone: "Asia/Shanghai";
            /** @constant */
            exclude_anchor_day: true;
            supported_years: (2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026)[];
            sources: components["schemas"]["ThreeMarketCalendarSource"][];
            limitations: string[];
        };
        MarketActivityAnchors: {
            sse_szse: string | null;
            sse_szse_bse: string | null;
        };
        /** @enum {string} */
        MarketActivitySeriesId: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
        BusinessError: {
            detail: {
                code: string;
                message: string;
            };
        };
        OverviewUpdateStatus: {
            revision: number;
            /** @enum {string} */
            state: "idle" | "running" | "failed" | "blocked";
            reason: string | null;
            market_anchor_date: string;
            server_day: string;
            next_check_at: string;
            resume_at: string | null;
            daily: components["schemas"]["OverviewBudgetCounter"];
            monthly: components["schemas"]["OverviewBudgetCounter"];
            reserved: components["schemas"]["OverviewBudgetCounter"];
            warning: boolean;
            daily_resets_at: string;
            monthly_resets_at: string;
            market_anchors?: components["schemas"]["MarketActivityAnchors"];
        };
        OverviewBudgetCounter: {
            requests: number;
            bytes: number;
        };
        MarketActivityDescriptor: {
            endpoint: string;
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            data_scope_id: components["schemas"]["PublicDigest"];
            /** @constant */
            identity_format: "wolf-activity-config-v1";
            /** @constant */
            feature_version: "market-activity-v1";
            config_id: components["schemas"]["PublicDigest"];
            price_index_config_id: components["schemas"]["PublicDigest"];
            activity_scope_id: components["schemas"]["PublicDigest"];
            series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            write_series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            startup_series: ("sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse")[];
            blocked_series: {
                /** @enum {string} */
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                evidence_id: components["schemas"]["ObjectId"];
                /** @constant */
                reason: "source_withdrawn";
            }[];
            policy: components["schemas"]["MarketActivityPolicy"];
        };
        IndexSeriesDescriptor: {
            endpoint: string;
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            data_scope_id: components["schemas"]["PublicDigest"];
            config_id: components["schemas"]["PublicDigest"];
            /** @constant */
            identity_format: "wolf-index-config-v2";
            /** @constant */
            feature_version: "index-series-v2";
            write_indices: components["schemas"]["IndexSeriesId"][];
            startup_indices: components["schemas"]["IndexSeriesId"][];
            policy: components["schemas"]["IndexSeriesPolicy"];
        };
        EtfBasis: {
            url: string;
            report_date: string | null;
            published_date: string;
            locator: string;
        };
        EtfMember: {
            id: string;
            code: string;
            name: string;
            manager: string;
            exchange: string;
            tracking_index: string;
            index_id: string | null;
            group: string;
            enabled_date: string;
            disabled_date: string | null;
            basis: components["schemas"]["EtfBasis"];
        };
        EtfSource: {
            object_id: components["schemas"]["PublicDigest"];
            publisher: string;
            channel: string;
            url: string;
            retrieved_at: string;
            published_at: string | null;
            locator: string;
            original_unit: string;
            precision: string;
        };
        EtfMetrics: {
            shares: string | null;
            comparable_previous: string | null;
            delta: string | null;
            change_rate: string | null;
            amount: string | null;
            nav: string | null;
            close: string | null;
            turnover: string | null;
            volume: string | null;
            net_assets: string | null;
            premium: string | null;
            turnover_ratio: string | null;
            date: string;
            adjustment: boolean;
            reason: string | null;
        };
        EtfCondition: {
            mean: string | null;
            standard_deviation: string | null;
            upper: string | null;
            lower: string | null;
            positive_ratio: string | null;
            negative_ratio: string | null;
            threshold: string | null;
            positive_count: number | null;
            negative_count: number | null;
            denominator: number | null;
            /** @enum {string} */
            state: "insufficient" | "parameters_pending" | "evaluated";
            reason: string | null;
            incoming: boolean | null;
            outgoing: boolean | null;
        };
        EtfExclusion: {
            member_id: string;
            reason: string;
        };
        EtfEvaluation: {
            result_id: components["schemas"]["PublicDigest"];
            date: string;
            /** @enum {string} */
            state: "insufficient" | "parameters_pending" | "abnormal_subscription" | "abnormal_redemption" | "not_triggered";
            amount: string | null;
            partial: boolean;
            active_count: number;
            ready_count: number;
            valid_count: number;
            valid_ids: string[];
            exclusions: components["schemas"]["EtfExclusion"][];
            c1: components["schemas"]["EtfCondition"];
            c2: components["schemas"]["EtfCondition"];
            pool_version: string;
            rule_version: string;
            input_version: components["schemas"]["PublicDigest"];
            calculated_at: string;
            selection_at: string;
            group_id: components["schemas"]["PublicDigest"] | null;
            /** @enum {string} */
            mode: "current";
        };
        EtfAdmission: {
            id: components["schemas"]["PublicDigest"];
            member_id: string;
            first_qualified_at: string;
            checked_at: string;
            start: string;
            end: string;
            required_days: number;
            input_version: components["schemas"]["PublicDigest"];
        };
        EtfMemberPoint: {
            metrics: components["schemas"]["EtfMetrics"];
            source_ids: components["schemas"]["PublicDigest"][];
            adjustment_detail: components["schemas"]["EtfAdjustmentDetail"] | null;
        };
        EtfMemberView: {
            id: string;
            code: string;
            name: string;
            manager: string;
            exchange: string;
            tracking_index: string;
            index_id: string | null;
            group: string;
            enabled_date: string;
            disabled_date: string | null;
            basis: components["schemas"]["EtfBasis"];
            group_id: components["schemas"]["PublicDigest"];
            active: boolean;
            admission: components["schemas"]["EtfAdmission"] | null;
            reason: string | null;
            metrics: components["schemas"]["EtfMetrics"];
            amount_5: string | null;
            amount_20: string | null;
            series: components["schemas"]["EtfMemberPoint"][];
            /** @enum {string} */
            input_basis: "posthoc_inputs";
            input_version: components["schemas"]["PublicDigest"];
            input_selected_at: string;
            holder_reports: components["schemas"]["EtfHolderCatalog"];
            amount_60?: string | null;
            daily_sources?: {
                /** @enum {string} */
                field: "shares" | "nav" | "close" | "amount" | "volume";
                public_day: components["schemas"]["Day"];
                host: string;
                reference: components["schemas"]["PublicDigest"];
            }[];
        };
        EtfGroup: {
            id: components["schemas"]["PublicDigest"];
            name: string;
            member_ids: string[];
        };
        EtfStreak: {
            /** @enum {string} */
            state: "parameters_pending" | "insufficient" | "not_met" | "met";
            direction: ("subscription" | "redemption") | null;
            days: number | null;
            amount: string | null;
        };
        EtfSummary: {
            evaluation: components["schemas"]["EtfEvaluation"] | null;
            amount_5: string | null;
            amount_20: string | null;
            streak: components["schemas"]["EtfStreak"];
        };
        EtfPoint: {
            date: string;
            /** @enum {string} */
            state: "insufficient" | "parameters_pending" | "abnormal_subscription" | "abnormal_redemption" | "not_triggered";
            evaluation: components["schemas"]["EtfEvaluation"] | null;
            cumulative: string | null;
        };
        EtfHolder: {
            name: string;
            shares: string | null;
            percentage: string | null;
            classification: string | null;
            classification_basis: string | null;
        };
        EtfDisclosure: {
            id: string;
            member_id: string;
            report_date: string;
            published_date: string | null;
            source_id: components["schemas"]["PublicDigest"];
            locator: string;
            /** @enum {string} */
            state: "disclosed" | "not_disclosed";
            holders: components["schemas"]["EtfHolder"][];
            note: string;
            url: string;
            retrieved_at: string;
            known_date: string;
            /** @enum {string} */
            knowledge: "later_comparison" | "published_by_evaluation_day";
            publication_unknown: boolean;
        };
        EtfEvent: {
            id: string;
            member_ids: string[];
            occurred_start: string | null;
            occurred_end: string | null;
            published_date: string | null;
            source_id: components["schemas"]["PublicDigest"];
            locator: string;
            description: string;
            subjects: string[];
            marker_date: string;
            /** @enum {string} */
            marker_kind: "occurrence" | "announcement";
            url: string;
            retrieved_at: string;
            known_date: string;
            /** @enum {string} */
            knowledge: "later_comparison" | "published_by_evaluation_day";
            publication_unknown: boolean;
        };
        EtfRule: {
            version: string;
            effective_date: string;
            confirmed_at: string | null;
            confirmation: string | null;
            window: number;
            k: string | null;
            min_in: string | null;
            min_out: string | null;
            direction_ratio: string | null;
            streak_days: number | null;
        };
        EtfPool: {
            version: string;
            hash: components["schemas"]["PublicDigest"];
            effective_date: string;
            confirmed_at: string;
            change: string;
        };
        EtfIndexContext: {
            index_id: string;
            snapshot_id: components["schemas"]["PublicDigest"];
            formula_version: string;
            date: string;
            return_1: string | null;
            return_5: string | null;
            /** @constant */
            input_basis: "posthoc_context";
            calculated_at: string;
        };
        EtfMarketContext: {
            series_id: string;
            activity_id: components["schemas"]["PublicDigest"];
            formula_version: string;
            date: string;
            scope_label: string;
            turnover: string | null;
            ratio_20: string | null;
            /** @constant */
            input_basis: "posthoc_context";
            calculated_at: string;
        };
        EtfContext: {
            indices: components["schemas"]["EtfIndexContext"][];
            market: components["schemas"]["EtfMarketContext"] | null;
            reason: string | null;
        };
        EtfDataStatus: {
            /** @enum {string} */
            state: "insufficient" | "parameters_pending" | "abnormal_subscription" | "abnormal_redemption" | "not_triggered";
            /** @enum {string} */
            input_basis: "posthoc_inputs";
            evidence_version: string;
            history_first: string;
            history_last: string;
            parameters_confirmed: boolean;
            required_days: number;
            complete_amount_through: string | null;
        };
        EtfView: {
            /** @constant */
            schema_version: "etf-flow-view-v3";
            snapshot_id: components["schemas"]["PublicDigest"];
            /** @constant */
            formula_version: "etf-flow-v1";
            /** @enum {string} */
            mode: "current";
            end: string;
            /** @enum {integer} */
            period: 20 | 60 | 120 | 260;
            group_id: components["schemas"]["PublicDigest"] | null;
            selection_at: string;
            selected_member_ids: string[];
            pool_version: string;
            rule_version: string;
            input_version: components["schemas"]["PublicDigest"];
            calculated_at: string;
            server_day: string;
            groups: components["schemas"]["EtfGroup"][];
            members: components["schemas"]["EtfMemberView"][];
            summary: components["schemas"]["EtfSummary"];
            series: components["schemas"]["EtfPoint"][];
            disclosures: components["schemas"]["EtfDisclosure"][];
            events: components["schemas"]["EtfEvent"][];
            sources: components["schemas"]["EtfSource"][];
            context: components["schemas"]["EtfContext"];
            data_status: components["schemas"]["EtfDataStatus"];
            rule: components["schemas"]["EtfRule"];
            pool: components["schemas"]["EtfPool"];
            daily_end?: components["schemas"]["Day"];
        };
        EtfOperation: {
            request_id: string;
            config_id: components["schemas"]["PublicDigest"];
            instance_id: components["schemas"]["PublicInstanceId"];
            operation_key: components["schemas"]["PublicDigest"];
            plan_id: components["schemas"]["PublicDigest"];
            expected_snapshot_id: components["schemas"]["PublicDigest"] | null;
            /** @enum {string} */
            state: "queued" | "running" | "completed" | "failed" | "interrupted";
            reason: string | null;
            snapshot_id: components["schemas"]["PublicDigest"] | null;
            created_at: string;
            updated_at: string;
            batch_id: string | null;
            lease_closed: boolean;
            recovered_from_instance: components["schemas"]["PublicInstanceId"] | null;
            serving_instance_id: components["schemas"]["PublicInstanceId"];
            serving_config_id: components["schemas"]["PublicDigest"];
            recovery_required: boolean;
        };
        EtfUsage: {
            grant_id: string;
            requests: number;
            reserved_bytes: number;
            actual_bytes: number;
            unknown_attempts: number;
            max_requests: number;
            max_bytes: number;
            expires_at: string;
        };
        EtfPlan: {
            id: components["schemas"]["PublicDigest"];
            start: string;
            end: string;
            member_ids: string[];
            request_count: number;
            cached_request_count: number;
            reserved_bytes: number | null;
        };
        EtfUnresolved: {
            request_id: string;
            config_id: components["schemas"]["PublicDigest"];
            instance_id: components["schemas"]["PublicInstanceId"];
        };
        EtfCurrent: {
            snapshot_id: components["schemas"]["PublicDigest"] | null;
            selection_at: string | null;
            end: string | null;
            server_day: string;
            configuration_pending: boolean;
            configuration_reason: string | null;
            members: components["schemas"]["EtfMember"][];
            pool_version: string;
            rule_version: string;
            initialized: boolean;
            write_enabled: boolean;
            blocked_reason: string | null;
            usage: components["schemas"]["EtfUsage"] | null;
            plan: components["schemas"]["EtfPlan"];
            operation: components["schemas"]["EtfOperation"] | null;
            unresolved: components["schemas"]["EtfUnresolved"][];
        };
        EtfEvidence: {
            snapshot_id: components["schemas"]["PublicDigest"];
            object_id: components["schemas"]["PublicDigest"];
            bytes: number;
            references: components["schemas"]["EtfSource"][];
        };
        EtfUpdateBody: {
            expected_snapshot_id: components["schemas"]["PublicDigest"] | null;
            plan_id: components["schemas"]["PublicDigest"];
        };
        EtfError: {
            detail: {
                code: string;
                message: string;
            };
        };
        EtfDescriptor: {
            endpoint: string;
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            data_scope_id: components["schemas"]["PublicDigest"];
            /** @constant */
            feature_version: "etf-flow-v1";
            /** @constant */
            identity_version: "wolf-etf-flow-config-v1";
            etf_scope_id: components["schemas"]["PublicDigest"];
            config_id: components["schemas"]["PublicDigest"];
            configuration_hash: components["schemas"]["PublicDigest"];
            evidence_version: string;
            write_enabled: boolean;
            grant_id: string | null;
            refresh_revision: string | null;
        };
        EtfReady: {
            /** @constant */
            service_id: "thewolf-local-service";
            service_version: string;
            /** @constant */
            contract_version: "4.0.0";
            contract_sha256: components["schemas"]["PublicDigest"];
            data_scope_id: components["schemas"]["PublicDigest"];
            /** @constant */
            feature_version: "etf-flow-v1";
            /** @constant */
            identity_version: "wolf-etf-flow-config-v1";
            etf_scope_id: components["schemas"]["PublicDigest"];
            config_id: components["schemas"]["PublicDigest"];
            configuration_hash: components["schemas"]["PublicDigest"];
            evidence_version: string;
            write_enabled: boolean;
            grant_id: string | null;
            refresh_revision: string | null;
            /** @constant */
            status: "ready";
            instance_id: components["schemas"]["PublicInstanceId"];
        };
        EtfAdjustmentDetail: {
            /** @enum {string} */
            kind: "normal" | "adjustment";
            start: string;
            end: string;
            factor: string;
            tail: string;
            confirmed_at: string;
            confirmation: string;
            source_ids: components["schemas"]["PublicDigest"][];
        };
        CompactIndexDefinition: {
            /** @enum {string} */
            unit: "%" | "点";
            /** @enum {string} */
            formula_version: "adjacent-expected-close-pct-half-up-v1" | "period-close-pct-half-up-v1" | "trading-window-close-pct-v1" | "natural-year-close-pct-v1" | "close-sma-half-up-4-v1";
            parameters: components["schemas"]["IndexSeriesCalculationParameters"];
        };
        CompactIndexScalar: {
            /** @enum {integer} */
            definition: 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 | 31;
            value: string | null;
            reason: ("insufficient_samples" | "missing_previous_close" | "missing_year_baseline") | null;
            start: components["schemas"]["Day"] | null;
            end: components["schemas"]["Day"];
        };
        CompactActivityDefinition: {
            unit: string;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            parameters: {
                field: string;
                frequency: string;
                operation: string;
                period: string;
            };
        };
        CompactActivityScalar: {
            /** @enum {integer} */
            definition: 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 | 31 | 32 | 33 | 34 | 35 | 36 | 37 | 38 | 39 | 40 | 41 | 42 | 43 | 44 | 45 | 46 | 47 | 48 | 49 | 50 | 51 | 52 | 53 | 54 | 55 | 56 | 57 | 58 | 59 | 60 | 61 | 62 | 63;
            value: string | null;
            reason: string | null;
            start: string | null;
            end: string;
            complete: boolean;
            incomplete_reasons: string[];
        };
        CompactIndexBar: {
            period_start: components["schemas"]["Day"];
            period_end: components["schemas"]["Day"];
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
            open: string;
            high: string;
            low: string;
            close: string;
            sample_count: number;
            complete: boolean;
            incomplete_reasons: ("window_start_truncated" | "period_in_progress" | "calendar_unknown")[];
            /** @enum {string} */
            formula_version: "raw-daily-price-v1" | "calendar-ohlc-v1";
            change_pct: components["schemas"]["CompactIndexScalar"];
            ma: components["schemas"]["CompactIndexScalar"][];
        };
        CompactIndexSeries: {
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            ma_availability: components["schemas"]["IndexSeriesCalculationAvailability"][];
            rows: components["schemas"]["CompactIndexBar"][];
        };
        CompactIndexCalculations: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            daily: components["schemas"]["CompactIndexSeries"];
            weekly: components["schemas"]["CompactIndexSeries"];
            monthly: components["schemas"]["CompactIndexSeries"];
            performance: {
                day_5: components["schemas"]["CompactIndexScalar"];
                day_20: components["schemas"]["CompactIndexScalar"];
                day_60: components["schemas"]["CompactIndexScalar"];
                year_1: components["schemas"]["CompactIndexScalar"];
            };
            definitions: components["schemas"]["CompactIndexDefinition"][];
        };
        CompactActivityCalculations: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            /** @constant */
            pit_grade: "latest_only";
            series: {
                /** @enum {string} */
                frequency: "daily" | "weekly" | "monthly";
                /** @enum {string} */
                field: "volume" | "amount";
                rows: {
                    start: string;
                    end: string;
                    period_start: string;
                    period_end: string;
                    sample_count: number;
                    total: components["schemas"]["CompactActivityScalar"];
                    change_pct: components["schemas"]["CompactActivityScalar"];
                    ma: components["schemas"]["CompactActivityScalar"][];
                }[];
                ma_availability: {
                    period: number;
                    available: boolean;
                    sample_count: number;
                    required_count: number;
                    reason: string | null;
                }[];
            }[];
            comparisons: {
                day_5: {
                    baseline: components["schemas"]["CompactActivityScalar"];
                    comparison: components["schemas"]["CompactActivityScalar"];
                    sample_count: number;
                };
                day_20: {
                    baseline: components["schemas"]["CompactActivityScalar"];
                    comparison: components["schemas"]["CompactActivityScalar"];
                    sample_count: number;
                };
                day_60: {
                    baseline: components["schemas"]["CompactActivityScalar"];
                    comparison: components["schemas"]["CompactActivityScalar"];
                    sample_count: number;
                };
                year_1: {
                    baseline: components["schemas"]["CompactActivityScalar"];
                    comparison: components["schemas"]["CompactActivityScalar"];
                    sample_count: number;
                };
            } | null;
            definitions: components["schemas"]["CompactActivityDefinition"][];
        };
        IndexSeriesCombinedView: {
            view: components["schemas"]["IndexSeriesView"];
            calculations: components["schemas"]["CompactIndexCalculations"];
        };
        MarketActivityCombinedView: {
            current: components["schemas"]["MarketActivityCurrent"];
            snapshot: components["schemas"]["MarketActivitySnapshot"];
            calculations: components["schemas"]["CompactActivityCalculations"];
        };
        IndexSeriesOverviewCalculations: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            performance: {
                day_5: components["schemas"]["IndexSeriesCalculationScalar"];
                day_20: components["schemas"]["IndexSeriesCalculationScalar"];
                day_60: components["schemas"]["IndexSeriesCalculationScalar"];
                year_1: components["schemas"]["IndexSeriesCalculationScalar"];
            };
        };
        CompactIndexOverviewCalculations: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            performance: {
                day_5: components["schemas"]["CompactIndexScalar"];
                day_20: components["schemas"]["CompactIndexScalar"];
                day_60: components["schemas"]["CompactIndexScalar"];
                year_1: components["schemas"]["CompactIndexScalar"];
            };
            definitions: components["schemas"]["CompactIndexDefinition"][];
        };
        IndexSeriesOverviewView: {
            view: components["schemas"]["IndexSeriesView"];
            calculations: components["schemas"]["CompactIndexOverviewCalculations"];
        };
        IndexSeriesViewResponse: components["schemas"]["IndexSeriesCombinedView"] | components["schemas"]["IndexSeriesOverviewView"];
        StoredDateRange: {
            start: components["schemas"]["Day"];
            end: components["schemas"]["Day"];
        };
        StoredVersion: {
            publication_id: components["schemas"]["ObjectId"];
            observation_id: components["schemas"]["ObjectId"] | null;
            first_observation_id: components["schemas"]["ObjectId"] | null;
            source_coverage: components["schemas"]["StoredDateRange"];
            binding: string;
            daily_revision?: components["schemas"]["PublicDigest"];
        };
        MarketVersions: {
            store_id: string;
            indices: {
                index_id: components["schemas"]["IndexSeriesId"];
                price: components["schemas"]["StoredVersion"] | null;
                activity: components["schemas"]["StoredVersion"] | null;
            }[];
            markets: {
                series_id: components["schemas"]["MarketActivitySeriesId"];
                activity: components["schemas"]["StoredVersion"] | null;
            }[];
            etf: components["schemas"]["StoredVersion"] | null;
        };
        StorageStatus: {
            quarantined: boolean;
            reason: string | null;
            last_structure: string | null;
            last_full: string | null;
            structure_due: boolean;
            full_due: boolean;
            available: boolean;
        };
        StoredPriceOverview: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            /** @enum {integer} */
            storage_decimals: 2 | 4;
            verification: components["schemas"]["IndexSeriesVerification"];
            observation_id: components["schemas"]["ObjectId"];
            source_coverage: components["schemas"]["StoredDateRange"];
            requested_range: components["schemas"]["StoredDateRange"];
            returned_range: components["schemas"]["StoredDateRange"] | null;
            calculation_input_range: components["schemas"]["StoredDateRange"] | null;
            sources: components["schemas"]["IndexSeriesRetrievalSource"][];
            instrument: components["schemas"]["IndexSeriesInstrument"];
            source_policy_version: components["schemas"]["IndexSeriesSourcePolicy"];
            summary: components["schemas"]["IndexSeriesSummary"];
            performance: {
                day_5: components["schemas"]["IndexSeriesCalculationScalar"];
                day_20: components["schemas"]["IndexSeriesCalculationScalar"];
                day_60: components["schemas"]["IndexSeriesCalculationScalar"];
                year_1: components["schemas"]["IndexSeriesCalculationScalar"];
            };
            observed_at: string;
            bars: {
                trade_date: components["schemas"]["Day"];
                open: components["schemas"]["IndexSeriesPoint"];
                high: components["schemas"]["IndexSeriesPoint"];
                low: components["schemas"]["IndexSeriesPoint"];
                close: components["schemas"]["IndexSeriesPoint"];
            }[];
        };
        StoredPriceRange: {
            index_id: components["schemas"]["IndexSeriesId"];
            snapshot_id: components["schemas"]["ObjectId"];
            /** @constant */
            formula_version: "index-price-calculations-v1";
            /** @enum {string} */
            calendar_version: "cn-indices-sse-szse-2023-2026-v1" | "cn-indices-sse-szse-2016-2026-v2";
            anchor_date: components["schemas"]["Day"];
            /** @constant */
            pit_grade: "latest_only";
            /** @constant */
            unit: "点";
            /** @enum {integer} */
            storage_decimals: 2 | 4;
            verification: components["schemas"]["IndexSeriesVerification"];
            observation_id: components["schemas"]["ObjectId"];
            source_coverage: components["schemas"]["StoredDateRange"];
            requested_range: components["schemas"]["StoredDateRange"];
            returned_range: components["schemas"]["StoredDateRange"] | null;
            calculation_input_range: components["schemas"]["StoredDateRange"] | null;
            sources: components["schemas"]["IndexSeriesRetrievalSource"][];
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            ma_periods: (5 | 10 | 20 | 30 | 60 | 120 | 180 | 250)[];
            series: components["schemas"]["IndexSeriesCalculationSeries"];
            /** @description 固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。 */
            navigation_periods: components["schemas"]["StoredDateRange"][];
        };
        StoredPriceView: components["schemas"]["StoredPriceOverview"] | components["schemas"]["StoredPriceRange"];
        StoredActivitySeries: {
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            /** @enum {string} */
            field: "volume" | "amount";
            rows: {
                start: string;
                end: string;
                period_start: string;
                period_end: string;
                sample_count: number;
                total: components["schemas"]["MarketActivityScalar"];
                change_pct: components["schemas"]["MarketActivityScalar"];
                ma: components["schemas"]["MarketActivityScalar"][];
            }[];
            ma_availability: {
                period: number;
                available: boolean;
                sample_count: number;
                required_count: number;
                reason: string | null;
            }[];
        };
        StoredActivityRange: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            /** @constant */
            pit_grade: "latest_only";
            observation_id: components["schemas"]["ObjectId"];
            anchor_date: string;
            calendar_version: string;
            source_policy_version: string;
            source_coverage: components["schemas"]["StoredDateRange"];
            requested_range: components["schemas"]["StoredDateRange"];
            returned_range: components["schemas"]["StoredDateRange"] | null;
            calculation_input_range: components["schemas"]["StoredDateRange"] | null;
            sources: components["schemas"]["MarketActivityObservedSource"][];
            /** @enum {string} */
            frequency: "daily" | "weekly" | "monthly";
            ma_periods: (5 | 10 | 20 | 30 | 60 | 120 | 180 | 250)[];
            /** @enum {string} */
            field: "volume" | "amount";
            series: components["schemas"]["StoredActivitySeries"];
            source_scope: string;
            /** @constant */
            source_revision_relation: "unknown";
            binding: {
                version: string;
                price_object_id: components["schemas"]["ObjectId"];
                activity_object_id: components["schemas"]["ObjectId"];
                /** @enum {string} */
                relation: "same_source_object" | "different_source_objects";
                /** @enum {string} */
                comparison: "exact_available_values_match" | "instrument_and_date";
            } | null;
            /** @description 固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。 */
            navigation_periods: components["schemas"]["StoredDateRange"][];
        };
        StoredMarketOverview: {
            /** @enum {string} */
            series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            activity_id: components["schemas"]["ObjectId"];
            price_snapshot_id: components["schemas"]["ObjectId"] | null;
            /** @enum {string} */
            formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            /** @constant */
            pit_grade: "latest_only";
            observation_id: components["schemas"]["ObjectId"];
            anchor_date: string;
            calendar_version: string;
            source_policy_version: string;
            source_coverage: components["schemas"]["StoredDateRange"];
            requested_range: components["schemas"]["StoredDateRange"];
            returned_range: components["schemas"]["StoredDateRange"] | null;
            calculation_input_range: components["schemas"]["StoredDateRange"] | null;
            sources: components["schemas"]["MarketActivityObservedSource"][];
            series: components["schemas"]["StoredActivitySeries"];
            comparisons: {
                day_5: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                day_20: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                day_60: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
                year_1: {
                    baseline: components["schemas"]["MarketActivityScalar"];
                    comparison: components["schemas"]["MarketActivityScalar"];
                    sample_count: number;
                };
            } | null;
            source_scope: string;
            /** @constant */
            source_revision_relation: "unknown";
            binding: {
                version: string;
                price_object_id: components["schemas"]["ObjectId"];
                activity_object_id: components["schemas"]["ObjectId"];
                /** @enum {string} */
                relation: "same_source_object" | "different_source_objects";
                /** @constant */
                comparison: "exact_available_values_match";
            } | null;
            /** @description 固定发布全覆盖的实际周期起止日，仅日期导航，不含范围外行情值。 */
            navigation_periods: components["schemas"]["StoredDateRange"][];
        };
        StoredActivityView: components["schemas"]["StoredActivityRange"] | components["schemas"]["StoredMarketOverview"];
        EtfHolderChange: {
            /** @enum {string} */
            state: "increase" | "decrease" | "unchanged" | "new" | "unavailable";
            value: string | null;
            reason: string | null;
        };
        EtfHolderSummary: {
            id: string;
            label: string;
            report_date: string;
            published_date: string;
            version: string;
            national_ratio: string | null;
            national_reason: string | null;
            /** @enum {string} */
            completeness: "complete" | "partial" | "unverified";
            institution?: components["schemas"]["EtfInstitutionSummary"];
        };
        EtfHolderCatalog: {
            reports: components["schemas"]["EtfHolderSummary"][];
            default_report_id: string | null;
            reason: "no_public_report" | null;
        };
        EtfReportHolder: {
            subject_id: string;
            name: string;
            shares: string;
            ratio: string | null;
            identity_confirmed: boolean;
            identity_basis: string | null;
            identity_source_id: components["schemas"]["PublicDigest"] | null;
            /** @enum {string} */
            classification: "included" | "excluded" | "unknown";
            classification_basis: string | null;
            classification_source_id: components["schemas"]["PublicDigest"] | null;
            change: components["schemas"]["EtfHolderChange"];
        };
        EtfHolderReportDetail: {
            id: string;
            member_id: string;
            label: string;
            report_date: string;
            published_date: string;
            version: string;
            source_id: components["schemas"]["PublicDigest"];
            locator: string;
            retrieved_at: string;
            total_shares: string | null;
            denominator_basis: string | null;
            /** @enum {string} */
            completeness: "complete" | "partial" | "unverified";
            national_ratio: string | null;
            national_reason: string | null;
            rows: components["schemas"]["EtfReportHolder"][];
            top_ten_shares: string | null;
            top_ten_ratio: string | null;
            change: components["schemas"]["EtfHolderChange"];
            comparison_reason: string | null;
            previous_report_id: string | null;
            previous_report_date: string | null;
            comparability_basis: string | null;
            comparison_note: string;
            classification_note: string;
            sources: components["schemas"]["EtfSource"][];
        };
        EtfHolderReport: {
            /** @constant */
            schema_version: "etf-holder-report-v1";
            snapshot_id: components["schemas"]["PublicDigest"];
            member_id: string;
            observation_date: string;
            evidence_version: string;
            confirmed_at: string;
            confirmation: string;
            report: components["schemas"]["EtfHolderReportDetail"];
        };
        /** @description 全部机构汇总，独立于前十完整性；ratio/change_rate为小数比值，points为百分点，各指标分别报告缺失原因。 */
        EtfInstitutionSummary: {
            shares: string | null;
            ratio: string | null;
            points: string | null;
            change_rate: string | null;
            ratio_reason: string | null;
            points_reason: string | null;
            change_reason: string | null;
            previous_report_id: string | null;
            previous_report_date: string | null;
            previous_label: string | null;
            source_id: components["schemas"]["PublicDigest"] | null;
            locator: string | null;
            total_shares: string | null;
            denominator_basis: string | null;
            denominator_source_id: components["schemas"]["PublicDigest"] | null;
            denominator_locator: string | null;
            previous: components["schemas"]["EtfInstitutionBasis"] | null;
        };
        /** @description 明确关联且观察日已公开的上期修订原值和来源，不以同一期可选更正版替换。 */
        EtfInstitutionBasis: {
            id: string;
            label: string;
            report_date: string;
            published_date: string;
            version: string;
            shares: string | null;
            source_id: components["schemas"]["PublicDigest"] | null;
            locator: string | null;
            total_shares: string | null;
            denominator_basis: string | null;
            denominator_source_id: components["schemas"]["PublicDigest"] | null;
            denominator_locator: string | null;
        };
        StockLookupId: string;
        /** @enum {string} */
        StockMaterialKind: "prices" | "finance" | "annual" | "interim" | "capital";
        StockIdentity: {
            id: components["schemas"]["StockLookupId"];
            code: string;
            /** @enum {string} */
            market: "SH" | "SZ" | "BJ";
            name: string | null;
            pinyin: string | null;
            /** @enum {string} */
            kind?: "etf";
        };
        StockListQuote: {
            id: components["schemas"]["StockLookupId"];
            date: components["schemas"]["Day"];
            close: string;
            change_pct: string | null;
        };
        StockQuotes: {
            items: components["schemas"]["StockListQuote"][];
        };
        StockCatalog: {
            items: components["schemas"]["StockIdentity"][];
            total: number;
            offset: number;
            catalog_count: number;
            complete: boolean;
            updated_at: string | null;
            issue: string | null;
            etf_count?: number;
            etf_complete?: boolean;
            etf_as_of?: string | null;
        };
        StockFavorites: {
            items: components["schemas"]["StockIdentity"][];
        };
        StockFavoriteBody: {
            selected: boolean;
        };
        StockDisplayValue: {
            label: string;
            value: string;
            unit: string;
        };
        /** @enum {string} */
        StockFilingCoverage: "partial" | "complete";
        StockMaterial: {
            periods_to_check?: string[];
            coverage?: components["schemas"]["StockFilingCoverage"];
            kind: components["schemas"]["StockMaterialKind"];
            /** @enum {string} */
            state: "missing" | "downloading" | "checking" | "ready" | "failed";
            period: string;
            source: string | null;
            note: string | null;
            object_id: components["schemas"]["PublicDigest"] | null;
            count: number;
            values: components["schemas"]["StockDisplayValue"][];
        };
        /** @description stock-structured-v1 返回本地五模块完整性，stock-filing-v1 沿用原分项覆盖字段。 */
        StockDetail: {
            job_active?: boolean;
            /** @description 本次下载的五个模块全部应有字段已从 SQLite 核实可读。 */
            page_complete?: boolean;
            /** @enum {integer} */
            history_years?: 3 | 5 | 10;
            local_plan_id?: components["schemas"]["PublicDigest"];
            requested_id: components["schemas"]["StockLookupId"];
            stock: components["schemas"]["StockIdentity"];
            as_of: string;
            enabled: boolean;
            reason: string | null;
            plan_id: components["schemas"]["PublicDigest"] | null;
            request_id: string | null;
            materials: components["schemas"]["StockMaterial"][];
        };
        StockFile: {
            stock_id: components["schemas"]["StockLookupId"];
            kind: components["schemas"]["StockMaterialKind"];
            object_id: components["schemas"]["PublicDigest"];
            /** @enum {string} */
            media_type: "application/json" | "application/pdf";
            content: string;
        };
        StockDownloadBody: {
            /** @enum {string} */
            report_kind?: "finance" | "annual" | "interim" | "finance_index";
            plan_id: components["schemas"]["PublicDigest"];
        };
        StockCandle: {
            start: string;
            end: string;
            open: string;
            high: string;
            low: string;
            close: string;
            volume: string;
            amount: string;
            ma5: string | null;
            ma20: string | null;
            change: string | null;
            change_pct: string | null;
            coverage: string;
        };
        StockPriceHistory: {
            source: string;
            version: string | null;
            note: string;
            daily: components["schemas"]["StockCandle"][];
            weekly: components["schemas"]["StockCandle"][];
            monthly: components["schemas"]["StockCandle"][];
        };
        StockRevenueLine: {
            dimension: string;
            name: string;
            amount: string;
            pct: string | null;
            page?: number;
        };
        /** @description F10 各自分组报告的收入合计，单位元。stock-business-v1 客户端可读取。 */
        StockBusinessSourceTotals: {
            product?: string;
            industry?: string;
            region?: string;
            business_segment?: string;
        };
        StockBusinessReport: {
            source_totals?: components["schemas"]["StockBusinessSourceTotals"];
            net_income_breakdown?: boolean;
            kind: string;
            period: string;
            published: string;
            version: string;
            source: string;
            profile: string;
            profile_page: number | null;
            total: string | null;
            lines: components["schemas"]["StockRevenueLine"][];
            notes: {
                product: string;
                industry: string;
                region: string;
            };
        };
        StockFinancialValue: {
            key: string;
            value: string | null;
            reason: string;
            proof: string;
            quarter: string | null;
            quarter_reason: string;
            quarter_proof: string;
            quarter_method?: components["schemas"]["StockQuarterMethod"];
            yoy: string | null;
            yoy_reason: string;
        };
        StockFinancialReport: {
            period: string;
            published: string;
            version: string | null;
            metrics: components["schemas"]["StockFinancialValue"][];
            quarter_series?: components["schemas"]["StockQuarterSeries"];
            reported_quarters: components["schemas"]["StockReportedQuarter"][];
            ttm_parent?: string | null;
            ttm_sales?: string | null;
            disclosure?: string;
        };
        StockPeerRow: {
            id: components["schemas"]["StockLookupId"];
            value: string | null;
            rank: number | null;
        };
        StockPeerMetric: {
            key: string;
            date: string;
            median: string | null;
            rows: components["schemas"]["StockPeerRow"][];
            valid: number;
            version: string;
        };
        StockPeerMember: {
            source_id: components["schemas"]["StockLookupId"];
            stock: components["schemas"]["StockIdentity"];
        };
        StockPeerIndustry: {
            path: string;
            observed: string;
            table_period?: string;
            headline_count?: number;
            version: string;
            members: components["schemas"]["StockPeerMember"][];
            metrics: components["schemas"]["StockPeerMetric"][];
            comparable_pe_period: string | null;
        };
        StockMultiple: {
            key: string;
            value: string | null;
            base: string | null;
            period: string;
            published: string | null;
            reason: string;
            proof: string;
            peer: string | null;
            peer_note: string;
        };
        StockValuation: {
            a_share_cap?: string | null;
            a_share_note?: string;
            date: string | null;
            close: string | null;
            shares: string | null;
            share_note: string;
            cap: string | null;
            cap_note: string;
            items: components["schemas"]["StockMultiple"][];
            dividend?: components["schemas"]["StockDividendYield"];
        };
        StockFilingLink: {
            period: string;
            published: string;
            title: string;
            url: string;
        };
        StockResearch: {
            filings?: components["schemas"]["StockFilingLink"][];
            requested_id: components["schemas"]["StockLookupId"];
            prices: components["schemas"]["StockPriceHistory"];
            business: components["schemas"]["StockBusinessReport"][];
            finance: components["schemas"]["StockFinancialReport"][];
            peers: components["schemas"]["StockPeerIndustry"] | null;
            valuation: components["schemas"]["StockValuation"];
            issues: {
                prices: string;
                finance: string;
                annual: string;
                interim: string;
                peers: string;
            };
            finance_gaps?: {
                period: string;
                reason: string;
            }[];
        };
        /** @enum {string} */
        StockQuarterMethod: "披露" | "复算" | "估算";
        StockQuarterPoint: {
            method?: components["schemas"]["StockQuarterMethod"];
            key: string;
            quarter: number;
            value: string | null;
            proof: string;
            reason: string;
        };
        StockQuarterSeries: components["schemas"]["StockQuarterPoint"][];
        StockReportedQuarter: {
            key: string;
            quarter: number;
            value: string;
            proof: string;
        };
        StockRecent: {
            items: components["schemas"]["StockIdentity"][];
        };
        StockDefault: {
            stock: components["schemas"]["StockIdentity"] | null;
        };
        StockPeerDownload: {
            requested_id: components["schemas"]["StockLookupId"];
            as_of: string;
            active: boolean;
            enabled: boolean;
            note: string;
            request_id: components["schemas"]["RequestId"] | null;
        };
        StockDividendYield: {
            value: string | null;
            start: string | null;
            end: string | null;
            reason: string;
            proof: string;
        };
        EtfDownloadRequest: {
            after_close?: boolean;
        };
        EtfQueryJob: {
            active: boolean;
            after_close?: boolean;
            attempted: boolean;
            note: string;
            result?: components["schemas"]["EtfDownloadResult"];
        };
        EtfQueryRow: {
            date: string;
            open?: number | null;
            high?: number | null;
            low?: number | null;
            reported_size_cny?: number | null;
            cumulative_nav?: number | null;
            close: number | null;
            nav: number | null;
            shares: number | null;
            amount: number | null;
            volume: number | null;
            premium: number | null;
            size: number | null;
            change: number | null;
            flow: number | null;
            price_change: number | null;
            /** @description 场内涨跌幅的比较基数或暂时无法计算的原因。仅 etf-estimates-v3 返回。 */
            price_change_note?: string;
            fund_return: number | null;
            benchmark_return: number | null;
            trade_currency?: string | null;
            nav_currency?: string | null;
            raw_change?: number | null;
            raw_issue?: string | null;
            change_issue?: string | null;
            flow_issue?: string | null;
            /** @enum {string} */
            conversion_status?: "verified" | "estimated" | "uncertain";
            return_estimated?: boolean;
            return_issue?: string | null;
        };
        EtfQueryMetricWindow: {
            start: string;
            end: string;
        };
        EtfQueryPerformance: {
            fund: number | null;
            benchmark: number | null;
            difference: number | null;
            drawdown: number | null;
            fund_estimated?: boolean;
            periods?: {
                fund?: components["schemas"]["EtfQueryMetricWindow"];
                benchmark?: components["schemas"]["EtfQueryMetricWindow"];
                difference?: components["schemas"]["EtfQueryMetricWindow"];
                drawdown?: components["schemas"]["EtfQueryMetricWindow"];
            };
            difference_estimated?: boolean;
            drawdown_estimated?: boolean;
        };
        EtfQueryTotal: {
            latest_complete?: {
                start: string;
                end: string;
                value: number;
                currency: string;
                estimated: boolean;
            };
            days: number;
            value: number | null;
            start?: string | null;
            end?: string | null;
            base_date?: string | null;
            valid_days?: number;
            gaps?: string[];
            /** @enum {string} */
            status?: "covered" | "missing_input" | "history_incomplete" | "partial" | "incompatible";
            estimated_dates?: string[];
            currency?: string | null;
        };
        EtfQueryLabel: {
            name: string;
            value: string;
        };
        EtfQueryWeight: {
            name: string;
            weight: number | null;
        };
        EtfQueryPosition: {
            rank?: number;
            name: string;
            code: string;
            group: string;
            weight: number | null;
            sector: string | null;
        };
        EtfReportFieldSource: {
            /** @enum {string} */
            field: "positions" | "assets" | "industries" | "personal" | "institution" | "shares";
            period: string;
            public: string;
            source: string;
        };
        EtfQueryPortfolio: {
            field_sources?: components["schemas"]["EtfReportFieldSource"][];
            period: string;
            public: string;
            source: string;
            note: string;
            positions: components["schemas"]["EtfQueryPosition"][];
            assets: components["schemas"]["EtfQueryWeight"][];
            industries: components["schemas"]["EtfQueryWeight"][];
            top_weight: number | null;
        };
        EtfQueryHolders: {
            field_sources?: components["schemas"]["EtfReportFieldSource"][];
            period: string;
            public: string;
            source: string;
            institution: number | null;
            personal: number | null;
            shares: number | null;
            points: number | null;
            change: number | null;
        };
        EtfQueryNotice: {
            date: string;
            public: string;
            title: string;
            source: string;
        };
        EtfQueryView: {
            /** @description 仅 quick=1 时可返回。旧报告的分红证据仍需解析，依赖它的涨跌幅和跟踪收益留空。以相同参数去掉 quick 重读完整结果。 */
            reports_pending?: boolean;
            latest_rows?: {
                quote?: components["schemas"]["EtfQueryRow"];
                shares?: components["schemas"]["EtfQueryRow"];
                flow?: components["schemas"]["EtfQueryRow"];
            };
            /** @enum {string} */
            stock_holdings_status?: "none_held" | "inapplicable";
            stock: components["schemas"]["StockIdentity"];
            as_of: string;
            latest: string;
            dates: string[];
            trade_date: string | null;
            job: components["schemas"]["EtfQueryJob"];
            issues: string[];
            profile: components["schemas"]["EtfQueryLabel"][];
            rows: components["schemas"]["EtfQueryRow"][];
            totals: components["schemas"]["EtfQueryTotal"][];
            performance: components["schemas"]["EtfQueryPerformance"];
            benchmark_name: string | null;
            currency: string | null;
            periods: string[];
            portfolio: components["schemas"]["EtfQueryPortfolio"] | null;
            holders: components["schemas"]["EtfQueryHolders"] | null;
            notices: components["schemas"]["EtfQueryNotice"][];
            manager_coverage?: components["schemas"]["EtfManagerCoverage"];
            nav_history?: components["schemas"]["EtfNavHistory"];
        };
        EtfManagerCoverage: {
            company: string | null;
            source: string | null;
            start: string;
            end: string;
            fields: components["schemas"]["EtfManagerDataTypeCoverage"][];
        };
        EtfManagerDataTypeCoverage: {
            /** @enum {string} */
            kind: "nav" | "cumulative_nav" | "dividend" | "split" | "pcf";
            label: string;
            summary: string;
            count: number;
            first: string | null;
            last: string | null;
            reasons: components["schemas"]["EtfManagerCoverageReason"][];
        };
        EtfManagerCoverageReason: {
            /** @enum {string} */
            code: "source_not_connected" | "mapping_missing" | "request_failed" | "not_published" | "history_incomplete" | "not_checked" | "covered";
            dates: string[];
        };
        EtfNavHistoryRow: {
            date: string;
            source: string;
            nav: number;
            cumulative_nav: number | null;
            nav_currency: string | null;
            premium: number | null;
            size: number | null;
            shares: number | null;
            raw_change: number | null;
            change: number | null;
            flow: number | null;
            flow_issue: string | null;
            /** @enum {string} */
            conversion_status?: "verified" | "estimated" | "uncertain";
        };
        EtfNavHistory: {
            total: number;
            page: number;
            pages: number;
            latest: components["schemas"]["EtfNavHistoryRow"] | null;
            rows: components["schemas"]["EtfNavHistoryRow"][];
        };
        EtfDownloadResult: {
            /** @enum {string} */
            state: "updated" | "current" | "partial" | "failed" | "interrupted";
            saved?: number;
            issues?: components["schemas"]["EtfDownloadIssue"][];
        };
        EtfDownloadIssue: {
            asset: components["schemas"]["StockLookupId"];
            kind: string;
            source: string;
            first: components["schemas"]["Day"];
            last: components["schemas"]["Day"];
            stage: string;
            /** @enum {string} */
            code: "source_not_connected" | "mapping_missing" | "request_failed" | "save_failed" | "interrupted" | "not_published" | "missing_input" | "history_incomplete" | "inapplicable";
            reason: string;
        };
        OverviewRun: {
            request_id: components["schemas"]["RequestId"];
            instance_id: components["schemas"]["PublicInstanceId"];
            config_id: components["schemas"]["PublicDigest"];
            /** @enum {string} */
            state: "running" | "completed" | "failed" | "unknown";
            stage: string;
            results: {
                name: string;
                /** @enum {string} */
                state: "success" | "no_new_data" | "failed";
                message: string;
                updated_dates: components["schemas"]["Day"][];
            }[];
        };
    };
    responses: never;
    parameters: {
        ClientMarker: "1";
        ExpectedInstance: components["schemas"]["PublicInstanceId"];
        ExpectedConfig: components["schemas"]["PublicDigest"];
        RequestId: components["schemas"]["RequestId"];
    };
    requestBodies: never;
    headers: {
        /** @description Actual serving process; required after successful binding, including business errors. */
        ResponseInstance: components["schemas"]["PublicInstanceId"];
        /** @description Frozen serving config; required after successful binding, including business errors. */
        ResponseConfig: components["schemas"]["PublicDigest"];
        NoStore: "no-store";
    };
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    dataConsole: {
        parameters: {
            query?: {
                quick?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的数据控制台结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataConsoleSnapshot"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightdataConsole: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    dataConsolePreview: {
        parameters: {
            query: {
                asset?: components["schemas"]["StockLookupId"];
                price_scope?: "daily" | "history";
                kinds: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的数据控制台结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataConsolePreview"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightdataConsolePreview: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startDataConsole: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DataConsoleRequest"];
            };
        };
        responses: {
            /** @description 当前绑定实例的数据控制台结果。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataConsoleAccepted"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstartDataConsole: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "POST";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    health: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 公开存活探针，不读取金融数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description Unhandled error; no diagnostic paths; client treats write result as unknown. */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflighthealth: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "600";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    sessionReady: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前实现响应 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Ready"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Target boundary rejection; before business I/O. */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 当前实现响应 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightsessionReady: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "600";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesReady: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesReady"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesReady: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesCatalog: {
        parameters: {
            query?: {
                query?: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesCatalog"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesCatalog: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesOperationResult: {
        parameters: {
            query: {
                instance_id: components["schemas"]["PublicInstanceId"];
                config_id: components["schemas"]["PublicDigest"];
                operation: components["schemas"]["IndexSeriesOperationKind"];
                index_id: components["schemas"]["IndexSeriesId"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesOperationResult"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesOperationResult: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    currentIndexSeries: {
        parameters: {
            query?: {
                snapshot_id?: components["schemas"]["ObjectId"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesView"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightcurrentIndexSeries: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    fixedIndexSeries: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesView"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightfixedIndexSeries: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesEvidence: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesEvidenceView"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesEvidence: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesRange: {
        parameters: {
            query: {
                start: components["schemas"]["Day"];
                end: components["schemas"]["Day"];
                fields?: string;
                snapshot_id?: components["schemas"]["ObjectId"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesRange"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesRange: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesStatus: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesUpdateStatus"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    startIndexSeries: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateRequest"];
            };
        };
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesAcceptedOperation"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightindexSeriesStatus: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET" | "POST";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesCalculations: {
        parameters: {
            query: {
                formula_version: "index-price-calculations-v1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesCalculations"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesCalculationError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesCalculationError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"] | components["schemas"]["IndexSeriesCalculationError"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesCalculations: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
                snapshot_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketActivityReady: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityReady"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketActivityReady: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketActivityOperation: {
        parameters: {
            query: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityOperation"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketActivityOperation: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                request_id: components["schemas"]["RequestId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    currentMarketActivity: {
        parameters: {
            query?: {
                price_snapshot_id?: components["schemas"]["ObjectId"];
                anchor_date?: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityCurrent"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightcurrentMarketActivity: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    fixedMarketActivity: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivitySnapshot"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightfixedMarketActivity: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketActivityCalculations: {
        parameters: {
            query: {
                formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityCalculations"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketActivityCalculations: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketActivityEvidence: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityEvidence"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketActivityEvidence: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
                activity_id: components["schemas"]["ObjectId"];
                object_id: components["schemas"]["ObjectId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startMarketActivity: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MarketActivityUpdateBody"];
            };
        };
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityOperation"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError415"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightstartMarketActivity: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "POST";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    overviewRun: {
        parameters: {
            query: {
                request_id: components["schemas"]["RequestId"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OverviewRun"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    startOverviewRun: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateRequest"];
            };
        };
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OverviewRun"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightOverviewRun: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET" | "POST";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    overviewUpdateStatus: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OverviewUpdateStatus"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightOverviewUpdateStatus: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    etfFlowReady: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfReady"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightetfFlowReady: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    currentEtfFlow: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfCurrent"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightcurrentEtfFlow: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    etfFlowView: {
        parameters: {
            query: {
                mode: "current";
                period: "20" | "60" | "120" | "260";
                end?: string;
                group?: components["schemas"]["PublicDigest"];
                daily_revision?: components["schemas"]["PublicDigest"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfView"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightetfFlowView: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    etfFlowEvidence: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfEvidence"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightetfFlowEvidence: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startEtfFlow: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EtfUpdateBody"];
            };
        };
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfOperation"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfOperation"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightstartEtfFlow: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "POST";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    etfFlowOperation: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfOperation"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightetfFlowOperation: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    indexSeriesView: {
        parameters: {
            query: {
                snapshot_id: components["schemas"]["ObjectId"];
                observation_id: components["schemas"]["ObjectId"];
                formula_version: "index-price-calculations-v1";
                detail: "overview" | "range";
                start?: components["schemas"]["Day"];
                end?: components["schemas"]["Day"];
                frequency?: "daily" | "weekly" | "monthly";
                ma?: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StoredPriceView"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightindexSeriesView: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                index_id: components["schemas"]["IndexSeriesId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketActivityView: {
        parameters: {
            query: {
                activity_id: components["schemas"]["ObjectId"];
                observation_id: components["schemas"]["ObjectId"];
                price_snapshot_id?: components["schemas"]["ObjectId"];
                anchor_date?: components["schemas"]["Day"];
                formula_version: "market-activity-calculations-v1" | "market-activity-calculations-sse-szse-v1";
                detail: "overview" | "range";
                start?: components["schemas"]["Day"];
                end?: components["schemas"]["Day"];
                frequency?: "daily" | "weekly" | "monthly";
                ma?: string;
                field?: "volume" | "amount";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StoredActivityView"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description B量额身份校验后的响应；来源缺口不代表有效数据。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketActivityError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketActivityView: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                series_id: "sse:000001:price" | "szse:399001:price" | "szse:399006:price" | "sse:000688:price" | "cn-a-turnover" | "cn-a-turnover-sse-szse";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    marketVersions: {
        parameters: {
            query?: {
                etf_daily?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketVersions"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightmarketVersions: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    storageStatus: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StorageStatus"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexSeriesError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightstorageStatus: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    etfFlowHolderReport: {
        parameters: {
            query: {
                end: string;
                daily_revision?: components["schemas"]["PublicDigest"];
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                member_id: string;
                report_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfHolderReport"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError400"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description ETF固定身份响应；缺数据与未记录不会伪装为零或正常。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
        };
    };
    preflightetfFlowHolderReport: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                snapshot_id: components["schemas"]["PublicDigest"];
                member_id: string;
                report_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockCatalog: {
        parameters: {
            query?: {
                query?: string;
                offset?: string;
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockCatalog"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockCatalog: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockQuotes: {
        parameters: {
            query: {
                quick?: "1";
                ids: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockQuotes"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockQuotes: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockFavorites: {
        parameters: {
            query?: {
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockFavorites"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockFavorites: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    setStockFavorite: {
        parameters: {
            query?: {
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StockFavoriteBody"];
            };
        };
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockFavorites"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightsetStockFavorite: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockDetails: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockDetail"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockDetails: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startStockDownload: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StockDownloadBody"];
            };
        };
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockDetail"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstartStockDownload: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockMaterialFile: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
                kind: components["schemas"]["StockMaterialKind"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockFile"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockMaterialFile: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
                kind: components["schemas"]["StockMaterialKind"];
                object_id: components["schemas"]["PublicDigest"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockResearch: {
        parameters: {
            query?: {
                /** @description 按本地不复权行情的实际交易日收盘回看财务和估值。省略时使用最新已发布财报。 */
                as_of?: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockResearch"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockResearch: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockRecent: {
        parameters: {
            query?: {
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockRecent"];
                };
            };
            /** @description 按本地股票服务的请求边界返回错误。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockRecent: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockDefault: {
        parameters: {
            query?: {
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockDefault"];
                };
            };
            /** @description 按本地股票服务的请求边界返回错误。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockDefault: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    recordStockVisit: {
        parameters: {
            query?: {
                include_etf?: "1";
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateRequest"];
            };
        };
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockRecent"];
                };
            };
            /** @description 按本地股票服务的请求边界返回错误。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightrecordStockVisit: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockPeerDownload: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockPeerDownload"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockPeerDownload: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startStockPeerDownload: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateRequest"];
            };
        };
        responses: {
            /** @description 当前绑定实例的股票查询结果。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockPeerDownload"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 新指数特性响应；身份已接受的业务响应携带实例与新配置摘要。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstartStockPeerDownload: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    stockEtfQuery: {
        parameters: {
            query?: {
                quick?: "1";
                as_of?: string;
                report?: string;
                days?: "20" | "60" | "120" | "250";
                /** @description 可选，从 1 到 9999，各种 Accept 版本均可使用。传入时返回 nav_history，每页最多 10 条，按观察日可见的净值归属日倒序，包含休市日披露的净值。页码超过末页时返回末页，无记录时返回第 1 页空列表。省略时不返回 nav_history。 */
                nav_page?: string;
            };
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description 当前绑定实例中所选 ETF 的本地查询结果。 */
            200: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfQueryView"];
                };
            };
            /** @description ETF 查询的请求格式或参数无效。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstockEtfQuery: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
    startStockEtfDownload: {
        parameters: {
            query?: never;
            header: {
                "X-Wolf-Client": components["parameters"]["ClientMarker"];
                "X-Wolf-Expected-Instance": components["parameters"]["ExpectedInstance"];
                "X-Wolf-Expected-Config": components["parameters"]["ExpectedConfig"];
                "X-Wolf-Request-Id": components["parameters"]["RequestId"];
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EtfDownloadRequest"];
            };
        };
        responses: {
            /** @description 所选 ETF 的下载任务回执，含当前进度。 */
            202: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfQueryJob"];
                };
            };
            /** @description ETF 下载的请求格式或参数无效。 */
            400: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            403: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError403"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            404: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError404"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            409: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError409"];
                };
            };
            /** @description 下载请求须使用受支持的 JSON 媒体类型。 */
            415: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError415"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            422: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError422"];
                };
            };
            /** @description 未处理异常不泄露内部资料；写入结果不能据此推定回滚。 */
            500: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": components["schemas"]["InternalError"];
                };
            };
            /** @description 请求未完成，按错误原因和实例绑定处理。 */
            503: {
                headers: {
                    "Cache-Control": components["headers"]["NoStore"];
                    "X-Wolf-Instance": components["headers"]["ResponseInstance"];
                    "X-Wolf-Config": components["headers"]["ResponseConfig"];
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BusinessError"] | components["schemas"]["BoundaryError503"];
                };
            };
        };
    };
    preflightstartStockEtfDownload: {
        parameters: {
            query?: never;
            header: {
                Origin: string;
                "Access-Control-Request-Method": "GET";
                "Access-Control-Request-Headers": string;
            };
            path: {
                stock_id: components["schemas"]["StockLookupId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Valid metadata-only preflight. No body or business I/O. */
            204: {
                headers: {
                    "Access-Control-Allow-Origin"?: string;
                    "Access-Control-Allow-Methods"?: string;
                    "Access-Control-Allow-Headers"?: string;
                    "Access-Control-Max-Age"?: "0";
                    Vary?: "Origin, Access-Control-Request-Method, Access-Control-Request-Headers";
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Malformed preflight. */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError400"];
                };
            };
            /** @description Host, Origin or metadata denied. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError403"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError404"];
                };
            };
            /** @description Preflight route/method fallback; no business I/O. */
            405: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BoundaryError405"];
                };
            };
        };
    };
}
