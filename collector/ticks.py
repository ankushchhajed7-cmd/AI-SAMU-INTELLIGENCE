"""Live ticks: हर सेकंड MT5 से नए ticks पढ़कर database में।

Cursor = आख़िरी saved tick का time_msc। Restart पर database से cursor उठता है और MT5 से
बीच के ticks माँग लिए जाते हैं — इसलिए बंद रहने के समय के ticks भी वापस आ जाते हैं
(जितना broker/terminal के पास इतिहास है)। Cursor तभी आगे बढ़ता है जब database में save हो जाए।
"""
from __future__ import annotations

import logging

from .db import Database
from .mt5_link import MT5Link
from .timeutil import is_gold_market_closed, utc_dt

log = logging.getLogger("aisamu")

RECOVERY_WINDOW_SEC = 3600   # recovery एक बार में 1 घंटा
FIRST_START_LOOKBACK_SEC = 600


class TickCollector:
    def __init__(self, link: MT5Link, db: Database, gap_alert_sec: int):
        self.link = link
        self.db = db
        self.gap_alert_sec = gap_alert_sec
        self.cursor_utc_msc: int | None = None
        self.point = 0.0
        self.last_tick_utc: float | None = None
        self.gap_warned = False
        self.saved_total = 0
        self.max_spread_seen = 0

    def start(self) -> int:
        """Cursor set करो; लौटाता है कितने सेकंड का data recover करना है।"""
        self.point = self.link.point() or 0.0
        last = self.db.last_tick_msc(self.link.symbol)
        now_utc_ms = int(self.link.to_utc(self.link.server_now()) * 1000)
        if last is None:
            self.cursor_utc_msc = now_utc_ms - FIRST_START_LOOKBACK_SEC * 1000
            return 0
        self.cursor_utc_msc = int(last)
        self.last_tick_utc = last / 1000.0
        return max(0, (now_utc_ms - int(last)) // 1000)

    def _rows(self, ticks) -> list[tuple]:
        rows = []
        sym = self.link.symbol
        off_ms = self.link.offset_sec * 1000
        for t in ticks:
            utc_msc = int(t["time_msc"]) - off_ms
            if utc_msc <= self.cursor_utc_msc:
                continue
            bid, ask = float(t["bid"]), float(t["ask"])
            if bid <= 0 or ask <= 0 or ask < bid:
                continue  # सिर्फ़ last/volume वाले या खराब tick
            spread = int(round((ask - bid) / self.point)) if self.point else None
            rows.append((sym, utc_msc, utc_dt(utc_msc / 1000.0), bid, ask, float(t["last"]),
                         float(t["volume"]), float(t["volume_real"]), int(t["flags"]), spread))
        return rows

    def poll(self) -> int:
        """एक बार पढ़ो और save करो। लंबा gap हो तो 1-1 घंटे में recover करता है।"""
        saved = 0
        server_now = self.link.server_now()
        while True:
            from_server = self.link.to_server(self.cursor_utc_msc / 1000.0)
            to_server = min(from_server + RECOVERY_WINDOW_SEC, server_now + 5)
            ticks = self.link.ticks_range(from_server, to_server)
            rows = self._rows(ticks)
            if rows:
                saved += self.db.insert_ticks(rows)
                self.cursor_utc_msc = rows[-1][1]
                self.last_tick_utc = self.cursor_utc_msc / 1000.0
                self.max_spread_seen = max(self.max_spread_seen, max((r[9] or 0) for r in rows))
            if to_server >= server_now:
                break
            if not rows:
                # इस घंटे में कोई tick नहीं (market बंद) — cursor आगे बढ़ाओ ताकि loop न अटके
                self.cursor_utc_msc = int(self.link.to_utc(to_server) * 1000) - 1
        self.saved_total += saved
        return saved

    def gap_status(self, now_utc: float) -> str | None:
        """Market खुला है और बहुत देर से tick नहीं आया तो warning text।"""
        if self.last_tick_utc is None or is_gold_market_closed(now_utc):
            self.gap_warned = False
            return None
        silent = now_utc - self.last_tick_utc
        if silent > self.gap_alert_sec and not self.gap_warned:
            self.gap_warned = True
            return f"{int(silent)} सेकंड से कोई tick नहीं (आख़िरी {utc_dt(self.last_tick_utc):%H:%M:%S} UTC)"
        if silent <= self.gap_alert_sec:
            self.gap_warned = False
        return None
