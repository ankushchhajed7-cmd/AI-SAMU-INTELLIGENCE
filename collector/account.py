"""Account निगरानी (v0.2.0) — सिर्फ़ पढ़ना।

हर ACCOUNT_SEC: balance / equity / positions / आज-हफ़्ता-महीना का realized P/L पढ़ता है,
EA की status file देखता है, और daily loss / drawdown / risk state तय करता है।

भरोसे का क्रम: EA चालू है (status file ताज़ा) → EA की गिनती (दिन शुरू की equity, start balance, state)
सबसे सही मानी जाती है, क्योंकि नियम EA लागू करता है। EA बंद हो तो Python खुद गिनता है और
state के आगे "EA OFF" दिखता है — उस समय सुरक्षा सिर्फ़ निगरानी है, कोई trade बंद नहीं होता।
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from . import riskcalc
from .config import VERSION, Settings
from .db import Database
from .ea_link import ea_is_fresh, read_ea_status, status_dir, write_py_heartbeat

log = logging.getLogger("aisamu")


class AccountMonitor:
    def __init__(self, settings: Settings, db: Database, link):
        self.s = settings
        self.db = db
        self.link = link
        self.mt5 = link.mt5
        self.ea_dir = status_dir(settings.ea_status_dir)
        self.last: dict | None = None
        self.last_state: str | None = None
        self.last_saved = 0.0
        self.magic_range = (settings.magic_base, settings.magic_base + 99)

    # ---------- start balance ----------
    def _start_balance(self, balance: float) -> float:
        if self.s.start_balance > 0:
            return self.s.start_balance
        key = f"start_balance_{self.link.account_last4}"
        saved = self.db.get_setting(key)
        if saved:
            try:
                return float(saved)
            except ValueError:
                pass
        self.db.set_setting(key, f"{balance:.2f}")
        log.info("Start balance auto: %.2f (पहली बार देखा balance)", balance)
        return balance

    def _day_start(self, day: str, equity: float, balance: float, first_cycle: bool) -> tuple[float, bool]:
        row = self.db.get_day(self.link.account_last4, day)
        if row:
            return float(row[0]), bool(row[2])
        # नया दिन: collector उसी दिन बीच में चालू हुआ हो तो यह अंदाज़ा है (partial)
        partial = first_cycle
        self.db.add_day(self.link.account_last4, day, equity, balance, partial)
        return equity, partial

    # ---------- main ----------
    def poll(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        first_cycle = self.last is None
        ai = self.mt5.account_info()
        if ai is None:
            raise RuntimeError(f"account_info नहीं मिला: {self.mt5.last_error()}")
        balance, equity = float(ai.balance), float(ai.equity)
        cur = str(getattr(ai, "currency", ""))

        positions = self.mt5.positions_get() or ()
        own = [p for p in positions if self.magic_range[0] <= int(getattr(p, "magic", 0)) <= self.magic_range[1]]
        floating = sum(float(getattr(p, "profit", 0.0)) + float(getattr(p, "swap", 0.0)) for p in positions)

        server_now = self.link.server_now()
        day = riskcalc.server_day(server_now)
        starts = riskcalc.period_starts(server_now)
        deals = self.mt5.history_deals_get(
            datetime.fromtimestamp(int(starts["month"]) - 86400 * 8, tz=timezone.utc),
            datetime.fromtimestamp(int(server_now) + 3600, tz=timezone.utc),
        ) or ()
        pl = {k: riskcalc.realized_pl(deals, starts[k]) for k in ("day", "week", "month")}
        pl_own_day = riskcalc.realized_pl(deals, starts["day"], self.magic_range)

        ea = read_ea_status(self.ea_dir, self.link.account_last4, now)
        ea_ok = ea_is_fresh(ea, self.s.ea_stale_sec)
        if ea_ok and float(ea.get("day_eq", 0) or 0) > 0 and float(ea.get("start_bal", 0) or 0) > 0:
            day_eq = float(ea["day_eq"])
            start_bal = float(ea["start_bal"])
            partial = False
            state = str(ea.get("state", "OK"))
            source = "ea"
        else:
            start_bal = self._start_balance(balance)
            day_eq, partial = self._day_start(day, equity, balance, first_cycle)
            source = "python"
            state = None
        daily_pct = riskcalc.pct_loss(day_eq, equity)
        dd_pct = riskcalc.pct_loss(start_bal, equity)
        if state is None:
            state = riskcalc.risk_state(daily_pct, dd_pct, self.s.daily_loss_pct, self.s.max_dd_pct,
                                        self.s.warn_at_pct_of_limit)
            if ea_ok and str(ea.get("state")) in riskcalc.EA_ONLY_STATES:
                state = str(ea["state"])   # EA कह रहा है "गलत account / demo नहीं" — guard बंद है, यही दिखाओ

        snap = {
            "ts": datetime.fromtimestamp(now, timezone.utc),
            "account_last4": self.link.account_last4,
            "account_type": self.link.account_type,
            "currency": cur,
            "cent": riskcalc.is_cent_currency(cur),
            "balance": round(balance, 2),
            "equity": round(equity, 2),
            "margin": round(float(getattr(ai, "margin", 0.0)), 2),
            "free_margin": round(float(getattr(ai, "margin_free", 0.0)), 2),
            "margin_level": round(float(getattr(ai, "margin_level", 0.0) or 0.0), 1),
            "floating_pl": round(floating, 2),
            "positions_all": len(positions),
            "positions_own": len(own),
            "lots_own": round(sum(float(getattr(p, "volume", 0.0)) for p in own), 2),
            "day_start_equity": round(day_eq, 2),
            "day_partial": partial,
            "start_balance": round(start_bal, 2),
            "floor_equity": round(riskcalc.floor_equity(start_bal, self.s.max_dd_pct), 2),
            "daily_loss_pct": round(daily_pct, 3),
            "drawdown_pct": round(dd_pct, 3),
            "daily_limit_pct": float(ea.get("dl_lim", self.s.daily_loss_pct)) if ea_ok else self.s.daily_loss_pct,
            "dd_limit_pct": float(ea.get("dd_lim", self.s.max_dd_pct)) if ea_ok else self.s.max_dd_pct,
            "risk_state": state,
            "allow_new": bool(ea.get("allow_new")) if ea_ok else riskcalc.allows_new_trades(state),
            "paused": bool(ea.get("paused")) if ea_ok else False,
            "source": source,
            "pl_day": pl["day"]["pl"], "pl_week": pl["week"]["pl"], "pl_month": pl["month"]["pl"],
            "closed_day": pl["day"]["closed"], "closed_month": pl["month"]["closed"],
            "wins_month": pl["month"]["wins"], "losses_month": pl["month"]["losses"],
            "pl_own_day": pl_own_day["pl"],
            "server_day": day,
            "ea": {
                "ok": ea_ok,
                "age_sec": ea.get("age_sec") if ea else None,
                "version": ea.get("v") if ea else None,
                "symbol": ea.get("sym") if ea else None,
                "spread": ea.get("spread") if ea else None,
                "halt": ea.get("halt") if ea else None,
                "py_age": ea.get("py_age") if ea else None,
            },
        }

        # risk state बदला → risk_logs में event (और log)
        if state != self.last_state:
            if self.last_state is not None or state != "OK":
                msg = (f"risk {self.last_state or '—'} → {state}: daily {daily_pct:.2f}%/{snap['daily_limit_pct']}%, "
                       f"DD {dd_pct:.2f}%/{snap['dd_limit_pct']}% ({source})")
                self.db.add_risk_log(equity, balance, daily_pct, dd_pct, state, msg)
                lvl = logging.WARNING if state not in ("OK", "WARN") else logging.INFO
                log.log(lvl, "[risk] %s", msg)
            self.last_state = state

        if now - self.last_saved >= self.s.snapshot_save_sec:
            self.db.save_snapshot(snap)
            self.last_saved = now

        write_py_heartbeat(self.ea_dir, self.link.account_last4,
                           {"v": VERSION, "state": state, "src": source})
        self.last = snap
        return snap

    def equity_24h(self) -> list[float]:
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        return riskcalc.downsample(self.db.equity_series(self.link.account_last4, since), 48)
