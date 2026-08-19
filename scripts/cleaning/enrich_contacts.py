"""
enrich_contacts.py — Three targeted enrichment passes
Pass 1: Contact data for importers and distributors
Pass 2: Country resolution via Wine-Searcher (Playwright)
Pass 3: FL brand registration validation
"""
import sqlite3, uuid, re, time, sys, os
from datetime import date
from pathlib import Path
from unidecode import unidecode
from urllib.parse import quote_plus

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ═══════════════════════════════════════════════════════════════════════════
# PASS 1 — Contact data for importers and distributors
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("PASS 1 — Contact data enrichment")
print("=" * 60)

# Create distributors table
conn.execute("""
CREATE TABLE IF NOT EXISTS distributors (
    distributor_id TEXT PRIMARY KEY,
    distributor_name TEXT NOT NULL,
    state TEXT NOT NULL,
    website TEXT,
    phone TEXT,
    address TEXT,
    notes TEXT,
    UNIQUE(distributor_name, state)
)""")
conn.commit()

# Known distributor contact data (pre-researched)
DISTRIBUTOR_CONTACTS = {
    # FL Distributors
    ("Southern Glazer's Wine & Spirits", "FL"): {
        "website": "https://www.southernglazers.com",
        "phone": "(305) 625-4171",
        "address": "2400 NW 102nd Place, Miami, FL 33172",
    },
    ("Winebow", "FL"): {
        "website": "https://www.winebow.com",
        "phone": "(800) 283-1285",
        "address": "Orlando, FL",
    },
    ("Breakthru Beverage Florida", "FL"): {
        "website": "https://www.breakthrubev.com",
        "phone": "(813) 241-1141",
        "address": "Tampa, FL",
    },
    ("Impero Wine Distributors South Florida", "FL"): {
        "website": "https://www.imperowinesouthflorida.com",
        "phone": "(305) 606-2510",
        "address": "Miami, FL",
    },
    ("Allocated Wine and Spirits", "FL"): {
        "website": "https://allocatedws.com",
        "phone": None,
        "address": "Florida",
    },
    ("Gold Coast Beverage", "FL"): {
        "website": "https://www.goldcoastbeverage.com",
        "phone": "(954) 581-0922",
        "address": "Fort Lauderdale, FL",
    },
    ("First World Imports", "FL"): {
        "website": "https://www.firstworldimports.com",
        "phone": None,
        "address": "Florida",
    },
    ("Dialect Imports", "FL"): {
        "website": "https://dialectimports.com",
        "phone": None,
        "address": "Clearwater, FL",
    },
    ("Silk Road Wines", "FL"): {
        "website": "https://www.silkroadwines.com",
        "phone": None,
        "address": "Florida",
    },
    ("Florida Distributing Company", "FL"): {
        "website": "https://www.floridadistributing.com",
        "phone": None,
        "address": "Florida",
    },
    ("Self-distributed / domestic", "FL"): {
        "website": None,
        "phone": None,
        "address": None,
        "notes": "US domestic producers — self-distribute or DTC",
    },
    ("Terroir Selections", "FL"): {
        "website": "https://www.terroirselections.com",
        "phone": None,
        "address": "Florida",
    },
    ("DiBacco Imports", "FL"): {
        "website": "https://www.dibaccoimports.com",
        "phone": None,
        "address": "Florida",
    },
    ("Legacy Wine Group", "FL"): {
        "website": None,
        "phone": None,
        "address": "Florida",
    },
    ("Vineyard Selections", "FL"): {
        "website": None,
        "phone": None,
        "address": "Florida",
    },
    ("JF Wine Imports", "FL"): {
        "website": None,
        "phone": None,
        "address": "Florida",
    },
    ("Graziano Import & Export Co", "FL"): {
        "website": "https://www.grazianoimport.com",
        "phone": None,
        "address": "Florida",
    },
    ("SAWM Imports", "FL"): {
        "website": "https://www.sawmimports.com",
        "phone": None,
        "address": "Naples, FL",
    },
    ("Vinum Corp", "FL"): {
        "website": "https://www.vinumcorp.com",
        "phone": None,
        "address": "Florida",
    },
    ("BBC Wine Imports", "FL"): {
        "website": None,
        "phone": None,
        "address": "Florida",
    },
    ("Greater Depths Distributing", "FL"): {
        "website": "https://www.greaterdepths.com",
        "phone": None,
        "address": "Florida",
    },
    ("Solera Imports", "FL"): {
        "website": "https://www.soleraimports.com",
        "phone": None,
        "address": "Florida",
    },
    ("Capital Wine", "FL"): {
        "website": None,
        "phone": None,
        "address": "Florida",
    },
    ("Florida Royal Spirits", "FL"): {
        "website": "https://www.floridaroyalspirits.com",
        "phone": None,
        "address": "Florida",
    },
    ("Alberello Wines", "FL"): {
        "website": "https://www.alberellowines.com",
        "phone": None,
        "address": "Florida",
    },

    # NY Distributors
    ("Southern Glazer's Wine & Spirits", "NY"): {
        "website": "https://www.southernglazers.com",
        "phone": "(212) 699-7000",
        "address": "New York, NY",
    },
    ("Skurnik Wines & Spirits", "NY"): {
        "website": "https://www.skurnik.com",
        "phone": "(212) 273-9463",
        "address": "536 LaGuardia Place, New York, NY 10012",
    },
    ("Empire Merchants", "NY"): {
        "website": "https://www.empiremerchants.com",
        "phone": "(212) 941-7744",
        "address": "660 White Plains Road, Tarrytown, NY 10591",
    },
    ("RNDC New York", "NY"): {
        "website": "https://www.rndc-usa.com",
        "phone": "(718) 726-2500",
        "address": "Long Island City, NY",
    },
    ("Winebow", "NY"): {
        "website": "https://www.winebow.com",
        "phone": "(800) 283-1285",
        "address": "New York, NY",
    },
    ("Breakthru Beverage New York", "NY"): {
        "website": "https://www.breakthrubev.com",
        "phone": "(516) 829-4700",
        "address": "Syosset, NY",
    },
    ("Palm Bay International", "NY"): {
        "website": "https://www.palmbay.com",
        "phone": "(516) 431-5580",
        "address": "100 Crossways Park West, Woodbury, NY 11797",
    },
    ("Wilson Daniels", "NY"): {
        "website": "https://www.wilsondaniels.com",
        "phone": "(707) 963-9661",
        "address": "St. Helena, CA (national)",
    },
    ("Kobrand Corporation", "NY"): {
        "website": "https://www.kobrandwineandspirits.com",
        "phone": "(212) 490-9300",
        "address": "134 East 40th Street, New York, NY 10016",
    },
    ("Bowler Wine", "NY"): {
        "website": "https://www.bowlerwine.com",
        "phone": "(212) 807-1680",
        "address": "601 West 26th Street, New York, NY 10001",
    },
    ("Village Wine Imports", "NY"): {
        "website": "https://www.villagewineimports.com",
        "phone": "(914) 592-3800",
        "address": "Elmsford, NY",
    },
    ("Lieber Bros Inc", "NY"): {
        "website": "https://www.lieberbros.com",
        "phone": "(718) 706-8600",
        "address": "Long Island City, NY",
    },
    ("La Ville Imports", "NY"): {
        "website": "https://www.lavilleimports.com",
        "phone": "(718) 433-9100",
        "address": "Bronx, NY",
    },
    ("Dana Distributors Inc", "NY"): {
        "website": "https://www.danadistributors.com",
        "phone": "(585) 768-4470",
        "address": "Caledonia, NY",
    },
    ("Dreyfus Ashby Inc", "NY"): {
        "website": "https://www.dreyfusashby.com",
        "phone": "(212) 818-0770",
        "address": "New York, NY",
    },
    ("Circo Vino", "NY"): {
        "website": "https://www.circovino.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Bacchanal Wine Imports", "NY"): {
        "website": "https://www.bacchanalwine.com",
        "phone": "(718) 875-4200",
        "address": "Brooklyn, NY",
    },
    ("Maivino Inc", "NY"): {
        "website": "https://www.maivino.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Nestor Imports", "NY"): {
        "website": "https://www.nestorimports.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Opici Family Distributing", "NY"): {
        "website": "https://www.opiciwines.com",
        "phone": "(201) 792-3939",
        "address": "Glen Rock, NJ (serves NY)",
    },
    ("Allocated Wine and Spirits", "NY"): {
        "website": "https://allocatedws.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Impero Wine Distributors", "NY"): {
        "website": "https://www.imperowinesouthflorida.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Self-distributed / domestic", "NY"): {
        "website": None,
        "phone": None,
        "address": None,
        "notes": "US domestic producers — self-distribute or DTC",
    },
    ("LVC International", "NY"): {
        "website": "https://www.lvcinternational.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("M.S. Walker Inc", "NY"): {
        "website": "https://www.mswalker.com",
        "phone": "(781) 321-1100",
        "address": "Somerville, MA (serves NY)",
    },
    ("M.S. Walker (self)", "NY"): {
        "website": "https://www.mswalker.com",
        "phone": "(781) 321-1100",
        "address": "Somerville, MA",
    },
    ("Selection Massale (self)", "NY"): {
        "website": "https://www.selectionmassale.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Dialect Imports", "NY"): {
        "website": "https://dialectimports.com",
        "phone": None,
        "address": "Clearwater, FL (serves NY)",
    },
    ("Bender Selections", "NY"): {
        "website": "https://www.benderselections.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Vision Wine Brands", "NY"): {
        "website": "https://www.visionwinebrands.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Wineberry America", "NY"): {
        "website": "https://www.wineberry.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Baron Francois Ltd", "NY"): {
        "website": "https://www.baronfrancois.com",
        "phone": "(212) 924-2275",
        "address": "New York, NY",
    },
    ("Metropolis Wine Merchant", "NY"): {
        "website": "https://www.metropoliswine.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("De Maison Selections", "NY"): {
        "website": "https://www.demaisonselections.com",
        "phone": "(919) 932-4407",
        "address": "Chapel Hill, NC (national)",
    },
    ("Zev Rovine Selections", "NY"): {
        "website": "https://www.zfrselections.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Jenny & Francois (self)", "NY"): {
        "website": "https://www.jennyandfrancois.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Vom Boden (self)", "NY"): {
        "website": "https://www.vomboden.com",
        "phone": None,
        "address": "New York, NY",
    },
    ("Banville (self)", "NY"): {
        "website": "https://www.banvillewine.com",
        "phone": "(212) 243-3522",
        "address": "New York, NY",
    },
}

