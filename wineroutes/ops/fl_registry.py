"""Load Florida wholesale license names into the distributors registry."""
from __future__ import annotations

import uuid
from pathlib import Path

from wineroutes.normalize.names import canonicalize_org, normalize_name
from wineroutes.paths import FL_GOV_LIST, FL_NEW_LIST


def _read_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    names = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        name = line.strip()
        if name and not name.startswith("#"):
            names.append(name)
    return names


def ingest_fl_gov_lists(conn, paths: list[Path] | None = None) -> dict:
    """Insert FL distributor identity rows. Does not attach producers."""
    files = paths or [FL_GOV_LIST, FL_NEW_LIST]
    added = 0
    skipped = 0
    seen = set()
    for path in files:
        for raw in _read_names(path):
            name = canonicalize_org(raw.title() if raw.isupper() else raw, "distributor", state="FL")
            # Keep original casing for unknowns; title-case ALL-CAPS gov list
            if raw.isupper() and name == (raw.title() if raw.isupper() else raw):
                name = raw.title()
            key = normalize_name(name)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            existing = conn.execute(
                "SELECT distributor_id FROM distributors WHERE LOWER(distributor_name)=? AND state='FL'",
                (key,),
            ).fetchone()
            if existing:
                skipped += 1
                continue
            conn.execute(
                "INSERT INTO distributors (distributor_id, distributor_name, state) VALUES (?,?,?)",
                (str(uuid.uuid4()), name, "FL"),
            )
            added += 1
    conn.commit()
    return {"added": added, "skipped": skipped, "files": [str(p) for p in files]}


def fl_distributors_without_producers(conn, limit: int = 50) -> list[str]:
    rows = conn.execute(
        """
        SELECT z.distributor_name
        FROM distributors z
        WHERE z.state='FL'
          AND NOT EXISTS (
              SELECT 1 FROM distributions d
              WHERE d.state='FL' AND d.distributor_name = z.distributor_name
          )
        ORDER BY z.distributor_name
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [r[0] for r in rows]
