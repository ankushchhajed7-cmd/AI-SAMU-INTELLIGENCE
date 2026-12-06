"""Time helpers.

MT5 bars/ticks का time broker server के घड़ी वाले epoch में आता है।
Database में सब कुछ UTC में जाता है:  utc = server - offset
"""
from __future__ import annotations

from datetime import datetime, timezone

TF_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "H1": 3600}


def utc_dt(epoch_sec: float) -> datetime:
    return datetime.fromtimestamp(epoch_sec, tz=timezone.utc)


def detect_offset_sec(server_epoch: float, utc_now: float, tolerance_sec: int = 120) -> int | None:
    """Live tick के time से server-UTC offset निकालो (15 मिनट पर round)।
    tick पुराना हो (market बंद) तो None लौटाओ।"""
    diff = server_epoch - utc_now
    rounded = round(diff / 900.0) * 900
    if abs(diff - rounded) <= tolerance_sec:
        return int(rounded)
    return None


def parse_offset_setting(value: str) -> int | None:
    """'auto' → None, '120' → 7200 seconds"""
    if value is None or str(value).strip().lower() == "auto":
        return None
    return int(float(value) * 60)


def is_gold_market_closed(utc_epoch: float) -> bool:
    """Gold का weekend: शुक्रवार 21:00 UTC से रविवार 22:00 UTC तक (DST के हिसाब से ±1 घंटा
    किनारे पर ढीला रखा है)। सिर्फ़ alerts चुप रखने के लिए, data काटने के लिए नहीं।"""
    d = utc_dt(utc_epoch)
    wd, h = d.weekday(), d.hour + d.minute / 60
    if wd == 5:
        return True
    if wd == 4 and h >= 20.9:
        return True
    if wd == 6 and h < 23.1:
        return True
    return False


def in_daily_break_window(utc_epoch: float) -> bool:
    """रोज़ का break gold में लगभग 21:00–23:00 UTC के बीच होता है।"""
    d = utc_dt(utc_epoch)
    return 20 <= d.hour <= 23
