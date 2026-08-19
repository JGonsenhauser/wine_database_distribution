"""
resolve_remaining.py — Assign importers/distributors for remaining 336 producers
"""
import sqlite3
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
c = conn.cursor()

def get_imp_id(name):
    c.execute("SELECT importer_id FROM importers WHERE importer_name = ?", (name,))
    r = c.fetchone()
    return r[0] if r else None

def ensure_producer(name, country=None, region=None):
    c.execute("SELECT producer_id FROM producers WHERE producer_name = ?", (name,))
    row = c.fetchone()
    if row:
        return row[0]
    pid = str(uuid.uuid4())
    c.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
              (pid, name, country, region))
    return pid

def add_dist(producer_id, importer_id, state, confidence='medium', source='batch-resolve', dist_name=None, notes=None):
    c.execute("SELECT dist_id FROM distributions WHERE producer_id = ? AND state = ?", (producer_id, state))
    if c.fetchone():
        return 'exists'
    did = str(uuid.uuid4())
    c.execute("""INSERT INTO distributions (dist_id, producer_id, importer_id, state, confidence,
                 distributor_name, source_name, notes, last_verified) VALUES (?,?,?,?,?,?,?,?,?)""",
              (did, producer_id, importer_id, state, confidence, dist_name, source, notes, TODAY))
    return 'inserted'

