"""MT5 terminal से जुड़ना — सिर्फ़ पढ़ने के लिए।

- चल रहे terminal से जुड़ता है, login/password कभी नहीं देता, account नहीं बदलता।
- account number का आख़िरी हिस्सा ACCOUNT_SUFFIX से मिलना चाहिए (जैसे 8433)।
- REQUIRE_DEMO=true हो तो demo के अलावा किसी account पर नहीं चलेगा।
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from . import readonly_guard
from .config import Settings
from .timeutil import detect_offset_sec, parse_offset_setting

log = logging.getLogger("aisamu")

TF_CONST_NAMES = {"M1": "TIMEFRAME_M1", "M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15", "H1": "TIMEFRAME_H1"}


class MT5Error(Exception):
    pass


class AccountMismatch(MT5Error):
    """गलत account — यह error आने पर collector रुक जाता है, retry नहीं करता।"""


def load_mt5():
    import MetaTrader5 as mt5  # Windows पर ही install होता है

    readonly_guard.install(mt5)
    return mt5


class MT5Link:
    def __init__(self, settings: Settings, mt5_module: Any = None):
        self.s = settings
        self.mt5 = mt5_module if mt5_module is not None else load_mt5()
        if not getattr(self.mt5, "__aisamu_readonly__", False):
            readonly_guard.install(self.mt5)
        self.symbol: str | None = None
        self.connected = False
        fixed = parse_offset_setting(settings.server_utc_offset_min)
        self.offset_fixed = fixed is not None
        self.offset_sec: int = fixed if fixed is not None else 0
        self.account_last4 = ""
        self.account_type = ""

    # ---------- connection ----------
    def connect(self) -> None:
        kwargs = {"timeout": 60000}
        if self.s.terminal_path:
            kwargs["path"] = self.s.terminal_path
        if not self.mt5.initialize(**kwargs):
            err = self.mt5.last_error()
            self.connected = False
            raise MT5Error(f"MT5 terminal से नहीं जुड़ा: {err}. MT5 खुला है? TERMINAL_PATH सही है?")
        self.check_account()
        self.symbol = self.resolve_symbol()
        self.connected = True
        self.refresh_offset()
        log.info("MT5 जुड़ा: account …%s (%s), symbol %s, server offset %+d min",
                 self.account_last4, self.account_type, self.symbol, self.offset_sec // 60)

    def shutdown(self) -> None:
        try:
            self.mt5.shutdown()
        finally:
            self.connected = False

    def check_account(self) -> None:
        info = self.mt5.account_info()
        if info is None:
            raise MT5Error(f"account_info नहीं मिला: {self.mt5.last_error()}")
        login = str(info.login)
        self.account_last4 = login[-4:]
        modes = {
            getattr(self.mt5, "ACCOUNT_TRADE_MODE_DEMO", 0): "demo",
            getattr(self.mt5, "ACCOUNT_TRADE_MODE_CONTEST", 1): "contest",
            getattr(self.mt5, "ACCOUNT_TRADE_MODE_REAL", 2): "real",
        }
        self.account_type = modes.get(info.trade_mode, f"mode{info.trade_mode}")
        if self.s.account_suffix and not login.endswith(self.s.account_suffix):
            raise AccountMismatch(
                f"यह terminal account …{self.account_last4} पर है, लेकिन ACCOUNT_SUFFIX={self.s.account_suffix}. "
                "सही terminal का TERMINAL_PATH डालें।"
            )
        if self.s.require_demo and self.account_type != "demo":
            raise AccountMismatch(f"Account …{self.account_last4} {self.account_type} है — REQUIRE_DEMO=true होने से रुक गया।")

    def is_alive(self) -> bool:
        """terminal चालू है और broker से जुड़ा है?"""
        ti = self.mt5.terminal_info()
        return bool(ti is not None and ti.connected)

    # ---------- symbol ----------
    def resolve_symbol(self) -> str:
        wanted = self.s.symbol
        if wanted.lower() != "auto":
            cands = [wanted]
        else:
            cands = list(self.s.symbol_candidates)
            found = self.mt5.symbols_get(group="*XAU*") or ()
            cands += sorted(s.name for s in found if s.name.upper().startswith("XAUUSD") and s.name not in cands)
        for name in cands:
            info = self.mt5.symbol_info(name)
            if info is None:
                continue
            if not info.visible and not self.mt5.symbol_select(name, True):
                continue
            return name
        raise MT5Error(f"Gold symbol नहीं मिला। देखे: {cands}. .env में SYMBOL= सही नाम लिखें।")

    # ---------- time ----------
    def refresh_offset(self) -> None:
        if self.offset_fixed or not self.symbol:
            return
        tick = self.mt5.symbol_info_tick(self.symbol)
        if tick is None or not tick.time:
            return
        off = detect_offset_sec(float(tick.time_msc) / 1000.0, time.time())
        if off is not None and off != self.offset_sec:
            log.info("Server offset बदला: %+d → %+d min", self.offset_sec // 60, off // 60)
            self.offset_sec = off

    def server_now(self) -> float:
        return time.time() + self.offset_sec

    def to_utc(self, server_epoch: float) -> float:
        return server_epoch - self.offset_sec

    def to_server(self, utc_epoch: float) -> float:
        return utc_epoch + self.offset_sec

    # ---------- data ----------
    def rates_range(self, tf: str, server_from: float, server_to: float):
        const = getattr(self.mt5, TF_CONST_NAMES[tf])
        d_from = datetime.fromtimestamp(int(server_from), tz=timezone.utc)
        d_to = datetime.fromtimestamp(int(server_to), tz=timezone.utc)
        rates = self.mt5.copy_rates_range(self.symbol, const, d_from, d_to)
        if rates is None:
            raise MT5Error(f"copy_rates_range {tf} fail: {self.mt5.last_error()}")
        return rates

    def ticks_range(self, server_from: float, server_to: float):
        d_from = datetime.fromtimestamp(int(server_from), tz=timezone.utc)
        d_to = datetime.fromtimestamp(int(server_to), tz=timezone.utc)
        ticks = self.mt5.copy_ticks_range(self.symbol, d_from, d_to, self.mt5.COPY_TICKS_ALL)
        if ticks is None:
            raise MT5Error(f"copy_ticks_range fail: {self.mt5.last_error()}")
        return ticks

    def point(self) -> float:
        info = self.mt5.symbol_info(self.symbol)
        return float(info.point) if info else 0.0

    def specs(self) -> dict:
        si = self.mt5.symbol_info(self.symbol)
        ai = self.mt5.account_info()
        if si is None or ai is None:
            raise MT5Error(f"specs नहीं मिलीं: {self.mt5.last_error()}")
        spec = {
            "symbol": self.symbol,
            "digits": int(si.digits),
            "point": float(si.point),
            "tick_size": float(si.trade_tick_size),
            "tick_value": float(si.trade_tick_value),
            "tick_value_profit": float(si.trade_tick_value_profit),
            "tick_value_loss": float(si.trade_tick_value_loss),
            "contract_size": float(si.trade_contract_size),
            "volume_min": float(si.volume_min),
            "volume_max": float(si.volume_max),
            "volume_step": float(si.volume_step),
            "stops_level": int(si.trade_stops_level),
            "freeze_level": int(si.trade_freeze_level),
            "spread_float": bool(si.spread_float),
            "trade_mode": int(si.trade_mode),
            "calc_mode": int(si.trade_calc_mode),
            "swap_long": float(si.swap_long),
            "swap_short": float(si.swap_short),
            "currency_base": si.currency_base,
            "currency_profit": si.currency_profit,
            "currency_margin": si.currency_margin,
            "account_currency": ai.currency,
            "account_last4": str(ai.login)[-4:],
            "account_type": self.account_type,
            "account_server": ai.server,
            "account_leverage": int(ai.leverage),
            "margin_mode": int(ai.margin_mode),
        }
        spec["spec_hash"] = hashlib.sha1(json.dumps(spec, sort_keys=True, default=str).encode()).hexdigest()[:16]
        spec["captured_at"] = datetime.now(timezone.utc)
        return spec
