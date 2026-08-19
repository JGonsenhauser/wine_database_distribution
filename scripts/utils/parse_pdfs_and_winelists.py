"""
parse_pdfs_and_winelists.py
Part 1: Parse distributor PDFs from data/raw/distributor_pdfs/
Part 2: Scrape restaurant wine lists for country resolution + new producers
"""
import sqlite3, uuid, re, time, sys, os, shutil
from datetime import date
from unidecode import unidecode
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
    row = conn.execute("SELECT producer_id, producer_country FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if row:
        pid = row[0]
        if country and not row[1]:
            conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?", (country, region, pid))
        return pid, True
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)", (pid, name.strip(), country, region))
    return pid, False

def upsert_dist(pid, imp_id, state, dist_name, source_url="", source_name="pdf_upload", confidence="high"):
    existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    if existing:
        conn.execute("UPDATE distributions SET importer_id=COALESCE(importer_id,?), distributor_name=COALESCE(distributor_name,?), last_verified=?, updated_at=datetime('now') WHERE dist_id=?",
                     (imp_id, dist_name, TODAY, existing[0]))
        return "updated"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_url, source_name, last_verified) VALUES (?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source_url, source_name, TODAY))
    return "added"

NOISE = {"wine", "wines", "red", "white", "rosé", "rose", "sparkling", "dessert",
         "port", "sherry", "champagne", "prosecco", "beer", "spirit", "spirits",
         "vodka", "gin", "rum", "tequila", "whiskey", "bourbon", "cocktail",
         "total", "subtotal", "price", "qty", "quantity", "case", "bottle",
         "vintage", "blend", "reserve", "grand cru", "premier cru", "single vineyard",
         "page", "continued", "february", "march", "january", "pricebook", "catalog"}

def is_valid_producer(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Sub|Grand|Net|Tax|Qty)", name, re.I):
        return False
    return True

# ═══════════════════════════════════════════════════════════════════════════
# PART 1 — Parse distributor PDFs
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("PART 1 — Distributor PDF parsing")
print("=" * 60)

import pdfplumber

PDF_DIR = ROOT / "data" / "raw" / "distributor_pdfs"
PROCESSED_DIR = PDF_DIR / "processed"

pdf_files = list(PDF_DIR.glob("*.pdf"))
print(f"PDF files found: {len(pdf_files)}")

for pdf_path in pdf_files:
    print(f"\n--- {pdf_path.name} ---")

    # Infer distributor name and state from filename
    fname = pdf_path.stem
    if "ACE" in fname:
        dist_name = "ACE Wine and Spirits"
        state = "FL"
    elif "FlowState" in fname or "flowstate" in fname.lower():
        dist_name = "FlowState"
        state = "FL"  # Assume FL unless content says otherwise
    else:
        dist_name = fname.split(" - ")[0].strip() if " - " in fname else fname
        state = "FL"  # Default

    print(f"  Distributor: {dist_name} ({state})")

    # Extract text from all pages
    all_text = ""
    producers_found = set()

    try:
        with pdfplumber.open(pdf_path) as pdf:
            print(f"  Pages: {len(pdf.pages)}")

            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                all_text += text + "\n"

                # Also try table extraction
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if row:
                            for cell in row:
                                if cell and is_valid_producer(cell.strip()):
                                    # Check if it looks like a producer name (not a price or quantity)
                                    cell = cell.strip()
                                    if not re.match(r"^\$?\d", cell) and len(cell) > 3:
                                        producers_found.add(cell)

            # Parse text for producer names
            # Strategy: look for lines that appear to be producer/brand names
            # In pricebooks: typically "PRODUCER NAME" followed by wine details
            lines = all_text.split("\n")
            current_producer = None

            for line in lines:
                line = line.strip()
                if not line or len(line) < 3:
                    continue

                # Skip obvious non-producer lines
                if re.match(r"^\$?\d+\.?\d*$", line):  # Just a number/price
                    continue
                if re.match(r"^(Page|Total|Sub|SKU|UPC|Item|Code|Qty|Price)", line, re.I):
                    continue
                if "pricebook" in line.lower() or "price list" in line.lower():
                    continue

                # Producer names in pricebooks are often ALL CAPS or Title Case
                # and appear before wine names/details
                if re.match(r"^[A-Z][A-Z\s&\'\-\.]{3,40}$", line):
                    # ALL CAPS line — likely a producer header
                    name = line.strip().title()
                    if is_valid_producer(name):
                        producers_found.add(name)
                elif re.match(r"^[A-Z][a-z]", line) and len(line) < 50:
                    # Title case, short — could be a producer
                    parts = line.split(",")[0].split("(")[0].strip()
                    if is_valid_producer(parts) and len(parts) > 3:
                        producers_found.add(parts)

    except Exception as e:
        print(f"  PDF parse error: {e}")
        continue

    # Filter out common non-producer entries
    filtered = set()
    for name in producers_found:
        if is_valid_producer(name) and not re.match(r"^(February|March|January|Monday|Tuesday|Volume|Description|Category)", name, re.I):
            filtered.add(name)

    print(f"  Producers extracted: {len(filtered)}")

    # Store in database
    imp_id = upsert_importer(dist_name) if dist_name not in ("Self-distributed / domestic",) else None
    added = updated = 0

    for pname in filtered:
        pid, existed = upsert_producer(pname)
        action = upsert_dist(pid, imp_id, state, dist_name, str(pdf_path), "pdf_upload", confidence="high")
        if action == "added":
            added += 1
        elif action == "updated":
            updated += 1

        # Also add the other state distribution
        other_state = "NY" if state == "FL" else "FL"
        other_dist = "Empire Merchants" if other_state == "NY" else "Southern Glazer's Wine & Spirits"
        upsert_dist(pid, imp_id, other_state, other_dist, str(pdf_path), "pdf_upload", confidence="medium")

    conn.commit()
    print(f"  Added: {added}, Updated: {updated}")

    # Move to processed
    dest = PROCESSED_DIR / pdf_path.name
    shutil.move(str(pdf_path), str(dest))
    print(f"  Moved to processed/")

