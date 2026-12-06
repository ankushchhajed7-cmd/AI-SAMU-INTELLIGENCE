"""Data validation: missing candles, duplicates, tick continuity, spread.

Gap की किस्में (data_gaps.kind):
  weekend         — शुक्रवार रात से रविवार रात तक market बंद
  daily_break     — रोज़ का छोटा break (≈21:00–23:00 UTC, 75 मिनट तक)
  recovered       — gap मिला था, MT5 से दोबारा भर दिया
  no_broker_data  — MT5 के पास भी इस समय का data नहीं (broker/holiday)
  missing         — हमारे पास ticks थे पर candle नहीं → असली गड़बड़ (acceptance में FAIL)
"""
from __future__ import annotations

import logging
import statistics
import time

from .db import Database
from .history import refetch_range
from .mt5_link import MT5Error, MT5Link
from .timeutil import TF_SECONDS, utc_dt

log = logging.getLogger("aisamu")

VALIDATE_LOOKBACK_DAYS = 7


def classify_gap(prev_bar: int, next_bar: int, tf_sec: int) -> str:
    """prev_bar और next_bar के बीच gap (UTC epoch) — market बंद था या कुछ छूटा?"""
    a = utc_dt(prev_bar)
    span = next_bar - prev_bar
    # weekend: gap के बीच में शनिवार आता हो (शुक्रवार रात बंद → रविवार रात खुला), 3.5 दिन तक
    if span <= int(3.5 * 86400):
        day = prev_bar - (prev_bar % 86400)
        while day <= next_bar:
            if utc_dt(day).weekday() == 5:
                return "weekend"
            day += 86400
    # रोज़ का break
    if span <= 75 * 60 + tf_sec and 20 <= a.hour <= 23:
        return "daily_break"
    return "candidate"


def find_gaps(bar_times: list[int], tf_sec: int) -> list[tuple[int, int, int]]:
    """लगातार candles के बीच जहाँ एक से ज़्यादा timeframe का फ़र्क हो: (prev, next, missing_bars)"""
    gaps = []
    for prev, nxt in zip(bar_times, bar_times[1:]):
        diff = nxt - prev
        if diff > tf_sec:
            gaps.append((prev, nxt, diff // tf_sec - 1))
    return gaps


def validate_candles(link: MT5Link, db: Database, timeframes: list[str], lookback_days: int = VALIDATE_LOOKBACK_DAYS) -> dict:
    sym = link.symbol
    since = int(time.time()) - lookback_days * 86400
    summary: dict = {}
    for tf in timeframes:
        tf_sec = TF_SECONDS[tf]
        db.delete_gaps_closed(sym, tf, since)
        times = db.bar_times(sym, tf, since)
        counts = {"weekend": 0, "daily_break": 0, "recovered": 0, "no_broker_data": 0, "missing": 0}
        for prev, nxt, missing in find_gaps(times, tf_sec):
            kind = classify_gap(prev, nxt, tf_sec)
            if kind == "candidate":
                try:
                    filled = refetch_range(link, db, tf, prev + tf_sec, nxt - 1)
                except MT5Error:
                    filled = 0
                if filled >= missing:
                    kind = "recovered"
                elif db.tick_count_between(sym, (prev + tf_sec) * 1000, nxt * 1000) > 0:
                    kind = "missing"  # ticks हमारे पास हैं पर candle नहीं
                else:
                    kind = "no_broker_data"
            counts[kind] += 1
            db.upsert_gap(sym, tf, prev + tf_sec, nxt, int(missing), kind)
        summary[tf] = counts
        if counts["missing"]:
            log.warning("%s में %d असली missing gaps", tf, counts["missing"])
    return summary


def tick_continuity(db: Database, symbol: str, from_utc: float, to_utc: float, alert_sec: int) -> list[tuple[int, int]]:
    """Ticks के बीच alert_sec से बड़े gaps (market खुला होने के समय के) — (start_msc, end_msc)"""
    from .timeutil import is_gold_market_closed, in_daily_break_window

    rows = db.query(
        "SELECT time_msc FROM raw_ticks WHERE symbol=%s AND time_msc>=%s AND time_msc<%s ORDER BY time_msc",
        (symbol, int(from_utc * 1000), int(to_utc * 1000)),
    )
    times = [int(r[0]) for r in rows]
    gaps = []
    for a, b in zip(times, times[1:]):
        if (b - a) / 1000 > alert_sec:
            mid = (a + b) / 2000
            if is_gold_market_closed(mid) or is_gold_market_closed(a / 1000):
                continue
            if in_daily_break_window(a / 1000) and (b - a) / 1000 <= 75 * 60 + alert_sec:
                continue
            gaps.append((a, b))
    return gaps


def spread_stats(db: Database, symbol: str, from_utc: float, to_utc: float) -> dict:
    rows = db.query(
        "SELECT spread_points FROM raw_ticks WHERE symbol=%s AND time_msc>=%s AND time_msc<%s AND spread_points IS NOT NULL",
        (symbol, int(from_utc * 1000), int(to_utc * 1000)),
    )
    vals = [int(r[0]) for r in rows]
    if not vals:
        return {"count": 0}
    vals.sort()
    return {
        "count": len(vals),
        "median": statistics.median(vals),
        "avg": round(sum(vals) / len(vals), 1),
        "p95": vals[int(len(vals) * 0.95) - 1] if len(vals) >= 20 else vals[-1],
        "max": vals[-1],
        "min": vals[0],
    }
