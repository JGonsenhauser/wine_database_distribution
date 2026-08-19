"""
infer_country.py — Infer country and region for producers with NULL country/region.
Uses name patterns, appellation terms, and importer portfolio associations.
"""
import sqlite3, re
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ── Pattern-based inference rules ────────────────────────────────────────
# Order matters: more specific patterns first

NAME_RULES = [
    # French patterns
    (r"^Château |^Chateau ", "France", None),
    (r"^Domaine ", "France", None),  # Could be other countries but overwhelmingly France
    (r"^Maison ", "France", None),
    (r"Champagne", "France", "Champagne"),
    (r"Bordeaux", "France", "Bordeaux"),
    (r"Bourgogne|Burgundy", "France", "Burgundy"),
    (r"Côtes? de Provence|Provence", "France", "Provence"),
    (r"Côtes? du Rhône|Rhône|Rhone", "France", "Rhône Valley"),
    (r"Languedoc|Roussillon", "France", "Languedoc-Roussillon"),
    (r"Alsace", "France", "Alsace"),
    (r"Loire", "France", "Loire Valley"),
    (r"Chablis", "France", "Burgundy"),
    (r"Beaujolais", "France", "Beaujolais"),
    (r"Sancerre|Pouilly.Fum[eé]", "France", "Loire Valley"),
    (r"Côtes? de Gascogne|Gascogne", "France", "Southwest France"),
    (r"Muscadet|Vouvray|Chinon|Anjou", "France", "Loire Valley"),
    (r"Gigondas|Vacqueyras|Ventoux|Luberon|Châteauneuf", "France", "Rhône Valley"),
    (r"Coteaux|Crémant", "France", None),

    # Italian patterns
    (r"^Tenuta ", "Italy", None),
    (r"^Cantina ", "Italy", None),
    (r"^Fattoria ", "Italy", None),
    (r"^Podere ", "Italy", None),
    (r"^Azienda ", "Italy", None),
    (r"^Marchesi ", "Italy", None),
    (r"^Barone |^Conte |^Principi ", "Italy", None),
    (r"^Castello d[ie]", "Italy", None),
    (r"^Villa [A-Z]", "Italy", None),
    (r"Barolo|Barbaresco", "Italy", "Piedmont"),
    (r"Brunello|Montalcino", "Italy", "Tuscany"),
    (r"Chianti", "Italy", "Tuscany"),
    (r"Amarone|Valpolicella|Soave|Prosecco", "Italy", "Veneto"),
    (r"Franciacorta", "Italy", "Lombardy"),
    (r"Montepulciano|Abruzzo", "Italy", "Abruzzo"),
    (r"Trentino|Alto Adige|Südtirol", "Italy", "Trentino-Alto Adige"),
    (r"Sicilia|Etna|Nero d.Avola", "Italy", "Sicily"),
    (r"Campania|Irpinia|Taurasi|Lacryma", "Italy", "Campania"),
    (r"Friuli|Collio|Venezia Giulia", "Italy", "Friuli"),
    (r"Piemonte|Piedmont|Moscato d.Asti|Gavi|Roero", "Italy", "Piedmont"),
    (r"Toscana|Tuscan|Bolgheri|Maremma|Morellino", "Italy", "Tuscany"),
    (r"Umbria|Sagrantino|Orvieto", "Italy", "Umbria"),
    (r"Puglia|Primitivo|Salento|Negroamaro", "Italy", "Puglia"),
    (r"Sardegna|Sardinia|Vermentino di", "Italy", "Sardinia"),
    (r"Veneto|Lugana|Bardolino|Custoza", "Italy", "Veneto"),
    (r"Lambrusco|Emilia|Romagna", "Italy", "Emilia-Romagna"),
    (r"Marche|Verdicchio", "Italy", "Marche"),

    # Spanish patterns
    (r"^Bodegas? ", "Spain", None),
    (r"^Viña |^Vina ", None, None),  # Could be Chile or Spain
    (r"Rioja", "Spain", "Rioja"),
    (r"Ribera del Duero", "Spain", "Ribera del Duero"),
    (r"Priorat", "Spain", "Priorat"),
    (r"Rías Baixas|Rias Baixas|Albariño", "Spain", "Rías Baixas"),
    (r"Rueda", "Spain", "Rueda"),
    (r"Cava", "Spain", "Penedès"),
    (r"Jerez|Sherry|Manzanilla", "Spain", "Jerez"),
    (r"Toro\b", "Spain", "Toro"),
    (r"Jumilla|Monastrell", "Spain", "Jumilla"),
    (r"Penedès|Penedes", "Spain", "Penedès"),
    (r"Navarra", "Spain", "Navarra"),

    # German patterns
    (r"^Weingut ", "Germany", None),
    (r"Mosel|Riesling.*German|Pfalz|Rheingau|Rheinhessen|Nahe|Ahr", "Germany", None),
    (r"Spätlese|Auslese|Kabinett|Trockenbeerenauslese", "Germany", None),

    # Austrian patterns
    (r"Wachau|Grüner Veltliner|Kamptal|Kremstal|Burgenland", "Austria", None),

    # Portuguese patterns
    (r"^Quinta ", "Portugal", None),
    (r"^Herdade ", "Portugal", "Alentejo"),
    (r"Douro|Porto|Port\b|Vinho Verde|Dão|Alentejo|Madeira", "Portugal", None),

    # Argentine patterns
    (r"^Bodega [A-Z]", "Argentina", "Mendoza"),
    (r"Malbec.*Argentina|Argentine", "Argentina", "Mendoza"),
    (r"Mendoza", "Argentina", "Mendoza"),

    # Chilean patterns
    (r"^Viñedo[s]? |^Viña |Chile", "Chile", None),
    (r"Maipo|Colchagua|Casablanca Valley|Rapel|Aconcagua", "Chile", None),

    # Australian patterns
    (r"Barossa|McLaren Vale|Clare Valley|Hunter Valley|Yarra Valley|Margaret River|Coonawarra", "Australia", None),

    # NZ patterns
    (r"Marlborough|Central Otago|Hawke.s Bay|Martinborough|Waipara|Wairarapa", "New Zealand", None),

    # South African patterns
    (r"Stellenbosch|Swartland|Franschhoek|Paarl|Walker Bay|Constantia|Cape", "South Africa", None),

    # US patterns
    (r"Napa|Sonoma|Paso Robles|Santa Barbara|Willamette|Walla Walla|Columbia Valley", "USA", None),
]

