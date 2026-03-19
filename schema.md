# Database Schema — WineRoutes

The agent reads this file to understand how data is stored and queried. Do not deviate from this schema without updating this file first.

---

## SQLite Database

**Location**: `data/db/wineroutes.db`

The agent uses SQLite via Python's built-in `sqlite3` module. No external database required.

---

## Tables

### `producers`

The core table. One row per unique producer.

```sql
CREATE TABLE IF NOT EXISTS producers (
    producer_id       TEXT PRIMARY KEY,        -- UUID4
    producer_name     TEXT NOT NULL,           -- "Antinori", "Château Margaux"
    producer_name_alt TEXT,                    -- alternate spellings, comma-separated
    producer_country  TEXT,                    -- "Italy", "France"
    producer_region   TEXT,                    -- "Tuscany", "Bordeaux"
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now'))
);
```

### `importers`

One row per importer.

```sql
CREATE TABLE IF NOT EXISTS importers (
    importer_id       TEXT PRIMARY KEY,        -- UUID4
    importer_name     TEXT NOT NULL UNIQUE,    -- "Pasternak Wine Imports"
    importer_website  TEXT,
    national_coverage INTEGER DEFAULT 1,       -- 1 = all 50 states, 0 = regional
    notes             TEXT
);
```

### `distributions`

The linking table — maps producer → importer → distributor(s) per state.

```sql
CREATE TABLE IF NOT EXISTS distributions (
    dist_id           TEXT PRIMARY KEY,        -- UUID4
    producer_id       TEXT NOT NULL REFERENCES producers(producer_id),
    importer_id       TEXT REFERENCES importers(importer_id),
    state             TEXT NOT NULL,           -- "FL" or "NY"
    distributor_name  TEXT,                    -- "Southern Glazer's Wine & Spirits"
    distributor_website TEXT,
    confidence        TEXT DEFAULT 'medium',   -- "high", "medium", "low"
    source_url        TEXT,                    -- direct URL where this was found
    source_name       TEXT,                    -- source_id from sources.md
    last_verified     TEXT,                    -- ISO date "2026-03-19"
    needs_review      INTEGER DEFAULT 0,       -- 1 = flagged for human review
    notes             TEXT,
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    UNIQUE(producer_id, state)                 -- one distribution record per producer per state
);
```

### `scrape_log`

Tracks every scrape cycle for auditability.

```sql
CREATE TABLE IF NOT EXISTS scrape_log (
    log_id            TEXT PRIMARY KEY,
    source_id         TEXT NOT NULL,           -- matches source_id in sources.md
    run_timestamp     TEXT DEFAULT (datetime('now')),
    records_found     INTEGER DEFAULT 0,
    records_added     INTEGER DEFAULT 0,
    records_updated   INTEGER DEFAULT 0,
    records_skipped   INTEGER DEFAULT 0,
    coverage_score    REAL,                    -- % of producers with full FL+NY data
    errors            TEXT,                    -- JSON array of error strings
    notes             TEXT
);
```

---

## Key Queries the Agent Uses

### Check current coverage score
```sql
SELECT 
    ROUND(
        100.0 * COUNT(CASE WHEN fl.dist_id IS NOT NULL AND ny.dist_id IS NOT NULL THEN 1 END) 
        / COUNT(*), 2
    ) as coverage_score
FROM producers p
LEFT JOIN distributions fl ON fl.producer_id = p.producer_id AND fl.state = 'FL'
LEFT JOIN distributions ny ON ny.dist_id = ny.dist_id AND ny.state = 'NY';
```

### Find producers missing FL distribution
```sql
SELECT p.producer_name, i.importer_name
FROM producers p
LEFT JOIN distributions d ON d.producer_id = p.producer_id AND d.state = 'FL'
JOIN distributions ny ON ny.producer_id = p.producer_id AND ny.state = 'NY'
LEFT JOIN importers i ON i.importer_id = (
    SELECT importer_id FROM distributions WHERE producer_id = p.producer_id LIMIT 1
)
WHERE d.dist_id IS NULL;
```

### Find producers needing review
```sql
SELECT p.producer_name, d.state, d.notes, d.source_url
FROM distributions d
JOIN producers p ON p.producer_id = d.producer_id
WHERE d.needs_review = 1;
```

---

## JSON Export Format

After each cycle, `scraper.py` writes a fresh export to `data/processed/producers.json`. This is the file the app will eventually consume.

```json
[
  {
    "producer_id": "a1b2c3d4-...",
    "producer_name": "Antinori",
    "producer_country": "Italy",
    "producer_region": "Tuscany",
    "importer_name": "Pasternak Wine Imports",
    "fl": {
      "distributor": "Southern Glazer's Wine & Spirits",
      "confidence": "high",
      "last_verified": "2026-03-19"
    },
    "ny": {
      "distributor": "Winebow",
      "confidence": "high",
      "last_verified": "2026-03-19"
    }
  }
]
```

---

## Deduplication Rules

1. Match on `producer_name` (case-insensitive, stripped of accents via unidecode)
2. Also check `producer_name_alt` for alternate spellings
3. If a match is found, UPDATE the existing record — never INSERT a duplicate
4. If confidence of new data is higher than existing, overwrite. If lower, flag for review.
