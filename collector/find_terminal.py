"""चल रहे MT5 terminals में से वो ढूँढो जिसमें ACCOUNT_SUFFIX वाला account login है।

python -m collector.find_terminal "C:\\Program Files\\Exness MT5\\terminal64.exe" "..."
सिर्फ़ पढ़ता है — account नहीं बदलता, login नहीं करता। मिला path आख़िरी line में
FOUND=<path> के रूप में छपता है (installer इसे .env में डालता है)।
"""
from __future__ import annotations

import sys

from .config import load_settings
from .mt5_link import load_mt5

MODES = {0: "demo", 1: "contest", 2: "real"}


def main(paths: list[str]) -> int:
    s = load_settings()
    mt5 = load_mt5()
    found = None
    for p in paths:
        ok = mt5.initialize(path=p, timeout=30000)
        if not ok:
            print(f"  - {p}: जुड़ा नहीं {mt5.last_error()}")
            continue
        ai = mt5.account_info()
        if ai is not None:
            login = str(ai.login)
            kind = MODES.get(ai.trade_mode, str(ai.trade_mode))
            match = login.endswith(s.account_suffix)
            print(f"  - {p}: account …{login[-4:]} ({kind}, {ai.server}) {'← यही' if match else ''}")
            if match and found is None:
                found = p
        mt5.shutdown()
    if found:
        print(f"FOUND={found}")
        return 0
    print(f"NOT_FOUND: …{s.account_suffix} वाला terminal चालू नहीं मिला")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
