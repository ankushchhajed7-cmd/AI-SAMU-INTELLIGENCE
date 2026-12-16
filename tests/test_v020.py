"""v0.2.0 tests — account निगरानी, risk हिसाब, EA bridge, फ़ोन push।  `python -m pytest -q tests`"""
import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from collector import riskcalc
from collector.account import AccountMonitor
from collector.db import Database
from collector.ea_link import read_ea_status, status_dir, write_py_heartbeat
from collector.main import Collector
from collector.mt5_link import MT5Link
from collector.publisher import Publisher, build_payload
from fake_mt5 import FakeMT5


def deal(t, profit, typ=0, entry=1, magic=0, swap=0.0, commission=0.0, fee=0.0):
    return SimpleNamespace(time=int(t), profit=profit, type=typ, entry=entry, magic=magic,
                           swap=swap, commission=commission, fee=fee)


# ---------------- riskcalc (pure) ----------------
def test_pct_loss_and_floor():
    assert riskcalc.pct_loss(10000, 9700) == pytest.approx(3.0)
    assert riskcalc.pct_loss(10000, 10300) == 0.0          # profit में loss 0
    assert riskcalc.pct_loss(0, 9000) == 0.0               # reference नहीं → 0 (crash नहीं)
    assert riskcalc.floor_equity(10000, 5) == pytest.approx(9500)


def test_risk_state_order_and_limits():
    rs = riskcalc.risk_state
    assert rs(0.0, 0.0, 3, 5) == "OK"
    assert rs(2.4, 0.0, 3, 5) == "WARN"                    # 3% का 80%
    assert rs(0.0, 4.0, 3, 5) == "WARN"                    # 5% का 80%
    assert rs(3.0, 0.0, 3, 5) == "DAILY_STOP"              # ठीक 3% पर रुकना
    assert rs(0.5, 0.0, 3, 5, daily_stopped_today=True) == "DAILY_STOP"   # आज के लिए latched
    assert rs(3.5, 5.0, 3, 5) == "MAXDD_STOP"              # DD, daily से ज़्यादा गंभीर
    assert rs(0.0, 0.0, 3, 5, halt=1) == "MAXDD_STOP"      # RESET तक रुका
    assert rs(9.0, 9.0, 3, 5, halt=2) == "EMERGENCY"
    assert riskcalc.allows_new_trades("WARN") and not riskcalc.allows_new_trades("DAILY_STOP")
    assert not riskcalc.allows_new_trades("OK", paused=True)


def test_period_starts_and_server_day():
    wed = datetime(2026, 12, 16, 14, 30, tzinfo=timezone.utc).timestamp()   # बुधवार (server time)
    st = riskcalc.period_starts(wed)
    assert datetime.fromtimestamp(st["day"], timezone.utc) == datetime(2026, 12, 16, tzinfo=timezone.utc)
    assert datetime.fromtimestamp(st["week"], timezone.utc) == datetime(2026, 12, 14, tzinfo=timezone.utc)  # सोमवार
    assert datetime.fromtimestamp(st["month"], timezone.utc) == datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert riskcalc.server_day(wed) == "2026-12-16"


def test_realized_pl_ignores_deposits_and_filters_magic():
    t0 = 1_000_000
    deals = [
        deal(t0 + 10, 50.0, magic=26121601, swap=-2.0, commission=-1.0),   # अपना, बंद (+47)
        deal(t0 + 20, -30.0, magic=999),                                    # किसी और का (−30)
        deal(t0 + 30, 0.0, entry=0, magic=26121601),                        # खुला (IN) — गिनती में बंद नहीं
        deal(t0 + 40, 5000.0, typ=2, entry=0),                              # जमा — P/L नहीं
        deal(t0 - 10, 999.0),                                               # पहले का — बाहर
    ]
    allp = riskcalc.realized_pl(deals, t0)
    assert allp == {"pl": 17.0, "closed": 2, "wins": 1, "losses": 1}
    own = riskcalc.realized_pl(deals, t0, (26121600, 26121699))
    assert own["pl"] == 47.0 and own["closed"] == 1


def test_cent_currency_and_downsample():
    assert riskcalc.is_cent_currency("USC") and riskcalc.is_cent_currency("usc")
    assert not riskcalc.is_cent_currency("USD")
    pts = [(str(i), float(i)) for i in range(200)]
    ds = riskcalc.downsample(pts, 48)
    assert len(ds) == 48 and ds[0] == 0.0 and ds[-1] == 199.0
    assert riskcalc.downsample(pts[:5], 48) == [0.0, 1.0, 2.0, 3.0, 4.0]


# ---------------- AccountMonitor ----------------
def make_monitor(settings, fake=None):
    fake = fake or FakeMT5(symbol="XAUUSDc")
    db = Database(settings)
    db.connect()
    db.init_schema()
    link = MT5Link(settings, fake)
    link.connect()
    return AccountMonitor(settings, db, link), fake, db


