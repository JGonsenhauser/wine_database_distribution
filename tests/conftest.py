import sqlite3

import pytest


SCHEMA = """
CREATE TABLE producers (
    producer_id TEXT PRIMARY KEY,
    producer_name TEXT NOT NULL,
    producer_name_alt TEXT,
    producer_country TEXT,
    producer_region TEXT,
    verified INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE importers (
    importer_id TEXT PRIMARY KEY,
    importer_name TEXT NOT NULL UNIQUE,
    importer_website TEXT,
    phone TEXT,
    email TEXT
);
CREATE TABLE distributors (
    distributor_id TEXT PRIMARY KEY,
    distributor_name TEXT NOT NULL,
    state TEXT NOT NULL,
    website TEXT,
    phone TEXT,
    UNIQUE(distributor_name, state)
);
CREATE TABLE distributions (
    dist_id TEXT PRIMARY KEY,
    producer_id TEXT NOT NULL REFERENCES producers(producer_id),
    importer_id TEXT REFERENCES importers(importer_id),
    state TEXT NOT NULL,
    distributor_name TEXT,
    confidence TEXT DEFAULT 'medium',
    source_url TEXT,
    source_name TEXT,
    last_verified TEXT,
    needs_review INTEGER DEFAULT 0,
    notes TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE(producer_id, state)
);
"""


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    yield c
    c.close()
