"""
scraper.py — WineRoutes Data Extraction Agent
The agent edits THIS file. program.md and schema.md are read-only context.

This is the equivalent of train.py in Karpathy's autoresearch — the single
editable file where all scraping logic, extraction patterns, and storage
routines live. The agent improves this file each cycle.

Usage:
    python scraper.py --source pasternak
    python scraper.py --source winebow
    python scraper.py --source ttb_cola --query "Antinori"
    python scraper.py --coverage   # print coverage score only
"""

import argparse
import json
import sqlite3
import uuid
import re
import time
import sys
import os
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

# ── Optional imports (install if missing) ────────────────────────────────────
try:
    import requests
    from bs4 import BeautifulSoup
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    print("WARNING: requests/beautifulsoup4 not installed. Run: pip install requests beautifulsoup4")

try:
    from unidecode import unidecode
    HAS_UNIDECODE = True
except ImportError:
    HAS_UNIDECODE = False
    def unidecode(s): return s  # fallback: no accent normalization


# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
DB_PATH = ROOT / "data" / "db" / "wineroutes.db"
PROCESSED_PATH = ROOT / "data" / "processed" / "producers.json"
LOG_PATH = ROOT / "logs" / "run.log"

# Ensure directories exist
for p in [DB_PATH.parent, PROCESSED_PATH.parent, LOG_PATH.parent]:
    p.mkdir(parents=True, exist_ok=True)


# ── Database setup ────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS producers (
            producer_id       TEXT PRIMARY KEY,
            producer_name     TEXT NOT NULL,
            producer_name_alt TEXT,
            producer_country  TEXT,
            producer_region   TEXT,
            created_at        TEXT DEFAULT (datetime('now')),
            updated_at        TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS importers (
            importer_id       TEXT PRIMARY KEY,
            importer_name     TEXT NOT NULL UNIQUE,
            importer_website  TEXT,
            national_coverage INTEGER DEFAULT 1,
            notes             TEXT
        );

        CREATE TABLE IF NOT EXISTS distributions (
            dist_id           TEXT PRIMARY KEY,
            producer_id       TEXT NOT NULL REFERENCES producers(producer_id),
            importer_id       TEXT REFERENCES importers(importer_id),
            state             TEXT NOT NULL,
            distributor_name  TEXT,
            distributor_website TEXT,
            confidence        TEXT DEFAULT 'medium',
            source_url        TEXT,
            source_name       TEXT,
            last_verified     TEXT,
            needs_review      INTEGER DEFAULT 0,
            notes             TEXT,
            created_at        TEXT DEFAULT (datetime('now')),
            updated_at        TEXT DEFAULT (datetime('now')),
            UNIQUE(producer_id, state)
        );

        CREATE TABLE IF NOT EXISTS scrape_log (
            log_id            TEXT PRIMARY KEY,
            source_id         TEXT NOT NULL,
            run_timestamp     TEXT DEFAULT (datetime('now')),
            records_found     INTEGER DEFAULT 0,
            records_added     INTEGER DEFAULT 0,
            records_updated   INTEGER DEFAULT 0,
            records_skipped   INTEGER DEFAULT 0,
            coverage_score    REAL,
            errors            TEXT,
            notes             TEXT
        );
    """)
    conn.commit()
    conn.close()


# ── Utility functions ─────────────────────────────────────────────────────────
def normalize_name(name: str) -> str:
    """Lowercase, strip accents, remove extra whitespace."""
    return unidecode(name).lower().strip()


def find_producer(conn, name: str):
    """Find an existing producer by name (case/accent insensitive)."""
    norm = normalize_name(name)
    row = conn.execute(
        "SELECT * FROM producers WHERE LOWER(producer_name) = ?", (norm,)
    ).fetchone()
    if row:
        return row
    # Check alt names
    all_producers = conn.execute("SELECT * FROM producers WHERE producer_name_alt IS NOT NULL").fetchall()
    for p in all_producers:
        alts = [normalize_name(a) for a in (p["producer_name_alt"] or "").split(",")]
        if norm in alts:
            return p
    return None


def upsert_producer(conn, name: str, country: str = None, region: str = None) -> str:
    """Insert or return existing producer. Returns producer_id."""
    existing = find_producer(conn, name)
    if existing:
        return existing["producer_id"]
    pid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
        (pid, name.strip(), country, region)
    )
    return pid


def upsert_importer(conn, name: str, website: str = None) -> str:
    """Insert or return existing importer. Returns importer_id."""
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?", (normalize_name(name),)).fetchone()
    if row:
        return row["importer_id"]
    iid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)",
        (iid, name.strip(), website)
    )
    return iid


def upsert_distribution(conn, producer_id: str, importer_id: str, state: str,
                         distributor_name: str, source_url: str, source_name: str,
                         confidence: str = "medium", notes: str = None) -> tuple:
    """
    Insert or update a distribution record.
    Returns (action, dist_id) where action is "added", "updated", or "skipped".
    """
    existing = conn.execute(
        "SELECT * FROM distributions WHERE producer_id = ? AND state = ?",
        (producer_id, state)
    ).fetchone()

    today = date.today().isoformat()

    confidence_rank = {"high": 3, "medium": 2, "low": 1}

    if existing:
        # Only update if new confidence is higher
        if confidence_rank.get(confidence, 0) > confidence_rank.get(existing["confidence"], 0):
            conn.execute("""
                UPDATE distributions
                SET importer_id=?, distributor_name=?, confidence=?, source_url=?,
                    source_name=?, last_verified=?, notes=?, updated_at=datetime('now')
                WHERE dist_id=?
            """, (importer_id, distributor_name, confidence, source_url, source_name, today, notes, existing["dist_id"]))
            return ("updated", existing["dist_id"])
        return ("skipped", existing["dist_id"])

    did = str(uuid.uuid4())
    conn.execute("""
        INSERT INTO distributions
        (dist_id, producer_id, importer_id, state, distributor_name,
         confidence, source_url, source_name, last_verified, notes)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (did, producer_id, importer_id, state, distributor_name,
          confidence, source_url, source_name, today, notes))
    return ("added", did)