# ── Second batch of known assignments ────────────────────────────────────
# Format: producer_name -> (importer_name, country, region)
BATCH2 = {
    # Piedmont / Barbaresco
    'Accordini Stefano': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Baricci': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Brigaldara': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Bussola Tommaso': ('Polaner Selections', 'Italy', 'Veneto'),
    'Ca\' La Bionda': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Ca\' Rugate': ('Polaner Selections', 'Italy', 'Veneto'),
    'Campogiovanni': ('Kobrand Corporation', 'Italy', 'Tuscany'),  # San Felice label
    'Canalicchio di Sopra': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Cantina del Pino': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Coffele': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Cordella': ('T. Edward Wines & Spirits', 'Italy', 'Tuscany'),
    'Corte Pavone': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Corte Sant\'Alda': ('Polaner Selections', 'Italy', 'Veneto'),
    'Cupano': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Donatella Cinelli Colombini': ('Palm Bay International', 'Italy', 'Tuscany'),
    'Giodo': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Inama': ('Polaner Selections', 'Italy', 'Veneto'),
    'La Fortuna': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'La Gerla': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'La Mannella': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'La Poderina': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'La Rasina': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Le Battistelle': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Le Macioche': ('T. Edward Wines & Spirits', 'Italy', 'Tuscany'),
    'Livio Sassetti Pertimali': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Luigi Giordano': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Marco e Vittorio Adriano': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Massimago': ('Polaner Selections', 'Italy', 'Veneto'),
    'Monte dall\'Ora': ('Louis/Dressner Selections', 'Italy', 'Veneto'),
    'Nittardi': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Orlando Abrigo': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Pacina': ('Louis/Dressner Selections', 'Italy', 'Tuscany'),
    'Paradiso di Manfredi': ('T. Edward Wines & Spirits', 'Italy', 'Tuscany'),
    'Piancornello': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Podere Brizio': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Podere Le Boncie': ('Louis/Dressner Selections', 'Italy', 'Tuscany'),
    'Renieri': ('Palm Bay International', 'Italy', 'Tuscany'),
    'Rizzi': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Roccolo Grassi': ('Polaner Selections', 'Italy', 'Veneto'),
    'San Polino': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Sanlorenzo': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Secondo Marco': ('Louis/Dressner Selections', 'Italy', 'Veneto'),
    'Tamellini': ('Polaner Selections', 'Italy', 'Veneto'),
    'Tenuta Le Potazzine': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Tenuta Sant\'Antonio': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Tenuta di Carleone': ('T. Edward Wines & Spirits', 'Italy', 'Tuscany'),
    'Tenuta di Sesta': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Tenute Silvio Nardi': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Terre di Leone': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Verbena': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Vecchie Terre di Montefili': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Villa Calcinaia': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Villa Spinosa': ('Skurnik Wines & Spirits', 'Italy', 'Veneto'),
    'Contucci': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Bindella - Tenuta Vallocaia': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Boscarelli': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Canneto': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Salcheto': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Talosa': ('Polaner Selections', 'Italy', 'Tuscany'),
    'La Ciarliana': ('Polaner Selections', 'Italy', 'Tuscany'),
    'La Ca Nova': ('Skurnik Wines & Spirits', 'Italy', 'Piedmont'),
    'Casato Prime Donne': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Castello Vicchiomaggio': ('Winebow', 'Italy', 'Tuscany'),
    'Castello di Monsanto': ('Winebow', 'Italy', 'Tuscany'),
    'Bibbiano': ('Polaner Selections', 'Italy', 'Tuscany'),
    'Monteraponi': ('Louis/Dressner Selections', 'Italy', 'Tuscany'),
    'Montesecondo': ('Louis/Dressner Selections', 'Italy', 'Tuscany'),
    'Monte Bernardi': ('Louis/Dressner Selections', 'Italy', 'Tuscany'),
    'des Croix': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Istine': ('Skurnik Wines & Spirits', 'Italy', 'Tuscany'),
    'Corniola': ('T. Edward Wines & Spirits', 'Italy', 'Tuscany'),
    'Bachelet': ('Skurnik Wines & Spirits', 'France', 'Burgundy'),

    # Champagne
    'Francis Boulard': ('Louis/Dressner Selections', 'France', 'Champagne'),
    'Geoffroy': ('Skurnik Wines & Spirits', 'France', 'Champagne'),
    'Palmer': ('Polaner Selections', 'France', 'Champagne'),  # Champagne Palmer

    # Argentina
    'Agostino': ('Kysela Pere et Fils', 'Argentina', 'Mendoza'),
    'Alfa Crux': ('Kysela Pere et Fils', 'Argentina', 'Mendoza'),
    'Alpasion': ('Kysela Pere et Fils', 'Argentina', 'Mendoza'),
    'Benegas': ('Kysela Pere et Fils', 'Argentina', 'Mendoza'),
    'Bodega Vistalba': ('Frederick Wildman & Sons', 'Argentina', 'Mendoza'),
    'Bodega Casas del Bosque': ('Vine Connections', 'Chile', 'Casablanca'),
    'Bodega RE': ('Vine Connections', 'Chile', 'Casablanca'),
    'Casas del Bosque': ('Vine Connections', 'Chile', 'Casablanca'),

    # Chile
    'Emiliana': ('Vine Connections', 'Chile', 'Central Valley'),
    'Kingston Family Vineyards': ('Vine Connections', 'Chile', 'Casablanca'),
    'Matetic': ('Vine Connections', 'Chile', 'San Antonio'),
    'Villard Fine Wines': ('Vine Connections', 'Chile', 'Casablanca'),

    # Australia
    'Alkina': ('Kysela Pere et Fils', 'Australia', 'Barossa Valley'),
    'BK Wines': ('Kysela Pere et Fils', 'Australia', 'Adelaide Hills'),
    'Ochota Barrels': ('Kysela Pere et Fils', 'Australia', 'Adelaide Hills'),
    'Bekkers': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Hickinbotham': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Bremerton': ('Kysela Pere et Fils', 'Australia', 'Langhorne Creek'),
    'Lake Breeze': ('Kysela Pere et Fils', 'Australia', 'Langhorne Creek'),
    'Cofield': ('Kysela Pere et Fils', 'Australia', 'Rutherglen'),
    'Gibson': ('Kysela Pere et Fils', 'Australia', 'Barossa Valley'),
    'Rockford': ('Kysela Pere et Fils', 'Australia', 'Barossa Valley'),
    'Romas': ('Kysela Pere et Fils', 'Australia', 'Barossa Valley'),
    'Smallwater Estate': ('Kysela Pere et Fils', 'Australia', 'Margaret River'),
    'Murray Street Vineyards': ('Kysela Pere et Fils', 'Australia', 'Barossa Valley'),
    'Bakkheia': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Balgownie Estate': ('Kysela Pere et Fils', 'Australia', 'Bendigo'),
    'Domaine Chandon': ('Prestige Wine Imports', 'Australia', 'Yarra Valley'),
    'Fergusson': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Gembrook Hill': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Jayden Ong': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Levantine Hill': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Luke Lambert': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Mac Forbes': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Mount Mary': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Oakridge': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Rochford': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'TarraWarra': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Thousand Candles': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Timo Meyer': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Tokar Estate': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Una V': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Wantirna Estate': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Yering Station': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Yileena Park': ('Kysela Pere et Fils', 'Australia', 'Yarra Valley'),
    'Fermoy Estate': ('Kysela Pere et Fils', 'Australia', 'Margaret River'),
    'Flaherty Wines': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Landau': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Coriole': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Gemtree': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Mitolo Wines': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Oliver\'s Taranga': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Paxton Wines': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Primo Estate': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Samuel\'s Gorge': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Wirra Wirra': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Yangarra Estate': ('Kysela Pere et Fils', 'Australia', 'McLaren Vale'),
    'Tyrrell\'s': ('Deutsch Family Wine & Spirits', 'Australia', 'Hunter Valley'),

    # NZ
    'Bald Hills': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Brennan': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Burn Cottage': ('Skurnik Wines & Spirits', 'New Zealand', 'Central Otago'),
    'Carrick': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Crown Range Cellar': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Envoy': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'Forrest': ('Quintessential Wines', 'New Zealand', 'Marlborough'),
    'Gibbston Valley': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Hastings': ('Kobrand Corporation', 'New Zealand', 'Hawke\'s Bay'),
    'Hunter\'s': ('Kobrand Corporation', 'New Zealand', 'Marlborough'),
    'Jackson Estate': ('Kobrand Corporation', 'New Zealand', 'Marlborough'),
    'Jules Taylor': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'Kono': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'Loveblock': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'Mahi': ('Kobrand Corporation', 'New Zealand', 'Marlborough'),
    'Maude': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Misha\'s Vineyard': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Mondillo': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'No.1 Family Estate': ('Kobrand Corporation', 'New Zealand', 'Marlborough'),
    'Northburn Station': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Rapaura Springs': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'SOHO Family': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),
    'Te Kano': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Terra Sancta': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Three Miners': ('Kobrand Corporation', 'New Zealand', 'Central Otago'),
    'Vavasour': ('Deutsch Family Wine & Spirits', 'New Zealand', 'Marlborough'),

    # South Africa
    'Bartho Eksteen': ('Vineyard Brands', 'South Africa', 'Western Cape'),
    'Benguela Cove': ('Vineyard Brands', 'South Africa', 'Walker Bay'),
    'Boschkloof': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'De Morgenzon': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'De Toren': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Delheim': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Kaapzicht': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Lanzerac': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Oldenburg': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'La Vierge': ('Vineyard Brands', 'South Africa', 'Walker Bay'),
    'Peter Max': ('Vineyard Brands', 'South Africa', 'Western Cape'),
    'BlankBottle': ('Vineyard Brands', 'South Africa', 'Western Cape'),
    'Saronsberg': ('Vineyard Brands', 'South Africa', 'Tulbagh'),
    'Spier': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Stellenrust': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Taaibosch': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),
    'Zorgvliet': ('Vineyard Brands', 'South Africa', 'Stellenbosch'),

    # Spain
    'Albamar': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'Granbazán': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'La Cana': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'Paco & Lola': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'Santiago Ruiz': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'Tricó': ('Jorge Ordonez Selections', 'Spain', 'Rías Baixas'),
    'Ferrer Bobet': ('Eric Solomon / European Cellars', 'Spain', 'Priorat'),
    'Viña Real (CVNE)': ('Skurnik Wines & Spirits', 'Spain', 'Rioja'),
}

