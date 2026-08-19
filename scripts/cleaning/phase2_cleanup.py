"""
phase2_cleanup.py — Four targeted fixes
FIX 1: Korean text and marketing junk
FIX 2: Brazos SKU explosion collapse
FIX 3: Deduplicate legitimate producers
FIX 4: Flag medium-confidence SGW/Empire assignments
"""
import sqlite3, re, sys
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)
conn.create_function('REGEXP', 2, lambda p, s: bool(re.search(p, s or '')))
c = conn.cursor()

def counts():
    p = c.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
    d = c.execute("SELECT COUNT(*) FROM distributions").fetchone()[0]
    return p, d

before_p, before_d = counts()
print(f"STARTING STATE: {before_p:,} producers, {before_d:,} distributions")

# ═══════════════════════════════════════════════════════════════════════════
# FIX 1 — Korean text and marketing junk
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("FIX 1 — Korean/marketing junk deletion")
print("=" * 60)

fix1_before = counts()

# SQL pass
c.execute("""DELETE FROM distributions WHERE producer_id IN (
    SELECT producer_id FROM producers WHERE
    producer_name LIKE 'NEVER DRINK A%'
    OR producer_name LIKE 'You''re in good hands%'
    OR producer_name LIKE 'on the history of%'
    OR producer_name LIKE 'HISTORY OF %BCE%'
    OR producer_name LIKE 'DRAGON''S DEN%'
    OR producer_name LIKE '%in good hands%'
)""")
c.execute("""DELETE FROM producers WHERE
    producer_name LIKE 'NEVER DRINK A%'
    OR producer_name LIKE 'You''re in good hands%'
    OR producer_name LIKE 'on the history of%'
    OR producer_name LIKE 'HISTORY OF %BCE%'
    OR producer_name LIKE 'DRAGON''S DEN%'
    OR producer_name LIKE '%in good hands%'
""")
conn.commit()

# Python pass for non-Latin characters + all-caps marketing
producers = c.execute("SELECT producer_id, producer_name FROM producers").fetchall()
junk_ids = []
WINE_KEYWORDS = {'CHATEAU', 'DOMAINE', 'WINERY', 'ESTATE', 'VINEYARD', 'CELLARS',
                 'BODEGA', 'TENUTA', 'WEINGUT', 'QUINTA', 'CLOS', 'CAVE', 'MAISON',
                 'CHÂTEAU', 'MARCHESI', 'CASTELLO', 'FATTORIA', 'PODERE', 'CANTINA'}

for pid, name in producers:
    if not name:
        junk_ids.append(pid)
        continue
    # Korean/Chinese/Japanese/Arabic characters
    if re.search(r'[\u0600-\u06FF\u0900-\u097F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]', name):
        junk_ids.append(pid)
        continue
    # All-caps marketing phrases >15 chars without wine keywords
    if re.match(r'^[A-Z\s\'!?]{15,}$', name) and not any(w in name.upper() for w in WINE_KEYWORDS):
        junk_ids.append(pid)
        continue

if junk_ids:
    batch = 500
    for i in range(0, len(junk_ids), batch):
        b = junk_ids[i:i+batch]
        ph = ",".join("?" * len(b))
        c.execute(f"DELETE FROM distributions WHERE producer_id IN ({ph})", b)
        c.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", b)
    conn.commit()

fix1_after = counts()
print(f"  Before: {fix1_before[0]:,} producers")
print(f"  After:  {fix1_after[0]:,} producers")
print(f"  Deleted: {fix1_before[0] - fix1_after[0]} producers, {fix1_before[1] - fix1_after[1]} distributions")

# ═══════════════════════════════════════════════════════════════════════════
# FIX 2 — Brazos SKU explosion
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("FIX 2 — Brazos SKU explosion collapse")
print("=" * 60)

fix2_before = counts()

# Known Brazos producers
brazos_producers = [
    'Zorzal', 'Ver Sacrum', 'Clos des Fous', 'Rogue Vine', 'Gen del Alma',
    'Achaval Ferrer', 'Alta Vista', 'Clos de los Siete', 'Domaine Bousquet',
    'El Enemigo', 'Finca Decero', 'Melipal', 'Versado', 'Vina Cobos',
    'Durigutti', 'Altos Las Hormigas', 'Luca', 'Tapiz', 'Kaiken', 'Zaha',
    'Tikal', 'Clos Apalta', 'Casa Lapostolle', 'Montes', 'Errázuriz',
    'Concha y Toro', 'Odfjell', 'MontGras', 'Ventisquero', 'Prisma',
    'Cara Sur', 'Escala Humana', 'Laberinto', 'Vina Maitia', 'Stella Crinita',
    'Radical Imagination', 'Revolver', 'Agricola Grillos Cantores',
]

all_producers = c.execute("SELECT producer_id, producer_name FROM producers").fetchall()

to_merge = {}  # base -> [sku_pids]
to_keep = {}   # base -> pid

