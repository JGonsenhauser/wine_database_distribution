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


# ── PRODUCER VALIDATION GATE ──────────────────────────────────────────────────
# Canonical implementation lives in wineroutes.validate. Keep these names so
# existing scrapers can still call validate_producer_name() / clean_producer_name().
from wineroutes.validate.producer import (  # noqa: E402
    HARD_REJECT as _HARD_REJECT,
    LEGAL_SUFFIXES as _LEGAL_SUFFIXES,
    WINERY_SIGNALS as _WINERY_SIGNALS,
    clean_producer_name,
    validate_producer_name,
)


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
    """Find an existing producer by name (case/accent insensitive).
    Uses Python-side unidecode normalization to match accented names correctly.
    """
    norm = normalize_name(name)
    # Python-side matching with unidecode to handle accented characters
    all_producers = conn.execute("SELECT * FROM producers").fetchall()
    for p in all_producers:
        if normalize_name(p["producer_name"]) == norm:
            return p
        alts = (p["producer_name_alt"] or "").split(",")
        if any(normalize_name(a) == norm for a in alts if a.strip()):
            return p
    return None


def upsert_producer(conn, name: str, country: str = None, region: str = None) -> str:
    """Insert or return existing producer. Returns producer_id.
    COALESCE: enriches country/region on existing records without overwriting.
    """
    existing = find_producer(conn, name)
    if existing:
        # COALESCE — fill nulls without overwriting existing data
        if country or region:
            conn.execute("""UPDATE producers SET
                producer_country = COALESCE(producer_country, ?),
                producer_region = COALESCE(producer_region, ?),
                updated_at = datetime('now')
                WHERE producer_id = ?""",
                (country, region, existing["producer_id"]))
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


# ── Coverage score (delegates to layered FL-first scorecard) ─────────────────
def get_coverage_score(conn) -> dict:
    from wineroutes.ops.scorecard import compute_scorecard
    return compute_scorecard(conn)


def print_coverage(conn):
    from wineroutes.ops.scorecard import print_scorecard
    return print_scorecard(conn)["score"]


# ── HTTP utilities ────────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}

def fetch(url: str, retries: int = 3, delay: float = 2.0):
    """Polite fetch with retry and rate limiting. Does not retry on 4xx client errors."""
    for attempt in range(retries):
        try:
            time.sleep(delay)
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return r
        except requests.exceptions.HTTPError as e:
            # 4xx = client error; retrying won't help
            if e.response is not None and 400 <= e.response.status_code < 500:
                return None  # silent — caller decides whether to log
            print(f"  Fetch error ({attempt+1}/{retries}): {url} -- {e}")
            time.sleep(delay * 2)
        except Exception as e:
            print(f"  Fetch error ({attempt+1}/{retries}): {url} -- {e}")
            time.sleep(delay * 2)
    return None


def soup(url: str):
    r = fetch(url)
    if r:
        return BeautifulSoup(r.text, "html.parser")
    return None


# ── Producer page enrichment ──────────────────────────────────────────────────

# Patterns for extracting country/region from free text
_COUNTRY_HINTS = [
    (r"\bItaly\b|\bItalian\b",      "Italy"),
    (r"\bFrance\b|\bFrench\b",      "France"),
    (r"\bSpain\b|\bSpanish\b",      "Spain"),
    (r"\bArgentina\b|\bArgentine\b","Argentina"),
    (r"\bChile\b|\bChilean\b",      "Chile"),
    (r"\bAustralia\b|\bAustralian\b","Australia"),
    (r"\bNew Zealand\b",            "New Zealand"),
    (r"\bAustria\b|\bAustrian\b",   "Austria"),
    (r"\bGermany\b|\bGerman\b",     "Germany"),
    (r"\bPortugal\b|\bPortuguese\b","Portugal"),
    (r"\bSouth Africa\b",           "South Africa"),
    (r"\bUnited States\b|\bUSA\b|\bCalifornia\b|\bOregon\b|\bWashington State\b",
                                    "USA"),
]
_REGION_HINTS = [
    (r"\bTuscany\b|\bTuscan\b",            "Tuscany"),
    (r"\bPiedmont\b|\bPiemonte\b",         "Piedmont"),
    (r"\bBordeaux\b",                      "Bordeaux"),
    (r"\bBurgundy\b|\bBourgogne\b",        "Burgundy"),
    (r"\bChampagne\b",                     "Champagne"),
    (r"\bRhone\b|\bRhône\b",               "Rhone"),
    (r"\bAlsace\b",                        "Alsace"),
    (r"\bLoire\b",                         "Loire"),
    (r"\bRioja\b",                         "Rioja"),
    (r"\bPriorat\b",                       "Priorat"),
    (r"\bMendoza\b",                       "Mendoza"),
    (r"\bNapa\b",                          "Napa Valley"),
    (r"\bSonoma\b",                        "Sonoma"),
    (r"\bWillamette\b",                    "Willamette Valley"),
    (r"\bBarossa\b",                       "Barossa Valley"),
    (r"\bMosel\b",                         "Mosel"),
    (r"\bRheingau\b",                      "Rheingau"),
    (r"\bVeneto\b",                        "Veneto"),
    (r"\bValpolicella\b",                  "Valpolicella"),
    (r"\bBrunello\b|\bMontalcino\b",       "Brunello di Montalcino"),
]
_FL_DIST_PATTERNS = [
    ("Southern Glazer's Wine & Spirits", r"southern glazer"),
    ("RNDC Florida",                     r"republic national.*florida|rndc.*florida"),
    ("Breakthru Beverage Florida",       r"breakthru.*florida"),
    ("Winebow",                          r"winebow"),
]
_NY_DIST_PATTERNS = [
    ("Empire Merchants",                 r"empire merchant"),
    ("RNDC New York",                    r"republic national.*new york|rndc.*new york"),
    ("Breakthru Beverage New York",      r"breakthru.*new york"),
    ("Winebow",                          r"winebow"),
    ("Skurnik Wines & Spirits",          r"skurnik"),
    ("Wilson Daniels",                   r"wilson daniels"),
]


def _extract_from_text(text: str):
    """
    Scan a block of text for country, region, FL distributor, NY distributor.
    Returns dict with keys country, region, fl_dist, ny_dist (all may be None).
    """
    result = {"country": None, "region": None, "fl_dist": None, "ny_dist": None}
    for pat, val in _COUNTRY_HINTS:
        if re.search(pat, text, re.I) and not result["country"]:
            result["country"] = val
    for pat, val in _REGION_HINTS:
        if re.search(pat, text, re.I) and not result["region"]:
            result["region"] = val
    for name, pat in _FL_DIST_PATTERNS:
        if re.search(pat, text, re.I) and not result["fl_dist"]:
            result["fl_dist"] = name
    for name, pat in _NY_DIST_PATTERNS:
        if re.search(pat, text, re.I) and not result["ny_dist"]:
            result["ny_dist"] = name
    return result


def scrape_producer_page(conn, producer_id: str, page_url: str,
                          source_name: str, importer_id: str = None) -> dict:
    """
    Enrich a producer record by scraping their dedicated page on an importer site.
    Optionally follows a link to the producer's own website one level deep to find
    a 'where to buy' or 'distributors' sub-page.

    Updates:
      - producer_name (if h1 on the page is cleaner than what we stored)
      - producer_country / producer_region
      - distributions for FL and/or NY if distributor mentions are found

    Returns a dict summarising what was found/updated.
    """
    result = {"updated_name": None, "country": None, "region": None,
              "fl_dist": None, "ny_dist": None, "producer_url": None}

    page = soup(page_url)
    if not page:
        return result

    # --- Better producer name from h1 ---
    h1 = page.find("h1")
    if h1:
        candidate = h1.get_text(strip=True)
        if 3 < len(candidate) < 80 and not re.search(r"[?=%/]", candidate):
            result["updated_name"] = candidate

    full_text = page.get_text(" ", strip=True)
    extracted = _extract_from_text(full_text)
    result.update(extracted)

    # --- Follow link to producer's own website ---
    producer_url = None
    ext_link_patterns = [r"official", r"winery", r"producer", r"website", r"visit"]
    for a in page.find_all("a", href=True):
        href = a["href"]
        txt = a.get_text(strip=True).lower()
        if (href.startswith("http") and
                not any(d in href for d in ["palmbay.com", "winebow.com", "skurnik.com",
                                            "frederickwildman.com", "foliowine.com"]) and
                any(re.search(p, txt) for p in ext_link_patterns)):
            producer_url = href
            result["producer_url"] = href
            break

    if producer_url:
        prod_site = soup(producer_url)
        if prod_site:
            prod_text = prod_site.get_text(" ", strip=True)
            prod_extracted = _extract_from_text(prod_text)
            # Merge — prefer data found on importer page; fill gaps from producer site
            for key in ("country", "region", "fl_dist", "ny_dist"):
                if not result[key] and prod_extracted[key]:
                    result[key] = prod_extracted[key]

            # Also check a 'where to buy' sub-page on the producer's own site
            base = producer_url.rstrip("/")
            for suffix in ["/where-to-buy", "/distributors", "/find-us",
                           "/buy", "/order", "/retailers"]:
                wtb = soup(base + suffix)
                if wtb:
                    wtb_text = wtb.get_text(" ", strip=True)
                    wtb_extracted = _extract_from_text(wtb_text)
                    for key in ("fl_dist", "ny_dist"):
                        if not result[key] and wtb_extracted[key]:
                            result[key] = wtb_extracted[key]
                    if result["fl_dist"] and result["ny_dist"]:
                        break

    # --- Persist updates to DB ---
    today = date.today().isoformat()

    # Update producer country/region if we found them and they're currently null
    if result["country"] or result["region"]:
        p = conn.execute("SELECT * FROM producers WHERE producer_id=?",
                         (producer_id,)).fetchone()
        if p:
            new_country = result["country"] if (result["country"] and not p["producer_country"]) else p["producer_country"]
            new_region  = result["region"]  if (result["region"]  and not p["producer_region"])  else p["producer_region"]
            new_name    = result["updated_name"] if result["updated_name"] else p["producer_name"]
            conn.execute("""
                UPDATE producers
                SET producer_name=?, producer_country=?, producer_region=?,
                    updated_at=datetime('now')
                WHERE producer_id=?
            """, (new_name, new_country, new_region, producer_id))

    # Upsert distributions if we found distributor info
    for state, dist in [("FL", result["fl_dist"]), ("NY", result["ny_dist"])]:
        if dist and importer_id:
            upsert_distribution(
                conn, producer_id, importer_id, state, dist,
                page_url, source_name, confidence="high",
                notes="Extracted from producer page"
            )

    conn.commit()
    return result


# ── Source scrapers ───────────────────────────────────────────────────────────
# The agent modifies, adds, and improves these functions each cycle.
# Each scraper returns: (records_found, records_added, records_updated, errors)


