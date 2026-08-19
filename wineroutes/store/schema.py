"""Ensure platform tables exist (aliases, etc.) without wiping live data."""

ALIAS_DDL = """
CREATE TABLE IF NOT EXISTS entity_aliases (
    alias_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    canonical_id TEXT,
    canonical_name TEXT NOT NULL,
    alias_name TEXT NOT NULL,
    alias_norm TEXT NOT NULL,
    UNIQUE(entity_type, alias_norm)
);
CREATE INDEX IF NOT EXISTS idx_entity_aliases_norm
    ON entity_aliases(entity_type, alias_norm);
"""


def ensure_schema(conn) -> None:
    conn.executescript(ALIAS_DDL)
    conn.commit()
