"""
pass2_playwright.py — Retry failed importers with Playwright headless browser
"""
import sqlite3, uuid, re, time, sys
from datetime import date
from unidecode import unidecode
from playwright.sync_api import sync_playwright
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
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

def upsert_dist(pid, imp_id, state, dist_name, source_url="", source_name="playwright_scrape", confidence="high"):
    existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    if existing:
        conn.execute("UPDATE distributions SET importer_id=COALESCE(importer_id,?), distributor_name=COALESCE(distributor_name,?), last_verified=?, updated_at=datetime('now') WHERE dist_id=?",
                     (imp_id, dist_name, TODAY, existing[0]))
        return "updated"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified) VALUES (?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source_url, source_name, TODAY))
    return "added"

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login", "search",
         "producers", "our wines", "brand", "brands", "all", "view all", "learn more",
         "shop", "buy", "order", "menu", "close", "filter", "read more", "explore",
         "discover", "see all", "view", "reset", "tools", "story", "news", "events",
         "blog", "press", "careers", "privacy", "terms", "back", "next", "previous",
         "winery", "selections", "imports", "share", "red", "white", "rosé", "rose",
         "sparkling", "region", "country", "grape", "type", "natural", "organic"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    return True

total_new = 0
total_updated = 0
sources_done = 0