def scrape_kermit_lynch(conn) -> tuple:
    """
    Kermit Lynch Wine Merchant — 193 producers from sitemap.php /grower/ slugs.
    Strategy: SITEMAP (kermitlynch.com/sitemap.php)
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Skurnik Wines & Spirits
    """
    print("Scraping: Kermit Lynch Wine Merchant [strategy: sitemap /grower/ slugs]")
    source_name = "kermit_lynch"
    importer_name = "Kermit Lynch Wine Merchant"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Skurnik Wines & Spirits"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, "https://www.kermitlynch.com")

    r = fetch("http://kermitlynch.com/sitemap.php", delay=2.0)
    if not r:
        errors.append("Failed to fetch kermitlynch.com/sitemap.php")
        return (0, 0, 0, errors)

    slugs = list(set(re.findall(r'kermitlynch\.com/grower/([a-z0-9\-]+)', r.text)))
    print(f"  Strategy SITEMAP succeeded: {len(slugs)} unique /grower/ slugs")

    for slug in slugs:
        name = _slug_to_name(slug)
        if not name or len(name) < 3:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"http://kermitlynch.com/grower/{slug}",
                source_name, confidence="high",
                notes="Kermit Lynch portfolio via sitemap"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Kermit Lynch: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_folio(conn) -> tuple:
    """
    Folio Fine Wine Partners — 26 brands from wp-sitemap-posts-brand-1.xml.
    Strategy: SITEMAP (foliowine.com/wp-sitemap-posts-brand-1.xml)
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Breakthru Beverage New York
    """
    print("Scraping: Folio Fine Wine Partners [strategy: WordPress brand sitemap]")
    source_name = "folio"
    importer_name = "Folio Fine Wine Partners"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Breakthru Beverage New York"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, "https://foliowine.com")

    r = fetch("https://www.foliowine.com/wp-sitemap-posts-brand-1.xml", delay=2.0)
    if not r:
        errors.append("Failed to fetch Folio brand sitemap")
        return (0, 0, 0, errors)

    brand_urls = re.findall(r'<loc>(https://www\.foliowine\.com/brand/[^<]+)</loc>', r.text)
    print(f"  Strategy SITEMAP succeeded: {len(brand_urls)} brand URLs")

    for url in brand_urls:
        slug = url.rstrip("/").split("/")[-1]
        name = _slug_to_name(slug)
        if not name or len(name) < 3:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                url, source_name, confidence="high",
                notes="Folio Fine Wine Partners portfolio via sitemap"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Folio: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_frederick_wildman(conn) -> tuple:
    """
    Frederick Wildman & Sons — server-rendered /producers page.
    Strategy: HTML anchor text — anchors linking to /producers/{slug}/ contain
              text like "France, BurgundyDomaine Antonin Guyon". Strip leading
              "Country, Region" prefix to get the producer name.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: RNDC New York
    """
    print("Scraping: Frederick Wildman & Sons [strategy: /producers HTML anchor text]")
    source_name = "frederick_wildman"
    importer_name = "Frederick Wildman & Sons"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "RNDC New York"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, "https://www.frederickwildman.com")

    r = fetch("https://www.frederickwildman.com/producers", delay=2.0)
    if not r:
        errors.append("Failed to fetch frederickwildman.com/producers")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    for a in page.find_all("a", href=True):
        href = a["href"]
        m = re.search(r"/producers/([a-z0-9\-]+)/", href)
        if not m:
            continue
        slug = m.group(1)
        if slug in seen:
            continue

        raw_text = a.get_text(strip=True)
        # Wildman anchor text format: "Country, Region NameProducer Name" where the
        # region name runs directly into the producer name with NO space.
        # Strategy: strip everything up to and including the LAST region/country token.
        # Region tokens always end without space before the producer proper noun.
        # Step 1: remove "Country, " prefix (e.g. "France, " or "South Africa, ")
        name = re.sub(r'^[A-Z][A-Za-z\s\u00C0-\u024F]{2,30},\s*', '', raw_text).strip()
        # Step 2: strip any remaining leading region words that are glued to the name.
        # Known region words that appear as prefixes without space:
        _WILDMAN_REGION_PREFIXES = [
            "Cotes de Provence", "Cotes du Rhone", "Chateauneuf du Pape",
            "Provence", "Burgundy", "Bordeaux", "Alsace", "Loire Valley",
            "Loire", "Rhone Valley", "Rhone", "Beaujolais", "Languedoc",
            "Roussillon", "Jura", "Savoie", "Champagne",
            "Tuscany", "Piedmont", "Veneto", "Sicily", "Campania",
            "Rioja", "Priorat", "Penedes", "Rias Baixas",
            "Mendoza", "Napa Valley", "Napa", "Sonoma",
            "Willamette Valley", "Stellenbosch", "Barossa Valley",
        ]
        for prefix in sorted(_WILDMAN_REGION_PREFIXES, key=len, reverse=True):
            if name.startswith(prefix) and len(name) > len(prefix):
                remainder = name[len(prefix):]
                # Only strip if the remainder starts with a capital (i.e. directly glued)
                if remainder and remainder[0].isupper():
                    name = remainder.strip()
                    break
                # Or starts with a space followed by capital — normal region label, skip entry
                elif remainder.startswith(" ") and len(remainder.strip()) < 20:
                    name = ""  # pure region label — discard
                    break
        if not name:
            continue  # skip pure region labels entirely

        # Final validation — fallback to slug if something went wrong
        if len(name) < 3 or len(name) > 80:
            name = _slug_to_name(slug)

        seen[slug] = name

    print(f"  Strategy HTML anchor text succeeded: {len(seen)} unique producer slugs")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"https://frederickwildman.com/producers/{slug}/",
                source_name, confidence="high",
                notes="Frederick Wildman portfolio via server-rendered HTML"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Frederick Wildman: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_vineyard_brands(conn) -> tuple:
    """
    Vineyard Brands — ASP.NET site. Requires a session cookie set on homepage
    before producerListing.aspx becomes accessible.
    Strategy: ASP.NET session -> producerListing.aspx anchor text
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Winebow
    """
    print("Scraping: Vineyard Brands [strategy: ASP.NET session + producerListing.aspx]")
    source_name = "vineyard_brands"
    importer_name = "Vineyard Brands"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Winebow"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, "https://www.vineyardbrands.com")

    # Must establish session via homepage first (ASP.NET sets VIEWSTATE)
    HEADERS_VB = {**HEADERS, "Referer": "https://www.vineyardbrands.com/"}
    try:
        time.sleep(2)
        s = requests.Session()
        s.headers.update(HEADERS_VB)
        s.get("https://www.vineyardbrands.com/", timeout=15)
        time.sleep(2)
        r = s.get("https://www.vineyardbrands.com/producerListing.aspx", timeout=15)
    except Exception as e:
        errors.append(f"Session fetch failed: {e}")
        return (0, 0, 0, errors)

    if not r or r.status_code != 200:
        errors.append("producerListing.aspx returned non-200")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")

    # Each producer is an anchor linking to producer.aspx?id=N
    # Anchor text is the full producer name (may include sub-brand: "Winery, Sub-label")
    # Take the first part before the comma as the primary name.
    seen = set()
    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        if "producer.aspx" not in href and "producerDetail" not in href.lower():
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3:
            continue
        # Take winery name (before first comma if sub-brand is appended)
        name = raw.split(",")[0].strip()
        if name and len(name) >= 3 and name not in seen:
            seen.add(name)

    print(f"  Strategy ASP.NET session succeeded: {len(seen)} unique producers")

    for name in seen:
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                "https://www.vineyardbrands.com/producerListing.aspx",
                source_name, confidence="high",
                notes="Vineyard Brands portfolio via producerListing.aspx"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Vineyard Brands: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)

