"""
process_rosenthal.py — Parse Rosenthal NY PDF, add producers with:
  Importer: Rosenthal Wine Merchant
  NY Distributor: Rosenthal Wine Merchant (self-distributes NY)
  FL Distributor: JB Maverick of Florida
"""
import sqlite3, uuid, re, sys
from pathlib import Path
from datetime import date
from unidecode import unidecode
import pdfplumber

ROOT = Path(__file__).resolve().parents[2]

DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

PDF_PATH = str(ROOT / "data" / "raw" / "distributor_pdfs" / "processed" / "rosenthal imports new york.pdf")
SOURCE_URL = "https://www.rosenthalwinemerchant.com"
SOURCE_NAME = "rosenthal_pdf"
IMPORTER_NAME = "Rosenthal Wine Merchant"
NY_DIST = "Rosenthal Wine Merchant"
FL_DIST = "JB Maverick of Florida"

# ── Get or create Rosenthal importer ─────────────────────────────────────
def norm(name):
    return unidecode(name).lower().strip()

imp_row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE '%rosenthal%'").fetchone()
if imp_row:
    IMP_ID = imp_row[0]
    print(f"Rosenthal importer found: {IMP_ID[:12]}...")
else:
    IMP_ID = str(uuid.uuid4())
    conn.execute("INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)",
                 (IMP_ID, IMPORTER_NAME, SOURCE_URL))
    print(f"Rosenthal importer created: {IMP_ID[:12]}...")

# ── Parse PDF for producer names ─────────────────────────────────────────
print(f"\nParsing {PDF_PATH}...")

all_text = ""
with pdfplumber.open(PDF_PATH) as pdf:
    print(f"Pages: {len(pdf.pages)}")
    for page in pdf.pages:
        text = page.extract_text() or ""
        all_text += text + "\n"

# Extract producer names: "Producer Name (Location)" pattern from price pages
raw_entries = re.findall(r'^([A-Z][A-Za-z\u00C0-\u024F\s\'\-\.\,\&]+?)\s*\(([^)]+)\)', all_text, re.MULTILINE)

