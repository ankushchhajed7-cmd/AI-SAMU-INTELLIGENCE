"""Phase 1 Acceptance Test — `python -m collector.acceptance`

सारे checks ✅ हों तभी Phase 1 pass माना जाएगा और Phase 2 शुरू होगा।
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone

from .config import APP_DIR, load_settings
from .db import Database
from .report import latest_spec
from .validator import tick_continuity

MIN_BARS = {"M1": 20000, "M5": 5000, "M15": 2000, "H1": 1000}
NEEDED_TRADING_DAYS = 5
MAX_TICK_GAP_MIN_TOTAL = 30


def code_has_no_orders() -> tuple[bool, str]:
    hits = []
    for f in (APP_DIR / "collector").glob("*.py"):
        if f.name in ("readonly_guard.py", "acceptance.py"):
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\border_(send|check)\s*\(", line):
                hits.append(f"{f.name}:{i}")
    return (not hits), ("कोई order call नहीं" if not hits else "मिला: " + ", ".join(hits))


def run() -> int:
    s = load_settings()
    db = Database(s)
    db.connect()
    db.init_schema()
    now = time.time()
    checks: list[tuple[str, bool, str]] = []

    spec = latest_spec(db)
    sym = spec.get("symbol")
    ok = bool(spec) and spec.get("account_type") == "demo" and str(spec.get("account_last4", "")).endswith(s.account_suffix[-4:])
    checks.append(("1. Account demo और …%s" % s.account_suffix, ok,
                   f"…{spec.get('account_last4')} {spec.get('account_type')}" if spec else "specs नहीं मिलीं"))
    checks.append(("2. Symbol और broker specs save", bool(sym), f"{sym}, tick value {spec.get('tick_value')}" if sym else "—"))

    detail, ok = [], bool(sym)
    for tf in s.timeframes:
        n = int(db.scalar("SELECT COUNT(*) FROM candles WHERE symbol=%s AND timeframe=%s", (sym, tf)) or 0) if sym else 0
        detail.append(f"{tf} {n:,}")
        ok = ok and n >= MIN_BARS.get(tf, 0)
    checks.append(("3. History candles काफ़ी हैं", ok, " · ".join(detail)))

    dc = db.duplicate_candles()
    dt = db.duplicate_ticks(sym, int((now - 7 * 86400) * 1000)) if sym else 0
    checks.append(("4. Duplicate = 0", dc == 0 and dt == 0, f"candles {dc}, ticks {dt}"))

    first_tick = db.scalar("SELECT MIN(time_msc) FROM raw_ticks WHERE symbol=%s", (sym,)) if sym else None
    days = 0
    if first_tick:
        d =datetime.fromtimestamp(first_tick / 1000, timezone.utc).date()
        end = datetime.fromtimestamp(now, timezone.utc).date()
        while d <= end:
            start = datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()
            c = db.scalar("SELECT COUNT(*) FROM raw_ticks WHERE symbol=%s AND time_msc>=%s AND time_msc<%s",
                          (sym, int(start * 1000), int((start + 86400) * 1000)))
            if (c or 0) > 5000:
                days += 1
            d += timedelta(days=1)
    gap_min = 0.0
    if first_tick:
        gaps = tick_continuity(db, sym, first_tick / 1000, now, s.tick_gap_alert_sec)
        gap_min = sum(b - a for a, b in gaps) / 60000
    checks.append((f"5. {NEEDED_TRADING_DAYS} trading दिन लगातार ticks", days >= NEEDED_TRADING_DAYS and gap_min <= MAX_TICK_GAP_MIN_TOTAL,
                   f"{days} दिन, बिना वजह gaps {gap_min:.1f} मिनट (सीमा {MAX_TICK_GAP_MIN_TOTAL})"))

    miss = int(db.scalar("SELECT COUNT(*) FROM data_gaps WHERE symbol=%s AND kind='missing' AND gap_start>=%s",
                         (sym, int(now - 7 * 86400))) or 0) if sym else 0
    checks.append(("6. Missing candles = 0 (7 दिन)", sym is not None and miss == 0, f"missing gaps {miss}"))

    rec = int(db.scalar("SELECT COUNT(*) FROM collector_health WHERE component='recovery'") or 0)
    checks.append(("7. Restart/disconnect के बाद auto-recover", rec >= 1, f"recovery events {rec} (restart test करें)"))

    ok_code, msg = code_has_no_orders()
    blocked = 0
    st = s.data_dir / "status.json"
    if st.exists():
        blocked = json.loads(st.read_text(encoding="utf-8")).get("orders_blocked", 0)
    checks.append(("8. 0 order (read-only)", ok_code and blocked == 0, f"{msg}; blocked attempts {blocked}"))

    # ---- v0.2.0: account निगरानी, EA guard, फ़ोन ----
    snaps = int(db.scalar("SELECT COUNT(*) FROM account_snapshots WHERE ts>=%s",
                          (datetime.now(timezone.utc) - timedelta(hours=1),)) or 0)
    status = json.loads(st.read_text(encoding="utf-8")) if st.exists() else {}
    risk = status.get("risk") or {}
    checks.append(("9. Account निगरानी चालू (पिछले 1 घंटे में snapshots)", snaps >= 30,
                   f"{snaps} snapshots, risk {risk.get('risk_state')} (daily {risk.get('daily_loss_pct')}%, "
                   f"DD {risk.get('drawdown_pct')}%)"))
    ea = status.get("ea") or {}
    checks.append(("10. EA guard चालू और Python से जुड़ा", bool(ea.get("ok")) and risk.get("source") == "ea",
                   f"EA {'ON' if ea.get('ok') else 'OFF'} (file {ea.get('age_sec')} सेकंड पुरानी), "
                   f"EA को Python heartbeat {ea.get('py_age')} सेकंड पहले"))
    push = status.get("phone_push") or {}
    checks.append(("11. फ़ोन के AI GOLD page को data जा रहा है", bool(push.get("ok")),
                   f"pushes {push.get('pushes')}" + (f", error: {push.get('error')}" if push.get("error") else "")))

    print("AI-SAMU-INTELLIGENCE · Phase 1 Acceptance\n")
    for name, ok, det in checks:
        print(f"{'✅' if ok else '❌'} {name}  —  {det}")
    passed = all(ok for _, ok, _ in checks)
    print("\n" + ("🎉 Phase 1 PASS — Phase 2 शुरू कर सकते हैं" if passed else "⏳ अभी PASS नहीं — ❌ वाले points पूरे होने दें"))
    out = s.report_dir / f"acceptance_{datetime.now(timezone(timedelta(hours=5, minutes=30))):%Y-%m-%d_%H%M}.txt"
    out.write_text("\n".join(f"{'PASS' if ok else 'FAIL'} | {n} | {d}" for n, ok, d in checks), encoding="utf-8")
    db.close()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(run())
