"""
fix_berns.py — Clean junk Bern's producers and resolve country for real ones
"""
import sqlite3, re, uuid
from datetime import date
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

c = conn.cursor()
c.execute("""SELECT p.producer_id, p.producer_name FROM producers p
JOIN distributions d ON d.producer_id = p.producer_id
WHERE d.source_name LIKE '%bern%' AND p.producer_country IS NULL
ORDER BY p.producer_name""")
rows = c.fetchall()
print(f"Bern's NULL-country producers: {len(rows)}")

# ── Identify junk entries ────────────────────────────────────────────────
junk_ids = set()
real_producers = []

for pid, name in rows:
    n = name.strip()
    is_junk = False

    # Mojibake / encoding garbage
    if any(c in n for c in ["\ufffd", "\x00"]):
        is_junk = True
    # Price fragments at end
    elif re.search(r"\d+\.\d{2}\s*$", n):
        is_junk = True
    # Parenthetical or dash fragments
    elif n.startswith("(") or n.startswith("- "):
        is_junk = True
    # Table of contents: region name + page number
    elif re.search(r"\s+\d{1,3}\s*$", n) and not re.match(r"^(Chateau|Domaine|Weingut)", n, re.I):
        is_junk = True
    # Pure region/category headers
    elif n.upper() in ("BOURGOGNE", "BORDEAUX", "ALSACE", "AMERICA", "AUSTRIA",
                        "COPYRIGHT", "DESSERT WINES", "BRUT", "ROSE", "CHAMPAGNE"):
        is_junk = True
    # Contains "page" or copyright
    elif re.match(r"^(Page|Copyright|Table of Contents|Index)", n, re.I):
        is_junk = True
    # Wine description fragments (not producer names)
    elif re.match(r"^(As a result|Brut Ros|Blanc de|Coeur de|Clos de la Truf)", n):
        is_junk = True
    # Very short meaningless
    elif len(n) < 4:
        is_junk = True

    if is_junk:
        junk_ids.add(pid)
    else:
        real_producers.append((pid, n))

print(f"Junk to delete: {len(junk_ids)}")
print(f"Real to resolve: {len(real_producers)}")

# ── Delete junk producers and their distributions ────────────────────────
for pid in junk_ids:
    conn.execute("DELETE FROM distributions WHERE producer_id = ?", (pid,))
    conn.execute("DELETE FROM producers WHERE producer_id = ?", (pid,))
conn.commit()
print(f"Deleted {len(junk_ids)} junk producers")

# ── Resolve country for real producers ───────────────────────────────────
# Many of these are actually recognizable — apply known patterns

# French patterns
FRENCH_PATTERNS = [
    r"^(Ch[aâ]teau|Domaine|Maison|Clos|Mas\s|Cave|Vignoble)",
    r"(Champagne|Bordeaux|Burgundy|Bourgogne|Rh[oô]ne|Loire|Alsace|Provence|Beaujolais|Jura)",
    r"^(Jean|Pierre|Henri|Louis|Marcel|Bernard|Philippe|Michel|Jacques|Yves|Ren[eé]|Andr[eé]|Laurent|Paul|Albert|Fran[cç]ois|G[eé]rard|Thierry|Olivier|Didier|St[eé]phane|Pascal|Patrick|Bruno|Arnaud|Fr[eé]d[eé]ric|Sylvain|Emmanuel)\b",
    r"(P[eè]re|Fils|Fr[eè]res|et Fils|Cuv[eé]e)",
]

ITALIAN_PATTERNS = [
    r"^(Tenuta|Fattoria|Podere|Cantina|Azienda|Castello|Villa|Cascina|Marchesi|Barone|Masseria|Poggio|Rocca)",
    r"(Barolo|Barbaresco|Brunello|Chianti|Amarone|Prosecco|Franciacorta|Montepulciano)",
    r"(elli|etti|otti|ucci|ini|oni|ani|ari|iero|ella|ello|ola|olo)$",
]

SPANISH_PATTERNS = [
    r"^(Bodegas?|Vi[nñ]a|Finca|Celler|Dominio|Marqu[eé]s)",
    r"(Rioja|Ribera|Priorat|Tempranillo|Garnacha|Albari[nñ]o)",
]

GERMAN_PATTERNS = [
    r"^(Weingut|Schloss|Dr\.\s|Kloster|Stift)",
    r"(Mosel|Rheingau|Pfalz|Riesling|Sp[aä]tlese|Auslese|Kabinett)",
]

