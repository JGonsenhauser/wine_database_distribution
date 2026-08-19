"""
cleanup_final.py — Full database cleanup: remove junk + deduplicate
"""
import sqlite3, re, unicodedata, uuid
from collections import defaultdict
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
conn.row_factory = sqlite3.Row

all_producers = conn.execute("SELECT producer_id, producer_name FROM producers ORDER BY producer_name").fetchall()
before_count = len(all_producers)
print(f"Producers before cleanup: {before_count:,}")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 2+3 — Junk detection and deletion
# ═══════════════════════════════════════════════════════════════════════════
print("\n=== STEP 2: Junk Detection ===")

def is_junk(name):
    if not name:
        return "empty"
    # Pure numbers
    if re.match(r"^\d+$", name):
        return "pure number"
    # Starts with year
    if re.match(r"^\d{4}", name):
        return "starts with year"
    # Asian characters
    if re.search(r"[\u4E00-\u9FFF]", name) or re.search(r"[\uAC00-\uD7AF]", name) or re.search(r"[\u3040-\u30FF]", name):
        return "Asian chars"
    # Starts with symbol
    if re.match(r"^\s*[+\-|(\[/\\]", name):
        return "starts with symbol"
    # URLs
    if re.search(r"\.(com|net|org|html|php)", name, re.I):
        return "URL"
    # Email
    if "@" in name:
        return "email"
    # Phone
    if re.search(r"\+\d{2}", name):
        return "phone"
    # Spam
    if re.search(r"(slot|gacor|casino|situs|judi|bonanza|Menjadi)", name, re.I):
        return "spam"
    # Academic spam
    if re.search(r"(apply for|scholarship|phd|masters of research)", name, re.I):
        return "academic spam"
    # Jamaica Nice / condiment products
    if re.search(r"(Jamaica Nice|Eaton.s Scotch|Marie Sharp)", name, re.I):
        return "condiment product"
    if re.search(r"(Scotch Bonnet|Pepper Sauce|BBQ Sauce|Jerk Sauce|Seasoning \d|Tea \(24|Bammy|Spiced Bun|Habanero|Hot Mustard)", name, re.I):
        return "condiment product"
    # Copyright
    if re.search(r"(Copyright|All Rights Reserved)", name, re.I):
        return "copyright"
    # Over 120 chars
    if len(name) > 120:
        return "too long"
    # All non-word
    if re.match(r"^\W+$", name):
        return "all symbols"
    # Newlines
    if "\n" in name:
        return "newline"
    # Multiple pipes
    if "||" in name:
        return "pipes"
    # Sentence fragments (lowercase start + long)
    if re.match(r"^[a-z]", name) and len(name) > 40:
        return "sentence fragment"
    # Page/nav text
    if name.strip().lower() in ("about", "contact", "shop", "home", "search", "login", "register", "subscribe"):
        return "nav text"
    # CONDE duplicate (known from earlier)
    if name == "COND\u00c9" or name == "CONDE":
        # Check if duplicate
        pass
    return None

junk_ids = []
junk_samples = []
for pid, name in all_producers:
    reason = is_junk(name)
    if reason:
        junk_ids.append(pid)
        junk_samples.append((name[:80], reason))

print(f"Junk found: {len(junk_ids)}")
for name, reason in junk_samples[:30]:
    print(f"  [{reason:20s}] {repr(name)}")
if len(junk_samples) > 30:
    print(f"  ... and {len(junk_samples) - 30} more")

# Delete junk
if junk_ids:
    batch = 500
    for i in range(0, len(junk_ids), batch):
        b = junk_ids[i:i+batch]
        ph = ",".join("?" * len(b))
        conn.execute(f"DELETE FROM distributions WHERE producer_id IN ({ph})", b)
        conn.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", b)
    conn.commit()
    print(f"Deleted {len(junk_ids)} junk producers")

# ═══════════════════════════════════════════════════════════════════════════
# STEP 4+5 — Deduplication
# ═══════════════════════════════════════════════════════════════════════════
print("\n=== STEP 4: Deduplication ===")

