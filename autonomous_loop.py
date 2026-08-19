"""
autonomous_loop.py — Recursive importer/distributor discovery loop
"""
import sqlite3, uuid, re, time, sys, os, json, requests
from datetime import date, datetime
from unidecode import unidecode
from pathlib import Path
from bs4 import BeautifulSoup

DB_PATH = "data/db/wineroutes.db"
TODAY = date.today().isoformat()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ── Reject patterns ──────────────────────────────────────────────────────
REJECT_RE = [
    re.compile(r"^\d+$"),
    re.compile(r"^\d{4}"),
    re.compile(r"[\u4E00-\u9FFF\uAC00-\uD7AF\u3040-\u30FF]"),
    re.compile(r"^(home|about|contact|shop|menu|search|login|wine|wines|red|white|rosé|sparkling|next|previous|back|close|filter|sort|view|all|more|subscribe|newsletter|privacy|terms|cookie|blog|news|events|careers|share|explore|discover|brands|producers|winery|selections|imports)$", re.I),
    re.compile(r"\.(com|net|org|html|php)$"),
    re.compile(r"@"),
    re.compile(r"^\s*[-–—]\s*$"),
    re.compile(r"(malbec|cabernet|pinot noir|chardonnay|merlot|syrah|riesling|tempranillo|sangiovese|sauvignon blanc)", re.I),
    re.compile(r"\b(brut|reserve|blanc|noir|rosé|sec|demi)$", re.I),
    re.compile(r".{100,}"),
    re.compile(r"^[a-z]"),
    re.compile(r"(404|error|not found|page not)", re.I),
    re.compile(r"(vodka|whiskey|bourbon|rum(?!\s)|gin\b|tequila|soju)", re.I),
    re.compile(r"^\W+$"),
    re.compile(r"\$\d+|\d+\.\d{2}$"),
]

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 80:
        return False
    for pat in REJECT_RE:
        if pat.search(name):
            return False
    return True

def norm(name):
    return unidecode(name).lower().strip()

def producer_exists(name):
    return conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (norm(name),)).fetchone()

def insert_producer(name, country=None, region=None):
    if not is_valid(name):
        return None, False
    n = norm(name)
    existing = conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if existing:
        pid = existing[0]
        if country:
            conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?", (country, region, pid))
        return pid, False
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, name.strip(), country, region))
    return pid, True

def upsert_importer(name, website=None):
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?", (norm(name),)).fetchone()
    if row:
        if website:
            conn.execute("UPDATE importers SET importer_website=COALESCE(importer_website,?) WHERE importer_id=?", (website, row[0]))
        return row[0]
    iid = str(uuid.uuid4())
    conn.execute("INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)", (iid, name.strip(), website))
    return iid

def add_dist(pid, imp_id, state, dist_name, source_url, source_name, confidence="high"):
    existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    if existing:
        return "exists"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified) VALUES (?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source_url, source_name, TODAY))
    return "added"

def fetch(url, delay=2.0):
    try:
        time.sleep(delay)
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        return r
    except requests.exceptions.SSLError:
        try:
            r = requests.get(url, headers=HEADERS, timeout=20, verify=False)
            r.raise_for_status()
            return r
        except:
            pass
    except:
        pass
    return None

def extract_producers_html(html, url):
    """Extract producer names from HTML using multiple strategies."""
    names = set()
    soup = BeautifulSoup(html, "html.parser")

    # Strategy 1: Links to producer/winery pages
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if re.search(r"/(producer|winery|brand|grower|maker|estate|vineyard|wine|cellar)s?/[a-z]", href, re.I):
            if is_valid(text):
                names.add(text)

    # Strategy 2: Headings
    if len(names) < 3:
        for tag in ["h2", "h3", "h4"]:
            for h in soup.find_all(tag):
                text = h.get_text(strip=True)
                if is_valid(text) and len(text) < 50:
                    names.add(text)

    # Strategy 3: Shopify products.json
    if len(names) < 3:
        base = re.match(r"(https?://[^/]+)", url)
        if base:
            r = fetch(base.group(1) + "/products.json?limit=250")
            if r and r.status_code == 200:
                try:
                    data = r.json()
                    for p in data.get("products", []):
                        v = p.get("vendor", "").strip()
                        if is_valid(v):
                            names.add(v)
                except:
                    pass

    return names

