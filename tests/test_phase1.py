"""Phase 1 tests — `python -m pytest -q tests` (Windows पर भी, Linux पर भी)"""
import json
import time
from datetime import datetime, timezone

import pytest

from collector import readonly_guard
from collector.acceptance import code_has_no_orders
from collector.db import Database
from collector.main import Collector
from collector.mt5_link import AccountMismatch, MT5Link
from collector.timeutil import TF_SECONDS, detect_offset_sec, is_gold_market_closed
from collector.validator import classify_gap, find_gaps
from conftest import WEDNESDAY
from fake_mt5 import FakeMT5


def ts(y, m, d, h=0, mi=0):
    return int(datetime(y, m, d, h, mi, tzinfo=timezone.utc).timestamp())


# ---------------- basics ----------------
def test_clock_is_wednesday():
    assert datetime.fromtimestamp(WEDNESDAY, timezone.utc).strftime("%a %H:%M") == "Wed 10:00"


def test_offset_detection():
    now = 1_800_000_000.0
    assert detect_offset_sec(now + 7200 + 3, now) == 7200
    assert detect_offset_sec(now + 2, now) == 0
    assert detect_offset_sec(now - 3600 * 5, now) is None or detect_offset_sec(now - 3600 * 5, now) == -18000
    assert detect_offset_sec(now + 7200 + 600, now) is None  # tick पुराना/अजीब → भरोसा नहीं


def test_market_closed_weekend():
    assert is_gold_market_closed(ts(2026, 12, 5, 12))      # शनिवार
    assert is_gold_market_closed(ts(2026, 12, 4, 21, 30))  # शुक्रवार रात
    assert not is_gold_market_closed(ts(2026, 12, 2, 10))  # बुधवार


def test_gap_classification():
    m1 = TF_SECONDS["M1"]
    assert classify_gap(ts(2026, 12, 4, 20, 58), ts(2026, 12, 6, 23, 0), m1) == "weekend"
    assert classify_gap(ts(2026, 12, 2, 20, 59), ts(2026, 12, 2, 22, 0), m1) == "daily_break"
    assert classify_gap(ts(2026, 12, 2, 10, 0), ts(2026, 12, 2, 10, 5), m1) == "candidate"
    assert find_gaps([0, 60, 120, 300], 60) == [(120, 300, 2)]


# ---------------- read-only ----------------
def test_readonly_guard_blocks_orders():
    fake = FakeMT5()
    readonly_guard.install(fake)
    with pytest.raises(readonly_guard.ReadOnlyViolation):
        fake.order_send({"action": 1})
    assert fake.orders_sent == 0
    assert readonly_guard.attempts >= 1
    readonly_guard.attempts = 0  # बाकी tests के लिए counter साफ़


def test_source_has_no_order_calls():
    ok, msg = code_has_no_orders()
    assert ok, msg


# ---------------- account checks ----------------
def test_wrong_account_suffix_refused(settings, clock):
    link = MT5Link(settings, FakeMT5(login=51231234))
    with pytest.raises(AccountMismatch):
        link.connect()


def test_real_account_refused(settings, clock):
    link = MT5Link(settings, FakeMT5(trade_mode=2))
    with pytest.raises(AccountMismatch):
        link.connect()


def test_demo_account_ok_and_symbol_auto(settings, clock):
    link = MT5Link(settings, FakeMT5())
    link.connect()
    assert link.symbol == "XAUUSDm"
    assert link.account_type == "demo" and link.account_last4 == "8433"
    assert link.offset_sec == 7200


# ---------------- database ----------------
def test_duplicate_candles_rejected(settings):
    db = Database(settings)
    db.connect()
    db.init_schema()
    t = ts(2026, 12, 2, 10)
    row = ("XAUUSDm", "M1", t, datetime.fromtimestamp(t, timezone.utc), 1, 2, 0.5, 1.5, 10, 160, 0)
    assert db.insert_candles([row]) == (1, 0)
    assert db.insert_candles([row, row]) == (0, 2)
    assert db.duplicate_candles() == 0
    db.init_schema()  # दोबारा चलाना सुरक्षित
    db.close()


# ---------------- end to end ----------------
def run_collector(settings, fake, seconds):
    c = Collector(settings, mt5_module=fake)
    c.run(max_seconds=seconds)
    return c


