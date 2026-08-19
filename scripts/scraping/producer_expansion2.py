"""
producer_expansion2.py — Continue producer-first discovery
Official registries, auction houses, retailers, publications, US state associations.
Producers table only — no distribution records for new entries.
"""
import sqlite3, uuid, re, time, sys
from datetime import date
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
         "wineries", "estates", "domaines", "chateaux", "bodegas"}

def norm(name):
    return unidecode(name).lower().strip()

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 80:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Copyright|Photo|Image|Source|Read|Click|See|View|More|Sign|Log|Menu|Nav|Sort|Filter|Show|Accept|Load|Reset|Apply|Clear|Results|No |Get )", name, re.I):
        return False
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", name):
        return False
    if re.search(r"\b(Malbec|Cabernet|Pinot|Chardonnay|Merlot|Syrah|Sauvignon|Riesling|Tempranillo)\b.*\b(19|20)\d{2}\b", name, re.I):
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
        pid = existing[0]
        if not existing[1] and country:
            conn.execute("UPDATE producers SET producer_country=? WHERE producer_id=?", (country, pid))
        if not existing[2] and region:
            conn.execute("UPDATE producers SET producer_region=? WHERE producer_id=?", (region, pid))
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
    sys.stdout.flush()

def scrape_page(browser, url, country, region=None, source_name="registry"):
    """Scrape a single page for producer names."""
    found = 0
    new = 0
    try:
        page = browser.new_page()
        page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())
        page.goto(url, timeout=25000, wait_until="domcontentloaded")
        time.sleep(3)

        # Scroll
        for _ in range(5):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(0.8)

        # Check for block
        text = page.evaluate("() => document.body ? document.body.innerText : ''")
        if not text or len(text) < 100:
            page.close()
            return 0, 0
        if "captcha" in text.lower() or "blocked" in text.lower():
            page.close()
            return -1, 0  # Signal blocked

        # Extract names via multiple strategies
        names = page.evaluate("""() => {
            const results = new Set();
            // Links to producer/winery pages
            document.querySelectorAll('a[href]').forEach(a => {
                const href = a.getAttribute('href') || '';
                const text = a.textContent.trim();
                if (/\\/(producer|winery|winer|bodega|chateau|domaine|weingut|quinta|estate|grower|cellar|celler|cave|maker|brand|member|participant)\\/|\\/(wineries|producers|estates|domaines|chateaux|bodegas)\\//i.test(href)) {
                    if (text.length > 2 && text.length < 80) results.add(text);
                }
            });
            // Headings in portfolio/list sections
            document.querySelectorAll('h2, h3, h4, h5').forEach(h => {
                const text = h.textContent.trim();
                if (text.length > 3 && text.length < 60) results.add(text);
            });
            // Cards / list items with class hints
            document.querySelectorAll('[class*="producer"], [class*="winery"], [class*="estate"], [class*="member"], [class*="card-title"], [class*="item-title"]').forEach(el => {
                const text = el.textContent.trim().split('\\n')[0].trim();
                if (text.length > 3 && text.length < 60) results.add(text);
            });
            return Array.from(results);
        }""")

        for name in names:
            if is_valid(name):
                was_new = insert_producer(name, country, region)
                found += 1
                if was_new:
                    new += 1

        page.close()
    except Exception as e:
        print(f"    Error: {type(e).__name__}: {str(e)[:80]}")
        try:
            page.close()
        except:
            pass

    return found, new

# ═══════════════════════════════════════════════════════════════════════════
# BATCH 1 — Official wine registries
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("BATCH 1 — Official wine registries")
print("=" * 60)

