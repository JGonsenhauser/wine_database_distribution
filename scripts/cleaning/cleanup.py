"""
cleanup.py — Comprehensive junk producer cleanup
Step 1: SQL pattern-based deletion
Step 2: Python regex pass for remaining junk
Step 3: Final verification
"""
import sqlite3, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
conn = sqlite3.connect(DB_PATH)
conn.create_function('REGEXP', 2, lambda p, s: bool(re.search(p, s or '')))
c = conn.cursor()

before_prod = c.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
before_dist = c.execute("SELECT COUNT(*) FROM distributions").fetchone()[0]
print(f"Before: {before_prod} producers, {before_dist} distributions")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 1 — SQL pattern-based deletion
# ═══════════════════════════════════════════════════════════════════════════
print("\n=== STEP 1: SQL pattern cleanup ===")

# Build the WHERE clause (same for both DELETE statements)
WHERE = """
    -- Pour size notations
    producer_name LIKE '%(oz pour)%'
    OR producer_name LIKE '%(1.5 oz%'
    OR producer_name LIKE '%(2oz%'
    OR producer_name LIKE '%(5oz%'

    -- Standalone years or year ranges
    OR producer_name REGEXP '^[0-9]{4}$'
    OR producer_name REGEXP '^[0-9]{4}s$'
    OR producer_name REGEXP '^[0-9]{4}[A-Z]'

    -- Website errors
    OR producer_name LIKE '%404%'
    OR producer_name LIKE '%Page Not Found%'

    -- Legal/UI text
    OR producer_name LIKE '%21+%'
    OR producer_name LIKE '%valid ID%'
    OR producer_name LIKE '%money back%'
    OR producer_name LIKE '%guarantee%'
    OR producer_name LIKE '%No Photos%'

    -- Phone numbers
    OR producer_name REGEXP '^[0-9]{3}-[0-9]{3}-[0-9]{4}$'
    OR producer_name REGEXP '^\\+?[0-9]{10,}$'

    -- Pronunciation guides and wine education text
    OR producer_name LIKE '%(BEERN-%'
    OR producer_name LIKE '%(OUSE-lay%'
    OR producer_name LIKE '%(TRAW-ken%'
    OR producer_name LIKE '%is a rare wine%'
    OR producer_name LIKE '%The sweetest most%'
    OR producer_name LIKE '%made by hand%'

    -- Section headers with dashes
    OR producer_name REGEXP '^- .+ -$'
    OR producer_name LIKE '- Bottle -%'
    OR producer_name LIKE '- Dry Sherries -%'
    OR producer_name LIKE '- Sherry -%'

    -- Ellipsis/truncated text
    OR producer_name LIKE '...%'

    -- Descriptive sentences
    OR producer_name LIKE 'A balanced%'
    OR producer_name LIKE 'A rich%'
    OR producer_name LIKE 'A dry%'
    OR producer_name LIKE 'A sweet%'
    OR producer_name LIKE 'a dessert wine%'
    OR producer_name LIKE 'a magnum%'
    OR producer_name LIKE 'a shared%'
    OR producer_name LIKE '%everyone will love%'
    OR producer_name LIKE '%story:%'

    -- Contains price data
    OR producer_name REGEXP '[0-9]+\\.[0-9]{2}$'

    -- Region labels not producer names
    OR producer_name LIKE '%Niagara Peninsula%'

    -- Division/subsidiary labels
    OR producer_name LIKE 'A Division of%'

    -- Year + distributor name concatenations
    OR producer_name REGEXP '^20[0-9]{2}[A-Z]{2,}'

    -- Non-wine spirits
    OR producer_name LIKE '%Soju%'
    OR producer_name LIKE '%Vodka%'
    OR producer_name LIKE '%Whiskey%'
    OR producer_name LIKE '%Bourbon%'
    OR producer_name LIKE '4x50 Rum'

    -- Generic wine descriptors
    OR producer_name LIKE 'A Year%Worth of Wine%'

    -- Partial sentences
    OR producer_name LIKE '%These big%'
"""

# Preview what will be deleted
preview = c.execute(f"SELECT producer_name FROM producers WHERE {WHERE}").fetchall()
print(f"SQL patterns matched: {len(preview)} producers")
for row in preview[:30]:
    print(f"  DEL: {row[0][:80]}")
if len(preview) > 30:
    print(f"  ... and {len(preview)-30} more")

# Execute deletions
c.execute(f"DELETE FROM distributions WHERE producer_id IN (SELECT producer_id FROM producers WHERE {WHERE})")
sql_dist_del = c.rowcount
c.execute(f"DELETE FROM producers WHERE {WHERE}")
sql_prod_del = c.rowcount
conn.commit()
print(f"SQL step deleted: {sql_prod_del} producers, {sql_dist_del} distributions")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 2 — Python regex pass
# ═══════════════════════════════════════════════════════════════════════════
print("\n=== STEP 2: Python regex cleanup ===")

producers = c.execute("SELECT producer_id, producer_name FROM producers").fetchall()