# ── Counters ─────────────────────────────────────────────────────────────
session_start = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
sources_completed = 0
new_producers_with_dist = 0
new_producers_identity = 0
new_importers = 0
new_fl_dists = 0
new_ny_dists = 0

def cycle_report():
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    dist_count = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions").fetchone()[0]
    pct = round(100 * dist_count / total, 1) if total > 0 else 0
    print(f"\n=== Cycle Report ===")
    print(f"Sources completed this session: {sources_completed}")
    print(f"New importers discovered: {new_importers}")
    print(f"New producers added (with dist): {new_producers_with_dist}")
    print(f"New producers added (identity): {new_producers_identity}")
    print(f"Total producers in DB: {total:,}")
    print(f"Distribution coverage: {pct}%")
    sys.stdout.flush()

def log_result(source, found, added):
    os.makedirs("logs", exist_ok=True)
    with open("logs/results.tsv", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat()}\t{source}\t{found}\t{added}\n")

def scrape_source(name, urls, imp_name, fl_dist, ny_dist):
    """Scrape an importer/distributor portfolio."""
    global sources_completed, new_producers_with_dist, new_producers_identity, new_importers

    print(f"\n{'─'*50}")
    print(f"Source: {name}")

    imp_id = upsert_importer(imp_name or name, urls[0] if urls else None)
    found = 0
    new = 0
    producers = set()

    for url in urls:
        if producers:
            break
        print(f"  Trying {url}...", end=" ", flush=True)

        # Try WP sitemaps first
        base = re.match(r"(https?://[^/]+)", url)
        if base:
            for smap in ["/wp-sitemap-posts-producer-1.xml", "/wp-sitemap-posts-brand-1.xml", "/sitemap.xml"]:
                r = fetch(base.group(1) + smap)
                if r and r.status_code == 200 and "<loc>" in r.text:
                    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
                    for loc in locs:
                        if re.search(r"/(producer|winery|brand|grower|wine)/[a-z]", loc, re.I):
                            slug = loc.rstrip("/").split("/")[-1]
                            pname = slug.replace("-", " ").replace("_", " ").title()
                            pname = re.sub(r"\b(And|Of|The|De|Du|Des|Le|La|Les|Di|Del)\b", lambda m: m.group().lower(), pname)
                            if is_valid(pname):
                                producers.add(pname)
                    if producers:
                        print(f"sitemap: {len(producers)}")
                        break

        # Try direct page
        if not producers:
            r = fetch(url)
            if r and r.status_code == 200 and len(r.text) > 500:
                if "sign in" in r.text[:500].lower() or "login" in r.text[:300].lower():
                    print("login required")
                    continue
                producers = extract_producers_html(r.text, url)
                if producers:
                    print(f"{len(producers)} producers")
                else:
                    print(f"0 producers ({len(r.text)} chars)")
            elif r:
                print(f"HTTP {r.status_code}")
            else:
                print("failed")

    if not producers:
        print(f"  No portfolio found")
        log_result(name, 0, 0)
        sources_completed += 1
        return

    # Store results
    for pname in producers:
        pid, was_new = insert_producer(pname)
        if pid is None:
            continue
        found += 1
        if was_new:
            new += 1
        # Add distribution records only if we have confirmed distributor
        if fl_dist:
            add_dist(pid, imp_id, "FL", fl_dist, urls[0], name.lower().replace(" ", "_"))
        if ny_dist:
            add_dist(pid, imp_id, "NY", ny_dist, urls[0], name.lower().replace(" ", "_"))
        if was_new and (fl_dist or ny_dist):
            new_producers_with_dist += 1
        elif was_new:
            new_producers_identity += 1

    conn.commit()
    sources_completed += 1
    log_result(name, found, new)
    print(f"  Result: found={found}, new={new}")

    if sources_completed % 10 == 0:
        cycle_report()

# ═══════════════════════════════════════════════════════════════════════════
# STARTING QUEUE
# ═══════════════════════════════════════════════════════════════════════════