# ── Importer-based inference ─────────────────────────────────────────────
# If a producer is imported by a country-specialist importer, we can infer country
IMPORTER_COUNTRY = {
    "Jorge Ordonez Selections": ("Spain", None),
    "Eric Solomon / European Cellars": ("Spain", None),  # mostly Spain
    "Kermit Lynch Wine Merchant": ("France", None),
    "Vine Connections": ("Argentina", None),  # mostly Argentina
    "Cape Classics": ("South Africa", None),
    "Broadbent Selections": ("Portugal", None),
    "Winesellers Ltd": ("Germany", None),  # mostly German
    "Impero Wine Distributors": ("Italy", None),
    "Dialect Imports": ("Italy", None),
}

def infer_from_name(name):
    """Try to infer country and region from producer name."""
    for pattern, country, region in NAME_RULES:
        if re.search(pattern, name, re.I):
            return country, region
    return None, None

def infer_from_importer(producer_id):
    """Try to infer country from the importer association."""
    row = conn.execute("""
        SELECT i.importer_name FROM distributions d
        JOIN importers i ON d.importer_id = i.importer_id
        WHERE d.producer_id = ? AND d.importer_id IS NOT NULL
        LIMIT 1
    """, (producer_id,)).fetchone()
    if row and row[0] in IMPORTER_COUNTRY:
        return IMPORTER_COUNTRY[row[0]]
    return None, None