for pid, name in all_producers:
    if not name:
        continue
    for base in brazos_producers:
        if name.lower().startswith(base.lower()) and name.lower() != base.lower():
            # Check if it looks like a SKU (has vintage year or grape variety)
            is_sku = bool(re.search(r'\b(19|20)\d{2}\b', name))
            has_grape = any(g.lower() in name.lower() for g in
                ['Malbec', 'Cabernet', 'Sauvignon', 'Pinot', 'Chardonnay',
                 'Merlot', 'Syrah', 'Torrontes', 'Bonarda', 'Carmenere',
                 'Tempranillo', 'Blanc', 'Noir', 'Gris', 'Rose', 'Rosé',
                 'Criolla', 'Garnacha', 'Monastrell', 'Gsm', 'Geisha',
                 'Chenin', 'Verdot', 'Tinto', 'Mezcla', 'Pipeno',
                 'Pais', 'Semillon', 'Red', 'White'])
            if is_sku or has_grape:
                to_merge.setdefault(base, []).append(pid)
            break
        if name.strip().lower() == base.lower():
            to_keep[base] = pid
            break

total_skus = sum(len(v) for v in to_merge.values())
print(f"  SKU records to collapse: {total_skus}")
print(f"  Clean base records found: {len(to_keep)}")

deleted = 0
for base, sku_ids in to_merge.items():
    if base in to_keep:
        # Clean record exists — delete all SKU variants
        ph = ",".join("?" * len(sku_ids))
        c.execute(f"DELETE FROM distributions WHERE producer_id IN ({ph})", sku_ids)
        c.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", sku_ids)
        deleted += len(sku_ids)
    else:
        # Keep shortest name variant, delete rest
        sku_rows = c.execute(
            f"SELECT producer_id, producer_name FROM producers WHERE producer_id IN ({','.join('?'*len(sku_ids))})",
            sku_ids
        ).fetchall()
        if not sku_rows:
            continue
        keep = min(sku_rows, key=lambda x: len(x[1]))
        delete_ids = [r[0] for r in sku_rows if r[0] != keep[0]]

        c.execute("UPDATE producers SET producer_name=? WHERE producer_id=?", (base, keep[0]))

        if delete_ids:
            ph = ",".join("?" * len(delete_ids))
            c.execute(f"DELETE FROM distributions WHERE producer_id IN ({ph})", delete_ids)
            c.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", delete_ids)
            deleted += len(delete_ids)

conn.commit()

# Broader vintage+grape cleanup
c.execute("""DELETE FROM distributions WHERE producer_id IN (
    SELECT producer_id FROM producers WHERE
    (producer_name LIKE '%Malbec%' OR producer_name LIKE '%Cabernet%'
     OR producer_name LIKE '%Pinot%' OR producer_name LIKE '%Chardonnay%'
     OR producer_name LIKE '%Merlot%' OR producer_name LIKE '%Syrah%'
     OR producer_name LIKE '%Sauvignon%' OR producer_name LIKE '%Torrontes%'
     OR producer_name LIKE '%Bonarda%' OR producer_name LIKE '%Carmenere%'
     OR producer_name LIKE '%Riesling%' OR producer_name LIKE '%Tempranillo%')
    AND producer_name REGEXP '(19|20)[0-9]{2}$'
)""")
c.execute("""DELETE FROM producers WHERE
    (producer_name LIKE '%Malbec%' OR producer_name LIKE '%Cabernet%'
     OR producer_name LIKE '%Pinot%' OR producer_name LIKE '%Chardonnay%'
     OR producer_name LIKE '%Merlot%' OR producer_name LIKE '%Syrah%'
     OR producer_name LIKE '%Sauvignon%' OR producer_name LIKE '%Torrontes%'
     OR producer_name LIKE '%Bonarda%' OR producer_name LIKE '%Carmenere%'
     OR producer_name LIKE '%Riesling%' OR producer_name LIKE '%Tempranillo%')
    AND producer_name REGEXP '(19|20)[0-9]{2}$'
""")
conn.commit()

fix2_after = counts()
print(f"  Before: {fix2_before[0]:,} producers")
print(f"  After:  {fix2_after[0]:,} producers")
print(f"  Deleted: {fix2_before[0] - fix2_after[0]} producers")

# ═══════════════════════════════════════════════════════════════════════════
# FIX 3 — Deduplicate legitimate producers
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("FIX 3 — Deduplicate producers")
print("=" * 60)

fix3_before = counts()

def normalize(name):
    if not name:
        return ''
    n = unidecode(name).lower().strip()
    n = re.sub(r'[^\w\s]', ' ', n)
    n = re.sub(r'\s+', ' ', n)
    return n

all_prods = c.execute("SELECT producer_id, producer_name FROM producers").fetchall()

groups = {}
for pid, name in all_prods:
    key = normalize(name)
    if key:
        groups.setdefault(key, []).append((pid, name))

duplicates = {k: v for k, v in groups.items() if len(v) > 1}
print(f"  Duplicate groups found: {len(duplicates)}")
print(f"  Total duplicate records: {sum(len(v) for v in duplicates.values())}")

# Show worst offenders
sorted_dupes = sorted(duplicates.items(), key=lambda x: len(x[1]), reverse=True)
for key, entries in sorted_dupes[:15]:
    print(f"    {len(entries)}x: {entries[0][1]}")

