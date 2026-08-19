"""
process_grandcru.py — Add Grand Cru Selections producers
Importer: Grand Cru Selections
FL Distributor: JB Maverick of Florida
NY Distributor: Grand Cru Selections (self-distributes)
All high confidence, manually confirmed.
"""
import sqlite3, uuid, re
from pathlib import Path
from unidecode import unidecode
from datetime import date

ROOT = Path(__file__).resolve().parents[2]

DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

producers_to_add = [
    ("Cascina Fontana", "Italy", "Piedmont"),
    ("Poderi Colla", "Italy", "Piedmont"),
    ("Piero Busso", "Italy", "Piedmont"),
    ("Cascina Penna-Currado", "Italy", "Piedmont"),
    ("Silvano Follador", "Italy", "Veneto"),
    ("Sorro", "Italy", "Veneto"),
    ("Borgo del Tiglio", "Italy", "Friuli"),
    ("Ronco del Gnemiz", "Italy", "Friuli"),
    ("Miani", "Italy", "Friuli"),
    ("Ottaviano Lambruschi", "Italy", "Liguria"),
    ("Il Paradiso di Manfredi", "Italy", "Tuscany"),
    ("Fattoria di Sammontana", "Italy", "Tuscany"),
    ("Monteraponi", "Italy", "Tuscany"),
    ("Padelletti", "Italy", "Tuscany"),
    ("Riecine", "Italy", "Tuscany"),
    ("Terralibera", "Italy", "Le Marche"),
    ("Azienda Agricola Tinessa", "Italy", "Campania"),
    ("Eolia", "Italy", "Sicily"),
    ("Champagne A Bergere", "France", "Champagne"),
    ("Chartogne-Taillet", "France", "Champagne"),
    ("Champagne Dhondt-Grellet", "France", "Champagne"),
    ("Champagne Ephemere", "France", "Champagne"),
    ("Champagne Michel Gonet", "France", "Champagne"),
    ("Champagne Miniere F&R", "France", "Champagne"),
    ("Robert Moncuit", "France", "Champagne"),
    ("Pierre Peters", "France", "Champagne"),
    ("Champagne Adrien Renoir", "France", "Champagne"),
    ("Savart", "France", "Champagne"),
    ("Jean-Marc Seleque", "France", "Champagne"),
    ("Domaine Marquis d'Angerville", "France", "Burgundy"),
    ("Domaine Didier Fornerol", "France", "Burgundy"),
    ("Domaine Genot-Boulanger", "France", "Burgundy"),
    ("Domaine Hudelot-Baillet", "France", "Burgundy"),
    ("Domaine des Comtes Lafon", "France", "Burgundy"),
    ("Dominique Lafon", "France", "Burgundy"),
    ("Domaine Roulot", "France", "Burgundy"),
    ("Domaine Georges Roumier", "France", "Burgundy"),
    ("Domaine Camille Thiriet", "France", "Burgundy"),
    ("Domaine Moreau-Naudet", "France", "Chablis"),
    ("Domaine Eleni et Edouard Vocoret", "France", "Chablis"),
    ("Vincent Mothe", "France", "Chablis"),
    ("Domaine du Pelican", "France", "Jura"),
    ("Domaine Chapel", "France", "Beaujolais"),
    ("Anne-Sophie Dubois", "France", "Beaujolais"),
    ("Mee Godard", "France", "Beaujolais"),
    ("Sylvain Martel", "France", "Beaujolais"),
    ("Domaine Brun-Avril", "France", "Rhone Valley"),
    ("Clusel Roch", "France", "Rhone Valley"),
    ("Domaine Baraveau", "France", "Provence"),
    ("Clos Venturi", "France", "Corsica"),
    ("Domaine Bailly-Reverdy", "France", "Loire Valley"),
    ("Jean-Baptiste Hardy", "France", "Loire Valley"),
    ("Domaine Le Petit Saint Vincent", "France", "Loire Valley"),
    ("Domaine Siret-Courtaud", "France", "Loire Valley"),
    ("Chateau Lafleur", "France", "Bordeaux"),
    ("Le Galouchey", "France", "Bordeaux"),
    ("Chateau Bourgneuf", "France", "Bordeaux"),
    ("Dominio del Challao", "Spain", None),
    ("Marko Fon", "Slovenia", "Kras"),
    ("Eva Fricke", "Germany", "Rheingau"),
    ("CHACRA", "Argentina", "Patagonia"),
    ("By Farr", "Australia", "Geelong"),
]

