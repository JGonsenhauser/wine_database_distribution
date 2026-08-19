"""
phase2_scrape.py — Scrape importer portfolios for Phase 2
"""
import requests, re, time, sqlite3, uuid, sys
from bs4 import BeautifulSoup
from datetime import date
from unidecode import unidecode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}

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

def upsert_dist(producer_id, importer_id, state, dist_name, source_url, source_name, confidence="high", notes=None):
    existing = conn.execute("SELECT dist_id, confidence FROM distributions WHERE producer_id=? AND state=?", (producer_id, state)).fetchone()
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    if existing:
        if conf_rank.get(confidence, 0) > conf_rank.get(existing[1], 0):
            conn.execute("UPDATE distributions SET importer_id=?, distributor_name=?, confidence=?, source_url=?, source_name=?, last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
                         (importer_id, dist_name, confidence, source_url, source_name, TODAY, notes, existing[0]))
            return "updated"
        return "skipped"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (did, producer_id, importer_id, state, dist_name, confidence, source_url, source_name, TODAY, notes))
    return "added"

def slug_to_name(slug):
    name = slug.replace("-", " ").replace("_", " ")
    name = re.sub(r"\b(and|of|the|de|du|des|le|la|les|di|del|dei|delle|degli|von|van|zum)\b",
                  lambda m: m.group().lower(), name.title())
    return name.strip()

def fetch_url(url, delay=2.0, timeout=20):
    try:
        time.sleep(delay)
        r = requests.get(url, headers=HEADERS, timeout=timeout, verify=True)
        r.raise_for_status()
        return r
    except requests.exceptions.SSLError:
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout, verify=False)
            r.raise_for_status()
            return r
        except:
            pass
    except Exception as e:
        print(f"    Fetch error: {url} -- {type(e).__name__}: {e}")
    return None

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login", "search",
         "producers", "our wines", "brand", "brands", "all", "view all", "learn more",
         "shop", "buy", "order", "back to", "menu", "close", "open", "filter",
         "read more", "explore", "discover", "see all", "view", "reset", "tools",
         "story", "news", "events", "blog", "press", "careers", "privacy", "terms",
         "winery", "estate", "vineyards", "selections", "imports", "next", "previous",
         "region", "country", "grape", "variety", "type", "red", "white", "rose",
         "sparkling", "dessert", "fortified", "organic", "biodynamic", "natural",
         "click here", "more info", "details", "overview", "share", "print"}

def is_valid_producer(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name):
        return False
    if re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^\d+$", name):
        return False
    return True

# Running totals
total_new = 0
total_updated = 0
importers_scraped = 0
producers_processed = 0

def report_progress():
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM producers")
    tp = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM importers")
    ti = c.fetchone()[0]
    print(f"  [RUNNING] producers={tp}, importers={ti}, new_dists={total_new}, updated={total_updated}")