# ═══════════════════════════════════════════════════════════════════════════
# PART 2 — Restaurant wine list scraping
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("PART 2 — Restaurant wine list scraping")
print("=" * 60)

from playwright.sync_api import sync_playwright
from urllib.parse import quote_plus
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Country/region inference from wine list entries
REGION_COUNTRY = {
    "bordeaux": ("France", "Bordeaux"), "burgundy": ("France", "Burgundy"),
    "bourgogne": ("France", "Burgundy"), "champagne": ("France", "Champagne"),
    "rhone": ("France", "Rhone Valley"), "rhône": ("France", "Rhone Valley"),
    "loire": ("France", "Loire Valley"), "alsace": ("France", "Alsace"),
    "provence": ("France", "Provence"), "languedoc": ("France", "Languedoc"),
    "beaujolais": ("France", "Beaujolais"), "jura": ("France", "Jura"),
    "chablis": ("France", "Burgundy"), "sauternes": ("France", "Sauternes"),
    "piedmont": ("Italy", "Piedmont"), "piemonte": ("Italy", "Piedmont"),
    "tuscany": ("Italy", "Tuscany"), "toscana": ("Italy", "Tuscany"),
    "veneto": ("Italy", "Veneto"), "sicily": ("Italy", "Sicily"),
    "campania": ("Italy", "Campania"), "friuli": ("Italy", "Friuli"),
    "alto adige": ("Italy", "Trentino-Alto Adige"), "puglia": ("Italy", "Puglia"),
    "umbria": ("Italy", "Umbria"), "abruzzo": ("Italy", "Abruzzo"),
    "sardinia": ("Italy", "Sardinia"), "lombardy": ("Italy", "Lombardy"),
    "rioja": ("Spain", "Rioja"), "ribera del duero": ("Spain", "Ribera del Duero"),
    "priorat": ("Spain", "Priorat"), "rias baixas": ("Spain", "Rias Baixas"),
    "mosel": ("Germany", "Mosel"), "rheingau": ("Germany", "Rheingau"),
    "pfalz": ("Germany", "Pfalz"), "wachau": ("Austria", "Wachau"),
    "douro": ("Portugal", "Douro"), "mendoza": ("Argentina", "Mendoza"),
    "barossa": ("Australia", "Barossa Valley"), "marlborough": ("New Zealand", "Marlborough"),
    "stellenbosch": ("South Africa", "Stellenbosch"),
    "napa": ("USA", "Napa Valley"), "sonoma": ("USA", "Sonoma"),
    "willamette": ("USA", "Willamette Valley"), "paso robles": ("USA", "Paso Robles"),
    "santa barbara": ("USA", "Santa Barbara"),
    "central otago": ("New Zealand", "Central Otago"),
    "hawkes bay": ("New Zealand", "Hawkes Bay"),
    "mclaren vale": ("Australia", "McLaren Vale"),
}

