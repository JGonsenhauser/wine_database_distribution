"""
infer_country2.py — Second pass: scrape Skurnik region pages + use importer heuristics
"""
import requests, re, time, sqlite3
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
c = conn.cursor()

# ── Region taxonomy pages → producer-to-country mapping ─────────────────
time.sleep(2)
r = requests.get("https://www.skurnik.com/wp-sitemap-taxonomies-region-1.xml", headers=HEADERS, timeout=15)
region_urls = re.findall(r"<loc>(https://www\.skurnik\.com/region/[^<]+)</loc>", r.text)
print(f"Region URLs from sitemap: {len(region_urls)}")

REGION_MAP = {
    "alsace": ("France", "Alsace"), "beaujolais": ("France", "Beaujolais"),
    "bordeaux": ("France", "Bordeaux"), "burgundy": ("France", "Burgundy"),
    "champagne": ("France", "Champagne"), "jura": ("France", "Jura"),
    "languedoc": ("France", "Languedoc"), "languedoc-roussillon": ("France", "Languedoc-Roussillon"),
    "loire-valley": ("France", "Loire Valley"), "loire": ("France", "Loire Valley"),
    "provence": ("France", "Provence"), "rhone-valley": ("France", "Rhone Valley"),
    "rhone": ("France", "Rhone Valley"), "south-west-france": ("France", "Southwest France"),
    "southern-rhone": ("France", "Rhone Valley"), "northern-rhone": ("France", "Rhone Valley"),
    "roussillon": ("France", "Roussillon"), "corsica": ("France", "Corsica"),
    "savoie": ("France", "Savoie"),
    "piedmont": ("Italy", "Piedmont"), "piemonte": ("Italy", "Piedmont"),
    "tuscany": ("Italy", "Tuscany"), "toscana": ("Italy", "Tuscany"),
    "veneto": ("Italy", "Veneto"), "friuli": ("Italy", "Friuli"),
    "friuli-venezia-giulia": ("Italy", "Friuli"), "sicily": ("Italy", "Sicily"),
    "sicilia": ("Italy", "Sicily"), "campania": ("Italy", "Campania"),
    "puglia": ("Italy", "Puglia"), "sardinia": ("Italy", "Sardinia"),
    "sardegna": ("Italy", "Sardinia"), "umbria": ("Italy", "Umbria"),
    "marche": ("Italy", "Marche"), "abruzzo": ("Italy", "Abruzzo"),
    "trentino-alto-adige": ("Italy", "Trentino-Alto Adige"),
    "alto-adige": ("Italy", "Trentino-Alto Adige"),
    "emilia-romagna": ("Italy", "Emilia-Romagna"),
    "lombardy": ("Italy", "Lombardy"), "lombardia": ("Italy", "Lombardy"),
    "basilicata": ("Italy", "Basilicata"), "calabria": ("Italy", "Calabria"),
    "liguria": ("Italy", "Liguria"), "lazio": ("Italy", "Lazio"),
    "rioja": ("Spain", "Rioja"), "ribera-del-duero": ("Spain", "Ribera del Duero"),
    "priorat": ("Spain", "Priorat"), "galicia": ("Spain", "Galicia"),
    "rias-baixas": ("Spain", "Rias Baixas"), "navarra": ("Spain", "Navarra"),
    "rueda": ("Spain", "Rueda"), "penedes": ("Spain", "Penedes"),
    "catalonia": ("Spain", "Catalonia"), "castilla-y-leon": ("Spain", "Castilla y Leon"),
    "jerez": ("Spain", "Jerez"), "jumilla": ("Spain", "Jumilla"),
    "bierzo": ("Spain", "Bierzo"), "toro": ("Spain", "Toro"),
    "canary-islands": ("Spain", "Canary Islands"),
    "mosel": ("Germany", "Mosel"), "rheingau": ("Germany", "Rheingau"),
    "rheinhessen": ("Germany", "Rheinhessen"), "pfalz": ("Germany", "Pfalz"),
    "nahe": ("Germany", "Nahe"), "franken": ("Germany", "Franken"),
    "wachau": ("Austria", "Wachau"), "kamptal": ("Austria", "Kamptal"),
    "kremstal": ("Austria", "Kremstal"), "burgenland": ("Austria", "Burgenland"),
    "douro": ("Portugal", "Douro"), "alentejo": ("Portugal", "Alentejo"),
    "vinho-verde": ("Portugal", "Vinho Verde"), "dao": ("Portugal", "Dao"),
    "mendoza": ("Argentina", "Mendoza"), "patagonia": ("Argentina", "Patagonia"),
    "barossa-valley": ("Australia", "Barossa Valley"),
    "mclaren-vale": ("Australia", "McLaren Vale"),
    "marlborough": ("New Zealand", "Marlborough"),
    "central-otago": ("New Zealand", "Central Otago"),
    "stellenbosch": ("South Africa", "Stellenbosch"),
    "swartland": ("South Africa", "Swartland"),
    "santorini": ("Greece", "Santorini"),
    "bekaa-valley": ("Lebanon", "Bekaa Valley"),
    "tokaj": ("Hungary", "Tokaj"),
    "willamette-valley": ("USA", "Willamette Valley"),
    "napa-valley": ("USA", "Napa Valley"), "napa": ("USA", "Napa Valley"),
    "sonoma": ("USA", "Sonoma"), "paso-robles": ("USA", "Paso Robles"),
    "finger-lakes": ("USA", "Finger Lakes"), "long-island": ("USA", "Long Island"),
    "oregon": ("USA", "Oregon"), "washington": ("USA", "Washington"),
    "new-york": ("USA", "New York"), "california": ("USA", "California"),
}

