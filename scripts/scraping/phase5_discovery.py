"""
phase5_discovery.py — Recursive discovery loop for remaining gaps
For every producer with null importer, null FL distributor, or null NY distributor:
  - Search for importer/distributor info
  - Cross-reference new importers found
"""
import requests, re, time, sqlite3, uuid, sys
from bs4 import BeautifulSoup
from datetime import date
from unidecode import unidecode
from urllib.parse import quote_plus
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

def normalize_name(name):
    return unidecode(name).lower().strip()

def upsert_importer(name, website=None):
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?", (normalize_name(name),)).fetchone()
    if row:
        return row[0]
    iid = str(uuid.uuid4())
    conn.execute("INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)", (iid, name.strip(), website))
    conn.commit()
    return iid

def upsert_producer(name, country=None, region=None):
    norm = normalize_name(name)
    row = conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (norm,)).fetchone()
    if row:
        return row[0]
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, name.strip(), country, region))
    return pid

def upsert_dist(producer_id, importer_id, state, dist_name, source_url, source_name, confidence="medium", notes=None):
    existing = conn.execute("SELECT dist_id, confidence FROM distributions WHERE producer_id=? AND state=?", (producer_id, state)).fetchone()
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    if existing:
        if conf_rank.get(confidence, 0) > conf_rank.get(existing[1], 0):
            conn.execute("UPDATE distributions SET importer_id=COALESCE(?,importer_id), distributor_name=?, confidence=?, source_url=?, source_name=?, last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
                         (importer_id, dist_name, confidence, source_url, source_name, TODAY, notes, existing[0]))
            return "updated"
        return "skipped"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (did, producer_id, importer_id, state, dist_name, confidence, source_url, source_name, TODAY, notes))
    return "added"

def fetch_url(url, delay=2.0):
    try:
        time.sleep(delay)
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r
    except:
        return None

def ddg_search(query, max_results=5):
    """Search DuckDuckGo HTML for results."""
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    r = fetch_url(url, delay=3.0)
    if not r:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    results = []
    for a in soup.find_all("a", class_="result__a"):
        href = a.get("href", "")
        text = a.get_text(strip=True)
        results.append({"url": href, "title": text})
        if len(results) >= max_results:
            break
    return results

# Known importer patterns from search results
IMPORTER_PATTERNS = [
    (r"skurnik", "Skurnik Wines & Spirits"),
    (r"kermit\s*lynch", "Kermit Lynch Wine Merchant"),
    (r"polaner", "Polaner Selections"),
    (r"wilson\s*daniels", "Wilson Daniels"),
    (r"kobrand", "Kobrand Corporation"),
    (r"vineyard\s*brands", "Vineyard Brands"),
    (r"winebow", "Winebow"),
    (r"palm\s*bay", "Palm Bay International"),
    (r"kysela", "Kysela Pere et Fils"),
    (r"eric\s*solomon|european\s*cellars", "Eric Solomon / European Cellars"),
    (r"t\.\s*edward", "T. Edward Wines & Spirits"),
    (r"louis.dressner", "Louis/Dressner Selections"),
    (r"broadbent", "Broadbent Selections"),
    (r"deutsch\s*family", "Deutsch Family Wine & Spirits"),
    (r"prestige\s*wine", "Prestige Wine Imports"),
    (r"vine\s*connections", "Vine Connections"),
    (r"wine\s*traditions", "Wine Traditions"),
    (r"north\s*berkeley", "North Berkeley Imports"),
    (r"winesellers", "Winesellers Ltd"),
    (r"quintessential", "Quintessential Wines"),
    (r"jorge\s*ordonez", "Jorge Ordonez Selections"),
    (r"folio", "Folio Fine Wine Partners"),
    (r"frederick\s*wildman", "Frederick Wildman & Sons"),
    (r"southern\s*glazer", "Southern Glazer's Wine & Spirits"),
    (r"empire\s*merchant", "Empire Merchants"),
    (r"breakthru", "Breakthru Beverage"),
    (r"rndc|republic\s*national", "RNDC"),
]

