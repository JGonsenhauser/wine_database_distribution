"""
phase3_fl_boutique.py — Scrape FL boutique distributor websites for producer portfolios
"""
import requests, re, time, sqlite3, uuid, sys
from bs4 import BeautifulSoup
from datetime import date
from unidecode import unidecode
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
        r = requests.get(url, headers=HEADERS, timeout=20, verify=True)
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
         "winery", "selections", "imports", "click here", "more info", "share"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    return True

def extract_producers_from_page(url, page_text):
    """Try multiple strategies to extract producer names from a page."""
    producers = set()
    soup = BeautifulSoup(page_text, "html.parser")

    # Strategy 1: Links to producer/winery/brand pages
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if re.search(r"/(producer|winery|brand|grower|maker|estate|vineyard|wine)s?/[a-z]", href, re.I):
            if is_valid(text):
                producers.add(text)

    # Strategy 2: H2/H3 headings
    if not producers:
        for tag in ["h2", "h3", "h4"]:
            for h in soup.find_all(tag):
                text = h.get_text(strip=True)
                if is_valid(text) and len(text) < 50:
                    producers.add(text)

    # Strategy 3: List items in specific containers
    if not producers:
        for container in soup.find_all(["div", "section", "ul"], class_=re.compile(r"portfolio|producer|brand|wine", re.I)):
            for item in container.find_all(["li", "div", "a", "h3", "h4", "p"]):
                text = item.get_text(strip=True)
                if is_valid(text) and len(text) < 50:
                    producers.add(text)

    return producers

total_new = 0
total_updated = 0
dists_scraped = 0

# FL Boutique Distributors to scrape
# Format: (company_name, possible_website_urls)
FL_BOUTIQUE = [
    ("Alba Distributors of Florida", ["https://www.albadistributors.com", "https://albadistributorsfl.com"]),
    ("Alberello Wines", ["https://www.alberellowines.com"]),
    ("Alphapac Fine Wines", ["https://www.alphapacfinewines.com"]),
    ("Amici Imports", ["https://www.amiciimports.com"]),
    ("Orvino Imports & Distributing", ["https://www.orvinoimports.com"]),
    ("Gold Coast Beverage", ["https://www.goldcoastbeverage.com"]),
    ("Elevated Wine and Spirits", ["https://www.elevatedwinespirits.com"]),
    ("Fine Flavors", ["https://www.fineflavors.com"]),
    ("First World Imports", ["https://www.firstworldimports.com"]),
    ("FL Wine Brokers", ["https://www.flwinebrokers.com"]),
    ("Greater Depths Distributing", ["https://www.greaterdepths.com"]),
    ("Vinum Corp", ["https://www.vinumcorp.com"]),
    ("Cheers Distributors", ["https://www.cheersdist.com"]),
    ("Graziano Import & Export Co", ["https://www.grazianoimport.com"]),
    ("GWS Distributors", ["https://www.gwsdistributors.com"]),
    ("DiBacco Importing & Distributing", ["https://www.dibaccoimporting.com"]),
    ("Strategic Importers Inc", ["https://www.strategicimporters.com"]),
    ("Terranova Wine & Spirits", ["https://www.terranovawines.com"]),
    ("Tramonti Distributors", ["https://www.tramontidist.com"]),
    ("Tuscany Distributors Central Florida", ["https://www.tuscanydistributors.com"]),
    ("Unfiltered Unfined Wines", ["https://www.unfilteredunfined.com"]),
    ("Vineyard Selections", ["https://www.vineyardselections.com"]),
    ("Vintage Distributors", ["https://www.vintagedistributors.com"]),
    ("Florida Fine Wine Imports", ["https://www.floridafinewineimports.com", "https://floridafinewine.com"]),
    ("Stella Wine & Spirits", ["https://www.stellawinespirits.com"]),
    ("Cuvee Selection", ["https://www.cuveeselection.com"]),
    ("Crush Distributors", ["https://www.crushdistributors.com"]),
    ("Mountain Wine Cellars", ["https://www.mountainwinecellars.com"]),
    ("GOS Wines & Spirits", ["https://www.goswines.com"]),
    ("Palmetto Wine & Spirits", ["https://www.palmettowine.com"]),
    ("Legacy Wine Group", ["https://www.legacywinegroup.com"]),
    ("JF Wine Imports", ["https://www.jfwineimports.com"]),
    ("Hellas Imports", ["https://www.hellasimports.com"]),
    ("HSW Spirits", ["https://www.hswspirits.com"]),
    ("Florida Distributing Company", ["https://www.floridadistributing.com"]),
    ("Classic Wines Florida", ["https://www.classicwinesfl.com"]),
    ("Euro Wines", ["https://www.eurowines.com"]),
    ("Southern Italy Wine Specialists", ["https://www.siwsllc.com", "https://www.southernitalywine.com"]),
    ("Terroir Selections", ["https://www.terroirselections.com"]),
    ("BBC Wine Imports", ["https://www.bbcwineimports.com"]),
    ("Canopy Wine Selections", ["https://www.canopywine.com"]),
    ("Capital Wine", ["https://www.capitalwine.com"]),
    ("Gallery Wines", ["https://www.gallerywines.com"]),
    ("Global Select Wines", ["https://www.globalselectwines.com"]),
    ("Global Wines", ["https://www.globalwines.com"]),
    ("SAWM Imports", ["https://www.sawmimports.com"]),
    ("Silk Road Wines", ["https://www.silkroadwines.com"]),
    ("Solera Imports", ["https://www.soleraimports.com"]),
    ("Superb Wines International", ["https://www.superbwines.com"]),
    ("Tuscany Wines Import", ["https://www.tuscanywinesimport.com"]),
    ("Vinifera Distributing of Florida", ["https://www.viniferafl.com"]),
]