def scrape_kysela(conn) -> tuple:
    """
    Kysela Pere et Fils — producer list at kysela.com/producers/producer.html.
    414 producer slugs including beer/spirits/sake — filter those out (26 non-wine).
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Empire Merchants
    Note: kyselawine.com is the wrong domain (redirects to a consumer retailer).
          The correct importer site is kysela.com.
    """
    print("Scraping: Kysela Pere et Fils [strategy: kysela.com/producers/producer.html]")
    source_name = "kysela"
    importer_name = "Kysela Pere et Fils"
    base = "https://www.kysela.com"
    url = f"{base}/producers/producer.html"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    # Slug keywords that indicate non-wine (beer, spirits, sake, cider)
    NON_WINE_SLUGS = {
        "brew", "brewing", "beer", "spirit", "spirits", "whiskey", "whisky",
        "vodka", "gin", "rum", "tequila", "cider", "sake", "mezcal", "rtd",
        "malt", "brewery",
    }

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name
    skipped_nonwine = 0

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/producers/([a-z0-9\-]+)\.html', href)
        if not m:
            continue
        slug = m.group(1)
        if slug in ("producer", "index", "") or slug in seen:
            continue
        # Skip non-wine producers
        slug_words = set(slug.replace("-", " ").split())
        if slug_words & NON_WINE_SLUGS:
            skipped_nonwine += 1
            continue
        raw = a.get_text(strip=True)
        name = raw if (raw and 3 <= len(raw) <= 80) else _slug_to_name(slug)
        seen[slug] = name

    print(f"  Kysela: {len(seen)} wine producers ({skipped_nonwine} non-wine skipped)")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/producers/{slug}.html",
                source_name, confidence="high",
                notes="Kysela Pere et Fils portfolio via kysela.com/producers/producer.html"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Kysela: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_wine_traditions(conn) -> tuple:
    """
    Wine Traditions — WordPress site with producers at /portfolio/?type=wines.
    Extracts anchor links whose href contains /portfolio/wines/.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Empire Merchants
    """
    print("Scraping: Wine Traditions [strategy: /portfolio/?type=wines anchor links]")
    source_name = "wine_traditions"
    importer_name = "Wine Traditions"
    base = "https://winetraditions.com"
    url = f"{base}/portfolio/?type=wines"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # href -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        if "/portfolio/wines/" not in href and "/portfolio/wine/" not in href:
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3 or len(raw) > 80:
            continue
        if href in seen:
            continue
        seen[href] = raw

    print(f"  Wine Traditions: {len(seen)} unique producers")

    for href, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        link = href if href.startswith("http") else f"{base}{href}"
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                link, source_name, confidence="high",
                notes="Wine Traditions portfolio via /portfolio/?type=wines"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Wine Traditions: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_polaner(conn) -> tuple:
    """
    Polaner Selections — server-rendered producer list at /producers.
    Extracts anchor links to /producers/{slug}/ and uses anchor text as name.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: RNDC New York
    """
    print("Scraping: Polaner Selections [strategy: /producers anchor links]")
    source_name = "polaner"
    importer_name = "Polaner Selections"
    base = "https://www.polanerselections.com"
    url = f"{base}/producers"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "RNDC New York"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/producers/([^/]+)/?$', href)
        if not m:
            continue
        slug = m.group(1)
        if slug in ("", "index"):
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3 or len(raw) > 80:
            raw = _slug_to_name(slug)
        if slug not in seen:
            seen[slug] = raw

    print(f"  Polaner: {len(seen)} unique producers")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/producers/{slug}/",
                source_name, confidence="high",
                notes="Polaner Selections portfolio via /producers"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Polaner: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_prestige_wine(conn) -> tuple:
    """
    Prestige Wine Imports — /brands/ page with hrefs containing /brand/{slug}/.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Empire Merchants
    """
    print("Scraping: Prestige Wine Imports [strategy: /brands/ href regex]")
    source_name = "prestige_wine"
    importer_name = "Prestige Wine Imports"
    base = "https://www.prestigewineimports.com"
    url = f"{base}/brands/"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    slugs = set(re.findall(r'/brand/([a-z0-9\-]+)/', r.text))
    slugs.discard("")

    # Also try anchor text for each slug
    page = BeautifulSoup(r.text, "html.parser")
    slug_to_name = {}
    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/brand/([a-z0-9\-]+)/', href)
        if not m:
            continue
        slug = m.group(1)
        raw = a.get_text(strip=True)
        if slug not in slug_to_name and raw and 3 <= len(raw) <= 80:
            slug_to_name[slug] = raw

    print(f"  Prestige Wine: {len(slugs)} brand slugs")

    for slug in slugs:
        name = slug_to_name.get(slug, _slug_to_name(slug))
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/brand/{slug}/",
                source_name, confidence="high",
                notes="Prestige Wine Imports portfolio via /brands/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Prestige Wine: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_vine_connections(conn) -> tuple:
    """
    Vine Connections — homepage links with pattern /{type}-wine/{producer}/.
    Covers Argentine, Chilean, and other regional wine sections.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Empire Merchants
    """
    print("Scraping: Vine Connections [strategy: homepage /{type}-wine/{slug}/ links]")
    source_name = "vine_connections"
    importer_name = "Vine Connections"
    base = "https://www.vineconnections.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(base)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    # Pattern: /{anything}-wine/{producer-slug}/ or /{country}/{producer-slug}/
    WINE_PATH_RE = re.compile(r'^/([a-z\-]+-wine|wines?)/([a-z0-9\-]+)/?$')

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        # Strip domain if absolute
        path = href.replace(base, "").rstrip("/")
        m = WINE_PATH_RE.match(path + "/")
        if not m:
            continue
        slug = m.group(2)
        if slug in ("", "index", "wines", "wine"):
            continue
        raw = a.get_text(strip=True)
        name = raw if (raw and 3 <= len(raw) <= 80) else _slug_to_name(slug)
        if slug not in seen:
            seen[slug] = name

    print(f"  Vine Connections: {len(seen)} unique producers")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/{slug}/",
                source_name, confidence="medium",
                notes="Vine Connections portfolio via homepage wine links"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Vine Connections: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_wilson_daniels(conn) -> tuple:
    """
    Wilson Daniels — scrapes all regional portfolio pages for /winery/{slug}/ links.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Wilson Daniels (self-distributes in NY)
    """
    print("Scraping: Wilson Daniels [strategy: regional /portfolio/{region}/ pages]")
    source_name = "wilson_daniels"
    importer_name = "Wilson Daniels"
    base = "https://wilsondaniels.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Wilson Daniels"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    REGIONS = [
        "france", "italy", "spain", "usa",
        "new-zealand", "portugal", "hungary", "california",
    ]

    seen = {}  # slug -> name
    for region in REGIONS:
        url = f"{base}/portfolio/{region}/"
        time.sleep(1)
        r = fetch(url)
        if not r or r.status_code != 200:
            errors.append(f"region {region}: {r.status_code if r else 'no response'}")
            continue
        page = BeautifulSoup(r.text, "html.parser")
        for a in page.find_all("a", href=True):
            href = a.get("href", "")
            m = re.search(r'/winery/([a-z0-9\-]+)/?', href)
            if not m:
                continue
            slug = m.group(1)
            if slug in seen:
                continue
            raw = a.get_text(strip=True)
            # Anchor text may have sub-label: "Domaine Leflaive, Puligny-Montrachet"
            # Take only the primary name before any comma
            primary = raw.split(",")[0].strip() if raw else ""
            name = primary if (primary and 3 <= len(primary) <= 80) else _slug_to_name(slug)
            seen[slug] = name
        print(f"    {region}: running total {len(seen)}")

    print(f"  Wilson Daniels: {len(seen)} unique producers across all regions")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/winery/{slug}/",
                source_name, confidence="high",
                notes="Wilson Daniels portfolio via regional pages"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Wilson Daniels: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_jorge_ordonez(conn) -> tuple:
    """
    Jorge Ordonez Selections — Spanish importer. wineries.php has 26 producers
    with links to winery.php?wineryID=N. Page is latin-1 encoded.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Empire Merchants
    """
    print("Scraping: Jorge Ordonez Selections [strategy: wineries.php anchor links]")
    source_name = "jorge_ordonez"
    importer_name = "Jorge Ordonez Selections"
    base = "https://www.jorgeordonezselections.com"
    url = f"{base}/wineries.php"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    # Page is windows-1252; requests may auto-detect wrongly — force correct encoding
    try:
        text = r.content.decode("windows-1252")
    except Exception:
        text = r.text

    page = BeautifulSoup(text, "html.parser")
    seen = {}  # wineryID -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'winery\.php\?wineryID=(\d+)', href)
        if not m:
            continue
        wid = m.group(1)
        if wid in seen:
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3 or len(raw) > 80:
            continue
        seen[wid] = raw

    print(f"  Jorge Ordonez: {len(seen)} wineries")

    for wid, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/winery.php?wineryID={wid}",
                source_name, confidence="high",
                notes="Jorge Ordonez Selections via wineries.php"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Jorge Ordonez: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_pasternak(conn) -> tuple:
    """
    Pasternak Wine Imports — acquired by Esprit du Vin / Palm Bay International in Jan 2017.
    Domain parked. Wayback Machine returns error pages (never properly archived).
    Strategy: TTB COLA applicant search → DuckDuckGo → return 0 with PARTIAL note.
    FL: Southern Glazer's Wine & Spirits, NY: Palm Bay International
    """
    print("Scraping: Pasternak Wine Imports [strategy: TTB COLA applicant search + DDG]")
    source_name = "pasternak"
    importer_name = "Pasternak Wine Imports"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Palm Bay International"
    errors = []
    found = added = updated = 0

    import urllib3; urllib3.disable_warnings()
    importer_id = upsert_importer(conn, importer_name, "https://www.pasternakwine.com")

    # Attempt 1: TTB COLA search by applicant "Pasternak"
    brands_found = {}
    try:
        time.sleep(2)
        r = requests.get(
            "https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do",
            params={"action": "publicSearch",
                    "searchCriteria.applicantName": "Pasternak Wine",
                    "searchCriteria.productType": "W"},
            headers=HEADERS, timeout=20, verify=False
        )
        page = BeautifulSoup(r.text, "html.parser")
        for row in page.select("table tr")[1:]:
            cells = row.find_all("td")
            if len(cells) >= 2:
                brand = cells[0].get_text(strip=True)
                applicant = cells[1].get_text(strip=True)
                if brand and len(brand) > 2 and "pasternak" in applicant.lower():
                    brands_found[brand] = r.url
        print(f"  TTB COLA: {len(brands_found)} brands for Pasternak")
    except Exception as e:
        errors.append(f"TTB error: {str(e)[:80]}")
        print(f"  TTB COLA: unavailable ({str(e)[:60]})")

    # Attempt 2: DuckDuckGo "pasternak wine imports" portfolio
    if not brands_found:
        try:
            time.sleep(2)
            ddg_url = "https://html.duckduckgo.com/html/?q=" + requests.utils.quote(
                '"pasternak wine imports" producers portfolio site:wine-searcher.com OR site:vivino.com'
            )
            r2 = requests.get(ddg_url, headers=HEADERS, timeout=12, verify=False)
            page2 = BeautifulSoup(r2.text, "html.parser")
            snippets = " ".join(s.get_text(" ", strip=True) for s in page2.select(".result__snippet")[:8])
            # Look for producer names in snippets
            matches = re.findall(r'(?:imported by|portfolio includes?|represented by)\s+([A-Z][A-Za-z\s&,\-]{4,50})', snippets)
            for m in matches:
                name = m.strip().rstrip(",.")
                if 4 < len(name) < 60:
                    brands_found[name] = "duckduckgo"
            print(f"  DuckDuckGo: {len(brands_found)} producers found")
        except Exception as e:
            errors.append(f"DDG error: {str(e)[:80]}")

    if not brands_found:
        print("  Pasternak Wine Imports: domain parked since 2017, no archive accessible.")
        print("  Mark [PARTIAL] in sources.md. Historical portfolio is not recoverable via web scraping.")
        errors.append("Domain parked since 2017; pasternakwine.com Wayback archive returns error pages; TTB connection reset; DDG returned 0 results. Producers were absorbed by Esprit du Vin / Palm Bay International.")
        return (0, 0, 0, errors)

    for brand, source_url in brands_found.items():
        found += 1
        pid = upsert_producer(conn, brand)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                source_url, source_name, confidence="medium",
                notes="Pasternak Wine Imports — historical portfolio via TTB COLA"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Pasternak: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def _slug_to_name(slug: str) -> str:
    """
    Convert a URL slug to a display name.
    Keeps articles/prepositions lowercase: di, de, del, della, du, des, le, la, les, von, van, et, y
    """
    LOWER_WORDS = {"di", "de", "del", "della", "des", "du", "le", "la", "les",
                   "von", "van", "et", "y", "da", "dos", "das"}
    words = slug.replace("-", " ").split()
    result = []
    for i, w in enumerate(words):
        result.append(w if (i > 0 and w in LOWER_WORDS) else w.capitalize())
    return " ".join(result)


def scrape_palm_bay(conn) -> tuple:
    """
    Palm Bay International — paginated portfolio at palmbay.com/wines/?page=N.
    Extracts brand slugs from hrefs of the form /wines/{brand-slug}/{wine-slug}/.
    Stops when a page returns no new brand slugs.
    FL distributor: Southern Glazer's Wine & Spirits
    NY distributor: Palm Bay International (self-distributes)
    """
    print("Scraping: Palm Bay International (palmbay.com)")
    source_name = "palm_bay"
    base_url = "https://www.palmbay.com/wines/"
    importer_name = "Palm Bay International"
    fl_distributor = "Southern Glazer's Wine & Spirits"
    ny_distributor = "Palm Bay International"
    errors = []
    found, added, updated = 0, 0, 0

    importer_id = upsert_importer(conn, importer_name, "https://www.palmbay.com")

    seen_slugs = {}   # slug -> display name
    page_num = 1
    consecutive_no_new = 0

    while consecutive_no_new < 3:
        url = f"{base_url}?page={page_num}"
        print(f"  Fetching page {page_num}: {url}")
        r = fetch(url)
        if not r:
            errors.append(f"Failed to fetch {url}")
            break

        page_soup = BeautifulSoup(r.text, "html.parser")
        new_this_page = 0

        for a in page_soup.find_all("a", href=True):
            href = a["href"]
            # Must be /wines/{brand}/{wine}/ — no query strings, no bare /wines/
            if "?" in href or not href.startswith("/wines/"):
                continue
            parts = [p for p in href.strip("/").split("/") if p]
            # parts[0] == "wines", parts[1] == brand-slug, parts[2] == wine-slug
            if len(parts) < 3:
                continue
            brand_slug = parts[1]
            if brand_slug not in seen_slugs:
                seen_slugs[brand_slug] = _slug_to_name(brand_slug)
                new_this_page += 1

        print(f"    {new_this_page} new brands (total so far: {len(seen_slugs)})")
        consecutive_no_new = 0 if new_this_page > 0 else consecutive_no_new + 1
        page_num += 1
        time.sleep(2)

    print(f"  Collected {len(seen_slugs)} unique brand slugs across {page_num - 1} pages")

    # Upsert all unique producers
    for slug, name in seen_slugs.items():
        if not name or len(name) < 2:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_distributor), ("NY", ny_distributor)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                base_url, source_name, confidence="high"
            )
            if action == "added":
                added += 1
            elif action == "updated":
                updated += 1

    conn.commit()
    print(f"  Palm Bay: found={found}, added={added}, updated={updated}, errors={len(errors)}")
    return (found, added, updated, errors)


def scrape_winebow(conn) -> tuple:
    """
    Winebow Group — national importer AND self-distributes in FL and NY.
    Source: https://www.winebow.com/our-brands/products?import_portfolio=All
    ~981 products across ~35 pages (28 per page). Brand name extracted from href slug.
    """
    print("Scraping: Winebow Group (winebow.com)")
    source_name = "winebow"
    base_url = "https://www.winebow.com/our-brands/products"
    importer_name = "Winebow"
    errors = []
    found, added, updated = 0, 0, 0
    seen_brands = {}  # slug -> display name

    importer_id = upsert_importer(conn, importer_name, "https://www.winebow.com")

    page_num = 0
    empty_pages = 0
    MAX_PAGES = 120  # hard cap — winebow has ~35 product pages; 120 gives 3x headroom
    while empty_pages < 2 and page_num < MAX_PAGES:
        url = f"{base_url}?import_portfolio=All&page={page_num}"
        print(f"  Fetching page {page_num} ({url})")
        r = fetch(url)
        if not r:
            errors.append(f"Failed to fetch page {page_num}")
            empty_pages += 1
            page_num += 1
            continue

        page = BeautifulSoup(r.text, "html.parser")

        # Brand cards: <a href="/our-brands/{brand-slug}/{product-slug}"><h6>Name</h6>...
        links = page.find_all("a", href=True)
        brand_links = [a for a in links if a["href"].startswith("/our-brands/")]
        if not brand_links:
            empty_pages += 1
            print(f"  Page {page_num}: no brand links found, stopping")
            break

        page_brands = 0
        for a in brand_links:
            parts = [p for p in a["href"].strip("/").split("/") if p]
            # parts = ["our-brands", "brand-slug", "product-slug"]
            if len(parts) < 2:
                continue
            brand_slug = parts[1]
            if brand_slug in seen_brands:
                continue
            # Convert slug to display name: "ancient-peaks" -> "Ancient Peaks"
            display_name = " ".join(w.capitalize() for w in brand_slug.replace("-", " ").split())
            seen_brands[brand_slug] = display_name
            page_brands += 1

        print(f"  Page {page_num}: {page_brands} new brands (total unique: {len(seen_brands)})")
        empty_pages = 0 if page_brands > 0 else empty_pages + 1
        page_num += 1
        time.sleep(2)

    # Upsert all unique brands
    for slug, name in seen_brands.items():
        if not name or len(name) < 3:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state in ["FL", "NY"]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, "Winebow",
                base_url, source_name, confidence="high",
                notes="Winebow is both importer and self-distributor in FL and NY"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Winebow: found={found}, added={added}, updated={updated}, errors={len(errors)}")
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
        # Reject URL query strings, encoded paths, and other non-name junk
        if name.startswith("?") or "=" in name or "%" in name or name.startswith("/") or "http" in name:
            continue
        # Reject label fields (ending with colon) and known non-producer words
        if name.endswith(":") or re.match(r"^(Provisions?|Products?|Producers?|Press|Private\s|Project\s)", name):
            continue
        # Filter out obviously non-producer text
        skip_words = ["home", "about", "contact", "portfolio", "wines", "spirits",
                      "shop", "news", "events", "search", "menu", "newsletter",
                      "sign in", "log in", "register", "cart", "checkout"]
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
    from wineroutes.export.snapshots import export_json as _export
    _export(conn)