def test_monitor_python_fallback_daily_and_dd(settings, clock):
    mon, fake, db = make_monitor(settings)
    s = mon.poll()
    assert s["source"] == "python" and s["risk_state"] == "OK"
    assert s["start_balance"] == 10000.0 and s["day_start_equity"] == 10000.0 and s["day_partial"] is True
    assert s["cent"] is True and s["currency"] == "USC"
    assert db.get_setting("start_balance_8433") == "10000.00"           # auto start balance याद रहा

    fake.equity = 9750.0                                                  # 2.5% नीचे → WARN
    assert mon.poll()["risk_state"] == "WARN"
    fake.equity = 9700.0                                                  # 3% → DAILY_STOP
    s = mon.poll()
    assert s["risk_state"] == "DAILY_STOP" and s["allow_new"] is False
    assert s["daily_loss_pct"] == pytest.approx(3.0)
    fake.equity = 9500.0                                                  # 5% → MAXDD_STOP
    s = mon.poll()
    assert s["risk_state"] == "MAXDD_STOP" and s["floor_equity"] == 9500.0
    states = [r[0] for r in db.query("SELECT risk_status FROM risk_logs ORDER BY id")]
    assert states == ["WARN", "DAILY_STOP", "MAXDD_STOP"]
    assert db.scalar("SELECT COUNT(*) FROM account_snapshots") >= 1
    db.close()


def test_monitor_new_server_day_resets_day_start(settings, clock):
    mon, fake, db = make_monitor(settings)
    mon.poll()
    fake.equity = 9800.0
    assert mon.poll()["daily_loss_pct"] == pytest.approx(2.0)
    clock["shift"] += 86400                                               # अगला दिन
    s = mon.poll()
    assert s["day_start_equity"] == 9800.0 and s["daily_loss_pct"] == 0.0
    assert s["day_partial"] is False                                      # पूरा दिन देखा
    assert s["drawdown_pct"] == pytest.approx(2.0)                        # DD start balance से, दिन से नहीं
    db.close()


def test_monitor_uses_fresh_ea_status_and_ignores_stale(settings, clock):
    mon, fake, db = make_monitor(settings)
    folder = status_dir(settings.ea_status_dir)
    folder.mkdir(parents=True, exist_ok=True)
    ea = {"v": "1.00", "login4": "8433", "ts_gmt": int(time.time()) - 3, "day_eq": 10100.0, "start_bal": 10000.0,
          "state": "DAILY_STOP", "allow_new": False, "paused": False, "halt": 0, "dl_lim": 3.0, "dd_lim": 5.0,
          "spread": 160, "sym": "XAUUSDc", "py_age": 4}
    (folder / "ea_status_8433.json").write_text(json.dumps(ea), encoding="ascii")
    fake.equity = 9797.0
    s = mon.poll()
    assert s["source"] == "ea" and s["risk_state"] == "DAILY_STOP" and s["day_start_equity"] == 10100.0
    assert s["daily_loss_pct"] == pytest.approx(3.0)
    assert s["ea"]["ok"] and s["ea"]["spread"] == 160
    # Python ने EA के लिए heartbeat लिखा
    hb = json.loads((folder / "py_heartbeat_8433.json").read_text(encoding="ascii"))
    assert hb["state"] == "DAILY_STOP" and abs(hb["ts_gmt"] - time.time()) < 5
    # 5 मिनट पुरानी EA file → भरोसा नहीं, Python खुद गिनता है
    ea["ts_gmt"] = int(time.time()) - 300
    (folder / "ea_status_8433.json").write_text(json.dumps(ea), encoding="ascii")
    s = mon.poll()
    assert s["source"] == "python" and s["ea"]["ok"] is False
    db.close()


def test_ea_not_demo_state_is_shown(settings, clock):
    mon, fake, db = make_monitor(settings)
    folder = status_dir(settings.ea_status_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ea_status_8433.json").write_text(json.dumps(
        {"ts_gmt": int(time.time()), "state": "NOT_DEMO", "day_eq": 0, "start_bal": 0, "allow_new": False}), encoding="ascii")
    s = mon.poll()
    assert s["risk_state"] == "NOT_DEMO" and s["allow_new"] is False and s["source"] == "python"
    db.close()


def test_read_ea_status_tolerates_broken_file(tmp_path):
    assert read_ea_status(tmp_path, "8433") is None                     # file नहीं
    (tmp_path / "ea_status_8433.json").write_text('{"ts_gmt": 17', encoding="ascii")   # आधी लिखी
    assert read_ea_status(tmp_path, "8433") is None
    (tmp_path / "ea_status_8433.json").write_bytes(b'\xef\xbb\xbf{"ts_gmt": 100, "state": "OK"}\x00')
    st = read_ea_status(tmp_path, "8433", now=130)
    assert st["state"] == "OK" and st["age_sec"] == 30
    assert write_py_heartbeat(None, "8433", {}) is False                # folder नहीं → चुपचाप False


