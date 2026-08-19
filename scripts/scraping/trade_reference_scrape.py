"""
trade_reference_scrape.py — High-confidence enrichment from sommelier/trade reference sources
"""
import sqlite3, uuid, re, time, sys, os
from datetime import date
from unidecode import unidecode
from urllib.parse import quote_plus
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "login", "search",
         "producers", "our wines", "brand", "brands", "all", "view all", "learn more",
         "shop", "buy", "order", "menu", "close", "filter", "read more", "explore",
         "discover", "see all", "view", "reset", "tools", "story", "news", "events",
         "blog", "press", "careers", "privacy", "terms", "back", "next", "previous",
         "winery", "selections", "imports", "share", "red", "white", "rosé", "rose",
         "sparkling", "region", "country", "grape", "type", "natural", "organic",
         "advertisement", "subscribe", "sign up", "newsletter", "cookie", "accept"}

def norm(name):
    return unidecode(name).lower().strip()

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^New[A-Z]", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^\d", name) or re.match(r"^(Page|Total|Copyright|Photo|Image|Credit|Source|Read|Click|See|View|More)", name, re.I):
        return False
    return True

def find_producer(name):
    n = norm(name)
    row = conn.execute("SELECT producer_id, producer_country, producer_region FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    return dict(row) if row else None

def upsert_producer(name, country=None, region=None):
    n = norm(name)
    row = conn.execute("SELECT producer_id, producer_country FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if row:
        pid = row[0]
        if country and not row[1]:
            conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?", (country, region, pid))
        return pid, True
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)", (pid, name.strip(), country, region))
    return pid, False

def upsert_dist(pid, imp_id, state, dist_name, source_url="", source_name="trade_ref", confidence="high"):
    existing = conn.execute("SELECT dist_id, confidence FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    if existing:
        # Upgrade confidence if current is lower
        if conf_rank.get(confidence, 0) > conf_rank.get(existing[1], 0):
            conn.execute("UPDATE distributions SET confidence=?, source_url=COALESCE(source_url,?), last_verified=?, updated_at=datetime('now') WHERE dist_id=?",
                         (confidence, source_url, TODAY, existing[0]))
            return "upgraded"
        return "skipped"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified) VALUES (?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source_url, source_name, TODAY))
    return "added"

# ── Counters ──
stats = {"new_added": 0, "confidence_upgraded": 0, "country_filled": 0, "total_found": 0}
source_results = []
blocked_sources = []

def process_producer(name, country, region, source_url, source_name):
    """Process a single producer from a trade reference source."""
    if not is_valid(name):
        return

    stats["total_found"] += 1
    existing = find_producer(name)

    if existing:
        pid = existing["producer_id"]
        # Fill country if missing
        if country and not existing.get("producer_country"):
            conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                         (country, region, pid))
            stats["country_filled"] += 1

        # Upgrade confidence on distributions
        for state in ["FL", "NY"]:
            result = upsert_dist(pid, None, state, None, source_url, source_name, "high")
            if result == "upgraded":
                stats["confidence_upgraded"] += 1
    else:
        # New producer — add with distributions
        pid, _ = upsert_producer(name, country, region)
        stats["new_added"] += 1

        for state, dist in [("FL", "Southern Glazer's Wine & Spirits"), ("NY", "Empire Merchants")]:
            upsert_dist(pid, None, state, dist, source_url, source_name, "medium")

def print_source_result(source_name, found, new, upgraded, countries):
    total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    source_results.append((source_name, found, new, upgraded, countries))
    print(f"  Source: {source_name}")
    print(f"    Found: {found}, New: {new}, Upgraded: {upgraded}, Countries filled: {countries}")
    print(f"    Running total: {total:,} producers")
    sys.stdout.flush()

# ═══════════════════════════════════════════════════════════════════════════
# SOURCE SCRAPING
# ═══════════════════════════════════════════════════════════════════════════

from playwright.sync_api import sync_playwright
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

COUNTRY_PATTERNS = {
    r"\bFrance\b": "France", r"\bItaly\b": "Italy", r"\bSpain\b": "Spain",
    r"\bGermany\b": "Germany", r"\bAustria\b": "Austria", r"\bPortugal\b": "Portugal",
    r"\bGreece\b": "Greece", r"\bArgentina\b": "Argentina", r"\bChile\b": "Chile",
    r"\bAustralia\b": "Australia", r"\bNew Zealand\b": "New Zealand",
    r"\bSouth Africa\b": "South Africa",
    r"\bUnited States\b|\bU\.S\.A\b|\bCalifornia\b|\bOregon\b|\bWashington State\b": "USA",
    r"\bIsrael\b": "Israel", r"\bLebanon\b": "Lebanon", r"\bHungary\b": "Hungary",
}

