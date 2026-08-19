"""
Fix Vineyard Brands importer assignments based on official PDF portfolio.
- Remove 48 producers incorrectly assigned to VB
- Fix 5 country/region mismatches
- Fix 1 duplicate (Mil Suelos Spain -> Argentina)
- Add 2 missing producers (Southern Right, Atlantis)
"""
import sqlite3
import uuid
from datetime import datetime, timezone

conn = sqlite3.connect('data/db/wineroutes.db')
c = conn.cursor()
vb_id = 'bbe780b4-bdda-42ae-82a5-d5c56fdf1ed1'
now = datetime.now(timezone.utc).isoformat()

# ── 1. Remove distribution records for 48 producers NOT in the PDF ──
remove_producer_ids = []
remove_names = [
    'Auguste Clape', 'Château Mont-Redon', 'Château Pégaü',
    'Delas Frères', 'Domaine Albert Boxler', 'Domaine Albert Mann',
    'Domaine Brusset', 'Domaine Georges Vernay', 'Domaine Grand Veneur',
    'Domaine Marcel Deiss', 'Domaine René Engel', 'Domaine Trimbach',
    'Domaine Zind-Humbrecht', 'E. Guigal', 'Henri Boillot',
    'Hugel & Fils', 'Jean-Louis Chave', 'Maison Remoissenet',
    'Olivier Bernstein', 'Paul Jaboulet',
    'CONDÉ',
    'Bartho Eksteen', 'Benguela Cove', 'BlankBottle', 'Boschkloof',
    'Creation', 'Creation Wines', 'Crystallum', 'De Morgenzon',
    'Delheim', 'Kaapzicht', 'Ken Forrester', 'La Vierge',
    'Lanzerac', 'Meerlust', 'Mulderbosch', 'Newton Johnson',
    'Oldenburg', 'Peter Max', 'Rall Wines', 'Saronsberg',
    'Simonsig', 'Spier', 'Stellenrust', 'Vergelegen',
    'Warwick', 'Zorgvliet',
    'Babylonstoren',
]

for name in remove_names:
    c.execute('SELECT producer_id FROM producers WHERE producer_name = ?', (name,))
    rows = c.fetchall()
    for r in rows:
        remove_producer_ids.append(r[0])

removed_count = 0
for pid in remove_producer_ids:
    c.execute('DELETE FROM distributions WHERE producer_id = ? AND importer_id = ?', (pid, vb_id))
    removed_count += c.rowcount

print(f"Removed {removed_count} distribution records from {len(remove_producer_ids)} producers")

# ── 2. Fix country/region mismatches ──
fixes = [
    ('Rivarey', 'France', 'Spain', 'Rioja'),
    ('Delmore', 'Australia', 'USA', 'Various'),
    ('Tiano & Nareno', 'Italy', 'Argentina', 'Mendoza'),
    ('Miguel Torres Chile', 'Spain', 'Chile', 'Various'),
]

for name, wrong_country, right_country, right_region in fixes:
    c.execute('''UPDATE producers SET producer_country = ?, producer_region = ?, updated_at = ?
        WHERE producer_name = ? AND producer_country = ?''',
        (right_country, right_region, now, name, wrong_country))
    if c.rowcount:
        print(f"Fixed country: {name} {wrong_country} -> {right_country}/{right_region}")

# Fix Mil Suelos Spain -> Argentina/Mendoza
c.execute('''UPDATE producers SET producer_country = 'Argentina', producer_region = 'Mendoza', updated_at = ?
    WHERE producer_name = 'Mil Suelos' AND producer_country = 'Spain' ''', (now,))
if c.rowcount:
    print("Fixed country: Mil Suelos Spain -> Argentina/Mendoza")

# ── 3. Add missing producers ──
missing = [
    ('Southern Right', 'South Africa', 'Western Cape'),
    ('Atlantis', 'Portugal', 'Various'),
]

for name, country, region in missing:
    c.execute('SELECT producer_id FROM producers WHERE producer_name = ?', (name,))
    row = c.fetchone()
    if row:
        pid = row[0]
        print(f"Producer {name} already exists (ID: {pid[:8]}), adding VB distribution")
    else:
        pid = str(uuid.uuid4())
        c.execute('''INSERT INTO producers (producer_id, producer_name, producer_country, producer_region, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)''', (pid, name, country, region, now, now))
        print(f"Created producer: {name} ({country}/{region})")

    # Add distribution for each state VB operates in
    for state in ['FL', 'NY']:
        c.execute('SELECT dist_id FROM distributions WHERE producer_id = ? AND importer_id = ? AND state = ?', (pid, vb_id, state))
        if not c.fetchone():
            dist_id = str(uuid.uuid4())
            c.execute('''INSERT INTO distributions (dist_id, producer_id, importer_id, state, confidence, source_name, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                (dist_id, pid, vb_id, state, 'high', 'Vineyard Brands PDF portfolio 2025', now, now))
            print(f"  Added VB distribution for {name} ({state})")

conn.commit()

# ── 4. Verify final state ──
c.execute('''SELECT COUNT(DISTINCT p.producer_id) FROM producers p
    JOIN distributions d ON p.producer_id = d.producer_id
    WHERE d.importer_id = ?''', (vb_id,))
final_count = c.fetchone()[0]
print(f"\nFinal producer count under Vineyard Brands: {final_count}")

# Quick sanity check
c.execute('''SELECT p.producer_name FROM producers p
    JOIN distributions d ON p.producer_id = d.producer_id
    WHERE d.importer_id = ? AND p.producer_name = 'Warwick' ''', (vb_id,))
warwick = c.fetchall()
print(f"Warwick still under VB: {bool(warwick)} (should be False)")

conn.close()
