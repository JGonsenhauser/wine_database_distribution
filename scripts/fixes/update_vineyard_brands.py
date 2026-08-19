"""
update_vineyard_brands.py — Update all listed producers to Vineyard Brands importer
Cross-reference, deduplicate, reassign importer, add missing producers.
"""
import sqlite3, uuid, re
from datetime import date
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ── Get Vineyard Brands importer ID ──────────────────────────────────────
vb_row = conn.execute("SELECT importer_id FROM importers WHERE importer_name = 'Vineyard Brands'").fetchone()
if not vb_row:
    print("ERROR: Vineyard Brands not found in importers table")
    exit(1)
VB_ID = vb_row[0]
FL_DIST = "Southern Glazer's Wine & Spirits"
NY_DIST = "Winebow"

print(f"Vineyard Brands ID: {VB_ID}")
print(f"FL distributor: {FL_DIST}")
print(f"NY distributor: {NY_DIST}")

# ── Producer list from user ──────────────────────────────────────────────
# Format: (display_name, search_names, country, region)
PRODUCERS = [
    ("Paul Achs", ["Paul Achs", "Weingut Paul Achs", "Achs, Paul"], "Austria", None),
    ("Serego Alighieri", ["Serego Alighieri", "Alighieri, Serego", "Masi Serego"], "Italy", "Veneto"),
    ("Domaine Xavier & Agnès Amirault", ["Amirault", "Xavier Amirault", "Domaine Amirault"], "France", "Loire Valley"),
    ("Ascesa", ["Ascesa"], "Italy", None),
    ("Ashbourne", ["Ashbourne"], "South Africa", None),
    ("Domaine Les Astrelles", ["Les Astrelles", "Domaine Les Astrelles", "Astrelles"], "France", None),
    ("Bass Phillip", ["Bass Phillip"], "Australia", "Gippsland"),
    ("Bernier", ["Bernier"], "France", None),
    ("Domaine des Berthiers", ["Berthiers", "Domaine des Berthiers"], "France", "Loire Valley"),
    ("Denis & Didier Berthollier", ["Berthollier", "Denis Berthollier"], "France", "Savoie"),
    ("Boekenhoutskloof", ["Boekenhoutskloof"], "South Africa", "Franschhoek"),
    ("Jean-Marc Boillot", ["Jean-Marc Boillot", "Boillot, Jean-Marc", "Domaine Jean-Marc Boillot"], "France", "Burgundy"),
    ("Borghi Ad Est", ["Borghi Ad Est"], "Italy", None),
    ("Borgo Scopeto", ["Borgo Scopeto"], "Italy", "Tuscany"),
    ("Domaine de Bréseyme", ["Bréseyme", "Domaine de Breseyme"], "France", "Rhone Valley"),
    ("Domaine Michel Briday", ["Michel Briday", "Domaine Briday"], "France", "Burgundy"),
    ("Bulletin Place", ["Bulletin Place"], "Australia", None),
    ("Marqués de Cáceres", ["Marqués de Cáceres", "Marques de Caceres"], "Spain", "Rioja"),
    ("Calabria Family", ["Calabria Family", "Calabria Family Wines"], "Australia", None),
    ("Cap Maritime", ["Cap Maritime"], "South Africa", None),
    ("Caparzo", ["Caparzo"], "Italy", "Tuscany"),
    ("François Carillon", ["François Carillon", "Francois Carillon", "Carillon"], "France", "Burgundy"),
    ("Chateau Pougelon", ["Chateau Pougelon", "Château Pougelon"], "France", "Beaujolais"),
    ("Domaine Cherrier & Fils", ["Cherrier", "Domaine Cherrier"], "France", "Loire Valley"),
    ("The Chocolate Block", ["Chocolate Block", "The Chocolate Block"], "South Africa", None),
    ("Château Climens", ["Château Climens", "Chateau Climens", "Climens"], "France", "Sauternes"),
    ("Constantia Glen", ["Constantia Glen"], "South Africa", "Constantia"),
    ("Cossart Gordon", ["Cossart Gordon"], "Portugal", "Madeira"),
    ("Domaine de Courcel", ["Courcel", "Domaine de Courcel"], "France", "Burgundy"),
    ("Vincent Dauvissat", ["Vincent Dauvissat", "Dauvissat"], "France", "Burgundy"),
    ("Domaine David-Beaupère", ["David-Beaupère", "David Beaupere"], "France", None),
    ("Champagne Delamotte", ["Delamotte", "Champagne Delamotte"], "France", "Champagne"),
    ("Domaine Delaporte", ["Delaporte", "Domaine Delaporte"], "France", "Loire Valley"),
    ("Delmore", ["Delmore"], "Australia", None),
    ("Doga delle Clavule", ["Doga delle Clavule"], "Italy", "Tuscany"),
    ("Domaines Comte de Malet Roquefort", ["Malet Roquefort", "Comte de Malet Roquefort"], "France", "Bordeaux"),
    ("Ernesto Catena Vineyards, Alma Negra", ["Alma Negra", "Ernesto Catena Alma Negra"], "Argentina", "Mendoza"),
    ("Ernesto Catena Vineyards, Ánimal", ["Ánimal", "Animal", "Ernesto Catena Animal"], "Argentina", "Mendoza"),
    ("Ernesto Catena Vineyards, Finca de los Padrillos", ["Finca de los Padrillos", "Ernesto Catena Padrillos"], "Argentina", "Mendoza"),
    ("Ernesto Catena Vineyards, Siesta", ["Siesta", "Ernesto Catena Siesta"], "Argentina", "Mendoza"),
    ("Ernesto Catena Vineyards, Tahuan", ["Tahuan", "Ernesto Catena Tahuan"], "Argentina", "Mendoza"),
    ("Essay", ["Essay"], "South Africa", None),
    ("Famille Descombe", ["Famille Descombe", "Descombe"], "France", "Beaujolais"),
    ("Famille Perrin", ["Famille Perrin", "Perrin & Fils", "Perrin"], "France", "Rhone Valley"),
    ("Famille Perrin Coudoulet de Beaucastel", ["Coudoulet de Beaucastel", "Coudoulet"], "France", "Rhone Valley"),
    ("Famille Perrin, Château de Beaucastel", ["Château de Beaucastel", "Chateau de Beaucastel", "Beaucastel"], "France", "Rhone Valley"),
    ("Tenuta di Fessina", ["Fessina", "Tenuta di Fessina"], "Italy", "Sicily"),
    ("Forman Vineyard", ["Forman Vineyard", "Forman"], "USA", "Napa Valley"),
    ("Vincent Girardin", ["Vincent Girardin", "Girardin"], "France", "Burgundy"),
    ("Henri Gouges", ["Henri Gouges", "Domaine Henri Gouges", "Gouges"], "France", "Burgundy"),
    ("Gradis'ciutta", ["Gradisciutta", "Gradis'ciutta"], "Italy", "Friuli"),
    ("Alain Gras", ["Alain Gras", "Gras"], "France", "Burgundy"),
    ("Ingrid Groiss", ["Ingrid Groiss", "Groiss"], "Austria", None),
    ("Domaine Grosbois", ["Grosbois", "Domaine Grosbois"], "France", "Loire Valley"),
    ("Hambledon", ["Hambledon"], "England", "Hampshire"),
    ("Hamilton Russell Oregon", ["Hamilton Russell Oregon"], "USA", "Oregon"),
    ("Hamilton Russell Vineyards", ["Hamilton Russell Vineyards", "Hamilton Russell"], "South Africa", "Walker Bay"),
    ("Hecht & Bannier", ["Hecht & Bannier", "Hecht Bannier"], "France", "Languedoc"),
    ("Helderberg Winery", ["Helderberg Winery", "Helderberg"], "South Africa", "Stellenbosch"),
    ("Kara-Tara", ["Kara-Tara", "Kara Tara"], "South Africa", None),
    ("August Kesseler", ["August Kesseler", "Kesseler"], "Germany", "Rheingau"),
    ("Kurtatsch", ["Kurtatsch"], "Italy", "Trentino-Alto Adige"),
    ("Finca La Capilla", ["Finca La Capilla", "La Capilla"], "Spain", None),
    ("La Vieille Ferme", ["La Vieille Ferme"], "France", "Rhone Valley"),
    ("Domaine des Lambrays", ["Domaine des Lambrays", "Lambrays", "des Lambrays"], "France", "Burgundy"),
    ("Domaine de Leos", ["Leos", "Domaine de Leos"], "France", "Provence"),
    ("Maison & Domaines Les Alexandrins", ["Les Alexandrins", "Alexandrins"], "France", "Rhone Valley"),
    ("Lievland Vineyards", ["Lievland", "Lievland Vineyards"], "South Africa", "Stellenbosch"),
    ("Thibault Liger-Belair", ["Thibault Liger-Belair", "Liger-Belair"], "France", "Burgundy"),
    ("Loimer", ["Loimer"], "Austria", "Kamptal"),
    ("MAAL", ["MAAL"], "Argentina", "Mendoza"),
    ("MAN Family Wines", ["MAN Family Wines", "MAN Wines"], "South Africa", None),
    ("Massolino", ["Massolino"], "Italy", "Piedmont"),
    ("Domaine Matrot", ["Matrot", "Domaine Matrot"], "France", "Burgundy"),
    ("Mendes & Symington", ["Mendes & Symington", "Mendes Symington"], "Portugal", "Douro"),
    ("Louis Michel & Fils", ["Louis Michel", "Louis Michel & Fils"], "France", "Burgundy"),
    ("Miguel Torres Chile", ["Miguel Torres Chile", "Torres Chile"], "Chile", None),
    ("Mil Suelos, Buscado Vivo o Muerto", ["Buscado Vivo o Muerto", "Mil Suelos Buscado"], "Argentina", "Mendoza"),
    ("Mil Suelos, Estancia Uspallata", ["Estancia Uspallata", "Mil Suelos Uspallata"], "Argentina", "Mendoza"),
    ("Mil Suelos, TintoNero", ["TintoNero", "Mil Suelos TintoNero"], "Argentina", "Mendoza"),
    ("Miles Madeira", ["Miles Madeira", "Miles"], "Portugal", "Madeira"),
    ("Mohua", ["Mohua"], "New Zealand", None),
    ("Mongeard-Mugneret", ["Mongeard-Mugneret", "Mongeard Mugneret"], "France", "Burgundy"),
    ("Vincent & Sophie Morey", ["Vincent Morey", "Morey, Vincent"], "France", "Burgundy"),
    ("Nine Stones", ["Nine Stones"], "Australia", None),
    ("Patient Cottat", ["Patient Cottat"], "France", "Loire Valley"),
    ("Peregrine Wines", ["Peregrine Wines", "Peregrine"], "New Zealand", "Central Otago"),
    ("Petrus", ["Petrus"], "France", "Bordeaux"),
    ("Domaine Pichot", ["Pichot", "Domaine Pichot"], "France", "Loire Valley"),
    ("Domaine Ponsot", ["Domaine Ponsot", "Ponsot"], "France", "Burgundy"),
    ("Laurent Ponsot", ["Laurent Ponsot"], "France", "Burgundy"),
    ("Porseleinberg", ["Porseleinberg"], "South Africa", "Swartland"),
    ("Château de la Ragotière", ["Ragotière", "Château de la Ragotiere", "La Ragotiere"], "France", "Loire Valley"),
    ("Reyneke", ["Reyneke"], "South Africa", "Stellenbosch"),
    ("Rippon", ["Rippon"], "New Zealand", "Central Otago"),
    ("Rivarey", ["Rivarey"], None, None),
    ("Champagne Salon", ["Champagne Salon", "Salon"], "France", "Champagne"),
    ("Sattlerhof", ["Sattlerhof"], "Austria", "Styria"),
    ("Etienne Sauzet", ["Etienne Sauzet", "Sauzet"], "France", "Burgundy"),
    ("Southern Right", ["Southern Right"], "South Africa", None),
    ("Stark-Condé", ["Stark-Condé", "Stark Conde"], "South Africa", "Stellenbosch"),
    ("Swartberg Wingerde", ["Swartberg Wingerde", "Swartberg"], "South Africa", None),
    ("Symington Family Estates, Altano", ["Altano", "Symington Altano"], "Portugal", "Douro"),
    ("Symington Family Estates, Quinta do Ataíde", ["Quinta do Ataíde", "Ataíde", "Symington Ataide"], "Portugal", "Douro"),
    ("Symington Family Estates, Warre's", ["Warre's", "Warres", "Symington Warres"], "Portugal", "Douro"),
    ("Tablas Creek Vineyard", ["Tablas Creek", "Tablas Creek Vineyard"], "USA", "Paso Robles"),
    ("Tesselaarsdal", ["Tesselaarsdal"], "South Africa", None),
    ("Three Bridges", ["Three Bridges"], "Australia", None),
    ("Tiano & Nareno", ["Tiano & Nareno", "Tiano Nareno"], "Italy", None),
    ("Laurent Tribut", ["Laurent Tribut", "Tribut"], "France", "Burgundy"),
    ("Umani Ronchi", ["Umani Ronchi"], "Italy", "Marche"),
    ("J. de Villebois", ["Villebois", "J. de Villebois"], "France", "Loire Valley"),
    ("Domaine Weinbach", ["Domaine Weinbach", "Weinbach"], "France", "Alsace"),
    ("Wieninger", ["Wieninger"], "Austria", None),
    ("The Wolftrap", ["Wolftrap", "The Wolftrap"], "South Africa", None),
]

