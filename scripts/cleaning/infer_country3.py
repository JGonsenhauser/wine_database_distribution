"""
infer_country3.py — Third pass: name suffix/pattern heuristics for remaining NULLs
"""
import sqlite3, re
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
c = conn.cursor()

# Italian name patterns (very common in wine)
ITALIAN_SUFFIXES = [
    r"elli$", r"etti$", r"otti$", r"ucci$", r"acci$", r"occi$",
    r"ini$", r"oni$", r"ani$", r"eni$", r"ari$",
    r"ato$", r"ato\b", r"ino$", r"ina$", r"ino\b",
    r"esco$", r"esca$", r"osi$", r"osi\b",
    r"aldi$", r"olfi$", r"alfi$",
    r"acca$", r"ucca$", r"occa$",
    r"ieri$", r"iero$", r"iero\b",
    r"essa$", r"essa\b", r"assa$",
    r"ello$", r"ella$", r"illo$", r"illa$",
]

ITALIAN_WORDS = [
    r"\bVino\b", r"\bVini\b", r"\bCasa\b", r"\bFratelli\b", r"\bFigli\b",
    r"\bSocieta\b", r"\bAgricola\b", r"\bVinicola\b", r"\bPoggio\b",
    r"\bRocca\b", r"\bTorre\b", r"\bVecchio\b", r"\bNuovo\b",
    r"\bMonte\b", r"\bCampo\b", r"\bCol\b", r"\bCorte\b",
    r"\bPalazzo\b", r"\bFonte\b", r"\bSan\b.*\b(Lorenzo|Marco|Pietro|Giovanni|Michele|Felice|Giorgio)",
    r"\bSanta\b.*\b(Maria|Margherita|Cristina|Teresa)",
    r"\bColli\b", r"\bValle\b", r"\bPiano\b", r"\bBosco\b",
    r"\bVigna\b", r"\bVigneto\b", r"\bPodere\b", r"\bMasseria\b",
    r"\bCasale\b", r"\bBorgo\b", r"\bConti\b", r"\bDuca\b",
]

FRENCH_WORDS = [
    r"\bClos\b", r"\bDomaine\b", r"\bChâteau\b", r"\bChateau\b",
    r"\bMaison\b", r"\bCave\b", r"\bHenri\b", r"\bJean\b",
    r"\bPierre\b", r"\bFrançois\b", r"\bFrancois\b", r"\bMarcel\b",
    r"\bAndré\b", r"\bAndre\b", r"\bLouis\b", r"\bRené\b",
    r"\bRene\b", r"\bPaul\b", r"\bAlbert\b", r"\bBernard\b",
    r"\bPhilippe\b", r"\bMichel\b", r"\bJacques\b", r"\bYves\b",
    r"\bGérard\b", r"\bGerard\b", r"\bLaurent\b",
    r"\bVignoble\b", r"\bFils\b", r"\bFreres\b", r"\bFrères\b",
    r"\bSelections\b.*\bFrench\b",
]

SPANISH_WORDS = [
    r"\bBodegas?\b", r"\bViña\b", r"\bVina\b", r"\bFinca\b",
    r"\bMarqués\b", r"\bMarques\b", r"\bConde\b", r"\bDon\b",
    r"\bHijos\b", r"\bHermanos\b",
]

GERMAN_WORDS = [
    r"\bWeingut\b", r"\bSchloss\b", r"\bGut\b",
    r"\bWinzer\b", r"\bKellerei\b",
]

PORTUGUESE_WORDS = [
    r"\bQuinta\b", r"\bHerdade\b", r"\bAdega\b",
]

def infer_country_from_name(name):
    """Use linguistic patterns to guess country."""
    n = name.strip()

    # French: Château/Domaine/Maison prefix is very strong
    if re.match(r"^(Château|Chateau|Domaine|Maison|Clos)\s", n):
        return "France", None
    # But some Domaine could be Italian (rare) — check Italian words too

    # Italian: Tenuta/Cantina/Fattoria/Podere/Azienda/Castello di
    if re.match(r"^(Tenuta|Cantina|Fattoria|Podere|Azienda|Masseria|Marchesi|Barone)\s", n):
        return "Italy", None
    if re.match(r"^Castello\s+(di|de)\s", n):
        return "Italy", None

    # Spanish: Bodegas/Viña/Finca
    if re.match(r"^(Bodegas?|Finca)\s", n):
        return "Spain", None

    # German: Weingut/Schloss
    if re.match(r"^(Weingut|Schloss)\s", n):
        return "Germany", None

    # Portuguese: Quinta/Herdade
    if re.match(r"^(Quinta|Herdade)\s", n):
        return "Portugal", None

    # Champagne in name
    if "Champagne" in n:
        return "France", "Champagne"

    # Check Italian suffix patterns
    n_lower = unidecode(n).lower()
    italian_score = 0
    for pat in ITALIAN_SUFFIXES:
        if re.search(pat, n_lower):
            italian_score += 1
    for pat in ITALIAN_WORDS:
        if re.search(pat, n, re.I):
            italian_score += 2
    if italian_score >= 2:
        return "Italy", None

    # Check French word patterns
    french_score = 0
    for pat in FRENCH_WORDS:
        if re.search(pat, n, re.I):
            french_score += 2
    if french_score >= 2:
        return "France", None

    # Check Spanish patterns
    for pat in SPANISH_WORDS:
        if re.search(pat, n, re.I):
            return "Spain", None

    # Check German patterns
    for pat in GERMAN_WORDS:
        if re.search(pat, n, re.I):
            return "Germany", None

    # Check Portuguese
    for pat in PORTUGUESE_WORDS:
        if re.search(pat, n, re.I):
            return "Portugal", None

    return None, None

# Process all NULL-country producers
c.execute("SELECT producer_id, producer_name FROM producers WHERE producer_country IS NULL")
null_rows = c.fetchall()

updated = 0
by_country = {}

for row in null_rows:
    pid, pname = row[0], row[1]
    country, region = infer_country_from_name(pname)
    if country:
        c.execute("UPDATE producers SET producer_country=?, producer_region=COALESCE(producer_region,?), updated_at=datetime('now') WHERE producer_id=?",
                  (country, region, pid))
        updated += 1
        by_country[country] = by_country.get(country, 0) + 1

conn.commit()

print(f"NULL before: {len(null_rows)}")
print(f"Updated: {updated}")

print("\nBy country:")
for country, cnt in sorted(by_country.items(), key=lambda x: -x[1]):
    print(f"  {cnt:5d}  {country}")

c.execute("SELECT COUNT(*) FROM producers WHERE producer_country IS NULL")
remaining = c.fetchone()[0]
print(f"\nStill NULL: {remaining}")

# Final country distribution
print("\nFull country distribution:")
c.execute("SELECT producer_country, COUNT(*) FROM producers GROUP BY producer_country ORDER BY COUNT(*) DESC LIMIT 20")
for r in c.fetchall():
    print(f"  {r[1]:5d}  {r[0] or 'NULL'}")

total = c.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\nTotal: {total}, With country: {total - remaining} ({round(100*(total-remaining)/total,1)}%)")

conn.close()
