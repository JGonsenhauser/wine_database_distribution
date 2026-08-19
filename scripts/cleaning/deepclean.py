"""
deepclean.py — Deep pattern clean: remove all non-winery entries from producers table.
"""
import sqlite3, re, uuid
from pathlib import Path
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[2]
conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
conn.row_factory = sqlite3.Row

all_producers = conn.execute("SELECT producer_id, producer_name FROM producers ORDER BY producer_name").fetchall()
before_count = len(all_producers)
print(f"Producers before: {before_count:,}")

REJECT_PATTERNS = [
    r"^\s*$",
    r"^\d+$",
    r"^\d{4}[\s\-]",
    r".{120,}",
    r"\n|\r",
    r"\|{2,}",
    r"^\W+$",
    r"^\s*[+|(\[<]",
    r"@",
    r"\+\d{2}",
    r"\.(com|net|org|edu|html|php|aspx)",
    r"https?://",
    r"www\.",
    r"(slot|gacor|casino|situs|judi|togel|poker|betting|bonanza|menjadi)",
    r"(138|777|888)\s*(slot|casino|situs)",
    r"qu'est-ce|alors\s+que|c'est\s+|est\s+un\s+",
    r"(apply for|scholarship|phd|masters of research|funding)",
    r"(privacy policy|terms of use|cookie|all rights reserved)",
    r"(click here|read more|learn more|sign up|log in|subscribe)",
    r"(artificial sweetener|appellations reviewed)",
    r"(press release|newsletter|media contact)",
    r"(out of stock|add to cart|buy now|free shipping)",
    r"^(about|contact|shop|home|search|login|register|cart|menu|back|next|prev)$",
    r"^\s*(blanc de blanc|blanc de noirs|brut nature|extra brut|demi[- ]sec)$",
    r"^\s*(red wine|white wine|ros\xe9 wine|sparkling wine|dessert wine)$",
    r"(tasting note|serving suggestion|food pairing|\d+\s*oz\b|\d+\s*ml\b)",
    r"^(wine|wines|winery|wineries|vineyard|vineyards|estate|estates)$",
    r"^(red|white|ros\xe9|rose|pink|orange|natural|organic|biodynamic)$",
    r"^(north|south|east|west|central|upper|lower|new|old|grand|petit|petite)$",
    r"^(january|february|march|april|may|june|july|august|september|october|november|december)$",
    r"^(monday|tuesday|wednesday|thursday|friday|saturday|sunday)$",
    r"^(art|arts|award|awards|available|archive|archived|article)$",
    r"^(about|distilled|distillers|dismiss|diva|divine|direct|discover|display|disclose|dispatch)$",
    r"(sherry aanntti|alasan)",
    r"[\u0600-\u06FF]",
    r"[\u4E00-\u9FFF]",
    r"[\uAC00-\uD7AF]",
    r"[\u0900-\u097F]",
    # Known junk from Bordeaux/Rioja/VDP scrapes
    r"^D\xe9couvrir la carte$",
    r"^O\xf9 d\xe9guster",
    r"^R\xe9sum\xe9 IA$",
    r"^L.audace d.\xeatre Bordeaux$",
    r"^Alors,",
    r"^Dinner is served",
    r"^The page you.re looking for",
    r"^TELEFONO$",
    r"^Direcci\xf3n$",
    r"^Vinitaly \d{4}",
    # Condiment/food products
    r"(Jamaica Nice|Eaton.s Scotch|Marie Sharp)",
    r"(Scotch Bonnet|Pepper Sauce|BBQ Sauce|Jerk Sauce|Seasoning \d|Tea \(24|Bammy|Spiced Bun|Habanero|Hot Mustard)",
    r"(Copyright|All Rights Reserved)",
]

WINERY_SIGNALS = {
    "domaine", "chateau", "ch\xe2teau", "tenuta", "podere", "fattoria",
    "cantina", "cantine", "bodega", "bodegas", "quinta", "weingut",
    "abbazia", "castello", "mas ", "clos ", "cave ", "caves ",
    "maison", "villa ", "azienda", "estate", "vineyard", "winery",
    "dominio", "vigneti", "vigne", "vigna", "finca", "hacienda", "schloss",
    "produttori", "champagne",
}

has_dist = set(r[0] for r in conn.execute("SELECT DISTINCT producer_id FROM distributions").fetchall())

junk_ids = []
suspicious_ids = []

for pid, name in all_producers:
    rejected = False
    for pat in REJECT_PATTERNS:
        try:
            if re.search(pat, name, re.IGNORECASE):
                junk_ids.append(pid)
                rejected = True
                break
        except re.error:
            continue
    if rejected:
        continue

    # Single-word entries with no distribution records and no winery signal
    words = name.strip().split()
    if len(words) == 1 and pid not in has_dist:
        has_signal = any(s in name.lower() for s in WINERY_SIGNALS)
        if not has_signal:
            suspicious_ids.append(pid)

print(f"Hard junk: {len(junk_ids)}")
print(f"Suspicious single-word (no dist): {len(suspicious_ids)}")

# Delete junk
if junk_ids:
    batch = 500
    for i in range(0, len(junk_ids), batch):
        b = junk_ids[i:i+batch]
        ph = ",".join("?" * len(b))
        conn.execute(f"DELETE FROM distributions WHERE producer_id IN ({ph})", b)
        conn.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", b)
    conn.commit()
    print(f"Deleted {len(junk_ids)} hard junk producers")

# Delete suspicious single-word
if suspicious_ids:
    batch = 500
    for i in range(0, len(suspicious_ids), batch):
        b = suspicious_ids[i:i+batch]
        ph = ",".join("?" * len(b))
        conn.execute(f"DELETE FROM producers WHERE producer_id IN ({ph})", b)
    conn.commit()
    print(f"Deleted {len(suspicious_ids)} suspicious single-word producers")

# Final
after_count = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
dist_count = conn.execute("SELECT COUNT(*) FROM distributions").fetchone()[0]

print(f"\nProducers before: {before_count:,}")
print(f"Producers after:  {after_count:,}")
print(f"Removed:          {before_count - after_count:,}")
print(f"Distributions:    {dist_count:,}")

# Random sample
print("\nRandom 15 (sanity check):")
for r in conn.execute("SELECT producer_name, producer_country FROM producers ORDER BY RANDOM() LIMIT 15").fetchall():
    print(f"  {r[0]:45s} {r[1] or '?'}")

conn.close()
