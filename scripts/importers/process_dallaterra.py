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
    "Adami", "Aia Vecchia", "Alois Lageder", "Badia a Coltibuono",
    "Binomio", "Capezzana", "Centorri", "Cleto Chiarli", "Contrade",
    "Enrico Serafino", "Garofoli", "Inama", "La Valentina", "Lohsa",
    "Marchesi di Gresy", "Marco Felluga", "Masseria Li Veli", "Perla Terra",
    "Poliziano", "Riff", "Russiz Superiore", "Sallier de la Tour", "Scaia",
    "Selvapiana", "Siro Pacenti", "Surrau", "Tenuta Capofaro",
    "Tenuta Sant'Antonio", "Tenuta Scersce", "Tenuta Tascante",
    "Tenuta Whitaker", "Terra Alpina", "Terre di Montalcino", "Verita", "Vietti",
]
COUNTRY = "Italy"

# Get or create importer
importer_row = conn.execute(
    "SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", ("%dalla terra%",)
).fetchone()
if importer_row:
    importer_id = importer_row[0]
    print("Importer found: Dalla Terra Winery Direct")
else:
    importer_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website, national_coverage) VALUES (?,?,?,?)",
        (importer_id, "Dalla Terra Winery Direct", "https://www.dallaterra.com", 1)
    )
    print("Importer created: Dalla Terra Winery Direct")

today = date.today().isoformat()
added = []
updated_list = []
fl_created = fl_updated = ny_created = ny_updated = 0
seen = set()

for producer_name in producers_to_add:
    n = normalize(producer_name)
    if n in seen:
        continue
    seen.add(n)

    existing = conn.execute(
        "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) = ?", (n,)
    ).fetchone()
    if not existing and len(n) > 5:
        candidates = conn.execute(
            "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) LIKE ?",
            (n[:18] + "%",)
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
        if not existing[2]:
            conn.execute("UPDATE producers SET producer_country=?, updated_at=datetime('now') WHERE producer_id=?",
                         (COUNTRY, producer_id))
        updated_list.append(f"{producer_name} -> {existing[1]}")
        print(f"  EXISTING: {producer_name} (matched: {existing[1]})")
    else:
        producer_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO producers (producer_id, producer_name, producer_country) VALUES (?,?,?)",
            (producer_id, producer_name.strip(), COUNTRY)
        )
        added.append(producer_name)
        print(f"  NEW: {producer_name}")

    # FL — Winebow
    fl_ex = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='FL'", (producer_id,)).fetchone()
    if fl_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence='high', needs_review=0, "
            "source_name='dalla_terra_manual', last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("Winebow", importer_id, today,
             "FL: Winebow confirmed. Importer: Dalla Terra Winery Direct.", fl_ex[0])
        )
        fl_updated += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "FL", "Winebow", "high",
             "dalla_terra_manual", today, 0, "FL: Winebow confirmed. Importer: Dalla Terra Winery Direct.")
        )
        fl_created += 1

    # NY — Winebow
    ny_ex = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='NY'", (producer_id,)).fetchone()
    if ny_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence='high', needs_review=0, "
            "source_name='dalla_terra_manual', last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("Winebow", importer_id, today,
             "NY: Winebow confirmed. Importer: Dalla Terra Winery Direct.", ny_ex[0])
        )
        ny_updated += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "NY", "Winebow", "high",
             "dalla_terra_manual", today, 0, "NY: Winebow confirmed. Importer: Dalla Terra Winery Direct.")
        )
        ny_created += 1

conn.commit()

print(f"\n{'='*60}")
print(f"  DALLA TERRA WINERY DIRECT - SUMMARY")
print(f"{'='*60}")
print(f"  Producers processed: {len(seen)}")
print(f"  New added:           {len(added)}")
print(f"  Existing matched:    {len(updated_list)}")
print(f"  FL created/updated:  {fl_created}/{fl_updated}")
print(f"  NY created/updated:  {ny_created}/{ny_updated}")

# Spot check
print(f"\n  Spot check (10 random Dalla Terra records):")
rows = conn.execute(
    "SELECT p.producer_name, p.producer_country, d.state, d.distributor_name, d.confidence "
    "FROM distributions d JOIN producers p ON p.producer_id=d.producer_id "
    "WHERE d.importer_id=? ORDER BY RANDOM() LIMIT 10", (importer_id,)
).fetchall()
for r in rows:
    print(f"    {r[0]:30s} {r[1]:8s} {r[2]} | {r[3]} ({r[4]})")

# Named verification
print(f"\n  Named verification:")
for vname in ["Vietti", "Poliziano", "Inama", "Siro Pacenti", "Selvapiana"]:
    row = conn.execute(
        "SELECT p.producer_name, p.producer_country, i.importer_name, "
        "f.distributor_name, f.confidence, n.distributor_name, n.confidence "
        "FROM producers p "
        "LEFT JOIN distributions f ON f.producer_id=p.producer_id AND f.state='FL' "
        "LEFT JOIN distributions n ON n.producer_id=p.producer_id AND n.state='NY' "
        "LEFT JOIN importers i ON i.importer_id=COALESCE(f.importer_id, n.importer_id) "
        "WHERE LOWER(p.producer_name) = LOWER(?)", (vname,)
    ).fetchone()
    if row:
        fl = f"{row[3]}({row[4]})" if row[3] else "None"
        ny = f"{row[5]}({row[6]})" if row[5] else "None"
        print(f"    {row[0]:20s} {row[1]:8s} Imp:{row[2] or '?':28s} FL:{fl:20s} NY:{ny}")
    else:
        print(f"    {vname}: NOT FOUND")

total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\n  Total DB producers: {total:,}")
conn.close()
