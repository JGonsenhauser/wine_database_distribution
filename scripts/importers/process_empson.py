import sqlite3, uuid, re
from pathlib import Path
from unidecode import unidecode
from datetime import date

ROOT = Path(__file__).resolve().parents[2]

conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
conn.row_factory = sqlite3.Row

def normalize(name):
    if not name: return ""
    n = unidecode(name).lower().strip()
    n = re.sub(r"[^\w\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    return n

producers_to_add = [
    ("958 Santero", "Italy"),
    ("Arillo in Terrabianca", "Italy"),
    ("Balerin", "Italy"),
    ("Bortoluzzi", "Italy"),
    ("Canella", "Italy"),
    ("Carlo Hauner", "Italy"),
    ("Cignale", "Italy"),
    ("Corte Giacobbe", "Italy"),
    ("Costanti", "Italy"),
    ("Dal Cero", "Italy"),
    ("Diego Morra", "Italy"),
    ("Donna Lucilla", "Italy"),
    ("Fantini", "Italy"),
    ("Ferghettina", "Italy"),
    ("Franz Haas", "Italy"),
    ("Fuligni", "Italy"),
    ("Gaudio Bricco Mondalino", "Italy"),
    ("Il Feuduccio", "Italy"),
    ("Jankara", "Italy"),
    ("Lagaria", "Italy"),
    ("Livernano", "Italy"),
    ("Lodali", "Italy"),
    ("Marchesi Pancrazi", "Italy"),
    ("Massimago", "Italy"),
    ("Matane", "Italy"),
    ("Molo 8", "Italy"),
    ("Monte Antico", "Italy"),
    ("Pietradolce", "Italy"),
    ("Poggioargentiera", "Italy"),
    ("Reversanti", "Italy"),
    ("Santadi", "Italy"),
    ("Shardana", "Italy"),
    ("Supremus", "Italy"),
    ("Tenuta Montecchiesi", "Italy"),
    ("Toscolo", "Italy"),
    ("Vigneti del Vulture", "Italy"),
    ("Vigneti Zabu", "Italy"),
    ("Falernia", "Chile"),
    ("Norton", "Argentina"),
    ("Pegasus Bay", "New Zealand"),
    ("Main Divide", "New Zealand"),
    ("Seven Terraces", "New Zealand"),
    ("Heimark Vineyard", "USA"),
    ("Oregon Territory", "USA"),
    ("Paul O'Brien", "USA"),
    ("Tiny Whale", "USA"),
]

# Get or create importer
importer_row = conn.execute(
    "SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", ("%empson%",)
).fetchone()
if importer_row:
    importer_id = importer_row[0]
    print("Importer found: Empson USA")
else:
    importer_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website, national_coverage) VALUES (?,?,?,?)",
        (importer_id, "Empson USA", "https://www.empson.com", 0)
    )
    print("Importer created: Empson USA")

today = date.today().isoformat()
added = []
updated_list = []
ny_created = ny_existed = country_updated = 0
seen = set()

for producer_name, country in producers_to_add:
    n = normalize(producer_name)
    if n in seen:
        continue
    seen.add(n)

    existing = conn.execute(
        "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) = ?", (n,)
    ).fetchone()
    if not existing and len(n) > 6:
        candidates = conn.execute(
            "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) LIKE ?",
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
        if not existing[2] and country:
            conn.execute("UPDATE producers SET producer_country=?, updated_at=datetime('now') WHERE producer_id=?",
                         (country, producer_id))
            country_updated += 1
        updated_list.append(f"{producer_name} -> {existing[1]}")
        print(f"  EXISTING: {producer_name} (matched: {existing[1]})")
    else:
        producer_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO producers (producer_id, producer_name, producer_country) VALUES (?,?,?)",
            (producer_id, producer_name.strip(), country)
        )
        added.append(producer_name)
        print(f"  NEW: {producer_name} ({country})")

    # NY — Empson self-distributes
    ny_ex = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='NY'", (producer_id,)).fetchone()
    if ny_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence='high', needs_review=0, "
            "source_name='empson_manual', last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("Empson USA", importer_id, today,
             "NY: Empson USA self-distributes. Confirmed from portfolio doc.", ny_ex[0])
        )
        ny_existed += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "NY", "Empson USA", "high",
             "empson_manual", today, 0, "NY: Empson USA self-distributes. Confirmed from portfolio doc.")
        )
        ny_created += 1

    # FL: NO record — distributor unknown

conn.commit()

print(f"\n{'='*60}")
print(f"  EMPSON USA - SUMMARY")
print(f"{'='*60}")
print(f"  Producers processed: {len(seen)}")
print(f"  New added:           {len(added)}")
print(f"  Existing matched:    {len(updated_list)}")
print(f"  Country updated:     {country_updated}")
print(f"  NY dists created:    {ny_created}")
print(f"  NY dists updated:    {ny_existed}")
print(f"  FL dists created:    0 (unknown)")

# Spot check
print(f"\n  Spot check (5 random Empson NY records):")
rows = conn.execute(
    "SELECT p.producer_name, p.producer_country, d.distributor_name, d.confidence "
    "FROM distributions d JOIN producers p ON p.producer_id=d.producer_id "
    "WHERE d.importer_id=? AND d.state='NY' ORDER BY RANDOM() LIMIT 5", (importer_id,)
).fetchall()
for r in rows:
    print(f"    {r[0]:35s} {r[1]:15s} NY:{r[2]} ({r[3]})")

# Named verification
print(f"\n  Named verification:")
for vname in ["Costanti", "Franz Haas", "Fuligni", "Norton", "Pegasus Bay"]:
    row = conn.execute(
        "SELECT p.producer_name, p.producer_country, i.importer_name, "
        "f.distributor_name, f.confidence, n.distributor_name, n.confidence "
        "FROM producers p "
        "LEFT JOIN distributions f ON f.producer_id=p.producer_id AND f.state='FL' "
        "LEFT JOIN distributions n ON n.producer_id=p.producer_id AND n.state='NY' "
        "LEFT JOIN importers i ON i.importer_id=COALESCE(n.importer_id, f.importer_id) "
        "WHERE LOWER(p.producer_name) = LOWER(?)", (vname,)
    ).fetchone()
    if row:
        fl = f"{row[3]}({row[4]})" if row[3] else "None"
        ny = f"{row[5]}({row[6]})" if row[5] else "None"
        print(f"    {row[0]:25s} {row[1]:15s} Imp:{row[2] or '?':20s} FL:{fl:25s} NY:{ny}")
    else:
        print(f"    {vname}: NOT FOUND")

total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\n  Total DB producers: {total:,}")
conn.close()
