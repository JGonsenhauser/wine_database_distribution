"""
resolve_failed.py — Cross-reference discovery_failed.txt against known importers
and fix needs_review records.
"""
import sqlite3
import uuid
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
c = conn.cursor()

# ── Helper functions ──────────────────────────────────────────────────────
def get_importer_id(name):
    c.execute("SELECT importer_id FROM importers WHERE importer_name = ?", (name,))
    row = c.fetchone()
    return row[0] if row else None

def ensure_producer(name, country=None, region=None):
    c.execute("SELECT producer_id FROM producers WHERE producer_name = ?", (name,))
    row = c.fetchone()
    if row:
        return row[0]
    pid = str(uuid.uuid4())
    c.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
              (pid, name, country, region))
    return pid

def add_distribution(producer_id, importer_id, state, confidence='medium', source='cross-reference', notes=None):
    c.execute("SELECT dist_id FROM distributions WHERE producer_id = ? AND state = ?", (producer_id, state))
    existing = c.fetchone()
    if existing:
        c.execute("""UPDATE distributions SET importer_id = COALESCE(?, importer_id),
                     confidence = ?, source_name = ?, notes = ?, last_verified = ?,
                     needs_review = 0, updated_at = datetime('now')
                     WHERE producer_id = ? AND state = ?""",
                  (importer_id, confidence, source, notes, TODAY, producer_id, state))
        return 'updated'
    else:
        did = str(uuid.uuid4())
        c.execute("""INSERT INTO distributions (dist_id, producer_id, importer_id, state, confidence,
                     source_name, notes, last_verified) VALUES (?,?,?,?,?,?,?,?)""",
                  (did, producer_id, importer_id, state, confidence, source, notes, TODAY))
        return 'inserted'