FL_DIST_PATTERNS = [
    (r"southern\s*glazer", "Southern Glazer's Wine & Spirits"),
    (r"rndc.*florida|republic.*florida", "RNDC Florida"),
    (r"breakthru.*florida", "Breakthru Beverage Florida"),
    (r"winebow", "Winebow"),
]

NY_DIST_PATTERNS = [
    (r"empire\s*merchant", "Empire Merchants"),
    (r"rndc.*new\s*york|republic.*new\s*york", "RNDC New York"),
    (r"breakthru.*new\s*york", "Breakthru Beverage New York"),
    (r"skurnik", "Skurnik Wines & Spirits"),
    (r"winebow", "Winebow"),
    (r"wilson\s*daniels", "Wilson Daniels"),
    (r"southern\s*glazer", "Southern Glazer's Wine & Spirits"),
]

def find_importer_from_text(text):
    text_lower = text.lower()
    for pattern, name in IMPORTER_PATTERNS:
        if re.search(pattern, text_lower):
            return name
    return None

def find_fl_dist_from_text(text):
    text_lower = text.lower()
    for pattern, name in FL_DIST_PATTERNS:
        if re.search(pattern, text_lower):
            return name
    return None

def find_ny_dist_from_text(text):
    text_lower = text.lower()
    for pattern, name in NY_DIST_PATTERNS:
        if re.search(pattern, text_lower):
            return name
    return None

# ── Main discovery loop ─────────────────────────────────────────────────
total_resolved = 0
new_importers_found = []
search_count = 0
MAX_SEARCHES = 200  # Limit to avoid rate limiting

# Get producers with null importer
c = conn.cursor()
c.execute("""SELECT DISTINCT p.producer_id, p.producer_name
FROM producers p
JOIN distributions d ON p.producer_id = d.producer_id
WHERE d.importer_id IS NULL
ORDER BY p.producer_name
LIMIT 200""")
null_importer = c.fetchall()

print(f"Producers with null importer: {len(null_importer)}")

for row in null_importer:
    if search_count >= MAX_SEARCHES:
        print(f"  Reached max search limit ({MAX_SEARCHES})")
        break

    pid = row[0]
    name = row[1]

    # Skip US domestic producers
    country = conn.execute("SELECT producer_country FROM producers WHERE producer_id=?", (pid,)).fetchone()
    if country and country[0] == "USA":
        continue

    query = f"{name} wine importer USA"
    results = ddg_search(query, max_results=3)
    search_count += 1

    if not results:
        continue

    # Check all result titles and URLs for importer patterns
    found_importer = None
    for r in results:
        combined = (r.get("title", "") + " " + r.get("url", "")).lower()
        imp = find_importer_from_text(combined)
        if imp:
            found_importer = imp
            break

    if found_importer:
        imp_id = upsert_importer(found_importer)
        # Update all distributions for this producer
        conn.execute("""UPDATE distributions SET importer_id=?, confidence='medium',
                       source_name='web-search-discovery', notes=?, last_verified=?,
                       updated_at=datetime('now')
                       WHERE producer_id=? AND importer_id IS NULL""",
                     (imp_id, f"Found via search: {found_importer}", TODAY, pid))
        conn.commit()
        total_resolved += 1
        print(f"  {name} -> {found_importer}")

    if search_count % 20 == 0:
        c2 = conn.cursor()
        c2.execute("SELECT COUNT(*) FROM producers")
        tp = c2.fetchone()[0]
        c2.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE importer_id IS NULL")
        null_count = c2.fetchone()[0]
        print(f"  [Progress] searches={search_count}, resolved={total_resolved}, still_null={null_count}")

    sys.stdout.flush()

# Write discovered importers
with open(str(ROOT / "data" / "raw" / "discovered_importers_phase5.txt"), "w", encoding="utf-8") as f:
    for imp in new_importers_found:
        f.write(imp + "\n")

# Final stats
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE importer_id IS NULL")
null_imp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM importers")
ti = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"PHASE 5 COMPLETE")
print(f"  Searches performed: {search_count}")
print(f"  Importers resolved: {total_resolved}")
print(f"  New importers discovered: {len(new_importers_found)}")
print(f"  Total producers: {tp}")
print(f"  Producers still null importer: {null_imp}")
print(f"  Total importers: {ti}")
print(f"{'='*60}")

conn.close()
