"""新库的完整建表语句。价格和金额用十进制文本，空缺用 NULL。"""

SCHEMA_VERSION = 3

_EVIDENCE = """
    as_of_date TEXT NOT NULL,
    source TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    original_id INTEGER NOT NULL REFERENCES original_object
"""

_PRICES = """
    open TEXT, high TEXT, low TEXT, close TEXT
"""

SCHEMA_V2 = (
    """
    CREATE TABLE store_meta (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        db_id TEXT NOT NULL,
        schema_version INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        config_digest TEXT
    ) STRICT
    """,
    """
    CREATE TABLE original_object (
        original_id INTEGER PRIMARY KEY,
        sha256 TEXT NOT NULL UNIQUE,
        body_zlib BLOB NOT NULL,
        source TEXT NOT NULL,
        params_json TEXT NOT NULL,
        fetched_at TEXT NOT NULL,
        other_fetches TEXT NOT NULL DEFAULT '[]'
    ) STRICT
    """,
    """
    CREATE TABLE jobs (
        job_id INTEGER PRIMARY KEY,
        parent_id INTEGER REFERENCES jobs,
        retry_of INTEGER UNIQUE REFERENCES jobs,
        kind TEXT NOT NULL,
        target TEXT NOT NULL,
        scope TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
            'queued', 'running', 'succeeded', 'no_change', 'failed', 'not_published',
            'incomplete', 'partial', 'quota_paused', 'unconfirmed'
        )),
        completed INTEGER NOT NULL DEFAULT 0 CHECK (completed >= 0),
        total INTEGER NOT NULL CHECK (total >= completed),
        reason TEXT,
        estimated_requests INTEGER NOT NULL CHECK (estimated_requests >= 0),
        sent_requests INTEGER NOT NULL DEFAULT 0 CHECK (sent_requests >= 0),
        cert_alias TEXT,
        reserved_cert TEXT, reserved_date TEXT,
        retryable INTEGER NOT NULL DEFAULT 0 CHECK (retryable IN (0, 1)),
        bypass_failure_cache INTEGER GENERATED ALWAYS AS (retry_of IS NOT NULL) VIRTUAL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (reserved_cert, reserved_date) REFERENCES quota_usage,
        CHECK (status <> 'failed' OR (reason IS NOT NULL AND length(trim(reason)) > 0))
    ) STRICT
    """,
    "CREATE INDEX jobs_parent_id ON jobs(parent_id)",
    "CREATE INDEX jobs_created_at ON jobs(created_at)",
    """
    CREATE TABLE quota_usage (
        cert_alias TEXT NOT NULL,
        beijing_date TEXT NOT NULL,
        daily_limit INTEGER NOT NULL CHECK (daily_limit >= 0),
        used INTEGER NOT NULL DEFAULT 0 CHECK (used >= 0),
        reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
        adjustment INTEGER NOT NULL DEFAULT 0 CHECK (used + adjustment >= 0),
        valid_from TEXT, valid_until TEXT,
        PRIMARY KEY (cert_alias, beijing_date)
    ) STRICT
    """,
    """
    CREATE TABLE user_prefs (
        name TEXT PRIMARY KEY,
        value_json TEXT NOT NULL CHECK (json_valid(value_json)),
        CHECK (name <> 'history_years' OR value_json IN ('3', '5', '10'))
    ) STRICT
    """,
    """
    CREATE TABLE stock_catalog (
        market TEXT NOT NULL, code TEXT NOT NULL,
        name TEXT NOT NULL, pinyin TEXT, listing_status TEXT, listed_on TEXT,
        source TEXT NOT NULL, batch_id TEXT NOT NULL, updated_at TEXT NOT NULL,
        original_id INTEGER NOT NULL REFERENCES original_object,
        PRIMARY KEY (market, code)
    ) STRICT
    """,
    """
    CREATE TABLE etf_catalog (
        market TEXT NOT NULL, code TEXT NOT NULL,
        name TEXT NOT NULL, short_name TEXT, extended_name TEXT, pinyin TEXT,
        manager TEXT, tracking_index TEXT, listed_on TEXT,
        source TEXT NOT NULL, batch_id TEXT NOT NULL, updated_at TEXT NOT NULL,
        original_id INTEGER NOT NULL REFERENCES original_object,
        PRIMARY KEY (market, code)
    ) STRICT
    """,
    f"""
    CREATE TABLE stock_daily_price (
        market TEXT NOT NULL, code TEXT NOT NULL,
        {_PRICES}, previous_close TEXT, volume_lots TEXT, amount_yuan TEXT,
        sf INTEGER CHECK (sf IN (0, 1)),
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    # 股本的 as_of_date 对应生效日 bdrq，published_at 对应披露日 plrq。
    f"""
    CREATE TABLE stock_capital (
        market TEXT NOT NULL, code TEXT NOT NULL,
        total_shares TEXT, tradable_a_shares TEXT, restricted_shares TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    # kind 标识报表或事件类型，item 标识指标或具体事件。财报只留正式披露链接。
    f"""
    CREATE TABLE stock_finance_fact (
        market TEXT NOT NULL, code TEXT NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL,
        value TEXT, unit TEXT, text_value TEXT, disclosure_url TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, kind, item, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    f"""
    CREATE TABLE stock_supplement (
        market TEXT NOT NULL, code TEXT NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL,
        metric TEXT NOT NULL, value TEXT, unit TEXT, batch_id TEXT, report_date TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, kind, item, metric, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    # 同一天的场内行情、份额、净值和事件独立披露、独立更正。
    f"""
    CREATE TABLE etf_daily_fact (
        market TEXT NOT NULL, code TEXT NOT NULL, kind TEXT NOT NULL,
        {_PRICES}, reference_price TEXT, volume_shares TEXT, amount_yuan TEXT,
        total_shares TEXT, unit_nav TEXT, cumulative_nav TEXT, assets_yuan TEXT,
        conversion_ratio TEXT, dividend_per_share TEXT, currency TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, kind, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    f"""
    CREATE TABLE etf_report_fact (
        market TEXT NOT NULL, code TEXT NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL,
        metric TEXT NOT NULL, value TEXT, unit TEXT, text_value TEXT, disclosure_url TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, kind, item, metric, source, version)
    ) STRICT, WITHOUT ROWID
    """,
    f"""
    CREATE TABLE index_daily_price (
        market TEXT NOT NULL, code TEXT NOT NULL,
        {_PRICES}, volume TEXT, volume_unit TEXT, amount_yuan TEXT,
        {_EVIDENCE},
        PRIMARY KEY (market, code, as_of_date, source, version),
        CHECK (volume IS NULL OR volume_unit IN ('股', '手') AND volume_unit IS NOT NULL)
    ) STRICT, WITHOUT ROWID
    """,
    f"""
    CREATE TABLE market_turnover (
        market TEXT NOT NULL, amount_yuan TEXT NOT NULL,
        {_EVIDENCE},
        PRIMARY KEY (market, as_of_date, source, version)
    ) STRICT, WITHOUT ROWID
    """,
)

FLOW_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS flow_pools (
        pool_id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
        is_home INTEGER NOT NULL DEFAULT 0 CHECK (is_home IN (0, 1)),
        sort_order INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    ) STRICT
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS flow_pools_single_home ON flow_pools(is_home) WHERE is_home = 1",
    """
    CREATE TABLE IF NOT EXISTS flow_pool_members (
        pool_id INTEGER NOT NULL REFERENCES flow_pools(pool_id) ON DELETE CASCADE,
        market TEXT NOT NULL CHECK (market IN ('SH', 'SZ')),
        code TEXT NOT NULL CHECK (length(code) = 6),
        added_at TEXT NOT NULL,
        PRIMARY KEY (pool_id, market, code)
    ) STRICT, WITHOUT ROWID
    """,
    "CREATE INDEX IF NOT EXISTS flow_pool_members_security ON flow_pool_members(market, code)",
    """
    CREATE TABLE IF NOT EXISTS market_events (
        event_id INTEGER PRIMARY KEY,
        event_date TEXT NOT NULL CHECK (length(event_date) = 10),
        tag TEXT NOT NULL DEFAULT '政策/会议' CHECK (tag IN (
            '政策/会议', '汇金/官方', '监管规则', '市场观察', '其他'
        )),
        title TEXT NOT NULL CHECK (length(trim(title)) > 0),
        url TEXT CHECK (url IS NULL OR url LIKE 'http://%' OR url LIKE 'https://%'),
        note TEXT,
        starred INTEGER NOT NULL DEFAULT 0 CHECK (starred IN (0, 1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    ) STRICT
    """,
    "CREATE INDEX IF NOT EXISTS market_events_date ON market_events(event_date DESC, event_id DESC)",
)

SCHEMA = SCHEMA_V2 + FLOW_SCHEMA