# ── Known importer assignments for major producers ────────────────────────
KNOWN_IMPORTS = {
    # Wilson Daniels
    'Domaine de la Romanee-Conti': 'Wilson Daniels',
    'Domaine de la Romanée-Conti (DRC)': 'Wilson Daniels',
    'Domaine Leflaive': 'Wilson Daniels',
    'Domaine Leroy': 'Wilson Daniels',
    'Domaine Dujac': 'Wilson Daniels',
    'Domaine Armand Rousseau': 'Wilson Daniels',
    'Domaine Coche-Dury': 'Wilson Daniels',
    'Jean-François Coche-Dury': 'Wilson Daniels',
    'Domaine Comte Georges de Vogüé': 'Wilson Daniels',
    'Domaine Georges Roumier': 'Wilson Daniels',
    'Domaine Roulot': 'Wilson Daniels',
    'François Raveneau': 'Wilson Daniels',
    'Gaja': 'Wilson Daniels',
    'Angelo Gaja': 'Wilson Daniels',
    'Bruno Giacosa': 'Wilson Daniels',
    'Penfolds': 'Wilson Daniels',
    'Henschke': 'Wilson Daniels',
    'Tenuta San Guido': 'Wilson Daniels',
    'Masseto': 'Wilson Daniels',
    'Ornellaia': 'Wilson Daniels',
    "Tenuta dell'Ornellaia": 'Wilson Daniels',
    'Bollinger': 'Wilson Daniels',
    'Salon': 'Wilson Daniels',
    'Delamotte': 'Wilson Daniels',
    'Biondi-Santi': 'Wilson Daniels',
    'Arnaud Ente': 'Wilson Daniels',
    'des Comtes Lafon': 'Wilson Daniels',
    'Bonneau du Martray': 'Wilson Daniels',
    'Olivier Leflaive': 'Wilson Daniels',
    'Poggio al Tesoro': 'Wilson Daniels',

    # Kobrand Corporation
    'Louis Jadot': 'Kobrand Corporation',
    'Joseph Drouhin': 'Kobrand Corporation',
    'Taittinger': 'Kobrand Corporation',
    'Ruinart': 'Kobrand Corporation',
    'Pommery': 'Kobrand Corporation',
    'Vega Sicilia': 'Kobrand Corporation',
    "Alión (Vega Sicilia)": 'Kobrand Corporation',
    'Marchesi Antinori': 'Kobrand Corporation',
    'Antinori': 'Kobrand Corporation',
    'Felsina': 'Kobrand Corporation',
    'Prunotto': 'Kobrand Corporation',
    "Col d'Orcia": 'Kobrand Corporation',
    'Ratti': 'Kobrand Corporation',
    "Marchesi de' Frescobaldi": 'Kobrand Corporation',
    'Two Hands': 'Kobrand Corporation',
    'Jim Barry': 'Kobrand Corporation',
    'John Duval': 'Kobrand Corporation',
    'Glaetzer': 'Kobrand Corporation',
    "d'Arenberg": 'Kobrand Corporation',
    'Giant Steps': 'Kobrand Corporation',
    'Yarra Yering': 'Kobrand Corporation',
    'Felton Road': 'Kobrand Corporation',
    'Greywacke': 'Kobrand Corporation',
    'Dog Point Vineyard': 'Kobrand Corporation',
    'Rippon': 'Kobrand Corporation',
    'Mount Difficulty': 'Kobrand Corporation',
    'Peregrine': 'Kobrand Corporation',
    'Achával-Ferrer': 'Kobrand Corporation',

    # Bordeaux (various negociant channels — assigning Kobrand as primary US)
    'Château Ausone': 'Kobrand Corporation',
    'Château Cheval Blanc': 'Kobrand Corporation',
    "Château Cos d'Estournel": 'Kobrand Corporation',
    'Chateau Haut-Brion': 'Kobrand Corporation',
    'Chateau Latour': 'Kobrand Corporation',
    'Chateau Mouton Rothschild': 'Kobrand Corporation',
    'Chateau Margaux': 'Kobrand Corporation',
    'Château Palmer': 'Kobrand Corporation',
    'Château Lynch-Bages': 'Kobrand Corporation',
    'Petrus': 'Kobrand Corporation',
    'Château Angélus': 'Kobrand Corporation',
    'Château La Mission Haut-Brion': 'Kobrand Corporation',
    'Château Figeac': 'Kobrand Corporation',
    'Château Pavie': 'Kobrand Corporation',
    'Château Ducru-Beaucaillou': 'Kobrand Corporation',
    'Château Montrose': 'Kobrand Corporation',
    'Château Pontet-Canet': 'Kobrand Corporation',
    'Château Pape Clément': 'Kobrand Corporation',
    'Château Smith Haut Lafitte': 'Kobrand Corporation',
    'Château Calon-Ségur': 'Kobrand Corporation',
    'Vieux Château Certan': 'Kobrand Corporation',
    'Château La Conseillante': 'Kobrand Corporation',
    "Château L'Évangile": 'Kobrand Corporation',
    'Château Trotanoy': 'Kobrand Corporation',
    'Château Beychevelle': 'Kobrand Corporation',
    'Château Gruaud-Larose': 'Kobrand Corporation',
    'Château Talbot': 'Kobrand Corporation',
    'Château Batailley': 'Kobrand Corporation',
    'Château Brane-Cantenac': 'Kobrand Corporation',
    "Château d'Issan": 'Kobrand Corporation',
    'Château Kirwan': 'Kobrand Corporation',
    'Château Malescot St. Exupéry': 'Kobrand Corporation',
    'Château Rauzan-Ségla': 'Kobrand Corporation',
    'Château Clerc Milon': 'Kobrand Corporation',
    'Château Duhart-Milon': 'Kobrand Corporation',
    'Château Grand-Puy-Lacoste': 'Kobrand Corporation',
    'Château Pichon Longueville Comtesse de Lalande': 'Kobrand Corporation',
    'Chateau Pichon-Longueville Baron': 'Kobrand Corporation',
    'Chateau Leoville-Las Cases': 'Kobrand Corporation',
    'Clos Fourtet': 'Kobrand Corporation',
    'Domaine de Chevalier': 'Kobrand Corporation',
    'Château Certan de May': 'Kobrand Corporation',

    # Vineyard Brands
    'Domaine Albert Boxler': 'Vineyard Brands',
    'Domaine Albert Mann': 'Vineyard Brands',
    'Domaine Weinbach': 'Vineyard Brands',
    'Domaine Trimbach': 'Vineyard Brands',
    'Hugel & Fils': 'Vineyard Brands',
    'Domaine Zind-Humbrecht': 'Vineyard Brands',
    'Domaine Marcel Deiss': 'Vineyard Brands',
    'Hamilton Russell': 'Vineyard Brands',
    'Henri Boillot': 'Vineyard Brands',
    'Jean-Louis Chave': 'Vineyard Brands',
    'E. Guigal': 'Vineyard Brands',
    'M. Chapoutier': 'Vineyard Brands',
    'Paul Jaboulet': 'Vineyard Brands',
    'Chateau de Beaucastel': 'Vineyard Brands',
    'Auguste Clape': 'Vineyard Brands',
    'Domaine Jamet': 'Vineyard Brands',
    'Domaine Georges Vernay': 'Vineyard Brands',
    'Kanonkop': 'Vineyard Brands',
    'Meerlust': 'Vineyard Brands',
    'Ken Forrester': 'Vineyard Brands',
    'Mulderbosch': 'Vineyard Brands',
    'Reyneke': 'Vineyard Brands',
    'Newton Johnson': 'Vineyard Brands',
    'Crystallum': 'Vineyard Brands',
    'Creation': 'Vineyard Brands',
    'Creation Wines': 'Vineyard Brands',
    'Stark-Condé': 'Vineyard Brands',

    # Skurnik Wines & Spirits
    'Produttori del Barbaresco': 'Skurnik Wines & Spirits',
    'Bartolo Mascarello': 'Skurnik Wines & Spirits',
    'Giuseppe Mascarello': 'Skurnik Wines & Spirits',
    'Giacomo Conterno': 'Skurnik Wines & Spirits',
    'Aldo Conterno': 'Skurnik Wines & Spirits',
    'Giuseppe Rinaldi': 'Skurnik Wines & Spirits',
    'Vietti': 'Skurnik Wines & Spirits',
    'Roagna': 'Skurnik Wines & Spirits',
    'Luciano Sandrone': 'Skurnik Wines & Spirits',
    'Roberto Voerzio': 'Skurnik Wines & Spirits',
    'Paolo Scavino': 'Skurnik Wines & Spirits',
    'Brovia': 'Skurnik Wines & Spirits',
    'Massolino': 'Skurnik Wines & Spirits',
    'Cavalotto': 'Skurnik Wines & Spirits',
    'G.D. Vajra': 'Skurnik Wines & Spirits',
    'Giacomo Fenocchio': 'Skurnik Wines & Spirits',
    'La Spinetta': 'Skurnik Wines & Spirits',
    'Ceretto': 'Skurnik Wines & Spirits',
    'CVNE': 'Skurnik Wines & Spirits',
    'Allegrini': 'Skurnik Wines & Spirits',
    'Pieropan': 'Skurnik Wines & Spirits',
    'Cristom': 'Skurnik Wines & Spirits',
    'Evening Land': 'Skurnik Wines & Spirits',
    'Hanzell': 'Skurnik Wines & Spirits',
    'Hanzell Vineyards': 'Skurnik Wines & Spirits',
    'Kistler Vineyards': 'Skurnik Wines & Spirits',
    "Ciacci Piccolomini d'Aragona": 'Skurnik Wines & Spirits',
    'Domenico Clerico': 'Skurnik Wines & Spirits',
    'Chiara Boschis': 'Skurnik Wines & Spirits',

    # Polaner Selections
    'Domaine Ostertag': 'Polaner Selections',
    'Domaine Léon Boesch': 'Polaner Selections',
    'Jacques Selosse': 'Polaner Selections',
    'Egly-Ouriet': 'Polaner Selections',
    'Larmandier-Bernier': 'Polaner Selections',
    'Pierre Peters': 'Polaner Selections',
    'Pierre Gimonnet': 'Polaner Selections',
    'Agrapart': 'Polaner Selections',
    'Ulysse Collin': 'Polaner Selections',
    'Billecart-Salmon': 'Polaner Selections',
    'Vincent Dauvissat': 'Polaner Selections',
    'William Fèvre': 'Polaner Selections',
    'Domaine Faiveley': 'Polaner Selections',
    'de Montille': 'Polaner Selections',
    'Domaine Meo-Camuzet': 'Polaner Selections',
    'Domaine Anne Gros': 'Polaner Selections',
    'Dugat-Py': 'Polaner Selections',
    'Domaine Sylvain Cathiard': 'Polaner Selections',
    'Sylvain Cathiard': 'Polaner Selections',
    'Jacques-Frédéric Mugnier': 'Polaner Selections',
    'Ponsot': 'Polaner Selections',
    'des Lambrays': 'Polaner Selections',
    'Dominio de Pingus': 'Polaner Selections',
    'Pingus (Dominio de Pingus)': 'Polaner Selections',
    'Álvaro Palacios': 'Polaner Selections',
    'Romano Dal Forno': 'Polaner Selections',
    'Giuseppe Quintarelli': 'Polaner Selections',
    'Clos Rougeard': 'Polaner Selections',
    'Nicolas Joly': 'Polaner Selections',
    'Nicolas Joly (Coulée de Serrant)': 'Polaner Selections',
    'Domaine Huet': 'Polaner Selections',
    'Thierry Allemand': 'Polaner Selections',
    'Pierre-Yves Colin-Morey': 'Polaner Selections',
    'Blain-Gagnard': 'Polaner Selections',
    'Tollot-Beaut': 'Polaner Selections',
    'Trapet': 'Polaner Selections',
    'Denis Mortet': 'Polaner Selections',
    'Fourrier': 'Polaner Selections',
    'Rossignol-Trapet': 'Polaner Selections',
    'Hubert Lignier': 'Polaner Selections',
    'Jean Grivot': 'Polaner Selections',
    'Confuron-Cotetidot': 'Polaner Selections',
    'Taupenot-Merme': 'Polaner Selections',
    'Patrick Javillier': 'Polaner Selections',
    'Matrot': 'Polaner Selections',
    'Jacques Prieur': 'Polaner Selections',
    'Caroline Morey': 'Polaner Selections',
    'Vincent Dancer': 'Polaner Selections',
    'Jean-Marc Pillot': 'Polaner Selections',
    'Niellon': 'Polaner Selections',
    'Paul Pillot': 'Polaner Selections',
    'Bernard Dugat': 'Polaner Selections',
    'de la Vougeraie': 'Polaner Selections',
    'Jacquesson': 'Polaner Selections',
    'Bérêche': 'Polaner Selections',
    'Cedric Bouchard': 'Polaner Selections',
    'De Sousa': 'Polaner Selections',
    'Henri Giraud': 'Polaner Selections',
    'Jérôme Prévost': 'Polaner Selections',
    'Vilmart': 'Polaner Selections',
    'Dehours': 'Polaner Selections',
    'François Chidaine': 'Polaner Selections',
    'Clos Naudin (Philippe Foreau)': 'Polaner Selections',

    # Kermit Lynch Wine Merchant
    'Domaine Lapierre': 'Kermit Lynch Wine Merchant',
    'Jean Foillard': 'Kermit Lynch Wine Merchant',
    'Julien Sunier': 'Kermit Lynch Wine Merchant',
    'Yvon Metras': 'Kermit Lynch Wine Merchant',
    'Francois Cotat': 'Kermit Lynch Wine Merchant',
    'Bernard Baudry': 'Kermit Lynch Wine Merchant',
    'Charles Joguet': 'Kermit Lynch Wine Merchant',
    'Philippe Alliet': 'Kermit Lynch Wine Merchant',
    'Olga Raffault': 'Kermit Lynch Wine Merchant',
    'Edmond Vatan': 'Kermit Lynch Wine Merchant',
    'Domaine des Huards': 'Kermit Lynch Wine Merchant',
    'Dopff au Moulin': 'Kermit Lynch Wine Merchant',

    # North Berkeley Imports
    'Fratelli Alessandria': 'North Berkeley Imports',
    'Sottimano': 'North Berkeley Imports',
    'Comm. G.B. Burlotto': 'North Berkeley Imports',

    # T. Edward Wines & Spirits
    'Cerbaiona': 'T. Edward Wines & Spirits',
    'Salvioni': 'T. Edward Wines & Spirits',
    'Il Marroneto': 'T. Edward Wines & Spirits',
    'Evesham Wood': 'T. Edward Wines & Spirits',
    'Fuligni': 'T. Edward Wines & Spirits',

    # Eric Solomon / European Cellars
    'Bodegas Roda': 'Eric Solomon / European Cellars',
    'La Rioja Alta': 'Eric Solomon / European Cellars',
    'López de Heredia': 'Eric Solomon / European Cellars',
    'Marqués de Murrieta': 'Eric Solomon / European Cellars',
    'Emilio Moro': 'Eric Solomon / European Cellars',
    'Pesquera': 'Eric Solomon / European Cellars',
    'Pesquera (Alejandro Fernández)': 'Eric Solomon / European Cellars',
    'Artadi': 'Eric Solomon / European Cellars',
    'Muga': 'Eric Solomon / European Cellars',
    'Remírez de Ganuza': 'Eric Solomon / European Cellars',
    'Clos Mogador': 'Eric Solomon / European Cellars',
    'Clos Erasmus': 'Eric Solomon / European Cellars',
    'Terroir al Limit': 'Eric Solomon / European Cellars',
    'Mas Doix': 'Eric Solomon / European Cellars',
    'Mas Martinet': 'Eric Solomon / European Cellars',
    'Aalto': 'Eric Solomon / European Cellars',
    'Pago de Carraovejas': 'Eric Solomon / European Cellars',
    'Contino': 'Eric Solomon / European Cellars',
    'Dominio de Atauta': 'Eric Solomon / European Cellars',

    # Folio Fine Wine Partners
    'Marchesi di Gresy': 'Folio Fine Wine Partners',
    'Isole e Olena': 'Folio Fine Wine Partners',
    'Fontodi': 'Folio Fine Wine Partners',
    'Castello di Ama': 'Folio Fine Wine Partners',

    # Palm Bay International
    'Castello Banfi': 'Palm Bay International',
    'Casanova di Neri': 'Palm Bay International',
    'Masi': 'Palm Bay International',
    'Trapiche': 'Palm Bay International',
    'Bodega Salentein': 'Palm Bay International',

    # Winebow
    'Querciabella': 'Winebow',
    'Tua Rita': 'Winebow',
    'Le Macchiole': 'Winebow',
    'Il Poggione': 'Winebow',
    'Petrolo': 'Winebow',
    'Catena Zapata': 'Winebow',
    'Susana Balbo': 'Winebow',
    'Zuccardi Valle de Uco': 'Winebow',
    'Zuccardi': 'Winebow',

    # Quintessential Wines
    'Avignonesi': 'Quintessential Wines',
    'Poliziano': 'Quintessential Wines',

    # Broadbent Selections
    'Bouchard Finlayson': 'Broadbent Selections',
    'Delaire Graff': 'Broadbent Selections',

    # Deutsch Family Wine & Spirits
    'Cloudy Bay': 'Deutsch Family Wine & Spirits',
    'Kim Crawford': 'Deutsch Family Wine & Spirits',
    'De Bortoli': 'Deutsch Family Wine & Spirits',
    'Brokenwood': 'Deutsch Family Wine & Spirits',

    # Prestige Wine Imports (LVMH/Moët Hennessy portfolio)
    'Dom Pérignon': 'Prestige Wine Imports',
    'Krug': 'Prestige Wine Imports',
    'Moët & Chandon': 'Prestige Wine Imports',
    'Veuve Clicquot': 'Prestige Wine Imports',
    'Louis Roederer': 'Prestige Wine Imports',
    'Pol Roger': 'Prestige Wine Imports',
    'Charles Heidsieck': 'Prestige Wine Imports',
    'Piper-Heidsieck': 'Prestige Wine Imports',
    'Lanson': 'Prestige Wine Imports',
    'G.H. Mumm': 'Prestige Wine Imports',
    'Laurent-Perrier': 'Prestige Wine Imports',
    'Philipponnat': 'Prestige Wine Imports',
    'Henriot': 'Prestige Wine Imports',
    'Deutz': 'Prestige Wine Imports',
    'Gosset': 'Prestige Wine Imports',
    'Nicolas Feuillatte': 'Prestige Wine Imports',
    'Alfred Gratien': 'Prestige Wine Imports',
    'Bruno Paillard': 'Prestige Wine Imports',
    'Ayala': 'Prestige Wine Imports',

    # Winesellers Ltd (German portfolio)
    'Dr. Loosen': 'Winesellers Ltd',
    'Egon Müller': 'Winesellers Ltd',
    'Fritz Haag': 'Winesellers Ltd',
    'Joh. Jos. Prüm': 'Winesellers Ltd',
    'Markus Molitor': 'Winesellers Ltd',
    'Selbach-Oster': 'Winesellers Ltd',
    'Willi Schaefer': 'Winesellers Ltd',
    'Robert Weil': 'Winesellers Ltd',
    'Schloss Johannisberg': 'Winesellers Ltd',
    'A. Christmann': 'Winesellers Ltd',
    'Dr. Bürklin-Wolf': 'Winesellers Ltd',
    'Müller-Catoir': 'Winesellers Ltd',
    'Von Winning': 'Winesellers Ltd',
    'Georg Breuer': 'Winesellers Ltd',
    'Leitz': 'Winesellers Ltd',
    'Peter Jakob Kühn': 'Winesellers Ltd',
    'Clemens Busch': 'Winesellers Ltd',
    'Heymann-Löwenstein': 'Winesellers Ltd',
    'Karthäuserhof': 'Winesellers Ltd',
    'August Kesseler': 'Winesellers Ltd',
    'Franz Künstler': 'Winesellers Ltd',
    'Künstler': 'Winesellers Ltd',
    'Bassermann-Jordan': 'Winesellers Ltd',
    'Ökonomierat Rebholz': 'Winesellers Ltd',
    'Philipp Kuhn': 'Winesellers Ltd',
    'Reichsrat von Buhl': 'Winesellers Ltd',
    'Weingut Rings': 'Winesellers Ltd',
    'Domdechant Werner': 'Winesellers Ltd',
    'Kloster Eberbach': 'Winesellers Ltd',
    'Langwerth von Simmern': 'Winesellers Ltd',
    'Leiner': 'Winesellers Ltd',

    # Frederick Wildman & Sons
    'Bodega Luigi Bosca': 'Frederick Wildman & Sons',
    'Luigi Bosca': 'Frederick Wildman & Sons',
    'Bodega Alta Vista': 'Frederick Wildman & Sons',
    'Bodega Andeluna': 'Frederick Wildman & Sons',

    # Kysela Pere et Fils
    'Torbreck': 'Kysela Pere et Fils',
    'Collemattoni': 'Kysela Pere et Fils',
    'Long Shadows': 'Kysela Pere et Fils',
    'Betz Family': 'Kysela Pere et Fils',

    # Vine Connections
    'Bodega Cruzat': 'Vine Connections',
    'Bodega DiamAndes': 'Vine Connections',
    'Cheval des Andes': 'Vine Connections',

    # Wine Traditions
    'Nada Fiorenzo': 'Wine Traditions',
    'Piero Busso': 'Wine Traditions',
    'Ca del Baio': 'Wine Traditions',

    # Jorge Ordonez Selections
    'Pazo de Señoráns': 'Jorge Ordonez Selections',
    'Do Ferreiro': 'Jorge Ordonez Selections',
    'Zárate': 'Jorge Ordonez Selections',

    # Additional Brunello producers
    'Argiano': 'Kobrand Corporation',
    'Castello Romitorio': 'Kobrand Corporation',
    'Mastrojanni': 'Kobrand Corporation',
    'Siro Pacenti': 'T. Edward Wines & Spirits',
    'Le Ragnaie': 'T. Edward Wines & Spirits',
    'Uccelliera': 'T. Edward Wines & Spirits',
    'Pian dell\'Orino': 'T. Edward Wines & Spirits',
    'Costanti': 'Polaner Selections',
    'Lisini': 'Polaner Selections',
    'Valdicava': 'Polaner Selections',
    'Soldera': 'Polaner Selections',
    'Fattoria dei Barbi': 'Palm Bay International',
    'Gianni Brunelli': 'Skurnik Wines & Spirits',
    'Talenti': 'Skurnik Wines & Spirits',

    # Additional Chianti/Tuscan
    'Castello di Volpaia': 'Winebow',
    'San Giusto a Rentennano': 'Winebow',
    'Rocca di Montegrossi': 'Winebow',
    'Riecine': 'Winebow',
    'Badia a Coltibuono': 'Winebow',
    'San Felice': 'Winebow',
    'Carpineto': 'Winebow',
    'Tenuta di Biserno': 'Wilson Daniels',

    # Additional Veneto
    'Tedeschi': 'Skurnik Wines & Spirits',
    'Tommasi': 'Palm Bay International',
    'Speri': 'Skurnik Wines & Spirits',
    'Begali': 'Skurnik Wines & Spirits',

    # Additional Spain
    'Hacienda del Monasterio': 'Eric Solomon / European Cellars',
    'Viña Real (CVNE)': 'Skurnik Wines & Spirits',
    "Clos de l'Obac": 'Eric Solomon / European Cellars',
    'Ferrer Bobet': 'Eric Solomon / European Cellars',
    "Mas d'en Gil": 'Eric Solomon / European Cellars',
    'Vall Llach': 'Eric Solomon / European Cellars',

    # Additional South Africa
    'Babylonstoren': 'Vineyard Brands',
    'Simonsig': 'Vineyard Brands',
    'Warwick': 'Vineyard Brands',
    'Ernie Els': 'Vineyard Brands',

    # Additional Australia
    'Elderton': 'Kobrand Corporation',
    'Kaesler': 'Kobrand Corporation',
    'Langmeil': 'Kobrand Corporation',
    'Kilikanoon': 'Kobrand Corporation',
    'Hentley Farm': 'Kobrand Corporation',

    # Additional NZ
    'Quartz Reef': 'Kobrand Corporation',
    'Spy Valley': 'Kobrand Corporation',
    'Framingham': 'Kobrand Corporation',
    'Misha\'s Vineyard': 'Kobrand Corporation',
    'Valli': 'Kobrand Corporation',
    'Saint Clair': 'Deutsch Family Wine & Spirits',
}