# Additional known producers with their countries (for names that don't match patterns)
KNOWN_PRODUCERS = {
    # Italian producers without obvious Italian name patterns
    "Gaja": ("Italy", "Piedmont"),
    "Allegrini": ("Italy", "Veneto"),
    "Masi": ("Italy", "Veneto"),
    "Zenato": ("Italy", "Veneto"),
    "Bertani": ("Italy", "Veneto"),
    "Tedeschi": ("Italy", "Veneto"),
    "Speri": ("Italy", "Veneto"),
    "Tommasi": ("Italy", "Veneto"),
    "Felsina": ("Italy", "Tuscany"),
    "Fontodi": ("Italy", "Tuscany"),
    "Ruffino": ("Italy", "Tuscany"),
    "Antinori": ("Italy", "Tuscany"),
    "Frescobaldi": ("Italy", "Tuscany"),
    "Prunotto": ("Italy", "Piedmont"),
    "Ceretto": ("Italy", "Piedmont"),
    "Vietti": ("Italy", "Piedmont"),
    "Braida": ("Italy", "Piedmont"),
    "Fontanafredda": ("Italy", "Piedmont"),
    "Roagna": ("Italy", "Piedmont"),
    "Brovia": ("Italy", "Piedmont"),
    "Massolino": ("Italy", "Piedmont"),
    "Cavallotto": ("Italy", "Piedmont"),
    "Sottimano": ("Italy", "Piedmont"),
    "Pelissero": ("Italy", "Piedmont"),
    "Feudi di San Gregorio": ("Italy", "Campania"),
    "Mastroberardino": ("Italy", "Campania"),
    "Planeta": ("Italy", "Sicily"),
    "Donnafugata": ("Italy", "Sicily"),
    "Benanti": ("Italy", "Sicily"),
    "Lungarotti": ("Italy", "Umbria"),
    "Foradori": ("Italy", "Trentino-Alto Adige"),
    "Elena Walch": ("Italy", "Trentino-Alto Adige"),
    "Alois Lageder": ("Italy", "Trentino-Alto Adige"),
    "Jermann": ("Italy", "Friuli"),
    "Livio Felluga": ("Italy", "Friuli"),
    "Gravner": ("Italy", "Friuli"),
    "Radikon": ("Italy", "Friuli"),
    "Bisol": ("Italy", "Veneto"),
    "Nino Franco": ("Italy", "Veneto"),
    "Ruggeri": ("Italy", "Veneto"),
    "Ferrari Trento": ("Italy", "Trentino-Alto Adige"),
    "Bellavista": ("Italy", "Lombardy"),
    "Cavit": ("Italy", "Trentino-Alto Adige"),
    "Santa Margherita": ("Italy", "Veneto"),
    "Bolla": ("Italy", "Veneto"),
    "Folonari": ("Italy", "Tuscany"),
    "Riunite": ("Italy", "Emilia-Romagna"),
    "Citra": ("Italy", "Abruzzo"),
    "Banfi": ("Italy", "Tuscany"),
    "Col Solare": ("USA", "Washington"),
    "Col d'Orcia": ("Italy", "Tuscany"),
    "Cusumano": ("Italy", "Sicily"),
    "Tasca d'Almerita": ("Italy", "Sicily"),
    "Sella & Mosca": ("Italy", "Sardinia"),
    "Argiolas": ("Italy", "Sardinia"),

    # French producers without Château/Domaine prefix
    "Guigal": ("France", "Rhône Valley"),
    "Chapoutier": ("France", "Rhône Valley"),
    "Jaboulet": ("France", "Rhône Valley"),
    "Perrin": ("France", "Rhône Valley"),
    "Hugel": ("France", "Alsace"),
    "Trimbach": ("France", "Alsace"),
    "Louis Jadot": ("France", "Burgundy"),
    "Joseph Drouhin": ("France", "Burgundy"),
    "Louis Latour": ("France", "Burgundy"),
    "Bouchard": ("France", "Burgundy"),
    "Faiveley": ("France", "Burgundy"),
    "Albert Bichot": ("France", "Burgundy"),
    "Gérard Bertrand": ("France", "Languedoc-Roussillon"),
    "Mouton Cadet": ("France", "Bordeaux"),
    "Baron Philippe de Rothschild": ("France", "Bordeaux"),
    "Jean Pierre Moueix": ("France", "Bordeaux"),
    "Delas": ("France", "Rhône Valley"),

    # Spanish
    "Torres": ("Spain", "Penedès"),
    "Freixenet": ("Spain", "Penedès"),
    "Codorníu": ("Spain", "Penedès"),
    "Marqués de Cáceres": ("Spain", "Rioja"),

    # German/Austrian
    "Dr. Loosen": ("Germany", "Mosel"),
    "Selbach-Oster": ("Germany", "Mosel"),

    # NZ
    "Cloudy Bay": ("New Zealand", "Marlborough"),
    "Kim Crawford": ("New Zealand", "Marlborough"),
    "Oyster Bay": ("New Zealand", "Marlborough"),
    "Villa Maria": ("New Zealand", "Various"),
    "Babich": ("New Zealand", "Various"),
    "Brancott Estate": ("New Zealand", "Marlborough"),
    "Matua": ("New Zealand", "Various"),

    # Australia
    "Penfolds": ("Australia", "South Australia"),
    "Wolf Blass": ("Australia", "South Australia"),
    "Yalumba": ("Australia", "South Australia"),
    "Jacob's Creek": ("Australia", "South Australia"),
    "Lindeman's": ("Australia", "Various"),
    "Yellow Tail": ("Australia", "Various"),
    "Rosemount": ("Australia", "Various"),
    "Wynns": ("Australia", "Coonawarra"),
    "d'Arenberg": ("Australia", "McLaren Vale"),
    "Torbreck": ("Australia", "Barossa Valley"),
    "Two Hands": ("Australia", "Barossa Valley"),
    "Henschke": ("Australia", "Eden Valley"),

    # Argentina
    "Trapiche": ("Argentina", "Mendoza"),
    "Catena": ("Argentina", "Mendoza"),
    "Zuccardi": ("Argentina", "Mendoza"),
    "Luigi Bosca": ("Argentina", "Mendoza"),
    "Norton": ("Argentina", "Mendoza"),
    "Susana Balbo": ("Argentina", "Mendoza"),
    "Pascual Toso": ("Argentina", "Mendoza"),

    # Chile
    "Concha y Toro": ("Chile", "Various"),
    "Santa Rita": ("Chile", "Various"),
    "Errázuriz": ("Chile", "Aconcagua"),
    "Montes": ("Chile", "Various"),
    "Carmen": ("Chile", "Various"),
    "Undurraga": ("Chile", "Various"),
    "Casillero del Diablo": ("Chile", "Various"),
    "Los Vascos": ("Chile", "Rapel Valley"),

    # South Africa
    "Kanonkop": ("South Africa", "Stellenbosch"),
    "Meerlust": ("South Africa", "Stellenbosch"),
    "Ken Forrester": ("South Africa", "Stellenbosch"),

    # Portugal
    "Niepoort": ("Portugal", "Douro"),
    "Esporão": ("Portugal", "Alentejo"),
    "Ramos Pinto": ("Portugal", "Douro"),
    "Graham's": ("Portugal", "Douro"),
    "Taylor Fladgate": ("Portugal", "Douro"),
    "Fonseca": ("Portugal", "Douro"),

    # US
    "Josh Cellars": ("USA", "California"),
    "Meiomi": ("USA", "California"),
    "La Crema": ("USA", "California"),
    "Kendall-Jackson": ("USA", "California"),
    "Bogle": ("USA", "California"),
    "Apothic": ("USA", "California"),
    "Dark Horse": ("USA", "California"),
    "Decoy": ("USA", "California"),
    "Coppola": ("USA", "California"),
    "Francis Ford Coppola": ("USA", "California"),
    "Stag's Leap": ("USA", "Napa Valley"),
    "Sterling": ("USA", "Napa Valley"),
}