# ── Coverage score ────────────────────────────────────────────────────────────
def get_coverage_score(conn) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    if total == 0:
        return {"total": 0, "fl_covered": 0, "ny_covered": 0, "both_covered": 0, "score": 0.0}

    fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
    ny = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]
    both = conn.execute("""
        SELECT COUNT(*) FROM (
            SELECT producer_id FROM distributions WHERE state='FL'
            INTERSECT
            SELECT producer_id FROM distributions WHERE state='NY'
        )
    """).fetchone()[0]

    return {
        "total": total,
        "fl_covered": fl,
        "ny_covered": ny,
        "both_covered": both,
        "score": round(100.0 * both / total, 2) if total > 0 else 0.0
    }


def print_coverage(conn):
    c = get_coverage_score(conn)
    print(f"\n── Coverage Report ─────────────────────")
    print(f"  Total producers:  {c['total']}")
    print(f"  FL covered:       {c['fl_covered']} ({round(100*c['fl_covered']/max(c['total'],1),1)}%)")
    print(f"  NY covered:       {c['ny_covered']} ({round(100*c['ny_covered']/max(c['total'],1),1)}%)")
    print(f"  Both FL+NY:       {c['both_covered']}")
    print(f"  coverage_score:   {c['score']}%")
    print(f"────────────────────────────────────────\n")
    return c["score"]


# ── HTTP utilities ────────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot — contact: research@wineroutes.app)"
}

def fetch(url: str, retries: int = 3, delay: float = 2.0):
    """Polite fetch with retry and rate limiting."""
    for attempt in range(retries):
        try:
            time.sleep(delay)
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return r
        except Exception as e:
            print(f"  Fetch error ({attempt+1}/{retries}): {url} — {e}")
            time.sleep(delay * 2)
    return None