def scrape_importer(importer_name, website, portfolio_url, fl_dist, ny_dist, source_name,
                    slug_pattern=None, sitemap_url=None):
    global total_new, total_updated, importers_scraped, producers_processed
    print(f"\n--- Scraping: {importer_name} ---")

    imp_id = upsert_importer(importer_name, website)
    added = updated = found = 0
    names = set()  # (name, url) pairs

    # Strategy 1: WordPress sitemap
    for smap in [sitemap_url,
                 website.rstrip("/") + "/wp-sitemap-posts-producer-1.xml",
                 website.rstrip("/") + "/wp-sitemap-posts-brand-1.xml",
                 website.rstrip("/") + "/wp-sitemap-posts-page-1.xml",
                 website.rstrip("/") + "/sitemap.xml"]:
        if smap and not names:
            r = fetch_url(smap)
            if r and r.status_code == 200 and "<loc>" in r.text:
                urls = re.findall(r"<loc>([^<]+)</loc>", r.text)
                # Look for sub-sitemaps
                for u in urls:
                    if "sitemap" in u and u != smap:
                        r2 = fetch_url(u)
                        if r2 and "<loc>" in r2.text:
                            urls.extend(re.findall(r"<loc>([^<]+)</loc>", r2.text))

                for u in urls:
                    # Filter to producer/brand/winery pages
                    if re.search(r"/(producer|brand|winery|grower|maker|estate|wine)/[a-z]", u, re.I):
                        slug = u.rstrip("/").split("/")[-1]
                        name = slug_to_name(slug)
                        if is_valid_producer(name):
                            names.add((name, u))

                if names:
                    print(f"  Sitemap strategy: {len(names)} producers from {smap}")

    # Strategy 2: Portfolio page scraping
    if not names and portfolio_url:
        r = fetch_url(portfolio_url)
        if r and r.status_code == 200 and len(r.text) > 500:
            page = BeautifulSoup(r.text, "html.parser")

            # Try specific slug patterns
            for a in page.find_all("a", href=True):
                href = a["href"]
                text = a.get_text(strip=True)

                matched = False
                if slug_pattern and re.search(slug_pattern, href):
                    matched = True
                elif re.search(r"/(producer|winery|brand|grower|maker|estate|vineyard)s?/[a-z]", href, re.I):
                    matched = True

                if matched:
                    name = text if is_valid_producer(text) else slug_to_name(href.rstrip("/").split("/")[-1])
                    if is_valid_producer(name):
                        full_url = href if href.startswith("http") else website.rstrip("/") + href
                        names.add((name, full_url))

            # Try Shopify products.json
            if not names:
                shopify_url = website.rstrip("/") + "/products.json?limit=250"
                r2 = fetch_url(shopify_url)
                if r2 and r2.status_code == 200:
                    try:
                        data = r2.json()
                        vendors = set()
                        for p in data.get("products", []):
                            v = p.get("vendor", "").strip()
                            if is_valid_producer(v):
                                vendors.add(v)
                        for v in vendors:
                            names.add((v, shopify_url))
                        if names:
                            print(f"  Shopify strategy: {len(names)} vendors")
                    except:
                        pass

            # Try h2/h3/h4 headings as producer names
            if not names:
                for tag in ["h2", "h3", "h4"]:
                    for h in page.find_all(tag):
                        text = h.get_text(strip=True)
                        if is_valid_producer(text) and len(text) > 3 and len(text) < 50:
                            names.add((text, portfolio_url))

            if names:
                print(f"  Portfolio page strategy: {len(names)} producers")
        elif r:
            print(f"  Page too small ({len(r.text)} chars) or error")
        else:
            print(f"  Failed to fetch portfolio page")

    # Strategy 3: Sitemap.php or similar
    if not names:
        for sitemap_path in ["/sitemap.php", "/sitemap.xml", "/sitemap_index.xml"]:
            r = fetch_url(website.rstrip("/") + sitemap_path)
            if r and r.status_code == 200:
                # Look for producer/winery slugs
                for pattern in [r"/(producer|winery|brand|grower)/([a-z0-9\-]+)", r"/wines?/([a-z0-9\-]+)"]:
                    matches = re.findall(pattern, r.text)
                    for m in matches:
                        slug = m[-1] if isinstance(m, tuple) else m
                        name = slug_to_name(slug)
                        if is_valid_producer(name):
                            names.add((name, website))

    if not names:
        print(f"  No producers found — site may require JS rendering")
        return 0, 0, 0

    # Store results
    for name, url in names:
        found += 1
        producers_processed += 1
        pid = upsert_producer(name)
        for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
            action = upsert_dist(pid, imp_id, state, dist, url, source_name,
                                 notes=f"{importer_name} portfolio")
            if action == "added":
                added += 1
            elif action == "updated":
                updated += 1

        if producers_processed % 100 == 0:
            conn.commit()
            report_progress()

    conn.commit()
    total_new += added
    total_updated += updated
    if found > 0:
        importers_scraped += 1
    print(f"  Result: found={found}, added={added}, updated={updated}")
    return found, added, updated


# ═══════════════════════════════════════════════════════════════════════════
# IMPORTER LIST
# ═══════════════════════════════════════════════════════════════════════════

