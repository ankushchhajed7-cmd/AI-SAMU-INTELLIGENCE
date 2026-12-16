"""Health: हर मिनट heartbeat → collector_health table + data\\status.json"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone

from . import readonly_guard
from .config import VERSION, Settings
from .db import Database
from .timeutil import is_gold_market_closed, utc_dt

log = logging.getLogger("aisamu")
IST = timezone(timedelta(hours=5, minutes=30))


def write_status(settings: Settings, db: Database, link, ticks, state: dict, acct=None, pub=None) -> dict:
    now = time.time()
    sym = getattr(link, "symbol", None)
    last_candles = {}
    if sym:
        for tf in settings.timeframes:
            t = db.last_bar_time(sym, tf)
            last_candles[tf] = utc_dt(t).strftime("%Y-%m-%d %H:%M UTC") if t else None
    errors_1h = db.scalar(
        "SELECT COUNT(*) FROM collector_health WHERE status='ERROR' AND ts>=%s",
        (datetime.now(timezone.utc) - timedelta(hours=1),),
    )
    status = {
        "version": VERSION,
        "mode": "PHASE1_READ_ONLY",
        "updated_utc": utc_dt(now).strftime("%Y-%m-%d %H:%M:%S"),
        "updated_ist": datetime.fromtimestamp(now, IST).strftime("%d-%m-%Y %I:%M:%S %p"),
        "account": f"…{getattr(link, 'account_last4', '')} ({getattr(link, 'account_type', '')})",
        "symbol": sym,
        "db_backend": settings.db_backend,
        "mt5_connected": bool(getattr(link, "connected", False)),
        "broker_connected": state.get("broker_connected"),
        "market_closed": is_gold_market_closed(now),
        "server_offset_min": getattr(link, "offset_sec", 0) // 60,
        "ticks_saved_since_start": getattr(ticks, "saved_total", 0),
        "last_tick_utc": utc_dt(ticks.last_tick_utc).strftime("%Y-%m-%d %H:%M:%S") if ticks and ticks.last_tick_utc else None,
        "last_candles": last_candles,
        "errors_last_hour": int(errors_1h or 0),
        "recoveries": state.get("recoveries", 0),
        "orders_blocked": readonly_guard.attempts,
        "started_utc": state.get("started_utc"),
    }
    snap = getattr(acct, "last", None)
    if snap:
        status["account_now"] = {k: snap[k] for k in ("balance", "equity", "floating_pl", "positions_all",
                                                       "positions_own", "currency")}
        status["risk"] = {k: snap[k] for k in ("risk_state", "daily_loss_pct", "daily_limit_pct", "drawdown_pct",
                                                "dd_limit_pct", "day_start_equity", "start_balance", "floor_equity",
                                                "source")}
        status["ea"] = snap.get("ea")
    if pub is not None:
        status["phone_push"] = {"ok": pub.ok, "pushes": pub.pushes, "error": pub.last_error}
    path = settings.data_dir / "status.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return status