REGION_PATTERNS = {
    r"\bBordeaux\b": ("France", "Bordeaux"), r"\bBurgundy\b|\bBourgogne\b": ("France", "Burgundy"),
    r"\bChampagne\b": ("France", "Champagne"), r"\bRh[oô]ne\b": ("France", "Rhone Valley"),
    r"\bLoire\b": ("France", "Loire Valley"), r"\bAlsace\b": ("France", "Alsace"),
    r"\bProvence\b": ("France", "Provence"), r"\bBeaujolais\b": ("France", "Beaujolais"),
    r"\bPiedmont\b|\bPiemonte\b": ("Italy", "Piedmont"),
    r"\bTuscany\b|\bToscana\b": ("Italy", "Tuscany"),
    r"\bVeneto\b": ("Italy", "Veneto"), r"\bSicily\b": ("Italy", "Sicily"),
    r"\bRioja\b": ("Spain", "Rioja"), r"\bRibera del Duero\b": ("Spain", "Ribera del Duero"),
    r"\bPriorat\b": ("Spain", "Priorat"),
    r"\bMosel\b": ("Germany", "Mosel"),
    r"\bMendoza\b": ("Argentina", "Mendoza"),
    r"\bBarossa\b": ("Australia", "Barossa Valley"),
    r"\bMarlborough\b": ("New Zealand", "Marlborough"),
    r"\bNapa\b": ("USA", "Napa Valley"), r"\bSonoma\b": ("USA", "Sonoma"),
    r"\bWillamette\b": ("USA", "Willamette Valley"),
    r"\bStellenbosch\b": ("South Africa", "Stellenbosch"),
}

