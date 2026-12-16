import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

# बुधवार 2 दिसंबर 2026, 10:00 UTC — market खुला (असली घड़ी weekend पर हो तब भी tests चलें)
WEDNESDAY = 1796205600.0


@pytest.fixture
def clock(monkeypatch):
    real = time.time
    t0 = real()
    state = {"shift": WEDNESDAY - t0}

    def fake_time():
        return real() + state["shift"]

    monkeypatch.setattr(time, "time", fake_time)
    return state


@pytest.fixture
def settings(tmp_path, monkeypatch):
    from collector.config import load_settings

    home = tmp_path / "AISamu"
    (home / "config").mkdir(parents=True)
    (home / "config" / ".env").write_text(
        "DB_BACKEND=sqlite\n"
        f"DB_PATH={home / 'data' / 'aisamu.db'}\n"
        "ACCOUNT_SUFFIX=8433\nREQUIRE_DEMO=true\nSYMBOL=auto\n"
        "HISTORY_DAYS_M1=2\nHISTORY_DAYS_OTHER=5\n"
        "TICK_POLL_SEC=0.2\nCANDLE_POLL_SEC=1\nVALIDATE_EVERY_MIN=1\nHEARTBEAT_SEC=1\n"
        "ACCOUNT_SEC=1\nSNAPSHOT_SAVE_SEC=1\nPUSH_ENABLED=false\nPUSH_SEC=1\n"
        f"EA_STATUS_DIR={home / 'common' / 'AISamu'}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AISAMU_HOME", str(home))
    s = load_settings()
    s.ensure_dirs()
    return s