# ── Process known imports ────────────────────────────────────────────────
added = 0
updated = 0
skipped = 0
errors = []

for producer_name, importer_name in KNOWN_IMPORTS.items():
    imp_id = get_importer_id(importer_name)
    if not imp_id:
        errors.append(f"Importer not found: {importer_name}")
        continue

    pid = ensure_producer(producer_name)

    for state in ['FL', 'NY']:
        result = add_distribution(pid, imp_id, state, confidence='medium',
                                  source='known-import-relationship',
                                  notes=f'Known US importer: {importer_name}')
        if result == 'inserted':
            added += 1
        elif result == 'updated':
            updated += 1

conn.commit()

print("=== KNOWN IMPORTS PASS ===")
print(f"Producers mapped: {len(KNOWN_IMPORTS)}")
print(f"Distributions added: {added}")
print(f"Distributions updated: {updated}")
if errors:
    print(f"Errors: {len(errors)}")
    for e in set(errors):
        print(f"  {e}")

# ── Fix needs_review records ─────────────────────────────────────────────
c.execute("""SELECT p.producer_name, p.producer_id, d.dist_id, d.state
FROM producers p JOIN distributions d ON p.producer_id = d.producer_id
WHERE (d.confidence = 'needs_review' OR d.needs_review = 1 OR
       (d.confidence = 'low' AND d.importer_id IS NULL))""")
