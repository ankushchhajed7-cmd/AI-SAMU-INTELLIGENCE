"""Candle history: पहली बार पूरा इतिहास, फिर हर बार सिर्फ़ नए बंद हुए candles।

- सिर्फ़ बंद हो चुके (complete) candles save होते हैं, चल रहा candle नहीं।
- हर fetch पिछले 3 candles दोबारा पढ़ता है; duplicate database खुद रोक देता है।
- Restart के बाद आख़िरी saved candle से आगे भरता है → बीच का data अपने-आप recover।
"""
from __future__ import annotations

import logging

from .db import Database
from .mt5_link import MT5Error, MT5Link
from .timeutil import TF_SECONDS, utc_dt

log = logging.getLogger("aisamu")

CHUNK_DAYS = {"M1": 7, "M5": 30, "M15": 60, "H1": 180}


def rates_to_rows(link: MT5Link, tf: str, rates, server_now: float) -> list[tuple]:
    tf_sec = TF_SECONDS[tf]
    rows = []
    for r in rates:
        server_t = int(r["time"])
        if server_t + tf_sec > server_now:  # अभी बन रहा candle — छोड़ो
            continue
        utc_t = int(link.to_utc(server_t))
        o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
        if not (h >= max(o, c, l) and l <= min(o, c, h)) or min(o, h, l, c) <= 0:
            log.warning("खराब candle छोड़ा %s %s: o=%s h=%s l=%s c=%s", tf, utc_dt(utc_t), o, h, l, c)
            continue
        rows.append((link.symbol, tf, utc_t, utc_dt(utc_t), o, h, l, c,
                     int(r["tick_volume"]), int(r["spread"]), int(r["real_volume"])))
    return rows


def sync_timeframe(link: MT5Link, db: Database, tf: str, history_days: int) -> tuple[int, int]:
    """लौटाता है (नई candles, duplicate)"""
    tf_sec = TF_SECONDS[tf]
    server_now = link.server_now()
    last_utc = db.last_bar_time(link.symbol, tf)
    if last_utc is None:
        start_server = server_now - history_days * 86400
    else:
        start_server = link.to_server(int(last_utc)) - 3 * tf_sec
    total_new = total_dup = 0
    chunk = CHUNK_DAYS[tf] * 86400
    t = start_server
    while t < server_now:
        t_end = min(t + chunk, server_now + tf_sec)
        try:
            rates = link.rates_range(tf, t, t_end)
        except MT5Error as e:
            if t_end < server_now - 2 * 86400:  # पुराना हिस्सा broker/terminal के पास नहीं — छोड़ो, अटको मत
                log.warning("%s का पुराना इतिहास नहीं मिला (%s → %s): %s", tf, utc_dt(link.to_utc(t)),
                            utc_dt(link.to_utc(t_end)), e)
                t = t_end
                continue
            raise
        rows = rates_to_rows(link, tf, rates, server_now)
        new, dup = db.insert_candles(rows)
        total_new += new
        total_dup += dup
        t = t_end
    return total_new, total_dup


def sync_all(link: MT5Link, db: Database, timeframes: list[str], days_m1: int, days_other: int,
             first_run: bool = False) -> dict[str, tuple[int, int]]:
    out = {}
    for tf in timeframes:
        days = days_m1 if tf == "M1" else days_other
        new, dup = sync_timeframe(link, db, tf, days)
        out[tf] = (new, dup)
        if first_run or new > 50:
            log.info("Candles %s: %d नई, %d duplicate छोड़ी", tf, new, dup)
    return out


def refetch_range(link: MT5Link, db: Database, tf: str, utc_from: int, utc_to: int) -> int:
    """Validator के लिए: किसी gap को MT5 से दोबारा भरने की कोशिश।"""
    rates = link.rates_range(tf, link.to_server(utc_from), link.to_server(utc_to))
    rows = rates_to_rows(link, tf, rates, link.server_now())
    new, _ = db.insert_candles(rows)
    return new
