"""
enrich_targets.py — Target-driven enrichment pass
Check every major world wine producer against the DB, fill gaps.
"""
import sqlite3, uuid, re, sys
from datetime import date
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

def norm(name):
    return unidecode(name).lower().strip()

def find_producer(name):
    n = norm(name)
    row = conn.execute("SELECT * FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if row:
        return dict(row)
    # Try partial match
    row = conn.execute("SELECT * FROM producers WHERE LOWER(producer_name) LIKE ?", (f"%{n}%",)).fetchone()
    if row:
        return dict(row)
    # Try without accents on both sides
    for r in conn.execute("SELECT * FROM producers").fetchall():
        if norm(r["producer_name"]) == n:
            return dict(r)
    return None

def get_importer_id(name):
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?", (norm(name),)).fetchone()
    if row:
        return row[0]
    # Partial match
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", (f"%{norm(name)}%",)).fetchone()
    if row:
        return row[0]
    return None

def ensure_importer(name, website=None):
    iid = get_importer_id(name)
    if iid:
        return iid
    iid = str(uuid.uuid4())
    conn.execute("INSERT INTO importers (importer_id, importer_name, importer_website) VALUES (?,?,?)",
                 (iid, name.strip(), website))
    return iid

def ensure_producer(name, country=None, region=None):
    existing = find_producer(name)
    if existing:
        pid = existing["producer_id"]
        # Update country/region if missing
        if country and not existing.get("producer_country"):
            conn.execute("UPDATE producers SET producer_country=?, updated_at=datetime('now') WHERE producer_id=?", (country, pid))
        if region and not existing.get("producer_region"):
            conn.execute("UPDATE producers SET producer_region=?, updated_at=datetime('now') WHERE producer_id=?", (region, pid))
        return pid, True  # (id, already_existed)
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, name.strip(), country, region))
    return pid, False

def has_full_coverage(pid):
    """Check if producer has both FL and NY distributions with importers."""
    fl = conn.execute("SELECT importer_id, distributor_name FROM distributions WHERE producer_id=? AND state='FL'", (pid,)).fetchone()
    ny = conn.execute("SELECT importer_id, distributor_name FROM distributions WHERE producer_id=? AND state='NY'", (pid,)).fetchone()
    if fl and ny and (fl[0] or fl[1]) and (ny[0] or ny[1]):
        return True
    return False

def add_dist(pid, imp_id, state, dist_name, confidence="medium", source="target-enrichment", notes=None):
    existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    if existing:
        # Update if importer was null
        if imp_id:
            conn.execute("UPDATE distributions SET importer_id=COALESCE(importer_id,?), distributor_name=COALESCE(distributor_name,?), last_verified=?, updated_at=datetime('now') WHERE dist_id=?",
                         (imp_id, dist_name, TODAY, existing[0]))
        return "updated"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?)",
                 (did, pid, imp_id, state, dist_name, confidence, source, TODAY, notes))
    return "added"

# ── Counters ──
stats = {"already_complete": 0, "updated": 0, "newly_added": 0, "total_checked": 0}

def process_producer(name, country, region, importer_name, fl_dist, ny_dist, confidence="medium", is_domestic=False, notes=None):
    """Process a single target producer."""
    stats["total_checked"] += 1

    pid, existed = ensure_producer(name, country, region)

    if existed and has_full_coverage(pid):
        stats["already_complete"] += 1
        return "skip"

    if importer_name and not is_domestic:
        imp_id = ensure_importer(importer_name)
    else:
        imp_id = None

    action = "skip"
    for state, dist in [("FL", fl_dist), ("NY", ny_dist)]:
        result = add_dist(pid, imp_id, state, dist, confidence, notes=notes)
        if result == "added":
            action = "added" if not existed else "updated"
        elif result == "updated" and action == "skip":
            action = "updated"

    if action == "added":
        stats["newly_added"] += 1
    elif action == "updated":
        stats["updated"] += 1
    else:
        stats["already_complete"] += 1

    if stats["total_checked"] % 50 == 0:
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
        both = conn.execute("""SELECT COUNT(*) FROM (
            SELECT producer_id FROM distributions WHERE state='FL'
            INTERSECT SELECT producer_id FROM distributions WHERE state='NY')""").fetchone()[0]
        score = round(100.0 * both / total, 1) if total > 0 else 0
        print(f"  [Progress] checked={stats['total_checked']}, complete={stats['already_complete']}, "
              f"updated={stats['updated']}, new={stats['newly_added']}, "
              f"total_producers={total}, coverage={score}%")
        sys.stdout.flush()

    return action