# Sources to retry with Playwright
SOURCES = [
    # (name, url, importer_name, fl_dist, ny_dist, extract_strategy)
    ("Rosenthal Wine Merchant", "https://www.madrosewines.com/producers", "Rosenthal Wine Merchant",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
    ("Hand Picked Selections", "https://www.handpickedselections.com/portfolio", "Hand Picked Selections",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
    ("Vignaioli Selection", "https://www.vignaioli.com/producers", "Vignaioli Selection",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
    ("Maze Row Wine Merchant", "https://www.mazerow.com/producers", "Maze Row Wine Merchant",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
    ("Independence Wine", "https://www.independencewine.com/portfolio", "Independence Wine",
     "Southern Glazer's Wine & Spirits", "Independence Wine", "links"),
    ("Banville Wine Merchants", "https://www.banvillewine.com/portfolio", "Banville Wine Merchants",
     "Southern Glazer's Wine & Spirits", "Banville Wine Merchants", "links"),
    ("Metropolis Wine Merchant", "https://www.metropoliswine.com/producers", "Metropolis Wine Merchant",
     "Southern Glazer's Wine & Spirits", "Metropolis Wine Merchant", "links"),
    ("De Maison Selections", "https://www.demaisonselections.com/portfolio", "De Maison Selections",
     "Southern Glazer's Wine & Spirits", "De Maison Selections", "links"),
    ("Terroir Selections", "https://www.terroirselections.com/producers", "Terroir Selections",
     "Terroir Selections", "Empire Merchants", "links"),
    ("Opici Wine Company", "https://www.opiciwines.com/brands", "Opici Family Distributing",
     "Southern Glazer's Wine & Spirits", "Opici Family Distributing", "links"),
    ("Wineberry America", "https://www.wineberry.com/wines", "Wineberry America",
     "Southern Glazer's Wine & Spirits", "Wineberry America", "links"),
    ("Baron Francois Ltd", "https://www.baronfrancois.com/wines", "Baron Francois Ltd",
     "Southern Glazer's Wine & Spirits", "Baron Francois Ltd", "links"),
    ("Neal Rosenthal / Mad Rose", "https://www.madebyhand.net/producers", "Rosenthal Wine Merchant",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
    ("Prestige Wine Imports", "https://www.prestigewineimports.com/brands", "Prestige Wine Imports",
     "Southern Glazer's Wine & Spirits", "Empire Merchants", "links"),
]

# Additional URLs to try for each source
ALT_PATHS = ["/portfolio", "/producers", "/our-wines", "/brands", "/wines",
             "/our-producers", "/wineries", "/winemakers"]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)

    for source_name, url, imp_name, fl_dist, ny_dist, strategy in SOURCES:
        print(f"\n--- {source_name} ---")
        imp_id = upsert_importer(imp_name, url.split("/")[0] + "//" + url.split("/")[2])
        found_names = set()

        # Try main URL and alternates
        base = url.rsplit("/", 1)[0] if "/" in url[10:] else url
        urls_to_try = [url] + [base.rstrip("/") + p for p in ALT_PATHS if base.rstrip("/") + p != url]

        for try_url in urls_to_try[:5]:
            if found_names:
                break
            try:
                page = browser.new_page()
                page.goto(try_url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)  # Wait for JS render

                # Scroll to trigger lazy loading
                for _ in range(5):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1)

                # Extract producer names from links
                producers = page.evaluate("""() => {
                    const results = [];
                    const seen = new Set();

                    // Strategy 1: Links with producer/winery/brand paths
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.getAttribute('href') || '';
                        const text = a.textContent.trim();
                        if (/\\/(producer|winery|brand|grower|maker|estate|wine)s?\\/[a-z]/i.test(href)) {
                            if (text && text.length > 2 && text.length < 60 && !seen.has(text.toLowerCase())) {
                                seen.add(text.toLowerCase());
                                results.push(text);
                            }
                        }
                    });

                    // Strategy 2: If few links, try h2/h3/h4 headings
                    if (results.length < 3) {
                        document.querySelectorAll('h2, h3, h4').forEach(h => {
                            const text = h.textContent.trim();
                            if (text && text.length > 2 && text.length < 50 && !seen.has(text.toLowerCase())) {
                                seen.add(text.toLowerCase());
                                results.push(text);
                            }
                        });
                    }

                    // Strategy 3: List items in portfolio containers
                    if (results.length < 3) {
                        document.querySelectorAll('.producer, .brand, .winery, [class*="producer"], [class*="brand"], [class*="portfolio"]').forEach(el => {
                            const text = el.textContent.trim().split('\\n')[0].trim();
                            if (text && text.length > 2 && text.length < 50 && !seen.has(text.toLowerCase())) {
                                seen.add(text.toLowerCase());
                                results.push(text);
                            }
                        });
                    }

                    return results;
                }""")

                for pname in producers:
                    if is_valid(pname):
                        found_names.add(pname)

                if found_names:
                    print(f"  {try_url}: {len(found_names)} producers")

                page.close()
            except Exception as e:
                print(f"  {try_url}: error — {type(e).__name__}")
                try:
                    page.close()
                except:
                    pass

        # Try sitemap as fallback
        if not found_names:
            try:
                page = browser.new_page()
                domain = url.split("/")[0] + "//" + url.split("/")[2]
                page.goto(domain + "/sitemap.xml", timeout=15000)
                time.sleep(2)
                content = page.content()
                # Extract producer URLs from sitemap
                slugs = re.findall(r"/(producer|winery|brand|grower)/([a-z0-9\-]+)/", content)
                for _, slug in slugs:
                    name = slug.replace("-", " ").replace("_", " ").title()
                    name = re.sub(r"\b(And|Of|The|De|Du|Des|Le|La|Les|Di|Del)\b",
                                  lambda m: m.group().lower(), name)
                    if is_valid(name):
                        found_names.add(name)
                if found_names:
                    print(f"  Sitemap: {len(found_names)} producers")
                page.close()
            except:
                try:
                    page.close()
                except:
                    pass

        if not found_names:
            print(f"  No producers found (JS render + sitemap failed)")
            continue

        # Store results
        added = updated = 0
        for pname in found_names:
            pid = upsert_producer(pname)
            for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
                action = upsert_dist(pid, imp_id, state, dist, url, source_name.lower().replace(" ", "_"))
                if action == "added":
                    added += 1
                elif action == "updated":
                    updated += 1

        conn.commit()
        total_new += added
        total_updated += updated
        sources_done += 1
        print(f"  Result: found={len(found_names)}, added={added}, updated={updated}")
        sys.stdout.flush()

    browser.close()

# Final stats
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
ny = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]
both = conn.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')").fetchone()[0]

print(f"\n{'='*60}")
print(f"  PASS 2 COMPLETE — Playwright retry")
print(f"{'='*60}")
print(f"  Sources attempted:  {len(SOURCES)}")
print(f"  Sources with data:  {sources_done}")
print(f"  New distributions:  {total_new}")
print(f"  Updated:            {total_updated}")
print(f"  Total producers:    {total:,}")
print(f"  FL coverage:        {fl:,} ({round(100*fl/total,1)}%)")
print(f"  NY coverage:        {ny:,} ({round(100*ny/total,1)}%)")
print(f"  Both FL+NY:         {both:,} ({round(100*both/total,1)}%)")
print(f"{'='*60}")

conn.close()