junk_ids = []
junk_names = []
for pid, name in producers:
    if not name:
        junk_ids.append(pid)
        junk_names.append(("(empty)", pid))
        continue

    reason = None

    # Starts with lowercase letter and is long (sentence fragment)
    if re.match(r'^[a-z]', name) and len(name) > 30:
        reason = "lowercase sentence"
    # Contains sentence-like punctuation mid-string
    elif re.search(r'\. [A-Z][a-z]', name) and len(name) > 40:
        reason = "sentence punctuation"
    # Looks like a URL or email
    elif re.search(r'https?://|www\.|@[a-z]+\.[a-z]', name):
        reason = "URL/email"
    # Contains HTML tags
    elif re.search(r'<[a-z]+>', name, re.IGNORECASE):
        reason = "HTML"
    # Very long strings (descriptions not names)
    elif len(name) > 120:
        reason = "too long (>120 chars)"
    # Contains parenthetical pronunciation guides
    elif re.search(r'\([A-Z]{3,}-', name):
        reason = "pronunciation guide"
    # Starts with special characters
    elif re.match(r'^[\(\-\.]{2,}', name):
        reason = "special char start"
    # Pure numbers
    elif re.match(r'^[\d\s\.\,\-\+]+$', name):
        reason = "pure numbers"
    # Copyright/legal
    elif re.match(r'^(Copyright|All Rights|Terms|Privacy|Cookie)', name, re.I):
        reason = "legal text"
    # Wine descriptors that aren't producers
    elif name.upper() in ("BRUT", "BRUT ROSÉ", "BRUT NATURE", "EXTRA BRUT",
                          "DESSERT WINES", "SPARKLING WINES", "RED WINES",
                          "WHITE WINES", "ROSÉ WINES", "FORTIFIED WINES",
                          "TABLE OF CONTENTS", "INDEX", "APPENDIX"):
        reason = "category label"
    # Region headers (all caps, short, known regions)
    elif re.match(r'^[A-Z\s\-\'\u00C0-\u024F]{3,30}$', name) and name.upper() in (
        "BORDEAUX", "BURGUNDY", "CHAMPAGNE", "ALSACE", "PROVENCE",
        "LANGUEDOC", "RHONE", "LOIRE", "BEAUJOLAIS", "JURA",
        "CÔTE DE NUITS", "CÔTES DE BEAUNE", "CÔTE CHALONNAISE",
        "CÔTES DU RHÔNE", "CÔTE RÔTIE", "CHÂTEAUNEUF-DU-PAPE",
        "AMERICA", "AUSTRIA", "DESSERT WINES", "ROSÉ",
    ):
        reason = "region header"

    if reason:
        junk_ids.append(pid)
        junk_names.append((name[:80], reason))

print(f"Python pass identified: {len(junk_ids)} additional junk records")
for name, reason in junk_names[:30]:
    print(f"  DEL ({reason}): {name}")
if len(junk_names) > 30:
    print(f"  ... and {len(junk_names)-30} more")

# Delete in batches (SQLite has a variable limit)
py_dist_del = 0
py_prod_del = 0
batch_size = 500
for i in range(0, len(junk_ids), batch_size):
    batch = junk_ids[i:i+batch_size]
    placeholders = ",".join("?" * len(batch))
    c.execute(f"DELETE FROM distributions WHERE producer_id IN ({placeholders})", batch)
    py_dist_del += c.rowcount
    c.execute(f"DELETE FROM producers WHERE producer_id IN ({placeholders})", batch)
    py_prod_del += c.rowcount

conn.commit()
print(f"Python step deleted: {py_prod_del} producers, {py_dist_del} distributions")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 4 — Final verification
# ═══════════════════════════════════════════════════════════════════════════
print("\n=== STEP 4: Final verification ===")

after_prod = c.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
after_dist = c.execute("SELECT COUNT(*) FROM distributions").fetchone()[0]

print(f"\nBefore: {before_prod} producers, {before_dist} distributions")
print(f"After:  {after_prod} producers, {after_dist} distributions")
print(f"Deleted: {before_prod - after_prod} producers, {before_dist - after_dist} distributions")

# Random sample
print("\n20 random producers (sanity check):")
rows = c.execute("SELECT producer_name, producer_country, producer_region FROM producers ORDER BY RANDOM() LIMIT 20").fetchall()
for r in rows:
    country = r[1] or "(unknown)"
    region = r[2] or ""
    print(f"  {r[0][:50]:50s}  {country:15s}  {region}")

# Coverage
fl = c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
ny = c.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]
both = c.execute("SELECT COUNT(*) FROM (SELECT producer_id FROM distributions WHERE state='FL' INTERSECT SELECT producer_id FROM distributions WHERE state='NY')").fetchone()[0]
wc = c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL").fetchone()[0]

print(f"\nCoverage:")
print(f"  FL: {fl:,} ({round(100*fl/after_prod,1)}%)")
print(f"  NY: {ny:,} ({round(100*ny/after_prod,1)}%)")
print(f"  Both: {both:,} ({round(100*both/after_prod,1)}%)")
print(f"  With country: {wc:,} ({round(100*wc/after_prod,1)}%)")

conn.close()
