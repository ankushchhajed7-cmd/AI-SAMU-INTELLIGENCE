-- AI-SAMU-INTELLIGENCE · Phase 1 schema (SQLite — PostgreSQL वाली schema से बनी)
-- सारे समय UTC में। *_msc = UTC epoch milliseconds, bar_time = UTC epoch seconds.
-- यह file दोबारा चलाना सुरक्षित है (IF NOT EXISTS)।

CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 1. raw_ticks
CREATE TABLE IF NOT EXISTS raw_ticks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol         TEXT NOT NULL,
    time_msc       BIGINT NOT NULL,
    ts             TEXT NOT NULL,
    bid            REAL NOT NULL CHECK (bid > 0),
    ask            REAL NOT NULL CHECK (ask > 0),
    last           REAL,
    volume         REAL,
    volume_real    REAL,
    flags          INTEGER,
    spread_points  INTEGER,
    CHECK (ask >= bid)
);
CREATE INDEX IF NOT EXISTS ix_raw_ticks_sym_time ON raw_ticks (symbol, time_msc);

-- 2. candles
CREATE TABLE IF NOT EXISTS candles (
    symbol       TEXT NOT NULL,
    timeframe    TEXT NOT NULL CHECK (timeframe IN ('M1','M5','M15','H1')),
    bar_time     BIGINT NOT NULL,
    ts           TEXT NOT NULL,
    open         REAL NOT NULL,
    high         REAL NOT NULL,
    low          REAL NOT NULL,
    close        REAL NOT NULL,
    tick_volume  BIGINT,
    spread       INTEGER,
    real_volume  BIGINT,
    inserted_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (symbol, timeframe, bar_time),
    CHECK (high >= low AND high >= open AND high >= close AND low <= open AND low <= close)
);

-- 3. symbol_specs (नई row तभी जब specs बदलें)
CREATE TABLE IF NOT EXISTS symbol_specs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol             TEXT NOT NULL,
    captured_at        TEXT NOT NULL,
    spec_hash          TEXT NOT NULL,
    digits             INTEGER,
    point              REAL,
    tick_size          REAL,
    tick_value         REAL,
    tick_value_profit  REAL,
    tick_value_loss    REAL,
    contract_size      REAL,
    volume_min         REAL,
    volume_max         REAL,
    volume_step        REAL,
    stops_level        INTEGER,
    freeze_level       INTEGER,
    spread_float       INTEGER,
    trade_mode         INTEGER,
    calc_mode          INTEGER,
    swap_long          REAL,
    swap_short         REAL,
    currency_base      TEXT,
    currency_profit    TEXT,
    currency_margin    TEXT,
    account_currency   TEXT,
    account_last4      TEXT,
    account_type       TEXT,
    account_server     TEXT,
    account_leverage   INTEGER,
    margin_mode        INTEGER,
    UNIQUE (symbol, spec_hash)
);

-- 4. market_features (Phase 2 भरेगा)
CREATE TABLE IF NOT EXISTS market_features (
    symbol        TEXT NOT NULL,
    timeframe     TEXT NOT NULL,
    bar_time      BIGINT NOT NULL,
    trend         TEXT,
    momentum      TEXT,
    volatility    TEXT,
    liquidity     TEXT,
    structure     TEXT,
    regime        TEXT,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (symbol, timeframe, bar_time)
);

-- 5. ai_signals (Phase 3)
CREATE TABLE IF NOT EXISTS ai_signals (
    signal_id            TEXT PRIMARY KEY,
    symbol               TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    direction            TEXT NOT NULL CHECK (direction IN ('BUY','SELL','NO_TRADE')),
    entry                REAL,
    entry_low            REAL,
    entry_high           REAL,
    stop_loss            REAL,
    take_profit          REAL,
    risk_reward          REAL,
    confidence           REAL,
    strategy             TEXT,
    regime               TEXT,
    reasons              TEXT,
    expiry               TEXT,
    invalidation_reason  TEXT,
    status               TEXT
);

-- 6. trades (Phase 4)
CREATE TABLE IF NOT EXISTS trades (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id          TEXT,
    order_id           BIGINT,
    position_id        BIGINT,
    symbol             TEXT,
    direction          TEXT,
    lot_size           REAL,
    entry_price        REAL,
    exit_price         REAL,
    stop_loss          REAL,
    take_profit        REAL,
    opened_at          TEXT,
    closed_at          TEXT,
    profit             REAL,
    commission         REAL,
    swap               REAL,
    execution_details  TEXT
);

-- 7. risk_logs (Phase 4)
CREATE TABLE IF NOT EXISTS risk_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT NOT NULL,
    equity          REAL,
    balance         REAL,
    daily_loss_pct  REAL,
    weekly_loss_pct REAL,
    drawdown_pct    REAL,
    risk_status     TEXT,
    message         TEXT
);

-- 8. news_events (Phase 2)
CREATE TABLE IF NOT EXISTS news_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    event           TEXT NOT NULL,
    currency        TEXT,
    impact          TEXT,
    scheduled_time  TEXT NOT NULL,
    actual          TEXT,
    forecast        TEXT,
    previous        TEXT,
    source          TEXT,
    UNIQUE (event, currency, scheduled_time)
);

-- 9. collector_health
CREATE TABLE IF NOT EXISTS collector_health (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    component  TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('OK','WARN','ERROR','EVENT')),
    message    TEXT
);
CREATE INDEX IF NOT EXISTS ix_health_ts ON collector_health (ts);

-- 10. model_versions (Phase 7)
CREATE TABLE IF NOT EXISTS model_versions (
    model_version      TEXT PRIMARY KEY,
    created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    train_from         TEXT,
    train_to           TEXT,
    parameters         TEXT,
    validation_results TEXT,
    deployment_status  TEXT NOT NULL DEFAULT 'draft'
);

-- extra: data_gaps (missing candles का हिसाब)
CREATE TABLE IF NOT EXISTS data_gaps (
    symbol        TEXT NOT NULL,
    timeframe     TEXT NOT NULL,
    gap_start     BIGINT NOT NULL,
    gap_end       BIGINT NOT NULL,
    missing_bars  INTEGER NOT NULL,
    kind          TEXT NOT NULL,
    detected_at   TEXT NOT NULL,
    PRIMARY KEY (symbol, timeframe, gap_start)
);

INSERT OR IGNORE INTO schema_version (version) VALUES (1);
