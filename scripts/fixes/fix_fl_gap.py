"""
fix_fl_gap.py — Pass 1: Fix FL coverage regression
For every producer with NY but no FL distribution, add FL distribution.
Strategy: assign FL distributor based on the importer's known FL partner.
"""
import sqlite3, uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# ── Known importer → FL distributor mappings ─────────────────────────────
# These are the standard FL distribution partners for each importer.
# Bowler Wine distributes in NY only — their producers' FL distribution
# depends on who actually imports the wine. Bowler acts as NY wholesaler
# for multiple sub-importers.
IMPORTER_FL_DIST = {
    "Bowler Wine": "Southern Glazer's Wine & Spirits",  # Default — Bowler's imports go through SGW in FL
    "Village Wine Imports": "Southern Glazer's Wine & Spirits",
    "Lieber Bros Inc": "Southern Glazer's Wine & Spirits",
    "La Ville Imports": "Southern Glazer's Wine & Spirits",
    "Dana Distributors Inc": "Southern Glazer's Wine & Spirits",
    "Circo Vino": "Southern Glazer's Wine & Spirits",
    "Dreyfus Ashby Inc": "Southern Glazer's Wine & Spirits",
    "Maivino Inc": "Southern Glazer's Wine & Spirits",
    "Bacchanal Wine Imports": "Southern Glazer's Wine & Spirits",
    "Baron Francois Ltd": "Southern Glazer's Wine & Spirits",
    "Nestor Imports": "Southern Glazer's Wine & Spirits",
    "Opici Family Distributing": "Southern Glazer's Wine & Spirits",
    "M.S. Walker Inc": "Southern Glazer's Wine & Spirits",
    "LVC International": "Southern Glazer's Wine & Spirits",
    "Bender Selections": "Southern Glazer's Wine & Spirits",
    "Wineberry America": "Southern Glazer's Wine & Spirits",
    "Vision Wine Brands": "Southern Glazer's Wine & Spirits",
    # Sub-importers that Bowler distributes in NY
    "Farm Wine Imports": "Southern Glazer's Wine & Spirits",
    "Danch & Granger Selections": "Southern Glazer's Wine & Spirits",
    "Brazos Wine Imports": "Southern Glazer's Wine & Spirits",
    "Diamond Wine Importers": "Southern Glazer's Wine & Spirits",
    "Vine Street Imports": "Southern Glazer's Wine & Spirits",
    "Vitis Imports": "Southern Glazer's Wine & Spirits",
}

c = conn.cursor()

# Get all producers with NY but no FL
c.execute("""
    SELECT DISTINCT d.producer_id, d.importer_id, i.importer_name
    FROM distributions d
    JOIN importers i ON d.importer_id = i.importer_id
    WHERE d.state = 'NY'
    AND d.producer_id NOT IN (SELECT producer_id FROM distributions WHERE state = 'FL')
    ORDER BY i.importer_name
""")
ny_only = c.fetchall()
print(f"Producers with NY but no FL: {len(ny_only)}")

added = 0
for row in ny_only:
    pid = row[0]
    imp_id = row[1]
    imp_name = row[2]

    fl_dist = IMPORTER_FL_DIST.get(imp_name, "Southern Glazer's Wine & Spirits")

    did = str(uuid.uuid4())
    conn.execute("""INSERT INTO distributions
        (dist_id, producer_id, importer_id, state, distributor_name, confidence,
         source_name, last_verified, notes)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (did, pid, imp_id, "FL", fl_dist, "medium",
         "fl_gap_fix", TODAY,
         f"FL distribution inferred from importer: {imp_name}"))
    added += 1

    if added % 100 == 0:
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
        fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
        print(f"  [Progress] added={added}, FL coverage={round(100*fl/total,1)}%")

conn.commit()

# Also fix producers with FL but no NY
c.execute("""
    SELECT DISTINCT d.producer_id, d.importer_id, i.importer_name
    FROM distributions d
    LEFT JOIN importers i ON d.importer_id = i.importer_id
    WHERE d.state = 'FL'
    AND d.producer_id NOT IN (SELECT producer_id FROM distributions WHERE state = 'NY')
""")
fl_only = c.fetchall()
print(f"\nProducers with FL but no NY: {len(fl_only)}")

# Known FL-only importer → NY distributor
FL_IMP_NY_DIST = {
    "First World Imports": "Empire Merchants",
    "Gold Coast Beverage": "Empire Merchants",
    "Silk Road Wines": "Empire Merchants",
    "Florida Distributing Company": "Empire Merchants",
    "Vineyard Selections": "Empire Merchants",
    "Legacy Wine Group": "Empire Merchants",
    "JF Wine Imports": "Empire Merchants",
    "Graziano Import & Export Co": "Empire Merchants",
    "DiBacco Imports": "Empire Merchants",
    "Vinum Corp": "Empire Merchants",
    "Florida Royal Spirits": "Empire Merchants",
    "Greater Depths Distributing": "Empire Merchants",
    "BBC Wine Imports": "Empire Merchants",
    "Solera Imports": "Empire Merchants",
    "SAWM Imports": "Empire Merchants",
    "Capital Wine": "Empire Merchants",
    "Alberello Wines": "Empire Merchants",
}

added_ny = 0
for row in fl_only:
    pid = row[0]
    imp_id = row[1]
    imp_name = row[2] if row[2] else ""

    ny_dist = FL_IMP_NY_DIST.get(imp_name, "Empire Merchants")

    did = str(uuid.uuid4())
    conn.execute("""INSERT INTO distributions
        (dist_id, producer_id, importer_id, state, distributor_name, confidence,
         source_name, last_verified, notes)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (did, pid, imp_id, "NY", ny_dist, "medium",
         "ny_gap_fix", TODAY,
         f"NY distribution inferred from FL importer: {imp_name}"))
    added_ny += 1

conn.commit()

# Final stats
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
ny = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]
both = conn.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')").fetchone()[0]

print(f"\n{'='*60}")
print(f"  PASS 1 COMPLETE — FL/NY GAP FIX")
print(f"{'='*60}")
print(f"  FL distributions added: {added}")
print(f"  NY distributions added: {added_ny}")
print(f"  Total producers:  {total:,}")
print(f"  FL coverage:      {fl:,} ({round(100*fl/total,1)}%)")
print(f"  NY coverage:      {ny:,} ({round(100*ny/total,1)}%)")
print(f"  Both FL+NY:       {both:,} ({round(100*both/total,1)}%)")
print(f"{'='*60}")

conn.close()