def norm(name):
    return unidecode(name).lower().strip()

# ── Step 2: Pre-check all producers ─────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 2 — Pre-check all producers")
print("=" * 60)

found_in_db = []
not_in_db = []
conflicts = []

for display_name, search_names, country, region in PRODUCERS:
    matched = None
    for sname in search_names:
        n = norm(sname)
        row = conn.execute("""SELECT p.producer_id, p.producer_name, i.importer_name
            FROM producers p
            LEFT JOIN distributions d ON d.producer_id = p.producer_id AND d.state = 'FL'
            LEFT JOIN importers i ON i.importer_id = d.importer_id
            WHERE LOWER(p.producer_name) = ?
            LIMIT 1""", (n,)).fetchone()
        if row:
            matched = dict(row)
            break

    if matched:
        current_imp = matched.get("importer_name", "None")
        found_in_db.append({
            "display": display_name, "pid": matched["producer_id"],
            "db_name": matched["producer_name"], "current_importer": current_imp,
            "country": country, "region": region,
        })
        if current_imp and "vineyard brands" not in current_imp.lower():
            conflicts.append(f"  {display_name:45s} currently: {current_imp}")
    else:
        not_in_db.append({
            "display": display_name, "search_names": search_names,
            "country": country, "region": region,
        })

print(f"Found in DB: {len(found_in_db)}")
print(f"Not in DB: {len(not_in_db)}")
print(f"Conflicts (different importer): {len(conflicts)}")