def normalize(name):
    if not name:
        return ""
    n = unidecode(name).lower().strip()
    n = re.sub(r"[^\w\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    return n

# Get or create importer
importer_row = conn.execute(
    "SELECT importer_id FROM importers WHERE LOWER(importer_name) = ?",
    ("grand cru selections",)
).fetchone()

if importer_row:
    importer_id = importer_row[0]
    print("Importer found: Grand Cru Selections")
else:
    importer_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website, national_coverage) VALUES (?,?,?,?)",
        (importer_id, "Grand Cru Selections", "https://www.grandcruselections.com", 1)
    )
    print("Importer created: Grand Cru Selections")

today = date.today().isoformat()
added_list = []
updated_list = []
fl_created = fl_updated = ny_created = ny_updated = 0

for producer_name, country, region in producers_to_add:
    n = normalize(producer_name)

    # Exact match
    existing = conn.execute(
        "SELECT producer_id, producer_name FROM producers WHERE LOWER(producer_name) = ?", (n,)
    ).fetchone()

    # Partial match fallback
    if not existing and len(n) > 6:
        candidates = conn.execute(
            "SELECT producer_id, producer_name FROM producers WHERE LOWER(producer_name) LIKE ?",
            (n[:20] + "%",)
        ).fetchall()
        for cand in candidates:
            cn = normalize(cand[1])
            words_a = set(n.split())
            words_b = set(cn.split())
            common = len(words_a & words_b)
            total = max(len(words_a), len(words_b))
            if total > 0 and common / total >= 0.5:
                existing = cand
                break

    if existing:
        producer_id = existing[0]
        db_name = existing[1]
        conn.execute(
            "UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
            (country, region, producer_id)
        )
        updated_list.append(f"{producer_name} -> {db_name}")
        print(f"  EXISTING: {producer_name} (matched: {db_name})")
    else:
        producer_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
            (producer_id, producer_name.strip(), country, region)
        )
        added_list.append(producer_name)
        print(f"  NEW: {producer_name} ({country}, {region})")

    # FL distribution
    fl_ex = conn.execute(
        "SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (producer_id, "FL")
    ).fetchone()
    if fl_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence=?, needs_review=0, "
            "source_name=?, source_url=?, last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("JB Maverick of Florida", importer_id, "high", "grand_cru_manual",
             "https://www.grandcruselections.com", today,
             "FL: JB Maverick confirmed. Importer: Grand Cru Selections.", fl_ex[0])
        )
        fl_updated += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_url, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "FL", "JB Maverick of Florida", "high",
             "https://www.grandcruselections.com", "grand_cru_manual", today, 0,
             "FL: JB Maverick confirmed. Importer: Grand Cru Selections.")
        )
        fl_created += 1

    # NY distribution
    ny_ex = conn.execute(
        "SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (producer_id, "NY")
    ).fetchone()
    if ny_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence=?, needs_review=0, "
            "source_name=?, source_url=?, last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("Grand Cru Selections", importer_id, "high", "grand_cru_manual",
             "https://www.grandcruselections.com", today,
             "NY: Grand Cru Selections self-distributes.", ny_ex[0])
        )
        ny_updated += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_url, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "NY", "Grand Cru Selections", "high",
             "https://www.grandcruselections.com", "grand_cru_manual", today, 0,
             "NY: Grand Cru Selections self-distributes.")
        )
        ny_created += 1

conn.commit()

# Summary
print(f"\n{'='*60}")
print(f"  GRAND CRU SELECTIONS - SUMMARY")
print(f"{'='*60}")
print(f"  Producers processed: {len(producers_to_add)}")
print(f"  New added:           {len(added_list)}")
print(f"  Existing updated:    {len(updated_list)}")
print(f"  FL created/updated:  {fl_created}/{fl_updated}")
print(f"  NY created/updated:  {ny_created}/{ny_updated}")

# Verification
print(f"\n  Verification:")
verify_names = ["Chartogne-Taillet", "Domaine Roulot", "Pierre Peters", "By Farr", "CHACRA"]
for vname in verify_names:
    row = conn.execute(
        "SELECT p.producer_name, p.producer_country, p.producer_region, "
        "i.importer_name, f.distributor_name, f.confidence, n.distributor_name, n.confidence "
        "FROM producers p "
        "LEFT JOIN distributions f ON f.producer_id=p.producer_id AND f.state='FL' "
        "LEFT JOIN distributions n ON n.producer_id=p.producer_id AND n.state='NY' "
        "LEFT JOIN importers i ON i.importer_id=f.importer_id "
        "WHERE LOWER(p.producer_name) = LOWER(?)", (vname,)
    ).fetchone()
    if row:
        print(f"    {row[0]:25s} {row[1]:10s} {row[2] or '':12s} Imp:{row[3] or '?':22s} FL:{row[4]}({row[5]}) NY:{row[6]}({row[7]})")
    else:
        print(f"    {vname}: NOT FOUND")

total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\n  Total DB producers: {total:,}")
conn.close()
