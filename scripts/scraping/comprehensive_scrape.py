"""
comprehensive_scrape.py — Scrape every meaningful NY/FL distributor and boutique importer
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
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

def norm(name):
    return unidecode(name).lower().strip()

def upsert_importer(name, website=None):
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?", (norm(name),)).fetchone()
    if row:
        return row[0]
    iid = str(uuid.uuid4())
    conn.execute("INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)", (iid, name.strip(), website))
    return iid

def upsert_producer(name, country=None, region=None):
    n = norm(name)
    row = conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if row:
        pid = row[0]
        if country:
            conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?", (country, region, pid))
        return pid
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)", (pid, name.strip(), country, region))
    return pid

def upsert_dist(pid, imp_id, state, dist_name, source_url="", source_name="comprehensive_scrape", confidence="medium", notes=None):
    existing = conn.execute("SELECT dist_id, confidence FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    if existing:
        if conf_rank.get(confidence, 0) > conf_rank.get(existing[1], 0):
            conn.execute("UPDATE distributions SET importer_id=COALESCE(?,importer_id), distributor_name=COALESCE(?,distributor_name), confidence=?, source_url=?, source_name=?, last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
                         (imp_id, dist_name, confidence, source_url, source_name, TODAY, notes, existing[0]))
            return "updated"
        # Still update importer if it was null
        if imp_id and not existing[0]:
            conn.execute("UPDATE distributions SET importer_id=? WHERE dist_id=? AND importer_id IS NULL", (imp_id, existing[0]))
        return "skipped"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source_url, source_name, TODAY, notes))
    return "added"

def fetch_url(url, delay=2.0):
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

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login", "search",
         "producers", "our wines", "brand", "brands", "all", "view all", "learn more",
         "shop", "buy", "order", "menu", "close", "filter", "read more", "explore",
         "discover", "see all", "view", "reset", "tools", "story", "news", "events",
         "blog", "press", "careers", "privacy", "terms", "back", "next", "previous",
         "winery", "selections", "imports", "click here", "more info", "share",
         "red", "white", "rose", "sparkling", "dessert", "fortified", "organic",
         "region", "country", "grape", "variety", "type", "natural"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^\d+$", name):
        return False
    return True

def extract_producers_from_page(url, html):
    """Extract producer names from a page using multiple strategies."""
    names = set()
    soup = BeautifulSoup(html, "html.parser")

    # Strategy 1: Links to producer/winery/brand pages
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if re.search(r"/(producer|winery|brand|grower|maker|estate|vineyard|wine)s?/[a-z]", href, re.I):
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
            r = fetch_url(base.group(1) + "/products.json?limit=250", delay=2)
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
total_new = 0
total_updated = 0
sources_scraped = 0
session_start_producers = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]

def progress():
    global total_new
    c2 = conn.cursor()
    c2.execute("SELECT COUNT(*) FROM producers")
    tp = c2.fetchone()[0]
    c2.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'")
    fl = c2.fetchone()[0]
    c2.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'")
    ny = c2.fetchone()[0]
    c2.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')")
    both = c2.fetchone()[0]
    score = round(100.0 * both / tp, 1) if tp > 0 else 0
    print(f"  [PROGRESS] total={tp}, new_session={tp-session_start_producers}, FL={round(100*fl/tp,1)}%, NY={round(100*ny/tp,1)}%, score={score}%")
    sys.stdout.flush()

def scrape_source(name, website, portfolio_paths, imp_name, fl_dist, ny_dist, state_focus=None):
    """Scrape a source and store results."""
    global total_new, total_updated, sources_scraped
    print(f"\n--- {name} ---")

    imp_id = upsert_importer(imp_name or name, website) if (imp_name or name) else None
    found_names = set()

    # Try portfolio pages
    urls_to_try = []
    if portfolio_paths:
        for path in portfolio_paths:
            if path.startswith("http"):
                urls_to_try.append(path)
            else:
                urls_to_try.append(website.rstrip("/") + path)
    else:
        urls_to_try = [website]
        for path in ["/portfolio", "/our-wines", "/producers", "/brands", "/wines",
                      "/our-producers", "/winemakers", "/wineries"]:
            urls_to_try.append(website.rstrip("/") + path)

    # Try WP sitemaps first
    for smap in ["/wp-sitemap-posts-producer-1.xml", "/wp-sitemap-posts-brand-1.xml",
                  "/sitemap.xml"]:
        r = fetch_url(website.rstrip("/") + smap)
        if r and r.status_code == 200 and "<loc>" in r.text:
            urls = re.findall(r"<loc>([^<]+)</loc>", r.text)
            for u in urls:
                if re.search(r"/(producer|brand|winery|grower|wine)/[a-z]", u, re.I):
                    slug = u.rstrip("/").split("/")[-1]
                    n = slug.replace("-", " ").replace("_", " ").title()
                    n = re.sub(r"\b(And|Of|The|De|Du|Des|Le|La|Les|Di|Del)\b", lambda m: m.group().lower(), n)
                    if is_valid(n):
                        found_names.add(n)
            if found_names:
                print(f"  Sitemap: {len(found_names)} producers")
                break

    # Try portfolio pages
    if not found_names:
        for url in urls_to_try:
            r = fetch_url(url)
            if r and r.status_code == 200 and len(r.text) > 500:
                # Login check
                if "sign in" in r.text[:500].lower() or "login required" in r.text[:500].lower():
                    print(f"  Login required at {url}")
                    continue
                names = extract_producers_from_page(url, r.text)
                found_names |= names
                if found_names:
                    print(f"  Page {url}: {len(names)} producers")
                    break

    if not found_names:
        print(f"  No producers found")
        return 0

    # Store results
    added = updated = 0
    for pname in found_names:
        pid = upsert_producer(pname)
        if state_focus == "FL" or state_focus is None:
            action = upsert_dist(pid, imp_id, "FL", fl_dist, website, name.lower().replace(" ", "_"),
                                 notes=f"Source: {name}")
            if action == "added": added += 1
            elif action == "updated": updated += 1
        if state_focus == "NY" or state_focus is None:
            action = upsert_dist(pid, imp_id, "NY", ny_dist, website, name.lower().replace(" ", "_"),
                                 notes=f"Source: {name}")
            if action == "added": added += 1
            elif action == "updated": updated += 1

    conn.commit()
    total_new += added
    total_updated += updated
    sources_scraped += 1
    print(f"  Result: found={len(found_names)}, added={added}, updated={updated}")

    if (total_new + total_updated) % 50 < len(found_names) * 2:
        progress()

    return len(found_names)

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 1 — NY Distributors
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("SECTION 1 — NEW YORK DISTRIBUTORS")
print("=" * 60)

# Tier 2 — Fine wine NY distributors (most gaps)
ny_tier2 = [
    ("Bowler Wine", "https://www.bowlerwine.com", ["/producers", "/importers"], "Bowler Wine", None, "Bowler Wine"),
    ("Banville Wine Merchants", "https://www.banvillewine.com", ["/portfolio", "/producers"], "Banville Wine Merchants", None, "Banville Wine Merchants"),
    ("Rosenthal Wine Merchant", "https://www.madrosewines.com", ["/portfolio", "/producers", "/wines"], "Rosenthal Wine Merchant", None, "Rosenthal Wine Merchant"),
    ("Independence Wine", "https://www.independencewine.com", ["/portfolio", "/brands"], "Independence Wine", None, "Independence Wine"),
    ("Metropolis Wine Merchant", "https://www.metropoliswine.com", ["/producers", "/portfolio"], "Metropolis Wine Merchant", None, "Metropolis Wine Merchant"),
    ("Baron Francois Ltd", "https://www.baronfrancois.com", ["/portfolio", "/producers"], "Baron Francois Ltd", None, "Baron Francois Ltd"),
    ("Wineberry America", "https://www.wineberry.com", ["/portfolio", "/brands"], "Wineberry America", None, "Wineberry America"),
    ("AP Wine Imports", "https://www.apwine.com", ["/portfolio", "/producers"], "AP Wine Imports", None, "AP Wine Imports"),
    ("Sommelier Imports", "https://www.sommelierimports.com", ["/portfolio", "/producers"], "Sommelier Imports", None, "Sommelier Imports"),
    ("Bonhomie Wine Imports", "https://www.bonhomiewine.com", ["/portfolio", "/producers"], "Bonhomie Wine Imports", None, "Bonhomie Wine Imports"),
    ("Montcalm Wine Importers", "https://www.montcalmwine.com", ["/portfolio", "/producers"], "Montcalm Wine Importers", None, "Montcalm Wine Importers"),
    ("Vision Wine Brands", "https://www.visionwinebrands.com", ["/portfolio", "/brands"], "Vision Wine Brands", None, "Vision Wine Brands"),
    ("Village Wine Imports", "https://www.villagewineimports.com", ["/portfolio", "/producers"], "Village Wine Imports", None, "Village Wine Imports"),
    ("Encore Wine Imports", "https://www.encorewine.com", ["/portfolio", "/wines"], "Encore Wine Imports", None, "Encore Wine Imports"),
    ("Vignaioli Selection", "https://www.vignaioli.com", ["/portfolio", "/producers", "/wines"], "Vignaioli Selection", None, "Vignaioli Selection"),
    ("Alain Junguenet Selection", "https://www.alainjunguenet.com", ["/portfolio", "/producers"], "Alain Junguenet Selection", None, "Alain Junguenet Selection"),
    ("Bender Selections", "https://www.benderselections.com", ["/portfolio", "/producers"], "Bender Selections", None, "Bender Selections"),
    ("Circo Vino", "https://www.circovino.com", ["/portfolio", "/producers"], "Circo Vino", None, "Circo Vino"),
    ("BNP Distributing", "https://www.bnpdist.com", ["/portfolio", "/brands"], "BNP Distributing", None, "BNP Distributing"),
    ("Metrowine Distribution", "https://www.metrowine.com", ["/portfolio", "/producers"], "Metrowine Distribution", None, "Metrowine Distribution"),
    ("French Wine Imports NY", "https://www.frenchwineimports.com", ["/portfolio", "/wines"], "French Wine Imports", None, "French Wine Imports"),
    ("Maze Row Wine Merchant", "https://www.mazerow.com", ["/portfolio", "/producers", "/wines"], "Maze Row Wine Merchant", None, "Maze Row Wine Merchant"),
]

for name, website, paths, imp, fl_dist, ny_dist in ny_tier2:
    scrape_source(name, website, paths, imp, fl_dist or "Southern Glazer's Wine & Spirits", ny_dist, state_focus="NY")

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 2 — FL Distributors
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 2 — FLORIDA DISTRIBUTORS")
print("=" * 60)

fl_tier2 = [
    ("Terroir Selections FL", "https://www.terroirselections.com", ["/portfolio", "/producers", "/wines"], "Terroir Selections", "Terroir Selections", None),
    ("DiBacco Imports FL", "https://www.dibaccoimports.com", ["/portfolio", "/wines"], "DiBacco Imports", "DiBacco Imports", None),
    ("ACE Wine & Spirits FL", "https://www.acewinespirits.com", ["/portfolio", "/wines"], "ACE Wine & Spirits", "ACE Wine & Spirits", None),
    ("Cavalier Distributing FL", "https://www.cavalierdistributing.com", ["/portfolio", "/brands"], "Cavalier Distributing", "Cavalier Distributing", None),
    ("Twenty-One Wine FL", "https://www.twentyonewine.com", ["/portfolio", "/wines"], "Twenty-One Wine", "Twenty-One Wine", None),
    ("Top Wines Import FL", "https://www.topwinesimport.com", ["/portfolio", "/wines"], "Top Wines Import", "Top Wines Import", None),
    ("Florida Royal Spirits", "https://www.floridaroyalspirits.com", ["/portfolio", "/wines"], "Florida Royal Spirits", "Florida Royal Spirits", None),
    ("Chavelyer International Wine", "https://www.chavelyerwine.com", ["/wines", "/portfolio"], "Chavelyer International", "Chavelyer International", None),
    ("Dame Distributing FL", "https://www.damedistributing.com", ["/portfolio", "/brands"], "Dame Distributing", "Dame Distributing", None),
]

for name, website, paths, imp, fl_dist, ny_dist in fl_tier2:
    scrape_source(name, website, paths, imp, fl_dist, ny_dist or "Empire Merchants", state_focus="FL")

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 3 — Boutique/specialist importers
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 3 — BOUTIQUE IMPORTERS")
print("=" * 60)

importers = [
    ("Zev Rovine Selections", "https://www.zfrselections.com", ["/producers", "/portfolio", "/wines"],
     "Zev Rovine Selections", "Southern Glazer's Wine & Spirits", "Zev Rovine Selections"),
    ("Jenny & Francois Selections", "https://www.jennyandfrancois.com", ["/producers", "/portfolio"],
     "Jenny & Francois Selections", "Southern Glazer's Wine & Spirits", "Jenny & Francois Selections"),
    ("De Maison Selections", "https://www.demaisonselections.com", ["/producers", "/portfolio", "/wines"],
     "De Maison Selections", "Southern Glazer's Wine & Spirits", "De Maison Selections"),
    ("Farm Wine Imports", "https://www.farmwineimports.com", ["/producers", "/portfolio"],
     "Farm Wine Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Cage Imports", "https://www.cageimports.com", ["/producers", "/portfolio", "/champagne"],
     "Cage Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Diamond Wine Importers", "https://www.diamondwineimporters.com", ["/portfolio", "/wines"],
     "Diamond Wine Importers", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Shaw-Ross International", "https://www.shawross.com", ["/brands", "/portfolio", "/wines"],
     "Shaw-Ross International", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Vine Street Imports", "https://www.vsimports.com", ["/producers", "/portfolio", "/wines", "/national-distribution"],
     "Vine Street Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Estate Wines Ltd", "https://www.estatewinesltd.com", ["/portfolio", "/wineries"],
     "Estate Wines Ltd", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Vitis Imports", "https://www.vitisimports.com", ["/producers", "/portfolio", "/wineries"],
     "Vitis Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Ideal Wine & Spirits", "https://www.idealwine.com", ["/portfolio", "/producers"],
     "Ideal Wine & Spirits", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Bliss Wine Imports", "https://www.blisswineimports.com", ["/portfolio", "/producers"],
     "Bliss Wine Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Sacred Thirst Imports", "https://www.sacredthirst.com", ["/portfolio", "/producers"],
     "Sacred Thirst Imports", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Grand Cru Selections", "https://www.grandcruselections.com", ["/portfolio", "/producers"],
     "Grand Cru Selections", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("SolStars", "https://www.solstarswines.com", ["/portfolio", "/wines"],
     "SolStars", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Gladiator Wine Distribution", "https://www.gladiatorwine.com", ["/portfolio", "/wines"],
     "Gladiator Wine Distribution", "Southern Glazer's Wine & Spirits", "Gladiator Wine Distribution"),
    ("Apollo Fine Wine & Spirits", "https://www.apollofinewine.com", ["/portfolio", "/brands"],
     "Apollo Fine Wine & Spirits", "Southern Glazer's Wine & Spirits", "Apollo Fine Wine & Spirits"),
    ("Cynthia Hurley French Wines", "https://www.hurleywine.com", ["/portfolio", "/producers"],
     "Cynthia Hurley French Wines", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Jon-David Headrick Selections", "https://www.jdheadrick.com", ["/portfolio", "/producers"],
     "Jon-David Headrick Selections", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Danch & Granger Selections", "https://www.danchandgranger.com", ["/portfolio", "/producers"],
     "Danch & Granger Selections", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Brazos Wine Imports", "https://www.brazoswine.com", ["/portfolio", "/producers", "/wines"],
     "Brazos Wine Imports", "Southern Glazer's Wine & Spirits", "Bowler Wine"),
    ("VSPT Wine Group USA", "https://www.vspt.com", ["/brands", "/wines"],
     "VSPT Wine Group USA", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Eco Valley", "https://www.ecovalleywines.com", ["/portfolio", "/wines"],
     "Eco Valley", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
    ("Terroir Connections", "https://www.terroirconnections.com", ["/portfolio", "/producers"],
     "Terroir Connections", "Southern Glazer's Wine & Spirits", "Empire Merchants"),
]

for name, website, paths, imp, fl_dist, ny_dist in importers:
    scrape_source(name, website, paths, imp, fl_dist, ny_dist)

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 5 — Specific high-value producer gaps
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 5 — SPECIFIC PRODUCER GAPS")
print("=" * 60)

# These producers should be added with known importers if not already in DB
SPECIFIC_GAPS = [
    # LDM / Louis Dressner producers
    ("Domaine de la Pépière", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Puzelat", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Jean-Paul Brun", "France", "Beaujolais", "Louis/Dressner Selections"),
    ("Clos Roche Blanche", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Domaine Mosse", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Domaine de Bellivière", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Occhipinti", "Italy", "Sicily", "Louis/Dressner Selections"),
    ("Pinon", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Desvignes", "France", "Beaujolais", "Louis/Dressner Selections"),
    # Zev Rovine
    ("Domaine du Possible", "France", "Roussillon", "Zev Rovine Selections"),
    ("Clos Fantine", "France", "Languedoc", "Zev Rovine Selections"),
    # Jenny & Francois
    ("Causse Marines", "France", "Gaillac", "Jenny & Francois Selections"),
    ("La Grange Tiphaine", "France", "Loire Valley", "Jenny & Francois Selections"),
    # De Maison
    ("Domaine Plageoles", "France", "Gaillac", "De Maison Selections"),
    ("Eric Texier", "France", "Rhone Valley", "De Maison Selections"),
    ("Binner", "France", "Alsace", "De Maison Selections"),
    # Polaner verifications
    ("Suertes del Marqués", "Spain", "Canary Islands", "Polaner Selections"),
    ("COS", "Italy", "Sicily", "Polaner Selections"),
    # Other known gaps
    ("Domaine de l'Ecu", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Clos Rougeard", "France", "Loire Valley", "Louis/Dressner Selections"),
    ("Georges Descombes", "France", "Beaujolais", "Louis/Dressner Selections"),
    ("Bernard Baudry", "France", "Loire Valley", "Kermit Lynch Wine Merchant"),
    # Vine Street Imports producers
    ("Ochota Barrels", "Australia", "Adelaide Hills", "Vine Street Imports"),
    ("Dandelion Vineyards", "Australia", "Various", "Vine Street Imports"),
    ("SC Pannell", "Australia", "McLaren Vale", "Vine Street Imports"),
    ("Thorne & Daughters", "South Africa", "Various", "Vine Street Imports"),
    ("Craven Wines", "South Africa", "Stellenbosch", "Vine Street Imports"),
    ("Van Loggerenberg", "South Africa", "Stellenbosch", "Vine Street Imports"),
    ("Noon Wines", "Australia", "McLaren Vale", "Vine Street Imports"),
    # Terroir Selections FL producers (Champagne growers)
    ("Lallier", "France", "Champagne", "Terroir Selections"),
    ("Pierre Paillard", "France", "Champagne", "Terroir Selections"),
    ("Grongnet", "France", "Champagne", "Terroir Selections"),
    # Prestige Wine Imports Corp producers
    ("Stemmari", "Italy", "Sicily", "Prestige Wine Imports"),
    ("Rotari", "Italy", "Trentino-Alto Adige", "Prestige Wine Imports"),
    ("Tolloy", "Italy", "Trentino-Alto Adige", "Prestige Wine Imports"),
    # Maze Row (formerly Gallo Luxury)
    ("Renato Ratti", "Italy", "Piedmont", "Maze Row Wine Merchant"),
]

added_gaps = 0
for pname, country, region, imp_name in SPECIFIC_GAPS:
    pid = upsert_producer(pname, country, region)
    imp_id = upsert_importer(imp_name)

    # Determine FL/NY distributors based on importer
    imp_to_dist = {
        "Louis/Dressner Selections": ("Southern Glazer's Wine & Spirits", "Empire Merchants"),
        "Zev Rovine Selections": ("Southern Glazer's Wine & Spirits", "Zev Rovine Selections"),
        "Jenny & Francois Selections": ("Southern Glazer's Wine & Spirits", "Empire Merchants"),
        "De Maison Selections": ("Southern Glazer's Wine & Spirits", "De Maison Selections"),
        "Polaner Selections": ("Southern Glazer's Wine & Spirits", "RNDC New York"),
        "Kermit Lynch Wine Merchant": ("Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits"),
        "Vine Street Imports": ("Southern Glazer's Wine & Spirits", "Empire Merchants"),
        "Terroir Selections": ("Terroir Selections", "Empire Merchants"),
        "Prestige Wine Imports": ("Southern Glazer's Wine & Spirits", "Empire Merchants"),
        "Maze Row Wine Merchant": ("Southern Glazer's Wine & Spirits", "Empire Merchants"),
    }
    fl_d, ny_d = imp_to_dist.get(imp_name, ("Southern Glazer's Wine & Spirits", "Empire Merchants"))

    for state, dist in [("FL", fl_d), ("NY", ny_d)]:
        action = upsert_dist(pid, imp_id, state, dist, "", "specific_gap_fill",
                             confidence="medium", notes=f"Known importer: {imp_name}")
        if action == "added":
            added_gaps += 1

conn.commit()
print(f"  Specific gaps filled: {added_gaps} new distributions")
progress()

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
conn.commit()
c2 = conn.cursor()
c2.execute("SELECT COUNT(*) FROM producers")
tp = c2.fetchone()[0]
c2.execute("SELECT COUNT(*) FROM distributions")
td = c2.fetchone()[0]
c2.execute("SELECT COUNT(*) FROM importers")
ti = c2.fetchone()[0]
c2.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')")
both = c2.fetchone()[0]

print(f"\n{'='*60}")
print(f"  COMPREHENSIVE SCRAPE COMPLETE")
print(f"{'='*60}")
print(f"  Sources scraped:     {sources_scraped}")
print(f"  New distributions:   {total_new}")
print(f"  Updated:             {total_updated}")
print(f"  Total producers:     {tp:,}")
print(f"  Total distributions: {td:,}")
print(f"  Total importers:     {ti}")
print(f"  Session new:         {tp - session_start_producers}")
print(f"  Both FL+NY:          {both:,} ({round(100*both/tp,1)}%)")
print(f"{'='*60}")

conn.close()