REGISTRIES = [
    ("Bordeaux Chateaux", "https://www.bordeaux.com/us/Our-Wines/Bordeaux-Chateaux", "France", "Bordeaux"),
    ("Burgundy Producers", "https://www.bourgogne-wines.com/our-wines-our-terroirs/our-producers,2324,13513.html", "France", "Burgundy"),
    ("Champagne Producers", "https://www.champagne.fr/en/from-vine-to-wine/champagne-producers", "France", "Champagne"),
    ("Rioja Wineries", "https://www.riojawine.com/en/wineries/", "Spain", "Rioja"),
    ("Ribera del Duero", "https://en.riberadelduero.es/wineries", "Spain", "Ribera del Duero"),
    ("Priorat DOQ", "https://www.doqpriorat.cat/en/cellers/", "Spain", "Priorat"),
    ("Rias Baixas", "https://www.riasbaixaswines.com/en/wineries/", "Spain", "Rias Baixas"),
    ("Wines of Portugal", "https://www.winesofportugal.info/pagina/wineries", "Portugal", None),
    ("Wines of Argentina", "https://www.winesofargentina.org/bodegas/", "Argentina", None),
    ("Wines of Chile", "https://www.winesofchile.org/winery-directory/", "Chile", None),
    ("German Wines Official", "https://www.germanwines.de/en/wine-regions/wine-producers/", "Germany", None),
    ("Swiss Wine", "https://www.swisswine.ch/en/wineries", "Switzerland", None),
    ("Austrian Wine (AWMB)", "https://www.austrianwine.com/our-wine/wine-growers/", "Austria", None),
    ("Greek Wines", "https://www.greekwinemakers.com/wineries/", "Greece", None),
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)

    for name, url, country, region in REGISTRIES:
        print(f"\n  --- {name} ---")
        found, new = scrape_page(browser, url, country, region, name)
        if found == -1:
            print(f"    BLOCKED")
            found = 0
        conn.commit()
        report(name, found, new)

        if session_new > 0 and session_new % 200 < (new or 1):
            total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
            print(f"    [PROGRESS] {total:,} total, +{session_new} this session")

    # ═══════════════════════════════════════════════════════════════════════
    # BATCH 2 — Auction houses
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 60)
    print("BATCH 2 — Auction houses")
    print("=" * 60)

    AUCTIONS = [
        ("Zachys", "https://www.zachys.com/auction-results"),
        ("Acker", "https://www.ackerwines.com/producers"),
        ("Hart Davis Hart", "https://www.hartdavis.com/producers"),
        ("Spectrum Wine", "https://www.spectrumwine.com/producers"),
        ("Baghera Wines", "https://www.bagherawines.com/en/producers"),
        ("iDealwine", "https://www.idealwine.com/en/producers"),
    ]

    for source_name, url in AUCTIONS:
        print(f"\n  --- {source_name} ---")
        found = 0
        new = 0

        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())
            page.goto(url, timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)

            for _ in range(8):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(1)

            names = page.evaluate("""() => {
                const results = new Set();
                document.querySelectorAll('a[href]').forEach(a => {
                    const href = a.getAttribute('href') || '';
                    const text = a.textContent.trim();
                    if (/\\/(producer|winery|brand|estate|chateau|domaine|lot)\\/[a-z]/i.test(href)) {
                        if (text.length > 2 && text.length < 80) results.add(text);
                    }
                });
                // Try headings and list items
                document.querySelectorAll('h3, h4, li a, [class*="producer"], [class*="estate"]').forEach(el => {
                    const text = el.textContent.trim().split('\\n')[0].trim();
                    if (text.length > 3 && text.length < 60) results.add(text);
                });
                return Array.from(results);
            }""")

            for name in names:
                if is_valid(name):
                    # Infer country from name
                    country = None
                    if re.match(r"^(Ch[aâ]teau|Domaine|Maison|Clos)\s", name):
                        country = "France"
                    elif re.match(r"^(Tenuta|Cantina|Fattoria|Podere|Castello)\s", name):
                        country = "Italy"
                    elif re.match(r"^(Bodegas?|Finca)\s", name):
                        country = "Spain"
                    elif re.match(r"^(Weingut|Schloss)\s", name):
                        country = "Germany"
                    elif re.match(r"^Quinta\s", name):
                        country = "Portugal"
                    if country:
                        was_new = insert_producer(name, country)
                        found += 1
                        if was_new:
                            new += 1

            page.close()
        except Exception as e:
            print(f"    Error: {type(e).__name__}")
            try:
                page.close()
            except:
                pass

        conn.commit()
        report(f"Auction-{source_name}", found, new)

    # ═══════════════════════════════════════════════════════════════════════
    # BATCH 3 — Fine wine retailers
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 60)
    print("BATCH 3 — Fine wine retailers")
    print("=" * 60)

    RETAILERS = [
        ("Chambers St Wines", "https://www.chambersstwines.com/Products", None),
        ("Flatiron Wines", "https://flatironwines.com/collections/all", None),
        ("Benchmark Wine", "https://www.benchmarkwine.com/producers", None),
        ("Wine Exchange", "https://www.winex.com/producers", None),
        ("Sherry-Lehmann", "https://www.sherry-lehmann.com/collections/wine", None),
    ]

    for source_name, url, _ in RETAILERS:
        print(f"\n  --- {source_name} ---")
        found = 0
        new = 0

        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())
            page.goto(url, timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)

            for _ in range(5):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(0.8)

            names = page.evaluate("""() => {
                const results = new Set();
                document.querySelectorAll('a[href]').forEach(a => {
                    const href = a.getAttribute('href') || '';
                    const text = a.textContent.trim();
                    if (/\\/(producer|winery|brand|vendor|collection)\\/[a-z]/i.test(href)) {
                        if (text.length > 2 && text.length < 80) results.add(text);
                    }
                });
                return Array.from(results);
            }""")

            for name in names:
                if is_valid(name):
                    country = None
                    if re.match(r"^(Ch[aâ]teau|Domaine|Maison|Clos)\s", name):
                        country = "France"
                    elif re.match(r"^(Tenuta|Cantina|Fattoria|Podere|Castello)\s", name):
                        country = "Italy"
                    elif re.match(r"^(Bodegas?|Finca)\s", name):
                        country = "Spain"
                    elif re.match(r"^(Weingut|Schloss)\s", name):
                        country = "Germany"
                    elif re.match(r"^Quinta\s", name):
                        country = "Portugal"
                    if country:
                        was_new = insert_producer(name, country)
                        found += 1
                        if was_new:
                            new += 1

            page.close()
        except Exception as e:
            print(f"    Error: {type(e).__name__}")
            try:
                page.close()
            except:
                pass

        conn.commit()
        report(f"Retail-{source_name}", found, new)

    # ═══════════════════════════════════════════════════════════════════════
    # BATCH 5 — US state winery associations
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 60)
    print("BATCH 5 — US state winery associations")
    print("=" * 60)

    US_ASSOC = [
        ("Oregon Wine", "https://industry.oregonwine.org/resources/winery-directory/", "Oregon"),
        ("Washington Wine", "https://www.washingtonwine.org/wineries/", "Washington"),
        ("New York Wine", "https://newyorkwines.org/wineries/", "New York"),
        ("Virginia Wine", "https://www.virginiawine.org/wineries", "Virginia"),
        ("Texas Wine", "https://www.gotexanwine.org/wineries/", "Texas"),
        ("Michigan Wine", "https://michiganwines.com/wineries/", "Michigan"),
        ("Colorado Wine", "https://coloradowine.com/wineries/", "Colorado"),
    ]

    for source_name, url, state in US_ASSOC:
        print(f"\n  --- {source_name} ---")
        found, new = scrape_page(browser, url, "USA", state, source_name)
        if found == -1:
            print(f"    BLOCKED")
            found = 0
        conn.commit()
        report(source_name, found, new)

    browser.close()

