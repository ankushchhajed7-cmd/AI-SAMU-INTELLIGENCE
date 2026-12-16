"""Settings: config/.env (KEY=VALUE) से पढ़ता है। कोई extra package नहीं चाहिए।

VPS पर folder ऐसे होते हैं:
  C:\\AISamu\\app      ← यह repo (update पर बदलता है)
  C:\\AISamu\\config   ← .env (update पर नहीं छूता)
  C:\\AISamu\\data     ← database, status.json, backups
  C:\\AISamu\\logs, C:\\AISamu\\reports
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
VERSION = (APP_DIR / "VERSION").read_text(encoding="utf-8").strip() if (APP_DIR / "VERSION").exists() else "dev"


def home_dir() -> Path:
    env = os.environ.get("AISAMU_HOME")
    if env:
        return Path(env)
    return APP_DIR.parent if APP_DIR.name.lower() == "app" else APP_DIR


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        values[key.strip().upper()] = val
    return values


def _bool(v: str) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on", "haan")


@dataclass
class Settings:
    home: Path
    db_backend: str = "sqlite"
    db_path: str = ""
    db_url: str = ""
    terminal_path: str = ""
    account_suffix: str = "8433"
    require_demo: bool = True
    symbol: str = "auto"
    symbol_candidates: list[str] = field(default_factory=lambda: ["XAUUSDc", "XAUUSDm", "XAUUSD", "GOLD"])
    timeframes: list[str] = field(default_factory=lambda: ["M1", "M5", "M15", "H1"])
    history_days_m1: int = 60
    history_days_other: int = 365
    tick_poll_sec: float = 1.0
    candle_poll_sec: int = 20
    validate_every_min: int = 15
    heartbeat_sec: int = 60
    tick_gap_alert_sec: int = 180
    spread_alert_points: int = 0
    server_utc_offset_min: str = "auto"
    tick_retention_days: int = 30
    backup_keep: int = 2
    pg_bin: str = ""
    # ---- v0.2.0: risk निगरानी (EA यही नियम लागू करता है; Python सिर्फ़ गिनता/दिखाता है) ----
    daily_loss_pct: float = 3.0
    max_dd_pct: float = 5.0
    start_balance: float = 0.0          # 0 = auto (EA की start balance, वरना पहली बार देखा balance)
    warn_at_pct_of_limit: float = 80.0
    magic_base: int = 26121600          # AI GOLD के अपने trades: magic_base … magic_base+99
    account_sec: int = 15
    snapshot_save_sec: int = 60
    snapshot_keep_days: int = 90
    # ---- v0.2.0: EA bridge (MT5 Common\Files\AISamu) ----
    ea_status_dir: str = "auto"
    ea_stale_sec: int = 120
    # ---- v0.2.0: फ़ोन के AI GOLD page के लिए Firebase ----
    push_enabled: bool = True
    fb_url: str = "https://forexdiagnosis-default-rtdb.asia-southeast1.firebasedatabase.app"
    fb_node: str = "personalfx/aigold"
    fb_auth: str = ""
    push_sec: int = 30

    @property
    def data_dir(self) -> Path:
        return self.home / "data"

    @property
    def log_dir(self) -> Path:
        return self.home / "logs"

    @property
    def report_dir(self) -> Path:
        return self.home / "reports"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.log_dir, self.report_dir, self.data_dir / "backups"):
            d.mkdir(parents=True, exist_ok=True)


VALID_TF = ("M1", "M5", "M15", "H1")


def load_settings(env_path: Path | None = None) -> Settings:
    home = home_dir()
    env_path = env_path or (home / "config" / ".env")
    v = parse_env_file(env_path)
    for key, val in os.environ.items():  # AIS_ वाले env vars ऊपर से override
        if key.startswith("AIS_"):
            v[key[4:]] = val

    s = Settings(home=home)
    s.db_backend = v.get("DB_BACKEND", s.db_backend).strip().lower()
    s.db_path = v.get("DB_PATH") or str(home / "data" / "aisamu.db")
    s.db_url = v.get("DB_URL", "")
    s.terminal_path = v.get("TERMINAL_PATH", "")
    s.account_suffix = v.get("ACCOUNT_SUFFIX", s.account_suffix).strip()
    s.require_demo = _bool(v.get("REQUIRE_DEMO", "true"))
    s.symbol = v.get("SYMBOL", "auto").strip() or "auto"
    tfs = [t.strip().upper() for t in v.get("TIMEFRAMES", ",".join(s.timeframes)).split(",") if t.strip()]
    bad = [t for t in tfs if t not in VALID_TF]
    if bad:
        raise ValueError(f"TIMEFRAMES में गलत value: {bad}. सही: {VALID_TF}")
    s.timeframes = tfs
    s.history_days_m1 = int(v.get("HISTORY_DAYS_M1", s.history_days_m1))
    s.history_days_other = int(v.get("HISTORY_DAYS_OTHER", s.history_days_other))
    s.tick_poll_sec = float(v.get("TICK_POLL_SEC", s.tick_poll_sec))
    s.candle_poll_sec = int(v.get("CANDLE_POLL_SEC", s.candle_poll_sec))
    s.validate_every_min = int(v.get("VALIDATE_EVERY_MIN", s.validate_every_min))
    s.heartbeat_sec = int(v.get("HEARTBEAT_SEC", s.heartbeat_sec))
    s.tick_gap_alert_sec = int(v.get("TICK_GAP_ALERT_SEC", s.tick_gap_alert_sec))
    s.spread_alert_points = int(v.get("SPREAD_ALERT_POINTS", s.spread_alert_points))
    s.server_utc_offset_min = v.get("SERVER_UTC_OFFSET_MIN", "auto").strip() or "auto"
    s.tick_retention_days = int(v.get("TICK_RETENTION_DAYS", s.tick_retention_days))
    s.backup_keep = int(v.get("BACKUP_KEEP", s.backup_keep))
    s.pg_bin = v.get("PG_BIN", "")
    s.daily_loss_pct = float(v.get("DAILY_LOSS_PCT", s.daily_loss_pct))
    s.max_dd_pct = float(v.get("MAX_DD_PCT", s.max_dd_pct))
    s.start_balance = float(v.get("START_BALANCE", s.start_balance) or 0)
    s.warn_at_pct_of_limit = float(v.get("WARN_AT_PCT_OF_LIMIT", s.warn_at_pct_of_limit))
    s.magic_base = int(v.get("MAGIC_BASE", s.magic_base))
    s.account_sec = int(v.get("ACCOUNT_SEC", s.account_sec))
    s.snapshot_save_sec = int(v.get("SNAPSHOT_SAVE_SEC", s.snapshot_save_sec))
    s.snapshot_keep_days = int(v.get("SNAPSHOT_KEEP_DAYS", s.snapshot_keep_days))
    s.ea_status_dir = v.get("EA_STATUS_DIR", "auto").strip() or "auto"
    s.ea_stale_sec = int(v.get("EA_STALE_SEC", s.ea_stale_sec))
    s.push_enabled = _bool(v.get("PUSH_ENABLED", "true"))
    s.fb_url = (v.get("FB_URL") or s.fb_url).strip().rstrip("/")
    s.fb_node = (v.get("FB_NODE") or s.fb_node).strip().strip("/")
    s.fb_auth = v.get("FB_AUTH", "").strip()
    s.push_sec = int(v.get("PUSH_SEC", s.push_sec))
    if not (0 < s.daily_loss_pct < 100 and 0 < s.max_dd_pct < 100):
        raise ValueError("DAILY_LOSS_PCT और MAX_DD_PCT 0 से 100 के बीच होने चाहिए")
    if s.db_backend not in ("sqlite", "postgres"):
        raise ValueError("DB_BACKEND सिर्फ़ sqlite या postgres हो सकता है")
    if s.db_backend == "postgres" and not s.db_url:
        raise ValueError("DB_BACKEND=postgres है लेकिन DB_URL खाली है")
    return s
