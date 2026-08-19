"""Seed and apply entity aliases for producers / importers / distributors."""
from __future__ import annotations

import uuid

from wineroutes.normalize.names import DISTRIBUTOR_ALIASES, IMPORTER_ALIASES, normalize_name
from wineroutes.store.schema import ensure_schema

# Extra FL-facing aliases not in the runtime canonicalize map.
EXTRA_DISTRIBUTOR_ALIASES = {
    "ace wine and spirits llc": "ACE Wine and Spirits",
    "ace wine and spirits": "ACE Wine and Spirits",
    "allocated wine & spirits llc": "Allocated Wine and Spirits",
    "allocated wine and spirits": "Allocated Wine and Spirits",
    "florida wine company": "Florida Wine Company",
    "df rosati": "DF Rosati",
    "jb maverick of florida": "JB Maverick of Florida",
    "maverick beverage florida": "JB Maverick of Florida",
    "maverick beverage": "JB Maverick of Florida",
    "impero wine distributors south florida": "Impero Wine Distributors South Florida",
    "impero wine distributors": "Impero Wine Distributors South Florida",
    "flowstate": "FlowState",
    "flow state": "FlowState",
    "dialect imports": "Dialect Imports",
    "southern glazers of fl": "Southern Glazer's Wine & Spirits",
    "sgws": "Southern Glazer's Wine & Spirits",
}


def seed_aliases(conn) -> int:
    ensure_schema(conn)
    added = 0
    pairs = []
    for alias, canon in {**DISTRIBUTOR_ALIASES, **EXTRA_DISTRIBUTOR_ALIASES}.items():
        pairs.append(("distributor", canon, alias))
    for alias, canon in IMPORTER_ALIASES.items():
        pairs.append(("importer", canon, alias))
    for entity_type, canon, alias in pairs:
        norm = normalize_name(alias)
        existing = conn.execute(
            "SELECT alias_id FROM entity_aliases WHERE entity_type=? AND alias_norm=?",
            (entity_type, norm),
        ).fetchone()
        if existing:
            continue
        conn.execute(
            """INSERT INTO entity_aliases
               (alias_id, entity_type, canonical_id, canonical_name, alias_name, alias_norm)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid.uuid4()), entity_type, None, canon, alias, norm),
        )
        added += 1
    conn.commit()
    return added


def resolve_alias(conn, name: str, entity_type: str) -> str:
    if not name:
        return name
    row = conn.execute(
        "SELECT canonical_name FROM entity_aliases WHERE entity_type=? AND alias_norm=?",
        (entity_type, normalize_name(name)),
    ).fetchone()
    return row[0] if row else name
