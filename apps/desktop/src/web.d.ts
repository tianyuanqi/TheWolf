/** 自动生成，修改 pmi.web 后运行 npm run generate:web。 */
export interface paths {
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Overview */
        get: operations["overview_api_overview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview/anchors": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Save Anchors */
        put: operations["save_anchors_api_overview_anchors_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Update Overview */
        post: operations["update_overview_api_overview_update_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/flows": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Flows */
        get: operations["flows_api_flows_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/flows/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Update Flows */
        post: operations["update_flows_api_flows_update_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/flows/reports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Load Pool Reports */
        post: operations["load_pool_reports_api_flows_reports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/flow-pools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Pool */
        post: operations["create_pool_api_flow_pools_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/flow-pools/{pool_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Pool */
        delete: operations["delete_pool_api_flow_pools__pool_id__delete"];
        options?: never;
        head?: never;
        /** Update Pool */
        patch: operations["update_pool_api_flow_pools__pool_id__patch"];
        trace?: never;
    };
    "/api/flow-pools/{pool_id}/home": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Set Home Pool */
        put: operations["set_home_pool_api_flow_pools__pool_id__home_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Market Events */
        get: operations["market_events_api_market_events_get"];
        put?: never;
        /** New Event */
        post: operations["new_event_api_market_events_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-events/{event_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Event */
        delete: operations["delete_event_api_market_events__event_id__delete"];
        options?: never;
        head?: never;
        /** Update Event */
        patch: operations["update_event_api_market_events__event_id__patch"];
        trace?: never;
    };
    "/api/catalog/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Update Catalog */
        post: operations["update_catalog_api_catalog_update_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/securities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Search */
        get: operations["search_api_securities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/favorites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Favorites */
        get: operations["favorites_api_favorites_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/favorites/{sid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Favorite */
        put: operations["favorite_api_favorites__sid__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/recent": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Recent */
        get: operations["recent_api_recent_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/recent/{sid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Visit */
        post: operations["visit_api_recent__sid__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{sid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Stock */
        get: operations["stock_api_stocks__sid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stocks/{sid}/anchors": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Save Stock Anchors */
        put: operations["save_stock_anchors_api_stocks__sid__anchors_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etfs/{sid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Fund */
        get: operations["fund_api_etfs__sid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/securities/{sid}/update": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Update */
        post: operations["update_api_securities__sid__update_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/etfs/{sid}/reports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Load Reports */
        post: operations["load_reports_api_etfs__sid__reports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inventory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Inventory */
        get: operations["inventory_api_inventory_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/balances": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Balances */
        get: operations["balances_api_balances_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/balances/calibrate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Calibrate */
        post: operations["calibrate_api_balances_calibrate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Settings */
        get: operations["settings_api_settings_get"];
        /** Set Years */
        put: operations["set_years_api_settings_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview */
        post: operations["preview_api_updates_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Records */
        get: operations["records_api_updates_get"];
        put?: never;
        /** Execute */
        post: operations["execute_api_updates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/delete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Delete Records */
        post: operations["delete_records_api_updates_delete_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Record */
        get: operations["record_api_updates__job_id__get"];
        put?: never;
        post?: never;
        /** Delete Record */
        delete: operations["delete_record_api_updates__job_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/{job_id}/details": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Details */
        get: operations["details_api_updates__job_id__details_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel */
        post: operations["cancel_api_updates__job_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/updates/{job_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Retry */
        post: operations["retry_api_updates__job_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AnchorInput */
        AnchorInput: {
            /** Sid */
            sid?: string | null;
            /** Slot */
            slot?: ("low" | "high") | null;
            /** Date */
            date?: string | null;
            /** Sync */
            sync: boolean;
        };
        /** Anchors */
        Anchors: {
            /** Sync */
            sync: boolean;
            /** Items */
            items: {
                [key: string]: components["schemas"]["IndexAnchors"];
            };
        };
        /** Balance */
        Balance: {
            /** Alias */
            alias: string;
            /** Account */
            account: string | null;
            /** Daily Limit */
            daily_limit: number;
            /** Used */
            used: number;
            /** Adjustment */
            adjustment: number;
            /** Reserved */
            reserved: number;
            /** Remaining */
            remaining: number;
            /** Status */
            status: string;
        };
        /** Bar */
        Bar: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Open */
            open: string;
            /** High */
            high: string;
            /** Low */
            low: string;
            /** Close */
            close: string;
            /** Previous Close */
            previous_close: string | null;
            /** Change */
            change: string | null;
            /** Change Pct */
            change_pct: string | null;
            /** Volume */
            volume: string | null;
            /** Volume Unit */
            volume_unit: string | null;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Averages */
            averages: {
                [key: string]: string | null;
            };
            /** Inputs */
            inputs: components["schemas"]["Evidence"][];
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /** Amount Averages */
            amount_averages: {
                [key: string]: string | null;
            };
            /** Volume Averages */
            volume_averages: {
                [key: string]: string | null;
            };
        };
        /** Cache */
        Cache: {
            /** Sid */
            sid: string;
            /** Kind */
            kind: string;
            /** Name */
            name: string | null;
            /** Can Update */
            can_update: boolean;
            /** Coverage */
            coverage: {
                [key: string]: [
                    string,
                    string
                ];
            };
            /** Last Saved */
            last_saved: string | null;
            /** Gaps */
            gaps: components["schemas"]["Gap"][];
        };
        /** Calibration */
        Calibration: {
            /** Alias */
            alias: string;
            /** Used */
            used: number;
        };
        /** Capital */
        Capital: {
            /** Shares */
            shares: string | null;
            /** Reason */
            reason: string | null;
            /** Confirmation */
            confirmation: string | null;
            basis: components["schemas"]["Evidence"] | null;
            /** Tradable Shares */
            tradable_shares?: string | null;
        };
        /** CatalogSelection */
        CatalogSelection: {
            /** Kind */
            kind?: ("stock" | "etf") | null;
        };
        /** Chart */
        Chart: {
            /** Bars */
            bars: components["schemas"]["Bar"][];
            /** Missing */
            missing: string[];
            /** Suspended On */
            suspended_on: string | null;
        };
        /** Confirm */
        Confirm: {
            /** Sid */
            sid?: string | null;
            /**
             * Finance
             * @default false
             */
            finance?: boolean;
            /**
             * History
             * @default false
             */
            history?: boolean;
            /** Targets */
            targets: string[];
            /** First */
            first: string | null;
            /** Last */
            last: string | null;
        };
        /** Daily */
        Daily: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Close */
            close: string | null;
            /** Reference Price */
            reference_price: string | null;
            /** Volume Shares */
            volume_shares: string | null;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Price Currency */
            price_currency: string | null;
            /** Shares */
            shares: string | null;
            /** Unit Nav */
            unit_nav: string | null;
            /** Cumulative Nav */
            cumulative_nav: string | null;
            /** Nav Currency */
            nav_currency: string | null;
            /** Premium Pct */
            premium_pct: string | null;
            /** Estimated Assets */
            estimated_assets: string | null;
            /** Raw Difference */
            raw_difference: string | null;
            /** Ratio */
            ratio: string | null;
            /** Comparable Difference */
            comparable_difference: string | null;
            /** Flow Yuan */
            flow_yuan: string | null;
            /** Reason */
            reason: string | null;
            /** Dividend */
            dividend: string | null;
            /** Inputs */
            inputs: {
                [key: string]: components["schemas"]["Evidence"];
            };
        };
        /** DailyClose */
        DailyClose: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Close */
            close: string;
        };
        /** DeleteJobsInput */
        DeleteJobsInput: {
            /** Job Ids */
            job_ids: number[];
        };
        /** DeleteResult */
        DeleteResult: {
            /** Deleted Ids */
            deleted_ids: number[];
            /**
             * Skipped Active Ids
             * @default []
             */
            skipped_active_ids?: number[];
        };
        /** DeletedEvent */
        DeletedEvent: {
            deleted: components["schemas"]["MarketEvent"];
        };
        /** Dividend */
        Dividend: {
            /**
             * As Of Date
             * Format: date
             */
            as_of_date: string;
            /** Published At */
            published_at: string | null;
            /** Fetched At */
            fetched_at: string;
            /** Version */
            version: number;
            /** Original Id */
            original_id: number;
            /** Source */
            source: string;
            /** Kind */
            kind: string;
            /** Item */
            item: string;
            /** Value */
            value: string | null;
            /** Unit */
            unit: string | null;
            /** Text Value */
            text_value: string | null;
            /** Disclosure Url */
            disclosure_url: string | null;
        };
        /** DividendPlan */
        DividendPlan: {
            /** Key */
            key: string;
            /** Kind */
            kind: string;
            /**
             * As Of Date
             * Format: date
             */
            as_of_date: string;
            /** Period Label */
            period_label: string;
            /** Send Per 10 */
            send_per_10: string | null;
            /** Give Per 10 */
            give_per_10: string | null;
            /** Change Per 10 */
            change_per_10: string | null;
            /** Reg Date */
            reg_date: string | null;
            /** Ex Date */
            ex_date: string | null;
            /** List Date */
            list_date: string | null;
            /** Status */
            status: string | null;
            /** Implemented */
            implemented: boolean;
            /** Published At */
            published_at: string | null;
            /** Disclosure Url */
            disclosure_url: string | null;
        };
        /** DividendSummary */
        DividendSummary: {
            /** Plans */
            plans: components["schemas"]["DividendPlan"][];
            /** Yield Series */
            yield_series: components["schemas"]["DividendYieldPoint"][];
            /** Latest Yield Pct */
            latest_yield_pct: string | null;
            /** Latest Rolling Send Per 10 */
            latest_rolling_send_per_10: string | null;
            /** Latest Date */
            latest_date: string | null;
        };
        /** DividendYieldPoint */
        DividendYieldPoint: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Close */
            close: string;
            /** Rolling Send Per 10 */
            rolling_send_per_10: string;
            /** Yield Pct */
            yield_pct: string;
            /**
             * Ex Events
             * @default []
             */
            ex_events?: string[];
        };
        /** Estimate */
        Estimate: {
            /** Count */
            count: number;
            /** Targets */
            targets: string[];
            /** Estimated Requests */
            estimated_requests: number;
            /** Balances */
            balances: components["schemas"]["Balance"][];
            /** First */
            first: string | null;
            /** Last */
            last: string | null;
        };
        /** EtfConversion */
        EtfConversion: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Ratio */
            ratio: string;
        };
        /** EtfDetail */
        EtfDetail: {
            /** Rows */
            rows: components["schemas"]["Daily"][];
            /** Totals */
            totals: {
                [key: string]: components["schemas"]["Total"];
            };
            institution: components["schemas"]["Institution"] | null;
            performance: components["schemas"]["Performance"];
            /** Perf Ranges */
            perf_ranges: {
                [key: string]: components["schemas"]["PerformanceRange"];
            };
            summary: components["schemas"]["EtfSummary"];
            /** Profile */
            profile: {
                [key: string]: components["schemas"]["Report"];
            };
            /** Notices */
            notices: components["schemas"]["Report"][];
            /** Portfolio */
            portfolio: {
                [key: string]: components["schemas"]["Report"][];
            };
            /** Holders */
            holders: {
                [key: string]: components["schemas"]["Report"][];
            };
        };
        /** EtfPoolRef */
        EtfPoolRef: {
            /** Pool Id */
            pool_id: number;
            /** Name */
            name: string;
            /** Is Home */
            is_home: boolean;
        };
        /** EtfSummary */
        EtfSummary: {
            /** Cached */
            cached: boolean;
            /** Name */
            name: string;
            /** Short Name */
            short_name: string | null;
            /** Tracking Index */
            tracking_index: string | null;
            /** Listed */
            listed: string | null;
            /** Latest Price Date */
            latest_price_date: string | null;
            /** Latest Nav Date */
            latest_nav_date: string | null;
            /** Latest Shares Date */
            latest_shares_date: string | null;
            /** Latest Flow Date */
            latest_flow_date: string | null;
            /** Staggered */
            staggered: boolean;
            /** Latest Close */
            latest_close: string | null;
            /** Latest Change Pct */
            latest_change_pct: string | null;
            /** Latest Volume Shares */
            latest_volume_shares: string | null;
            /** Latest Amount Yuan */
            latest_amount_yuan: string | null;
            /** Latest Amt Ratio 20 */
            latest_amt_ratio_20: string | null;
            /** Latest Ma20 Amount Yuan */
            latest_ma20_amount_yuan: string | null;
            /** Latest Unit Nav */
            latest_unit_nav: string | null;
            /** Latest Cumulative Nav */
            latest_cumulative_nav: string | null;
            /** Latest Premium Pct */
            latest_premium_pct: string | null;
            /** Latest Assets Yuan */
            latest_assets_yuan: string | null;
            /** Latest Assets Shares */
            latest_assets_shares: string | null;
            /** Latest Nav Currency */
            latest_nav_currency: string | null;
            /** Latest Shares */
            latest_shares: string | null;
            /** Latest Flow Shares */
            latest_flow_shares: string | null;
            /** Latest Raw Diff */
            latest_raw_diff: string | null;
            /** Latest Comp Diff */
            latest_comp_diff: string | null;
            /** Latest Flow Yuan */
            latest_flow_yuan: string | null;
            /** Latest Reason */
            latest_reason: string | null;
            /** Amount Ma20 */
            amount_ma20: (string | null)[];
            /** Pools */
            pools: components["schemas"]["EtfPoolRef"][];
            /** Holding Sids */
            holding_sids: {
                [key: string]: string;
            };
            /** Notice Categories */
            notice_categories: {
                [key: string]: string;
            };
            /** Conversions */
            conversions: components["schemas"]["EtfConversion"][];
            /** Nav Errors */
            nav_errors: {
                [key: string]: string;
            };
            /** Nav Unpublished */
            nav_unpublished: string[];
        };
        /** EventEdit */
        EventEdit: {
            /** Event Date */
            event_date?: string | null;
            /** Tag */
            tag?: ("政策/会议" | "汇金/官方" | "监管规则" | "市场观察" | "其他") | null;
            /** Title */
            title?: string | null;
            /** Url */
            url?: string | null;
            /** Note */
            note?: string | null;
            /** Starred */
            starred?: boolean | null;
        };
        /** EventList */
        EventList: {
            /** Events */
            events: components["schemas"]["MarketEvent"][];
            /** Years */
            years: number[];
        };
        /** Evidence */
        Evidence: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Source */
            source: string;
            /** Version */
            version: number;
            /** Published At */
            published_at: string | null;
            /** Fetched At */
            fetched_at: string;
            /** Original Id */
            original_id: number;
        };
        /** Favorite */
        Favorite: {
            /** Enabled */
            enabled: boolean;
        };
        /** FlowMember */
        FlowMember: {
            /** Rows */
            rows: components["schemas"]["FlowMemberDaily"][];
            /** Totals */
            totals: {
                [key: string]: components["schemas"]["Total"];
            };
            institution: components["schemas"]["Institution"] | null;
            /** Sid */
            sid: string;
            /** Code */
            code: string;
            /** Market */
            market: string;
            /** Name */
            name: string;
            /** Short Name */
            short_name: string;
            /** Tracking Index */
            tracking_index: string | null;
            /** Cached */
            cached: boolean;
            /** Latest Assets Yuan */
            latest_assets_yuan: string | null;
        };
        /** FlowMemberDaily */
        FlowMemberDaily: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Close */
            close: string | null;
            /** Reference Price */
            reference_price: string | null;
            /** Volume Shares */
            volume_shares: string | null;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Price Currency */
            price_currency: string | null;
            /** Shares */
            shares: string | null;
            /** Unit Nav */
            unit_nav: string | null;
            /** Cumulative Nav */
            cumulative_nav: string | null;
            /** Nav Currency */
            nav_currency: string | null;
            /** Premium Pct */
            premium_pct: string | null;
            /** Estimated Assets */
            estimated_assets: string | null;
            /** Raw Difference */
            raw_difference: string | null;
            /** Ratio */
            ratio: string | null;
            /** Comparable Difference */
            comparable_difference: string | null;
            /** Flow Yuan */
            flow_yuan: string | null;
            /** Reason */
            reason: string | null;
            /** Dividend */
            dividend: string | null;
            /** Inputs */
            inputs: {
                [key: string]: components["schemas"]["Evidence"];
            };
            /** Amt Ratio 20 */
            amt_ratio_20: string | null;
            /** Ma20 Amount Yuan */
            ma20_amount_yuan: string | null;
        };
        /** FlowPool */
        FlowPool: {
            /** Pool Id */
            pool_id: number;
            /** Name */
            name: string;
            /** Is Home */
            is_home: boolean;
            /** Members */
            members: string[];
        };
        /** FlowSummary */
        FlowSummary: {
            /** Streak */
            streak: number;
            /** Total Assets Yuan */
            total_assets_yuan: string | null;
            /** Pool Totals */
            pool_totals: {
                [key: string]: components["schemas"]["Total"];
            };
            inst_summary: components["schemas"]["InstitutionSummary"];
        };
        /** Flows */
        Flows: {
            /** Pools */
            pools: components["schemas"]["FlowPool"][];
            /** Active Pool Id */
            active_pool_id: number;
            /** As Of */
            as_of: string | null;
            /** Updated At */
            updated_at: string | null;
            summary: components["schemas"]["FlowSummary"];
            /** Daily */
            daily: components["schemas"]["PoolDaily"][];
            /** Members */
            members: components["schemas"]["FlowMember"][];
            /** Ref Indices */
            ref_indices: {
                [key: string]: components["schemas"]["DailyClose"][];
            };
        };
        /** Gap */
        Gap: {
            /** Part */
            part: string;
            /** Dates */
            dates: string[];
            /** Reason */
            reason: string;
            /** Status */
            status: string;
        };
        /** Health */
        Health: {
            /** Instance Id */
            instance_id: string;
            /** Db Id */
            db_id: string;
            /** Schema Version */
            schema_version: number;
            /** Writable */
            writable: boolean;
        };
        /** IndexAnchors */
        IndexAnchors: {
            /** Low Date */
            low_date: string | null;
            /** Low Close */
            low_close: string | null;
            /** Low Return Pct */
            low_return_pct: string | null;
            /** High Date */
            high_date: string | null;
            /** High Close */
            high_close: string | null;
            /** High Return Pct */
            high_return_pct: string | null;
        };
        /** IndexBar */
        IndexBar: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Open */
            open: string;
            /** High */
            high: string;
            /** Low */
            low: string;
            /** Close */
            close: string;
            /** Previous Close */
            previous_close: string | null;
            /** Change */
            change: string | null;
            /** Change Pct */
            change_pct: string | null;
            /** Volume */
            volume: string | null;
            /** Volume Unit */
            volume_unit: string | null;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Averages */
            averages: {
                [key: string]: string | null;
            };
            /** Inputs */
            inputs: components["schemas"]["Evidence"][];
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /** Amount Averages */
            amount_averages: {
                [key: string]: string | null;
            };
            /** Volume Averages */
            volume_averages: {
                [key: string]: string | null;
            };
        };
        /** IndexChart */
        IndexChart: {
            /** Bars */
            bars: components["schemas"]["IndexBar"][];
            /** Missing */
            missing: string[];
            /** Suspended On */
            suspended_on: string | null;
            /** Latest Date */
            latest_date: string | null;
            /** Daily Closes */
            daily_closes: components["schemas"]["DailyClose"][] | null;
            /** Day Change Pct */
            day_change_pct: string | null;
        };
        /** Indicator */
        Indicator: {
            /** Value */
            value: string | null;
            /** Unit */
            unit: string;
            /** Reason */
            reason: string | null;
            /** Yoy */
            yoy: string | null;
            /** Yoy Unit */
            yoy_unit: string;
            /** Yoy Reason */
            yoy_reason: string | null;
        };
        /** Institution */
        Institution: {
            /**
             * Period
             * Format: date
             */
            period: string;
            /** Scope */
            scope: string;
            /** Values */
            values: {
                [key: string]: string;
            };
            /** Change Shares */
            change_shares: string | null;
            /** Change Ratio Pct */
            change_ratio_pct: string | null;
            /** Pct Delta */
            pct_delta: string | null;
            /** Period Label */
            period_label: string;
            /** Basis */
            basis: string | null;
        };
        /** InstitutionSummary */
        InstitutionSummary: {
            /** Avg Pct */
            avg_pct: string | null;
            /** Min Pct */
            min_pct: string | null;
            /** Max Pct */
            max_pct: string | null;
            /** Period Label */
            period_label: string | null;
            /** Inc Count */
            inc_count: number;
            /** Dec Count */
            dec_count: number;
            /** Loaded */
            loaded: number;
            /** Total */
            total: number;
        };
        /** Inventory */
        Inventory: {
            /** Items */
            items: components["schemas"]["Cache"][];
            /** Stocks */
            stocks: number;
            /** Etfs */
            etfs: number;
            /** Catalog Only */
            catalog_only: number;
            /** Pending */
            pending: number;
            /** Size Bytes */
            size_bytes: number;
            /**
             * Soft Limit Bytes
             * @default 150000000000
             */
            soft_limit_bytes?: number;
        };
        /** JobDetail */
        JobDetail: {
            /** Job Id */
            job_id: number;
            /** Kind */
            kind: string;
            /** Target */
            target: string;
            /** Target Name */
            target_name?: string | null;
            /** Scope */
            scope: string;
            /** Status */
            status: string;
            /** Reason */
            reason: string | null;
            /** Sent Requests */
            sent_requests: number;
            /** Cert Alias */
            cert_alias: string | null;
            /** Retry Of */
            retry_of: number | null;
            /** Retryable */
            retryable: boolean;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
        };
        /** Market */
        Market: {
            /**
             * As Of
             * @description 四指数中最新有效收盘日
             */
            as_of: string | null;
            /** Updated At */
            updated_at: string | null;
            /** Indices */
            indices: {
                [key: string]: components["schemas"]["IndexChart"];
            };
            /** Turnover */
            turnover: components["schemas"]["Turnover"][];
            /** Turnover Bars */
            turnover_bars: components["schemas"]["TurnoverBar"][];
            turnover_percentile: components["schemas"]["TurnoverPercentile"];
            anchors: components["schemas"]["Anchors"];
            national_team: components["schemas"]["NationalTeam"];
        };
        /** MarketEvent */
        MarketEvent: {
            /** Event Id */
            event_id: number;
            /**
             * Event Date
             * Format: date
             */
            event_date: string;
            /**
             * Tag
             * @enum {string}
             */
            tag: "政策/会议" | "汇金/官方" | "监管规则" | "市场观察" | "其他";
            /** Title */
            title: string;
            /** Url */
            url: string | null;
            /** Note */
            note: string | null;
            /** Starred */
            starred: boolean;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
            /** Trading Date */
            trading_date: string | null;
            /** Shifted */
            shifted: boolean;
        };
        /** Multiple */
        Multiple: {
            /** Value */
            value: string | null;
            /** Denominator */
            denominator: string | null;
            /** Reason */
            reason: string | null;
            /** Estimate */
            estimate?: string | null;
        };
        /** NationalTeam */
        NationalTeam: {
            /** Pool Id */
            pool_id: string;
            /** Pool Name */
            pool_name: string;
            /** As Of */
            as_of: string | null;
            /** Member Count */
            member_count: number;
            /** Valid Count */
            valid_count: number;
            /** Day Yuan */
            day_yuan: string | null;
            /** Totals */
            totals: {
                [key: string]: components["schemas"]["Total"];
            };
            /** Members */
            members: components["schemas"]["OverviewPoolMember"][];
            /** Other Yuan */
            other_yuan: string | null;
            /** Daily */
            daily: components["schemas"]["OverviewFlowPoint"][];
        };
        /** NewEvent */
        NewEvent: {
            /**
             * Event Date
             * Format: date
             */
            event_date: string;
            /**
             * Tag
             * @default 政策/会议
             * @enum {string}
             */
            tag?: "政策/会议" | "汇金/官方" | "监管规则" | "市场观察" | "其他";
            /** Title */
            title: string;
            /** Url */
            url?: string | null;
            /** Note */
            note?: string | null;
            /**
             * Starred
             * @default false
             */
            starred?: boolean;
        };
        /** NewPool */
        NewPool: {
            /** Name */
            name: string;
            /** Members */
            members?: string[];
        };
        /** Options */
        Options: {
            /**
             * Daily
             * @default false
             */
            daily?: boolean;
            /**
             * Finance
             * @default false
             */
            finance?: boolean;
            /**
             * Business
             * @default false
             */
            business?: boolean;
            /**
             * Peers
             * @default false
             */
            peers?: boolean;
        };
        /** OverviewFlowPoint */
        OverviewFlowPoint: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Amount Yuan */
            amount_yuan: string | null;
        };
        /** OverviewPoolMember */
        OverviewPoolMember: {
            /** Sid */
            sid: string;
            /** Name */
            name: string;
            /** Tracking Index */
            tracking_index: string;
            /** Flow Yuan */
            flow_yuan: string | null;
            /** Status */
            status: string;
        };
        /** PerfPoint */
        PerfPoint: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Return Pct */
            return_pct: string;
            /** Drawdown Pct */
            drawdown_pct: string;
        };
        /** Performance */
        Performance: {
            /** Fund Pct */
            fund_pct: string | null;
            /** Benchmark Pct */
            benchmark_pct: string | null;
            /** Difference Pct */
            difference_pct: string | null;
            /** Max Drawdown Pct */
            max_drawdown_pct: string | null;
            /** Reason */
            reason: string | null;
        };
        /** PerformanceRange */
        PerformanceRange: {
            /** Key */
            key: string;
            /** Start */
            start: string | null;
            /** End */
            end: string | null;
            performance: components["schemas"]["Performance"];
            /** Points */
            points: components["schemas"]["PerfPoint"][];
        };
        /** PoolDaily */
        PoolDaily: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Flow Yuan */
            flow_yuan: string | null;
            /** Valid Flow */
            valid_flow: number;
            /** Total Count */
            total_count: number;
            /** Complete Flow */
            complete_flow: boolean;
            /** Up Count */
            up_count: number;
            /** Down Count */
            down_count: number;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Market Yuan */
            market_yuan: string | null;
            /** Share Of Market Pct */
            share_of_market_pct: string | null;
            /** Amt Ratio 20 */
            amt_ratio_20: string | null;
            /** Share Ratio 20 */
            share_ratio_20: string | null;
        };
        /** PoolEdit */
        PoolEdit: {
            /** Name */
            name?: string | null;
            /** Members */
            members?: string[] | null;
        };
        /** PoolSelection */
        PoolSelection: {
            /** Pool Id */
            pool_id?: number | null;
        };
        /** Receipt */
        Receipt: {
            /** Job Id */
            job_id: number;
            /** Status */
            status: string;
            /** Completed */
            completed: number;
            /** Total */
            total: number;
            /** Estimated Requests */
            estimated_requests: number;
            /** Sent Requests */
            sent_requests: number;
            /** Reason */
            reason: string | null;
            /** Retryable */
            retryable: boolean;
            /** Target */
            target: string;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
        };
        /** Report */
        Report: {
            /**
             * As Of Date
             * Format: date
             */
            as_of_date: string;
            /** Published At */
            published_at: string | null;
            /** Fetched At */
            fetched_at: string;
            /** Version */
            version: number;
            /** Original Id */
            original_id: number;
            /** Source */
            source: string;
            /** Kind */
            kind: string;
            /** Item */
            item: string;
            /** Value */
            value: string | null;
            /** Unit */
            unit: string | null;
            /** Text Value */
            text_value: string | null;
            /** Disclosure Url */
            disclosure_url: string | null;
            /** Metric */
            metric: string;
        };
        /** RequestError */
        RequestError: {
            /** Detail */
            detail: string;
        };
        /** Security */
        Security: {
            /** Kind */
            kind: string;
            /** Sid */
            sid: string;
            /** Name */
            name: string;
            /** Pinyin */
            pinyin: string | null;
            /** Listed */
            listed: string | null;
            /** Close */
            close?: string | null;
            /** Traded On */
            traded_on?: string | null;
            /** Change Pct */
            change_pct?: string | null;
            /** Short Name */
            short_name?: string | null;
            /** Tracking Index */
            tracking_index?: string | null;
            /** Cached */
            cached?: boolean | null;
            /** Latest Assets Yuan */
            latest_assets_yuan?: string | null;
        };
        /** Selection */
        Selection: {
            /** Sid */
            sid?: string | null;
            /**
             * Finance
             * @default false
             */
            finance?: boolean;
            /**
             * History
             * @default false
             */
            history?: boolean;
        };
        /** Settings */
        Settings: {
            /**
             * Years
             * @enum {integer}
             */
            years: 3 | 5 | 10;
        };
        /** StockAnchorInput */
        StockAnchorInput: {
            /**
             * Slot
             * @enum {string}
             */
            slot: "low" | "high";
            /** Date */
            date?: string | null;
        };
        /** StockAnchors */
        StockAnchors: {
            /** Low Date */
            low_date?: string | null;
            /** Low Close */
            low_close?: string | null;
            /** Low Return Pct */
            low_return_pct?: string | null;
            /** High Date */
            high_date?: string | null;
            /** High Close */
            high_close?: string | null;
            /** High Return Pct */
            high_return_pct?: string | null;
        };
        /** StockDetail */
        StockDetail: {
            /** Cached */
            cached: boolean;
            security: components["schemas"]["Security"];
            chart: components["schemas"]["Chart"];
            /** Valuations */
            valuations: components["schemas"]["Valuation"][];
            metrics: components["schemas"]["StockMetrics"];
            anchors: components["schemas"]["StockAnchors"];
            /** Turnover Bars */
            turnover_bars: components["schemas"]["TurnoverPoint"][];
            /** Dividends */
            dividends: components["schemas"]["Dividend"][];
            dividend_summary: components["schemas"]["DividendSummary"];
            /** Trends */
            trends: components["schemas"]["Trend"][];
            supplements: components["schemas"]["Supplements"];
        };
        /** StockMetrics */
        StockMetrics: {
            /** Latest Date */
            latest_date?: string | null;
            /** Close */
            close?: string | null;
            /** Change */
            change?: string | null;
            /** Change Pct */
            change_pct?: string | null;
            /** High */
            high?: string | null;
            /** Low */
            low?: string | null;
            /** Amp Pct */
            amp_pct?: string | null;
            /** Market Cap */
            market_cap?: string | null;
            /** Float Market Cap */
            float_market_cap?: string | null;
            /** Float Ratio Pct */
            float_ratio_pct?: string | null;
            /** Total Shares */
            total_shares?: string | null;
            /** Tradable Shares */
            tradable_shares?: string | null;
            /** Capital Date */
            capital_date?: string | null;
            /** Capital Confirmation */
            capital_confirmation?: string | null;
            /** Capital Reason */
            capital_reason?: string | null;
            /** Amount Yuan */
            amount_yuan?: string | null;
            /** Volume Lots */
            volume_lots?: string | null;
            /** Amount Ma20 */
            amount_ma20?: string | null;
            /** Amount Ratio 20D */
            amount_ratio_20d?: string | null;
            /** Turnover Pct */
            turnover_pct?: string | null;
            /** Turnover Ma20 */
            turnover_ma20?: string | null;
            /** Turnover Ratio 20D */
            turnover_ratio_20d?: string | null;
            /** Turnover Sum 5D */
            turnover_sum_5d?: string | null;
            /** Return 5D Pct */
            return_5d_pct?: string | null;
            /** Return 20D Pct */
            return_20d_pct?: string | null;
            /** Return 60D Pct */
            return_60d_pct?: string | null;
            /**
             * Has Recent Ex Dividend
             * @default false
             */
            has_recent_ex_dividend?: boolean;
            /** Year High */
            year_high?: string | null;
            /** Year Low */
            year_low?: string | null;
            /** Year Position Pct */
            year_position_pct?: string | null;
        };
        /** Supplement */
        Supplement: {
            /**
             * As Of Date
             * Format: date
             */
            as_of_date: string;
            /** Published At */
            published_at: string | null;
            /** Fetched At */
            fetched_at: string;
            /** Version */
            version: number;
            /** Original Id */
            original_id: number;
            /** Source */
            source: string;
            /** Kind */
            kind: string;
            /** Item */
            item: string;
            /** Value */
            value: string | null;
            /** Unit */
            unit: string | null;
            /** Metric */
            metric: string;
            /** Report Date */
            report_date: string | null;
            /** Batch Id */
            batch_id: string | null;
        };
        /** Supplements */
        Supplements: {
            /** Business */
            business: {
                [key: string]: {
                    [key: string]: components["schemas"]["Supplement"][];
                };
            };
            /** Industry */
            industry: string | null;
            /** Members */
            members: string[];
            /** As Of */
            as_of: string | null;
            /** Peers */
            peers: {
                [key: string]: components["schemas"]["Supplement"][];
            };
            /** Peer Names */
            peer_names?: {
                [key: string]: string;
            };
        };
        /** Total */
        Total: {
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Valid Days */
            valid_days: number;
            /** Target Days */
            target_days: number;
        };
        /** Trend */
        Trend: {
            /**
             * Period
             * Format: date
             */
            period: string;
            /** Metrics */
            metrics: {
                [key: string]: components["schemas"]["Indicator"];
            };
            /** Inputs */
            inputs: {
                [key: string]: {
                    [key: string]: components["schemas"]["Evidence"];
                };
            };
            /** Links */
            links: string[];
            /** Is Latest */
            is_latest: boolean;
            /** Published At */
            published_at?: string | null;
        };
        /** Turnover */
        Turnover: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Amounts */
            amounts: {
                [key: string]: string | null;
            };
            /** Total Yuan */
            total_yuan: string | null;
            /** Inputs */
            inputs: {
                [key: string]: components["schemas"]["Evidence"];
            };
        };
        /** TurnoverBar */
        TurnoverBar: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Amount Yuan */
            amount_yuan: string | null;
            /** Amount Averages */
            amount_averages: {
                [key: string]: string | null;
            };
        };
        /** TurnoverPercentile */
        TurnoverPercentile: {
            /**
             * Effective Mode
             * @enum {string}
             */
            effective_mode: "1y" | "3y" | "anchor" | "custom";
            /** Start */
            start: string | null;
            /** End */
            end: string | null;
            /**
             * Sample Days
             * @default 0
             */
            sample_days?: number;
            /** As Of */
            as_of?: string | null;
            /** Today Yuan */
            today_yuan?: string | null;
            /** Percentile */
            percentile?: string | null;
            /** P80 Yuan */
            p80_yuan?: string | null;
            /** P20 Yuan */
            p20_yuan?: string | null;
            /** Avg Yuan */
            avg_yuan?: string | null;
            /** Max Yuan */
            max_yuan?: string | null;
            /** Max Date */
            max_date?: string | null;
            /** Min Yuan */
            min_yuan?: string | null;
            /** Min Date */
            min_date?: string | null;
            /** Ratio 20D */
            ratio_20d?: string | null;
        };
        /** TurnoverPoint */
        TurnoverPoint: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Turnover Pct */
            turnover_pct: string | null;
            /** Ma20 */
            ma20: string | null;
        };
        /** UpdateRecord */
        UpdateRecord: {
            /** Job Id */
            job_id: number;
            /** Status */
            status: string;
            /** Completed */
            completed: number;
            /** Total */
            total: number;
            /** Estimated Requests */
            estimated_requests: number;
            /** Sent Requests */
            sent_requests: number;
            /** Reason */
            reason: string | null;
            /** Retryable */
            retryable: boolean;
            /** Target */
            target: string;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
            /** Title */
            title: string;
            /** Targets */
            targets: string[];
            /** Target Names */
            target_names: {
                [key: string]: string;
            };
            /** Cert Aliases */
            cert_aliases: string[];
            /**
             * Matched Targets
             * @default []
             */
            matched_targets?: string[];
        };
        /** Valuation */
        Valuation: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Close */
            close: string | null;
            price_basis: components["schemas"]["Evidence"] | null;
            capital: components["schemas"]["Capital"];
            /** Market Cap */
            market_cap: string | null;
            /** Reason */
            reason: string | null;
            /** Period */
            period: string | null;
            pe_ttm: components["schemas"]["Multiple"];
            pb: components["schemas"]["Multiple"];
            ps: components["schemas"]["Multiple"];
            /** Inputs */
            inputs: {
                [key: string]: {
                    [key: string]: components["schemas"]["Evidence"];
                };
            };
            /** Float Market Cap */
            float_market_cap?: string | null;
            /** Float Ratio Pct */
            float_ratio_pct?: string | null;
            /** Turnover Pct */
            turnover_pct?: string | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    overview_api_overview_get: {
        parameters: {
            query?: {
                period?: "day" | "week" | "month";
                pct_mode?: "1y" | "3y" | "anchor" | "custom";
                pct_anchor_sid?: string | null;
                pct_start?: string | null;
                pct_end?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Market"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    save_anchors_api_overview_anchors_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnchorInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Anchors"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_overview_api_overview_update_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    flows_api_flows_get: {
        parameters: {
            query?: {
                pool_id?: number | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Flows"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_flows_api_flows_update_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PoolSelection"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    load_pool_reports_api_flows_reports_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PoolSelection"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    create_pool_api_flow_pools_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewPool"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FlowPool"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    delete_pool_api_flow_pools__pool_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pool_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FlowPool"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_pool_api_flow_pools__pool_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pool_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PoolEdit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FlowPool"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    set_home_pool_api_flow_pools__pool_id__home_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pool_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FlowPool"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    market_events_api_market_events_get: {
        parameters: {
            query?: {
                year?: number | null;
                tag?: ("政策/会议" | "汇金/官方" | "监管规则" | "市场观察" | "其他") | null;
                starred_only?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EventList"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    new_event_api_market_events_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewEvent"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketEvent"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    delete_event_api_market_events__event_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                event_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeletedEvent"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_event_api_market_events__event_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                event_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EventEdit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketEvent"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_catalog_api_catalog_update_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["CatalogSelection"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    search_api_securities_get: {
        parameters: {
            query?: {
                q?: string;
                kind?: ("stock" | "etf") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Security"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    favorites_api_favorites_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Security"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    favorite_api_favorites__sid__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Favorite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Security"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    recent_api_recent_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Security"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    visit_api_recent__sid__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Security"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    stock_api_stocks__sid__get: {
        parameters: {
            query?: {
                period?: "day" | "week" | "month";
                focus?: string | null;
                quarter?: boolean;
                annual?: boolean;
            };
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockDetail"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    save_stock_anchors_api_stocks__sid__anchors_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StockAnchorInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StockAnchors"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    fund_api_etfs__sid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EtfDetail"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    update_api_securities__sid__update_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["Options"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    load_reports_api_etfs__sid__reports_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    inventory_api_inventory_get: {
        parameters: {
            query?: {
                q?: string;
                kind?: ("stock" | "etf") | null;
                pending?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Inventory"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    balances_api_balances_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Balance"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    calibrate_api_balances_calibrate_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Calibration"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Balance"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    settings_api_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Settings"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    set_years_api_settings_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Settings"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Settings"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    preview_api_updates_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Selection"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Estimate"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    records_api_updates_get: {
        parameters: {
            query?: {
                q?: string;
                status?: ("active" | "attention" | "queued" | "running" | "cancelling" | "succeeded" | "no_change" | "partial" | "failed" | "quota_paused" | "not_published" | "incomplete" | "cancelled" | "unconfirmed") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UpdateRecord"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    execute_api_updates_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Confirm"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    delete_records_api_updates_delete_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeleteJobsInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteResult"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    record_api_updates__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    delete_record_api_updates__job_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteResult"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    details_api_updates__job_id__details_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobDetail"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    cancel_api_updates__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
    retry_api_updates__job_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Receipt"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RequestError"];
                };
            };
        };
    };
}