# Country/region inference from location
COUNTRY_MAP = {
    "barolo": ("Italy", "Piedmont"), "barbaresco": ("Italy", "Piedmont"),
    "montalcino": ("Italy", "Tuscany"), "chianti": ("Italy", "Tuscany"),
    "chiusi": ("Italy", "Tuscany"), "montepulciano": ("Italy", "Tuscany"),
    "castellina": ("Italy", "Tuscany"), "castelnuovo": ("Italy", "Tuscany"),
    "pomerol": ("France", "Bordeaux"), "saint-emilion": ("France", "Bordeaux"),
    "margaux": ("France", "Bordeaux"), "sauternes": ("France", "Bordeaux"),
    "pauillac": ("France", "Bordeaux"), "graves": ("France", "Bordeaux"),
    "barsac": ("France", "Bordeaux"), "medoc": ("France", "Bordeaux"),
    "cadaujac": ("France", "Bordeaux"), "arsac": ("France", "Bordeaux"),
    "fargues": ("France", "Bordeaux"), "libourne": ("France", "Bordeaux"),
    "puisseguin": ("France", "Bordeaux"),
    "meursault": ("France", "Burgundy"), "gevrey": ("France", "Burgundy"),
    "chambolle": ("France", "Burgundy"), "nuits-saint-georges": ("France", "Burgundy"),
    "puligny": ("France", "Burgundy"), "pernand": ("France", "Burgundy"),
    "chablis": ("France", "Burgundy"), "ladoix": ("France", "Burgundy"),
    "morey-saint-denis": ("France", "Burgundy"), "saint-romain": ("France", "Burgundy"),
    "hautes-cotes": ("France", "Burgundy"), "echevronne": ("France", "Burgundy"),
    "magny-les-villers": ("France", "Burgundy"), "mercurey": ("France", "Burgundy"),
    "solutre": ("France", "Burgundy"), "pouilly": ("France", "Burgundy"),
    "loche": ("France", "Burgundy"), "pierreclos": ("France", "Burgundy"),
    "fleurie": ("France", "Beaujolais"), "chenas": ("France", "Beaujolais"),
    "lantignie": ("France", "Beaujolais"),
    "sancerre": ("France", "Loire Valley"), "vouvray": ("France", "Loire Valley"),
    "chinon": ("France", "Loire Valley"), "bourgueil": ("France", "Loire Valley"),
    "anjou": ("France", "Loire Valley"), "saumur": ("France", "Loire Valley"),
    "muscadet": ("France", "Loire Valley"), "pouilly-fume": ("France", "Loire Valley"),
    "menetou": ("France", "Loire Valley"), "giennois": ("France", "Loire Valley"),
    "layon": ("France", "Loire Valley"), "pouilly-sur-loire": ("France", "Loire Valley"),
    "ingrandes": ("France", "Loire Valley"),
    "arbois": ("France", "Jura"), "pupillin": ("France", "Jura"),
    "l'etoile": ("France", "Jura"), "darbonnay": ("France", "Jura"),
    "mathenay": ("France", "Jura"),
    "arbin": ("France", "Savoie"), "apremont": ("France", "Savoie"),
    "champagne": ("France", "Champagne"), "avize": ("France", "Champagne"),
    "vertus": ("France", "Champagne"), "aube": ("France", "Champagne"),
    "condrieu": ("France", "Northern Rhone"), "cote-rotie": ("France", "Northern Rhone"),
    "cornas": ("France", "Northern Rhone"), "saint-joseph": ("France", "Northern Rhone"),
    "ampuis": ("France", "Northern Rhone"),
    "gigondas": ("France", "Southern Rhone"), "chateauneuf": ("France", "Southern Rhone"),
    "rasteau": ("France", "Southern Rhone"), "beaumes-de-venise": ("France", "Southern Rhone"),
    "plan de dieu": ("France", "Southern Rhone"), "luberon": ("France", "Southern Rhone"),
    "travaillan": ("France", "Southern Rhone"),
    "bandol": ("France", "Provence"), "cassis": ("France", "Provence"),
    "cotes de provence": ("France", "Provence"), "palette": ("France", "Provence"),
    "la crau": ("France", "Provence"), "saint-cyr": ("France", "Provence"),
    "cabasse": ("France", "Provence"),
    "faugeres": ("France", "Languedoc"), "corbieres": ("France", "Languedoc"),
    "minervois": ("France", "Languedoc"), "terrasses du larzac": ("France", "Languedoc"),
    "calce": ("France", "Languedoc"), "jonquieres": ("France", "Languedoc"),
    "azille": ("France", "Languedoc"), "douzens": ("France", "Languedoc"),
    "duras": ("France", "Southwest France"),
    "alsace": ("France", "Alsace"), "haut-rhin": ("France", "Alsace"),
    "bas-rhin": ("France", "Alsace"), "ammerschwihr": ("France", "Alsace"),
    "kirchheim": ("France", "Alsace"),
    "wachau": ("Austria", "Wachau"), "rossatz": ("Austria", "Wachau"),
    "thermenregion": ("Austria", "Thermenregion"), "traiskirchen": ("Austria", "Thermenregion"),
    "neusiedlersee": ("Austria", "Burgenland"), "gols": ("Austria", "Burgenland"),
    "steiermark": ("Austria", "Styria"), "straden": ("Austria", "Styria"),
    "vulkanland": ("Austria", "Styria"),
    "tenerife": ("Spain", "Canary Islands"), "penedes": ("Spain", "Penedes"),
    "xerez": ("Spain", "Jerez"), "barcelona": ("Spain", "Catalonia"),
    "sant sadurni": ("Spain", "Penedes"),
    "manduria": ("Italy", "Puglia"), "avellino": ("Italy", "Campania"),
    "vesuvio": ("Italy", "Campania"), "trecase": ("Italy", "Campania"),
    "montefalcione": ("Italy", "Campania"),
    "montefalco": ("Italy", "Umbria"), "vitorchiano": ("Italy", "Lazio"),
    "ciro": ("Italy", "Calabria"), "loreto aprutino": ("Italy", "Abruzzo"),
    "alcamo": ("Italy", "Sicily"), "bivona": ("Italy", "Sicily"),
    "gavi": ("Italy", "Piedmont"), "novi ligure": ("Italy", "Piedmont"),
    "ghemme": ("Italy", "Piedmont"), "carema": ("Italy", "Piedmont"),
    "lessona": ("Italy", "Piedmont"), "dogliani": ("Italy", "Piedmont"),
    "maggiora": ("Italy", "Piedmont"), "boca": ("Italy", "Piedmont"),
    "bramaterra": ("Italy", "Piedmont"), "brusnengo": ("Italy", "Piedmont"),
    "la morra": ("Italy", "Piedmont"), "serralunga": ("Italy", "Piedmont"),
    "castiglione falletto": ("Italy", "Piedmont"), "treiso": ("Italy", "Piedmont"),
    "oltrepo": ("Italy", "Lombardy"), "canneto pavese": ("Italy", "Lombardy"),
    "matelica": ("Italy", "Marche"), "breganze": ("Italy", "Veneto"),
    "gorizia": ("Italy", "Friuli"), "collio": ("Italy", "Friuli"),
    "sgonico": ("Italy", "Friuli"), "carso": ("Italy", "Friuli"),
    "grave": ("Italy", "Friuli"), "morgex": ("Italy", "Valle d'Aosta"),
    "gressan": ("Italy", "Valle d'Aosta"), "quart": ("Italy", "Valle d'Aosta"),
    "modena": ("Italy", "Emilia-Romagna"), "gargallo": ("Italy", "Emilia-Romagna"),
    "sestri levante": ("Italy", "Liguria"),
    "valais": ("Switzerland", "Valais"), "vaud": ("Switzerland", "Vaud"),
    "yvorne": ("Switzerland", "Vaud"), "fully": ("Switzerland", "Valais"),
    "miege": ("Switzerland", "Valais"), "vetroz": ("Switzerland", "Valais"),
    "saillon": ("Switzerland", "Valais"),
    "camargue": ("France", "Languedoc"), "arles": ("France", "Languedoc"),
    "saint-maurice": ("France", "Southern Rhone"),
    "motte d'aigues": ("France", "Southern Rhone"),
}