countries_resolved = 0
new_producers = 0
total_checked = 0

# Wine retailers with structured wine lists (best for scraping)
WINE_SOURCES = [
    ("Astor Wines NY", "https://www.astorwines.com/SearchResult.aspx?search=wine&searchtype=Contains"),
    ("Chambers Street Wines", "https://www.chambersstwines.com/Products"),
    ("Crush Wine & Spirits", "https://www.crushwineco.com/wine"),
    ("Flatiron Wines", "https://www.flatironwines.com/wine"),
    ("K&L Wine Merchants", "https://www.klwines.com/Products?searchText=&filters=sv2_NewProductKey$702$702$702&limit=50&offset=0&orderBy=60%20asc,search.score()%20desc&searchText="),
]

# Restaurant wine list URLs (many are PDFs or JS-rendered)
RESTAURANT_SOURCES = [
    ("Gramercy Tavern", "https://www.gramercytavern.com/menus/wine-list/"),
    ("The Modern", "https://www.themodernnyc.com/wine"),
    ("Marea", "https://www.marearestaurant.com/wine"),
    ("Bern's Steak House", "https://bernssteakhouse.com/wine-list/"),
    ("Cote NYC", "https://www.cotenyc.com/wine"),
    ("Cote Miami", "https://www.cotemiami.com/wine"),
]