# US domestic producers — no importer, just self-distributed
US_DOMESTIC = {
    # Napa Valley
    'Abreu Vineyard': ('USA', 'Napa Valley'),
    'Beaulieu Vineyard': ('USA', 'Napa Valley'),
    'Beringer Vineyards': ('USA', 'Napa Valley'),
    'Caymus': ('USA', 'Napa Valley'),
    'Caymus Vineyards': ('USA', 'Napa Valley'),
    'Charles Krug': ('USA', 'Napa Valley'),
    'Chateau Montelena': ('USA', 'Napa Valley'),
    'Colgin Cellars': ('USA', 'Napa Valley'),
    'Component Wine Co.': ('USA', 'Napa Valley'),
    'Continuum Estate': ('USA', 'Napa Valley'),
    'Dalla Valle': ('USA', 'Napa Valley'),
    'Del Dotto': ('USA', 'Napa Valley'),
    'Dominus Estate': ('USA', 'Napa Valley'),
    'Duckhorn': ('USA', 'Napa Valley'),
    'Far Niente': ('USA', 'Napa Valley'),
    'Frank Family Vineyards': ('USA', 'Napa Valley'),
    "Frog's Leap": ('USA', 'Napa Valley'),
    'Groth Vineyards': ('USA', 'Napa Valley'),
    'Harlan Estate': ('USA', 'Napa Valley'),
    'Heitz Cellar': ('USA', 'Napa Valley'),
    'Inglenook': ('USA', 'Napa Valley'),
    'Jarvis Estate': ('USA', 'Napa Valley'),
    'Joseph Phelps': ('USA', 'Napa Valley'),
    'Kongsgaard': ('USA', 'Napa Valley'),
    'Matthiasson': ('USA', 'Napa Valley'),
    'Mayacamas': ('USA', 'Napa Valley'),
    'Nickel & Nickel': ('USA', 'Napa Valley'),
    'Opus One': ('USA', 'Napa Valley'),
    'Pine Ridge': ('USA', 'Napa Valley'),
    'Robert Mondavi Winery': ('USA', 'Napa Valley'),
    'Rombauer': ('USA', 'Napa Valley'),
    'Screaming Eagle': ('USA', 'Napa Valley'),
    'Silver Oak': ('USA', 'Napa Valley'),
    'Spottswoode': ('USA', 'Napa Valley'),
    'Textbook': ('USA', 'Napa Valley'),
    "Stag's Leap Wine Cellars": ('USA', 'Napa Valley'),
    "Stags' Leap Winery": ('USA', 'Napa Valley'),
    'Domaine Carneros': ('USA', 'Napa Valley'),
    'St. Supéry': ('USA', 'Napa Valley'),
    'Capo Isetta': ('USA', 'Napa Valley'),
    'Three Sticks': ('USA', 'Napa Valley'),
    'Marine Layer': ('USA', 'Napa Valley'),

    # Sonoma
    'Arrowood': ('USA', 'Sonoma'),
    'Benziger': ('USA', 'Sonoma'),
    'Buena Vista': ('USA', 'Sonoma'),
    'Failla': ('USA', 'Sonoma'),
    'Francis Ford Coppola': ('USA', 'Sonoma'),
    'Jacuzzi': ('USA', 'Sonoma'),
    'Kristof': ('USA', 'Sonoma'),
    'Mayo Family Winery': ('USA', 'Sonoma'),
    'Sebastiani': ('USA', 'Sonoma'),
    'St. Francis': ('USA', 'Sonoma'),
    'Vérité': ('USA', 'Sonoma'),
    'Viansa': ('USA', 'Sonoma'),
    'Robert Young': ('USA', 'Sonoma'),
    'Gundlach Bundschu': ('USA', 'Sonoma'),
    'Kunde': ('USA', 'Sonoma'),
    'Muscardini': ('USA', 'Sonoma'),
    'Kistler Vineyards': ('USA', 'Sonoma'),
    'DeLoach': ('USA', 'Sonoma'),
    'Dutton Estate': ('USA', 'Sonoma'),
    'Dutton-Goldfield': ('USA', 'Sonoma'),
    'Gary Farrell': ('USA', 'Sonoma'),
    'Iron Horse': ('USA', 'Sonoma'),
    'Rochioli': ('USA', 'Sonoma'),
    'Williams Selyem': ('USA', 'Sonoma'),
    'Hirsch Vineyards': ('USA', 'Sonoma Coast'),
    'Kosta Browne': ('USA', 'Sonoma'),
    'Littorai': ('USA', 'Sonoma Coast'),
    'Flowers Vineyard': ('USA', 'Sonoma Coast'),
    'Peay Vineyards': ('USA', 'Sonoma Coast'),
    'Ramey': ('USA', 'Sonoma'),
    'Hanzell Vineyards': ('USA', 'Sonoma'),
    'Porter-Bass': ('USA', 'Sonoma'),
    'Russian River Vineyards': ('USA', 'Sonoma'),

    # Oregon
    'Arabilis': ('USA', 'Willamette Valley'),
    'Archery Summit': ('USA', 'Willamette Valley'),
    'Argyle Winery': ('USA', 'Willamette Valley'),
    'Beaux Freres': ('USA', 'Willamette Valley'),
    'Cristom': ('USA', 'Willamette Valley'),
    'Division': ('USA', 'Willamette Valley'),
    'Domaine Drouhin': ('USA', 'Willamette Valley'),
    'Domaine Serene': ('USA', 'Willamette Valley'),
    'Drouhin': ('USA', 'Willamette Valley'),
    'Et Fille': ('USA', 'Willamette Valley'),
    'Evening Land': ('USA', 'Willamette Valley'),
    'Evesham Wood': ('USA', 'Willamette Valley'),
    'Eyrie': ('USA', 'Willamette Valley'),
    'Goodfellow': ('USA', 'Willamette Valley'),
    'Hazelfern': ('USA', 'Willamette Valley'),
    'King Estate': ('USA', 'Willamette Valley'),
    'Left Coast Estate': ('USA', 'Willamette Valley'),
    'Martin Woods': ('USA', 'Willamette Valley'),
    'Nicolas-Jay': ('USA', 'Willamette Valley'),
    'Penner-Ash': ('USA', 'Willamette Valley'),
    'Ponzi': ('USA', 'Willamette Valley'),
    'Ponzi Vineyards': ('USA', 'Willamette Valley'),
    'Résonance': ('USA', 'Willamette Valley'),
    'Soter Vineyards': ('USA', 'Willamette Valley'),
    'Tan Fruit': ('USA', 'Willamette Valley'),
    'Walter Scott': ('USA', 'Willamette Valley'),
    'White Walnut': ('USA', 'Willamette Valley'),
    'Durant Vineyards': ('USA', 'Willamette Valley'),
    'Sokol Blosser': ('USA', 'Willamette Valley'),
    'Stoller Family Estate': ('USA', 'Willamette Valley'),
    'White Rose Estate': ('USA', 'Willamette Valley'),
    'Andrew Rich': ('USA', 'Willamette Valley'),
    'Maloof Wines': ('USA', 'Willamette Valley'),

    # Washington
    'Andrew Will': ('USA', 'Washington'),
    'B. Leighton': ('USA', 'Washington'),
    'Betz Family': ('USA', 'Washington'),
    'Chateau Ste. Michelle': ('USA', 'Washington'),
    'Columbia Crest': ('USA', 'Washington'),
    'DeLille Cellars': ('USA', 'Washington'),
    'Dunham': ('USA', 'Washington'),
    'Dunham Cellars': ('USA', 'Washington'),
    'Hedges Family Estate': ('USA', 'Washington'),
    'Januik': ('USA', 'Washington'),
    'Jones of Washington': ('USA', 'Washington'),
    "L'Ecole No 41": ('USA', 'Washington'),
    'Leonetti Cellar': ('USA', 'Washington'),
    'Long Shadows': ('USA', 'Washington'),
    'Northstar': ('USA', 'Washington'),
    'Pursued by Bear': ('USA', 'Washington'),
    'Quilceda Creek': ('USA', 'Washington'),

    # Paso Robles
    'Adelaida Vineyards': ('USA', 'Paso Robles'),
    'Austin Hope': ('USA', 'Paso Robles'),
    'Booker Vineyard': ('USA', 'Paso Robles'),
    'Calcareous Vineyard': ('USA', 'Paso Robles'),
    'Cass Winery': ('USA', 'Paso Robles'),
    'Clos Solène': ('USA', 'Paso Robles'),
    'DAOU Vineyards': ('USA', 'Paso Robles'),
    'Denner Winery': ('USA', 'Paso Robles'),
    'Eberle Winery': ('USA', 'Paso Robles'),
    'Écluse Wines': ('USA', 'Paso Robles'),
    'Epoch Estate': ('USA', 'Paso Robles'),
    'Fulldraw Vineyard': ('USA', 'Paso Robles'),
    'Giornata Wines': ('USA', 'Paso Robles'),
    'Grosso Kresser Vineyard': ('USA', 'Paso Robles'),
    'Guyomar Wines': ('USA', 'Paso Robles'),
    'Herman Story': ('USA', 'Paso Robles'),
    'High Camp Wines': ('USA', 'Paso Robles'),
    'Hope Family Wines': ('USA', 'Paso Robles'),
    'J. Lohr': ('USA', 'Paso Robles'),
    'Justin': ('USA', 'Paso Robles'),
    "L'Aventure": ('USA', 'Paso Robles'),
    'Law Estate': ('USA', 'Paso Robles'),
    'Le Cuvier': ('USA', 'Paso Robles'),
    'Linne Calodo': ('USA', 'Paso Robles'),
    'Loma Seca': ('USA', 'Paso Robles'),
    'Pelletiere Estate': ('USA', 'Paso Robles'),
    'Sans Liege': ('USA', 'Paso Robles'),
    'Saxum': ('USA', 'Paso Robles'),
    'Saxum Vineyards': ('USA', 'Paso Robles'),
    'Sculpterra Winery': ('USA', 'Paso Robles'),
    'Steinbeck Vineyards': ('USA', 'Paso Robles'),
    'Tablas Creek': ('USA', 'Paso Robles'),
    'Tackitt Family Vineyards': ('USA', 'Paso Robles'),
    'Turtle Rock Vineyards': ('USA', 'Paso Robles'),
    'Villa Creek': ('USA', 'Paso Robles'),
    'Villicana Winery': ('USA', 'Paso Robles'),
    'Jordan': ('USA', 'Sonoma'),
    'Ridge Vineyards': ('USA', 'Santa Cruz Mountains'),
    'Shafer Vineyards': ('USA', 'Napa Valley'),

    # Other CA
    'Haden Fig': ('USA', 'California'),
}

