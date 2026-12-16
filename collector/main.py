"""AI-SAMU-INTELLIGENCE · Phase 1 Market Data Collector (READ-ONLY)

चलाना:  python -m collector.main
रोकना:  Ctrl+C, या data\\STOP नाम की file बना दें (install\\stop.bat यही करता है)

क्या करता है:
  1. चल रहे MT5 terminal से जुड़ता है (account …ACCOUNT_SUFFIX, demo) — कोई login/order नहीं
  2. Gold symbol ढूँढता है, broker specs save करता है
  3. M1/M5/M15/H1 candles का इतिहास भरता है, फिर हर CANDLE_POLL_SEC में नए बंद candles
  4. हर सेकंड live ticks (bid/ask/spread) save करता है
  5. हर VALIDATE_EVERY_MIN मिनट: missing/duplicate candles, tick gaps, spread
  6. हर मिनट heartbeat → collector_health + data\\status.json
  7. MT5/broker/database टूटे तो अपने-आप फिर जुड़ता है और छूटा data भरता है
  8. रोज़: specs दोबारा, पुराने ticks साफ़, backup, Data Health Report
  9. (v0.2.0) हर ACCOUNT_SEC: balance/equity/P&L + daily loss / drawdown (EA की गिनती से) → account_snapshots
 10. (v0.2.0) हर PUSH_SEC: फ़ोन के AI GOLD page के लिए Firebase पर summary
"""
from __future__ import annotations

import logging
import os
import signal
import sys
import time
from datetime import datetime, timedelta, timezone

from .account import AccountMonitor
from .backup import run_backup
from .config import VERSION, Settings, load_settings
from .db import Database, DBError
from .health import write_status
from .history import sync_all
from .log import setup_logging
from .mt5_link import AccountMismatch, MT5Error, MT5Link
from .publisher import Publisher, build_payload
from .report import build_report
from .ticks import TickCollector
from .timeutil import is_gold_market_closed, utc_dt
from .validator import spread_stats, validate_candles

IST = timezone(timedelta(hours=5, minutes=30))
BACKOFF = [5, 10, 30, 60, 120]
log = logging.getLogger("aisamu")


class SingleInstance:
    """एक समय में एक ही collector चले (watchdog हर 5 मिनट start करने की कोशिश करता है)।"""

    def __init__(self, path):
        self.path = path
        self.fh = None

    def acquire(self) -> bool:
        self.fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt

                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            self.fh = None
            return False
        self.fh.seek(0)
        self.fh.truncate()
        self.fh.write(str(os.getpid()))
        self.fh.flush()
        return True