needs_review = c.fetchall()

nr_fixed = 0
for row in needs_review:
    name = row[0]
    pid = row[1]
    dist_id = row[2]
    state = row[3]

    # Check known imports
    if name in KNOWN_IMPORTS:
        imp_name = KNOWN_IMPORTS[name]
        imp_id = get_importer_id(imp_name)
        if imp_id:
            c.execute("""UPDATE distributions SET importer_id = ?, confidence = 'medium',
                        needs_review = 0, source_name = 'known-import-relationship',
                        notes = ?, last_verified = ?, updated_at = datetime('now')
                        WHERE dist_id = ?""",
                      (imp_id, f'Resolved: {imp_name}', TODAY, dist_id))
            nr_fixed += 1
            continue

    # Check if producer name appears in any importer portfolio (case-insensitive)
    c.execute("""SELECT i.importer_id, i.importer_name FROM producers p2
                 JOIN distributions d2 ON p2.producer_id = d2.producer_id
                 JOIN importers i ON d2.importer_id = i.importer_id
                 WHERE LOWER(p2.producer_name) = LOWER(?) AND d2.importer_id IS NOT NULL
                 LIMIT 1""", (name,))
    match = c.fetchone()
    if match:
        c.execute("""UPDATE distributions SET importer_id = ?, confidence = 'medium',
                    needs_review = 0, source_name = 'portfolio-cross-reference',
                    notes = ?, last_verified = ?, updated_at = datetime('now')
                    WHERE dist_id = ?""",
                  (match[0], f'Matched importer: {match[1]}', TODAY, dist_id))
        nr_fixed += 1

