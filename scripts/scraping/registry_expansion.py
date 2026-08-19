"""
registry_expansion.py — Scrape official wine registries for producer identity data.
Producers table only — no distribution records.
"""
import sqlite3, uuid, re, time, sys
from unidecode import unidecode
from playwright.sync_api import sync_playwright
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login",
         "search", "shop", "cart", "menu", "all", "filter", "red", "white",
         "rosé", "rose", "sparkling", "spirits", "beer", "view all",
         "learn more", "read more", "subscribe", "newsletter", "privacy",
         "terms", "cookie", "blog", "news", "events", "press", "careers",
         "share", "explore", "discover", "brands", "producers", "winery",
         "next", "previous", "back", "close", "sign in", "log in",
         "sort by", "price", "rating", "vintage", "grape", "region",
         "country", "type", "organic", "natural", "biodynamic",
         "accept cookies", "load more", "show more", "see all",
         "reset filters", "apply", "clear", "results", "no results",
         "wineries", "estates", "domaines", "chateaux", "bodegas",
         "find a winery", "winery directory", "our producers",
         "our wines", "search wineries", "search producers"}

def norm(name):
    return unidecode(name).lower().strip()

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 80:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Copyright|Photo|Image|Source|Read|Click|See|View|More|Sign|Log|Menu|Nav|Sort|Filter|Show|Accept|Load|Reset|Apply|Clear|Results|No |Get |Find |Search|Back|Next|Prev)", name, re.I):
        return False
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", name):
        return False
    if re.search(r"\b(19|20)\d{2}\b", name) and re.search(r"\b(Malbec|Cabernet|Pinot|Chardonnay|Merlot|Syrah|Sauvignon|Riesling)\b", name, re.I):
        return False
    if re.match(r"^(19|20)\d{2}$", name):
        return False
    if re.search(r"\$\d+|\d+\.\d{2}$", name):
        return False
    return True

def insert_producer(name, country, region=None):
    if not is_valid(name) or not country:
        return False
    n = norm(name)
    existing = conn.execute("SELECT producer_id, producer_country, producer_region FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if existing:
        if not existing[1] and country:
            conn.execute("UPDATE producers SET producer_country=? WHERE producer_id=?", (country, existing[0]))
        if not existing[2] and region:
            conn.execute("UPDATE producers SET producer_region=? WHERE producer_id=?", (region, existing[0]))
        return False
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, name.strip(), country, region))
    return True

before_count = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
source_stats = {}
session_new = 0

def report(source, found, new):
    global session_new
    session_new += new
    source_stats[source] = {"found": found, "new": new}
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    print(f"  [{source}] found={found}, new={new}, total={total:,}")
    if session_new > 0 and session_new % 200 < max(new, 1):
        print(f"  [PROGRESS] +{session_new} new this session, {total:,} total")
    sys.stdout.flush()

# JS extraction code — shared across all sources
EXTRACT_JS = """() => {
    const results = new Set();
    // Links to producer/winery/chateau/domaine pages
    document.querySelectorAll('a[href]').forEach(a => {
        const href = a.getAttribute('href') || '';
        const text = a.textContent.trim();
        if (/(producer|winery|winer|bodega|chateau|domaine|weingut|quinta|estate|grower|cellar|celler|cave|member|participant|chatea)/i.test(href)) {
            if (text.length > 2 && text.length < 80) results.add(text);
        }
    });
    // Card titles, list items with class hints
    document.querySelectorAll('[class*="producer"], [class*="winery"], [class*="estate"], [class*="member"], [class*="card-title"], [class*="item-title"], [class*="chateau"], [class*="domaine"], [class*="bodega"]').forEach(el => {
        const text = el.textContent.trim().split('\\n')[0].trim();
        if (text.length > 3 && text.length < 60) results.add(text);
    });
    // Headings in portfolio sections
    document.querySelectorAll('h2, h3, h4, h5').forEach(h => {
        const text = h.textContent.trim();
        if (text.length > 3 && text.length < 60) results.add(text);
    });
    // Table cells that look like names
    document.querySelectorAll('td:first-child, td:nth-child(2)').forEach(td => {
        const text = td.textContent.trim();
        if (text.length > 3 && text.length < 60 && /^[A-Z]/.test(text)) results.add(text);
    });
    return Array.from(results);
}"""

