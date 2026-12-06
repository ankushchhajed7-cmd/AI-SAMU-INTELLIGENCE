-- AI-SAMU-INTELLIGENCE · Phase 1 schema (PostgreSQL)
-- सारे समय UTC में। *_msc = UTC epoch milliseconds, bar_time = UTC epoch seconds.
-- यह file दोबारा चलाना सुरक्षित है (IF NOT EXISTS)।

CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1. raw_ticks
CREATE TABLE IF NOT EXISTS raw_ticks (
    id             BIGSERIAL PRIMARY KEY,
    symbol         TEXT NOT NULL,
    time_msc       BIGINT NOT NULL,
    ts             TIMESTAMPTZ NOT NULL,
    bid            DOUBLE PRECISION NOT NULL CHECK (bid > 0),
    ask            DOUBLE PRECISION NOT NULL CHECK (ask > 0),
    last           DOUBLE PRECISION,
    volume         DOUBLE PRECISION,
    volume_real    DOUBLE PRECISION,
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
    ts           TIMESTAMPTZ NOT NULL,
    open         DOUBLE PRECISION NOT NULL,
    high         DOUBLE PRECISION NOT NULL,
    low          DOUBLE PRECISION NOT NULL,
    close        DOUBLE PRECISION NOT NULL,
    tick_volume  BIGINT,
    spread       INTEGER,
    real_volume  BIGINT,
    inserted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, timeframe, bar_time),
    CHECK (high >= low AND high >= open AND high >= close AND low <= open AND low <= close)
);

-- 3. symbol_specs (नई row तभी जब specs बदलें)
CREATE TABLE IF NOT EXISTS symbol_specs (
    id                 BIGSERIAL PRIMARY KEY,
    symbol             TEXT NOT NULL,
    captured_at        TIMESTAMPTZ NOT NULL,
    spec_hash          TEXT NOT NULL,
    digits             INTEGER,
    point              DOUBLE PRECISION,
    tick_size          DOUBLE PRECISION,
    tick_value         DOUBLE PRECISION,
    tick_value_profit  DOUBLE PRECISION,
    tick_value_loss    DOUBLE PRECISION,
    contract_size      DOUBLE PRECISION,
    volume_min         DOUBLE PRECISION,
    volume_max         DOUBLE PRECISION,
    volume_step        DOUBLE PRECISION,
    stops_level        INTEGER,
    freeze_level       INTEGER,
    spread_float       BOOLEAN,
    trade_mode         INTEGER,
    calc_mode          INTEGER,
    swap_long          DOUBLE PRECISION,
    swap_short         DOUBLE PRECISION,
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
    trend         JSONB,
    momentum      JSONB,
    volatility    JSONB,
    liquidity     JSONB,
    structure     JSONB,
    regime        TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, timeframe, bar_time)
);

-- 5. ai_signals (Phase 3)
CREATE TABLE IF NOT EXISTS ai_signals (
    signal_id            TEXT PRIMARY KEY,
    symbol               TEXT NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL,
    direction            TEXT NOT NULL CHECK (direction IN ('BUY','SELL','NO_TRADE')),
    entry                DOUBLE PRECISION,
    entry_low            DOUBLE PRECISION,
    entry_high           DOUBLE PRECISION,
    stop_loss            DOUBLE PRECISION,
    take_profit          DOUBLE PRECISION,
    risk_reward          DOUBLE PRECISION,
    confidence           DOUBLE PRECISION,
    strategy             TEXT,
    regime               TEXT,
    reasons              JSONB,
    expiry               TIMESTAMPTZ,
    invalidation_reason  TEXT,
    status               TEXT
);

-- 6. trades (Phase 4)
CREATE TABLE IF NOT EXISTS trades (
    id                 BIGSERIAL PRIMARY KEY,
    signal_id          TEXT,
    order_id           BIGINT,
    position_id        BIGINT,
    symbol             TEXT,
    direction          TEXT,
    lot_size           DOUBLE PRECISION,
    entry_price        DOUBLE PRECISION,
    exit_price         DOUBLE PRECISION,
    stop_loss          DOUBLE PRECISION,
    take_profit        DOUBLE PRECISION,
    opened_at          TIMESTAMPTZ,
    closed_at          TIMESTAMPTZ,
    profit             DOUBLE PRECISION,
    commission         DOUBLE PRECISION,
    swap               DOUBLE PRECISION,
    execution_details  JSONB
);

-- 7. risk_logs (Phase 4)
CREATE TABLE IF NOT EXISTS risk_logs (
    id              BIGSERIAL PRIMARY KEY,
    ts              TIMESTAMPTZ NOT NULL,
    equity          DOUBLE PRECISION,
    balance         DOUBLE PRECISION,
    daily_loss_pct  DOUBLE PRECISION,
    weekly_loss_pct DOUBLE PRECISION,
    drawdown_pct    DOUBLE PRECISION,
    risk_status     TEXT,
    message         TEXT
);

-- 8. news_events (Phase 2)
CREATE TABLE IF NOT EXISTS news_events (
    id              BIGSERIAL PRIMARY KEY,
    event           TEXT NOT NULL,
    currency        TEXT,
    impact          TEXT,
    scheduled_time  TIMESTAMPTZ NOT NULL,
    actual          TEXT,
    forecast        TEXT,
    previous        TEXT,
    source          TEXT,
    UNIQUE (event, currency, scheduled_time)
);

-- 9. collector_health
CREATE TABLE IF NOT EXISTS collector_health (
    id         BIGSERIAL PRIMARY KEY,
    ts         TIMESTAMPTZ NOT NULL,
    component  TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('OK','WARN','ERROR','EVENT')),
    message    TEXT
);
CREATE INDEX IF NOT EXISTS ix_health_ts ON collector_health (ts);

-- 10. model_versions (Phase 7)
CREATE TABLE IF NOT EXISTS model_versions (
    model_version      TEXT PRIMARY KEY,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    train_from         TIMESTAMPTZ,
    train_to           TIMESTAMPTZ,
    parameters         JSONB,
    validation_results JSONB,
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
    detected_at   TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, timeframe, gap_start)
);

INSERT INTO schema_version (version) VALUES (1) ON CONFLICT DO NOTHING;