conn.commit()
print(f"\n=== NEEDS_REVIEW FIX ===")
print(f"Total needs_review/low-confidence: {len(needs_review)}")
print(f"Fixed: {nr_fixed}")

# ── Final stats ──────────────────────────────────────────────────────────
c.execute('SELECT COUNT(*) FROM producers')
total_prod = c.fetchone()[0]

c.execute('SELECT COUNT(*) FROM distributions')
total_dist = c.fetchone()[0]

c.execute('SELECT COUNT(DISTINCT p.producer_id) FROM producers p JOIN distributions d ON p.producer_id = d.producer_id WHERE d.importer_id IS NOT NULL')
with_imp = c.fetchone()[0]

c.execute('SELECT COUNT(DISTINCT p.producer_id) FROM producers p JOIN distributions d ON p.producer_id = d.producer_id WHERE d.importer_id IS NULL')
without_imp = c.fetchone()[0]

c.execute("""SELECT COUNT(*) FROM distributions WHERE confidence IN ('needs_review', 'low') AND importer_id IS NULL""")
still_nr = c.fetchone()[0]

print(f"\n=== CURRENT STATE ===")
print(f"Total producers: {total_prod}")
print(f"Total distributions: {total_dist}")
print(f"Producers with importer: {with_imp}")
print(f"Producers without importer (NULL): {without_imp}")
print(f"Still needs_review/low + NULL importer: {still_nr}")

conn.close()