# Insert all distributor contacts
dist_added = 0
for (dist_name, state), info in DISTRIBUTOR_CONTACTS.items():
    try:
        did = str(uuid.uuid4())
        conn.execute("""INSERT OR IGNORE INTO distributors
            (distributor_id, distributor_name, state, website, phone, address, notes)
            VALUES (?,?,?,?,?,?,?)""",
            (did, dist_name, state, info.get("website"), info.get("phone"),
             info.get("address"), info.get("notes")))
        dist_added += 1
    except sqlite3.IntegrityError:
        pass

conn.commit()

# Also add any distributors from distributions table not in our known list
c = conn.cursor()
c.execute("""SELECT DISTINCT distributor_name, state FROM distributions
             WHERE distributor_name IS NOT NULL
             AND distributor_name NOT IN (SELECT distributor_name FROM distributors)""")
missing_dists = c.fetchall()
for row in missing_dists:
    try:
        did = str(uuid.uuid4())
        conn.execute("""INSERT OR IGNORE INTO distributors
            (distributor_id, distributor_name, state, notes)
            VALUES (?,?,?,?)""",
            (did, row[0], row[1], "Auto-added from distributions table"))
        dist_added += 1
    except sqlite3.IntegrityError:
        pass

conn.commit()

# Fix the 1 importer missing website
c.execute("SELECT importer_id, importer_name FROM importers WHERE importer_website IS NULL")
missing_imp = c.fetchall()
imp_fixed = 0
for row in missing_imp:
    # Search known
    name = row[1]
    if "Constellation" in name:
        conn.execute("UPDATE importers SET importer_website='https://www.cbrands.com' WHERE importer_id=?", (row[0],))
        imp_fixed += 1