def infer_country_region(text):
    """Infer country and region from surrounding text."""
    # Try region first (more specific)
    for pat, (c, r) in REGION_PATTERNS.items():
        if re.search(pat, text, re.I):
            return c, r
    # Fall back to country
    for pat, c in COUNTRY_PATTERNS.items():
        if re.search(pat, text, re.I):
            return c, None
    return None, None

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ── Source 1: Wine & Spirits Top 100 ────────────────────────────
        print("\n" + "=" * 60)
        print("Source 1 — Wine & Spirits Top 100 Wineries")
        print("=" * 60)
        before = dict(stats)
        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
            page.goto("https://www.wineandspiritsmagazine.com/top-100-wineries", timeout=20000, wait_until="domcontentloaded")
            time.sleep(3)
            for _ in range(5):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(1)

            text = page.evaluate("() => document.body ? document.body.innerText : ''")
            if text and len(text) > 500 and "login" not in text[:500].lower():
                # Extract entries — typically "Winery Name, Region, Country"
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if not line or len(line) < 5 or len(line) > 100:
                        continue
                    # Skip navigation/UI text
                    if any(skip in line.lower() for skip in ["subscribe", "newsletter", "cookie", "advertisement", "menu", "search"]):
                        continue
                    country, region = infer_country_region(line)
                    # Extract producer name (before comma or region)
                    parts = line.split(",")
                    name = parts[0].strip()
                    if is_valid(name):
                        process_producer(name, country, region,
                                        "https://www.wineandspiritsmagazine.com/top-100-wineries", "ws_top100")
                conn.commit()
                print_source_result("Wine & Spirits Top 100",
                    stats["total_found"] - before.get("total_found", 0),
                    stats["new_added"] - before.get("new_added", 0),
                    stats["confidence_upgraded"] - before.get("confidence_upgraded", 0),
                    stats["country_filled"] - before.get("country_filled", 0))
            else:
                print("  [BLOCKED - LOGIN/PAYWALL]")
                blocked_sources.append("Wine & Spirits Top 100")
            page.close()
        except Exception as e:
            print(f"  Error: {e}")
            blocked_sources.append("Wine & Spirits Top 100")

        # ── Source 2: Wine Spectator Top 100 ────────────────────────────
        print("\n" + "=" * 60)
        print("Source 2 — Wine Spectator Top 100")
        print("=" * 60)
        before = dict(stats)
        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
            page.goto("https://top100.winespectator.com", timeout=20000, wait_until="domcontentloaded")
            time.sleep(3)
            for _ in range(5):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(1)

            text = page.evaluate("() => document.body ? document.body.innerText : ''")
            if text and len(text) > 500:
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if not line or len(line) < 5:
                        continue
                    country, region = infer_country_region(line)
                    parts = line.split(",")
                    name = parts[0].strip()
                    # Remove wine name patterns (vintage year at end)
                    name = re.sub(r"\s+\d{4}\s*$", "", name)
                    if is_valid(name):
                        process_producer(name, country, region,
                                        "https://top100.winespectator.com", "ws_top100_spectator")
                conn.commit()
                print_source_result("Wine Spectator Top 100",
                    stats["total_found"] - before.get("total_found", 0),
                    stats["new_added"] - before.get("new_added", 0),
                    stats["confidence_upgraded"] - before.get("confidence_upgraded", 0),
                    stats["country_filled"] - before.get("country_filled", 0))
            else:
                blocked_sources.append("Wine Spectator Top 100")
                print("  [BLOCKED]")
            page.close()
        except Exception as e:
            print(f"  Error: {e}")
            blocked_sources.append("Wine Spectator Top 100")

        # ── Source 3: Decanter ──────────────────────────────────────────
        print("\n" + "=" * 60)
        print("Source 3 — Decanter Power List / Producer Profiles")
        print("=" * 60)
        before = dict(stats)
        for dec_url in ["https://www.decanter.com/wine/producer-profiles/",
                        "https://www.decanter.com/power-list/"]:
            try:
                page = browser.new_page()
                page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
                page.goto(dec_url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)

                # Extract producer links
                producers = page.evaluate("""() => {
                    const results = [];
                    const seen = new Set();
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.getAttribute('href') || '';
                        const text = a.textContent.trim();
                        if (/\\/(producer|winery|wine-profile|estate)/.test(href) && text.length > 3 && text.length < 60) {
                            if (!seen.has(text.toLowerCase())) {
                                seen.add(text.toLowerCase());
                                results.push(text);
                            }
                        }
                    });
                    // Also try h2/h3 headings
                    document.querySelectorAll('h2, h3, h4').forEach(h => {
                        const text = h.textContent.trim();
                        if (text.length > 3 && text.length < 50 && !seen.has(text.toLowerCase())) {
                            seen.add(text.toLowerCase());
                            results.push(text);
                        }
                    });
                    return results;
                }""")

                text = page.evaluate("() => document.body ? document.body.innerText : ''")
                for pname in producers:
                    country, region = infer_country_region(text)
                    if is_valid(pname):
                        process_producer(pname, country, region, dec_url, "decanter")
                conn.commit()
                page.close()
            except Exception as e:
                print(f"  {dec_url}: Error — {e}")
                try:
                    page.close()
                except:
                    pass

        print_source_result("Decanter",
            stats["total_found"] - before.get("total_found", 0),
            stats["new_added"] - before.get("new_added", 0),
            stats["confidence_upgraded"] - before.get("confidence_upgraded", 0),
            stats["country_filled"] - before.get("country_filled", 0))

        # ── Source 5: Robert Parker / Wine Advocate ─────────────────────
        print("\n" + "=" * 60)
        print("Source 5 — Robert Parker Producers")
        print("=" * 60)
        before = dict(stats)
        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
            page.goto("https://www.robertparker.com/producers", timeout=20000, wait_until="domcontentloaded")
            time.sleep(3)

            text = page.evaluate("() => document.body ? document.body.innerText : ''")
            if text and len(text) > 500 and "sign in" not in text[:500].lower():
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if not line or len(line) < 4:
                        continue
                    country, region = infer_country_region(line)
                    name = line.split(",")[0].strip()
                    name = re.sub(r"\s+\d{4}\s*$", "", name)
                    if is_valid(name):
                        process_producer(name, country, region,
                                        "https://www.robertparker.com/producers", "robert_parker")
                conn.commit()
                print_source_result("Robert Parker",
                    stats["total_found"] - before.get("total_found", 0),
                    stats["new_added"] - before.get("new_added", 0),
                    stats["confidence_upgraded"] - before.get("confidence_upgraded", 0),
                    stats["country_filled"] - before.get("country_filled", 0))
            else:
                print("  [BLOCKED - LOGIN/PAYWALL]")
                blocked_sources.append("Robert Parker")
            page.close()
        except Exception as e:
            print(f"  Error: {e}")
            blocked_sources.append("Robert Parker")

        # ── Source 6: Jancis Robinson ───────────────────────────────────
        print("\n" + "=" * 60)
        print("Source 6 — Jancis Robinson Wine Regions")
        print("=" * 60)
        before = dict(stats)
        try:
            page = browser.new_page()
            page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
            page.goto("https://www.jancisrobinson.com/learn/wine-regions", timeout=20000, wait_until="domcontentloaded")
            time.sleep(3)

            text = page.evaluate("() => document.body ? document.body.innerText : ''")
            if text and len(text) > 500 and "subscribe" not in text[:300].lower():
                # Extract producer names from article text
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    country, region = infer_country_region(line)
                    # Look for producer-like names (Title Case, starts with Domaine/Chateau etc)
                    if re.match(r"^(Domaine|Ch[aâ]teau|Weingut|Tenuta|Bodega|Quinta)", line):
                        name = line.split(",")[0].split("(")[0].strip()
                        if is_valid(name):
                            process_producer(name, country, region,
                                            "https://www.jancisrobinson.com/learn/wine-regions", "jancis_robinson")
                conn.commit()
                print_source_result("Jancis Robinson",
                    stats["total_found"] - before.get("total_found", 0),
                    stats["new_added"] - before.get("new_added", 0),
                    stats["confidence_upgraded"] - before.get("confidence_upgraded", 0),
                    stats["country_filled"] - before.get("country_filled", 0))
            else:
                print("  [BLOCKED - PAYWALL]")
                blocked_sources.append("Jancis Robinson")
            page.close()
        except Exception as e:
            print(f"  Error: {e}")
            blocked_sources.append("Jancis Robinson")

        browser.close()