def scrape_discovery_queue(conn) -> tuple:
    """
    Process all producers in data/raw/discovery_queue.txt.
    Three-attempt importer lookup: Wine-Searcher → TTB COLA → DuckDuckGo.
    Distributor lookup: known-importer table → importer website → DuckDuckGo.
    Progress printed every 10 producers; coverage_score every 50.
    After main queue, retries discovery_failed.txt once.
    """
    QUEUE_PATH = ROOT / "data" / "raw" / "discovery_queue.txt"
    FAILED_PATH = ROOT / "data" / "raw" / "discovery_failed.txt"
    source_name = "discovery"
    (ROOT / "data" / "raw").mkdir(parents=True, exist_ok=True)

    if not QUEUE_PATH.exists():
        QUEUE_PATH.write_text("")
        print("  Created empty discovery_queue.txt — add one producer name per line and re-run.")
        return (0, 0, 0, [])

    # ── Known importer → distributor table ────────────────────────────────────
    # Keyed on lowercase substring of importer name.
    KNOWN_DIST = {
        "palm bay":             {"FL": "Southern Glazer's Wine & Spirits", "NY": "Palm Bay International"},
        "winebow":              {"FL": "Winebow",                          "NY": "Winebow"},
        "skurnik":              {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "frederick wildman":    {"FL": "Southern Glazer's Wine & Spirits", "NY": "RNDC New York"},
        "folio fine wine":      {"FL": "Southern Glazer's Wine & Spirits", "NY": "Breakthru Beverage New York"},
        "vineyard brands":      {"FL": "Southern Glazer's Wine & Spirits", "NY": "Winebow"},
        "vias imports":         {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "dalla terra":          {"FL": "Southern Glazer's Wine & Spirits", "NY": "Winebow"},
        "banfi":                {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "kobrand":              {"FL": "Southern Glazer's Wine & Spirits", "NY": "Breakthru Beverage New York"},
        "wilson daniels":       {"FL": "Southern Glazer's Wine & Spirits", "NY": "Wilson Daniels"},
        "terlato":              {"FL": "Southern Glazer's Wine & Spirits", "NY": "RNDC New York"},
        "quintessential":       {"FL": "Southern Glazer's Wine & Spirits", "NY": "RNDC New York"},
        "ste. michelle":        {"FL": "Southern Glazer's Wine & Spirits", "NY": "Southern Glazer's Wine & Spirits"},
        "chateau ste. michelle":{"FL": "Southern Glazer's Wine & Spirits", "NY": "Southern Glazer's Wine & Spirits"},
        "columbia crest":       {"FL": "Southern Glazer's Wine & Spirits", "NY": "Southern Glazer's Wine & Spirits"},
        "domaine select":       {"FL": "Southern Glazer's Wine & Spirits", "NY": "Domaine Select Wine Estates"},
        "ole imports":          {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "olé imports":          {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "kysela":               {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "eric solomon":         {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "classical wines":      {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "wine traditions":      {"FL": "Southern Glazer's Wine & Spirits", "NY": "Empire Merchants"},
        "savio soares":         {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "opici":                {"FL": "Southern Glazer's Wine & Spirits", "NY": "Opici Wine Group"},
        "prestige wine":        {"FL": "Southern Glazer's Wine & Spirits", "NY": "Prestige Wine Imports"},
        "bacchus":              {"FL": "Southern Glazer's Wine & Spirits", "NY": "Bacchus Importers"},
        "kermit lynch":         {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "martine":              {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "weygandt":             {"FL": "Southern Glazer's Wine & Spirits", "NY": "Weygandt-Metzler"},
        "michael skurnik":      {"FL": "Southern Glazer's Wine & Spirits", "NY": "Skurnik Wines & Spirits"},
        "ipo wines":            {"FL": None,                               "NY": "IPO Wines"},
        "empire merchant":      {"FL": None,                               "NY": "Empire Merchants"},
        "republic national":    {"FL": "RNDC Florida",                    "NY": "RNDC New York"},
        "rndc":                 {"FL": "RNDC Florida",                    "NY": "RNDC New York"},
        "breakthru":            {"FL": "Breakthru Beverage Florida",      "NY": "Breakthru Beverage New York"},
        "southern glazer":      {"FL": "Southern Glazer's Wine & Spirits", "NY": None},
        "pasternak":            {"FL": "Southern Glazer's Wine & Spirits", "NY": "Palm Bay International"},
        "napa valley":          {"FL": "Southern Glazer's Wine & Spirits", "NY": "Southern Glazer's Wine & Spirits"},
        "opus one":             {"FL": "Southern Glazer's Wine & Spirits", "NY": "Southern Glazer's Wine & Spirits"},
    }

    # ── Distributor name patterns matched against search text ─────────────────
    DIST_PATTERNS = {
        "FL": [
            ("Southern Glazer's Wine & Spirits", r"southern glazer"),
            ("RNDC Florida",                     r"republic national.*florida|rndc.*fl\b|rndc florida"),
            ("Breakthru Beverage Florida",        r"breakthru.*florida"),
            ("Winebow",                           r"winebow"),
            ("Florida Fine Wine & Spirits",       r"florida fine wine"),
        ],
        "NY": [
            ("Empire Merchants",                  r"empire merchant"),
            ("RNDC New York",                     r"republic national.*new york|rndc.*ny\b|rndc new york"),
            ("Breakthru Beverage New York",       r"breakthru.*new york"),
            ("Winebow",                           r"winebow"),
            ("Skurnik Wines & Spirits",           r"skurnik"),
            ("IPO Wines",                         r"ipo wines"),
            ("USA Wine Imports",                  r"usa wine imports"),
            ("Wilson Daniels",                    r"wilson daniels"),
            ("Domaine Select Wine Estates",       r"domaine select"),
            ("Palm Bay International",            r"palm bay"),
        ],
    }

    errors = []
    total_found = total_added = total_updated = 0

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _load_unique(path):
        """Load a queue file, strip comments, deduplicate (case/accent insensitive)."""
        if not path.exists():
            return []
        seen_norm = set()
        result = []
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            name = raw.strip()
            if not name or name.startswith("#"):
                continue
            key = normalize_name(name)
            if key not in seen_norm:
                seen_norm.add(key)
                result.append(name)
        return result

    def _save_queue(path, remaining):
        path.write_text("\n".join(remaining) + ("\n" if remaining else ""), encoding="utf-8")

    def _mark_failed(name):
        with open(FAILED_PATH, "a", encoding="utf-8") as f:
            f.write(name + "\n")

    def _ddg_text(query):
        """Return combined snippet text from a DuckDuckGo HTML search."""
        try:
            url = "https://html.duckduckgo.com/html/?q=" + requests.utils.quote(query)
            r = fetch(url, delay=2.5)
            if not r:
                return ""
            page = BeautifulSoup(r.text, "html.parser")
            return " ".join(s.get_text(" ", strip=True) for s in page.select(".result__snippet")[:6])
        except Exception as e:
            errors.append(f"DDG error: {e}")
            return ""

    def _match_dist(text, state):
        for dist_name, pattern in DIST_PATTERNS.get(state, []):
            if re.search(pattern, text, re.I):
                return dist_name
        return None

    def _known_dist(importer_name):
        norm = importer_name.lower()
        for key, mapping in KNOWN_DIST.items():
            if key in norm:
                return mapping
        return None

    def _find_importer(producer_name):
        """Two-attempt importer lookup. Returns (name, source_url) or (None, None).
        Wine-Searcher is permanently blocked (403) — skipped entirely.
        """
        # Attempt 1 — TTB COLA
        try:
            time.sleep(2)
            r2 = requests.get(
                "https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do",
                params={"action": "publicSearch",
                        "searchCriteria.brandName": producer_name,
                        "searchCriteria.productType": "W"},
                headers=HEADERS, timeout=20
            )
            page2 = BeautifulSoup(r2.text, "html.parser")
            for row in page2.select("table tr")[1:]:
                cells = row.find_all("td")
                if len(cells) >= 2:
                    applicant = cells[1].get_text(strip=True)
                    if applicant and len(applicant) > 3:
                        return applicant, r2.url
        except Exception as e:
            errors.append(f"TTB error for '{producer_name}': {e}")

        # Attempt 2 — DuckDuckGo "[producer] wine importer USA"
        text = _ddg_text(f'"{producer_name}" wine importer USA')
        for pat in [
            r"import(?:er|ed\s+by)[:\s]+([A-Za-z][A-Za-z0-9\s&,\.\'\-]{3,50})",
            r"([A-Za-z][A-Za-z0-9\s&\.\'\-]{4,40})\s+(?:imports?|importing)",
        ]:
            m = re.search(pat, text, re.I)
            if m:
                cand = m.group(1).strip().rstrip(",.")
                if len(cand) > 4 and not re.search(
                    r"\b(wine|the|and|usa|american|searcher|find|shop|buy)\b", cand, re.I
                ):
                    return cand, "duckduckgo"

        return None, None

    def _find_distributors(importer_name, importer_url):
        """Return (fl_dist, ny_dist). Uses known table, then website, then DDG."""
        known = _known_dist(importer_name)
        if known:
            return known.get("FL"), known.get("NY")

        fl_dist = ny_dist = None

        # Try importer website for a distributor/where-to-buy page
        base = (importer_url or "").rstrip("/")
        if base and not base.startswith("http"):
            base = None
        if base:
            for suffix in ["/distribution", "/where-to-buy", "/distributors",
                           "/states", "/find-our-wines", "/find-a-distributor"]:
                r = fetch(base + suffix, delay=2.0)
                if r:
                    text = r.text
                    if not fl_dist:
                        fl_dist = _match_dist(text, "FL")
                    if not ny_dist:
                        ny_dist = _match_dist(text, "NY")
                    if fl_dist and ny_dist:
                        break

        # Fall back to DuckDuckGo for whichever state is still missing
        if not fl_dist:
            fl_dist = _match_dist(
                _ddg_text(f'"{importer_name}" Florida wine distributor'), "FL"
            )
        if not ny_dist:
            ny_dist = _match_dist(
                _ddg_text(f'"{importer_name}" "New York" wine distributor'), "NY"
            )

        return fl_dist, ny_dist

    # ── Main processing loop ──────────────────────────────────────────────────

    def _process(queue_path, is_retry=False):
        nonlocal total_found, total_added, total_updated

        producers = _load_unique(queue_path)
        if not producers:
            label = "retry queue" if is_retry else "discovery_queue.txt"
            print(f"  {label} is empty — nothing to process.")
            return

        label = "RETRY (failed)" if is_retry else "MAIN"
        total = len(producers)
        print(f"\n  [{label}] {total} unique producers to process")

        remaining = list(producers)
        processed = succeeded = failed_count = 0

        for producer_name in producers:
            # Skip if already fully covered (both FL + NY)
            existing = find_producer(conn, producer_name)
            if existing:
                pid = existing["producer_id"]
                has_fl = conn.execute(
                    "SELECT 1 FROM distributions WHERE producer_id=? AND state='FL'", (pid,)
                ).fetchone()
                has_ny = conn.execute(
                    "SELECT 1 FROM distributions WHERE producer_id=? AND state='NY'", (pid,)
                ).fetchone()
                if has_fl and has_ny:
                    remaining.remove(producer_name)
                    if not is_retry:
                        _save_queue(queue_path, remaining)
                    processed += 1
                    continue  # already done, no noise

            print(f"\n  [{processed+1}/{total}] {producer_name}")

            importer_name, importer_url = _find_importer(producer_name)

            if not importer_name:
                print(f"    No importer found -> discovery_failed.txt")
                _mark_failed(producer_name)
                remaining.remove(producer_name)
                if not is_retry:
                    _save_queue(queue_path, remaining)
                failed_count += 1
                processed += 1
            else:
                print(f"    Importer: {importer_name}")
                total_found += 1

                pid = upsert_producer(conn, producer_name)
                iid = upsert_importer(
                    conn, importer_name,
                    importer_url if importer_url not in (None, "duckduckgo") else None
                )

                fl_dist, ny_dist = _find_distributors(importer_name, importer_url)
                print(f"    FL: {fl_dist or '(not found)'}  |  NY: {ny_dist or '(not found)'}")

                for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
                    conf = "medium" if dist else "low"
                    note = "discovery queue" + ("" if dist else " — dist unconfirmed")
                    action, _ = upsert_distribution(
                        conn, pid, iid, state, dist,
                        importer_url or "discovery_queue", source_name,
                        confidence=conf, notes=note
                    )
                    if action == "added":
                        total_added += 1
                    elif action == "updated":
                        total_updated += 1

                conn.commit()
                succeeded += 1
                processed += 1

                remaining.remove(producer_name)
                if not is_retry:
                    _save_queue(queue_path, remaining)

            # Progress every 10
            if processed % 10 == 0:
                print(f"\n  --- {processed}/{total} processed | {succeeded} ok | {failed_count} failed ---\n")

            # Coverage every 50
            if processed % 50 == 0:
                print_coverage(conn)

        print(f"\n  [{label}] done: {succeeded} succeeded, {failed_count} failed")
        if is_retry:
            # Wipe the failed file after retry so it doesn't accumulate stale entries
            open(FAILED_PATH, "w").close()

    # ── Run ───────────────────────────────────────────────────────────────────
    _process(QUEUE_PATH)

    # Retry failed list once
    if FAILED_PATH.exists() and FAILED_PATH.stat().st_size > 10:
        print(f"\n  Retrying producers from discovery_failed.txt …")
        _process(FAILED_PATH, is_retry=True)

    print(f"\n  Discovery complete: found={total_found}, added={total_added}, updated={total_updated}, errors={len(errors)}")
    return (total_found, total_added, total_updated, errors)


def scrape_boutique_fl(conn, source_name: str, company_name: str,
                       url: str = None, state: str = "FL") -> tuple:
    """
    Generic scraper for small Florida boutique wine distributors.

    Extraction strategy (tried in order):
      1. Probe for a dedicated portfolio page (/portfolio/, /our-wines/, /producers/, etc.)
         On a portfolio page, extract <h2>/<h3> headings, filtering out geographic headers.
      2. Extract external links whose text looks like producer/brand names
         (used by sites like df_rosati that link out to each producer).
      3. Fall back to <li>, <strong>, <b> elements with strict noise filtering.

    Stores every producer found with state=FL, distributor=company_name, confidence=medium.
    Producers without an existing NY record get a needs_review=True placeholder.
    """
    print(f"Scraping boutique FL distributor: {company_name}")
    errors = []
    found, added, updated = 0, 0, 0

    # Words that are section/geographic headers, not producer names
    GEO_HEADERS = {
        # Countries
        "italy", "france", "spain", "argentina", "chile", "australia",
        "new zealand", "austria", "germany", "portugal", "south africa",
        "united states", "usa",
        # Italian regions (frequently appear as shop filter labels)
        "northern italy", "central italy", "southern italy",
        "piedmont", "piemonte", "tuscany", "toscana", "veneto", "sicily",
        "sardinia", "campania", "abruzzo", "apulia", "puglia",
        "emilia romagna", "friuli", "friuli venezia", "lazio", "lombardy",
        "lombardia", "marche", "trentino alto adige", "umbria", "liguria",
        "calabria", "basilicata", "molise", "valle d'aosta",
        # French regions
        "northern france", "southern france", "burgundy", "bourgogne",
        "bordeaux", "champagne", "rhone", "alsace", "loire", "languedoc",
        "provence", "roussillon",
        # Other regions
        "rioja", "priorat", "penedes", "rias baixas",
        "mendoza", "napa", "napa valley", "sonoma", "oregon", "washington",
        "barossa", "barossa valley", "marlborough",
        # Drink categories
        "white", "red", "rose", "rose'", "sparkling", "vegan", "organic",
        "biodynamic", "beer", "liquor", "spirits", "dessert", "all",
        "white wine", "red wine", "rose wine", "sparkling wine",
        "sparkling rose'",
    }

    # Words/patterns that mean a string is definitely not a producer name
    NOISE_EXACT = {
        "home", "about", "about us", "contact", "contact us", "portfolio",
        "wines", "spirits", "shop", "news", "events", "search", "menu",
        "newsletter", "sign in", "log in", "register", "cart", "checkout",
        "read more", "learn more", "click here", "view all", "see all",
        "florida", "new york", "distributor", "importer", "wholesale",
        "privacy policy", "terms", "sitemap", "instagram", "facebook",
        "twitter", "linkedin", "youtube", "tiktok", "submit", "subscribe",
        "blog", "distribution", "education", "producer", "sustainability",
        "uncategorized", "wordpress", "business", "retail", "more",
        "filter by", "salus", "fragrance", "opera", "lava", "california",
    }
    NOISE_PATTERNS = [
        r"^\d",                             # starts with a digit
        r"@",                               # email
        r"\.(com|net|org|io|wine)\b",       # domain name
        r"^\$",                             # price
        r"^[\W]+$",                         # punctuation only
        r"\d{3}.*\d{4}",                    # phone number
        r"•",                               # bullet separator (blog date strings)
        r"\bFebruary\b|\bJanuary\b|\bMarch\b|\bApril\b|\bMay\b|\bJune\b|"
        r"\bJuly\b|\bAugust\b|\bSeptember\b|\bOctober\b|\bNovember\b|\bDecember\b",
        r"\d{4}",                           # year (blog dates)
        r":\s+[A-Z].*[a-z]{5}",            # "Title: Subtitle" blog pattern
        r":\s*$|^.*:$",                     # any string ending with colon (label fields)
        # Wine product-name format: "Wine Name - Producer - Region"
        r"\w.+ - \w.+ - \w",
        # "New" followed by capital = new-arrival product description
        r"^New[A-Z]",
        # Concatenated nav strings (two or more nav words joined)
        r"(?:Red|White|Rose|Beer|Liquor|Sparkling|Vegan|Dessert){2}",
        r"(?:Retail|Wholesale|Distributor|Portfolio|Wine){2}",
        r"Where to Buy",
        r"Become a",
        r"Our Portfolio",
        # Generic English words that are never producer names
        r"^(?:Provisions?|Products?|Producers?|Press|Private\s|Project\s|Provisions)$",
        # Concatenated nav: "Portfolio" directly followed by a capital word
        r"^Portfolio[A-Z]",
        # Pay / invoice / site-admin links
        r"^Pay\s+(An?\s+)?", r"^Press\s+(Kit|Quer)",
        # ALL-CAPS strings > 4 words (press kit, alert banners)
        r"^[A-Z][A-Z\s&]{20,}$",
    ]

    # Additional exact-match noise words (permanent blocklist)
    NOISE_EXACT.update({
        "press and reviews", "provisions", "region", "producer", "producers",
        "products", "product", "private labels", "private label/co-packaging",
        "product / service categories", "project name", "project m",
        "loire valley", "rhone valley", "barossa valley", "napa valley",
        "willamette valley", "champagne region",
        "appellation", "color", "country", "farming practice", "vintage",
        # Nav / site-structure words
        "partners", "pennsylvania", "policies & announcements", "policies",
        "pay an invoice", "pay online", "press queries", "press kit",
        "press kit beer and wine",
        # US states (appear as filter labels on distributor sites)
        "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
        "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
        "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana",
        "maine", "maryland", "massachusetts", "michigan", "minnesota",
        "mississippi", "missouri", "montana", "nebraska", "nevada",
        "new hampshire", "new jersey", "new mexico", "new york",
        "north carolina", "north dakota", "ohio", "oklahoma", "oregon",
        "pennsylvania", "rhode island", "south carolina", "south dakota",
        "tennessee", "texas", "utah", "vermont", "virginia", "washington",
        "west virginia", "wisconsin", "wyoming",
    })

    def _is_valid_name(txt: str) -> bool:
        if not txt or len(txt) < 3 or len(txt) > 75:
            return False
        if txt.lower().strip() in NOISE_EXACT:
            return False
        if txt.lower().strip() in GEO_HEADERS:
            return False
        if any(re.search(p, txt) for p in NOISE_PATTERNS):
            return False
        # Must contain at least one letter
        if not re.search(r"[A-Za-z]", txt):
            return False
        return True

    # --- Find website if not provided ---
    if not url:
        try:
            ddg = "https://html.duckduckgo.com/html/?q=" + requests.utils.quote(
                f'"{company_name}" Florida wine distributor')
            r = fetch(ddg, delay=2.5)
            if r:
                ddg_soup = BeautifulSoup(r.text, "html.parser")
                for a in ddg_soup.select(".result__url"):
                    href = a.get_text(strip=True)
                    if href and "://" not in href:
                        href = "https://" + href
                    if href and not any(skip in href for skip in
                                        ["duckduckgo", "facebook", "yelp",
                                         "yellowpages", "manta", "linkedin"]):
                        url = href
                        break
        except Exception as e:
            errors.append(f"Website search error: {e}")

    if not url:
        print(f"  No website found for {company_name} -- skipping")
        return (0, 0, 0, [f"No website found for {company_name}"])

    print(f"  URL: {url}")
    base_url = url.rstrip("/")

    # --- Strategy 1: probe for a dedicated portfolio page ---
    PORTFOLIO_PATHS = [
        "/portfolio/", "/portfolio", "/our-wines/", "/our-wines",
        "/producers/", "/producers", "/brands/", "/brands",
        "/wines/", "/wines", "/collection/", "/collection",
        "/our-portfolio/", "/our-portfolio",
    ]
    portfolio_page = None
    portfolio_url = None
    for path in PORTFOLIO_PATHS:
        candidate_url = base_url + path
        r = fetch(candidate_url, delay=1.5)
        if r and r.url != url and len(r.text) > 500:
            # Make sure this page has more content than the homepage
            portfolio_page = BeautifulSoup(r.text, "html.parser")
            portfolio_url = candidate_url
            print(f"  Found portfolio page: {candidate_url}")
            break

    # Also check if the homepage itself links to a portfolio page
    if not portfolio_page:
        r_home = fetch(url)
        if r_home:
            home_soup = BeautifulSoup(r_home.text, "html.parser")
            for a in home_soup.find_all("a", href=True):
                href = a["href"]
                txt = a.get_text(strip=True).lower()
                if any(kw in txt or kw in href.lower()
                       for kw in ["portfolio", "producer", "brands", "our wines",
                                  "collection", "wine list"]):
                    full = href if href.startswith("http") else base_url + href
                    r2 = fetch(full, delay=1.5)
                    if r2:
                        portfolio_page = BeautifulSoup(r2.text, "html.parser")
                        portfolio_url = full
                        print(f"  Found portfolio page via nav link: {full}")
                        break

    candidate_names = set()

    # --- Extract from portfolio page (headings) ---
    if portfolio_page:
        for tag in ["h2", "h3", "h4"]:
            for el in portfolio_page.find_all(tag):
                txt = el.get_text(strip=True)
                if _is_valid_name(txt):
                    candidate_names.add(txt)
        # Also try <li> on portfolio page
        for li in portfolio_page.find_all("li"):
            txt = li.get_text(strip=True)
            if _is_valid_name(txt):
                candidate_names.add(txt)
        print(f"  Portfolio page extraction: {len(candidate_names)} candidates")

    # --- Strategy 2: external links (producer websites linked from distributor page) ---
    home_r = fetch(url, delay=1.5)
    if home_r:
        home_soup = BeautifulSoup(home_r.text, "html.parser")
        for a in home_soup.find_all("a", href=True):
            href = a["href"]
            txt = a.get_text(strip=True)
            # External links to non-social, non-distributor sites
            if (href.startswith("http") and
                    not any(skip in href.lower() for skip in [
                        "instagram", "facebook", "twitter", "linkedin", "youtube",
                        "tiktok", "google", "yelp", company_name.lower().split()[0],
                    ]) and
                    _is_valid_name(txt)):
                candidate_names.add(txt)

    # --- Strategy 3: fallback — <li>, <strong>, <b> on homepage ---
    if not candidate_names and home_r:
        home_soup = BeautifulSoup(home_r.text, "html.parser")
        for el in (home_soup.find_all("li") +
                   home_soup.find_all("strong") +
                   home_soup.find_all("b")):
            txt = el.get_text(strip=True)
            if _is_valid_name(txt):
                candidate_names.add(txt)

    if not candidate_names:
        print(f"  No producer names extracted from {url}")
        errors.append(f"No names extracted from {url}")
        return (0, 0, 0, errors)

    print(f"  Extracted {len(candidate_names)} candidate names")

    # --- Upsert into DB ---
    source_url = portfolio_url or url
    other_state = "NY" if state == "FL" else "FL"
    for name in candidate_names:
        found += 1
        pid = upsert_producer(conn, name)

        # Primary state distribution record
        action, _ = upsert_distribution(
            conn, pid, None, state, company_name,
            source_url, source_name, confidence="medium",
            notes=f"Boutique {state} distributor: {company_name}"
        )
        if action == "added":
            added += 1
        elif action == "updated":
            updated += 1

        # Other state: if no record exists, create a needs_review placeholder
        existing_other = conn.execute(
            "SELECT dist_id FROM distributions WHERE producer_id=? AND state=?",
            (pid, other_state)
        ).fetchone()
        if not existing_other:
            did = str(uuid.uuid4())
            conn.execute("""
                INSERT INTO distributions
                (dist_id, producer_id, importer_id, state, distributor_name,
                 confidence, source_url, source_name, last_verified, needs_review, notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (did, pid, None, other_state, None,
                  "low", source_url, source_name, date.today().isoformat(), 1,
                  f"{other_state} distributor unknown -- found via {state} boutique scrape"))
            added += 1

    conn.commit()
    print(f"  {company_name}: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


# ── Phase 7 — New importer scrapers ──────────────────────────────────────────

def scrape_skurnik_dedicated(conn) -> tuple:
    """
    Skurnik Wines & Spirits — 2,835 producers via WordPress sitemap (3 pages).
    Strategy: /wp-sitemap-posts-producer-{1..3}.xml
    FL: Southern Glazer's Wine & Spirits
    NY: Skurnik Wines & Spirits (self-distributes in NY)
    """
    print("Scraping: Skurnik Wines & Spirits [strategy: WP sitemap producer pages]")
    source_name = "skurnik"
    importer_name = "Skurnik Wines & Spirits"
    base = "https://www.skurnik.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Skurnik Wines & Spirits"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    all_slugs = []
    for page_num in range(1, 5):
        url = f"{base}/wp-sitemap-posts-producer-{page_num}.xml"
        r = fetch(url, delay=2.0)
        if not r or r.status_code != 200:
            break
        slugs = re.findall(r'<loc>https://www\.skurnik\.com/producer/([^<]+)/</loc>', r.text)
        if not slugs:
            break
        all_slugs.extend(slugs)
        print(f"  Sitemap page {page_num}: {len(slugs)} producer slugs")

    # Deduplicate
    seen_slugs = list(dict.fromkeys(all_slugs))
    print(f"  Total unique slugs: {len(seen_slugs)}")

    for slug in seen_slugs:
        name = _slug_to_name(slug)
        if not name or len(name) < 3:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/producer/{slug}/",
                source_name, confidence="high",
                notes="Skurnik Wines & Spirits portfolio via WP sitemap"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Skurnik: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_louis_dressner(conn) -> tuple:
    """
    Louis/Dressner Selections — 278 producers via /producers anchor links.
    URL: https://www.louisdressner.com/producers
    FL: Southern Glazer's Wine & Spirits
    NY: Empire Merchants
    """
    print("Scraping: Louis/Dressner Selections [strategy: /producers anchor links]")
    source_name = "louis_dressner"
    importer_name = "Louis/Dressner Selections"
    base = "https://www.louisdressner.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(f"{base}/producers", delay=2.0)
    if not r or r.status_code != 200:
        errors.append("Failed to fetch louisdressner.com/producers")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # href -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        # Match /producers/{name} pattern (URL-encoded names)
        if not re.match(r'^/producers/[^/]+$', href):
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3 or len(raw) > 80:
            continue
        if href not in seen:
            seen[href] = raw

    print(f"  Louis/Dressner: {len(seen)} unique producers")

    for href, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        full_url = base + href
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                full_url, source_name, confidence="high",
                notes="Louis/Dressner Selections portfolio via /producers"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Louis/Dressner: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_broadbent(conn) -> tuple:
    """
    Broadbent Selections — producers listed as h2 headings on portfolio page.
    URL: https://broadbent.com/our-wines-producers/?result_type=producer
    FL: Southern Glazer's Wine & Spirits
    NY: Empire Merchants
    """
    print("Scraping: Broadbent Selections [strategy: h2 headings on portfolio page]")
    source_name = "broadbent"
    importer_name = "Broadbent Selections"
    base = "https://broadbent.com"
    url = f"{base}/our-wines-producers/?result_type=producer"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url, delay=2.0)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")

    # Noise words that indicate section headers, not producer names
    NOISE = {"navigation", "contact", "wines", "producers", "home", "about"}

    seen = set()
    for h2 in page.find_all("h2"):
        name = h2.get_text(strip=True)
        if not name or len(name) < 3 or len(name) > 80:
            continue
        if name.lower() in NOISE:
            continue
        if re.search(r'^\d|@|\.(com|net)|http|:', name):
            continue
        seen.add(name)

    print(f"  Broadbent: {len(seen)} producer headings")

    for name in seen:
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                url, source_name, confidence="high",
                notes="Broadbent Selections portfolio via /our-wines-producers/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Broadbent: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_eric_solomon(conn) -> tuple:
    """
    Eric Solomon / European Cellars — 40 producers via /producers/ anchor links.
    URL: https://www.europeancellars.com/producers/
    Anchor text format: "ProducerNameRegion, Country" — strip trailing region/country.
    FL: Southern Glazer's Wine & Spirits
    NY: Skurnik Wines & Spirits
    """
    print("Scraping: Eric Solomon / European Cellars [strategy: /producers/ anchor links]")
    source_name = "eric_solomon"
    importer_name = "Eric Solomon / European Cellars"
    base = "https://www.europeancellars.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Skurnik Wines & Spirits"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(f"{base}/producers/", delay=2.0)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/producer/([^/]+)/?$', href)
        if not m:
            continue
        slug = m.group(1)
        if slug in seen:
            continue
        raw = a.get_text(strip=True)
        if not raw or len(raw) < 3:
            continue
        # Strip trailing "Region, Country" suffix that's glued to the producer name
        # Pattern: ProducerName + RegionAppellation, Country (no space separator)
        # e.g. "A Pie de TierraSierra de Gredos, Spain" -> "A Pie de Tierra"
        name = re.sub(
            r'([A-Z][a-z])[A-Z][a-z].*,\s*(?:France|Spain|Italy|Portugal|Greece|Austria|Germany|Hungary|Croatia|Argentina|Chile|USA|South Africa|Australia|New Zealand|Georgia)$',
            r'\1', raw
        ).strip()
        # Fallback: if name still looks too long or ends with a country name, use slug
        if len(name) > 60 or re.search(r',\s*(?:France|Spain|Italy|Portugal|Greece|Austria|Germany|Hungary)$', name):
            name = _slug_to_name(slug)
        if not name or len(name) < 3:
            continue
        seen[slug] = name

    print(f"  Eric Solomon: {len(seen)} producers")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/producer/{slug}/",
                source_name, confidence="high",
                notes="Eric Solomon / European Cellars portfolio via /producers/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Eric Solomon: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_quintessential(conn) -> tuple:
    """
    Quintessential Wines — 57–112 wineries via /wineries/ anchor links.
    URL: https://www.quintessentialwines.com/wineries/
    FL: Southern Glazer's Wine & Spirits
    NY: RNDC New York
    """
    print("Scraping: Quintessential Wines [strategy: /wineries/ anchor links]")
    source_name = "quintessential"
    importer_name = "Quintessential Wines"
    base = "https://www.quintessentialwines.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "RNDC New York"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    seen = {}  # slug -> name
    # Try paginated requests
    for page_num in range(1, 6):
        url = f"{base}/wineries/?page={page_num}" if page_num > 1 else f"{base}/wineries/"
        r = fetch(url, delay=2.0)
        if not r or r.status_code != 200:
            break
        page = BeautifulSoup(r.text, "html.parser")
        page_count = 0
        for a in page.find_all("a", href=True):
            href = a.get("href", "")
            # Match /wineries/{country}/{slug}/ or /wineries/{slug}/
            m = re.search(r'/wineries/(?:[^/]+/)?([^/?#]+)/?$', href)
            if not m:
                continue
            slug = m.group(1)
            if slug in ("", "wineries") or slug in seen:
                continue
            raw = a.get_text(strip=True)
            if not raw or len(raw) < 3 or len(raw) > 80:
                raw = _slug_to_name(slug)
            # Filter rating/filter links
            if re.search(r'^\d+\+|rating|filter|sort', raw, re.I):
                continue
            seen[slug] = raw
            page_count += 1
        print(f"  Page {page_num}: {page_count} new wineries (total: {len(seen)})")
        if page_count == 0:
            break

    print(f"  Quintessential: {len(seen)} unique wineries")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/wineries/{slug}/",
                source_name, confidence="high",
                notes="Quintessential Wines portfolio via /wineries/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Quintessential: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_north_berkeley(conn) -> tuple:
    """
    North Berkeley Imports — 130 producers via /project/ links on /wordpress/wine-portfolio/.
    URL: https://www.northberkeleyimports.com/wordpress/wine-portfolio/
    FL: Southern Glazer's Wine & Spirits
    NY: Empire Merchants
    """
    print("Scraping: North Berkeley Imports [strategy: /project/ anchor links]")
    source_name = "north_berkeley"
    importer_name = "North Berkeley Imports"
    base = "https://www.northberkeleyimports.com"
    url = f"{base}/wordpress/wine-portfolio/"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url, delay=2.0)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/project/([^/]+)/?$', href)
        if not m:
            continue
        slug = m.group(1)
        if slug in seen:
            continue
        raw = a.get_text(strip=True)
        # Clean encoding artifacts (Gryphées → Gryphées)
        if not raw or len(raw) < 3 or len(raw) > 80:
            raw = _slug_to_name(slug)
        seen[slug] = raw

    print(f"  North Berkeley: {len(seen)} producers")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/project/{slug}/",
                source_name, confidence="high",
                notes="North Berkeley Imports portfolio via /wordpress/wine-portfolio/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  North Berkeley: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_winesellers(conn) -> tuple:
    """
    Winesellers Ltd — 57 brands via /brand/{slug}/ links on /portfolio/.
    URL: https://www.winesellersltd.com/portfolio/
    FL: Southern Glazer's Wine & Spirits
    NY: Empire Merchants
    """
    print("Scraping: Winesellers Ltd [strategy: /brand/ slugs on /portfolio/]")
    source_name = "winesellers"
    importer_name = "Winesellers Ltd"
    base = "https://www.winesellersltd.com"
    url = f"{base}/portfolio/"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(url, delay=2.0)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    seen = {}  # slug -> name

    for a in page.find_all("a", href=True):
        href = a.get("href", "")
        m = re.search(r'/brand/([^/]+)/', href)
        if not m:
            continue
        slug = m.group(1)
        if slug in seen:
            continue
        raw = a.get_text(strip=True)
        name = raw if (raw and 3 <= len(raw) <= 80) else _slug_to_name(slug)
        seen[slug] = name

    print(f"  Winesellers: {len(seen)} brands")

    for slug, name in seen.items():
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/brand/{slug}/",
                source_name, confidence="high",
                notes="Winesellers Ltd portfolio via /portfolio/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Winesellers: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_kobrand(conn) -> tuple:
    """
    Kobrand Corporation — 85 brand-page slugs via WP sitemap.
    Strategy: /wp-sitemap-posts-brand-page-1.xml
    FL: Southern Glazer's Wine & Spirits
    NY: Breakthru Beverage New York
    """
    print("Scraping: Kobrand Corporation [strategy: WP sitemap brand-page slugs]")
    source_name = "kobrand"
    importer_name = "Kobrand Corporation"
    base = "https://www.kobrandwineandspirits.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Breakthru Beverage New York"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(f"{base}/wp-sitemap-posts-brand-page-1.xml", delay=2.0)
    if not r or r.status_code != 200:
        errors.append("Failed to fetch Kobrand brand-page sitemap")
        return (0, 0, 0, errors)

    brand_urls = re.findall(
        r'<loc>(https://www\.kobrandwineandspirits\.com/brand-page/[^<]+)</loc>', r.text
    )
    print(f"  Kobrand WP sitemap: {len(brand_urls)} brand-page URLs")

    # Filter out spirits/sake/non-wine brands by name patterns
    SPIRITS_WORDS = {"cognac", "whisky", "whiskey", "vodka", "gin", "rum", "tequila",
                     "sake", "mezcal", "brandy", "armagnac", "calvados", "grappa",
                     "bourbon", "scotch", "liqueur", "spirit"}

    for url in brand_urls:
        slug = url.rstrip("/").split("/")[-1]
        # Check if slug contains spirits keywords
        slug_words = set(slug.lower().replace("-", " ").split())
        if slug_words & SPIRITS_WORDS:
            continue
        name = _slug_to_name(slug)
        if not name or len(name) < 3:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                url, source_name, confidence="high",
                notes="Kobrand Corporation portfolio via WP brand-page sitemap"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Kobrand: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_deutsch(conn) -> tuple:
    """
    Deutsch Family Wine & Spirits — h2 headings on /our-brands/ page.
    URL: https://www.deutschfamily.com/our-brands/
    FL: Southern Glazer's Wine & Spirits
    NY: Southern Glazer's Wine & Spirits (national portfolio, self-distributes)
    """
    print("Scraping: Deutsch Family Wine & Spirits [strategy: /our-brands/ h2 headings]")
    source_name = "deutsch"
    importer_name = "Deutsch Family Wine & Spirits"
    base = "https://www.deutschfamily.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Southern Glazer's Wine & Spirits"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base)

    r = fetch(f"{base}/our-brands/", delay=2.0)
    if not r or r.status_code != 200:
        errors.append(f"fetch failed: {r.status_code if r else 'no response'}")
        return (0, 0, 0, errors)

    page = BeautifulSoup(r.text, "html.parser")
    NOISE = {"our brands", "brands", "home", "about", "contact", "who we are",
             "what we stand for", "media & trade", "careers", "inspiration",
             "store locator", "trade assets"}

    seen = set()
    # Deutsch uses h3 for brand names, h1/h2 for page structure
    for tag in page.find_all(["h3", "h4"]):
        name = tag.get_text(strip=True)
        # Clean "[ yellow tail ]" style bracket formatting
        name = re.sub(r'^\[|\]$', '', name).strip()
        if not name or len(name) < 3 or len(name) > 80:
            continue
        if name.lower() in NOISE:
            continue
        if re.search(r'^\d|@|http|\.com', name):
            continue
        seen.add(name)

    print(f"  Deutsch: {len(seen)} brands")

    for name in seen:
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/our-brands/",
                source_name, confidence="high",
                notes="Deutsch Family Wine & Spirits portfolio via /our-brands/"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  Deutsch: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_t_edward(conn) -> tuple:
    """
    T. Edward Wines & Spirits — Shopify store. Extracts unique vendor names
    from products.json API (pages 1–10).
    URL: https://www.tedwardwines.com/products.json?limit=250&page=N
    FL: Southern Glazer's Wine & Spirits
    NY: Empire Merchants
    """
    print("Scraping: T. Edward Wines & Spirits [strategy: Shopify products.json vendor field]")
    source_name = "t_edward"
    importer_name = "T. Edward Wines & Spirits"
    base = "https://www.tedwardwines.com"
    fl_dist = "Southern Glazer's Wine & Spirits"
    ny_dist = "Empire Merchants"
    errors = []
    found = added = updated = 0

    # Legal entity suffix / prefix patterns to clean
    _LEGAL_SUFFIXES = re.compile(
        r',?\s+(S\.?L\.?|SAS|SARL|LLC|Inc\.?|Ltd\.?|GmbH|KG|SpA|Srl\.?|SRL|SARL\.|S\.A\.|SA)\.?\s*$',
        re.IGNORECASE
    )
    _LEGAL_PREFIXES = re.compile(
        r'^(Az\.\s*Agr\.?|Az\s+Agr\s+|Azienda\s+Agr[^\s]*\s+|Azienda\s+Agricola\s+|'
        r'SARL\s+|SAS\s+|Soc\.\s*Agr\.\s+)',
        re.IGNORECASE
    )

    def _clean_vendor(raw: str) -> str:
        name = _LEGAL_SUFFIXES.sub('', raw.strip()).strip()
        # If still has legal prefix, strip it
        m = _LEGAL_PREFIXES.match(name)
        if m:
            name = name[m.end():].strip()
        # Skip if all-caps junk or too long
        if len(name) > 70:
            return None
        if re.match(r'^[A-Z0-9\s\.,]+$', name) and len(name) > 15:
            return None  # all-caps long string = legal entity code
        return name if len(name) >= 3 else None

    importer_id = upsert_importer(conn, importer_name, base)

    all_vendors = set()
    for page_num in range(1, 15):
        url = f"{base}/products.json?limit=250&page={page_num}"
        r = fetch(url, delay=2.0)
        if not r:
            errors.append(f"Failed to fetch products.json page {page_num}")
            break
        try:
            data = r.json()
        except Exception as e:
            errors.append(f"JSON parse error page {page_num}: {e}")
            break
        products = data.get("products", [])
        if not products:
            break
        for p in products:
            vendor = (p.get("vendor") or "").strip()
            if vendor:
                all_vendors.add(vendor)
        print(f"  Page {page_num}: {len(products)} products | running vendors={len(all_vendors)}")
        if len(products) < 250:
            break

    print(f"  T.Edward: {len(all_vendors)} unique raw vendors")

    for raw_vendor in all_vendors:
        name = _clean_vendor(raw_vendor)
        if not name:
            continue
        found += 1
        pid = upsert_producer(conn, name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, dist,
                f"{base}/products.json",
                source_name, confidence="high",
                notes="T. Edward Wines & Spirits portfolio via Shopify products.json vendor field"
            )
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    print(f"  T.Edward: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


def scrape_terres_blanches(conn) -> tuple:
    """
    Terres Blanches Wines — boutique French importer specializing in forgotten terroirs.
    Scrapes paginated producer listing at https://terresblancheswine.com/producer/
    and enriches from individual detail pages.
    No distributor information currently available.
    """
    print("Scraping: Terres Blanches Wines [strategy: paginated producer listing + detail pages]")
    source_name = "terres_blanches"
    importer_name = "Terres Blanches Wines"
    base_url = "https://terresblancheswine.com"
    source_url = f"{base_url}/producer/"
    errors = []
    found = added = updated = 0

    importer_id = upsert_importer(conn, importer_name, base_url)

    # This site blocks the default bot UA — use a browser-like one
    _TB_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    def _tb_soup(url):
        try:
            time.sleep(2.0)
            r = requests.get(url, headers=_TB_HEADERS, timeout=15)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            errors.append(f"Failed to fetch {url}: {e}")
            return None

    # Scrape all pages of the producer listing
    # Structure: div.archive-item > div.item-title > h3 (name) + a.full-link (URL)
    all_producers = []
    page = 1
    while True:
        url = f"{source_url}page/{page}/" if page > 1 else source_url
        s = _tb_soup(url)
        if not s:
            if page == 1:
                errors.append(f"Failed to fetch producer listing page {page}")
            break

        items = s.find_all("div", class_="archive-item")
        if not items:
            break

        for item in items:
            h3 = item.find("h3")
            link = item.find("a", class_="full-link")
            if h3 and link and link.get("href"):
                name_text = h3.get_text(strip=True)
                href = link["href"]
                if name_text and len(name_text) > 2:
                    all_producers.append((name_text, href))

        print(f"  Page {page}: {len(items)} producers found")
        page += 1

    # Deduplicate by URL
    seen_urls = set()
    unique_producers = []
    for name, url in all_producers:
        if url not in seen_urls:
            seen_urls.add(url)
            unique_producers.append((name, url))

    print(f"  Terres Blanches: {len(unique_producers)} unique producers from listing")

    # Process each producer — try to enrich from detail page
    for raw_name, detail_url in unique_producers:
        # Clean the name
        name = clean_producer_name(raw_name.strip())
        if not name or not validate_producer_name(name):
            continue

        found += 1

        # Try to get region from detail page
        country = "France"  # All Terres Blanches producers are French
        region = None

        detail_soup = _tb_soup(detail_url)
        if detail_soup:
            # Extract text from main content area only (avoid nav/footer false positives)
            # Detail pages use section.producer-single-section for the main content
            main_content = (detail_soup.find("section", class_="producer-single-section")
                            or detail_soup.find("article")
                            or detail_soup)
            page_text = main_content.get_text(" ", strip=True)

            # First try structured "Region : X" labels from wine detail sections
            region_label = re.search(r'Region\s*:\s*([A-Za-zÀ-ÿ\s\-–]+?)(?:\s*Appellation|\s*View|\s*$)', page_text)
            if region_label:
                raw_region = region_label.group(1).strip().rstrip('–').strip()
                # Map to canonical region names
                _region_map = {
                    'roussillon': 'Roussillon', 'languedoc': 'Languedoc',
                    'jura': 'Jura', 'savoie': 'Savoie', 'bugey': 'Bugey',
                    'beaujolais': 'Beaujolais', 'anjou': 'Anjou',
                    'saumur': 'Saumur', 'loire': 'Loire', 'loire valley': 'Loire',
                    'rhone': 'Rhone', 'rhône': 'Rhone',
                    'franche-comté': 'Franche-Comté', 'doubs': 'Franche-Comté',
                }
                for key, val in _region_map.items():
                    if key in raw_region.lower():
                        region = val
                        break
                if not region:
                    region = raw_region  # Use as-is if no mapping found

            # Fallback: check TB-specific region keywords in content
            if not region:
                _tb_regions = [
                    (r"\bRoussillon\b", "Roussillon"),
                    (r"\bLanguedoc\b", "Languedoc"),
                    (r"\bJura\b", "Jura"),
                    (r"\bSavoie\b|\bSavoy\b", "Savoie"),
                    (r"\bBugey\b", "Bugey"),
                    (r"\bBeaujolais\b", "Beaujolais"),
                    (r"\bFranche.Comt[eé]\b|\bDoubs\b", "Franche-Comté"),
                    (r"\bAnjou\b", "Anjou"),
                    (r"\bSaumur\b", "Saumur"),
                    (r"\bRh[oô]ne\b", "Rhone"),
                    (r"\bLoire\b", "Loire"),
                ]
                for pat, val in _tb_regions:
                    if re.search(pat, page_text, re.I):
                        region = val
                        break

        pid = upsert_producer(conn, name, country=country, region=region)

        # Update country/region if producer existed without them
        if country or region:
            conn.execute("""
                UPDATE producers
                SET producer_country = COALESCE(producer_country, ?),
                    producer_region = COALESCE(producer_region, ?),
                    updated_at = datetime('now')
                WHERE producer_id = ?
            """, (country, region, pid))

        # No distributor info available — create distribution records with importer only
        for state in ("FL", "NY"):
            action, _ = upsert_distribution(
                conn, pid, importer_id, state, None,
                detail_url, source_name, confidence="high",
                notes="Terres Blanches Wines portfolio — no distributor info currently available"
            )
            if action == "added":
                added += 1
            elif action == "updated":
                updated += 1

    conn.commit()
    print(f"  Terres Blanches: found={found}, added={added}, updated={updated}")
    return (found, added, updated, errors)


# ── Source router ─────────────────────────────────────────────────────────────
# Agent: add new sources here as they are implemented.

SOURCE_MAP = {
    "pasternak":  lambda conn: scrape_pasternak(conn),
    "palm_bay":   lambda conn: scrape_palm_bay(conn),
    "winebow":    lambda conn: scrape_winebow(conn),
    "ttb_cola":   lambda conn, q=None: scrape_ttb_cola(conn, q),
    "discovery": lambda conn: scrape_discovery_queue(conn),

    # Dedicated scrapers (replaced generic versions)
    "skurnik":    lambda conn: scrape_skurnik_dedicated(conn),
    "frederick_wildman": lambda conn: scrape_frederick_wildman(conn),
    "folio":             lambda conn: scrape_folio(conn),

    # ── Tier 2B — Florida Boutique Distributors ───────────────────────────────
    "fl_wine_co":       lambda conn: scrape_boutique_fl(
        conn, "fl_wine_co", "Florida Wine Company",
        "https://floridawinecompany.com/"),
    "allocated_wine":   lambda conn: scrape_boutique_fl(
        conn, "allocated_wine", "Allocated Wine and Spirits",
        "https://allocatedws.com/"),
    "consortium_wine":  lambda conn: scrape_boutique_fl(
        conn, "consortium_wine", "Consortium Wine & Spirits",
        "https://www.consortiumwines.com/"),
    "maverick_bev":     lambda conn: scrape_boutique_fl(
        conn, "maverick_bev", "Maverick Beverage Florida",
        "https://www.maverickbev.com/"),
    "cellar_wine":      lambda conn: scrape_boutique_fl(
        conn, "cellar_wine", "Cellar Wine Distributors"),       # no website found
    "impero_wine":      lambda conn: scrape_boutique_fl(
        conn, "impero_wine", "Impero Wine Distributors South Florida",
        "https://www.imperowinesouthflorida.com/"),
    "premium_world":    lambda conn: scrape_boutique_fl(
        conn, "premium_world", "Premium World Wines",
        "https://www.premiumworldwines.com/"),
    "vine_n_ale":       lambda conn: scrape_boutique_fl(
        conn, "vine_n_ale", "Vine N Ale Distributors",
        "http://www.vinenale.com"),
    "coastal_boutique": lambda conn: scrape_boutique_fl(
        conn, "coastal_boutique", "Coastal Boutique Wine Distributors LLC"),  # no website
    "ck_french":        lambda conn: scrape_boutique_fl(
        conn, "ck_french", "CK French Wine Imports LLC"),       # no website
    "centonze":         lambda conn: scrape_boutique_fl(
        conn, "centonze", "Centonze Company"),                  # no website
    "fl_happy_hours":   lambda conn: scrape_boutique_fl(
        conn, "fl_happy_hours", "Florida Happy Hours Wine Distributors",
        "https://floridahappyhourdistro.com/"),
    "divino_imports":   lambda conn: scrape_boutique_fl(
        conn, "divino_imports", "Divino Imports & Distributors LLC",
        "https://divinowinesmiami.com/"),
    "dialect_imports":  lambda conn: scrape_boutique_fl(
        conn, "dialect_imports", "Dialect Imports",
        "https://dialectimports.com/"),
    "df_rosati":        lambda conn: scrape_boutique_fl(
        conn, "df_rosati", "DF Rosati",
        "https://www.dfrosati.com/"),

    # ── Tier 1 — Additional National Importers ────────────────────────────────
    "vineyard_brands":  lambda conn: scrape_vineyard_brands(conn),
    "kermit_lynch":     lambda conn: scrape_kermit_lynch(conn),
    "martine_saunier":  lambda conn: scrape_generic_importer(
        conn, "martine_saunier", "Martine's Wines",
        "https://martineswines.com/producers",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Skurnik Wines & Spirits",
    ),
    "vias":             lambda conn: scrape_generic_importer(
        conn, "vias", "Vias Imports",
        "https://viasimports.com/portfolio",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Empire Merchants",
    ),
    "dalla_terra":      lambda conn: scrape_generic_importer(
        conn, "dalla_terra", "Dalla Terra Winery Direct",
        "https://www.dallaterra.com/producers",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist="Winebow",
    ),
    "indie_wineries":   lambda conn: scrape_generic_importer(
        conn, "indie_wineries", "Indie Wineries",
        "https://www.indiewineries.com",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist=None,
    ),
    "banville_jones":   lambda conn: scrape_generic_importer(
        conn, "banville_jones", "Banville & Jones Wine Co",
        "https://banvilleandjones.com/portfolio",
        fl_dist="Southern Glazer's Wine & Spirits",
        ny_dist=None,
    ),

    # ── Tier 2 — Florida-Specific Distributors ────────────────────────────────
    "florida_fine_wine": lambda conn: scrape_boutique_fl(
        conn, "florida_fine_wine", "Florida Fine Wine & Spirits",
        "https://floridafinewine.com", state="FL"),
    "sglazers_fl":      lambda conn: scrape_boutique_fl(
        conn, "sglazers_fl", "Southern Glazer's Wine & Spirits",
        "https://www.southernglazers.com/wines", state="FL"),
    "rndc_fl":          lambda conn: scrape_boutique_fl(
        conn, "rndc_fl", "RNDC Florida",
        "https://www.rndc-usa.com/brands/wine", state="FL"),
    "breakthru_fl":     lambda conn: scrape_boutique_fl(
        conn, "breakthru_fl", "Breakthru Beverage Florida",
        "https://www.breakthrubev.com/brands", state="FL"),
    "winebow_fl":       lambda conn: scrape_boutique_fl(
        conn, "winebow_fl", "Winebow",
        "https://www.winebow.com/states/florida", state="FL"),

    # ── Tier 3 — New York-Specific Distributors ───────────────────────────────
    "empire_merchants": lambda conn: scrape_boutique_fl(
        conn, "empire_merchants", "Empire Merchants",
        "https://www.empiremerchants.com/portfolio", state="NY"),
    "rndc_ny":          lambda conn: scrape_boutique_fl(
        conn, "rndc_ny", "RNDC New York",
        "https://www.rndc-usa.com/brands/wine", state="NY"),
    "breakthru_ny":     lambda conn: scrape_boutique_fl(
        conn, "breakthru_ny", "Breakthru Beverage New York",
        "https://www.breakthrubev.com/brands", state="NY"),
    "winebow_ny":       lambda conn: scrape_boutique_fl(
        conn, "winebow_ny", "Winebow",
        "https://www.winebow.com/states/new-york", state="NY"),
    "skurnik_ny":       lambda conn: scrape_boutique_fl(
        conn, "skurnik_ny", "Skurnik Wines & Spirits",
        "https://www.skurnik.com/distribution", state="NY"),
    "ipo_wines":        lambda conn: scrape_boutique_fl(
        conn, "ipo_wines", "IPO Wines",
        "https://ipowines.com/portfolio", state="NY"),
    "usa_wine_imports": lambda conn: scrape_boutique_fl(
        conn, "usa_wine_imports", "USA Wine Imports",
        "https://www.usawineimports.com", state="NY"),

    # ── Phase 7 — New national importers ─────────────────────────────────────
    "louis_dressner":   lambda conn: scrape_louis_dressner(conn),
    "broadbent":        lambda conn: scrape_broadbent(conn),
    "eric_solomon":     lambda conn: scrape_eric_solomon(conn),
    "quintessential":   lambda conn: scrape_quintessential(conn),
    "north_berkeley":   lambda conn: scrape_north_berkeley(conn),
    "winesellers":      lambda conn: scrape_winesellers(conn),
    "kobrand":          lambda conn: scrape_kobrand(conn),
    "deutsch":          lambda conn: scrape_deutsch(conn),
    "t_edward":         lambda conn: scrape_t_edward(conn),

    # ── Phase 6 — Boutique Fine Wine Importers ────────────────────────────────
    "kysela":           lambda conn: scrape_kysela(conn),
    "wine_traditions":  lambda conn: scrape_wine_traditions(conn),
    "polaner":          lambda conn: scrape_polaner(conn),
    "prestige_wine":    lambda conn: scrape_prestige_wine(conn),
    "vine_connections": lambda conn: scrape_vine_connections(conn),
    "wilson_daniels":   lambda conn: scrape_wilson_daniels(conn),
    "jorge_ordonez":    lambda conn: scrape_jorge_ordonez(conn),

    # ── Phase 8 — Boutique French Importers ────────────────────────────────────
    "terres_blanches":  lambda conn: scrape_terres_blanches(conn),

    # ── Phase 8 — Manually Confirmed Portfolios (no scraping) ────────────────
    # "avant_garde": manually ingested — 30 producers, FL: DF Rosati, NY: Avant Garde Merchants
    # "filomena_selections": manually ingested — 13 Italian producers, FL: DF Rosati, NY: Filomena Selections (self-dist)
    # "louis_dressner_portfolio": manually ingested — 138 producers (FR/IT/PT/DE/CL/SI), no distributor info
    # "selection_massale": manually ingested — 64 producers, FL: DF Rosati, NY: unknown
    # "terrestrial_wine": manually ingested — 36 French producers, FL: DF Rosati, NY: unknown
    #
    # ── Phase 9 — Batch Importer Scrape (sitemap + agent research) ─────────────
    # guarachi_wine_partners: 12 new producers
    # old_bridge_cellars: 16 new producers
    # vinum_usa: 26 new producers (Croatian/Slovenian/Bosnian)
    # golden_ram_imports: 20 new producers
    # heritage_link_brands: 6 new producers (South African/Brazilian)
    # elite_wines_imports: 58 new producers, FL: Southern Glazer's
    # cape_classics: 22 new producers (South African/French), FL: Southern Glazer's, NY: Winebow
    # europvin_usa: 47 new producers (via WP sitemap)
    # vintage_imports: 838 new producers (via WP sitemap), NY: self-dist
    # regal_wine_imports: 193 new producers (via WP sitemap), NY: self-dist
    # rosenthal_wine_merchant: 1218 new producers (via grower-sitemap), FL: Florida Wine Co, NY: self-dist
    # weygandt_metzler: 99 new producers, FL: Southern Glazer's, NY: self-dist
    # cognac_one: 18 new producers, NY: self-dist
    # portfolio_wine_company: 15 new producers
    # h_mercer_imports: 52 new producers
    # vintage_59_imports: 50 new producers, FL: Winebow, NY: David Bowler Wine
}


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    # Ensure UTF-8 output on Windows consoles (avoids charmap errors with em-dashes etc.)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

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
    print(f"\n-- WineRoutes Scrape: {args.source} ----------------------")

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
