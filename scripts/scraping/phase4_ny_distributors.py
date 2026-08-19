"""
phase4_ny_distributors.py — Scrape NY boutique distributor websites for producer portfolios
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
         "blog", "press", "careers", "privacy", "terms", "back", "next", "previous"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    return True

def extract_producers(url, page_text):
    producers = set()
    soup = BeautifulSoup(page_text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if re.search(r"/(producer|winery|brand|grower|maker|estate|vineyard|wine)s?/[a-z]", href, re.I):
            if is_valid(text):
                producers.add(text)
    if not producers:
        for tag in ["h2", "h3", "h4"]:
            for h in soup.find_all(tag):
                text = h.get_text(strip=True)
                if is_valid(text) and len(text) < 50:
                    producers.add(text)
    return producers

total_new = 0
dists_scraped = 0

# NY Boutique Distributors
NY_BOUTIQUE = [
    ("Dreyfus Ashby Inc", ["https://www.dreyfusashby.com"]),
    ("DVM Importing Co", ["https://www.dvmimporting.com"]),
    ("Empire Beverage Solutions", ["https://www.empirebeverage.com"]),
    ("Fantis Imports", ["https://www.fantisimports.com"]),
    ("Franciacorta US Corp", ["https://www.franciacortausa.com"]),
    ("F.L. Navarro Ltd", ["https://www.flnavarro.com"]),
    ("Dana Distributors Inc", ["https://www.danadistributors.com"]),
    ("Lake Beverage Corp", ["https://www.lakebeverage.com"]),
    ("Langdon-Shiverick", ["https://www.langdonshiverick.com"]),
    ("La Ville Imports", ["https://www.lavilleimports.com"]),
    ("Le Cantine Inc", ["https://www.lecantine.com"]),
    ("Lieber Bros Inc", ["https://www.lieberbros.com"]),
    ("LVC International", ["https://www.lvcinternational.com"]),
    ("M.S. Walker Inc", ["https://www.mswalker.com"]),
    ("Maivino Inc", ["https://www.maivino.com"]),
    ("Medco Atlantic Inc", ["https://www.medcoatlantic.com"]),
    ("Meridian Prime Inc", ["https://www.meridianprime.com"]),
    ("Nestor Imports", ["https://www.nestorimports.com"]),
    ("Opici Family Distributing", ["https://www.opiciwines.com"]),
    ("The Wine Emporium Ltd", ["https://www.wineemporium.com"]),
    ("Allied Beverage Group", ["https://www.alliedbeverage.com"]),
    ("Kinson Wholesale Inc", ["https://www.kinsonwholesale.com"]),
    ("Banville Wine Merchants", ["https://www.banvilleandjones.com"]),
    ("Apollo Fine Wine & Spirits", ["https://www.apollofinewine.com"]),
    ("Bacchanal Wine Imports", ["https://www.bacchanalwine.com"]),
    ("Angels Share Wine Imports", ["https://www.angelsshareimports.com"]),
    ("Communal Brands", ["https://www.communalbrands.com"]),
    ("Biagio Cru and Estate Wines", ["https://www.biagiocru.com"]),
]

for company_name, urls in NY_BOUTIQUE:
    print(f"\n--- {company_name} ---")
    found_site = False

    for url in urls:
        r = fetch_url(url, delay=2.0)
        if r and r.status_code == 200 and len(r.text) > 500:
            found_site = True
            print(f"  Found: {url} ({len(r.text)} chars)")

            lower_text = r.text.lower()
            if "sign in" in lower_text[:500] or "login required" in lower_text[:500]:
                print(f"  Login required -- skipping")
                break

            producers = extract_producers(url, r.text)

            if len(producers) < 3:
                for path in ["/portfolio", "/our-wines", "/producers", "/brands", "/wines"]:
                    r2 = fetch_url(url.rstrip("/") + path, delay=2.0)
                    if r2 and r2.status_code == 200 and len(r2.text) > 500:
                        producers |= extract_producers(url + path, r2.text)

            # Try Shopify
            if len(producers) < 3:
                r3 = fetch_url(url.rstrip("/") + "/products.json?limit=250", delay=2.0)
                if r3 and r3.status_code == 200:
                    try:
                        data = r3.json()
                        for p in data.get("products", []):
                            v = p.get("vendor", "").strip()
                            if is_valid(v):
                                producers.add(v)
                    except:
                        pass

            if producers:
                print(f"  Extracted {len(producers)} producers")
                imp_id = upsert_importer(company_name, url)
                added = 0
                for name in producers:
                    pid = upsert_producer(name)
                    action = upsert_dist(pid, imp_id, "NY", company_name, url,
                                         company_name.lower().replace(" ", "_"),
                                         confidence="medium",
                                         notes=f"NY distributor: {company_name}")
                    if action == "added":
                        added += 1
                        total_new += 1
                conn.commit()
                dists_scraped += 1
                print(f"  Added {added} new NY distributions")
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
c.execute("SELECT COUNT(*) FROM distributions WHERE state='NY'")
ny = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"PHASE 4 COMPLETE")
print(f"  NY distributors scraped: {dists_scraped}")
print(f"  New NY distributions added: {total_new}")
print(f"  Total producers: {tp}")
print(f"  Total NY distributions: {ny}")
print(f"{'='*60}")

conn.close()
