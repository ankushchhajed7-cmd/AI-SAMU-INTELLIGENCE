"""EA ↔ Python bridge (v0.2.0) — MT5 के Common\\Files\\AISamu folder की दो छोटी files से।

  EA     लिखता है:  ea_status_<last4>.json     (हर 5 सेकंड: equity, risk state, guard, spread …)
  Python लिखता है:  py_heartbeat_<last4>.json  (हर account cycle: "Python ज़िंदा है")

दोनों तरफ़ से सिर्फ़ जानकारी — इस phase में कोई trade command नहीं जाता।
Common folder = %APPDATA%\\MetaQuotes\\Terminal\\Common\\Files (उसी Windows user का, जिसमें MT5 चलता है)।
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

SUBDIR = "AISamu"


def status_dir(setting: str) -> Path | None:
    if setting and setting.lower() != "auto":
        return Path(setting)
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "MetaQuotes" / "Terminal" / "Common" / "Files" / SUBDIR


def read_ea_status(folder: Path | None, last4: str, now: float | None = None) -> dict | None:
    """EA की status file पढ़ो। न मिले / टूटी हो → None। मिले तो 'age_sec' जोड़कर लौटाओ।"""
    if folder is None:
        return None
    path = folder / f"ea_status_{last4}.json"
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    try:
        data = json.loads(raw.decode("utf-8-sig", errors="replace").strip("\x00 \r\n\t"))
    except ValueError:
        return None   # EA उसी पल लिख रहा था — अगली बार
    if not isinstance(data, dict) or "ts_gmt" not in data:
        return None
    now = time.time() if now is None else now
    try:
        data["age_sec"] = max(0, int(now - float(data["ts_gmt"])))
    except (TypeError, ValueError):
        return None
    return data


def ea_is_fresh(ea: dict | None, stale_sec: int) -> bool:
    return bool(ea) and ea.get("age_sec", 10 ** 9) <= stale_sec


def write_py_heartbeat(folder: Path | None, last4: str, payload: dict) -> bool:
    """EA को बताओ कि Python चल रहा है। Fail हो (folder नहीं / EA ने file खोली हुई) → False, कोई error नहीं।"""
    if folder is None:
        return False
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"py_heartbeat_{last4}.json"
        tmp = folder / f"py_heartbeat_{last4}.tmp"
        body = dict(payload)
        body["ts_gmt"] = int(time.time())
        tmp.write_text(json.dumps(body, ensure_ascii=True), encoding="ascii")
        os.replace(tmp, path)
        return True
    except OSError:
        return False