def norm_key(name):
    if not name:
        return ""
    n = unidecode(name).lower().strip()
    n = re.sub(r"[^\w\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    # Strip legal suffixes
    n = re.sub(r"\b(s\.?s\.?|s\.?r\.?l\.?|srl|s\.?p\.?a\.?|spa|s\.?a\.?|sa|llc|ltd|inc|gmbh|& co|societa agricola|azienda agricola)\b", "", n)
    n = n.strip()
    return n

all_prods = conn.execute("SELECT producer_id, producer_name, producer_country, producer_region FROM producers").fetchall()
groups = defaultdict(list)
for row in all_prods:
    key = norm_key(row[1])
    if key:
        groups[key].append(row)

dupes = {k: v for k, v in groups.items() if len(v) > 1}
print(f"Duplicate groups: {len(dupes)}")

# Show top 20
sorted_dupes = sorted(dupes.items(), key=lambda x: -len(x[1]))
for key, entries in sorted_dupes[:20]:
    names = [e[1] for e in entries]
    print(f"  {len(entries)}x: {names}")

# Merge
merged_dists = 0
deleted_dupes = 0

for key, entries in dupes.items():
    def score(row):
        pid = row[0]
        d = conn.execute("SELECT COUNT(*) FROM distributions WHERE producer_id=?", (pid,)).fetchone()[0]
        bonus = (1 if row[2] else 0) + (1 if row[3] else 0)
        return d + bonus

    entries_sorted = sorted(entries, key=score, reverse=True)
    keep = entries_sorted[0]
    keep_id = keep[0]

    # Inherit best country/region
    best_country = next((r[2] for r in entries_sorted if r[2]), None)
    best_region = next((r[3] for r in entries_sorted if r[3]), None)
    if best_country:
        conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?) WHERE producer_id=?",
                     (best_country, keep_id))
    if best_region:
        conn.execute("UPDATE producers SET producer_region=COALESCE(producer_region,?) WHERE producer_id=?",
                     (best_region, keep_id))

    for row in entries_sorted[1:]:
        dup_id = row[0]
        # Migrate distributions not already on keeper
        dup_dists = conn.execute(
            "SELECT importer_id, state, distributor_name, confidence, source_name FROM distributions WHERE producer_id=?",
            (dup_id,)
        ).fetchall()
        for dist in dup_dists:
            already = conn.execute(
                "SELECT 1 FROM distributions WHERE producer_id=? AND state=?",
                (keep_id, dist[1])
            ).fetchone()
            if not already:
                conn.execute(
                    "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, source_name, needs_review) VALUES (?,?,?,?,?,?,?,0)",
                    (str(uuid.uuid4()), keep_id, dist[0], dist[1], dist[2], dist[3], dist[4])
                )
                merged_dists += 1

        conn.execute("DELETE FROM distributions WHERE producer_id=?", (dup_id,))
        conn.execute("DELETE FROM producers WHERE producer_id=?", (dup_id,))
        deleted_dupes += 1

conn.commit()
print(f"Deduplicated: {deleted_dupes} duplicates removed, {merged_dists} distributions migrated")

# ═══════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════
after_count = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
dist_count = conn.execute("SELECT COUNT(*) FROM distributions").fetchone()[0]

print(f"\n{'='*60}")
print(f"  CLEANUP COMPLETE")
print(f"{'='*60}")
print(f"  Producers before:     {before_count:,}")
print(f"  Junk removed:         {len(junk_ids)}")
print(f"  Duplicates removed:   {deleted_dupes}")
print(f"  Producers after:      {after_count:,}")
print(f"  Distributions after:  {dist_count:,}")

# Spot check 10 random
print(f"\n  Random sample (10):")
rows = conn.execute("SELECT producer_name, producer_country FROM producers ORDER BY RANDOM() LIMIT 10").fetchall()
for r in rows:
    print(f"    {r[0]:45s} {r[1] or '?'}")

conn.close()