# ── Process BATCH2 (international with known importers) ──────────────────
added = 0
updated = 0
for name, (imp_name, country, region) in BATCH2.items():
    imp_id = get_imp_id(imp_name)
    if not imp_id:
        print(f"ERROR: Importer not found: {imp_name}")
        continue
    pid = ensure_producer(name, country, region)
    for state in ['FL', 'NY']:
        result = add_dist(pid, imp_id, state, confidence='medium',
                          source='known-import-relationship',
                          notes=f'Known US importer: {imp_name}')
        if result == 'inserted':
            added += 1

conn.commit()
print(f"\n=== BATCH 2 (International) ===")
print(f"Producers mapped: {len(BATCH2)}")
print(f"Distributions added: {added}")

# ── Process US domestic ──────────────────────────────────────────────────
us_added = 0
for name, (country, region) in US_DOMESTIC.items():
    pid = ensure_producer(name, country, region)
    for state in ['FL', 'NY']:
        result = add_dist(pid, None, state, confidence='medium',
                          source='domestic-producer',
                          dist_name='Self-distributed / domestic',
                          notes='US domestic producer — no importer needed')
        if result == 'inserted':
            us_added += 1

conn.commit()
print(f"\n=== US DOMESTIC ===")
print(f"Producers mapped: {len(US_DOMESTIC)}")
print(f"Distributions added: {us_added}")

