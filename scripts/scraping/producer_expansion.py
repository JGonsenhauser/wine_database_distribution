"""
producer_expansion.py — Massive producer-first discovery scrape
Target: 25,000+ producers with country/region identity data.
No distribution records for new producers — identity only.
"""
import sqlite3, uuid, re, time, sys, json
from datetime import date
from unidecode import unidecode
from urllib.parse import quote_plus
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ── Schema update ────────────────────────────────────────────────────────
existing_cols = [r[1] for r in conn.execute("PRAGMA table_info(producers)").fetchall()]
new_cols = {"appellation": "TEXT", "producer_website": "TEXT", "producer_type": "TEXT",
            "search_aliases": "TEXT", "winery_notes": "TEXT"}
for col, typ in new_cols.items():
    if col not in existing_cols:
        conn.execute(f"ALTER TABLE producers ADD COLUMN {col} {typ}")
        print(f"Added column: producers.{col}")
conn.commit()

# ── Helpers ──────────────────────────────────────────────────────────────
NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login",
         "search", "shop", "cart", "menu", "all", "filter", "red", "white",
         "rosé", "rose", "sparkling", "spirits", "beer", "view all",
         "learn more", "read more", "subscribe", "newsletter", "privacy",
         "terms", "cookie", "blog", "news", "events", "press", "careers",
         "share", "explore", "discover", "brands", "producers", "winery",
         "selections", "imports", "next", "previous", "back", "close",
         "sign in", "log in", "create account", "forgot password",
         "sort by", "price", "rating", "vintage", "grape", "region",
         "country", "type", "organic", "natural", "biodynamic"}

def norm(name):
    return unidecode(name).lower().strip()

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 80:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Copyright|Photo|Image|Source|Read|Click|See|View|More|Sign|Log|Menu|Nav|Sort|Filter|Show)", name, re.I):
        return False
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", name):
        return False
    # Wine names: grape + vintage
    if re.search(r"\b(Malbec|Cabernet|Pinot|Chardonnay|Merlot|Syrah|Sauvignon|Riesling|Tempranillo)\b.*\b(19|20)\d{2}\b", name, re.I):
        return False
    # Standalone vintage year
    if re.match(r"^(19|20)\d{2}$", name):
        return False
    # Price
    if re.search(r"\$\d+|\d+\.\d{2}$", name):
        return False
    return True

def producer_exists(name):
    n = norm(name)
    return conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()