# ── Main pass ────────────────────────────────────────────────────────────
c = conn.cursor()
c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL")
null_producers = c.fetchall()

updated = 0
still_null = 0

for row in null_producers:
    pid = row[0]
    name = row[1]
    country = None
    region = None

    # 1. Check known producers dict (exact and partial)
    for known_name, (kc, kr) in KNOWN_PRODUCERS.items():
        if name.lower() == known_name.lower() or known_name.lower() in name.lower():
            country, region = kc, kr
            break

    # 2. Name pattern inference
    if not country:
        country, region = infer_from_name(name)

    # 3. Importer-based inference
    if not country:
        country, region = infer_from_importer(pid)

    # 4. Update if found
    if country:
        conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                     (country, region, pid))
        updated += 1
    else:
        still_null += 1

conn.commit()

# Stats
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NULL")
remaining = c.fetchone()[0]

print(f"Producers with NULL country before: {len(null_producers)}")
print(f"Updated: {updated}")
print(f"Still NULL: {remaining}")

# Breakdown by country
print("\nCountry distribution (top 15):")
c.execute("SELECT producer_country, COUNT(*) FROM producers WHERE producer_country IS NOT NULL GROUP BY producer_country ORDER BY COUNT(*) DESC LIMIT 15")
for row in c.fetchall():
    print(f"  {row[1]:5d}  {row[0]}")

# Show remaining nulls
if remaining > 0 and remaining < 100:
    print(f"\nRemaining NULL producers ({remaining}):")
    c.execute("SELECT producer_name FROM producers WHERE producer_country IS NULL ORDER BY producer_name LIMIT 50")
    for row in c.fetchall():
        print(f"  {row[0]}")

conn.close()
