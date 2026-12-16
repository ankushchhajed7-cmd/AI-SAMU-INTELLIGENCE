"""फ़ोन के AI GOLD page के लिए Firebase push (v0.2.0) — सिर्फ़ जानकारी भेजता है, कुछ पढ़ता/करता नहीं।

PUT  <FB_URL>/<FB_NODE>/<account last4>.json   हर PUSH_SEC सेकंड (default 30)
कोई password / login / पूरा account number नहीं भेजा जाता — सिर्फ़ आख़िरी 4 अंक।
Package नहीं चाहिए (urllib)।
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .config import VERSION, Settings

log = logging.getLogger("aisamu")
IST = timezone(timedelta(hours=5, minutes=30))
SCHEMA = 1   # फ़ोन page इसी से पहचानता है कि data किस रूप में है


def build_payload(settings: Settings, snap: dict | None, collector: dict, equity_24h: list[float] | None = None,
                  now: float | None = None) -> dict:
    """फ़ोन page का पूरा data। snap None = MT5 से जुड़ाव नहीं (collector सिर्फ़ ज़िंदा होने की ख़बर देता है)।"""
    now = time.time() if now is None else now
    body = {
        "schema": SCHEMA,
        "v": VERSION,
        "phase": "1",
        "mode": "READ_ONLY",
        "at": int(now * 1000),   # ms — फ़ोन इसी से "कितना पुराना" गिनता है
        "at_ist": datetime.fromtimestamp(now, IST).strftime("%d-%m-%Y %I:%M:%S %p"),
        "vps": {"ok": True, "collector": collector},
    }
    if snap is None:
        body["mt5"] = {"ok": False}
        return body
    ea = snap.get("ea") or {}
    body.update({
        "mt5": {"ok": True, "acct": snap["account_last4"], "type": snap["account_type"],
                "symbol": collector.get("symbol")},
        "acct": {
            "cur": snap["currency"], "cent": snap["cent"],
            "bal": snap["balance"], "eq": snap["equity"], "fl": snap["floating_pl"],
            "margin": snap["margin"], "ml": snap["margin_level"],
            "pos": snap["positions_all"], "own": snap["positions_own"], "lots": snap["lots_own"],
        },
        "pl": {"day": snap["pl_day"], "week": snap["pl_week"], "month": snap["pl_month"],
               "own_day": snap["pl_own_day"], "closed_day": snap["closed_day"],
               "closed_month": snap["closed_month"], "wins_month": snap["wins_month"],
               "losses_month": snap["losses_month"]},
        "risk": {
            "state": snap["risk_state"], "allow_new": snap["allow_new"], "paused": snap["paused"],
            "src": snap["source"],
            "day_eq": snap["day_start_equity"], "day_partial": snap["day_partial"],
            "start": snap["start_balance"], "floor": snap["floor_equity"],
            "dl": snap["daily_loss_pct"], "dl_lim": snap["daily_limit_pct"],
            "dd": snap["drawdown_pct"], "dd_lim": snap["dd_limit_pct"],
        },
        "ea": {"ok": bool(ea.get("ok")), "age": ea.get("age_sec"), "v": ea.get("version"),
               "spread": ea.get("spread"), "halt": ea.get("halt")},
        "engines": {"ai": "PHASE_3", "fixed": "PHASE_2"},   # अभी बने नहीं — फ़ोन पर यही दिखेगा
    })
    if equity_24h:
        body["eq24"] = equity_24h
    return body


class Publisher:
    def __init__(self, settings: Settings):
        self.s = settings
        self.ok: bool | None = None
        self.last_error = ""
        self.pushes = 0

    def url(self, last4: str) -> str:
        u = f"{self.s.fb_url}/{self.s.fb_node}/{urllib.parse.quote(last4 or 'unknown')}.json"
        if self.s.fb_auth:
            u += "?auth=" + urllib.parse.quote(self.s.fb_auth)
        return u

    def push(self, last4: str, payload: dict, timeout: float = 10.0) -> bool:
        if not self.s.push_enabled or not self.s.fb_url:
            return False
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.url(last4), data=data, method="PUT",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                r.read()
            if self.ok is False:
                log.info("[push] Firebase फिर से चालू")
            self.ok, self.last_error = True, ""
            self.pushes += 1
            return True
        except urllib.error.HTTPError as e:
            msg = f"HTTP {e.code}" + (" — Firebase rules में इस node पर write की इजाज़त नहीं" if e.code in (401, 403) else "")
        except Exception as e:  # noqa: BLE001 — internet न हो तो collector न रुके
            msg = str(e)[:200]
        if self.ok is not False or msg != self.last_error:
            log.warning("[push] Firebase push fail: %s", msg)
        self.ok, self.last_error = False, msg
        return False
