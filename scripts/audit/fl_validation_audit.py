"""
fl_validation_audit.py — Systematic FL distributor accuracy audit
Scrape each distributor's portfolio, cross-reference DB, correct wrong assignments.
"""
import sqlite3, re, time, uuid, sys, json
from datetime import date
from pathlib import Path
from unidecode import unidecode
from playwright.sync_api import sync_playwright
import requests

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login",
         "search", "shop", "cart", "account", "menu", "all", "filter",
         "red", "white", "rosé", "rose", "sparkling", "spirits", "beer",
         "new arrivals", "sale", "best sellers", "gift", "accessories",
         "our wines", "our producers", "learn more", "read more", "view all",
         "back", "next", "previous", "subscribe", "newsletter", "privacy",
         "terms", "cookie", "blog", "news", "events", "press", "careers",
         "share", "explore", "discover", "brands", "producers", "winery",
         "selections", "imports", "click here", "more info", "close"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Copyright|Photo|Image|Source|Read|Click|See|View|More|Sign|Log|Menu|Nav)", name, re.I):
        return False
    if re.search(r"[\u0600-\u06FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", name):
        return False
    return True

def normalize(name):
    if not name:
        return ""
    n = unidecode(name).lower().strip()
    n = re.sub(r"[^\w\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    return n

def find_in_db(name):
    """Find producer in DB by normalized name."""
    norm = normalize(name)
    if not norm or len(norm) < 3:
        return None
    # Exact match
    row = conn.execute("""SELECT p.producer_id, p.producer_name, d.distributor_name,
        d.confidence, d.needs_review
        FROM producers p JOIN distributions d ON d.producer_id = p.producer_id AND d.state = 'FL'
        WHERE LOWER(p.producer_name) = ? LIMIT 1""", (norm,)).fetchone()
    if row:
        return dict(row)
    # Fuzzy - first 20 chars
    if len(norm) >= 6:
        row = conn.execute("""SELECT p.producer_id, p.producer_name, d.distributor_name,
            d.confidence, d.needs_review
            FROM producers p JOIN distributions d ON d.producer_id = p.producer_id AND d.state = 'FL'
            WHERE LOWER(p.producer_name) LIKE ? LIMIT 1""", (f"{norm[:20]}%",)).fetchone()
        if row:
            # Verify similarity > 80%
            db_norm = normalize(row["producer_name"])
            if len(norm) > 0 and len(db_norm) > 0:
                common = len(set(norm.split()) & set(db_norm.split()))
                total = max(len(norm.split()), len(db_norm.split()))
                if total > 0 and common / total >= 0.6:
                    return dict(row)
    return None

# ── Summary counters ─────────────────────────────────────────────────────
total_corrections = 0
total_new = 0
total_sgw_corrected = 0
distributors_validated = 0

def validate_distributor(dist_name, urls, expected_ny="Empire Merchants"):
    """Validate a single FL distributor against database."""
    global total_corrections, total_new, total_sgw_corrected, distributors_validated

    print(f"\n{'─'*60}")
    print(f"Validating: {dist_name}")
    print(f"{'─'*60}")

    producers = set()

    # Scrape portfolio
    for url in urls:
        if not url:
            continue
        print(f"  Trying {url}...", end=" ", flush=True)
        try:
            # Try requests first (faster)
            time.sleep(2)
            r = requests.get(url, headers=HEADERS, timeout=15)
            if r.status_code == 200 and len(r.text) > 500:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(r.text, "html.parser")

                # Extract from links
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    text = a.get_text(strip=True)
                    if re.search(r"/(producer|winery|brand|wine|portfolio)/[a-z]", href, re.I):
                        if is_valid(text):
                            producers.add(text)

                # Extract from headings
                if len(producers) < 3:
                    for tag in ["h2", "h3", "h4"]:
                        for h in soup.find_all(tag):
                            text = h.get_text(strip=True)
                            if is_valid(text) and len(text) < 50:
                                producers.add(text)

                # Try Shopify products.json
                if len(producers) < 3:
                    base = re.match(r"(https?://[^/]+)", url)
                    if base:
                        time.sleep(2)
                        try:
                            r2 = requests.get(base.group(1) + "/products.json?limit=250", headers=HEADERS, timeout=10)
                            if r2.status_code == 200:
                                data = r2.json()
                                for p in data.get("products", []):
                                    v = p.get("vendor", "").strip()
                                    if is_valid(v):
                                        producers.add(v)
                        except:
                            pass

                if producers:
                    print(f"{len(producers)} producers")
                else:
                    print(f"no producers ({len(r.text)} chars)")
            else:
                print(f"HTTP {r.status_code}")
        except requests.exceptions.SSLError:
            try:
                r = requests.get(url, headers=HEADERS, timeout=15, verify=False)
                if r.status_code == 200 and len(r.text) > 500:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(r.text, "html.parser")
                    for a in soup.find_all("a", href=True):
                        text = a.get_text(strip=True)
                        if is_valid(text) and len(text) < 50:
                            producers.add(text)
                    for tag in ["h2", "h3"]:
                        for h in soup.find_all(tag):
                            text = h.get_text(strip=True)
                            if is_valid(text) and len(text) < 50:
                                producers.add(text)
                    print(f"{len(producers)} producers (SSL bypass)")
                else:
                    print(f"failed (SSL)")
            except:
                print("failed (SSL)")
        except Exception as e:
            print(f"error: {type(e).__name__}")

    if not producers:
        print(f"  No portfolio found — skipping validation")
        return

    # Cross-reference
    correct = []
    wrong_sgw = []
    wrong_other = []
    not_in_db = []

    for pname in producers:
        match = find_in_db(pname)
        if not match:
            not_in_db.append(pname)
            continue

        db_dist = (match.get("distributor_name") or "").lower()
        if dist_name.lower() in db_dist or normalize(dist_name) in normalize(db_dist):
            correct.append({"producer": pname, "db_name": match["producer_name"],
                           "confidence": match["confidence"]})
        elif "southern glazer" in db_dist:
            wrong_sgw.append({"producer": pname, "db_name": match["producer_name"],
                             "producer_id": match["producer_id"]})
        else:
            wrong_other.append({"producer": pname, "db_name": match["producer_name"],
                               "db_dist": match["distributor_name"],
                               "producer_id": match["producer_id"]})

    # Print results
    print(f"\n  Distributor: {dist_name}")
    print(f"  Portfolio size scraped: {len(producers)}")
    print(f"  Correctly in DB as this distributor: {len(correct)}")
    print(f"  Wrong — DB says SGW, actually this distributor: {len(wrong_sgw)}")
    print(f"  Wrong — DB says other distributor: {len(wrong_other)}")
    print(f"  Not in DB at all: {len(not_in_db)}")

    # Print first 5 wrong assignments
    if wrong_sgw:
        print(f"\n  Wrong SGW (first 5):")
        for entry in wrong_sgw[:5]:
            print(f"    SGW->'{dist_name}': {entry['producer']} (db: {entry['db_name']})")
    if wrong_other:
        print(f"\n  Wrong other (first 5):")
        for entry in wrong_other[:5]:
            print(f"    '{entry['db_dist']}'->'{dist_name}': {entry['producer']}")

    # Apply corrections
    corrections = 0
    for entry in wrong_sgw + wrong_other:
        conn.execute("""UPDATE distributions
            SET distributor_name = ?, confidence = 'high', needs_review = 0,
                source_name = 'fl_validation_audit',
                notes = ?, last_verified = ?
            WHERE producer_id = ? AND state = 'FL'""",
            (dist_name,
             f"Corrected via validation audit - confirmed on {dist_name} portfolio",
             TODAY, entry["producer_id"]))
        corrections += 1
        if "southern glazer" in (entry.get("db_dist", "sgw") or "sgw").lower():
            total_sgw_corrected += 1

    # Add missing producers
    added = 0
    for pname in not_in_db:
        if not is_valid(pname):
            continue
        pid = str(uuid.uuid4())
        conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)",
                     (pid, pname.strip()))
        for state, dist, conf in [("FL", dist_name, "high"), ("NY", expected_ny, "medium")]:
            did = str(uuid.uuid4())
            conn.execute("""INSERT INTO distributions
                (dist_id, producer_id, state, distributor_name, confidence,
                 source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?)""",
                (did, pid, state, dist, conf, "fl_validation_audit", TODAY,
                 f"Found on {dist_name} portfolio"))
        added += 1

    conn.commit()
    total_corrections += corrections
    total_new += added
    distributors_validated += 1

    print(f"\n  Corrections applied: {corrections}")
    print(f"  New producers added: {added}")
    sys.stdout.flush()