def scrape_registry(browser, name, url, country, region, max_pages=20):
    """Scrape a single registry, handling pagination."""
    print(f"\n  --- {name} ---")
    found = 0
    new = 0

    page = browser.new_page()
    page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())

    pages_scraped = 0
    urls_to_try = [url]

    # Add common pagination patterns
    for pg in range(2, max_pages + 1):
        if "?" in url:
            urls_to_try.append(f"{url}&page={pg}")
        else:
            urls_to_try.append(f"{url}?page={pg}")

    for try_url in urls_to_try:
        try:
            page.goto(try_url, timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)

            # Scroll to load lazy content
            for _ in range(8):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(0.8)

            text = page.evaluate("() => document.body ? document.body.innerText : ''")
            if not text or len(text) < 100:
                if pages_scraped > 0:
                    break  # No more pages
                continue
            if "captcha" in text.lower() or "blocked" in text.lower():
                print(f"    BLOCKED")
                break

            names = page.evaluate(EXTRACT_JS)

            page_new = 0
            for pname in names:
                if is_valid(pname):
                    was_new = insert_producer(pname, country, region)
                    found += 1
                    if was_new:
                        new += 1
                        page_new += 1

            pages_scraped += 1

            if page_new == 0 and pages_scraped > 1:
                break  # No new producers on this page — done

        except Exception as e:
            if pages_scraped > 0:
                break
            print(f"    Error: {type(e).__name__}: {str(e)[:60]}")
            break

    page.close()
    conn.commit()
    report(name, found, new)
    return found, new

# ═══════════════════════════════════════════════════════════════════════════
# SCRAPE ALL REGISTRIES
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("OFFICIAL WINE REGISTRY EXPANSION")
print("=" * 60)

