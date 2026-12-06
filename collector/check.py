"""Install के बाद एक बार की जाँच — `python -m collector.check`

Database बनाता है, MT5 से जुड़ता है, account/symbol/specs दिखाता है। कोई order नहीं।
"""
from __future__ import annotations

import sys

from .config import load_settings
from .db import Database
from .mt5_link import MT5Link


def main() -> int:
    s = load_settings()
    s.ensure_dirs()
    print(f"Database: {s.db_backend} …", end=" ")
    db = Database(s)
    db.connect()
    db.init_schema()
    print("OK (10 tables + data_gaps)")
    link = MT5Link(s)
    try:
        link.connect()
    except Exception as e:  # noqa: BLE001
        print(f"MT5: FAIL — {e}")
        return 1
    spec = link.specs()
    db.save_specs(spec)
    tick = link.mt5.symbol_info_tick(link.symbol)
    print(f"MT5: OK — account …{link.account_last4} ({link.account_type}), server {spec['account_server']}")
    print(f"Symbol: {link.symbol} · bid {getattr(tick, 'bid', '-')} ask {getattr(tick, 'ask', '-')}")
    print(f"Specs: digits {spec['digits']} · point {spec['point']} · tick value {spec['tick_value']} "
          f"{spec['account_currency']} · contract {spec['contract_size']} · lot {spec['volume_min']}–{spec['volume_max']} "
          f"step {spec['volume_step']}")
    print(f"Server time offset: {link.offset_sec // 60:+d} मिनट (UTC से)")
    link.shutdown()
    db.close()
    print("CHECK_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