if conflicts:
    print("\nConflicts to resolve:")
    for c in conflicts:
        print(c)

if not_in_db:
    print("\nProducers to add:")
    for p in not_in_db:
        print(f"  NEW: {p['display']} ({p['country']})")

# ── Step 3: Update existing producers ────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 3 — Update existing producers to Vineyard Brands")
print("=" * 60)

updated = 0
for entry in found_in_db:
    pid = entry["pid"]

    for state, dist in [("FL", FL_DIST), ("NY", NY_DIST)]:
        existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
        if existing:
            conn.execute("""UPDATE distributions
                SET importer_id = ?, distributor_name = ?, confidence = 'high',
                    needs_review = 0, source_name = 'vineyard_brands_portfolio_update',
                    last_verified = ?, notes = 'Confirmed Vineyard Brands portfolio',
                    updated_at = datetime('now')
                WHERE dist_id = ?""",
                (VB_ID, dist, TODAY, existing[0]))
        else:
            did = str(uuid.uuid4())
            conn.execute("""INSERT INTO distributions
                (dist_id, producer_id, importer_id, state, distributor_name,
                 confidence, source_name, last_verified, notes)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (did, pid, VB_ID, state, dist, "high",
                 "vineyard_brands_portfolio_update", TODAY,
                 "Confirmed Vineyard Brands portfolio"))

    # Update country/region if missing
    if entry["country"]:
        conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?",
                     (entry["country"], entry["region"], pid))

    updated += 1

conn.commit()
print(f"Updated: {updated} producers reassigned to Vineyard Brands")

# ── Step 4: Add missing producers ────────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 4 — Add missing producers")
print("=" * 60)

added = 0
for entry in not_in_db:
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, entry["display"], entry["country"], entry["region"]))

    for state, dist in [("FL", FL_DIST), ("NY", NY_DIST)]:
        did = str(uuid.uuid4())
        conn.execute("""INSERT INTO distributions
            (dist_id, producer_id, importer_id, state, distributor_name,
             confidence, source_name, last_verified, notes)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (did, pid, VB_ID, state, dist, "high",
             "vineyard_brands_portfolio_update", TODAY,
             "Vineyard Brands confirmed portfolio"))

    added += 1
    print(f"  ADDED: {entry['display']} ({entry['country']})")

