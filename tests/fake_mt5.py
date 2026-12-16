"""Tests के लिए नकली MetaTrader5 module (Linux पर असली MT5 नहीं चलता)।

Server time = UTC + offset_sec (default +2 घंटे) ताकि UTC conversion भी test हो।
Weekend में (timeutil.is_gold_market_closed) कोई bar/tick नहीं बनता।
"""
from __future__ import annotations

import math
import time
from types import SimpleNamespace

import numpy as np

from collector.timeutil import is_gold_market_closed

RATE_DTYPE = np.dtype([("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
                       ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")])
TICK_DTYPE = np.dtype([("time", "<i8"), ("bid", "<f8"), ("ask", "<f8"), ("last", "<f8"), ("volume", "<u8"),
                       ("time_msc", "<i8"), ("flags", "<u4"), ("volume_real", "<f8")])


class FakeMT5:
    TIMEFRAME_M1, TIMEFRAME_M5, TIMEFRAME_M15, TIMEFRAME_H1 = 1, 5, 15, 16385
    TF_SEC = {1: 60, 5: 300, 15: 900, 16385: 3600}
    COPY_TICKS_ALL = -1
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_CONTEST, ACCOUNT_TRADE_MODE_REAL = 0, 1, 2

    def __init__(self, login=51238433, trade_mode=0, offset_sec=7200, symbol="XAUUSDm"):
        self.login = login
        self.trade_mode = trade_mode
        self.offset_sec = offset_sec
        self.symbol = symbol
        self.initialized = False
        self.broker_connected = True
        self.fail_init = False
        self.drop_server_bars: set[int] = set()   # ये bars broker के पास "नहीं" हैं
        self.orders_sent = 0
        # v0.2.0: account / positions / deals (tests इन्हें बदलते हैं)
        self.currency = "USC"
        self.balance = 10000.0
        self.equity = 10000.0
        self.positions: list = []
        self.deals: list = []

    # --- helpers ---
    def _server_now(self) -> float:
        return time.time() + self.offset_sec

    def _closed(self, server_t: float) -> bool:
        return is_gold_market_closed(server_t - self.offset_sec)

    @staticmethod
    def _price(t: float) -> float:
        return round(2650 + 15 * math.sin(t / 5000.0) + 3 * math.sin(t / 97.0), 3)

    @staticmethod
    def _ts(d) -> int:
        return int(d.timestamp()) if hasattr(d, "timestamp") else int(d)

    # --- API ---
    def initialize(self, **_kw):
        if self.fail_init:
            return False
        self.initialized = True
        return True

    def shutdown(self):
        self.initialized = False

    def last_error(self):
        return (1, "Success")

    def terminal_info(self):
        return SimpleNamespace(connected=self.broker_connected) if self.initialized else None

    def account_info(self):
        return SimpleNamespace(login=self.login, trade_mode=self.trade_mode, currency=self.currency,
                               server="Exness-MT5Trial", leverage=200, margin_mode=2,
                               balance=self.balance, equity=self.equity, margin=0.0,
                               margin_free=self.equity, margin_level=0.0, profit=self.equity - self.balance)

    def positions_get(self, **_kw):
        return tuple(self.positions)

    def history_deals_get(self, d_from, d_to, **_kw):
        a, b = self._ts(d_from), self._ts(d_to)
        return tuple(d for d in self.deals if a <= d.time <= b)

    def symbols_get(self, group="*"):
        return [SimpleNamespace(name=self.symbol)]

    def symbol_info(self, name):
        if name != self.symbol:
            return None
        return SimpleNamespace(visible=True, digits=3, point=0.001, trade_tick_size=0.001, trade_tick_value=0.1,
                               trade_tick_value_profit=0.1, trade_tick_value_loss=0.1, trade_contract_size=100.0,
                               volume_min=0.01, volume_max=200.0, volume_step=0.01, trade_stops_level=0,
                               trade_freeze_level=0, spread_float=True, trade_mode=4, trade_calc_mode=0,
                               swap_long=-50.0, swap_short=20.0, currency_base="XAU", currency_profit="USD",
                               currency_margin="USD")

    def symbol_select(self, name, enable=True):
        return name == self.symbol

    def symbol_info_tick(self, name):
        now = self._server_now()
        return SimpleNamespace(time=int(now), time_msc=int(now * 1000), bid=self._price(now), ask=self._price(now) + 0.16)

    def copy_rates_range(self, symbol, tf, d_from, d_to):
        step = self.TF_SEC[tf]
        start, end = self._ts(d_from), self._ts(d_to)
        t = start - start % step
        out = []
        now = self._server_now()
        while t <= end and t <= now:
            if t >= start and not self._closed(t) and t not in self.drop_server_bars:
                o = self._price(t)
                c = self._price(t + step - 1)
                out.append((t, o, max(o, c) + 0.5, min(o, c) - 0.5, c, 100, 160, 0))
            t += step
        return np.array(out, dtype=RATE_DTYPE)

    def copy_ticks_range(self, symbol, d_from, d_to, flags):
        start, end = self._ts(d_from), self._ts(d_to)
        now = self._server_now()
        out = []
        for s in range(start, min(end, int(now)) + 1):
            if self._closed(s):
                continue
            p = self._price(s)
            out.append((s, p, round(p + 0.16, 3), 0.0, 0, s * 1000 + 250, 6, 0.0))
        return np.array(out, dtype=TICK_DTYPE)

    def order_send(self, request):  # असली library में होता है — guard इसे बंद करेगा
        self.orders_sent += 1
        return SimpleNamespace(retcode=10009)

    def order_check(self, request):
        return None