def soup(url: str):
    r = fetch(url)
    if r:
        return BeautifulSoup(r.text, "html.parser")
    return None


# ── Source scrapers ───────────────────────────────────────────────────────────
# The agent modifies, adds, and improves these functions each cycle.
# Each scraper returns: (records_found, records_added, records_updated, errors)

def scrape_pasternak(conn) -> tuple:
    """
    Pasternak Wine Imports — national importer, distributes all 50 states.
    FL distributor: Southern Glazer's. NY distributor: varies by region.
    Source: https://www.pasternakwine.com/wines
    """
    print("Scraping: Pasternak Wine Imports")
    source_name = "pasternak"
    source_url = "https://www.pasternakwine.com/wines"
    importer_name = "Pasternak Wine Imports"
    errors = []
    found, added, updated = 0, 0, 0

    # Known FL distributor for Pasternak portfolio
    fl_distributor = "Southern Glazer's Wine & Spirits"
    ny_distributor = "Southern Glazer's Wine & Spirits"  # Pasternak uses SG in NY too

    importer_id = upsert_importer(conn, importer_name, "https://www.pasternakwine.com")

    page = soup(source_url)
    if not page:
        errors.append(f"Failed to fetch {source_url}")
        return (0, 0, 0, errors)

    # Agent: improve this selector based on actual page structure
    # Look for producer/winery links — common patterns: .producer-name, .winery, h2, h3 in grid
    producer_elements = (
        page.select(".producer-name") or
        page.select(".winery-name") or
        page.select("h2.producer") or
        page.select(".portfolio-item h2") or
        page.select("article h2")
    )

    if not producer_elements:
        # Fallback: look for any links that might be producer pages
        producer_elements = [a for a in page.find_all("a") if "/wines/" in (a.get("href") or "")]
        print(f"  Fallback: found {len(producer_elements)} potential links")

    for el in producer_elements:
        name = el.get_text(strip=True)
        if not name or len(name) < 3:
            continue
        found += 1

        pid = upsert_producer(conn, name)

        for state, dist in [("FL", fl_distributor), ("NY", ny_distributor)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                source_url, source_name, confidence="high"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Pasternak: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_winebow(conn) -> tuple:
    """
    Winebow Group — national importer AND regional distributor.
    Distributes directly in: FL, GA, NC, SC, DE, NJ, CT, MD, ID.
    For NY: Winebow distributes directly.
    Source: https://www.winebow.com/our-wines
    """
    print("Scraping: Winebow Group")
    source_name = "winebow"
    source_url = "https://www.winebow.com/our-wines"
    importer_name = "Winebow"
    errors = []
    found, added, updated = 0, 0, 0

    importer_id = upsert_importer(conn, importer_name, "https://www.winebow.com")

    page = soup(source_url)
    if not page:
        errors.append(f"Failed to fetch {source_url}")
        return (0, 0, 0, errors)

    # Agent: update selectors based on actual Winebow site structure
    producer_elements = (
        page.select(".producer") or
        page.select(".wine-producer") or
        page.select("[class*='producer']") or
        page.select("h3")
    )

    for el in producer_elements:
        name = el.get_text(strip=True)
        if not name or len(name) < 3:
            continue
        found += 1

        pid = upsert_producer(conn, name)

        # Winebow self-distributes in FL and NY
        for state in ["FL", "NY"]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, "Winebow",
                source_url, source_name, confidence="high",
                notes="Winebow is both importer and distributor in this state"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Winebow: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_ttb_cola(conn, query: str = None) -> tuple:
    """
    TTB Public COLA Registry — federal importer-of-record validation.
    Use to validate importer assignments or look up specific producers.
    Source: https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do
    """
    print(f"Scraping: TTB COLA Registry (query: {query or 'all'})")
    source_name = "ttb_cola"
    errors = []
    found, added, updated = 0, 0, 0

    # TTB has a form-based search — the agent should expand this to POST the form
    # For now, use the basic search with a producer name query
    if not query:
        print("  TTB requires a query term. Use --query flag.")
        return (0, 0, 0, ["No query provided"])

    base_url = "https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do"
    params = {
        "action": "publicSearch",
        "searchCriteria.brandName": query,
        "searchCriteria.productType": "W",  # W = Wine
    }

    try:
        time.sleep(3)
        r = requests.get(base_url, params=params, headers=HEADERS, timeout=20)
        page = BeautifulSoup(r.text, "html.parser")

        # TTB results table — agent should verify/update these selectors
        rows = page.select("table.results tr") or page.select("#searchResults tr")

        for row in rows[1:]:  # Skip header
            cells = row.find_all("td")
            if len(cells) < 4:
                continue

            brand_name = cells[0].get_text(strip=True)
            applicant = cells[1].get_text(strip=True)  # This is often the importer

            if not brand_name:
                continue
            found += 1

            pid = upsert_producer(conn, brand_name)
            if applicant:
                iid = upsert_importer(conn, applicant)
                # TTB doesn't give state-level distribution — mark as needs_review
                for state in ["FL", "NY"]:
                    existing = conn.execute(
                        "SELECT dist_id FROM distributions WHERE producer_id=? AND state=?",
                        (pid, state)
                    ).fetchone()
                    if not existing:
                        upsert_distribution(
                            conn, pid, iid, state, None,
                            r.url, source_name, confidence="low",
                            notes="Importer from TTB COLA — distributor not yet confirmed"
                        )
                        added += 1

        conn.commit()
    except Exception as e:
        errors.append(str(e))

    print(f"  TTB COLA: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_generic_importer(conn, source_name: str, importer_name: str, url: str,
                             fl_dist: str, ny_dist: str, confidence: str = "high") -> tuple:
    """
    Generic importer scraper. Used for importers with standard portfolio pages.
    The agent should replace this with source-specific scrapers as it learns each site's structure.
    """
    print(f"Scraping: {importer_name}")
    errors = []
    found, added, updated = 0, 0, 0

    importer_id = upsert_importer(conn, importer_name, url)
    page = soup(url)

    if not page:
        errors.append(f"Failed to fetch {url}")
        return (0, 0, 0, errors)

    # Try common portfolio page selectors
    candidates = (
        page.select("h2") + page.select("h3") + page.select(".producer") +
        page.select("[class*='winery']") + page.select("[class*='domaine']")
    )

    seen = set()
    for el in candidates:
        name = el.get_text(strip=True)
        if not name or len(name) < 3 or name in seen or len(name) > 80:
            continue
        # Filter out obviously non-producer text
        skip_words = ["home", "about", "contact", "portfolio", "wines", "spirits",
                      "shop", "news", "events", "search", "menu", "newsletter"]
        if any(w in name.lower() for w in skip_words):
            continue
        seen.add(name)
        found += 1

        pid = upsert_producer(conn, name)

        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            if dist:
                action, _ = upsert_distribution(
                    conn, pid, importer_id, state, dist,
                    url, source_name, confidence=confidence
                )
                if action == "added": added += 1
                elif action == "updated": updated += 1

    conn.commit()
    print(f"  {importer_name}: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


# ── Export to JSON ────────────────────────────────────────────────────────────
def export_json(conn):
    """Write current database state to producers.json for app consumption."""
    producers = conn.execute("SELECT * FROM producers ORDER BY producer_name").fetchall()
    output = []

    for p in producers:
        fl = conn.execute(
            "SELECT d.*, i.importer_name FROM distributions d LEFT JOIN importers i ON i.importer_id=d.importer_id WHERE d.producer_id=? AND d.state='FL'",
            (p["producer_id"],)
        ).fetchone()
        ny = conn.execute(
            "SELECT d.*, i.importer_name FROM distributions d LEFT JOIN importers i ON i.importer_id=d.importer_id WHERE d.producer_id=? AND d.state='NY'",
            (p["producer_id"],)
        ).fetchone()

        record = {
            "producer_id": p["producer_id"],
            "producer_name": p["producer_name"],
            "producer_country": p["producer_country"],
            "producer_region": p["producer_region"],
            "importer_name": fl["importer_name"] if fl else (ny["importer_name"] if ny else None),
            "fl": {
                "distributor": fl["distributor_name"],
                "confidence": fl["confidence"],
                "last_verified": fl["last_verified"],
                "needs_review": bool(fl["needs_review"])
            } if fl else None,
            "ny": {
                "distributor": ny["distributor_name"],
                "confidence": ny["confidence"],
                "last_verified": ny["last_verified"],
                "needs_review": bool(ny["needs_review"])
            } if ny else None
        }
        output.append(record)

    with open(PROCESSED_PATH, "w") as f:
        json.dump(output, f, indent=2)
    print(f"  Exported {len(output)} producers to {PROCESSED_PATH}")


# ── Source router ─────────────────────────────────────────────────────────────
# Agent: add new sources here as they are implemented.

SOURCE_MAP = {
    "pasternak":  lambda conn: scrape_pasternak(conn),
    "winebow":    lambda conn: scrape_winebow(conn),
    "ttb_cola":   lambda conn, q=None: scrape_ttb_cola(conn, q),

    # Generic scrapers — agent should replace these with source-specific ones over time
    "skurnik":    lambda conn: scrape_generic_importer(
        conn, "skurnik", "Skurnik Wines & Spirits",
        "https://www.skurnik.com/producers",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Skurnik Wines & Spirits",  # self-distributes in NY
    ),
    "frederick_wildman": lambda conn: scrape_generic_importer(
        conn, "frederick_wildman", "Frederick Wildman & Sons",
        "https://www.frederickwildman.com/portfolio",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="RNDC New York",
    ),
    "palm_bay": lambda conn: scrape_generic_importer(
        conn, "palm_bay", "Palm Bay International",
        "https://www.palmbayintl.com/wines",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Palm Bay International",
    ),
    "folio": lambda conn: scrape_generic_importer(
        conn, "folio", "Folio Fine Wine Partners",
        "https://foliowine.com/our-wines",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Breakthru Beverage New York",
    ),
}


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="WineRoutes scraper agent")
    parser.add_argument("--source", type=str, help="Source ID from sources.md")
    parser.add_argument("--query", type=str, help="Query term (for TTB COLA)")
    parser.add_argument("--coverage", action="store_true", help="Print coverage score and exit")
    parser.add_argument("--export", action="store_true", help="Export JSON and exit")
    args = parser.parse_args()

    if not HAS_REQUESTS and not args.coverage:
        print("ERROR: requests and beautifulsoup4 are required.")
        print("Run: pip install requests beautifulsoup4 unidecode")
        sys.exit(1)

    init_db()
    conn = get_db()

    if args.coverage:
        print_coverage(conn)
        conn.close()
        return

    if args.export:
        export_json(conn)
        conn.close()
        return

    if not args.source:
        print("ERROR: --source required. See sources.md for source IDs.")
        sys.exit(1)

    if args.source not in SOURCE_MAP:
        print(f"ERROR: Unknown source '{args.source}'. Add it to SOURCE_MAP in scraper.py.")
        sys.exit(1)

    # Run the scraper
    print(f"\n── WineRoutes Scrape: {args.source} ──────────────────────")

    if args.source == "ttb_cola":
        result = SOURCE_MAP[args.source](conn, args.query)
    else:
        result = SOURCE_MAP[args.source](conn)

    found, added, updated, errors = result

    # Log the run
    score = print_coverage(conn)
    log_id = str(uuid.uuid4())
    conn.execute("""
        INSERT INTO scrape_log (log_id, source_id, records_found, records_added,
        records_updated, coverage_score, errors)
        VALUES (?,?,?,?,?,?,?)
    """, (log_id, args.source, found, added, updated, score, json.dumps(errors)))
    conn.commit()

    # Always export JSON at end of run
    export_json(conn)

    print(f"\ncoverage_score: {score}")  # Agent reads this line from run.log
    conn.close()


if __name__ == "__main__":
    main()