def insert_producer(name, country, region=None, website=None, appellation=None, ptype=None):
    if not is_valid(name) or not country:
        return False
    n = norm(name)
    existing = conn.execute("SELECT producer_id, producer_country, producer_region, producer_website FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if existing:
        # Update missing fields only
        pid = existing[0]
        if not existing[1] and country:
            conn.execute("UPDATE producers SET producer_country=? WHERE producer_id=?", (country, pid))
        if not existing[2] and region:
            conn.execute("UPDATE producers SET producer_region=? WHERE producer_id=?", (region, pid))
        if not existing[3] and website:
            conn.execute("UPDATE producers SET producer_website=? WHERE producer_id=?", (website, pid))
        return False  # Not new
    pid = str(uuid.uuid4())
    conn.execute("""INSERT INTO producers
        (producer_id, producer_name, producer_country, producer_region,
         producer_website, appellation, producer_type)
        VALUES (?,?,?,?,?,?,?)""",
        (pid, name.strip(), country, region, website, appellation, ptype))
    return True  # New

# ── Counters ─────────────────────────────────────────────────────────────
before_count = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
source_stats = {}
total_new = 0

def report(source_name, found, new):
    global total_new
    total_new += new
    source_stats[source_name] = {"found": found, "new": new}
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    print(f"\n  [{source_name}] Found: {found}, New: {new}, Total DB: {total:,}")
    sys.stdout.flush()

def progress_check():
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    print(f"  [PROGRESS] Total producers: {total:,}, New this session: {total - before_count:,}")
    sys.stdout.flush()

# ═══════════════════════════════════════════════════════════════════════════
# SOURCE 1 — Wine-Searcher producer pages by country
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("SOURCE 1 — Wine-Searcher producers by country")
print("=" * 60)

from playwright.sync_api import sync_playwright

WS_COUNTRIES = [
    ("france", "France"), ("italy", "Italy"), ("spain", "Spain"),
    ("usa", "USA"), ("germany", "Germany"), ("austria", "Austria"),
    ("portugal", "Portugal"), ("australia", "Australia"),
    ("new-zealand", "New Zealand"), ("argentina", "Argentina"),
    ("chile", "Chile"), ("south-africa", "South Africa"),
    ("greece", "Greece"), ("israel", "Israel"), ("hungary", "Hungary"),
    ("slovenia", "Slovenia"), ("croatia", "Croatia"), ("georgia", "Georgia"),
    ("lebanon", "Lebanon"), ("switzerland", "Switzerland"),
    ("england", "England"), ("japan", "Japan"),
]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for slug, country in WS_COUNTRIES:
            print(f"\n  --- {country} ---")
            found = 0
            new = 0
            page_num = 1
            base_url = f"https://www.wine-searcher.com/biz/producers/{slug}"

            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())

            while page_num <= 50:  # Max 50 pages per country
                url = f"{base_url}?p={page_num}" if page_num > 1 else base_url
                try:
                    page.goto(url, timeout=20000, wait_until="domcontentloaded")
                    time.sleep(3)

                    # Check for captcha/block
                    text = page.evaluate("() => document.body ? document.body.innerText : ''")
                    if not text or len(text) < 200:
                        break
                    if "captcha" in text.lower() or "rate limit" in text.lower() or "blocked" in text.lower():
                        print(f"    Rate limited at page {page_num}")
                        break

                    # Extract producer entries
                    producers = page.evaluate("""() => {
                        const results = [];
                        // Wine-Searcher lists producers as links in the main content
                        const links = document.querySelectorAll('a[href*="/producer/"]');
                        const seen = new Set();
                        links.forEach(a => {
                            const name = a.textContent.trim();
                            if (name.length > 2 && name.length < 80 && !seen.has(name.toLowerCase())) {
                                seen.add(name.toLowerCase());
                                const href = a.getAttribute('href') || '';
                                results.push({name: name, href: href});
                            }
                        });
                        // Also try table rows / list items
                        if (results.length < 5) {
                            document.querySelectorAll('td a, li a, .producer-name, [class*="producer"]').forEach(el => {
                                const name = el.textContent.trim();
                                if (name.length > 2 && name.length < 80 && !seen.has(name.toLowerCase())) {
                                    seen.add(name.toLowerCase());
                                    results.push({name: name, href: ''});
                                }
                            });
                        }
                        return results;
                    }""")

                    if not producers:
                        break

                    page_found = 0
                    for prod in producers:
                        name = prod["name"]
                        if is_valid(name):
                            was_new = insert_producer(name, country)
                            found += 1
                            page_found += 1
                            if was_new:
                                new += 1

                    if page_found == 0:
                        break  # No more producers on this page

                    if new > 0 and (found % 500 < len(producers)):
                        conn.commit()
                        progress_check()

                    page_num += 1
                    time.sleep(2)

                except Exception as e:
                    print(f"    Page {page_num} error: {type(e).__name__}")
                    break

            page.close()
            conn.commit()
            report(f"WS-{country}", found, new)

        # SOURCE 2 — US states
        print("\n" + "=" * 60)
        print("SOURCE 2 — Wine-Searcher US states")
        print("=" * 60)

        US_STATES = [
            ("california", "California"), ("oregon", "Oregon"),
            ("washington", "Washington"), ("new-york", "New York"),
            ("texas", "Texas"), ("virginia", "Virginia"),
        ]

        for state_slug, state_name in US_STATES:
            print(f"\n  --- USA/{state_name} ---")
            found = 0
            new = 0

            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())

            url = f"https://www.wine-searcher.com/biz/producers/usa/{state_slug}"
            try:
                page.goto(url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)

                text = page.evaluate("() => document.body ? document.body.innerText : ''")
                if text and len(text) > 200 and "captcha" not in text.lower():
                    producers = page.evaluate("""() => {
                        const results = [];
                        const seen = new Set();
                        document.querySelectorAll('a[href*="/producer/"]').forEach(a => {
                            const name = a.textContent.trim();
                            if (name.length > 2 && name.length < 80 && !seen.has(name.toLowerCase())) {
                                seen.add(name.toLowerCase());
                                results.push(name);
                            }
                        });
                        return results;
                    }""")
                    for name in producers:
                        if is_valid(name):
                            was_new = insert_producer(name, "USA", state_name)
                            found += 1
                            if was_new:
                                new += 1
            except Exception as e:
                print(f"    Error: {type(e).__name__}")

            page.close()
            conn.commit()
            report(f"WS-USA/{state_name}", found, new)

        browser.close()

except Exception as e:
    print(f"Playwright error: {e}")

# ═══════════════════════════════════════════════════════════════════════════
# SOURCE 4 — Auction house producer lists
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SOURCE 4 — Auction house producer lists")
print("=" * 60)

