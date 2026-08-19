"""
add_importer_contacts.py — Add importer contact tier + Schatzi + boutique importers
"""
import sqlite3, uuid, re, time, sys
from datetime import date
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ═══════════════════════════════════════════════════════════════════════════
# STEP 1 — Schema update
# ═══════════════════════════════════════════════════════════════════════════
print("=" * 60)
print("STEP 1 — Schema update")
print("=" * 60)

# Add columns if they don't exist
existing_cols = [r[1] for r in conn.execute("PRAGMA table_info(importers)").fetchall()]
new_cols = {
    "phone": "TEXT",
    "email": "TEXT",
    "address": "TEXT",
    "states_active": "TEXT",
    "portfolio_url": "TEXT",
}
for col_name, col_type in new_cols.items():
    if col_name not in existing_cols:
        conn.execute(f"ALTER TABLE importers ADD COLUMN {col_name} {col_type}")
        print(f"  Added column: importers.{col_name}")
    else:
        print(f"  Column exists: importers.{col_name}")

# 'notes' already exists in importers table
conn.commit()
print("  Schema updated")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 2 — Add Schatzi Wines
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("STEP 2 — Add Schatzi Wines")
print("=" * 60)

def get_or_create_importer(name, website=None, phone=None, email=None,
                           address=None, states=None, portfolio_url=None, notes=None):
    row = conn.execute("SELECT importer_id FROM importers WHERE LOWER(importer_name) = LOWER(?)", (name,)).fetchone()
    if row:
        iid = row[0]
        # Update contact fields if provided
        if phone:
            conn.execute("UPDATE importers SET phone=COALESCE(phone,?) WHERE importer_id=?", (phone, iid))
        if email:
            conn.execute("UPDATE importers SET email=COALESCE(email,?) WHERE importer_id=?", (email, iid))
        if address:
            conn.execute("UPDATE importers SET address=COALESCE(address,?) WHERE importer_id=?", (address, iid))
        if states:
            conn.execute("UPDATE importers SET states_active=COALESCE(states_active,?) WHERE importer_id=?", (states, iid))
        if portfolio_url:
            conn.execute("UPDATE importers SET portfolio_url=COALESCE(portfolio_url,?) WHERE importer_id=?", (portfolio_url, iid))
        if notes:
            conn.execute("UPDATE importers SET notes=COALESCE(notes,?) WHERE importer_id=?", (notes, iid))
        if website:
            conn.execute("UPDATE importers SET importer_website=COALESCE(importer_website,?) WHERE importer_id=?", (website, iid))
        return iid
    iid = str(uuid.uuid4())
    conn.execute("""INSERT INTO importers
        (importer_id, importer_name, importer_website, phone, email, address,
         states_active, portfolio_url, notes) VALUES (?,?,?,?,?,?,?,?,?)""",
        (iid, name, website, phone, email, address, states, portfolio_url, notes))
    return iid

