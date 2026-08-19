"""Cross-reference Vineyard Brands PDF portfolio with database."""
import sqlite3
import unicodedata

conn = sqlite3.connect('data/db/wineroutes.db')
c = conn.cursor()
vb_id = 'bbe780b4-bdda-42ae-82a5-d5c56fdf1ed1'

# All producers currently under VB
c.execute('''
    SELECT DISTINCT p.producer_id, p.producer_name, p.producer_country, p.producer_region
    FROM producers p
    JOIN distributions d ON p.producer_id = d.producer_id
    WHERE d.importer_id = ?
    ORDER BY p.producer_country, p.producer_name
''', (vb_id,))
db_producers = c.fetchall()

def normalize(name):
    n = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    return n.lower().strip()

# PDF official list - all names and aliases
pdf_names = {
    # Argentina
    "Ernesto Catena Vineyards", "MAAL", "Mil Suelos", "Tiano & Nareno",
    "Alma Negra", "Animal", "Padrillos", "Siesta", "Tahuan",
    "Buscado Vivo o Muerto", "Estancia Uspallata", "TintoNero",
    # Australia
    "Bass Phillip", "Bulletin Place", "Calabria Family", "Kings of Prohibition",
    "Nine Stones", "Three Bridges",
    # Austria
    "Paul Achs", "Weingut Paul Achs", "Ingrid Groiss", "Loimer", "Sattlerhof", "Wieninger",
    # Chile
    "Miguel Torres", "Miguel Torres Chile",
    # England
    "Hambledon",
    # France - Alsace
    "Domaine Weinbach", "Weinbach",
    # France - Beaujolais
    "Chateau Pougelon", "Domaine de la Bonne Tonne",
    "Domaine David-Beaupere", "David-Beaupere",
    "Thibault Liger-Belair", "Liger-Belair", "Famille Descombe",
    # France - Bordeaux
    "Chateau Climens", "Climens", "Chateau Petrus", "Petrus",
    "Domaines Comte de Malet Roquefort",
    # France - Burgundy
    "Domaine Les Astrelles", "Astrelles", "Les Astrelles",
    "Jean-Marc Boillot", "Boillot", "Domaine Jean-Marc Boillot",
    "Domaine Michel Briday", "Briday", "Michel Briday",
    "Francois Carillon", "Carillon",
    "Domaine de Courcel", "Courcel",
    "Vincent Girardin", "Girardin",
    "Henri Gouges", "Gouges", "Domaine Henri Gouges",
    "Domaine Alain & Arthur Gras", "Gras",
    "Domaine des Lambrays", "Lambrays",
    "Domaine Matrot", "Matrot",
    "Mongeard-Mugneret",
    "Vincent & Sophie Morey", "Morey",
    "Domaine Ponsot", "Laurent Ponsot",
    "Etienne Sauzet", "Sauzet",
    # France - Chablis
    "Vincent Dauvissat", "Dauvissat",
    "Louis Michel", "Louis Michel & Fils", "Michel & Fils",
    "Laurent Tribut", "Tribut",
    # France - Champagne
    "Champagne Delamotte", "Delamotte",
    "Champagne Salon", "Salon",
    # France - Languedoc & Provence
    "Hecht & Bannier", "Domaine de Leos", "Domaine de LEOS",
    # France - Loire Valley
    "Domaine Xavier & Agnes Amirault", "Amirault",
    "Bernier", "Domaine des Berthiers", "Berthiers",
    "Domaine Cherrier", "Cherrier & Fils", "Domaine Cherrier & Fils",
    "Domaine Delaporte", "Delaporte",
    "Domaine Grosbois", "Grosbois",
    "Patient Cottat", "Domaine Pichot", "Pichot",
    "Chateau de la Ragotiere", "Ragotiere",
    "J. de Villebois", "Villebois",
    # France - Rhone Valley
    "Chateau de Beaucastel", "Chateau Beaucastel",
    "Coudoulet de Beaucastel", "Famille Perrin Coudoulet de Beaucastel",
    "La Vieille Ferme", "Domaine de Breseyme", "Breseyme",
    "Famille Perrin", "Famille Perrin Crus", "Perrin & Fils",
    "Maison & Domaines Les Alexandrins", "Les Alexandrins",
    # France - Savoie
    "Denis & Didier Berthollier", "Berthollier",
    # Germany
    "August Kesseler", "Kesseler",
    # Italy
    "Ascesa", "Borghi Ad Est", "Borgo Scopeto", "Caparzo",
    "Doga delle Clavule", "Gradisciutta",
    "Kurtatsch", "Massolino", "Serego Alighieri", "Alighieri",
    "Tenuta di Fessina", "Fessina", "Umani Ronchi",
    # New Zealand
    "Mohua", "Peregrine", "Peregrine Wines", "Rippon",
    # Portugal
    "Altano", "Atlantis", "Cossart Gordon", "Miles Madeira",
    "Quinta do Ataide", "Warres",
    "Symington Family Estates",
    # Slovenia
    "Sinefinis",
    # South Africa
    "Ashbourne", "Boekenhoutskloof", "Cap Maritime",
    "Chocolate Block", "The Chocolate Block",
    "Constantia Glen", "Essay",
    "Hamilton Russell", "Hamilton Russell Vineyards", "Hamilton-Russell Vineyards",
    "Helderberg Winery", "Kara-Tara",
    "Lievland", "Lievland Vineyards",
    "MAN Family Wines", "Porseleinberg", "Reyneke",
    "Southern Right", "Stark-Conde",
    "Swartberg Wingerde", "Tesselaarsdal",
    "Wolftrap", "The Wolftrap",
    # Spain
    "La Capilla", "Marques de Caceres", "Caceres", "Rivarey",
    # USA
    "Delmore", "Forman Vineyard", "Hamilton Russell Oregon",
    "Tablas Creek", "Tablas Creek Vineyard", "Turning Point",
}