AUCTION_SOURCES = [
    ("Zachys", "https://www.zachys.com/wine/producers"),
    ("WineBid", "https://www.winebid.com/BuyWine/Producers"),
    ("Acker", "https://www.ackerwines.com/producers"),
]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for source_name, url in AUCTION_SOURCES:
            print(f"\n  --- {source_name} ---")
            found = 0
            new = 0

            try:
                page = browser.new_page()
                page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())
                page.goto(url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)

                for _ in range(10):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1)

                producers = page.evaluate("""() => {
                    const results = [];
                    const seen = new Set();
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.getAttribute('href') || '';
                        const text = a.textContent.trim();
                        if (/\/(producer|winery|brand|maker)\//i.test(href) &&
                            text.length > 2 && text.length < 80 && !seen.has(text.toLowerCase())) {
                            seen.add(text.toLowerCase());
                            results.push(text);
                        }
                    });
                    // Also try list items and headings
                    if (results.length < 10) {
                        document.querySelectorAll('h3, h4, li a, .producer-name').forEach(el => {
                            const text = el.textContent.trim();
                            if (text.length > 3 && text.length < 60 && !seen.has(text.toLowerCase())) {
                                seen.add(text.toLowerCase());
                                results.push(text);
                            }
                        });
                    }
                    return results;
                }""")

                for name in producers:
                    if is_valid(name):
                        # Try to infer country from name patterns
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

            conn.commit()
            report(f"Auction-{source_name}", found, new)

        browser.close()

except Exception as e:
    print(f"Auction source error: {e}")

# ═══════════════════════════════════════════════════════════════════════════
# SOURCE 8 — Official wine registries
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SOURCE 8 — Official wine registries")
print("=" * 60)

REGISTRIES = [
    ("VDP Germany", "https://www.vdp.de/en/wines/producers/", "Germany"),
    ("NZ Wine", "https://www.nzwine.com/en/wineries/", "New Zealand"),
    ("Wine Australia", "https://www.wineaustralia.com/au/wineries-regions/wineries", "Australia"),
    ("Wines of South Africa", "https://www.wosa.co.za/Wines/Wineries/Wineries/", "South Africa"),
]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for reg_name, url, country in REGISTRIES:
            print(f"\n  --- {reg_name} ---")
            found = 0
            new = 0

            try:
                page = browser.new_page()
                page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,css}", lambda r: r.abort())
                page.goto(url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)

                for _ in range(5):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1)

                producers = page.evaluate("""() => {
                    const results = [];
                    const seen = new Set();
                    document.querySelectorAll('a[href], h3, h4, .winery-name, [class*="producer"], [class*="winery"]').forEach(el => {
                        const text = el.textContent.trim().split('\\n')[0].trim();
                        if (text.length > 2 && text.length < 80 && !seen.has(text.toLowerCase())) {
                            seen.add(text.toLowerCase());
                            results.push(text);
                        }
                    });
                    return results;
                }""")

                for name in producers:
                    if is_valid(name):
                        was_new = insert_producer(name, country)
                        found += 1
                        if was_new:
                            new += 1

                page.close()
            except Exception as e:
                print(f"    Error: {type(e).__name__}")

            conn.commit()
            report(f"Registry-{reg_name}", found, new)

        browser.close()

except Exception as e:
    print(f"Registry error: {e}")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ═══════════════════════════════════════════════════════════════════════════
conn.commit()
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
total_after = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"  PRODUCER EXPANSION — FINAL SUMMARY")
print(f"{'='*60}")
print(f"  Producers before: {before_count:,}")
print(f"  Producers after:  {total_after:,}")
print(f"  New added:        {total_after - before_count:,}")
print()

print("  Per source:")
for source, stats in source_stats.items():
    print(f"    {source:30s}  found={stats['found']:5d}  new={stats['new']:5d}")

print("\n  Country breakdown (top 15):")
c.execute("SELECT COALESCE(producer_country,'(unknown)'), COUNT(*) FROM producers GROUP BY producer_country ORDER BY COUNT(*) DESC LIMIT 15")
for r in c.fetchall():
    print(f"    {r[1]:6d}  {r[0]}")

# Tier breakdown
c.execute("""SELECT COUNT(*) FROM producers WHERE producer_id IN
    (SELECT DISTINCT producer_id FROM distributions)""")
with_dist = c.fetchone()[0]
print(f"\n  Producers with distribution data: {with_dist:,}")
print(f"  Producers identity only (no dist): {total_after - with_dist:,}")

conn.close()