IMPORTERS_TO_SCRAPE = [
    # Large national importers
    ("Constellation Brands", "https://www.cbrands.com", "https://www.cbrands.com/brands/wine",
     "Southern Glazer's Wine & Spirits", "Southern Glazer's Wine & Spirits", "constellation", r"/brands?/"),
    ("Gallo Wine Importers", "https://www.gallo.com", "https://www.gallo.com/wines",
     "Southern Glazer's Wine & Spirits", "Southern Glazer's Wine & Spirits", "gallo", r"/wines?/"),
    ("Trinchero Family Estates", "https://www.trinchero.com", "https://www.trinchero.com/our-brands",
     "Southern Glazer's Wine & Spirits", "Southern Glazer's Wine & Spirits", "trinchero", r"/our-brands/"),
    ("Guarachi Wine Partners", "https://www.guarachiwinepartners.com", "https://www.guarachiwinepartners.com/our-wines",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "guarachi", r"/wine/"),
    ("Dreyfus Ashby", "https://www.dreyfusashby.com", "https://www.dreyfusashby.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "dreyfus_ashby", r"/producer/"),
    ("Rare Wine Co", "https://www.therarewineco.com", "https://www.therarewineco.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits", "rare_wine", r"/portfolio/"),
    ("Zev Rovine Selections", "https://www.zfrwines.com", "https://www.zfrwines.com/producers",
     "Southern Glazer's Wine & Spirits", "Zev Rovine Selections (self)", "zev_rovine", r"/producer/"),
    ("Jenny & Francois Selections", "https://www.jennyandfrancois.com", "https://www.jennyandfrancois.com/producers",
     "Southern Glazer's Wine & Spirits", "Jenny & Francois (self)", "jenny_francois", r"/producer/"),
    ("Selection Massale", "https://www.selectionmassale.com", "https://www.selectionmassale.com/producers",
     "Southern Glazer's Wine & Spirits", "Selection Massale (self)", "selection_massale", r"/producer/"),
    ("Vom Boden", "https://www.vomboden.com", "https://www.vomboden.com/producers",
     "Southern Glazer's Wine & Spirits", "Vom Boden (self)", "vom_boden", r"/producer/"),
    ("Savio Soares Selections", "https://www.savioselections.com", "https://www.savioselections.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "savio_soares", r"/portfolio/"),
    ("Michael Corso Selections", "https://www.michaelcorsoselections.com", "https://www.michaelcorsoselections.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "michael_corso", r"/producer/"),
    ("Domenico Selections", "https://www.domenicoselections.com", "https://www.domenicoselections.com/wines",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "domenico", r"/wine/"),
    ("Marc de Grazia Selections", "https://www.marcdegrazia.com", "https://www.marcdegrazia.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "marc_de_grazia", r"/producer/"),
    ("Banville Wine Merchants", "https://www.banvilleandjones.com", "https://www.banvilleandjones.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Banville (self)", "banville", r"/portfolio/"),
    ("Cape Classics", "https://www.capeclassics.com", "https://www.capeclassics.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "cape_classics", r"/producer/"),
    ("Old Bridge Cellars", "https://www.oldbridgecellars.com", "https://www.oldbridgecellars.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "old_bridge", r"/producer/"),
    ("Hand Picked Selections", "https://www.handpickedselections.com", "https://www.handpickedselections.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "hand_picked", r"/portfolio/"),
    ("De Maison Selections", "https://www.demaisonselections.com", "https://www.demaisonselections.com/producers",
     "Southern Glazer's Wine & Spirits", "De Maison (self)", "de_maison", r"/producer/"),
    ("Classical Wines from Spain", "https://www.classicalwines.com", "https://www.classicalwines.com/wineries",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "classical_wines", r"/winer/"),
    ("Veritas Imports", "https://www.veritasimports.com", "https://www.veritasimports.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "veritas", r"/producer/"),
    ("Wein-Bauer Imports", "https://www.weinbauerimports.com", "https://www.weinbauerimports.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "wein_bauer", r"/portfolio/"),
    ("Preiss Imports", "https://www.preissimports.com", "https://www.preissimports.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "preiss", r"/producer/"),
    ("Langdon-Shiverick", "https://www.langdonshiverick.com", "https://www.langdonshiverick.com/our-wines",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "langdon_shiverick", r"/wine/"),
    ("Opici Family Distributing", "https://www.opiciwines.com", "https://www.opiciwines.com/brands",
     "Southern Glazer's Wine & Spirits", "Opici Family (self)", "opici", r"/brand/"),
    ("Freixenet Mionetto USA", "https://www.freixenetmionettousa.com", "https://www.freixenetmionettousa.com/brands",
     "Southern Glazer's Wine & Spirits", "Southern Glazer's Wine & Spirits", "freixenet", r"/brand/"),
    ("Fantis Imports", "https://www.fantisimports.com", "https://www.fantisimports.com/wines",
     "Southern Glazer's Wine & Spirits", "Fantis (self)", "fantis", r"/wine/"),
    ("Nestor Imports", "https://www.nestorimports.com", "https://www.nestorimports.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Nestor (self)", "nestor", r"/portfolio/"),
    ("Apollo Fine Wine & Spirits", "https://www.apollofinewine.com", "https://www.apollofinewine.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "apollo", r"/portfolio/"),
    ("Winemonger", "https://www.winemonger.com", "https://www.winemonger.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "winemonger", r"/producer/"),
    ("Grape Collective", "https://www.grapecollective.com", "https://www.grapecollective.com/wines",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "grape_collective", r"/wine/"),
    ("Arvi Wines", "https://www.arviwines.com", "https://www.arviwines.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "arvi", r"/portfolio/"),
    ("Global Vineyard Importers", "https://www.globalvineyard.com", "https://www.globalvineyard.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "global_vineyard", r"/portfolio/"),
    ("Winesource International", "https://www.winesource.com", "https://www.winesource.com/producers",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "winesource", r"/producer/"),
    ("Fruit of the Vines", "https://www.fruitofthevines.com", "https://www.fruitofthevines.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "fruit_vines", r"/portfolio/"),
    ("Billington Wines", "https://www.billingtonwines.com", "https://www.billingtonwines.com/portfolio",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "billington", r"/portfolio/"),
    ("LVC International", "https://www.lvcinternational.com", "https://www.lvcinternational.com/brands",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "lvc", r"/brand/"),
    ("Medco Atlantic", "https://www.medcoatlantic.com", "https://www.medcoatlantic.com/brands",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "medco", r"/brand/"),
    ("Franciacorta US Corp", "https://www.franciacortausa.com", "https://www.franciacortausa.com/brands",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "franciacorta", r"/brand/"),
    ("M.S. Walker", "https://www.mswalker.com", "https://www.mswalker.com/wine",
     "Southern Glazer's Wine & Spirits", "M.S. Walker (self)", "ms_walker", r"/wine/"),
    ("IPO Wines", "https://www.ipowines.com", "https://www.ipowines.com/portfolio",
     "Southern Glazer's Wine & Spirits", "IPO Wines (self)", "ipo_wines", r"/portfolio/"),
]

# Run all
for imp_data in IMPORTERS_TO_SCRAPE:
    name, website, portfolio, fl_dist, ny_dist, source_id, slug_pat = imp_data
    try:
        scrape_importer(name, website, portfolio, fl_dist, ny_dist, source_id, slug_pat)
    except Exception as e:
        print(f"  ERROR scraping {name}: {e}")
    sys.stdout.flush()

# Final report
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM importers")
ti = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions")
td = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"PHASE 2 COMPLETE")
print(f"  Importers scraped successfully: {importers_scraped}")
print(f"  New distributions added: {total_new}")
print(f"  Distributions updated: {total_updated}")
print(f"  Total producers: {tp}")
print(f"  Total importers: {ti}")
print(f"  Total distributions: {td}")
print(f"{'='*60}")

conn.close()