QUEUE = [
    # Importers
    ("Schatzi Wines", ["https://schatziwines.com/producers/"], "Schatzi Wines", None, "Martines Wines"),
    ("Cage Imports", ["https://www.cageimports.com/producers", "https://www.cageimports.com/portfolio"], "Cage Imports", None, None),
    ("Zev Rovine Selections", ["https://zevrovine.com/producers", "https://www.zfrselections.com/producers"], "Zev Rovine Selections", None, None),
    ("Jenny & Francois", ["https://www.jennyandfrancois.com/producers", "https://www.jennyandfrancois.com/portfolio"], "Jenny & Francois Selections", None, None),
    ("De Maison Selections", ["https://www.demaisonselections.com/wines", "https://www.demaisonselections.com/portfolio"], "De Maison Selections", None, None),
    ("Bender Selections", ["https://www.benderselections.com/portfolio", "https://www.benderselections.com/producers"], "Bender Selections", None, "Bender Selections"),
    ("Jon-David Headrick", ["https://www.jdhselections.com/portfolio", "https://www.jdhselections.com/producers"], "Jon-David Headrick Selections", None, None),
    ("Weygandt-Metzler", ["https://www.weygandt-metzler.com/portfolio", "https://www.weygandt.com/portfolio"], "Weygandt-Metzler", None, "Weygandt-Metzler"),
    ("Recherche Wines", ["https://www.recherchewine.com/portfolio", "https://www.recherchewine.com/producers"], "Recherche Wines", None, None),
    ("Circo Vino", ["https://www.circovino.com/portfolio", "https://www.circovino.com/producers"], "Circo Vino", None, "Circo Vino"),
    ("Bonhomie Wine Imports", ["https://www.bonhomiewine.com/portfolio", "https://www.bonhomiewine.com/producers"], "Bonhomie Wine Imports", None, None),
    ("Classical Wines Spain", ["https://www.classicalwines.com/wineries", "https://www.classicalwines.com/portfolio"], "Classical Wines from Spain", None, None),
    ("Old Bridge Cellars", ["https://www.oldbridgecellars.com/producers", "https://www.oldbridgecellars.com/portfolio"], "Old Bridge Cellars", None, None),
    ("Cape Classics", ["https://www.capeclassics.com/producers", "https://www.capeclassics.com/portfolio"], "Cape Classics", None, None),
    ("Tempranillo Inc", ["https://www.tempranillo.us/portfolio", "https://www.tempranillo.us/producers"], "Tempranillo Inc", None, None),
    ("Grapes of Spain", ["https://www.grapesofspain.com/portfolio", "https://www.grapesofspain.com/producers"], "Grapes of Spain", None, None),
    ("Veritas Imports", ["https://www.veritasimports.com/producers", "https://www.veritasimports.com/portfolio"], "Veritas Imports", None, None),

    # FL distributors
    ("Twenty-One Wine Miami", ["https://www.twentyonewine.com/portfolio", "https://www.twentyonewine.com"], "Twenty-One Wine", "Twenty-One Wine", None),
    ("Chavelyer International", ["https://www.chavelyerwine.com/portfolio", "https://www.chavelyerwine.com"], "Chavelyer International", "Chavelyer International", None),
    ("Dame Distributing FL", ["https://www.damedistributing.com/portfolio", "https://www.damedistributing.com"], "Dame Distributing", "Dame Distributing", None),
    ("Orvino Imports FL", ["https://www.orvinoimports.com/portfolio", "https://www.orvinoimports.com"], "Orvino Imports", "Orvino Imports", None),
    ("Elevated Wine FL", ["https://www.elevatedwinespirits.com/portfolio", "https://www.elevatedwinespirits.com"], "Elevated Wine and Spirits", "Elevated Wine and Spirits", None),
    ("Strategic Importers FL", ["https://www.strategicimporters.com/portfolio", "https://www.strategicimporters.com"], "Strategic Importers", "Strategic Importers", None),
    ("Vizcaya Wine FL", ["https://www.vizcayawine.com/portfolio", "https://www.vizcayawine.com"], "Vizcaya Wine Imports", "Vizcaya Wine Imports", None),
    ("Spanish Wine Imports Tampa", ["https://www.spanishwineimports.com/portfolio", "https://www.spanishwineimports.com"], "Spanish Wine Imports", "Spanish Wine Imports", None),
    ("Terranova Wine Miami", ["https://www.terranovawines.com/portfolio", "https://www.terranovawines.com"], "Terranova Wine & Spirits", "Terranova Wine & Spirits", None),
    ("De Santis Selection FL", ["https://www.desantisselection.com/portfolio", "https://www.desantisselection.com"], "De Santis Selection Imports", "De Santis Selection Imports", None),
    ("Cremaschi Imports FL", ["https://www.cremaschibarrel.com/portfolio", "https://www.cremaschiimports.com"], "Cremaschi Imports", "Cremaschi Imports", None),
    ("Pazzione Wine FL", ["https://www.pazzionewine.com/portfolio", "https://www.pazzionewine.com"], "Pazzione Wine Imports", "Pazzione Wine Imports", None),
    ("Red Door Distributing FL", ["https://www.reddoordist.com/portfolio", "https://www.reddoordist.com"], "Red Door Distributing", "Red Door Distributing", None),
    ("Unfiltered Unfined FL", ["https://www.unfilteredunfined.com/portfolio", "https://www.unfilteredunfined.com"], "Unfiltered Unfined Wines", "Unfiltered Unfined Wines", None),
    ("Mountain Wine Cellars FL", ["https://www.mountainwinecellars.com/portfolio", "https://www.mountainwinecellars.com"], "Mountain Wine Cellars", "Mountain Wine Cellars", None),
    ("Palmetto Wine FL", ["https://www.palmettowine.com/portfolio", "https://www.palmettowine.com"], "Palmetto Wine & Spirits", "Palmetto Wine & Spirits", None),
    ("GOS Wines FL", ["https://www.goswines.com/portfolio", "https://www.goswines.com"], "GOS Wines & Spirits", "GOS Wines & Spirits", None),
    ("Rare Wines FL", ["https://www.rarewinesfl.com/portfolio", "https://www.rarewinesfl.com"], "Rare Wines FL", "Rare Wines FL", None),
    ("Egghead Wine FL", ["https://www.eggheadwine.com/portfolio", "https://www.eggheadwine.com"], "Egghead Wine Company", "Egghead Wine Company", None),
    ("Chilean Wines Miami", ["https://www.chileanwinesllc.com/portfolio", "https://www.chileanwinesllc.com"], "Chilean Wines LLC", "Chilean Wines LLC", None),

    # NY distributors
    ("Metrowine NY", ["https://www.metrowinedistribution.com/portfolio", "https://www.metrowine.com/portfolio"], "Metrowine Distribution", None, "Metrowine Distribution"),
    ("BNP Distributing NY", ["https://www.bnpdist.com/portfolio", "https://www.bnpdist.com"], "BNP Distributing", None, "BNP Distributing"),
    ("Gladiator Wine NY", ["https://www.gladiatorwine.com/portfolio", "https://www.gladiatorwine.com"], "Gladiator Wine Distribution", None, "Gladiator Wine Distribution"),
    ("Encore Wine NY", ["https://www.encorewine.com/portfolio", "https://www.encorewine.com"], "Encore Wine Imports", None, "Encore Wine Imports"),
    ("Vignaioli Selection NY", ["https://www.vignaioli.com/producers", "https://www.vignaioli.com/portfolio"], "Vignaioli Selection", None, "Vignaioli Selection"),
    ("Montcalm Wine NY", ["https://www.montcalmwine.com/portfolio", "https://www.montcalmwine.com"], "Montcalm Wine Importers", None, "Montcalm Wine Importers"),
    ("French Wine Imports NY", ["https://www.frenchwineimports.com/portfolio", "https://www.frenchwineimports.com"], "French Wine Imports", None, "French Wine Imports"),
    ("Allied Wine NY", ["https://www.alliedwine.com/portfolio", "https://www.alliedwine.com"], "Allied Wine Corp", None, "Allied Wine Corp"),
]

print("=" * 60)
print("AUTONOMOUS LOOP — Starting queue")
print(f"Queue size: {len(QUEUE)} sources")
print("=" * 60)

for name, urls, imp_name, fl_dist, ny_dist in QUEUE:
    scrape_source(name, urls, imp_name, fl_dist, ny_dist)

# ── Final report ─────────────────────────────────────────────────────────
cycle_report()

# Export
conn.commit()
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\nSession complete. Total producers: {total:,}")
print(f"New this session: {total - session_start}")

conn.close()