REGISTRIES = [
    # European appellations
    ("Bordeaux Chateaux", "https://www.bordeaux.com/us/Our-Wines/Bordeaux-Chateaux", "France", "Bordeaux"),
    ("Bordeaux Search", "https://www.bordeaux.com/us/Our-Wines/Search-Wines", "France", "Bordeaux"),
    ("Burgundy BIVB", "https://www.bourgogne-wines.com/our-wines-our-terroirs/our-producers,2324,13513.html", "France", "Burgundy"),
    ("Champagne Official", "https://www.champagne.fr/en/from-vine-to-wine/champagne-producers", "France", "Champagne"),
    ("Champagne Brands", "https://www.champagne.fr/en/champagne-brands", "France", "Champagne"),
    ("Rioja Official", "https://www.riojawine.com/en/wineries/", "Spain", "Rioja"),
    ("Austria AWMB", "https://www.austrianwine.com/our-wine/wine-growers/", "Austria", None),
    ("Austria Search", "https://www.winesfromaustria.com/en/wineries", "Austria", None),
    ("Portugal Official", "https://www.winesofportugal.info/pagina/wineries", "Portugal", None),
    ("Portugal ViniPortugal", "https://www.viniportugal.pt/en/Producers", "Portugal", None),

    # New World official registries
    ("Oregon Wine", "https://industry.oregonwine.org/resources/winery-directory/", "USA", "Oregon"),
    ("Oregon Explore", "https://oregonwine.org/discover/wineries/", "USA", "Oregon"),
    ("Washington Wine", "https://www.washingtonwine.org/wineries/", "USA", "Washington"),
    ("Washington Find", "https://www.washingtonwine.org/find-a-winery/", "USA", "Washington"),
    ("Napa Valley Vintners", "https://napavintners.com/wineries/", "USA", "Napa Valley"),
    ("Sonoma County Vintners", "https://sonomawine.com/wineries/", "USA", "Sonoma"),
    ("Paso Robles Wine", "https://pasowine.com/wineries/", "USA", "Paso Robles"),
    ("Santa Barbara Vintners", "https://www.sbcountywines.com/wineries/", "USA", "Santa Barbara"),
    ("Finger Lakes Wine", "https://www.fingerlakeswinecountry.com/wineries/", "USA", "Finger Lakes"),
    ("Long Island Wine", "https://liwines.com/wineries/", "USA", "Long Island"),

    # Southern Hemisphere
    ("Wines of Argentina", "https://www.argentinewines.com/bodegas/", "Argentina", None),
    ("Wines of Chile", "https://www.winesofchile.org/winery-directory/", "Chile", None),
    ("Wine Australia", "https://www.wineaustralia.com/au/wineries-regions/wineries", "Australia", None),
    ("NZ Wine", "https://www.nzwine.com/en/wineries/", "New Zealand", None),
    ("Wines of South Africa", "https://www.wosa.co.za/Wines/Wineries/Wineries/", "South Africa", None),
    ("WOSA Pocketguide", "https://www.wosa.co.za/pocketguide/", "South Africa", None),

    # Additional European
    ("VDP Germany", "https://www.vdp.de/en/wines/producers/", "Germany", None),
    ("German Wine", "https://www.germanwines.de/en/wine-regions/wine-producers/", "Germany", None),
    ("Swiss Wine", "https://www.swisswine.ch/en/wineries", "Switzerland", None),
    ("Greek Wine", "https://www.greekwinemakers.com/wineries/", "Greece", None),
    ("Greek NewWines", "https://www.newwinesofgreece.com/en/wineries", "Greece", None),
    ("Croatian Wine", "https://www.winesofcroatia.com/wineries/", "Croatia", None),
    ("Slovenia Wine", "https://www.slovenianwine.com/en/wineries", "Slovenia", None),
    ("Hungary Wine", "https://www.hungarianwines.eu/wineries/", "Hungary", None),
    ("Israeli Wine", "https://www.israelwines.co.il/en/wineries", "Israel", None),

    # Italian appellations
    ("Brunello Consorzio", "https://www.consorziobrunellodimontalcino.it/en/producers/", "Italy", "Tuscany"),
    ("Barolo Barbaresco", "https://www.langhevini.it/en/producers/", "Italy", "Piedmont"),
    ("Chianti Classico", "https://www.chianticlassico.com/en/producers/", "Italy", "Tuscany"),
    ("Prosecco DOC", "https://www.prosecco.wine/en/producers/", "Italy", "Veneto"),
    ("Alto Adige Wine", "https://www.altoadigewines.com/en/wineries/", "Italy", "Trentino-Alto Adige"),

    # French regions
    ("Loire Wine", "https://www.loirevalleywine.com/en/producers", "France", "Loire Valley"),
    ("Alsace Wine", "https://www.vinsalsace.com/en/producers/", "France", "Alsace"),
    ("Rhone Valley", "https://www.vins-rhone.com/en/producers", "France", "Rhone Valley"),
    ("Provence Wine", "https://www.vinsdeprovence.com/en/producers", "France", "Provence"),
    ("Languedoc Wine", "https://www.languedoc-wines.com/en/producers", "France", "Languedoc"),
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)

    for name, url, country, region in REGISTRIES:
        scrape_registry(browser, name, url, country, region)

    browser.close()

# ═══════════════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ═══════════════════════════════════════════════════════════════════════════
conn.commit()
total_after = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]

print(f"\n{'='*60}")
print(f"  REGISTRY EXPANSION — FINAL SUMMARY")
print(f"{'='*60}")
print(f"  Producers before: {before_count:,}")
print(f"  Producers after:  {total_after:,}")
print(f"  New added:        {total_after - before_count:,}")
print()

print("  Top sources:")
for source, s in sorted(source_stats.items(), key=lambda x: -x[1]["new"]):
    if s["new"] > 0:
        print(f"    {source:35s}  found={s['found']:5d}  new={s['new']:5d}")

print("\n  Country breakdown (top 15):")
c = conn.cursor()
c.execute("SELECT COALESCE(producer_country,'(unknown)'), COUNT(*) FROM producers GROUP BY producer_country ORDER BY COUNT(*) DESC LIMIT 15")
for r in c.fetchall():
    print(f"    {r[1]:6d}  {r[0]}")

conn.close()