def infer_country_region(location):
    loc_lower = location.lower()
    for key, (country, region) in COUNTRY_MAP.items():
        if key in loc_lower:
            return country, region
    return None, None

# ── Clean and deduplicate producer list ──────────────────────────────────
NOISE_NAMES = {
    "austria - burgenland", "austria - niederosterreich", "austria - styria",
    "france - alsace", "france - beaujolais", "france - bordeaux",
    "france - burgundy", "france - champagne", "france - jura",
    "france - languedoc-roussillon", "france - loire", "france - northern rhone",
    "france - provence", "france - savoie", "france - south-west",
    "france - southern rhone", "italy - abruzzo", "italy - campania",
    "italy - emilia-romagna", "italy - friuli-venezia giulia", "italy - lazio",
    "italy - liguria", "italy - lombardy", "italy - marche", "italy - piedmont",
    "italy - puglia", "italy - sicily", "italy - umbria", "italy - valle d'aosta",
    "italy - veneto", "spain - canary islands", "spain - catalonia",
    "switzerland - vaud", "switzerland - valais", "monopole", "excellentia",
    "sku", "wine name", "size", "pack", "discount",
}

producers = {}

for name, location in raw_entries:
    name = name.strip()
    if len(name) < 3 or len(name) > 60:
        continue
    if norm(name) in NOISE_NAMES:
        continue
    if re.match(r"^(France|Italy|Spain|Austria|Switzerland)\s*-\s*", name):
        continue
    if "using no-nonsense" in name or "hand harvesting" in name:
        continue
    if re.search(r"\$\d+|\d+\.\d{2}$", name):
        continue

    country, region = infer_country_region(location)
    if not country:
        if re.match(r"^(Ch[aâ]teau|Chateau|Domaine|Clos|Mas\s)", name):
            country = "France"
        elif re.match(r"^Champagne\s", name):
            country, region = "France", "Champagne"

    if country:
        producers[name] = (country, region, location)

print(f"Clean producers extracted: {len(producers)}")

# ── Process each producer ────────────────────────────────────────────────
added = 0
updated_ny = 0
updated_fl = 0
already_correct = 0