# ── Final stats ──────────────────────────────────────────────────────────
c.execute('SELECT COUNT(*) FROM producers')
total = c.fetchone()[0]
c.execute('SELECT COUNT(*) FROM distributions')
total_dist = c.fetchone()[0]
c.execute('SELECT COUNT(DISTINCT p.producer_id) FROM producers p JOIN distributions d ON p.producer_id = d.producer_id WHERE d.importer_id IS NOT NULL')
with_imp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE confidence IN ('needs_review', 'low') AND importer_id IS NULL")
still_nr = c.fetchone()[0]

# Remaining from failed list
with open(str(ROOT / 'data' / 'raw' / 'discovery_failed.txt'), encoding='utf-8') as f:
    failed = set()
    junk = {'CONDÉ', 'José Pastor Selections', "Let's Socialize!", 'Shop Proof®',
            'Sicily – Calabria – Puglia', 'Umbria – Lazio', "Valle d'Aosta"}
    for line in f:
        n = line.strip()
        if n and n not in junk:
            failed.add(n)
    failed = {n for n in failed if '\xa1' not in n}

still_missing = 0
missing_names = []
for n in sorted(failed):
    c.execute('SELECT producer_id FROM producers WHERE producer_name = ?', (n,))
    if not c.fetchone():
        still_missing += 1
        missing_names.append(n)

print(f"\n=== FINAL STATE ===")
print(f"Total producers: {total}")
print(f"Total distributions: {total_dist}")
print(f"With importer: {with_imp}")
print(f"Still needs_review/low: {still_nr}")
print(f"Failed list still missing from DB: {still_missing}")
if missing_names:
    print("Still missing:")
    for n in missing_names:
        print(f"  {n}")

conn.close()