region_producers = {}
for url in region_urls:
    region_slug = url.rstrip("/").split("/")[-1]
    mapping = REGION_MAP.get(region_slug)
    if not mapping:
        continue
    country, region = mapping
    time.sleep(1.5)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            pslugs = set(re.findall(r"/producer/([a-z0-9\-]+)/", resp.text))
            for ps in pslugs:
                region_producers[ps] = (country, region)
    except:
        pass

print(f"Producer->region mappings from Skurnik: {len(region_producers)}")

# Match against DB
def slug_from_name(name):
    s = unidecode(name).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL")
null_rows = c.fetchall()

updated = 0
for row in null_rows:
    pid, pname = row[0], row[1]
    slug = slug_from_name(pname)
    if slug in region_producers:
        country, region = region_producers[slug]
        c.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                  (country, region, pid))
        updated += 1

conn.commit()
print(f"Updated from Skurnik region pages: {updated}")

# ── Broader heuristic: assign country based on importer's dominant portfolio ─
# For importers that carry 80%+ from one country, assign that country to remaining NULLs
print("\n--- Importer-based country inference ---")

# Get per-importer country distribution (among known producers)
c.execute("""
    SELECT i.importer_id, i.importer_name, p.producer_country, COUNT(*) as cnt
    FROM distributions d
    JOIN importers i ON d.importer_id = i.importer_id
    JOIN producers p ON d.producer_id = p.producer_id
    WHERE p.producer_country IS NOT NULL
    GROUP BY i.importer_id, p.producer_country
    ORDER BY i.importer_id, cnt DESC
""")

importer_country_dist = {}
for row in c.fetchall():
    imp_id, imp_name, country, cnt = row
    if imp_id not in importer_country_dist:
        importer_country_dist[imp_id] = {"name": imp_name, "countries": []}
    importer_country_dist[imp_id]["countries"].append((country, cnt))

# For each importer, if >75% of known producers are from one country, use it
importer_dominant = {}
for imp_id, data in importer_country_dist.items():
    total = sum(cnt for _, cnt in data["countries"])
    if total > 0 and data["countries"]:
        top_country, top_cnt = data["countries"][0]
        pct = top_cnt / total
        if pct >= 0.75:
            importer_dominant[imp_id] = (top_country, pct, data["name"])

print(f"Importers with dominant country (>75%): {len(importer_dominant)}")
for imp_id, (country, pct, name) in sorted(importer_dominant.items(), key=lambda x: -x[1][1]):
    print(f"  {name}: {country} ({pct:.0%})")

# Apply dominant country to NULL producers
updated2 = 0
c.execute("""
    SELECT DISTINCT p.producer_id, d.importer_id
    FROM producers p
    JOIN distributions d ON p.producer_id = d.producer_id
    WHERE p.producer_country IS NULL AND d.importer_id IS NOT NULL
""")
for row in c.fetchall():
    pid, imp_id = row
    if imp_id in importer_dominant:
        country = importer_dominant[imp_id][0]
        c.execute("UPDATE producers SET producer_country=?, updated_at=datetime('now') WHERE producer_id=? AND producer_country IS NULL",
                  (country, pid))
        updated2 += 1

conn.commit()
print(f"Updated from importer dominance: {updated2}")

# Final stats
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NULL")
remaining = c.fetchone()[0]
print(f"\nStill NULL: {remaining}")

c.execute("SELECT producer_country, COUNT(*) FROM producers WHERE producer_country IS NOT NULL GROUP BY producer_country ORDER BY COUNT(*) DESC")
print("\nCountry distribution:")
for r in c.fetchall():
    print(f"  {r[1]:5d}  {r[0]}")

c.execute("SELECT COUNT(*) FROM producers")
total = c.fetchone()[0]
print(f"\nTotal producers: {total}")
print(f"With country: {total - remaining} ({round(100*(total-remaining)/total,1)}%)")

conn.close()
