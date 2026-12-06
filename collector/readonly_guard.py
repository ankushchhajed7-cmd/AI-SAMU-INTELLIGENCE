"""Phase 1 READ-ONLY guard.

MT5 Python library के trading functions को यहीं बंद कर दिया जाता है। अगर कभी गलती से भी
कोई code order भेजने की कोशिश करे तो वह यहीं रुक जाएगा और error आएगा — order broker तक नहीं जाएगा।
"""
from __future__ import annotations

BLOCKED = ("order_send", "order_check")


class ReadOnlyViolation(RuntimeError):
    pass


attempts = 0


def install(mt5_module) -> None:
    def _blocked(name):
        def _fn(*_a, **_k):
            global attempts
            attempts += 1
            raise ReadOnlyViolation(f"Phase 1 read-only है: {name} बंद है")

        return _fn

    for name in BLOCKED:
        if hasattr(mt5_module, name):
            setattr(mt5_module, name, _blocked(name))
    mt5_module.__aisamu_readonly__ = True