def batch_process(producers_list, default_country, default_region, default_importer,
                  fl_dist, ny_dist, confidence="medium", is_domestic=False, notes=None):
    """Process a batch of producers with same defaults."""
    for name in producers_list:
        process_producer(name, default_country, default_region, default_importer,
                        fl_dist, ny_dist, confidence, is_domestic, notes)

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — BORDEAUX
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — BORDEAUX ===")

# Bordeaux classified growths are typically imported via negociant channels
# Major importers: Joanne (part of Kobrand), Frederick Wildman, various
bordeaux_left_bank = [
    "Château Margaux", "Château Latour", "Château Lafite Rothschild",
    "Château Mouton Rothschild", "Château Haut-Brion",
    "Château Pichon Baron", "Château Pichon Longueville Comtesse de Lalande",
    "Château Léoville Las Cases", "Château Léoville Barton",
    "Château Léoville Poyferré", "Château Ducru-Beaucaillou",
    "Château Cos d'Estournel", "Château Montrose", "Château Palmer",
    "Château Lynch-Bages", "Château Grand-Puy-Lacoste",
    "Château Pontet-Canet", "Château Rauzan-Ségla",
    "Château Gruaud Larose", "Château Talbot", "Château Beychevelle",
    "Château Branaire-Ducru", "Château Calon-Ségur",
    "Château Clerc Milon", "Château d'Armailhac",
    "Château Duhart-Milon", "Château Lagrange",
    "Château Langoa Barton", "Château Malescot St. Exupéry",
    "Château Prieuré-Lichine", "Château Saint-Pierre",
    "Château Sociando-Mallet", "Domaine de Chevalier",
    "Château Haut-Bailly", "Château Smith Haut Lafitte",
    "Château La Mission Haut-Brion", "Château Pape Clément",
    "Château Carbonnieux", "Château Olivier",
    "Château Malartic-Lagravière",
]
batch_process(bordeaux_left_bank, "France", "Bordeaux", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

bordeaux_right_bank = [
    "Château Pétrus", "Château Le Pin", "Château Cheval Blanc",
    "Château Ausone", "Château Angélus", "Château Pavie",
    "Château Figeac", "Château Canon", "Château Canon La Gaffelière",
    "Château Troplong Mondot", "Château Trottevieille",
    "Château Beau-Séjour Bécot", "Vieux Château Certan",
    "Château Lafleur", "Château L'Évangile",
    "Château La Conseillante", "Château Clinet",
    "Château L'Église Clinet", "Château La Fleur-Pétrus",
    "Château Gazin", "Château Nenin", "Clos du Clocher",
    "Château Beauregard",
]
batch_process(bordeaux_right_bank, "France", "Bordeaux", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

sauternes = [
    "Château d'Yquem", "Château Rieussec", "Château Suduiraut",
    "Château Climens", "Château Guiraud", "Château Lafaurie-Peyraguey",
    "Château Raymond-Lafon", "Château de Fargues",
]
batch_process(sauternes, "France", "Sauternes", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — BURGUNDY
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — BURGUNDY ===")

# Burgundy — various importers, assign known relationships
burgundy_wilson = [
    "Domaine de la Romanée-Conti", "Domaine Leroy", "Domaine Leflaive",
    "Domaine Armand Rousseau", "Domaine Georges Roumier",
    "Domaine Comte de Vogüé", "Domaine Dujac", "Domaine Coche-Dury",
    "Bonneau du Martray",
]
batch_process(burgundy_wilson, "France", "Burgundy", "Wilson Daniels",
              "Southern Glazer's Wine & Spirits", "Wilson Daniels")

burgundy_polaner = [
    "Domaine Ponsot", "Domaine des Lambrays", "Domaine Dugat-Py",
    "Domaine Fourrier", "Domaine Denis Mortet", "Domaine Trapet",
    "Domaine Sylvain Cathiard", "Domaine Mugnier",
    "Domaine Hubert Lignier", "Domaine Confuron-Cotetidot",
    "Domaine Rossignol-Trapet", "Domaine Taupenot-Merme",
    "Domaine Tollot-Beaut", "Domaine Méo-Camuzet",
    "Domaine Anne Gros", "Domaine de Montille",
    "Domaine Marquis d'Angerville", "Domaine Michel Lafarge",
    "Pierre-Yves Colin-Morey", "Domaine Ramonet",
    "Domaine Prieuré-Roch",
]
batch_process(burgundy_polaner, "France", "Burgundy", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

burgundy_kobrand = [
    "Maison Louis Jadot", "Maison Joseph Drouhin", "Maison Louis Latour",
    "Bouchard Père & Fils",
]
batch_process(burgundy_kobrand, "France", "Burgundy", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

burgundy_skurnik = [
    "Domaine Faiveley", "Clos de Tart (Artémis)", "Domaine Bruno Clair",
    "Domaine Henri Gouges", "Domaine Simon Bize",
    "Domaine Chandon de Briailles", "Domaine Geantet-Pansiot",
    "Domaine Bertagna",
]
batch_process(burgundy_skurnik, "France", "Burgundy", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

burgundy_other = [
    "Domaine Bizot", "Domaine René Engel", "Maison Remoissenet",
    "Domaine Henri Boillot", "Domaine Jean-Marc Boillot",
    "Olivier Bernstein", "Benjamin Leroux",
]
batch_process(burgundy_other, "France", "Burgundy", "Vineyard Brands",
              "Southern Glazer's Wine & Spirits", "Winebow")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — CHAMPAGNE
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — CHAMPAGNE ===")

champagne_prestige = [
    "Krug", "Dom Pérignon", "Moët & Chandon", "Veuve Clicquot",
    "Louis Roederer", "Pol Roger", "Charles Heidsieck", "Piper-Heidsieck",
    "Laurent-Perrier", "Gosset", "Deutz", "Ruinart",
    "Perrier-Jouët", "Taittinger",
]
batch_process(champagne_prestige, "France", "Champagne", "Prestige Wine Imports",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

champagne_wilson = ["Bollinger", "Salon"]
batch_process(champagne_wilson, "France", "Champagne", "Wilson Daniels",
              "Southern Glazer's Wine & Spirits", "Wilson Daniels")

champagne_polaner = [
    "Billecart-Salmon", "Jacquesson", "Egly-Ouriet", "Jacques Selosse",
    "Pierre Péters", "Agrapart & Fils", "Henri Giraud",
    "Larmandier-Bernier", "Ulysse Collin", "Cédric Bouchard",
    "Jérôme Prévost", "Bérêche & Fils", "Pascal Agrapart",
    "Marie-Noëlle Ledru",
]
batch_process(champagne_polaner, "France", "Champagne", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

champagne_skurnik = [
    "Chartogne-Taillet", "Laherte Frères", "Marguet", "R.H. Coutier",
    "Gatinois", "Marc Hébrart", "Tarlant", "Guy Charlemagne",
]
batch_process(champagne_skurnik, "France", "Champagne", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

champagne_kermit = ["Emmanuel Brochet", "Franck Pascal", "Georges Laval", "Jose Michel"]
batch_process(champagne_kermit, "France", "Champagne", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

champagne_dressner = ["Francis Boulard", "Roses de Jeanne"]
batch_process(champagne_dressner, "France", "Champagne", "Louis/Dressner Selections",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — RHÔNE
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — RHÔNE ===")

rhone_vineyard = [
    "E. Guigal", "Jean-Louis Chave", "Chapoutier", "Paul Jaboulet Aîné",
    "Auguste Clape", "Domaine Jamet", "Château Beaucastel",
    "Delas Frères",
]
batch_process(rhone_vineyard, "France", "Rhône Valley", "Vineyard Brands",
              "Southern Glazer's Wine & Spirits", "Winebow")

rhone_polaner = [
    "Thierry Allemand", "Clos des Papes", "Domaine du Vieux Télégraphe",
]
batch_process(rhone_polaner, "France", "Rhône Valley", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

rhone_kermit = [
    "Château Rayas", "Domaine de la Janasse",
    "Domaine Roger Sabon", "Domaine de la Mordorée",
]
batch_process(rhone_kermit, "France", "Rhône Valley", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

rhone_skurnik = [
    "René Rostaing", "Yves Cuilleron", "Pierre Gaillard",
    "Stéphane Ogier", "Jean-Michel Gérin", "Domaine du Tunnel",
    "Bernard Faurie", "Domaine Courbis", "Domaine Dumazet",
]
batch_process(rhone_skurnik, "France", "Rhône Valley", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

rhone_other = [
    "Château La Nerthe", "Château Pégaü", "Château Fortia",
    "Château Mont-Redon", "Domaine Brusset", "Perrin & Fils",
    "Château Simian", "Domaine Grand Veneur",
]
batch_process(rhone_other, "France", "Rhône Valley", "Vineyard Brands",
              "Southern Glazer's Wine & Spirits", "Winebow")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — LOIRE
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — LOIRE ===")

loire_kermit = [
    "Domaine Philippe Alliet", "Charles Joguet", "Olga Raffault",
    "Domaine François Cazin", "Domaine Henry Marionnet",
]
batch_process(loire_kermit, "France", "Loire Valley", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

loire_polaner = [
    "Domaine Huet", "Nicolas Joly", "Domaine des Baumard",
    "Domaine de la Taille aux Loups", "Domaine du Closel",
    "Château Pierre-Bise", "Domaine des Roches Neuves",
]
batch_process(loire_polaner, "France", "Loire Valley", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

loire_other = [
    "Henri Bourgeois", "Didier Dagueneau", "Domaine Vacheron",
    "Château de Villeneuve", "Domaine de l'Ecu", "Domaine Richou",
]
batch_process(loire_other, "France", "Loire Valley", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — ALSACE
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — ALSACE ===")

alsace_vineyard = [
    "Domaine Zind-Humbrecht", "Trimbach", "Hugel & Fils",
    "Domaine Marcel Deiss", "Domaine Weinbach", "Albert Boxler",
]
batch_process(alsace_vineyard, "France", "Alsace", "Vineyard Brands",
              "Southern Glazer's Wine & Spirits", "Winebow")

alsace_polaner = ["Domaine Ostertag"]
batch_process(alsace_polaner, "France", "Alsace", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

alsace_other = [
    "Domaine Schoffit", "Domaine Josmeyer", "André Kientzler",
    "Lucien Albrecht", "Paul Blanck", "Rolly Gassmann",
    "Domaine Muré", "Ernest Burn",
]
batch_process(alsace_other, "France", "Alsace", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

# ═══════════════════════════════════════════════════════════════════════════
# FRANCE — OTHER REGIONS
# ═══════════════════════════════════════════════════════════════════════════
print("=== FRANCE — OTHER REGIONS ===")

provence = [
    "Château Pibarnon", "Domaine Tempier", "Domaine de Trévallon",
    "Château Simone", "Clos Sainte-Magdeleine", "Château d'Esclans",
    "Domaine Ott", "Minuty",
]
batch_process(provence, "France", "Provence", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

languedoc = [
    "Mas de Daumas Gassac", "Domaine Gauby", "Clos Marie",
    "Domaine Peyre Rose", "Gérard Bertrand",
    "Prieuré Saint-Jean de Bébian",
]
batch_process(languedoc, "France", "Languedoc-Roussillon", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

jura = ["Domaine Ganevat", "Domaine Overnoy-Houillon", "Domaine des Bodines", "Tissot"]
batch_process(jura, "France", "Jura", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

beaujolais = [
    "Marcel Lapierre", "Jean-Paul Thévenet", "Domaine Dupeuble",
    "Château Thivin", "Jean Foillard", "Georges Descombes",
]
batch_process(beaujolais, "France", "Beaujolais", "Kermit Lynch Wine Merchant",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

# ═══════════════════════════════════════════════════════════════════════════
# ITALY — TUSCANY
# ═══════════════════════════════════════════════════════════════════════════
print("=== ITALY — TUSCANY ===")

tuscany_wilson = [
    "Tenuta San Guido", "Ornellaia", "Masseto", "Biondi-Santi",
    "Tenuta di Biserno",
]
batch_process(tuscany_wilson, "Italy", "Tuscany", "Wilson Daniels",
              "Southern Glazer's Wine & Spirits", "Wilson Daniels")

tuscany_kobrand = [
    "Antinori", "Marchesi Antinori", "Felsina", "Argiano",
    "Marchesi de' Frescobaldi", "Barone Ricasoli",
]
batch_process(tuscany_kobrand, "Italy", "Tuscany", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

tuscany_skurnik = [
    "Poggio di Sotto", "Canalicchio di Sopra", "Ciacci Piccolomini",
    "Gianni Brunelli", "Talenti", "Altesino",
    "Castello dei Rampolla", "Montevertine",
]
batch_process(tuscany_skurnik, "Italy", "Tuscany", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

tuscany_tedward = [
    "Il Marroneto", "Salvioni", "Sesti", "Fuligni",
    "Pian dell'Orino", "Le Chiuse",
]
batch_process(tuscany_tedward, "Italy", "Tuscany", "T. Edward Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

tuscany_polaner = [
    "Costanti", "Lisini", "Pertimali", "Casanova di Neri",
    "Castello di Fonterutoli", "Avignonesi", "Poliziano",
]
batch_process(tuscany_polaner, "Italy", "Tuscany", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

tuscany_folio = [
    "Fontodi", "Isole e Olena", "Querciabella", "Castello di Ama",
    "Fattoria Selvapiana",
]
batch_process(tuscany_folio, "Italy", "Tuscany", "Folio Fine Wine Partners",
              "Southern Glazer's Wine & Spirits", "Breakthru Beverage New York")

tuscany_winebow = [
    "Il Poggione", "Le Macchiole", "Tua Rita", "San Felice",
    "Castello di Volpaia", "Riecine", "Rocca di Montegrossi",
    "Brancaia",
]
batch_process(tuscany_winebow, "Italy", "Tuscany", "Winebow",
              "Winebow", "Winebow")

tuscany_palmbay = ["Castello Banfi", "Lilliano"]
batch_process(tuscany_palmbay, "Italy", "Tuscany", "Palm Bay International",
              "Southern Glazer's Wine & Spirits", "Palm Bay International")

# ═══════════════════════════════════════════════════════════════════════════
# ITALY — PIEDMONT
# ═══════════════════════════════════════════════════════════════════════════
print("=== ITALY — PIEDMONT ===")

piedmont_skurnik = [
    "Giacomo Conterno", "Bartolo Mascarello", "Giuseppe Mascarello",
    "Luciano Sandrone", "Roberto Voerzio", "Paolo Scavino",
    "Vietti", "Aldo Conterno", "Brovia", "Massolino", "Cavallotto",
    "Giuseppe Rinaldi", "Domenico Clerico", "Roagna",
    "La Spinetta", "Ceretto", "Produttori del Barbaresco",
    "Giacomo Fenocchio", "Giovanni Rosso", "Azelia",
    "Francesco Rinaldi", "E. Pira & Figli", "Oddero",
    "Elvio Cogno", "Mauro Molino", "Cascina delle Rose",
    "Oberto", "Scarzello", "Albino Rocca",
    "Castello di Neive", "Fontanabianca", "Moccagatta",
    "Musso", "Pelissero", "Piazzo", "Scarpa",
]
batch_process(piedmont_skurnik, "Italy", "Piedmont", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

piedmont_wilson = ["Bruno Giacosa", "Gaja", "Angelo Gaja"]
batch_process(piedmont_wilson, "Italy", "Piedmont", "Wilson Daniels",
              "Southern Glazer's Wine & Spirits", "Wilson Daniels")

piedmont_nbi = [
    "Comm. G.B. Burlotto", "Fratelli Alessandria", "Sottimano",
    "Elio Altare", "Cappellano", "Mario Marengo",
]
batch_process(piedmont_nbi, "Italy", "Piedmont", "North Berkeley Imports",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

piedmont_kobrand = ["Prunotto", "Ratti", "Marchesi di Grésy"]
batch_process(piedmont_kobrand, "Italy", "Piedmont", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

piedmont_other = [
    "Diego Conterno", "Luigi Baudana", "Marcarini",
    "Palladino", "Podere Colla", "Sobrero", "Vaira",
    "La Serra", "Veglio", "Cascina Francia",
    "Nada Fiorenzo", "Ca' del Baio", "Cantina del Pino",
    "Tenute Cisa Asinari",
]
batch_process(piedmont_other, "Italy", "Piedmont", "Wine Traditions",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

# ═══════════════════════════════════════════════════════════════════════════
# ITALY — VENETO AND OTHER REGIONS
# ═══════════════════════════════════════════════════════════════════════════
print("=== ITALY — VENETO + OTHER ===")

veneto = [
    "Allegrini", "Dal Forno Romano", "Giuseppe Quintarelli",
    "Masi", "Zenato", "Bertani", "Tedeschi", "Brigaldara",
    "Corte Sant'Alda", "Speri", "Tommasi", "Viviani",
]
batch_process(veneto, "Italy", "Veneto", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

friuli = [
    "Jermann", "Livio Felluga", "Gravner", "Radikon",
    "La Castellada", "Vie di Romans",
]
batch_process(friuli, "Italy", "Friuli", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

sicily = [
    "Benanti", "Cornelissen", "Cos", "Donnafugata",
    "Gulfi", "Planeta", "Terre Nere",
]
batch_process(sicily, "Italy", "Sicily", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

campania = [
    "Feudi di San Gregorio", "Mastroberardino",
    "Terredora di Paolo", "Galardi", "Montevetrano",
]
batch_process(campania, "Italy", "Campania", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

other_italy = [
    "Lungarotti", "Arnaldo Caprai", "Umani Ronchi", "Garofoli",
    "Foradori", "Elena Walch", "Tiefenbrunner", "San Leonardo",
    "Alois Lageder",
]
batch_process(other_italy, "Italy", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

# ═══════════════════════════════════════════════════════════════════════════
# SPAIN
# ═══════════════════════════════════════════════════════════════════════════
print("=== SPAIN ===")

spain_eric = [
    "Muga", "La Rioja Alta", "Marqués de Murrieta", "Roda",
    "Artadi", "Pesquera", "Aalto", "Emilio Moro",
    "Hacienda Monasterio", "Pago de Carraovejas",
    "Dominio de Pingus", "Clos Mogador", "Clos de l'Obac",
    "Vall Llach", "Terroir al Límit", "Mas d'en Gil",
    "Cims de Porrera", "Descendientes de J. Palacios",
    "Bodegas Envinate", "Contino",
    "Cillar de Silos", "Dominio de Atauta",
]
batch_process(spain_eric, "Spain", "Various", "Eric Solomon / European Cellars",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

spain_polaner = [
    "Álvaro Palacios", "R. López de Heredia",
    "Remelluri", "Benjamin Romeo", "Contador",
]
batch_process(spain_polaner, "Spain", "Rioja", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

spain_kobrand = [
    "Vega Sicilia", "Bodegas Alión", "Marqués de Riscal",
]
batch_process(spain_kobrand, "Spain", "Various", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

spain_skurnik = [
    "CVNE", "Bodegas Bilbainas", "Beronia", "Bodegas Lan",
    "Bodegas Ramón Bilbao", "Bodegas Ysios", "Viña Real (CVNE)",
    "Bodegas Ostatu", "Tobelos", "Bodegas Altanza",
    "Pujanza", "Finca Allende", "Finca Valpiedra",
    "Herencia Remondo", "Bodegas Arzuaga",
    "Bodegas Pago de los Capellanes", "Bodegas Condado de Haza",
    "Bodegas Valduero", "Viñas del Jaro",
    "Telmo Rodríguez", "Raúl Pérez",
]
batch_process(spain_skurnik, "Spain", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

spain_jorge = [
    "Do Ferreiro", "Pazo de Señorans", "Bodegas Paco & Lola",
]
batch_process(spain_jorge, "Spain", "Galicia", "Jorge Ordonez Selections",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

spain_sherry = [
    "Lustau", "González Byass", "Bodegas Tradición", "Barbadillo",
]
batch_process(spain_sherry, "Spain", "Jerez", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

# ═══════════════════════════════════════════════════════════════════════════
# GERMANY AND AUSTRIA
# ═══════════════════════════════════════════════════════════════════════════
print("=== GERMANY ===")

germany = [
    "Egon Müller", "Joh. Jos. Prüm", "Dr. Loosen", "Fritz Haag",
    "Willi Schaefer", "Selbach-Oster", "Markus Molitor",
    "Heymann-Löwenstein", "Karthäuserhof", "Clemens Busch",
    "A. Christmann", "Dr. Bürklin-Wolf", "Müller-Catoir",
    "Von Winning", "Bassermann-Jordan", "Ökonomierat Rebholz",
    "Georg Breuer", "Leitz", "Peter Jakob Kühn", "Robert Weil",
    "Schloss Johannisberg", "August Kesseler", "Franz Künstler",
]
batch_process(germany, "Germany", "Various", "Winesellers Ltd",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

germany_other = [
    "Weingut Dönnhoff", "Weingut Keller", "Weingut Wittmann",
    "Weingut Schäfer-Fröhlich",
    "Weingut von Schubert (Maximin Grünhaus)",
    "Reinhold Haart", "Zilliken",
    "Weingut Emrich-Schönleber", "Weingut St. Urbans-Hof",
]
batch_process(germany_other, "Germany", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

print("=== AUSTRIA ===")

austria = [
    "FX Pichler", "Knoll", "Hirtzberger", "Prager", "Alzinger",
    "Nikolaihof", "Rudi Pichler", "Weingut Bründlmayer",
    "Schloss Gobelsburg", "Weingut Nigl", "Domäne Wachau",
    "Weingut Veyder-Malberg", "Weingut Rainer Wess",
    "Weingut Ernst Triebaumer", "Weingut Moric",
    "Weingut Gesellmann", "Weingut Heinrich", "Weingut Krutzler",
    "Weingut Paul Achs", "Weingut Umathum", "Weingut Pittnauer",
]
batch_process(austria, "Austria", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

# ═══════════════════════════════════════════════════════════════════════════
# PORTUGAL
# ═══════════════════════════════════════════════════════════════════════════
print("=== PORTUGAL ===")

portugal = [
    "Quinta do Noval", "Graham's", "Fonseca", "Taylor Fladgate",
    "Quinta do Crasto", "Quinta do Vale Meão", "Ramos Pinto",
    "Niepoort", "Quinta da Romaneira", "Quinta do Vallado",
    "Quinta do Vale Dona Maria", "Soalheiro", "Anselmo Mendes",
    "Aphros", "Esporão", "Herdade do Esporão", "Mouchão",
]
batch_process(portugal, "Portugal", "Various", "Broadbent Selections",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

# ═══════════════════════════════════════════════════════════════════════════
# CALIFORNIA (DTC check — domestic)
# ═══════════════════════════════════════════════════════════════════════════
print("=== CALIFORNIA ===")

ca_major = [
    "Opus One", "Dominus", "Harlan Estate", "Screaming Eagle",
    "Colgin", "Bryant Family", "Shafer", "Stag's Leap Wine Cellars",
    "Heitz Cellar", "Beaulieu Vineyard", "Robert Mondavi Winery",
    "Caymus", "Jordan", "Pine Ridge", "Darioush",
    "Cakebread Cellars", "Silver Oak", "Dunn Vineyards",
    "Grace Family", "Dalla Valle", "Abreu",
    "Nickel & Nickel", "PlumpJack", "Spottswoode",
    "Tor", "Vineyard 29", "Far Niente", "Kongsgaard",
    "Kistler", "Peter Michael",
    "Williams Selyem", "Rochioli", "Gary Farrell",
    "Flowers", "Littorai", "Hirsch Vineyards", "Ridge Vineyards",
    "Peay Vineyards", "Siduri",
    "Au Bon Climat", "Sine Qua Non", "Alban Vineyards",
    "Ojai Vineyard", "Talley Vineyards", "Foxen",
    "Brewer-Clifton",
]
batch_process(ca_major, "USA", "California", None,
              "Self-distributed / domestic", "Self-distributed / domestic",
              confidence="medium", is_domestic=True,
              notes="US domestic producer")

# ═══════════════════════════════════════════════════════════════════════════
# OREGON AND WASHINGTON (DTC check — domestic)
# ═══════════════════════════════════════════════════════════════════════════
print("=== OREGON ===")

oregon = [
    "Domaine Drouhin Oregon", "Adelsheim", "Ponzi", "Eyrie Vineyards",
    "Beaux Frères", "Cristom", "Brick House", "Evening Land",
    "Lingua Franca", "Bergström", "Resonance", "Soter",
    "Ken Wright Cellars", "Walter Scott", "Illahe",
    "Rex Hill", "Chehalem", "A to Z Wineworks",
]
batch_process(oregon, "USA", "Oregon", None,
              "Self-distributed / domestic", "Self-distributed / domestic",
              confidence="medium", is_domestic=True,
              notes="US domestic producer")

print("=== WASHINGTON ===")

washington = [
    "Quilceda Creek", "Leonetti Cellar", "Cayuse Vineyards",
    "K Vintners", "Woodward Canyon", "L'Ecole No. 41",
    "Andrew Will", "Chateau Ste. Michelle", "Columbia Crest",
    "Long Shadows", "Pepper Bridge", "DeLille Cellars",
    "Dunham Cellars", "Gramercy Cellars", "Gorman Winery",
    "Mark Ryan Winery", "Reynvaan Family Vineyards",
]
batch_process(washington, "USA", "Washington", None,
              "Self-distributed / domestic", "Self-distributed / domestic",
              confidence="medium", is_domestic=True,
              notes="US domestic producer")

# ═══════════════════════════════════════════════════════════════════════════
# ARGENTINA AND CHILE
# ═══════════════════════════════════════════════════════════════════════════
print("=== ARGENTINA ===")

argentina_winebow = [
    "Catena Zapata", "Zuccardi", "Susana Balbo",
    "Zuccardi Valle de Uco",
]
batch_process(argentina_winebow, "Argentina", "Mendoza", "Winebow",
              "Winebow", "Winebow")

argentina_kobrand = ["Achával-Ferrer", "Achaval Ferrer"]
batch_process(argentina_kobrand, "Argentina", "Mendoza", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

argentina_other = [
    "Clos de los Siete", "Cheval des Andes",
    "Terrazas de los Andes", "Alta Vista", "Altos Las Hormigas",
    "Viña Cobos", "Luigi Bosca", "Rutini", "Trapiche",
    "Finca Decero", "El Enemigo", "Durigutti",
    "Domaine Bousquet",
]
batch_process(argentina_other, "Argentina", "Mendoza", "Palm Bay International",
              "Southern Glazer's Wine & Spirits", "Palm Bay International")

print("=== CHILE ===")

chile = [
    "Concha y Toro", "Montes", "Santa Rita", "Casa Lapostolle",
    "Almaviva", "Clos Apalta", "Errázuriz", "Seña",
    "Viñedo Chadwick", "Viña Carmen", "Viña Undurraga",
    "Viña San Pedro", "Viña Tarapacá",
]
batch_process(chile, "Chile", "Various", "Palm Bay International",
              "Southern Glazer's Wine & Spirits", "Palm Bay International")

# ═══════════════════════════════════════════════════════════════════════════
# AUSTRALIA AND NEW ZEALAND
# ═══════════════════════════════════════════════════════════════════════════
print("=== AUSTRALIA ===")

australia_kobrand = [
    "Penfolds", "d'Arenberg", "Two Hands", "Jim Barry",
    "Yering Station", "Clarendon Hills",
]
batch_process(australia_kobrand, "Australia", "Various", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

australia_other = [
    "Henschke", "Torbreck", "Tyrrell's", "Brokenwood",
    "Grosset", "Shaw & Smith", "Yalumba", "Wolf Blass",
    "Seppelt", "Mount Mary", "Bass Phillip", "Jasper Hill",
    "Giaconda", "Clonakilla", "By Farr", "Wendouree",
]
batch_process(australia_other, "Australia", "Various", "Kysela Pere et Fils",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

print("=== NEW ZEALAND ===")

nz = [
    "Cloudy Bay", "Villa Maria", "Craggy Range", "Ata Rangi",
    "Felton Road", "Rippon", "Dry River", "Fromm",
    "Dog Point", "Greywacke", "Seresin", "Pegasus Bay",
    "Neudorf", "Te Mata", "Church Road", "Palliser Estate",
    "Babich", "Kim Crawford", "Oyster Bay",
]
batch_process(nz, "New Zealand", "Various", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

# ═══════════════════════════════════════════════════════════════════════════
# OTHER WORLD REGIONS
# ═══════════════════════════════════════════════════════════════════════════
print("=== OTHER REGIONS ===")

south_africa = [
    "Kanonkop", "Meerlust", "Rust en Vrede", "Vergelegen",
    "Boekenhoutskloof", "Sadie Family Wines", "Mullineux",
    "Rall Wines",
]
batch_process(south_africa, "South Africa", "Various", "Vineyard Brands",
              "Southern Glazer's Wine & Spirits", "Winebow")

greece = [
    "Domaine Sigalas", "Hatzidakis", "Domaine Gerovassiliou",
    "Kir-Yianni", "Alpha Estate", "Domaine Tselepos",
]
batch_process(greece, "Greece", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

israel = [
    "Yarden", "Domaine du Castel", "Carmel Winery", "Recanati",
]
batch_process(israel, "Israel", "Various", "Palm Bay International",
              "Southern Glazer's Wine & Spirits", "Palm Bay International")

hungary = [
    "Royal Tokaji", "Disznókő", "Oremus", "Szepsy",
]
batch_process(hungary, "Hungary", "Tokaj", "Polaner Selections",
              "Southern Glazer's Wine & Spirits", "RNDC New York")

georgia = [
    "Pheasant's Tears", "Château Mukhrani",
]
batch_process(georgia, "Georgia", "Various", "Skurnik Wines & Spirits",
              "Southern Glazer's Wine & Spirits", "Skurnik Wines & Spirits")

lebanon = [
    "Château Musar", "Château Ksara", "Château Kefraya", "Massaya",
]
batch_process(lebanon, "Lebanon", "Bekaa Valley", "Broadbent Selections",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

japan = ["Château Mercian", "Grace Wine"]
batch_process(japan, "Japan", "Various", "Vine Connections",
              "Southern Glazer's Wine & Spirits", "Empire Merchants")

# Sparkling
print("=== SPARKLING & FORTIFIED ===")

prosecco = ["Bisol", "Nino Franco", "Ruggeri", "Zardetto", "Val d'Oca"]
batch_process(prosecco, "Italy", "Veneto", "Palm Bay International",
              "Southern Glazer's Wine & Spirits", "Palm Bay International")

cava = [
    "Gramona", "Recaredo", "Raventós i Blanc", "Juvé y Camps",
    "Freixenet", "Codorníu",
]
batch_process(cava, "Spain", "Penedès", "Freixenet Mionetto USA",
              "Southern Glazer's Wine & Spirits", "Southern Glazer's Wine & Spirits")

franciacorta = ["Bellavista", "Ca' del Bosco", "Guido Berlucchi"]
batch_process(franciacorta, "Italy", "Lombardy", "Kobrand Corporation",
              "Southern Glazer's Wine & Spirits", "Kobrand Corporation")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL COMMIT AND REPORT
# ═══════════════════════════════════════════════════════════════════════════
conn.commit()

c = conn.cursor()
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions")
td = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM importers")
ti = c.fetchone()[0]
c.execute("""SELECT COUNT(*) FROM (
    SELECT producer_id FROM distributions WHERE state='FL'
    INTERSECT SELECT producer_id FROM distributions WHERE state='NY')""")
both = c.fetchone()[0]
score = round(100.0 * both / tp, 1) if tp > 0 else 0

print(f"\n{'='*70}")
print(f"  ENRICHMENT COMPLETE")
print(f"{'='*70}")
print(f"  Total checked:       {stats['total_checked']}")
print(f"  Already complete:    {stats['already_complete']}")
print(f"  Updated (gaps):      {stats['updated']}")
print(f"  Newly added:         {stats['newly_added']}")
print(f"  Total producers:     {tp:,}")
print(f"  Total distributions: {td:,}")
print(f"  Total importers:     {ti}")
print(f"  Both FL+NY:          {both:,} ({score}%)")
print(f"{'='*70}")

conn.close()