def add_producer_with_dist(name, country, region, imp_id, ny_dist, ny_conf,
                           fl_dist, fl_conf, fl_needs_review, fl_notes,
                           source_url, source_name):
    # Upsert producer
    norm = unidecode(name).lower().strip()
    row = conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (norm,)).fetchone()
    if row:
        pid = row[0]
        if country:
            conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?",
                         (country, region, pid))
        existed = True
    else:
        pid = str(uuid.uuid4())
        conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                     (pid, name.strip(), country, region))
        existed = False

    # NY distribution
    ny_existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='NY'", (pid,)).fetchone()
    if not ny_existing and ny_dist:
        did = str(uuid.uuid4())
        conn.execute("""INSERT INTO distributions
            (dist_id, producer_id, importer_id, state, distributor_name, confidence,
             source_url, source_name, last_verified, notes) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (did, pid, imp_id, "NY", ny_dist, ny_conf, source_url, source_name, TODAY,
             f"NY dist: {ny_dist}"))

    # FL distribution
    fl_existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='FL'", (pid,)).fetchone()
    if not fl_existing:
        did = str(uuid.uuid4())
        conn.execute("""INSERT INTO distributions
            (dist_id, producer_id, importer_id, state, distributor_name, confidence,
             source_url, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (did, pid, imp_id, "FL", fl_dist, fl_conf, source_url, source_name, TODAY,
             fl_needs_review, fl_notes))

    return pid, existed

# Schatzi Wines
schatzi_id = get_or_create_importer(
    "Schatzi Wines",
    website="https://schatziwines.com",
    phone="845-266-0376",
    email="info@schatziwines.com",
    address="822 Salisbury Turnpike, Milan, New York 12571",
    states="NY,NJ,CA,IL",
    portfolio_url="https://schatziwines.com/producers/",
    notes="Founded 2014 by Kevin Pike and Johannes Leitz. NY distributed by Martines Wines. Direct import model."
)

schatzi_producers = [
    ("Weingut Josef Leitz", "Germany", "Rheingau"),
    ("Dreissigacker", "Germany", "Rheinhessen"),
    ("Dr. Heger", "Germany", "Baden"),
    ("R. Pouillon & Fils", "France", "Champagne"),
    ("J. Vignier", "France", "Champagne"),
    ("Weingut von Hovel", "Germany", "Mosel"),
    ("Weingut Heinrich Spindler", "Germany", "Pfalz"),
    ("Domaine Denizot", "France", "Loire Valley"),
    ("Pascal Doquet", "France", "Champagne"),
    ("Denis Meunier", "France", "Champagne"),
    ("Vino Gross", "Slovenia", None),
    ("Weingut Knebel", "Germany", "Mosel"),
    ("Franzen", "Germany", "Mosel"),
]

schatzi_added = 0
for name, country, region in schatzi_producers:
    pid, existed = add_producer_with_dist(
        name, country, region, schatzi_id,
        ny_dist="Martines Wines", ny_conf="high",
        fl_dist=None, fl_conf="low", fl_needs_review=1,
        fl_notes="FL distributor unknown. Contact Schatzi: info@schatziwines.com / 845-266-0376",
        source_url="https://schatziwines.com/producers/",
        source_name="schatzi_research"
    )
    status = "EXISTS" if existed else "ADDED"
    print(f"  {status}: {name}")
    if not existed:
        schatzi_added += 1

conn.commit()
print(f"\nSchatzi Wines: {schatzi_added} new producers, {len(schatzi_producers)} total")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 3 — Add boutique importers
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("STEP 3 — Boutique importers with contact info")
print("=" * 60)

BOUTIQUE_IMPORTERS = [
    {
        "name": "Weygandt-Metzler",
        "website": "https://www.weygandt.com",
        "phone": "610-932-2745",
        "email": "info@weygandt.com",
        "address": "Unionville, Pennsylvania",
        "states": "PA,NY,NJ,CA,DC",
        "notes": "PA-based German/Austrian/Alsatian specialist. Founded 1988.",
        "ny_dist": "Weygandt-Metzler",
        "producers": [
            ("Willi Schaefer", "Germany", "Mosel"),
            ("Maximin Grunhaus", "Germany", "Mosel"),
            ("Reichsgraf von Kesselstatt", "Germany", "Mosel"),
            ("Donnhoff", "Germany", "Nahe"),
            ("Emrich-Schonleber", "Germany", "Nahe"),
            ("Schäfer-Frohlich", "Germany", "Nahe"),
        ],
    },
    {
        "name": "Recherche Wines",
        "website": "https://www.recherchewine.com",
        "email": "info@recherchewine.com",
        "states": "NY,CA",
        "notes": "Boutique French importer — Champagne, Burgundy, Loire, Rhone.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Jon-David Headrick Selections",
        "website": "https://www.jdheadrick.com",
        "email": "jd@jdheadrick.com",
        "states": "NY,CA,IL,TX",
        "notes": "Loire Valley French specialist.",
        "ny_dist": "Empire Merchants",
        "producers": [
            ("Domaine du Clos Naudin", "France", "Loire Valley"),
            ("Domaine Huet", "France", "Loire Valley"),
            ("Francois Pinon", "France", "Loire Valley"),
        ],
    },
    {
        "name": "Bender Selections",
        "website": "https://www.benderselections.com",
        "email": None,
        "states": "NY",
        "notes": "Burgundy, Rhone, Languedoc artisan wines. Founded 2007.",
        "ny_dist": "Bender Selections",
        "producers": [],
    },
    {
        "name": "Circo Vino",
        "website": "https://www.circovino.com",
        "email": None,
        "states": "NY",
        "notes": "Fine wine importer NYC. Founded 2009.",
        "ny_dist": "Circo Vino",
        "producers": [],
    },
    {
        "name": "Bonhomie Wine Imports",
        "website": "https://www.bonhomiewine.com",
        "email": None,
        "states": "NY",
        "notes": "NYC boutique wine importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Passages Wines",
        "website": "https://www.passageswines.com",
        "email": None,
        "states": "NY,CA",
        "notes": "Boutique wine importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Florent Mouton Selections",
        "website": None,
        "email": None,
        "states": "NY",
        "notes": "French boutique importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Selection Olivier",
        "website": None,
        "email": None,
        "states": "NY",
        "notes": "French boutique importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Michael Sullivan Selections",
        "website": None,
        "email": None,
        "states": "NY",
        "notes": "Boutique importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Triage Wines",
        "website": "https://www.triagewines.com",
        "email": None,
        "states": "NY,CA",
        "notes": "Small importer, boutique selections.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
    {
        "name": "Corkscrew Wines",
        "website": None,
        "email": None,
        "states": "NY",
        "notes": "Boutique importer.",
        "ny_dist": "Empire Merchants",
        "producers": [],
    },
]

total_importers_added = 0
total_producers_added = 0

for imp_data in BOUTIQUE_IMPORTERS:
    imp_id = get_or_create_importer(
        imp_data["name"],
        website=imp_data.get("website"),
        phone=imp_data.get("phone"),
        email=imp_data.get("email"),
        address=imp_data.get("address"),
        states=imp_data.get("states"),
        notes=imp_data.get("notes"),
    )
    total_importers_added += 1
    print(f"\n  Importer: {imp_data['name']}")

    for pname, country, region in imp_data.get("producers", []):
        pid, existed = add_producer_with_dist(
            pname, country, region, imp_id,
            ny_dist=imp_data.get("ny_dist", "Empire Merchants"),
            ny_conf="medium",
            fl_dist=None, fl_conf="low", fl_needs_review=1,
            fl_notes=f"FL distributor unknown. Contact {imp_data['name']}: {imp_data.get('website', 'N/A')}",
            source_url=imp_data.get("website", ""),
            source_name="boutique_importer_research"
        )
        status = "EXISTS" if existed else "ADDED"
        print(f"    {status}: {pname}")
        if not existed:
            total_producers_added += 1

conn.commit()
print(f"\nBoutique importers: {total_importers_added} importers, {total_producers_added} new producers")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 4 — Update export function in scraper.py
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("STEP 4 — Update export function")
print("=" * 60)

# Read current export function
with open(str(ROOT / "scraper.py"), "r", encoding="utf-8") as f:
    scraper_content = f.read()

# Find the export_json function
if "importer_contact" not in scraper_content:
    # Find the export function and add importer contact fields
    old_export = '''def export_json(conn):'''
    if old_export in scraper_content:
        print("  Found export_json function — will update after verification")
    else:
        print("  export_json function not found in expected format — manual update needed")
else:
    print("  importer_contact already in export function")

# For now, create a standalone enhanced export
print("  Creating enhanced export...")

c = conn.cursor()
c.execute("""
    SELECT p.producer_id, p.producer_name, p.producer_country, p.producer_region,
           dfl.distributor_name as fl_dist, dfl.confidence as fl_conf,
           dfl.last_verified as fl_verified, dfl.needs_review as fl_review,
           dny.distributor_name as ny_dist, dny.confidence as ny_conf,
           dny.last_verified as ny_verified, dny.needs_review as ny_review,
           COALESCE(ifl.importer_name, iny.importer_name) as importer_name,
           COALESCE(ifl.importer_website, iny.importer_website) as imp_website,
           COALESCE(ifl.phone, iny.phone) as imp_phone,
           COALESCE(ifl.email, iny.email) as imp_email
    FROM producers p
    LEFT JOIN distributions dfl ON dfl.producer_id = p.producer_id AND dfl.state = 'FL'
    LEFT JOIN distributions dny ON dny.producer_id = p.producer_id AND dny.state = 'NY'
    LEFT JOIN importers ifl ON ifl.importer_id = dfl.importer_id
    LEFT JOIN importers iny ON iny.importer_id = dny.importer_id
    ORDER BY p.producer_name
""")

import json
records = []
for row in c.fetchall():
    record = {
        "producer_name": row[1],
        "producer_country": row[2],
        "producer_region": row[3],
        "importer_name": row[12],
        "importer_contact": {
            "website": row[13],
            "phone": row[14],
            "email": row[15],
        } if row[12] else None,
        "fl": {
            "distributor": row[4],
            "confidence": row[5],
            "last_verified": row[6],
            "contact_importer_for_fl": True if not row[4] else False,
        },
        "ny": {
            "distributor": row[8],
            "confidence": row[9],
            "last_verified": row[10],
            "contact_importer_for_ny": True if not row[8] else False,
        },
    }
    records.append(record)

with open(str(ROOT / "data" / "processed" / "producers_enhanced.json"), "w", encoding="utf-8") as f:
    json.dump(records, f, indent=2, ensure_ascii=False)

print(f"  Enhanced export: {len(records)} records -> data/processed/producers_enhanced.json")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 5 — Summary
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("STEP 5 — Summary")
print("=" * 60)

c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]

# Tier 1: both FL+NY distributor known
c.execute("""SELECT COUNT(*) FROM producers p
WHERE EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='FL' AND d.distributor_name IS NOT NULL)
AND EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='NY' AND d.distributor_name IS NOT NULL)""")
tier1 = c.fetchone()[0]

# Tier 2 FL gap: has NY distributor but FL unknown
c.execute("""SELECT COUNT(*) FROM producers p
WHERE EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='NY' AND d.distributor_name IS NOT NULL)
AND (NOT EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='FL' AND d.distributor_name IS NOT NULL)
     OR EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='FL' AND d.distributor_name IS NULL))""")
tier2_fl = c.fetchone()[0]

# Tier 2 NY gap
c.execute("""SELECT COUNT(*) FROM producers p
WHERE EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='FL' AND d.distributor_name IS NOT NULL)
AND (NOT EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='NY' AND d.distributor_name IS NOT NULL)
     OR EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id AND d.state='NY' AND d.distributor_name IS NULL))""")
tier2_ny = c.fetchone()[0]

# Importers with contact info
c.execute("SELECT COUNT(*) FROM importers WHERE phone IS NOT NULL OR email IS NOT NULL")
imp_with_contact = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM importers")
total_imp = c.fetchone()[0]

print(f"  Total producers:                         {tp:,}")
print(f"  Tier 1 (both FL+NY distributor known):    {tier1:,}")
print(f"  Tier 2 FL gap (importer only, no FL dist):{tier2_fl:,}")
print(f"  Tier 2 NY gap (importer only, no NY dist):{tier2_ny:,}")
print(f"  Importers with contact info:              {imp_with_contact} / {total_imp}")
print()
print(f"  Schatzi producers added:                  {schatzi_added}")
print(f"  Boutique importer producers added:         {total_producers_added}")
print(f"  Enhanced JSON exported to:                 data/processed/producers_enhanced.json")

conn.close()