conn.commit()
print(f"Added: {added} new producers")

# ── Step 5: Deduplication check ──────────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 5 — Deduplication check")
print("=" * 60)

# Check for common duplicate patterns in the list
dedup_checks = [
    ("Ponsot", "Domaine Ponsot"),
    ("Lambrays", "Domaine des Lambrays"),
    ("des Lambrays", "Domaine des Lambrays"),
    ("Matrot", "Domaine Matrot"),
    ("Sauzet", "Etienne Sauzet"),
    ("Dauvissat", "Vincent Dauvissat"),
    ("Massolino", "Massolino"),
    ("Petrus", "Petrus"),
]

dupes_found = 0
for short, full in dedup_checks:
    rows = conn.execute("""SELECT producer_id, producer_name FROM producers
        WHERE LOWER(producer_name) LIKE ?""", (f"%{norm(short)}%",)).fetchall()
    if len(rows) > 1:
        names = [r[1] for r in rows]
        print(f"  Potential dupe: {names}")
        dupes_found += 1

if dupes_found == 0:
    print("  No duplicates found")

# ── Final report ─────────────────────────────────────────────────────────
conn.commit()
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
vb_count = conn.execute("""SELECT COUNT(DISTINCT d.producer_id) FROM distributions d
    WHERE d.importer_id = ?""", (VB_ID,)).fetchone()[0]

print(f"\n{'='*60}")
print(f"  VINEYARD BRANDS UPDATE COMPLETE")
print(f"{'='*60}")
print(f"  Producers updated (reassigned): {updated}")
print(f"  Producers added (new):          {added}")
print(f"  Conflicts resolved:             {len(conflicts)}")
print(f"  Vineyard Brands total portfolio: {vb_count}")
print(f"  Total producers in DB:          {total:,}")
print(f"{'='*60}")

conn.close()