# ═══════════════════════════════════════════════════════════════════════════
# RUN ALL DISTRIBUTORS
# ═══════════════════════════════════════════════════════════════════════════

DISTRIBUTORS = [
    ("DiBacco Importing & Distributing",
     ["https://www.dibaccoimports.com/portfolio", "https://www.dibaccoimports.com/wines",
      "https://www.dibaccoimports.com/producers"]),
    ("Terroir Selections",
     ["https://www.terroirselections.com/portfolio", "https://www.terroirselections.com/producers",
      "https://www.terroirselections.com/wines"]),
    ("Allocated Wine and Spirits",
     ["https://allocatedws.com/portfolio", "https://allocatedws.com/wines",
      "https://allocatedws.com/producers", "https://allocatedws.com"]),
    ("Consortium Wine & Spirits",
     ["https://www.consortiumwines.com/producers", "https://www.consortiumwines.com/portfolio"]),
    ("Florida Wine Company",
     ["https://floridawinecompany.com/portfolio", "https://floridawinecompany.com/wines",
      "https://floridawinecompany.com"]),
    ("Dialect Imports",
     ["https://dialectimports.com/portfolio", "https://dialectimports.com/wines",
      "https://dialectimports.com"]),
    ("Impero Wine Distributors South Florida",
     ["https://www.imperowinesouthflorida.com/portfolio",
      "https://www.imperowinesouthflorida.com/wines",
      "https://www.imperowinesouthflorida.com"]),
    ("Gold Coast Beverage",
     ["https://www.goldcoastbeverage.com/portfolio", "https://www.goldcoastbeverage.com/wines",
      "https://www.goldcoastbeverage.com"]),
    ("First World Imports",
     ["https://www.firstworldimports.com/portfolio", "https://www.firstworldimports.com/wines",
      "https://www.firstworldimports.com"]),
    ("Silk Road Wines",
     ["https://www.silkroadwines.com/portfolio", "https://www.silkroadwines.com/wines",
      "https://www.silkroadwines.com"]),
    ("SAWM Imports",
     ["https://www.sawmimports.com/portfolio", "https://www.sawmimports.com/wines",
      "https://www.sawmimports.com"]),
    ("Graziano Import & Export Co",
     ["https://www.grazianoimport.com/portfolio", "https://www.grazianoimport.com"]),
    ("Greater Depths Distributing",
     ["https://www.greaterdepths.com/portfolio", "https://www.greaterdepths.com"]),
    ("Solera Imports",
     ["https://www.soleraimports.com/portfolio", "https://www.soleraimports.com"]),
    ("Fine Flavors",
     ["https://www.fineflavors.com/portfolio", "https://www.fineflavors.com"]),
    ("Vinum Corp",
     ["https://www.vinumcorp.com/portfolio", "https://www.vinumcorp.com"]),
    ("Florida Royal Spirits",
     ["https://www.floridaroyalspirits.com/wines", "https://www.floridaroyalspirits.com"]),
    ("BBC Wine Imports",
     ["https://www.bbcwineimports.com/portfolio", "https://www.bbcwineimports.com"]),
    ("Capital Wine",
     ["https://www.capitalwine.com/portfolio", "https://www.capitalwine.com"]),
    ("Legacy Wine Group",
     ["https://www.legacywinegroup.com/portfolio", "https://www.legacywinegroup.com"]),
    ("JF Wine Imports",
     ["https://www.jfwineimports.com/portfolio", "https://www.jfwineimports.com"]),
    ("Vineyard Selections",
     ["https://www.vineyardselections.com/portfolio", "https://www.vineyardselections.com"]),
    ("Alberello Wines",
     ["https://www.alberellowines.com/portfolio", "https://www.alberellowines.com"]),
]

print("=" * 60)
print("FL DISTRIBUTOR VALIDATION AUDIT")
print("=" * 60)

for dist_name, urls in DISTRIBUTORS:
    validate_distributor(dist_name, urls)

# ═══════════════════════════════════════════════════════════════════════════
# SUMMARY
# ═══════════════════════════════════════════════════════════════════════════
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions")
td = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE confidence='high' AND state='FL'")
fl_high = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE confidence='medium' AND state='FL'")
fl_med = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE needs_review=1 AND state='FL'")
fl_nr = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"  FULL FL VALIDATION SUMMARY")
print(f"{'='*60}")
print(f"  Total distributors validated:         {distributors_validated}")
print(f"  Total corrections applied:            {total_corrections}")
print(f"  Total new producers added:            {total_new}")
print(f"  SGW records corrected to accurate:    {total_sgw_corrected}")
print(f"  FL high confidence records now:       {fl_high:,}")
print(f"  FL medium confidence records now:     {fl_med:,}")
print(f"  FL needs_review records now:          {fl_nr:,}")
print(f"  Total producers:                      {tp:,}")
print(f"  Total distributions:                  {td:,}")
print(f"{'='*60}")

conn.close()