class Collector:
    def __init__(self, settings: Settings, mt5_module=None):
        self.s = settings
        self.db = Database(settings)
        self.mt5_module = mt5_module
        self.link: MT5Link | None = None
        self.ticks: TickCollector | None = None
        self.stop = False
        self.ready = False
        self.down_since: float | None = None
        self.fail_count = 0
        self.broker_warned = False
        self.spread_limit = settings.spread_alert_points or 0
        self.last = {"tick": 0.0, "candle": 0.0, "validate": 0.0, "heartbeat": 0.0, "account": 0.0, "push": 0.0}
        self.acct: AccountMonitor | None = None
        self.pub = Publisher(settings)
        self.last_daily = datetime.now(IST).date()
        self.state = {"recoveries": 0, "started_utc": utc_dt(time.time()).strftime("%Y-%m-%d %H:%M:%S"),
                      "broker_connected": None}

    # ---------- helpers ----------
    def health(self, comp: str, status: str, msg: str) -> None:
        lvl = {"ERROR": logging.ERROR, "WARN": logging.WARNING}.get(status, logging.INFO)
        log.log(lvl, "[%s] %s", comp, msg)
        try:
            self.db.health(comp, status, msg)
        except Exception:  # noqa: BLE001 — database ही बंद हो तो सिर्फ़ log
            pass

    def _stop_file(self):
        return self.s.data_dir / "STOP"

    # ---------- setup / recovery ----------
    def ensure_db(self) -> None:
        if self.db.conn is None or not self.db.ping():
            self.db.close()
            self.db.connect()
            self.db.init_schema()

    def bring_up(self) -> None:
        """MT5 से जुड़ो, specs, history, ticks — और अगर पहले बंद था तो recovery event लिखो।"""
        self.ensure_db()
        if self.link is None:
            self.link = MT5Link(self.s, self.mt5_module)
        self.link.connect()
        if self.db.save_specs(self.link.specs()):
            self.health("specs", "EVENT", f"{self.link.symbol} की broker specs save/अपडेट हुईं")
        first = all(self.db.last_bar_time(self.link.symbol, tf) is None for tf in self.s.timeframes)
        if first:
            log.info("पहली बार: candles का इतिहास भर रहा हूँ (कुछ मिनट लग सकते हैं)…")
        res = sync_all(self.link, self.db, self.s.timeframes, self.s.history_days_m1, self.s.history_days_other, first)
        new_candles = sum(n for n, _ in res.values())
        self.ticks = TickCollector(self.link, self.db, self.s.tick_gap_alert_sec)
        behind = self.ticks.start()
        recovered_ticks = self.ticks.poll()
        if (behind > 120 or self.down_since) and not first:
            down = int(time.time() - self.down_since) if self.down_since else behind
            self.state["recoveries"] += 1
            self.health("recovery", "EVENT",
                        f"{down} सेकंड बंद रहने के बाद फिर चालू: {recovered_ticks} ticks और {new_candles} candles वापस भरे")
        else:
            self.health("collector", "OK",
                        f"शुरू v{VERSION}: account …{self.link.account_last4} ({self.link.account_type}), "
                        f"{self.link.symbol}, DB {self.s.db_backend}, {new_candles} candles")
        self.down_since = None
        self.fail_count = 0
        self.acct = AccountMonitor(self.s, self.db, self.link)
        self.ready = True
        self.job_account()
        self.job_push()

    def go_down(self, comp: str, err: Exception) -> None:
        if self.down_since is None:
            self.down_since = time.time()
        self.ready = False
        self.health(comp, "ERROR", str(err))
        if self.link is not None:
            try:
                self.link.shutdown()
            except Exception:  # noqa: BLE001
                pass
        if isinstance(err, DBError):
            self.db.close()
        self.push_down()
        wait = BACKOFF[min(self.fail_count, len(BACKOFF) - 1)]
        self.fail_count += 1
        log.info("%d सेकंड बाद फिर कोशिश…", wait)
        self.sleep(wait)

    def sleep(self, sec: float) -> None:
        end = time.time() + sec
        while not self.stop and time.time() < end:
            time.sleep(min(0.5, max(0.0, end - time.time())))
            if self._stop_file().exists():
                self.stop = True

    # ---------- v0.2.0: account + फ़ोन ----------
    def collector_info(self) -> dict:
        t = self.ticks
        return {
            "symbol": getattr(self.link, "symbol", None),
            "market_closed": is_gold_market_closed(time.time()),
            "broker_connected": self.state.get("broker_connected"),
            "last_tick_utc": utc_dt(t.last_tick_utc).strftime("%Y-%m-%d %H:%M:%S") if t and t.last_tick_utc else None,
            "ticks_since_start": getattr(t, "saved_total", 0),
            "recoveries": self.state.get("recoveries", 0),
            "db": self.s.db_backend,
            "started_utc": self.state.get("started_utc"),
        }

    def job_account(self) -> None:
        try:
            self.acct.poll()
        except (MT5Error, DBError):
            raise
        except Exception as e:  # noqa: BLE001 — account न पढ़ा जाए तो MT5 से फिर जुड़ो
            raise MT5Error(f"account नहीं पढ़ा: {e}") from e

    def job_push(self) -> None:
        snap = self.acct.last if self.acct else None
        eq = self.acct.equity_24h() if self.acct else None
        payload = build_payload(self.s, snap, self.collector_info(), eq)
        self.pub.push(self.link.account_last4, payload)

    def push_down(self) -> None:
        """MT5/DB बंद है — फ़ोन को बताओ कि VPS ज़िंदा है पर MT5 नहीं (PUSH_SEC में एक बार)।"""
        now = time.time()
        if now - self.last["push"] < self.s.push_sec:
            return
        self.last["push"] = now
        last4 = getattr(self.link, "account_last4", "") or self.s.account_suffix
        info = {"symbol": getattr(self.link, "symbol", None), "down_since_utc":
                utc_dt(self.down_since).strftime("%Y-%m-%d %H:%M:%S") if self.down_since else None,
                "db": self.s.db_backend, "recoveries": self.state.get("recoveries", 0)}
        try:
            self.pub.push(last4, build_payload(self.s, None, info))
        except Exception:  # noqa: BLE001
            pass

    # ---------- periodic jobs ----------
    def job_candles(self) -> None:
        sync_all(self.link, self.db, self.s.timeframes, self.s.history_days_m1, self.s.history_days_other)

    def job_validate(self) -> None:
        summary = validate_candles(self.link, self.db, self.s.timeframes)
        missing = sum(v["missing"] for v in summary.values())
        recovered = sum(v["recovered"] for v in summary.values())
        now = time.time()
        sp = spread_stats(self.db, self.link.symbol, now - 86400, now)
        if not self.s.spread_alert_points and sp.get("count", 0) > 500:
            self.spread_limit = int(sp["median"] * 3)
        msg = f"validation: missing {missing}, recovered {recovered}, spread median {sp.get('median')} max {sp.get('max')}"
        self.health("validator", "WARN" if missing else "OK", msg)

    def job_heartbeat(self) -> None:
        now = time.time()
        self.link.refresh_offset()
        gap = self.ticks.gap_status(now)
        if gap:
            self.health("ticks", "WARN", gap)
        if self.spread_limit and self.ticks.max_spread_seen > self.spread_limit:
            self.health("spread", "WARN", f"spread {self.ticks.max_spread_seen} points (सीमा {self.spread_limit})")
        self.ticks.max_spread_seen = 0
        st = write_status(self.s, self.db, self.link, self.ticks, self.state, self.acct, self.pub)
        self.db.health("heartbeat", "OK", f"ticks {st['ticks_saved_since_start']}, last {st['last_tick_utc']}")

    def job_daily(self) -> None:
        today = datetime.now(IST).date()
        if today == self.last_daily:
            return
        self.last_daily = today
        if self.db.save_specs(self.link.specs()):
            self.health("specs", "EVENT", "broker specs बदलीं — नई row save")
        n = self.db.purge_old_ticks(self.link.symbol, self.s.tick_retention_days, time.time())
        log.info("%d पुराने ticks हटाए (>%d दिन)", n, self.s.tick_retention_days)
        self.db.purge_old_snapshots(self.s.snapshot_keep_days)
        try:
            run_backup(self.s)
        except Exception as e:  # noqa: BLE001
            self.health("backup", "WARN", f"backup fail: {e}")
        text = build_report(self.db, self.s)
        (self.s.report_dir / f"health_{today:%Y-%m-%d}.txt").write_text(text, encoding="utf-8")

    # ---------- main loop ----------
    def step(self) -> None:
        now = time.time()
        if not self.ready:
            self.bring_up()
            return
        alive = self.link.is_alive()
        self.state["broker_connected"] = alive
        if not alive:
            if not self.broker_warned:
                self.health("mt5", "WARN", "MT5 terminal broker से disconnected — इंतज़ार कर रहा हूँ")
                self.broker_warned = True
                self.down_since = self.down_since or now
            self.sleep(5)
            return
        if self.broker_warned:  # broker वापस जुड़ा → छूटा data भरो
            self.broker_warned = False
            self.ready = False
            return
        if now - self.last["tick"] >= self.s.tick_poll_sec:
            self.ticks.poll()
            self.last["tick"] = now
        if now - self.last["candle"] >= self.s.candle_poll_sec:
            self.job_candles()
            self.last["candle"] = now
        if now - self.last["validate"] >= self.s.validate_every_min * 60:
            self.job_validate()
            self.last["validate"] = now
        if now - self.last["account"] >= self.s.account_sec:
            self.job_account()
            self.last["account"] = now
        if now - self.last["push"] >= self.s.push_sec:
            self.job_push()
            self.last["push"] = now
        if now - self.last["heartbeat"] >= self.s.heartbeat_sec:
            self.job_heartbeat()
            self.last["heartbeat"] = now
            self.job_daily()
        self.sleep(0.2 if not is_gold_market_closed(now) else 2)

    def run(self, max_seconds: float | None = None) -> None:
        t0 = time.time()
        while not self.stop:
            if max_seconds is not None and time.time() - t0 > max_seconds:
                break
            try:
                self.step()
            except AccountMismatch as e:
                self.health("account", "ERROR", f"{e} — 5 मिनट बाद फिर जाँचूँगा")
                self.ready = False
                if self.link:
                    self.link.shutdown()
                self.sleep(300)
            except MT5Error as e:
                self.go_down("mt5", e)
            except DBError as e:
                self.go_down("database", e)
            except Exception as e:  # noqa: BLE001 — कुछ भी अनजाना हो, रुकना नहीं
                log.exception("अनजानी गड़बड़")
                self.go_down("collector", e)
        self.shutdown()

    def shutdown(self) -> None:
        try:
            if self.ready:
                self.health("collector", "EVENT", "collector रुका (stop)")
        finally:
            self.ready = False
            if self.link is not None:
                try:
                    self.link.shutdown()
                except Exception:  # noqa: BLE001
                    pass
            self.db.close()


def main() -> int:
    s = load_settings()
    s.ensure_dirs()
    setup_logging(s.log_dir)
    lock = SingleInstance(s.data_dir / "collector.lock")
    if not lock.acquire():
        print("Collector पहले से चल रहा है।")
        return 0
    stop_file = s.data_dir / "STOP"
    if stop_file.exists():
        stop_file.unlink()
    c = Collector(s)

    def _sig(*_):
        c.stop = True

    signal.signal(signal.SIGINT, _sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _sig)
    log.info("AI-SAMU-INTELLIGENCE collector v%s शुरू (READ-ONLY)", VERSION)
    c.run()
    log.info("Collector बंद")
    return 0


if __name__ == "__main__":
    sys.exit(main())