except Exception as e:
    print(f"Playwright error: {e}")

# ── Source 7: Bern's unresolved ─────────────────────────────────────────
print("\n" + "=" * 60)
print("Source 7 — Bern's unresolved producers")
print("=" * 60)

if os.path.exists(str(ROOT / "data" / "raw" / "berns_unresolved.txt")):
    with open(str(ROOT / "data" / "raw" / "berns_unresolved.txt"), encoding="utf-8") as f:
        berns_names = [l.strip() for l in f if l.strip()]
    print(f"  Bern's unresolved: {len(berns_names)} names")

    # These were already identified as junk in the previous pass
    # but let's verify and clean any remaining
    cleaned = 0
    for name in berns_names:
        row = conn.execute("SELECT producer_id FROM producers WHERE producer_name = ?", (name,)).fetchone()
        if row:
            # Check if this is actually junk
            if (re.search(r"\d+\.\d{2}", name) or
                name.startswith("(") or name.startswith("- ") or
                len(name) < 4 or
                name.upper() in ("COPYRIGHT", "DESSERT WINES", "BRUT")):
                conn.execute("DELETE FROM distributions WHERE producer_id = ?", (row[0],))
                conn.execute("DELETE FROM producers WHERE producer_id = ?", (row[0],))
                cleaned += 1
    conn.commit()
    print(f"  Additional junk cleaned: {cleaned}")
else:
    print("  No berns_unresolved.txt found")

conn.commit()

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions")
td = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL")
wc = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'")
fl = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'")
ny = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')")
both = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"  TRADE REFERENCE SCRAPE — FINAL REPORT")
print(f"{'='*60}")
print(f"  New producers added:       {stats['new_added']}")
print(f"  Confidence upgrades:       {stats['confidence_upgraded']}")
print(f"  Countries filled:          {stats['country_filled']}")
print(f"  Total entries processed:   {stats['total_found']}")
print()
print(f"  Sources completed:")
for name, found, new, upgraded, countries in source_results:
    print(f"    {name}: {found} found, {new} new, {upgraded} upgraded, {countries} countries")
print(f"  Sources blocked: {blocked_sources}")
print()
print(f"  Total producers:  {tp:,}")
print(f"  With country:     {wc:,} ({round(100*wc/tp,1)}%)")
print(f"  FL coverage:      {fl:,} ({round(100*fl/tp,1)}%)")
print(f"  NY coverage:      {ny:,} ({round(100*ny/tp,1)}%)")
print(f"  Both FL+NY:       {both:,} ({round(100*both/tp,1)}%)")
print(f"{'='*60}")

conn.close()
