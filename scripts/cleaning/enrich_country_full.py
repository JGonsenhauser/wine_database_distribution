"""
enrich_country_full.py — 5-pass country/region enrichment
Pass 1: Skurnik JS-rendered country pages via Playwright
Pass 2: TTB COLA registry batch lookup
Pass 3: Web search for remaining unknowns (skip — rate limited)
Pass 4: Linguistic name patterns
Pass 5: Importer association inference
"""
import sqlite3, re, sys, time
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

def norm(name):
    return unidecode(name).lower().strip()

def update_country(pid, country, region=None):
    conn.execute(
        "UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=? AND producer_country IS NULL",
        (country, region, pid))

def get_null_count():
    return conn.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NULL").fetchone()[0]

before = get_null_count()
print(f"NULL country before: {before}")
print(f"Total producers: {conn.execute('SELECT COUNT(*) FROM producers').fetchone()[0]}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 1 — Skurnik JS-rendered country pages via Playwright
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 1 — Skurnik country pages (Playwright)")
print("=" * 60)

SKURNIK_COUNTRIES = {
    "france": ("France", None),
    "italy": ("Italy", None),
    "spain": ("Spain", None),
    "germany": ("Germany", None),
    "austria": ("Austria", None),
    "portugal": ("Portugal", None),
    "united-states": ("USA", None),
    "australia": ("Australia", None),
    "new-zealand": ("New Zealand", None),
    "south-africa": ("South Africa", None),
    "greece": ("Greece", None),
    "argentina": ("Argentina", None),
    "chile": ("Chile", None),
    "israel": ("Israel", None),
    "lebanon": ("Lebanon", None),
    "hungary": ("Hungary", None),
    "georgia": ("Georgia", None),
    "croatia": ("Croatia", None),
    "japan": ("Japan", None),
    "england": ("England", None),
    "slovenia": ("Slovenia", None),
    "mexico": ("Mexico", None),
    "uruguay": ("Uruguay", None),
    "switzerland": ("Switzerland", None),
    "brazil": ("Brazil", None),
    "canada": ("Canada", None),
}

pass1_updated = 0
skurnik_map = {}  # normalized_name -> (country, region)

try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        for slug, (country, default_region) in SKURNIK_COUNTRIES.items():
            url = f"https://www.skurnik.com/producers/{slug}"
            print(f"  Fetching {country}...", end=" ", flush=True)

            try:
                page.goto(url, timeout=30000, wait_until="networkidle")
                time.sleep(2)

                # Scroll to load all producers (lazy loading)
                prev_count = 0
                for _ in range(10):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1)
                    # Count producer elements
                    count = page.evaluate("""() => {
                        const links = document.querySelectorAll('a[href*="/producer/"]');
                        return links.length;
                    }""")
                    if count == prev_count:
                        break
                    prev_count = count

                # Extract producer names and slugs
                producers = page.evaluate("""() => {
                    const results = [];
                    const links = document.querySelectorAll('a[href*="/producer/"]');
                    const seen = new Set();
                    links.forEach(a => {
                        const href = a.getAttribute('href');
                        const match = href.match(/\\/producer\\/([a-z0-9\\-]+)\\/?/);
                        if (match && !seen.has(match[1])) {
                            seen.add(match[1]);
                            const name = a.textContent.trim();
                            if (name && name.length > 2 && name.length < 80) {
                                results.push({slug: match[1], name: name});
                            }
                        }
                    });
                    return results;
                }""")

                for prod in producers:
                    skurnik_map[norm(prod["name"])] = (country, default_region)
                    # Also store slug-based name
                    slug_name = prod["slug"].replace("-", " ")
                    skurnik_map[slug_name] = (country, default_region)

                print(f"{len(producers)} producers")

            except Exception as e:
                print(f"error: {e}")

        browser.close()

    # Match against DB
    c = conn.cursor()
    c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL")
    null_rows = c.fetchall()

    for row in null_rows:
        pid, pname = row[0], row[1]
        n = norm(pname)
        if n in skurnik_map:
            country, region = skurnik_map[n]
            update_country(pid, country, region)
            pass1_updated += 1

    conn.commit()
    print(f"\nPass 1 result: {len(skurnik_map)} Skurnik mappings, {pass1_updated} DB records updated")