# ═══════════════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ═══════════════════════════════════════════════════════════════════════════
conn.commit()
total_after = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]

print(f"\n{'='*60}")
print(f"  PRODUCER EXPANSION BATCH 2 — FINAL SUMMARY")
print(f"{'='*60}")
print(f"  Producers before: {before_count:,}")
print(f"  Producers after:  {total_after:,}")
print(f"  New added:        {total_after - before_count:,}")
print()

print("  Per source:")
for source, s in sorted(source_stats.items(), key=lambda x: -x[1]["new"]):
    if s["new"] > 0 or s["found"] > 0:
        print(f"    {source:35s}  found={s['found']:5d}  new={s['new']:5d}")

print("\n  Country breakdown (top 15):")
c = conn.cursor()
c.execute("SELECT COALESCE(producer_country,'(unknown)'), COUNT(*) FROM producers GROUP BY producer_country ORDER BY COUNT(*) DESC LIMIT 15")
for r in c.fetchall():
    print(f"    {r[1]:6d}  {r[0]}")

c.execute("SELECT COUNT(*) FROM producers WHERE producer_id IN (SELECT DISTINCT producer_id FROM distributions)")
with_dist = c.fetchone()[0]
print(f"\n  With distribution data: {with_dist:,}")
print(f"  Identity only:          {total_after - with_dist:,}")

conn.close()
