"""रोज़ का database backup (data\\backups), आख़िरी BACKUP_KEEP रखे जाते हैं।"""
from __future__ import annotations

import logging
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings

log = logging.getLogger("aisamu")


def run_backup(settings: Settings) -> Path | None:
    folder = settings.data_dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    if settings.db_backend == "sqlite":
        target = folder / f"aisamu_{stamp}.db"
        src = sqlite3.connect(settings.db_path)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        pattern = "aisamu_*.db"
    else:
        exe = Path(settings.pg_bin) / "pg_dump.exe" if settings.pg_bin else Path("pg_dump")
        target = folder / f"aisamu_{stamp}.dump"
        res = subprocess.run([str(exe), "-Fc", "-f", str(target), "--dbname", settings.db_url],
                             capture_output=True, text=True, timeout=1800)
        if res.returncode != 0:
            log.error("pg_dump fail: %s", res.stderr[-500:])
            return None
        pattern = "aisamu_*.dump"
    keep = max(1, settings.backup_keep)
    old = sorted(folder.glob(pattern))[:-keep]
    for f in old:
        f.unlink(missing_ok=True)
    log.info("Backup बना: %s", target.name)
    return target