except Exception as e:
    print(f"Pass 1 error: {e}")
    print("Continuing with remaining passes...")

print(f"NULL after Pass 1: {get_null_count()}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 2 — TTB COLA registry batch lookup
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 2 — TTB COLA registry lookup")
print("=" * 60)

import requests
from urllib.parse import quote_plus

TTB_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
pass2_updated = 0

c = conn.cursor()
c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL ORDER BY producer_name LIMIT 300")
null_rows = c.fetchall()

# TTB COLA country codes
TTB_COUNTRY_MAP = {
    "FR": "France", "IT": "Italy", "ES": "Spain", "DE": "Germany",
    "AT": "Austria", "PT": "Portugal", "GR": "Greece", "AR": "Argentina",
    "CL": "Chile", "AU": "Australia", "NZ": "New Zealand", "ZA": "South Africa",
    "US": "USA", "IL": "Israel", "LB": "Lebanon", "HU": "Hungary",
    "GE": "Georgia", "HR": "Croatia", "JP": "Japan", "GB": "United Kingdom",
    "SI": "Slovenia", "MX": "Mexico", "UY": "Uruguay", "CH": "Switzerland",
    "BR": "Brazil", "CA": "Canada",
    "FRANCE": "France", "ITALY": "Italy", "SPAIN": "Spain", "GERMANY": "Germany",
    "AUSTRIA": "Austria", "PORTUGAL": "Portugal", "GREECE": "Greece",
    "ARGENTINA": "Argentina", "CHILE": "Chile", "AUSTRALIA": "Australia",
    "NEW ZEALAND": "New Zealand", "SOUTH AFRICA": "South Africa",
    "UNITED STATES": "USA", "ISRAEL": "Israel", "LEBANON": "Lebanon",
}

batch_count = 0
for row in null_rows:
    if batch_count >= 100:  # Limit TTB queries
        break
    pid, pname = row[0], row[1]

    # Search TTB COLA
    search_name = pname.split("(")[0].strip()[:50]  # Truncate long names
    url = f"https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do?action=publicSearch&searchCriteria.brandName={quote_plus(search_name)}&searchCriteria.productType=W"

    try:
        time.sleep(2)
        r = requests.get(url, headers=TTB_HEADERS, timeout=15)
        if r.status_code == 200:
            # Look for country in response
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, "html.parser")
            # TTB results have a table with "Origin" column
            for td in soup.find_all("td"):
                text = td.get_text(strip=True).upper()
                if text in TTB_COUNTRY_MAP:
                    country = TTB_COUNTRY_MAP[text]
                    update_country(pid, country)
                    pass2_updated += 1
                    break
        batch_count += 1
    except:
        batch_count += 1

    if batch_count % 20 == 0:
        conn.commit()
        print(f"  TTB checked: {batch_count}, updated: {pass2_updated}")
        sys.stdout.flush()

