"""Timestamped SQLite backup before bulk writes."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from wineroutes.paths import BACKUP_DIR, DB_PATH, ensure_dirs


def backup_db(label: str = "auto", db_path: Path | None = None) -> Path:
    """Copy the live DB into data/db/backups/. Returns the backup path."""
    ensure_dirs()
    src = Path(db_path) if db_path else DB_PATH
    if not src.exists():
        raise FileNotFoundError(f"Database not found: {src}")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)[:40]
    dest = BACKUP_DIR / f"wineroutes_{safe_label}_{stamp}.db"
    shutil.copy2(src, dest)
    return dest