pdf_norm = {normalize(p) for p in pdf_names}

def matches_pdf(name):
    """Check if a DB producer name matches any PDF name."""
    n = normalize(name)
    for pn in pdf_norm:
        if pn == n or pn in n or n in pn:
            return True
    return False

print("=" * 70)
print("PRODUCERS IN DB UNDER VINEYARD BRANDS -- NOT IN PDF (SHOULD REMOVE)")
print("=" * 70)
not_in_pdf = []
for pid, pname, pcountry, pregion in db_producers:
    if not matches_pdf(pname):
        not_in_pdf.append((pid, pname, pcountry, pregion))
        print(f"  {pname} | {pcountry} | {pregion}")

print(f"\nTotal to remove: {len(not_in_pdf)}")

# Now check which PDF producers are missing from DB entirely
print("\n" + "=" * 70)
print("PDF PRODUCERS POSSIBLY MISSING FROM DB UNDER VINEYARD BRANDS")
print("=" * 70)

pdf_core = [
    ("Ernesto Catena Vineyards", "Argentina"),
    ("MAAL", "Argentina"),
    ("Mil Suelos", "Argentina"),
    ("Tiano & Nareno", "Argentina"),
    ("Bass Phillip", "Australia"),
    ("Bulletin Place", "Australia"),
    ("Calabria Family", "Australia"),
    ("Kings of Prohibition", "Australia"),
    ("Nine Stones", "Australia"),
    ("Three Bridges", "Australia"),
    ("Paul Achs", "Austria"),
    ("Ingrid Groiss", "Austria"),
    ("Loimer", "Austria"),
    ("Sattlerhof", "Austria"),
    ("Wieninger", "Austria"),
    ("Miguel Torres", "Chile"),
    ("Hambledon", "England"),
    ("Domaine Weinbach", "France"),
    ("Chateau Pougelon", "France"),
    ("Domaine de la Bonne Tonne", "France"),
    ("Domaine David-Beaupere", "France"),
    ("Thibault Liger-Belair", "France"),
    ("Famille Descombe", "France"),
    ("Chateau Climens", "France"),
    ("Chateau Petrus", "France"),
    ("Domaines Comte de Malet Roquefort", "France"),
    ("Domaine Les Astrelles", "France"),
    ("Jean-Marc Boillot", "France"),
    ("Domaine Michel Briday", "France"),
    ("Francois Carillon", "France"),
    ("Domaine de Courcel", "France"),
    ("Vincent Girardin", "France"),
    ("Henri Gouges", "France"),
    ("Domaine Alain & Arthur Gras", "France"),
    ("Domaine des Lambrays", "France"),
    ("Domaine Matrot", "France"),
    ("Mongeard-Mugneret", "France"),
    ("Vincent & Sophie Morey", "France"),
    ("Domaine Ponsot", "France"),
    ("Laurent Ponsot", "France"),
    ("Etienne Sauzet", "France"),
    ("Vincent Dauvissat", "France"),
    ("Louis Michel", "France"),
    ("Laurent Tribut", "France"),
    ("Champagne Delamotte", "France"),
    ("Champagne Salon", "France"),
    ("Hecht & Bannier", "France"),
    ("Domaine de LEOS", "France"),
    ("Domaine Xavier & Agnes Amirault", "France"),
    ("Bernier", "France"),
    ("Domaine des Berthiers", "France"),
    ("Domaine Cherrier", "France"),
    ("Domaine Delaporte", "France"),
    ("Domaine Grosbois", "France"),
    ("Patient Cottat", "France"),
    ("Domaine Pichot", "France"),
    ("Chateau de la Ragotiere", "France"),
    ("J. de Villebois", "France"),
    ("Chateau de Beaucastel", "France"),
    ("Coudoulet de Beaucastel", "France"),
    ("La Vieille Ferme", "France"),
    ("Domaine de Breseyme", "France"),
    ("Famille Perrin", "France"),
    ("Les Alexandrins", "France"),
    ("Denis & Didier Berthollier", "France"),
    ("August Kesseler", "Germany"),
    ("Ascesa", "Italy"),
    ("Borghi Ad Est", "Italy"),
    ("Borgo Scopeto", "Italy"),
    ("Caparzo", "Italy"),
    ("Doga delle Clavule", "Italy"),
    ("Gradisciutta", "Italy"),
    ("Kurtatsch", "Italy"),
    ("Massolino", "Italy"),
    ("Serego Alighieri", "Italy"),
    ("Tenuta di Fessina", "Italy"),
    ("Umani Ronchi", "Italy"),
    ("Mohua", "New Zealand"),
    ("Peregrine", "New Zealand"),
    ("Rippon", "New Zealand"),
    ("Altano", "Portugal"),
    ("Atlantis", "Portugal"),
    ("Cossart Gordon", "Portugal"),
    ("Miles Madeira", "Portugal"),
    ("Quinta do Ataide", "Portugal"),
    ("Warres", "Portugal"),
    ("Sinefinis", "Slovenia"),
    ("Ashbourne", "South Africa"),
    ("Boekenhoutskloof", "South Africa"),
    ("Cap Maritime", "South Africa"),
    ("The Chocolate Block", "South Africa"),
    ("Constantia Glen", "South Africa"),
    ("Essay", "South Africa"),
    ("Hamilton Russell Vineyards", "South Africa"),
    ("Helderberg Winery", "South Africa"),
    ("Kara-Tara", "South Africa"),
    ("Lievland", "South Africa"),
    ("MAN Family Wines", "South Africa"),
    ("Porseleinberg", "South Africa"),
    ("Reyneke", "South Africa"),
    ("Southern Right", "South Africa"),
    ("Stark-Conde", "South Africa"),
    ("Swartberg Wingerde", "South Africa"),
    ("Tesselaarsdal", "South Africa"),
    ("The Wolftrap", "South Africa"),
    ("La Capilla", "Spain"),
    ("Marques de Caceres", "Spain"),
    ("Rivarey", "Spain"),
    ("Delmore", "USA"),
    ("Forman Vineyard", "USA"),
    ("Hamilton Russell Oregon", "USA"),
    ("Tablas Creek Vineyard", "USA"),
    ("Turning Point", "USA"),
]

db_norm_set = {normalize(r[1]) for r in db_producers}

def in_db(name):
    n = normalize(name)
    for dbn in db_norm_set:
        if n == dbn or n in dbn or dbn in n:
            return True
    return False

missing = []
for pname, pcountry in pdf_core:
    if not in_db(pname):
        missing.append((pname, pcountry))
        print(f"  {pname} | {pcountry}")

print(f"\nTotal missing from DB: {len(missing)}")

# Count distributions to remove
print("\n" + "=" * 70)
print("DISTRIBUTION RECORDS TO REMOVE")
print("=" * 70)
remove_ids = [r[0] for r in not_in_pdf]
if remove_ids:
    placeholders = ','.join(['?' for _ in remove_ids])
    c.execute(f'''
        SELECT COUNT(*) FROM distributions
        WHERE producer_id IN ({placeholders}) AND importer_id = ?
    ''', remove_ids + [vb_id])
    count = c.fetchone()[0]
    print(f"  {count} distribution records to remove for {len(remove_ids)} producers")

conn.close()