def test_end_to_end_collect_validate_recover(settings, clock):
    fake = FakeMT5()
    run_collector(settings, fake, 4)
    db = Database(settings)
    db.connect()
    sym = "XAUUSDm"
    for tf in ("M1", "M5", "M15", "H1"):
        assert db.scalar("SELECT COUNT(*) FROM candles WHERE timeframe=%s", (tf,)) > 0, tf
    m1 = db.scalar("SELECT COUNT(*) FROM candles WHERE timeframe='M1'")
    assert m1 > 2000  # 2 दिन के M1
    ticks = db.scalar("SELECT COUNT(*) FROM raw_ticks")
    assert ticks >= 600  # पहले 10 मिनट + live
    assert db.duplicate_candles() == 0 and db.duplicate_ticks(sym, 0) == 0
    # UTC conversion: आख़िरी M1 candle अभी से 2 मिनट के अंदर (offset +2h घटा है)
    assert time.time() - db.last_bar_time(sym, "M1") < 180
    # forming candle save नहीं हुआ
    assert db.last_bar_time(sym, "M1") + 60 <= time.time() + 1
    spec_rows = db.scalar("SELECT COUNT(*) FROM symbol_specs")
    assert spec_rows == 1
    status = json.loads((settings.data_dir / "status.json").read_text(encoding="utf-8"))
    assert status["symbol"] == sym and status["orders_blocked"] == 0
    assert fake.orders_sent == 0

    # --- restart test: 10 मिनट के ticks + कुछ candles गायब कर दो, फिर collector चलाओ ---
    cut = int((time.time() - 600) * 1000)
    db.execute("DELETE FROM raw_ticks WHERE time_msc>%s", (cut,))
    last_m1 = db.last_bar_time(sym, "M1")
    db.execute("DELETE FROM candles WHERE timeframe='M1' AND bar_time>%s", (last_m1 - 300,))
    run_collector(settings, fake, 3)
    rec = db.scalar("SELECT COUNT(*) FROM collector_health WHERE component='recovery'")
    assert rec >= 1
    assert db.scalar("SELECT COUNT(*) FROM raw_ticks WHERE time_msc>%s", (cut,)) >= 550
    assert db.last_bar_time(sym, "M1") >= last_m1

    # --- validator: बीच के 3 M1 candles हटाओ → MT5 से "recovered" ---
    mid = ts(2026, 12, 1, 14, 0)
    db.execute("DELETE FROM candles WHERE timeframe='M1' AND bar_time IN (%s,%s,%s)", (mid, mid + 60, mid + 120))
    from collector.validator import validate_candles

    link = MT5Link(settings, fake)
    link.connect()
    s1 = validate_candles(link, db, ["M1"])
    assert s1["M1"]["recovered"] == 1 and s1["M1"]["missing"] == 0
    assert db.scalar("SELECT COUNT(*) FROM candles WHERE timeframe='M1' AND bar_time=%s", (mid + 60,)) == 1

    # --- असली missing: ticks हमारे पास हैं, candle नहीं, और broker भी नहीं दे रहा ---
    recent = (db.last_bar_time(sym, "M1") // 60) * 60 - 240
    db.execute("DELETE FROM candles WHERE timeframe='M1' AND bar_time=%s", (recent,))
    fake.drop_server_bars.add(recent + fake.offset_sec)
    s2 = validate_candles(link, db, ["M1"])
    assert s2["M1"]["missing"] == 1
    db.close()


def test_broker_disconnect_then_recover(settings, clock):
    fake = FakeMT5()
    c = Collector(settings, mt5_module=fake)
    c.run(max_seconds=2)
    fake.broker_connected = False
    c.stop = False
    c.run(max_seconds=2)
    fake.broker_connected = True
    c.stop = False
    c.run(max_seconds=3)
    db = Database(settings)
    db.connect()
    assert db.scalar("SELECT COUNT(*) FROM collector_health WHERE component='mt5' AND status='WARN'") >= 1
    assert db.scalar("SELECT COUNT(*) FROM collector_health WHERE component='recovery'") >= 1
    db.close()


def test_report_and_acceptance_run(settings, clock, capsys):
    run_collector(settings, FakeMT5(), 3)
    from collector.report import build_report

    db = Database(settings)
    db.connect()
    text = build_report(db, settings)
    assert "XAUUSDm" in text and "Duplicate candles: 0" in text
    db.close()
    from collector import acceptance

    rc = acceptance.run()
    out = capsys.readouterr().out
    assert "✅ 1. Account demo" in out and "✅ 4. Duplicate = 0" in out and "✅ 8. 0 order" in out
    assert rc == 1  # 5 दिन का data अभी नहीं — PASS नहीं होना चाहिए