conn.commit()
print(f"\nPass 2 result: {batch_count} TTB lookups, {pass2_updated} updated")
print(f"NULL after Pass 2: {get_null_count()}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 4 — Linguistic name patterns (expanded)
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 4 — Expanded linguistic patterns")
print("=" * 60)

# French prefixes
FRENCH_PREFIXES = [
    "Clos ", "Château ", "Chateau ", "Domaine ", "Maison ", "Mas ",
    "Cave ", "Caves ", "Vignobles ", "Cru ", "Le Clos", "La Chapelle",
    "Abbaye ", "Prieuré ", "Moulin ", "Côtes ", "Cotes ", "Crémant ",
    "Marc ", "Jean-", "Pierre ", "Henri ", "Louis ", "François ",
    "Francois ", "André ", "Andre ", "Laurent ", "Yves ", "Bernard ",
    "Jacques ", "Philippe ", "Michel ", "Alain ", "René ", "Rene ",
    "Gérard ", "Gerard ", "Thierry ", "Olivier ", "Didier ", "Stéphane ",
    "Stephane ", "Pascal ", "Patrick ", "Christophe ", "Bruno ", "Arnaud ",
    "Frédéric ", "Frederic ", "Sylvain ", "Emmanuel ",
]

# Italian prefixes
ITALIAN_PREFIXES = [
    "Tenuta ", "Fattoria ", "Podere ", "Cantina ", "Azienda ",
    "Castello ", "Villa ", "Cascina ", "Ca' ", "Cà ", "Ca ",
    "Fratelli ", "Marchesi ", "Barone ", "Conte ", "Principi ",
    "Masseria ", "Poggio ", "Rocca ", "Torre ", "Monte ",
    "Campo ", "Corte ", "Palazzo ", "Fonte ", "San ",
    "Santa ", "Colli ", "Pian ", "Poderi ", "Feudo ",
    "Casale ", "Borgo ", "Duca ", "Conti ", "Vigna ",
    "Col ", "Le Vigne ",
]

# Spanish prefixes
SPANISH_PREFIXES = [
    "Bodegas ", "Bodega ", "Viña ", "Vina ", "Viñas ", "Vinas ",
    "Finca ", "Celler ", "Cellers ", "Pagos ", "Dominio ",
    "Marqués ", "Marques ", "Conde ", "Herencia ",
    "Hacienda ", "Señorio ", "Senorio ",
]

# German prefixes
GERMAN_PREFIXES = [
    "Weingut ", "Schloss ", "Kloster ", "Stift ",
    "Staatsweingut ", "Gutsverwaltung ", "Dr. ",
]

# Portuguese prefixes
PORTUGUESE_PREFIXES = [
    "Quinta ", "Herdade ", "Casa ", "Solar ", "Adega ",
    "Caves ",
]

# Argentine prefixes
ARGENTINE_PREFIXES = ["Bodega ", "Finca ", "Alto ", "Altos "]

# Italian suffixes (expanded)
ITALIAN_SUFFIXES_RE = [
    r"elli$", r"etti$", r"otti$", r"ucci$", r"acci$", r"ini$",
    r"oni$", r"ani$", r"ari$", r"ato$", r"ino$", r"ina$",
    r"esco$", r"aldi$", r"olfi$", r"ieri$", r"iero$",
    r"ella$", r"ello$", r"ola$", r"olo$", r"osi$",
    r"ucca$", r"acca$", r"occa$", r"essa$", r"assa$",
    r"illi$", r"olli$", r"ulli$", r"erni$", r"orni$",
    r"otti$", r"azzi$", r"ozzi$", r"uzzi$", r"etti$",
]

# Italian words in name
ITALIAN_WORDS_RE = [
    r"\bVino\b", r"\bVini\b", r"\bFratelli\b", r"\bFigli\b",
    r"\bSocieta\b", r"\bAgricola\b", r"\bVinicola\b",
    r"\bVecchio\b", r"\bNuovo\b", r"\bBosco\b",
    r"\bBianco\b", r"\bRosso\b", r"\bNero\b", r"\bGrande\b",
    r"\bPiccolo\b", r"\bd'Oro\b", r"\bdel\b.*\b(Sole|Mare|Bosco|Monte|Piano)",
    r"\bdi\b.*\b[A-Z]",  # "di [Something]" pattern
]

# French suffix patterns
FRENCH_SUFFIXES_RE = [
    r"eau$", r"eux$", r"oux$", r"ard$", r"aud$",
    r"ier$", r"ière$", r"iere$", r"ais$", r"ois$",
    r"ain$", r"ier$", r"eur$", r"ault$", r"eaux$",
]

pass4_updated = 0

c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL")
null_rows = c.fetchall()

for row in null_rows:
    pid, pname = row[0], row[1]
    country = None
    region = None

    # Check French prefixes
    for prefix in FRENCH_PREFIXES:
        if pname.startswith(prefix):
            country = "France"
            if "Champagne" in pname:
                region = "Champagne"
            break

    # Check Italian prefixes
    if not country:
        for prefix in ITALIAN_PREFIXES:
            if pname.startswith(prefix):
                country = "Italy"
                break

    # Check Spanish prefixes
    if not country:
        for prefix in SPANISH_PREFIXES:
            if pname.startswith(prefix):
                country = "Spain"
                break

    # Check German prefixes
    if not country:
        for prefix in GERMAN_PREFIXES:
            if pname.startswith(prefix):
                country = "Germany"
                break

    # Check Portuguese prefixes
    if not country:
        for prefix in PORTUGUESE_PREFIXES:
            if pname.startswith(prefix):
                country = "Portugal"
                break

    # Italian suffix check (need 2+ signals)
    if not country:
        it_score = 0
        pname_lower = unidecode(pname).lower()
        for pat in ITALIAN_SUFFIXES_RE:
            if re.search(pat, pname_lower):
                it_score += 1
        for pat in ITALIAN_WORDS_RE:
            if re.search(pat, pname, re.I):
                it_score += 2
        if it_score >= 2:
            country = "Italy"

    # French suffix check (need prefix hint too)
    if not country:
        fr_score = 0
        pname_lower = unidecode(pname).lower()
        for pat in FRENCH_SUFFIXES_RE:
            if re.search(pat, pname_lower):
                fr_score += 1
        # French first names as strong signal
        french_first = ["jean", "pierre", "henri", "louis", "marcel", "bernard",
                       "philippe", "michel", "jacques", "yves", "paul", "albert",
                       "rene", "andre", "laurent", "gerard", "francois", "thierry"]
        for fn in french_first:
            if pname_lower.startswith(fn + " ") or pname_lower.startswith(fn + "-"):
                fr_score += 3
                break
        if fr_score >= 3:
            country = "France"

    # Region keywords in name
    if not country:
        region_map = {
            r"\b(Barolo|Barbaresco|Barber[ae]|Nebbiolo|Roero|Gavi|Asti)\b": ("Italy", "Piedmont"),
            r"\b(Chianti|Brunello|Montalcino|Bolgheri|Maremma|Morellino)\b": ("Italy", "Tuscany"),
            r"\b(Amarone|Valpolicella|Soave|Prosecco|Lugana)\b": ("Italy", "Veneto"),
            r"\b(Champagne|Reims|Epernay)\b": ("France", "Champagne"),
            r"\b(Bordeaux|Medoc|Saint.Emilion|Pomerol|Graves|Sauternes)\b": ("France", "Bordeaux"),
            r"\b(Bourgogne|Burgundy|Chablis|Meursault|Gevrey|Nuits|Vosne|Pommard|Volnay|Beaune)\b": ("France", "Burgundy"),
            r"\b(Rioja|Ribera|Priorat|Tempranillo)\b": ("Spain", None),
            r"\b(Mosel|Riesling|Rheingau|Pfalz)\b": ("Germany", None),
            r"\b(Douro|Vinho Verde|Alentejo|Madeira|Porto)\b": ("Portugal", None),
            r"\b(Barossa|McLaren|Clare Valley|Hunter Valley|Yarra)\b": ("Australia", None),
            r"\b(Marlborough|Central Otago|Hawke)\b": ("New Zealand", None),
            r"\b(Stellenbosch|Swartland|Franschhoek)\b": ("South Africa", None),
            r"\b(Mendoza|Malbec)\b": ("Argentina", "Mendoza"),
            r"\b(Napa|Sonoma|Paso Robles|Willamette)\b": ("USA", None),
        }
        for pat, (c_val, r_val) in region_map.items():
            if re.search(pat, pname, re.I):
                country = c_val
                region = r_val
                break

    if country:
        update_country(pid, country, region)
        pass4_updated += 1

conn.commit()
print(f"Pass 4 result: {pass4_updated} updated")
print(f"NULL after Pass 4: {get_null_count()}")

# ═══════════════════════════════════════════════════════════════════════════
# PASS 5 — Importer association inference (expanded)
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PASS 5 — Importer association inference")
print("=" * 60)

# Get per-importer country distribution
c = conn.cursor()
c.execute("""
    SELECT d.importer_id, i.importer_name, p.producer_country, COUNT(*) as cnt
    FROM distributions d
    JOIN importers i ON d.importer_id = i.importer_id
    JOIN producers p ON d.producer_id = p.producer_id
    WHERE p.producer_country IS NOT NULL AND d.importer_id IS NOT NULL
    GROUP BY d.importer_id, p.producer_country
    ORDER BY d.importer_id, cnt DESC
""")

importer_stats = {}
for row in c.fetchall():
    imp_id = row[0]
    if imp_id not in importer_stats:
        importer_stats[imp_id] = {"name": row[1], "countries": []}
    importer_stats[imp_id]["countries"].append((row[2], row[3]))

# Explicit single-country importers
EXPLICIT_SINGLE = {
    "Vias Imports": "Italy",
    "Marc de Grazia Selections": "Italy",
    "Empson USA": "Italy",
    "Michael Corso Selections": "Italy",
    "Dalla Terra Winery Direct": "Italy",
    "Diamond Wine Importers": "Greece",
    "Vom Boden": "Germany",
    "Preiss Imports": "Germany",
    "Cape Classics": "South Africa",
    "Old Bridge Cellars": "Australia",
    "Grapes of Spain": "Spain",
    "Cage Imports": "France",
    "Stacole Fine Wines": "Italy",
    "Vitis Imports": "Italy",
    "Brazos Wine Imports": "Argentina",
    "SAWM Imports": "Chile",
    "Graziano Import & Export Co": "Argentina",
    "Impero Wine Distributors": "Italy",
    "Dialect Imports": "Italy",
    "DiBacco Imports": "Italy",
    "Cynthia Hurley French Wines": "France",
    "French Wine Imports": "France",
    "Alain Junguenet Selection": "France",
}

pass5_updated = 0

# First: explicit single-country importers
for imp_name, country in EXPLICIT_SINGLE.items():
    imp_row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", (f"%{norm(imp_name)}%",)).fetchone()
    if imp_row:
        imp_id = imp_row[0]
        c.execute("""SELECT p.producer_id FROM producers p
                     JOIN distributions d ON p.producer_id = d.producer_id
                     WHERE d.importer_id = ? AND p.producer_country IS NULL""", (imp_id,))
        for row in c.fetchall():
            update_country(row[0], country)
            pass5_updated += 1

# Second: importers where >70% of known producers are from one country
for imp_id, data in importer_stats.items():
    total = sum(cnt for _, cnt in data["countries"])
    if total > 0 and data["countries"]:
        top_country, top_cnt = data["countries"][0]
        pct = top_cnt / total
        if pct >= 0.70:
            c.execute("""SELECT p.producer_id FROM producers p
                         JOIN distributions d ON p.producer_id = d.producer_id
                         WHERE d.importer_id = ? AND p.producer_country IS NULL""", (imp_id,))
            for row in c.fetchall():
                update_country(row[0], top_country)
                pass5_updated += 1

conn.commit()
print(f"Pass 5 result: {pass5_updated} updated")
print(f"NULL after Pass 5: {get_null_count()}")

# ═══════════════════════════════════════════════════════════════════════════
# Write unresolved to file
# ═══════════════════════════════════════════════════════════════════════════
c.execute("SELECT producer_name FROM producers WHERE producer_country IS NULL ORDER BY producer_name")
unresolved = [r[0] for r in c.fetchall()]
with open(str(ROOT / "data" / "raw" / "country_unresolved.txt"), "w", encoding="utf-8") as f:
    for name in unresolved:
        f.write(name + "\n")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
after = get_null_count()
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]

print("\n" + "=" * 60)
print("  COUNTRY ENRICHMENT — FINAL REPORT")
print("=" * 60)
print(f"  NULL before:     {before}")
print(f"  NULL after:      {after}")
print(f"  Records updated: {before - after}")
print(f"  Total producers: {total}")
print(f"  With country:    {total - after} ({round(100*(total-after)/total,1)}%)")
print()
print("  Pass 1 (Skurnik Playwright): {0}".format(pass1_updated))
print(f"  Pass 2 (TTB COLA):           {pass2_updated}")
print(f"  Pass 4 (Name patterns):      {pass4_updated}")
print(f"  Pass 5 (Importer assoc):     {pass5_updated}")
print()
print("  Country distribution:")
c.execute("SELECT COALESCE(producer_country, '(unknown)'), COUNT(*) FROM producers GROUP BY producer_country ORDER BY COUNT(*) DESC")
for r in c.fetchall():
    print(f"    {r[1]:5d}  {r[0]}")

print(f"\n  Unresolved written to data/raw/country_unresolved.txt ({len(unresolved)} names)")

conn.close()
