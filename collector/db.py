"""Database layer — SQLite और PostgreSQL दोनों पर एक जैसा चलता है।

SQL हमेशा %s placeholder से लिखो; SQLite के लिए अपने-आप ? में बदलता है।
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from .config import APP_DIR, Settings

SCHEMA_VERSION = 2


class DBError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Database:
    def __init__(self, settings: Settings):
        self.s = settings
        self.backend = settings.db_backend
        self.conn: Any = None

    # ---------- connection ----------
    def connect(self) -> None:
        try:
            if self.backend == "sqlite":
                Path(self.s.db_path).parent.mkdir(parents=True, exist_ok=True)
                self.conn = sqlite3.connect(self.s.db_path, timeout=30, isolation_level=None)
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
                self.conn.execute("PRAGMA foreign_keys=ON")
            else:
                import psycopg  # noqa: WPS433 (postgres पर ही चाहिए)

                self.conn = psycopg.connect(self.s.db_url, autocommit=True, connect_timeout=10)
        except Exception as e:  # noqa: BLE001
            raise DBError(f"Database से connect नहीं हुआ: {e}") from e

    def close(self) -> None:
        try:
            if self.conn is not None:
                self.conn.close()
        finally:
            self.conn = None

    def ping(self) -> bool:
        try:
            self.query("SELECT 1")
            return True
        except Exception:  # noqa: BLE001
            return False

    # ---------- low level ----------
    def _sql(self, sql: str) -> str:
        return sql.replace("%s", "?") if self.backend == "sqlite" else sql

    def _param(self, p: Any) -> Any:
        if self.backend == "sqlite":
            if isinstance(p, datetime):
                return p.astimezone(timezone.utc).isoformat()
            if isinstance(p, (dict, list)):
                return json.dumps(p, ensure_ascii=False)
            if isinstance(p, bool):
                return int(p)
        else:
            if isinstance(p, (dict, list)):
                from psycopg.types.json import Jsonb

                return Jsonb(p)
        return p

    def _params(self, params: Sequence[Any]) -> tuple:
        return tuple(self._param(p) for p in params)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        try:
            cur = self.conn.cursor()
            cur.execute(self._sql(sql), self._params(params))
            n = cur.rowcount
            cur.close()
            return n
        except Exception as e:  # noqa: BLE001
            raise DBError(str(e)) from e

    def executemany(self, sql: str, rows: Iterable[Sequence[Any]]) -> int:
        rows = [self._params(r) for r in rows]
        if not rows:
            return 0
        try:
            cur = self.conn.cursor()
            if self.backend == "sqlite":
                self.conn.execute("BEGIN")
                try:
                    cur.executemany(self._sql(sql), rows)
                    self.conn.execute("COMMIT")
                except Exception:
                    self.conn.execute("ROLLBACK")
                    raise
                n = cur.rowcount  # sqlite: executemany में सारी rows का जोड़
            else:
                with self.conn.transaction():
                    cur.executemany(self._sql(sql), rows)
                n = cur.rowcount
            cur.close()
            return n
        except Exception as e:  # noqa: BLE001
            raise DBError(str(e)) from e

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[tuple]:
        try:
            cur = self.conn.cursor()
            cur.execute(self._sql(sql), self._params(params))
            rows = cur.fetchall()
            cur.close()
            return rows
        except Exception as e:  # noqa: BLE001
            raise DBError(str(e)) from e

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        rows = self.query(sql, params)
        return rows[0][0] if rows else None

    # ---------- schema ----------
    def init_schema(self) -> None:
        """sql/<backend>/ की सारी 00N_*.sql files क्रम से (001 → 002 …)। हर file दोबारा चलाना सुरक्षित है।"""
        sub = "sqlite" if self.backend == "sqlite" else "postgres"
        for path in sorted((APP_DIR / "sql" / sub).glob("[0-9][0-9][0-9]_*.sql")):
            script = path.read_text(encoding="utf-8")
            try:
                if self.backend == "sqlite":
                    self.conn.executescript(script)
                else:
                    with self.conn.cursor() as cur:
                        cur.execute(script)
            except Exception as e:  # noqa: BLE001
                raise DBError(f"Schema नहीं बनी ({path.name}): {e}") from e

    # ---------- inserts ----------
    def _count_changes_sqlite(self, fn) -> int:
        before = self.conn.total_changes
        fn()
        return self.conn.total_changes - before

    def insert_candles(self, rows: list[tuple]) -> tuple[int, int]:
        """rows: (symbol, tf, bar_time, ts, o, h, l, c, tick_vol, spread, real_vol)
        लौटाता है (नई rows, duplicate जो छोड़ी गईं)"""
        if not rows:
            return 0, 0
        sql = (
            "INSERT INTO candles (symbol,timeframe,bar_time,ts,open,high,low,close,tick_volume,spread,real_volume) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (symbol,timeframe,bar_time) DO NOTHING"
        )
        inserted = self._insert_counting(sql, rows)
        return inserted, len(rows) - inserted

    def insert_ticks(self, rows: list[tuple]) -> int:
        """rows: (symbol, time_msc, ts, bid, ask, last, volume, volume_real, flags, spread_points)"""
        if not rows:
            return 0
        sql = (
            "INSERT INTO raw_ticks (symbol,time_msc,ts,bid,ask,last,volume,volume_real,flags,spread_points) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
        )
        return self._insert_counting(sql, rows)

    def _insert_counting(self, sql: str, rows: list[tuple]) -> int:
        if self.backend == "sqlite":
            return self._count_changes_sqlite(lambda: self.executemany(sql, rows))
        # postgres: executemany का rowcount भरोसेमंद नहीं, इसलिए पहले-बाद गिनती नहीं — एक-एक statement का जोड़
        try:
            total = 0
            with self.conn.transaction():
                with self.conn.cursor() as cur:
                    for r in rows:
                        cur.execute(sql, self._params(r))
                        total += max(cur.rowcount, 0)
            return total
        except Exception as e:  # noqa: BLE001
            raise DBError(str(e)) from e

    def health(self, component: str, status: str, message: str) -> None:
        self.execute(
            "INSERT INTO collector_health (ts,component,status,message) VALUES (%s,%s,%s,%s)",
            (_now(), component, status, message[:2000]),
        )

    def save_specs(self, spec: dict) -> bool:
        """specs बदली हों तभी नई row। True = नई row बनी।"""
        cols = list(spec.keys())
        sql = (
            f"INSERT INTO symbol_specs ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
            "ON CONFLICT (symbol, spec_hash) DO NOTHING"
        )
        return self._insert_counting(sql, [tuple(spec[c] for c in cols)]) > 0

    def upsert_gap(self, symbol: str, tf: str, start: int, end: int, missing: int, kind: str) -> None:
        if self.backend == "sqlite":
            sql = (
                "INSERT INTO data_gaps (symbol,timeframe,gap_start,gap_end,missing_bars,kind,detected_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (symbol,timeframe,gap_start) DO UPDATE SET "
                "gap_end=excluded.gap_end, missing_bars=excluded.missing_bars, kind=excluded.kind"
            )
        else:
            sql = (
                "INSERT INTO data_gaps (symbol,timeframe,gap_start,gap_end,missing_bars,kind,detected_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (symbol,timeframe,gap_start) DO UPDATE SET "
                "gap_end=EXCLUDED.gap_end, missing_bars=EXCLUDED.missing_bars, kind=EXCLUDED.kind"
            )
        self.execute(sql, (symbol, tf, start, end, missing, kind, _now()))

    def delete_gaps_closed(self, symbol: str, tf: str, start_from: int) -> None:
        """दोबारा जाँच से पहले पुराने 'missing' gaps हटाओ (जो भर गए वो दोबारा नहीं दिखेंगे)।"""
        self.execute(
            "DELETE FROM data_gaps WHERE symbol=%s AND timeframe=%s AND gap_start>=%s AND kind IN ('missing','no_broker_data')",
            (symbol, tf, start_from),
        )

    # ---------- reads ----------
    def last_bar_time(self, symbol: str, tf: str) -> int | None:
        return self.scalar("SELECT MAX(bar_time) FROM candles WHERE symbol=%s AND timeframe=%s", (symbol, tf))

    def last_tick_msc(self, symbol: str) -> int | None:
        return self.scalar("SELECT MAX(time_msc) FROM raw_ticks WHERE symbol=%s", (symbol,))

    def bar_times(self, symbol: str, tf: str, since: int) -> list[int]:
        rows = self.query(
            "SELECT bar_time FROM candles WHERE symbol=%s AND timeframe=%s AND bar_time>=%s ORDER BY bar_time",
            (symbol, tf, since),
        )
        return [int(r[0]) for r in rows]

    def tick_count_between(self, symbol: str, from_msc: int, to_msc: int) -> int:
        return int(
            self.scalar(
                "SELECT COUNT(*) FROM raw_ticks WHERE symbol=%s AND time_msc>%s AND time_msc<%s",
                (symbol, from_msc, to_msc),
            )
            or 0
        )

    def duplicate_candles(self) -> int:
        return int(
            self.scalar(
                "SELECT COUNT(*) FROM (SELECT symbol,timeframe,bar_time FROM candles "
                "GROUP BY symbol,timeframe,bar_time HAVING COUNT(*)>1) d"
            )
            or 0
        )

    def duplicate_ticks(self, symbol: str, since_msc: int) -> int:
        return int(
            self.scalar(
                "SELECT COUNT(*) FROM (SELECT time_msc,bid,ask,flags FROM raw_ticks WHERE symbol=%s AND time_msc>=%s "
                "GROUP BY time_msc,bid,ask,flags HAVING COUNT(*)>1) d",
                (symbol, since_msc),
            )
            or 0
        )

    # ---------- v0.2.0: account / risk ----------
    def get_setting(self, key: str) -> str | None:
        return self.scalar("SELECT value FROM system_settings WHERE key=%s", (key,))

    def set_setting(self, key: str, value: str) -> None:
        if self.backend == "sqlite":
            sql = ("INSERT INTO system_settings (key,value,updated_at) VALUES (%s,%s,%s) "
                   "ON CONFLICT (key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at")
        else:
            sql = ("INSERT INTO system_settings (key,value,updated_at) VALUES (%s,%s,%s) "
                   "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=EXCLUDED.updated_at")
        self.execute(sql, (key, value, _now()))

    def get_day(self, last4: str, server_day: str) -> tuple | None:
        rows = self.query(
            "SELECT start_equity, start_balance, partial FROM account_days WHERE account_last4=%s AND server_day=%s",
            (last4, server_day),
        )
        return rows[0] if rows else None

    def add_day(self, last4: str, server_day: str, start_equity: float, start_balance: float, partial: bool) -> None:
        self.execute(
            "INSERT INTO account_days (account_last4,server_day,start_equity,start_balance,first_seen_utc,partial) "
            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (account_last4,server_day) DO NOTHING",
            (last4, server_day, start_equity, start_balance, _now(), 1 if partial else 0),
        )

    def save_snapshot(self, snap: dict) -> None:
        cols = ["ts", "account_last4", "balance", "equity", "margin", "free_margin", "margin_level", "floating_pl",
                "positions_all", "positions_own", "lots_own", "day_start_equity", "start_balance",
                "daily_loss_pct", "drawdown_pct", "risk_state", "source"]
        self.execute(
            f"INSERT INTO account_snapshots ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))})",
            tuple(snap.get(c) for c in cols),
        )

    def equity_series(self, last4: str, since: datetime) -> list[tuple[str, float]]:
        rows = self.query(
            "SELECT ts, equity FROM account_snapshots WHERE account_last4=%s AND ts>=%s ORDER BY ts",
            (last4, since),
        )
        return [(str(r[0]), float(r[1])) for r in rows]

    def add_risk_log(self, equity: float, balance: float, daily_pct: float, dd_pct: float, status: str, msg: str) -> None:
        self.execute(
            "INSERT INTO risk_logs (ts,equity,balance,daily_loss_pct,drawdown_pct,risk_status,message) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (_now(), equity, balance, daily_pct, dd_pct, status, msg[:2000]),
        )

    def purge_old_snapshots(self, keep_days: int) -> int:
        cutoff = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - keep_days * 86400, timezone.utc)
        return self.execute("DELETE FROM account_snapshots WHERE ts<%s", (cutoff,))

    def purge_old_ticks(self, symbol: str, keep_days: int, now_utc: float) -> int:
        cutoff = int((now_utc - keep_days * 86400) * 1000)
        return self.execute("DELETE FROM raw_ticks WHERE symbol=%s AND time_msc<%s", (symbol, cutoff))
