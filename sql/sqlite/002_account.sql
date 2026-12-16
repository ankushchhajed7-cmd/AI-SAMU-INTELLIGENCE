-- AI-SAMU-INTELLIGENCE · v0.2.0 schema जोड़ (SQLite) — account निगरानी + risk
-- दोबारा चलाना सुरक्षित है (IF NOT EXISTS)। पुरानी tables को नहीं छूता।

-- account_snapshots: हर मिनट balance / equity / positions (master prompt की account_snapshots)
CREATE TABLE IF NOT EXISTS account_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT NOT NULL,
    account_last4   TEXT NOT NULL,
    balance         REAL NOT NULL,
    equity          REAL NOT NULL,
    margin          REAL,
    free_margin     REAL,
    margin_level    REAL,
    floating_pl     REAL,
    positions_all   INTEGER,
    positions_own   INTEGER,
    lots_own        REAL,
    day_start_equity REAL,
    start_balance   REAL,
    daily_loss_pct  REAL,
    drawdown_pct    REAL,
    risk_state      TEXT,
    source          TEXT            -- 'ea' = EA की गिनती, 'python' = EA बंद था, Python ने गिना
);
CREATE INDEX IF NOT EXISTS ix_acct_snap_ts ON account_snapshots (ts);

-- account_days: broker server के हर दिन की शुरुआती equity (daily loss इसी से)
CREATE TABLE IF NOT EXISTS account_days (
    account_last4    TEXT NOT NULL,
    server_day       TEXT NOT NULL,          -- YYYY-MM-DD (broker server का दिन)
    start_equity     REAL NOT NULL,
    start_balance    REAL NOT NULL,
    first_seen_utc   TEXT NOT NULL,
    partial          INTEGER NOT NULL DEFAULT 0,   -- 1 = दिन के बीच में पहली बार देखा (शुरुआती equity अंदाज़ा)
    PRIMARY KEY (account_last4, server_day)
);

-- system_settings: छोटी key/value बातें (जैसे start balance)
CREATE TABLE IF NOT EXISTS system_settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TEXT NOT NULL
);

INSERT OR IGNORE INTO schema_version (version) VALUES (2);
