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
    ("Joiseph", "Austria", "Burgenland"),
    ("Ohlzelt", "Austria", "Kamptal"),
    ("Sonntag Geschlossen", "Austria", "Weinviertel"),
    ("Noel Bazin", "France", "Champagne"),
    ("Migot", "France", "Lorraine"),
    ("Julian Haart", "Germany", "Mosel"),
    ("Julien Renard", "Germany", "Mosel"),
    ("Peter Lauer", "Germany", "Mosel"),
    ("Lardot", "Germany", "Mosel"),
    ("Ludes", "Germany", "Mosel"),
    ("Max Kilburg", "Germany", "Mosel"),
    ("Stein", "Germany", "Mosel"),
    ("Tennstedt", "Germany", "Mosel"),
    ("Vollenweider", "Germany", "Mosel"),
    ("Weiser-Kunstler", "Germany", "Mosel"),
    ("Dostert", "Germany", "Obermosel"),
    ("Hild", "Germany", "Obermosel"),
    ("Emrich-Schonleber", "Germany", "Nahe"),
    ("Glow Glow", "Germany", "Nahe"),
    ("JB Becker", "Germany", "Rheingau"),
    ("Keller", "Germany", "Rheinhessen"),
    ("Kissinger-Bahr", "Germany", "Rheinhessen"),
    ("Lena Singer-Fischer", "Germany", "Rheinhessen"),
    ("Carsten Saalwachter", "Germany", "Rheinhessen"),
    ("Seehof", "Germany", "Rheinhessen"),
    ("Brand", "Germany", "Pfalz"),
    ("Durst", "Germany", "Pfalz"),
    ("Hammelmann", "Germany", "Pfalz"),
    ("Muller-Ruprecht", "Germany", "Pfalz"),
    ("Leipold", "Germany", "Franken"),
    ("Stefan Vetter", "Germany", "Franken"),
    ("Wein Goutte", "Germany", "Franken"),
    ("Beurer", "Germany", "Wurttemberg"),
    ("Roterfaden", "Germany", "Wurttemberg"),
    ("Enderle & Moll", "Germany", "Baden"),
    ("Shelter", "Germany", "Baden"),
    ("Wasenhaus", "Germany", "Baden"),
    ("Jess Miller", "USA", "Oregon"),
    ("Perkins-Harter", "USA", "Oregon"),
    ("Jasud and Beta", "USA", "California"),
]

# Upsert importer
importer_row = conn.execute(
    "SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", ("%vom boden%",)
).fetchone()
if importer_row:
    importer_id = importer_row[0]
    print("Importer found: Vom Boden")
else:
    importer_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website, national_coverage) VALUES (?,?,?,?)",
        (importer_id, "Vom Boden", "https://www.vomboden.com", 1)
    )
    print("Importer created: Vom Boden")

today = date.today().isoformat()
added = []
updated = []
fl_created = fl_updated = ny_skipped = 0

for producer_name, country, region in producers_to_add:
    n = normalize(producer_name)
    existing = conn.execute(
        "SELECT producer_id, producer_name FROM producers WHERE LOWER(producer_name) = ?", (n,)
    ).fetchone()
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
        if country:
            conn.execute(
                "UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                (country, region, producer_id)
            )
        updated.append(f"{producer_name} -> {existing[1]}")
        print(f"  EXISTING: {producer_name} (matched: {existing[1]})")
    else:
        producer_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
            (producer_id, producer_name.strip(), country, region)
        )
        added.append(producer_name)
        print(f"  NEW: {producer_name} ({country}, {region})")

    # FL — JB Maverick confirmed
    fl_ex = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='FL'", (producer_id,)).fetchone()
    if fl_ex:
        conn.execute(
            "UPDATE distributions SET distributor_name=?, importer_id=?, confidence='high', needs_review=0, "
            "source_name='vom_boden_manual', last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
            ("JB Maverick of Florida", importer_id, today,
             "FL: JB Maverick confirmed. Importer: Vom Boden.", fl_ex[0])
        )
        fl_updated += 1
    else:
        conn.execute(
            "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
            "confidence, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), producer_id, importer_id, "FL", "JB Maverick of Florida", "high",
             "vom_boden_manual", today, 0, "FL: JB Maverick confirmed. Importer: Vom Boden.")
        )
        fl_created += 1

    # NY — unknown, preserve existing if any, do not create new
    ny_ex = conn.execute("SELECT dist_id, distributor_name, confidence FROM distributions WHERE producer_id=? AND state='NY'", (producer_id,)).fetchone()
    if ny_ex:
        conn.execute("UPDATE distributions SET importer_id=?, updated_at=datetime('now') WHERE dist_id=?",
                     (importer_id, ny_ex[0]))
        print(f"    NY kept existing: {ny_ex[1]} ({ny_ex[2]})")
    else:
        ny_skipped += 1
        print(f"    NY skipped (unknown)")

conn.commit()

print(f"\n{'='*60}")
print(f"  VOM BODEN - SUMMARY")
print(f"{'='*60}")
print(f"  Producers processed: {len(producers_to_add)}")
print(f"  New added:           {len(added)}")
print(f"  Existing updated:    {len(updated)}")
print(f"  FL created/updated:  {fl_created}/{fl_updated}")
print(f"  NY skipped (unknown):{ny_skipped}")

# Verification
print(f"\n  Verification:")
for vname in ["Peter Lauer", "Emrich-Schonleber", "Weiser-Kunstler", "Keller", "Enderle & Moll"]:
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
        ny_info = f"{row[6]}({row[7]})" if row[6] else "None"
        print(f"    {row[0]:25s} {row[1]:8s} {row[2] or '':15s} Imp:{row[3]:12s} FL:{row[4]}({row[5]}) NY:{ny_info}")
    else:
        print(f"    {vname}: NOT FOUND")

total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\n  Total DB producers: {total:,}")
conn.close()