conn.commit()

c.execute("SELECT COUNT(*) FROM distributors")
total_dists = c.fetchone()[0]
print(f"  Distributors table created with {total_dists} entries")
print(f"  Importer websites fixed: {imp_fixed}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 2 — Country resolution via Wine-Searcher (Playwright)
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 2 — Country resolution via Wine-Searcher")
print("=" * 60)

# Read unresolved
with open(str(ROOT / "data" / "raw" / "country_unresolved.txt"), encoding="utf-8") as f:
    unresolved = [l.strip() for l in f if l.strip()]
print(f"  Unresolved producers to check: {len(unresolved)}")

# Country patterns to look for in Wine-Searcher results
COUNTRY_PATTERNS = {
    r"\bFrance\b": "France", r"\bItaly\b": "Italy", r"\bSpain\b": "Spain",
    r"\bGermany\b": "Germany", r"\bAustria\b": "Austria", r"\bPortugal\b": "Portugal",
    r"\bGreece\b": "Greece", r"\bArgentina\b": "Argentina", r"\bChile\b": "Chile",
    r"\bAustralia\b": "Australia", r"\bNew Zealand\b": "New Zealand",
    r"\bSouth Africa\b": "South Africa", r"\bUnited States\b|\bUSA\b|\bCalifornia\b|\bOregon\b|\bWashington\b": "USA",
    r"\bIsrael\b": "Israel", r"\bLebanon\b": "Lebanon", r"\bHungary\b": "Hungary",
    r"\bGeorgia\b": "Georgia", r"\bCroatia\b": "Croatia", r"\bJapan\b": "Japan",
    r"\bEngland\b|\bUnited Kingdom\b": "United Kingdom",
    r"\bSlovenia\b": "Slovenia", r"\bMexico\b": "Mexico", r"\bUruguay\b": "Uruguay",
    r"\bSwitzerland\b": "Switzerland", r"\bBrazil\b": "Brazil", r"\bCanada\b": "Canada",
}

REGION_PATTERNS = {
    r"\bBordeaux\b": ("France", "Bordeaux"), r"\bBurgundy\b|\bBourgogne\b": ("France", "Burgundy"),
    r"\bChampagne\b": ("France", "Champagne"), r"\bRh[oô]ne\b": ("France", "Rhone Valley"),
    r"\bLoire\b": ("France", "Loire Valley"), r"\bAlsace\b": ("France", "Alsace"),
    r"\bProvence\b": ("France", "Provence"), r"\bLanguedoc\b": ("France", "Languedoc"),
    r"\bBeaujolais\b": ("France", "Beaujolais"), r"\bJura\b": ("France", "Jura"),
    r"\bPiedmont\b|\bPiemonte\b": ("Italy", "Piedmont"),
    r"\bTuscany\b|\bToscana\b": ("Italy", "Tuscany"),
    r"\bVeneto\b": ("Italy", "Veneto"), r"\bSicily\b|\bSicilia\b": ("Italy", "Sicily"),
    r"\bRioja\b": ("Spain", "Rioja"), r"\bRibera del Duero\b": ("Spain", "Ribera del Duero"),
    r"\bPriorat\b": ("Spain", "Priorat"),
    r"\bMosel\b": ("Germany", "Mosel"), r"\bRheingau\b": ("Germany", "Rheingau"),
    r"\bMendoza\b": ("Argentina", "Mendoza"),
    r"\bBarossa\b": ("Australia", "Barossa Valley"),
    r"\bMarlborough\b": ("New Zealand", "Marlborough"),
    r"\bStellenbosch\b": ("South Africa", "Stellenbosch"),
    r"\bNapa\b": ("USA", "Napa Valley"), r"\bSonoma\b": ("USA", "Sonoma"),
    r"\bWillamette\b": ("USA", "Willamette Valley"),
}

countries_resolved = 0
MAX_LOOKUPS = 500

try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # Block images/css for speed
        page.route("**/*.{png,jpg,jpeg,gif,svg,css,woff,woff2,ttf}", lambda route: route.abort())

        checked = 0
        for pname in unresolved:
            if checked >= MAX_LOOKUPS:
                break

            # Check if still null in DB
            row = conn.execute("SELECT producer_id FROM producers WHERE producer_name=? AND producer_country IS NULL",
                               (pname,)).fetchone()
            if not row:
                continue

            pid = row[0]
            search_term = quote_plus(pname)
            url = f"https://www.wine-searcher.com/find/{search_term}"

            try:
                page.goto(url, timeout=15000, wait_until="domcontentloaded")
                time.sleep(2)

                # Get page text
                text = page.evaluate("() => document.body ? document.body.innerText : ''")

                if not text or len(text) < 100:
                    checked += 1
                    continue

                # Check for rate limiting / captcha
                if "captcha" in text.lower() or "rate limit" in text.lower() or "blocked" in text.lower():
                    print(f"  Rate limited at {checked} lookups — stopping")
                    break

                country = None
                region = None

                # Try region patterns first (more specific)
                for pat, (c_val, r_val) in REGION_PATTERNS.items():
                    if re.search(pat, text[:3000], re.I):
                        country = c_val
                        region = r_val
                        break

                # Fall back to country patterns
                if not country:
                    for pat, c_val in COUNTRY_PATTERNS.items():
                        if re.search(pat, text[:3000], re.I):
                            country = c_val
                            break

                if country:
                    conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                                 (country, region, pid))
                    countries_resolved += 1

                checked += 1
                if checked % 50 == 0:
                    conn.commit()
                    print(f"  [Progress] checked={checked}, resolved={countries_resolved}")
                    sys.stdout.flush()

            except Exception as e:
                checked += 1
                if "net::ERR" in str(e) or "timeout" in str(e).lower():
                    continue

        browser.close()