merged = 0
deleted = 0

for key, entries in duplicates.items():
    # Score each entry — keep the one with most complete data
    def score(entry):
        pid = entry[0]
        row = c.execute("SELECT producer_country, producer_region FROM producers WHERE producer_id=?", (pid,)).fetchone()
        has_country = 1 if row and row[0] else 0
        has_region = 1 if row and row[1] else 0
        dist_count = c.execute("SELECT COUNT(*) FROM distributions WHERE producer_id=?", (pid,)).fetchone()[0]
        return (has_country, has_region, dist_count)

    keeper = max(entries, key=score)
    to_delete = [e for e in entries if e[0] != keeper[0]]

    for dup_pid, dup_name in to_delete:
        # Migrate distributions not already on keeper
        dup_dists = c.execute(
            "SELECT state, distributor_name, importer_id, confidence FROM distributions WHERE producer_id=?",
            (dup_pid,)
        ).fetchall()

        for state, dist_name, imp_id, conf in dup_dists:
            existing = c.execute(
                "SELECT dist_id FROM distributions WHERE producer_id=? AND state=?",
                (keeper[0], state)
            ).fetchone()
            if not existing:
                c.execute("UPDATE distributions SET producer_id=? WHERE producer_id=? AND state=?",
                          (keeper[0], dup_pid, state))

        c.execute("DELETE FROM distributions WHERE producer_id=?", (dup_pid,))
        c.execute("DELETE FROM producers WHERE producer_id=?", (dup_pid,))
        deleted += 1

    merged += 1

conn.commit()

fix3_after = counts()
print(f"  Before: {fix3_before[0]:,} producers")
print(f"  After:  {fix3_after[0]:,} producers")
print(f"  Merged: {merged} groups, deleted {deleted} duplicate records")

# ═══════════════════════════════════════════════════════════════════════════
# FIX 4 — Flag medium-confidence SGW/Empire assignments
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("FIX 4 — Flag medium-confidence inferred assignments")
print("=" * 60)

# Flag SGW FL medium
c.execute("""UPDATE distributions
SET needs_review = 1,
    notes = 'SGW FL assigned by inference - not confirmed from source. Verify before displaying.'
WHERE distributor_name = "Southern Glazer's Wine & Spirits"
AND state = 'FL'
AND confidence = 'medium'""")
sgw_flagged = c.rowcount

# Flag Empire Merchants NY medium
c.execute("""UPDATE distributions
SET needs_review = 1,
    notes = 'Empire Merchants NY assigned by inference - not confirmed from source.'
WHERE distributor_name = 'Empire Merchants'
AND state = 'NY'
AND confidence = 'medium'""")
emp_flagged = c.rowcount

conn.commit()

print(f"  SGW FL medium flagged:     {sgw_flagged}")
print(f"  Empire NY medium flagged:  {emp_flagged}")
print(f"  Total needs_review:        {sgw_flagged + emp_flagged}")

# Print confidence/review breakdown
print("\n  Confidence breakdown:")
c.execute("SELECT confidence, needs_review, COUNT(*) FROM distributions GROUP BY confidence, needs_review ORDER BY confidence, needs_review")
for r in c.fetchall():
    nr_label = "needs_review" if r[1] else "confirmed"
    print(f"    {r[0]:8s} | {nr_label:13s} | {r[2]:,}")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL VERIFICATION
# ═══════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("FINAL VERIFICATION")
print("=" * 60)

final_p, final_d = counts()
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL")
wc = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM distributions WHERE needs_review = 1")
nr = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'")
fl = c.fetchone()[0]
c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'")
ny = c.fetchone()[0]

print(f"  BEFORE:  {before_p:,} producers / {before_d:,} distributions")
print(f"  AFTER:   {final_p:,} producers / {final_d:,} distributions")
print(f"  DELETED: {before_p - final_p:,} producers / {before_d - final_d:,} distributions")
print(f"  Country: {wc:,} ({round(100*wc/final_p,1)}%)")
print(f"  FL:      {fl:,} ({round(100*fl/final_p,1)}%)")
print(f"  NY:      {ny:,} ({round(100*ny/final_p,1)}%)")
print(f"  Review:  {nr:,} flagged for review")

print("\n  20 random producers (sanity check):")
rows = c.execute("""SELECT p.producer_name, p.producer_country,
    f.distributor_name, f.confidence,
    n.distributor_name, n.confidence
FROM producers p
LEFT JOIN distributions f ON f.producer_id = p.producer_id AND f.state = 'FL'
LEFT JOIN distributions n ON n.producer_id = p.producer_id AND n.state = 'NY'
ORDER BY RANDOM() LIMIT 20""").fetchall()
for r in rows:
    name = (r[0] or "")[:40]
    country = r[1] or "?"
    fl_d = (r[2] or "?")[:25]
    fl_c = r[3] or "?"
    ny_d = (r[4] or "?")[:25]
    ny_c = r[5] or "?"
    print(f"    {name:40s} {country:12s} FL:{fl_d:25s}({fl_c}) NY:{ny_d:25s}({ny_c})")

conn.close()
