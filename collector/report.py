"""Data Health Report — `python -m collector.report`

reports\\health_YYYY-MM-DD.txt में लिखता है और screen पर भी दिखाता है। MT5 की ज़रूरत नहीं,
सिर्फ़ database पढ़ता है।
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from .config import VERSION, Settings, load_settings
from .db import Database
from .timeutil import utc_dt
from .validator import spread_stats, tick_continuity

IST = timezone(timedelta(hours=5, minutes=30))


def _fmt(n) -> str:
    return f"{int(n or 0):,}"


def latest_spec(db: Database) -> dict:
    rows = db.query(
        "SELECT symbol, account_last4, account_type, account_currency, digits, point, tick_value, "
        "contract_size, volume_min, volume_step, account_server FROM symbol_specs ORDER BY id DESC LIMIT 1"
    )
    if not rows:
        return {}
    k = ["symbol", "account_last4", "account_type", "account_currency", "digits", "point", "tick_value",
         "contract_size", "volume_min", "volume_step", "account_server"]
    return dict(zip(k, rows[0]))


def build_report(db: Database, settings: Settings, now: float | None = None) -> str:
    now = now or time.time()
    day_ago = now - 86400
    spec = latest_spec(db)
    sym = spec.get("symbol")
    L = []
    L.append("AI-SAMU-INTELLIGENCE · Data Health Report")
    L.append(f"बना: {datetime.fromtimestamp(now, IST):%d-%m-%Y %I:%M %p} IST · version {VERSION} · Phase 1 (read-only)")
    if not sym:
        L.append("अभी तक कोई symbol/specs save नहीं हुईं — collector चला ही नहीं या MT5 से नहीं जुड़ा।")
        return "\n".join(L)
    L.append(f"Account …{spec['account_last4']} ({spec['account_type']}, {spec['account_currency']}) · "
             f"Server {spec['account_server']} · Symbol {sym} · DB {settings.db_backend}")
    L.append(f"Specs: digits {spec['digits']} · point {spec['point']} · tick value {spec['tick_value']} · "
             f"contract {spec['contract_size']} · min lot {spec['volume_min']} · step {spec['volume_step']}")
    L.append("")
    L.append("— Candles —")
    for tf in settings.timeframes:
        total = db.scalar("SELECT COUNT(*) FROM candles WHERE symbol=%s AND timeframe=%s", (sym, tf))
        first = db.scalar("SELECT MIN(bar_time) FROM candles WHERE symbol=%s AND timeframe=%s", (sym, tf))
        last = db.last_bar_time(sym, tf)
        recent = db.scalar("SELECT COUNT(*) FROM candles WHERE symbol=%s AND timeframe=%s AND bar_time>=%s",
                           (sym, tf, int(day_ago)))
        span = f"{utc_dt(first):%d-%m-%Y} → {utc_dt(last):%d-%m-%Y %H:%M} UTC" if first else "—"
        L.append(f"{tf:>3}: कुल {_fmt(total)} · {span} · पिछले 24 घंटे {_fmt(recent)}")
    L.append(f"Duplicate candles: {db.duplicate_candles()}")
    L.append("")
    L.append("— Ticks (पिछले 24 घंटे) —")
    tcount = db.scalar("SELECT COUNT(*) FROM raw_ticks WHERE symbol=%s AND time_msc>=%s", (sym, int(day_ago * 1000)))
    gaps = tick_continuity(db, sym, day_ago, now, settings.tick_gap_alert_sec)
    gap_min = sum((b - a) for a, b in gaps) / 60000
    L.append(f"Ticks: {_fmt(tcount)} · market खुले में gaps (>{settings.tick_gap_alert_sec}s): {len(gaps)} "
             f"({gap_min:.1f} मिनट) · duplicate ticks: {db.duplicate_ticks(sym, int(day_ago * 1000))}")
    for a, b in gaps[:5]:
        L.append(f"   gap {utc_dt(a / 1000):%d-%m %H:%M:%S} → {utc_dt(b / 1000):%H:%M:%S} UTC")
    sp = spread_stats(db, sym, day_ago, now)
    if sp.get("count"):
        L.append(f"Spread (points): median {sp['median']} · avg {sp['avg']} · p95 {sp['p95']} · max {sp['max']} · min {sp['min']}")
    L.append("")
    L.append("— Candle gaps (पिछले 7 दिन) —")
    for tf in settings.timeframes:
        rows = db.query("SELECT kind, COUNT(*) FROM data_gaps WHERE symbol=%s AND timeframe=%s AND gap_start>=%s GROUP BY kind",
                        (sym, tf, int(now - 7 * 86400)))
        d = {k: c for k, c in rows}
        L.append(f"{tf:>3}: weekend {d.get('weekend', 0)} · daily_break {d.get('daily_break', 0)} · "
                 f"recovered {d.get('recovered', 0)} · no_broker_data {d.get('no_broker_data', 0)} · "
                 f"MISSING {d.get('missing', 0)}")
    L.append("")
    L.append("— Health (पिछले 24 घंटे) —")
    since = datetime.fromtimestamp(day_ago, timezone.utc)
    rows = db.query("SELECT status, COUNT(*) FROM collector_health WHERE ts>=%s GROUP BY status", (since,))
    d = {k: c for k, c in rows}
    rec = db.scalar("SELECT COUNT(*) FROM collector_health WHERE component='recovery' AND ts>=%s", (since,))
    L.append(f"OK {d.get('OK', 0)} · WARN {d.get('WARN', 0)} · ERROR {d.get('ERROR', 0)} · recovery {rec or 0}")
    rows = db.query("SELECT ts, status, component, message FROM collector_health WHERE status IN ('WARN','ERROR') "
                    "AND ts>=%s ORDER BY ts DESC LIMIT 5", (since,))
    for ts, st, comp, msg in rows:
        L.append(f"   {str(ts)[:19]} {st} {comp}: {msg[:120]}")
    return "\n".join(L)


def main() -> None:
    s = load_settings()
    s.ensure_dirs()
    db = Database(s)
    db.connect()
    db.init_schema()
    text = build_report(db, s)
    path = s.report_dir / f"health_{datetime.now(IST):%Y-%m-%d}.txt"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nReport save हुई: {path}")
    db.close()


if __name__ == "__main__":
    main()