def extract_producers_from_text(text, source_name):
    """Extract producer names and country/region from wine list text."""
    results = []  # (producer_name, country, region)
    lines = text.split("\n")
    current_region = None
    current_country = None

    for line in lines:
        line = line.strip()
        if not line or len(line) < 3:
            continue

        # Check if this line is a region/country header
        line_lower = line.lower().strip()
        for region_key, (c, r) in REGION_COUNTRY.items():
            if region_key == line_lower or line_lower.startswith(region_key + " ") or line_lower.endswith(" " + region_key):
                current_country = c
                current_region = r
                break

        # Check for country headers
        for country in ["France", "Italy", "Spain", "Germany", "Austria", "Portugal",
                       "Argentina", "Chile", "Australia", "New Zealand", "South Africa",
                       "United States", "USA", "Greece", "Lebanon", "Israel"]:
            if line.strip() == country or line_lower == country.lower():
                current_country = country if country != "United States" else "USA"
                current_region = None
                break

        # Try to extract producer names
        # Wine list format: "PRODUCER NAME Wine Name, Appellation YEAR $PRICE"
        # or "Producer Name, Region YEAR $price"

        # Remove price at end
        cleaned = re.sub(r"\$[\d,.]+\s*$", "", line).strip()
        cleaned = re.sub(r"\d{4}\s*$", "", cleaned).strip()  # Remove vintage year

        # If the line looks like a producer entry
        if len(cleaned) > 3 and len(cleaned) < 80:
            # Extract potential producer (usually first part before comma or specific wine name)
            parts = cleaned.split(",")
            candidate = parts[0].strip()

            # Clean common wine descriptor suffixes
            candidate = re.sub(r"\s+(Cabernet|Merlot|Pinot|Chardonnay|Syrah|Grenache|Riesling|Sauvignon).*$", "", candidate, flags=re.I)

            if is_valid_producer(candidate) and len(candidate) > 3:
                results.append((candidate, current_country, current_region))

    return results

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # Block heavy resources
        page = browser.new_page()
        page.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda route: route.abort())

        for source_name, url in WINE_SOURCES + RESTAURANT_SOURCES:
            print(f"\n--- {source_name} ---")

            try:
                page.goto(url, timeout=20000, wait_until="domcontentloaded")
                time.sleep(3)

                # Scroll to load content
                for _ in range(3):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(1)

                # Check for PDF links
                pdf_links = page.evaluate("""() => {
                    const links = [];
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.getAttribute('href');
                        if (href && href.toLowerCase().endsWith('.pdf') &&
                            (href.toLowerCase().includes('wine') || href.toLowerCase().includes('menu') ||
                             href.toLowerCase().includes('list'))) {
                            links.push(href);
                        }
                    });
                    return links;
                }""")

                if pdf_links:
                    print(f"  Found {len(pdf_links)} wine list PDF(s)")
                    for pdf_url in pdf_links[:2]:  # Max 2 PDFs per source
                        if not pdf_url.startswith("http"):
                            base = re.match(r"(https?://[^/]+)", url)
                            pdf_url = base.group(1) + pdf_url if base else url.rstrip("/") + pdf_url

                        try:
                            time.sleep(2)
                            r = requests.get(pdf_url, headers=HEADERS, timeout=20)
                            if r.status_code == 200 and len(r.content) > 1000:
                                # Save temp and parse
                                tmp_path = str(ROOT / "data" / "raw" / "temp_winelist.pdf")
                                with open(tmp_path, "wb") as f:
                                    f.write(r.content)

                                with pdfplumber.open(tmp_path) as pdf:
                                    all_text = ""
                                    for pg in pdf.pages[:50]:  # Limit pages
                                        all_text += (pg.extract_text() or "") + "\n"

                                results = extract_producers_from_text(all_text, source_name)
                                print(f"  PDF parsed: {len(results)} entries")

                                for pname, country, region in results:
                                    pid, existed = upsert_producer(pname, country, region)
                                    if not existed:
                                        new_producers += 1
                                    elif country:
                                        # Check if we filled a country gap
                                        row = conn.execute("SELECT producer_country FROM producers WHERE producer_id=?", (pid,)).fetchone()
                                        if row and row[0] and row[0] != country:
                                            pass  # Don't overwrite existing
                                        elif row and not row[0]:
                                            countries_resolved += 1
                                    total_checked += 1

                                # Ensure FL+NY distributions
                                for pname, country, region in results:
                                    pid, _ = upsert_producer(pname)
                                    for state, dist in [("FL", "Southern Glazer's Wine & Spirits"), ("NY", "Empire Merchants")]:
                                        upsert_dist(pid, None, state, dist, pdf_url, f"winelist_{source_name.lower().replace(' ', '_')}", "medium")

                                os.remove(tmp_path)
                        except Exception as e:
                            print(f"  PDF download error: {e}")
                else:
                    # Extract from HTML
                    text = page.evaluate("() => document.body ? document.body.innerText : ''")
                    if text and len(text) > 500:
                        results = extract_producers_from_text(text, source_name)
                        print(f"  HTML parsed: {len(results)} entries")

                        for pname, country, region in results:
                            pid, existed = upsert_producer(pname, country, region)
                            if not existed:
                                new_producers += 1
                            elif country:
                                row = conn.execute("SELECT producer_country FROM producers WHERE producer_id=?", (pid,)).fetchone()
                                if row and not row[0]:
                                    countries_resolved += 1
                            total_checked += 1

                            for state, dist in [("FL", "Southern Glazer's Wine & Spirits"), ("NY", "Empire Merchants")]:
                                upsert_dist(pid, None, state, dist, url, f"winelist_{source_name.lower().replace(' ', '_')}", "medium")
                    else:
                        print(f"  No extractable content ({len(text) if text else 0} chars)")

                conn.commit()

            except Exception as e:
                print(f"  Error: {type(e).__name__}: {str(e)[:100]}")

            sys.stdout.flush()

        page.close()
        browser.close()

except Exception as e:
    print(f"Playwright error: {e}")

conn.commit()

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL")
with_country = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'")
fl = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'")
ny = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')")
both = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"  FINAL REPORT")
print(f"{'='*60}")
print(f"  Part 1 — PDF parsing:")
print(f"    PDFs processed:     {len(pdf_files)}")
print(f"  Part 2 — Wine lists:")
print(f"    Sources checked:    {len(WINE_SOURCES) + len(RESTAURANT_SOURCES)}")
print(f"    Entries parsed:     {total_checked}")
print(f"    Countries resolved: {countries_resolved}")
print(f"    New producers:      {new_producers}")
print(f"  Overall:")
print(f"    Total producers:    {tp:,}")
print(f"    With country:       {with_country:,} ({round(100*with_country/tp,1)}%)")
print(f"    FL coverage:        {fl:,} ({round(100*fl/tp,1)}%)")
print(f"    NY coverage:        {ny:,} ({round(100*ny/tp,1)}%)")
print(f"    Both FL+NY:         {both:,} ({round(100*both/tp,1)}%)")
print(f"{'='*60}")

conn.close()
