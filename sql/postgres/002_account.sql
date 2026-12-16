-- AI-SAMU-INTELLIGENCE · v0.2.0 schema जोड़ (PostgreSQL) — account निगरानी + risk
-- दोबारा चलाना सुरक्षित है (IF NOT EXISTS)। पुरानी tables को नहीं छूता।

CREATE TABLE IF NOT EXISTS account_snapshots (
    id              BIGSERIAL PRIMARY KEY,
    ts              TIMESTAMPTZ NOT NULL,
    account_last4   TEXT NOT NULL,
    balance         DOUBLE PRECISION NOT NULL,
    equity          DOUBLE PRECISION NOT NULL,
    margin          DOUBLE PRECISION,
    free_margin     DOUBLE PRECISION,
    margin_level    DOUBLE PRECISION,
    floating_pl     DOUBLE PRECISION,
    positions_all   INTEGER,
    positions_own   INTEGER,
    lots_own        DOUBLE PRECISION,
    day_start_equity DOUBLE PRECISION,
    start_balance   DOUBLE PRECISION,
    daily_loss_pct  DOUBLE PRECISION,
    drawdown_pct    DOUBLE PRECISION,
    risk_state      TEXT,
    source          TEXT
);
CREATE INDEX IF NOT EXISTS ix_acct_snap_ts ON account_snapshots (ts);

CREATE TABLE IF NOT EXISTS account_days (
    account_last4    TEXT NOT NULL,
    server_day       TEXT NOT NULL,
    start_equity     DOUBLE PRECISION NOT NULL,
    start_balance    DOUBLE PRECISION NOT NULL,
    first_seen_utc   TIMESTAMPTZ NOT NULL,
    partial          INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account_last4, server_day)
);

CREATE TABLE IF NOT EXISTS system_settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TIMESTAMPTZ NOT NULL
);

INSERT INTO schema_version (version) VALUES (2) ON CONFLICT DO NOTHING;