PORTUGUESE_PATTERNS = [
    r"^(Quinta|Herdade|Adega)",
    r"(Douro|Porto|Madeira|Vinho Verde|Alentejo)",
]

US_PATTERNS = [
    r"(Napa|Sonoma|Paso Robles|Willamette|Santa Barbara|Oregon|Washington|California)",
]

AUSTRALIA_PATTERNS = [
    r"(Barossa|McLaren Vale|Clare Valley|Hunter Valley|Yarra Valley|Margaret River)",
]

NZ_PATTERNS = [
    r"(Marlborough|Central Otago|Hawke)",
]

SA_PATTERNS = [
    r"(Stellenbosch|Swartland|Franschhoek|Cape)",
]

ARG_PATTERNS = [
    r"(Mendoza|Malbec|Patagonia)",
]

CHILE_PATTERNS = [
    r"(Maipo|Colchagua|Casablanca Valley|Rapel|Aconcagua)",
]

resolved = 0
still_unresolved = []

for pid, name in real_producers:
    country = None
    region = None
    n = unidecode(name)

    for pat in FRENCH_PATTERNS:
        if re.search(pat, n, re.I):
            country = "France"
            # Try to extract region
            for reg_pat, (_, reg) in [
                (r"Champagne", ("France", "Champagne")),
                (r"Bordeaux|Medoc|Pauillac|St.Est|Margaux|Graves|Sauternes|Pomerol|St.Emilion", ("France", "Bordeaux")),
                (r"Bourgogne|Burgundy|Beaune|Nuits|Gevrey|Meursault|Pommard|Volnay|Chablis|Montrachet", ("France", "Burgundy")),
                (r"Rh[oô]ne|Hermitage|Gigondas|Chateauneuf|C[oô]te R[oô]tie", ("France", "Rhone Valley")),
                (r"Loire|Sancerre|Vouvray|Chinon|Muscadet|Anjou", ("France", "Loire Valley")),
                (r"Alsace", ("France", "Alsace")),
                (r"Provence", ("France", "Provence")),
                (r"Beaujolais", ("France", "Beaujolais")),
            ]:
                if re.search(reg_pat, n, re.I):
                    region = reg
                    break
            break

    if not country:
        for pat in ITALIAN_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Italy"
                break

    if not country:
        for pat in SPANISH_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Spain"
                break

    if not country:
        for pat in GERMAN_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Germany"
                break

    if not country:
        for pat in PORTUGUESE_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Portugal"
                break

    if not country:
        for pat in US_PATTERNS:
            if re.search(pat, n, re.I):
                country = "USA"
                break

    if not country:
        for pat in AUSTRALIA_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Australia"
                break

    if not country:
        for pat in NZ_PATTERNS:
            if re.search(pat, n, re.I):
                country = "New Zealand"
                break

    if not country:
        for pat in SA_PATTERNS:
            if re.search(pat, n, re.I):
                country = "South Africa"
                break

    if not country:
        for pat in ARG_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Argentina"
                break

    if not country:
        for pat in CHILE_PATTERNS:
            if re.search(pat, n, re.I):
                country = "Chile"
                break

    if country:
        conn.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                     (country, region, pid))
        resolved += 1
    else:
        still_unresolved.append(name)

conn.commit()
print(f"Resolved: {resolved}")
print(f"Still unresolved: {len(still_unresolved)}")

# Write unresolved
with open(str(ROOT / "data" / "raw" / "berns_unresolved.txt"), "w", encoding="utf-8") as f:
    for name in still_unresolved:
        f.write(name + "\n")

# Final stats
c.execute("SELECT COUNT(*) FROM producers")
tp = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NOT NULL")
wc = c.fetchone()[0]

print(f"\nFinal:")
print(f"  Total producers: {tp:,}")
print(f"  With country: {wc:,} ({round(100*wc/tp,1)}%)")
print(f"  Junk deleted: {len(junk_ids)}")
print(f"  Country resolved: {resolved}")
print(f"  Still unresolved: {len(still_unresolved)} (written to data/raw/berns_unresolved.txt)")

# Country breakdown for Bern's producers
print("\nBern's producers country breakdown:")
c.execute("""SELECT COALESCE(p.producer_country, '(unknown)'), COUNT(*)
FROM producers p JOIN distributions d ON d.producer_id = p.producer_id
WHERE d.source_name LIKE '%bern%'
GROUP BY p.producer_country ORDER BY COUNT(*) DESC""")
for r in c.fetchall():
    print(f"  {r[1]:5d}  {r[0]}")

conn.close()