for pname, (country, region, location) in sorted(producers.items()):
    n = norm(pname)

    existing = conn.execute("SELECT producer_id, producer_name FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()

    if existing:
        pid = existing[0]
        conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?",
                     (country, region, pid))
    else:
        pid = str(uuid.uuid4())
        conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                     (pid, pname, country, region))
        added += 1

    # NY distribution — Rosenthal self-distributes
    ny_existing = conn.execute("SELECT dist_id, distributor_name, confidence FROM distributions WHERE producer_id=? AND state='NY'", (pid,)).fetchone()

    if ny_existing:
        old_dist = ny_existing[1] or ""
        if "rosenthal" in old_dist.lower():
            already_correct += 1
        else:
            conn.execute("""UPDATE distributions
                SET importer_id=?, distributor_name=?, confidence='high',
                    source_url=?, source_name=?, last_verified=?, needs_review=0,
                    notes=?, updated_at=datetime('now')
                WHERE dist_id=?""",
                (IMP_ID, NY_DIST, SOURCE_URL, SOURCE_NAME, TODAY,
                 f"Confirmed Rosenthal NY PDF Mar 2026. Was: {old_dist}",
                 ny_existing[0]))
            updated_ny += 1
    else:
        did = str(uuid.uuid4())
        conn.execute("""INSERT INTO distributions
            (dist_id, producer_id, importer_id, state, distributor_name, confidence,
             source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (did, pid, IMP_ID, "NY", NY_DIST, "high", SOURCE_URL, SOURCE_NAME, TODAY,
             "Rosenthal NY price list PDF March 2026"))
        updated_ny += 1

    # FL distribution — JB Maverick of Florida
    fl_existing = conn.execute("SELECT dist_id, distributor_name FROM distributions WHERE producer_id=? AND state='FL'", (pid,)).fetchone()

    if fl_existing:
        old_fl = fl_existing[1] or ""
        if "maverick" in old_fl.lower():
            pass
        else:
            conn.execute("""UPDATE distributions
                SET importer_id=?, distributor_name=?, confidence='high',
                    source_url=?, source_name=?, last_verified=?, needs_review=0,
                    notes=?, updated_at=datetime('now')
                WHERE dist_id=?""",
                (IMP_ID, FL_DIST, SOURCE_URL, SOURCE_NAME, TODAY,
                 f"Rosenthal portfolio FL via Maverick. Was: {old_fl}",
                 fl_existing[0]))
            updated_fl += 1
    else:
        did = str(uuid.uuid4())
        conn.execute("""INSERT INTO distributions
            (dist_id, producer_id, importer_id, state, distributor_name, confidence,
             source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (did, pid, IMP_ID, "FL", FL_DIST, "high", SOURCE_URL, SOURCE_NAME, TODAY,
             "Rosenthal portfolio FL via JB Maverick"))
        updated_fl += 1

conn.commit()

# ── Verification — check for duplicates ──────────────────────────────────
print("\n=== DUPLICATE CHECK ===")
dup_count = 0
all_prods = conn.execute("SELECT producer_id, producer_name FROM producers").fetchall()
seen = {}
for pid, name in all_prods:
    n = norm(name)
    if n in seen:
        print(f"  DUP: '{name}' vs '{seen[n][1]}'")
        dup_count += 1
    else:
        seen[n] = (pid, name)
print(f"  Duplicates: {dup_count}" if dup_count else "  No duplicates — clean!")

# ── Final report ─────────────────────────────────────────────────────────
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
rosenthal_count = conn.execute("SELECT COUNT(DISTINCT d.producer_id) FROM distributions d WHERE d.importer_id=?", (IMP_ID,)).fetchone()[0]

print(f"\n{'='*60}")
print(f"  ROSENTHAL PDF PROCESSING — RESULTS")
print(f"{'='*60}")
print(f"  Producers in PDF:         {len(producers)}")
print(f"  New producers added:      {added}")
print(f"  NY dist updated/added:    {updated_ny}")
print(f"  FL dist updated/added:    {updated_fl}")
print(f"  Already correct (NY):     {already_correct}")
print(f"  Total Rosenthal in DB:    {rosenthal_count}")
print(f"  Total DB producers:       {total:,}")
print(f"  Duplicates found:         {dup_count}")

print(f"\n  Sample (first 20):")
rows = conn.execute("""SELECT p.producer_name, p.producer_country,
    dfl.distributor_name as fl, dny.distributor_name as ny
FROM producers p
JOIN distributions dny ON dny.producer_id=p.producer_id AND dny.state='NY' AND dny.importer_id=?
LEFT JOIN distributions dfl ON dfl.producer_id=p.producer_id AND dfl.state='FL'
ORDER BY p.producer_name LIMIT 20""", (IMP_ID,)).fetchall()
for r in rows:
    print(f"    {r[0]:40s} {r[1] or '?':12s} FL:{r[2] or 'None':28s} NY:{r[3] or 'None'}")

conn.close()