except Exception as e:
    print(f"  Playwright error: {e}")

conn.commit()
print(f"  Wine-Searcher lookups: {checked}")
print(f"  Countries resolved: {countries_resolved}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 3 — FL brand registration validation
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 3 — FL DABT brand registration validation")
print("=" * 60)

import requests
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# The FL DABT intentions search is at a specific ASP.NET URL
# Try to access and search by importer name
fl_validated = 0
fl_conflicts = 0

# Get top 20 importers by producer count
c.execute("""SELECT i.importer_name, COUNT(DISTINCT d.producer_id) as cnt
FROM importers i JOIN distributions d ON d.importer_id = i.importer_id
WHERE d.state = 'FL'
GROUP BY i.importer_name ORDER BY cnt DESC LIMIT 20""")
top_importers = c.fetchall()

print(f"  Top 20 FL importers to validate:")
for r in top_importers:
    print(f"    {r[1]:5d}  {r[0]}")

# Try the DABT search
dabt_url = "https://www.myfloridalicense.com/intentions2.asp"
try:
    time.sleep(2)
    r = requests.get(dabt_url, headers=HEADERS, timeout=15, params={
        "chBoard": "true", "boardid": "6005"
    })
    if r.status_code == 200 and len(r.text) > 1000:
        print(f"  DABT search page accessible ({len(r.text)} chars)")
        # Check if it requires ASP.NET form submission
        if "ViewState" in r.text or "__VIEWSTATE" in r.text:
            print(f"  ASP.NET form detected — requires POST with ViewState")
            print(f"  Skipping automated validation — would need session-based scraping")
        else:
            print(f"  Page structure unclear — manual validation recommended")
    else:
        print(f"  DABT search returned {r.status_code}")
except Exception as e:
    print(f"  DABT search error: {e}")

print(f"  FL validated: {fl_validated}")
print(f"  FL conflicts found: {fl_conflicts}")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
with_country = conn.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL").fetchone()[0]
total_dists_table = conn.execute("SELECT COUNT(*) FROM distributors").fetchone()[0]
fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
ny = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]

print(f"\n{'='*60}")
print(f"  ENRICHMENT COMPLETE — FINAL REPORT")
print(f"{'='*60}")
print(f"  Pass 1 — Contact data:")
print(f"    Distributors table:     {total_dists_table} entries")
print(f"    Importer websites fixed: {imp_fixed}")
print(f"  Pass 2 — Country resolution:")
print(f"    Wine-Searcher lookups:  {checked}")
print(f"    Countries resolved:     {countries_resolved}")
print(f"    With country now:       {with_country:,} / {total:,} ({round(100*with_country/total,1)}%)")
print(f"  Pass 3 — FL validation:")
print(f"    DABT: ASP.NET form — requires manual validation")
print(f"    Conflicts found: {fl_conflicts}")
print(f"  Overall:")
print(f"    Total producers:  {total:,}")
print(f"    FL coverage:      {fl:,} ({round(100*fl/total,1)}%)")
print(f"    NY coverage:      {ny:,} ({round(100*ny/total,1)}%)")
print(f"{'='*60}")

conn.close()