def test_positions_own_vs_others_and_pl(settings, clock):
    fake = FakeMT5(symbol="XAUUSDc")
    fake.positions = [SimpleNamespace(magic=26121605, volume=0.02, profit=-12.0, swap=0.0),
                      SimpleNamespace(magic=777, volume=0.10, profit=40.0, swap=-1.0)]
    now_srv = time.time() + fake.offset_sec
    fake.deals = [deal(now_srv - 60, 25.0, magic=26121605), deal(now_srv - 30, 5000.0, typ=2, entry=0)]
    mon, fake, db = make_monitor(settings, fake)
    s = mon.poll()
    assert s["positions_all"] == 2 and s["positions_own"] == 1 and s["lots_own"] == 0.02
    assert s["floating_pl"] == 27.0
    assert s["pl_day"] == 25.0 and s["pl_own_day"] == 25.0 and s["closed_day"] == 1
    db.close()


# ---------------- फ़ोन payload + Firebase push ----------------
def test_payload_shape(settings, clock):
    mon, fake, db = make_monitor(settings)
    snap = mon.poll()
    p = build_payload(settings, snap, {"symbol": "XAUUSDc"}, [10000.0, 9990.5])
    assert p["schema"] == 1 and p["mode"] == "READ_ONLY" and p["mt5"]["ok"] and p["mt5"]["acct"] == "8433"
    assert p["acct"]["eq"] == 10000.0 and p["acct"]["cur"] == "USC" and p["acct"]["cent"] is True
    assert p["risk"]["dl_lim"] == 3.0 and p["risk"]["dd_lim"] == 5.0 and p["risk"]["floor"] == 9500.0
    assert p["engines"] == {"ai": "PHASE_3", "fixed": "PHASE_2"} and p["eq24"] == [10000.0, 9990.5]
    assert "51238433" not in json.dumps(p)                              # पूरा account number कभी नहीं
    down = build_payload(settings, None, {"db": "sqlite"})
    assert down["mt5"] == {"ok": False} and down["vps"]["ok"] is True
    db.close()


class _Recorder(BaseHTTPRequestHandler):
    calls: list = []
    code = 200

    def do_PUT(self):  # noqa: N802
        n = int(self.headers.get("Content-Length", 0))
        _Recorder.calls.append((self.path, json.loads(self.rfile.read(n))))
        self.send_response(_Recorder.code)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_a):
        pass


@pytest.fixture
def fake_firebase():
    srv = HTTPServer(("127.0.0.1", 0), _Recorder)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    _Recorder.calls, _Recorder.code = [], 200
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_publisher_put_and_rules_error(settings, fake_firebase):
    settings.push_enabled, settings.fb_url, settings.fb_node = True, fake_firebase, "personalfx/aigold"
    pub = Publisher(settings)
    assert pub.push("8433", {"x": 1}) is True and pub.ok is True
    assert _Recorder.calls[-1] == ("/personalfx/aigold/8433.json", {"x": 1})
    _Recorder.code = 401
    assert pub.push("8433", {"x": 2}) is False and pub.ok is False
    assert "rules" in pub.last_error
    settings.push_enabled = False
    assert Publisher(settings).push("8433", {}) is False                # बंद हो तो कुछ नहीं भेजता


def test_collector_runs_account_and_push_end_to_end(settings, clock, fake_firebase):
    settings.push_enabled, settings.fb_url = True, fake_firebase
    fake = FakeMT5(symbol="XAUUSDc")
    c = Collector(settings, mt5_module=fake)
    c.run(max_seconds=4)
    db = Database(settings)
    db.connect()
    assert db.scalar("SELECT COUNT(*) FROM account_snapshots") >= 1
    assert db.scalar("SELECT MAX(version) FROM schema_version") == 2
    st = json.loads((settings.data_dir / "status.json").read_text(encoding="utf-8"))
    assert st["risk"]["risk_state"] == "OK" and st["phone_push"]["ok"] is True
    paths = {p for p, _ in _Recorder.calls}
    assert paths == {"/personalfx/aigold/8433.json"}
    last = _Recorder.calls[-1][1]
    assert last["mt5"]["ok"] and last["acct"]["eq"] == 10000.0
    assert fake.orders_sent == 0                                          # कोई order नहीं
    db.close()


def test_collector_tells_phone_when_mt5_down(settings, clock, fake_firebase):
    settings.push_enabled, settings.fb_url = True, fake_firebase
    fake = FakeMT5(symbol="XAUUSDc")
    fake.fail_init = True
    c = Collector(settings, mt5_module=fake)
    c.run(max_seconds=1)
    assert _Recorder.calls and _Recorder.calls[-1][1]["mt5"] == {"ok": False}


def test_defaults_match_user_rules(settings):
    assert settings.daily_loss_pct == 3.0 and settings.max_dd_pct == 5.0
    assert settings.fb_node == "personalfx/aigold" and settings.backup_keep == 2
