"""Risk का हिसाब — pure functions (कोई MT5 / database नहीं), ताकि test हो सकें।

यही नियम EA (AI GOLD INTELLIGENCE EA) में भी हैं — दोनों एक जैसा गिनें:
  daily loss % = (दिन शुरू की equity − अभी की equity) ÷ दिन शुरू की equity × 100   (0 से नीचे नहीं)
  drawdown  %  = (start balance − अभी की equity) ÷ start balance × 100           (0 से नीचे नहीं)
  "दिन" = broker server का दिन (server time की आधी रात से)।

States (सबसे गंभीर पहले):
  EMERGENCY   — EA पर EMERGENCY STOP दबाया गया
  MAXDD_STOP  — drawdown सीमा (5%) पूरी: EA अपने सब trades बंद करके रुकता है, RESET तक
  DAILY_STOP  — आज का loss सीमा (3%) तक: आज नए trades बंद, खुले trades अपने SL/TP पर
  WARN        — किसी सीमा का 80% इस्तेमाल हो चुका
  OK
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STATES = ("OK", "WARN", "DAILY_STOP", "MAXDD_STOP", "EMERGENCY")
EPS = 1e-6
# EA के अपने खास states — account गलत हो तो EA कुछ नहीं करता
EA_ONLY_STATES = ("NOT_DEMO", "WRONG_ACCOUNT", "NO_SYMBOL")


def pct_loss(reference: float, equity: float) -> float:
    """reference से कितने % नीचे है (ऊपर हो तो 0)।"""
    if not reference or reference <= 0:
        return 0.0
    return max(0.0, (reference - equity) / reference * 100.0)


def floor_equity(start_balance: float, max_dd_pct: float) -> float:
    """इस equity पर max DD पूरा होता है (जैसे 10,000 और 5% → 9,500)।"""
    return start_balance * (1.0 - max_dd_pct / 100.0)


def risk_state(daily_pct: float, dd_pct: float, daily_limit: float, dd_limit: float,
               warn_at_pct_of_limit: float = 80.0, daily_stopped_today: bool = False,
               halt: int = 0) -> str:
    """halt: 0 = नहीं, 1 = max DD से रुका, 2 = emergency stop।
    EPS: 3 × 0.8 = 2.4000000000000004 जैसी float गड़बड़ी से ठीक सीमा पर चूक न हो (EA में भी यही)।"""
    if halt == 2:
        return "EMERGENCY"
    if halt == 1 or dd_pct + EPS >= dd_limit:
        return "MAXDD_STOP"
    if daily_stopped_today or daily_pct + EPS >= daily_limit:
        return "DAILY_STOP"
    w = warn_at_pct_of_limit / 100.0
    if daily_pct + EPS >= daily_limit * w or dd_pct + EPS >= dd_limit * w:
        return "WARN"
    return "OK"


def allows_new_trades(state: str, paused: bool = False) -> bool:
    return state in ("OK", "WARN") and not paused


def server_day(server_epoch: float) -> str:
    """broker server time (epoch, server की घड़ी) → 'YYYY-MM-DD'"""
    return datetime.fromtimestamp(int(server_epoch), tz=timezone.utc).strftime("%Y-%m-%d")


def period_starts(server_epoch: float) -> dict[str, float]:
    """आज / इस हफ़्ते (सोमवार) / इस महीने की शुरुआत — server epoch में।"""
    d = datetime.fromtimestamp(int(server_epoch), tz=timezone.utc)
    day = d.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())
    month = day.replace(day=1)
    return {"day": day.timestamp(), "week": week.timestamp(), "month": month.timestamp()}


# MT5 deal types: 0 BUY, 1 SELL — बाकी (2 BALANCE = जमा/निकासी, credit, bonus…) trading P/L नहीं
TRADE_DEAL_TYPES = (0, 1)
# deal entry: 0 IN, 1 OUT, 2 INOUT, 3 OUT_BY — OUT वाले = बंद हुआ trade
CLOSING_ENTRIES = (1, 2, 3)


def realized_pl(deals, since_server: float, magic_range: tuple[int, int] | None = None) -> dict:
    """deals (MT5 history_deals_get जैसी objects) से since_server के बाद का realized P/L।
    profit + swap + commission + fee जोड़ता है। जमा/निकासी नहीं गिनता।"""
    total = 0.0
    closed = wins = losses = 0
    for d in deals or ():
        if int(getattr(d, "type", -1)) not in TRADE_DEAL_TYPES:
            continue
        if float(getattr(d, "time", 0)) < since_server:
            continue
        if magic_range is not None:
            m = int(getattr(d, "magic", 0))
            if not (magic_range[0] <= m <= magic_range[1]):
                continue
        pl = float(getattr(d, "profit", 0.0)) + float(getattr(d, "swap", 0.0)) \
            + float(getattr(d, "commission", 0.0)) + float(getattr(d, "fee", 0.0))
        total += pl
        if int(getattr(d, "entry", 0)) in CLOSING_ENTRIES:
            closed += 1
            net = float(getattr(d, "profit", 0.0)) + float(getattr(d, "swap", 0.0))
            if net > 0:
                wins += 1
            elif net < 0:
                losses += 1
    return {"pl": round(total, 2), "closed": closed, "wins": wins, "losses": losses}


def is_cent_currency(cur: str) -> bool:
    c = (cur or "").upper()
    return c in ("USC", "EUC", "GBC") or "CENT" in c


def downsample(points: list[tuple[str, float]], max_points: int = 48) -> list[float]:
    """equity series को फ़ोन के छोटे chart के लिए कम points में (आख़िरी point हमेशा)।"""
    if len(points) <= max_points:
        return [round(p[1], 2) for p in points]
    step = len(points) / float(max_points)
    out = [round(points[int(i * step)][1], 2) for i in range(max_points - 1)]
    out.append(round(points[-1][1], 2))
    return out