for company_name, urls in FL_BOUTIQUE:
    print(f"\n--- {company_name} ---")
    found_site = False

    for url in urls:
        r = fetch_url(url, delay=2.0)
        if r and r.status_code == 200 and len(r.text) > 500:
            found_site = True
            print(f"  Found: {url} ({len(r.text)} chars)")

            # Check for login requirement
            lower_text = r.text.lower()
            if "sign in" in lower_text[:500] or "login required" in lower_text[:500]:
                print(f"  Login required — skipping")
                break

            producers = extract_producers_from_page(url, r.text)

            # Also check common portfolio pages
            if len(producers) < 3:
                for path in ["/portfolio", "/our-wines", "/producers", "/brands", "/wines"]:
                    r2 = fetch_url(url.rstrip("/") + path, delay=2.0)
                    if r2 and r2.status_code == 200 and len(r2.text) > 500:
                        producers |= extract_producers_from_page(url + path, r2.text)

            if producers:
                print(f"  Extracted {len(producers)} producers")
                imp_id = upsert_importer(company_name, url)
                added = 0
                for name in producers:
                    pid = upsert_producer(name)
                    action = upsert_dist(pid, imp_id, "FL", company_name, url,
                                         company_name.lower().replace(" ", "_"),
                                         confidence="medium",
                                         notes=f"FL boutique distributor: {company_name}")
                    if action == "added":
                        added += 1
                        total_new += 1
                conn.commit()
                dists_scraped += 1
                print(f"  Added {added} new FL distributions")
            else:
                print(f"  No producers extractable")
            break

    if not found_site:
        print(f"  No working website found")

    sys.stdout.flush()

# Final stats
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE state='FL'")
fl = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"PHASE 3 COMPLETE")
print(f"  FL boutique distributors scraped: {dists_scraped}")
print(f"  New FL distributions added: {total_new}")
print(f"  Total producers: {tp}")
print(f"  Total FL distributions: {fl}")
print(f"{'='*60}")

conn.close()
