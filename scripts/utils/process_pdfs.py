"""
process_pdfs.py — Parse unprocessed distributor PDFs
"""
import sqlite3, uuid, re, os, shutil
from datetime import date
from unidecode import unidecode
from pathlib import Path
import pdfplumber

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(ROOT / "data" / "db" / "wineroutes.db")
TODAY = date.today().isoformat()
conn = sqlite3.connect(DB_PATH)

PDF_DIR = ROOT / "data" / "raw" / "distributor_pdfs"
PROCESSED_DIR = PDF_DIR / "processed"
PROCESSED_DIR.mkdir(exist_ok=True)

# Already processed files
already_processed = set(f.name for f in PROCESSED_DIR.iterdir() if f.suffix == ".pdf")

NOISE = {"wine", "wines", "portfolio", "home", "about", "contact", "red", "white",
         "rosé", "rose", "sparkling", "spirits", "beer", "total", "subtotal",
         "price", "qty", "quantity", "case", "bottle", "vintage", "blend",
         "reserve", "grand cru", "premier cru", "page", "continued", "index",
         "description", "sku", "upc", "item", "code", "category", "net",
         "tax", "notes", "date", "february", "march", "january", "april",
         "pricebook", "catalog", "price list", "effective", "confidential"}

def is_valid(name):
    if not name or len(name) < 3 or len(name) > 60:
        return False
    if name.lower().strip() in NOISE:
        return False
    if re.match(r"^\d", name) or re.search(r"[<>{}=\[\]@#$%^&*]", name):
        return False
    if re.match(r"^(Page|Total|Sub|Grand|Net|Tax|Qty|Price|SKU|UPC|Item|Code|Date|Effective|Confidential)", name, re.I):
        return False
    if re.search(r"\$\d+|\d+\.\d{2}$", name):
        return False
    if re.match(r"^(19|20)\d{2}$", name):
        return False
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", name):
        return False
    # Grape+vintage = wine name not producer
    if re.search(r"\b(Malbec|Cabernet|Pinot|Chardonnay|Merlot|Syrah|Sauvignon|Riesling)\b.*\b(19|20)\d{2}\b", name, re.I):
        return False
    return True

def norm(name):
    return unidecode(name).lower().strip()

def upsert_producer(name, country=None, region=None):
    n = norm(name)
    row = conn.execute("SELECT producer_id FROM producers WHERE LOWER(producer_name) = ?", (n,)).fetchone()
    if row:
        pid = row[0]
        if country:
            conn.execute("UPDATE producers SET producer_country=COALESCE(producer_country,?), producer_region=COALESCE(producer_region,?) WHERE producer_id=?", (country, region, pid))
        return pid, True  # existed
    pid = str(uuid.uuid4())
    conn.execute("INSERT INTO producers (producer_id, producer_name, producer_country, producer_region) VALUES (?,?,?,?)",
                 (pid, name.strip(), country, region))
    return pid, False  # new

def upsert_dist(pid, state, dist_name, source_name):
    existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state=?", (pid, state)).fetchone()
    if existing:
        conn.execute("UPDATE distributions SET distributor_name=COALESCE(distributor_name,?), confidence='high', source_name=?, last_verified=?, updated_at=datetime('now') WHERE dist_id=?",
                     (dist_name, source_name, TODAY, existing[0]))
        return "updated"
    did = str(uuid.uuid4())
    conn.execute("INSERT INTO distributions (dist_id, producer_id, state, distributor_name, confidence, source_name, last_verified) VALUES (?,?,?,?,?,?,?)",
                 (did, pid, state, dist_name, "high", source_name, TODAY))
    return "added"

# Infer distributor and state from filename
def infer_from_filename(fname):
    fl = fname.lower()
    if "crescendo" in fl:
        return "Crescendo Fine Wines", "FL"
    if "ace" in fl:
        return "ACE Wine and Spirits", "FL"
    if "flowstate" in fl:
        return "FlowState", "FL"
    if "provintners" in fl or "pro vintners" in fl:
        return "ProVintners", "FL"
    if "alchemy" in fl:
        return "Alchemy of the Spirit", "FL"
    # Default
    return fname.split(" - ")[0].split("(")[0].strip(), "FL"

# ── Process each PDF ─────────────────────────────────────────────────────
pdf_files = [f for f in PDF_DIR.iterdir() if f.suffix == ".pdf" and f.name not in already_processed]
print(f"Unprocessed PDFs found: {len(pdf_files)}")

for pdf_path in sorted(pdf_files):
    print(f"\n{'─'*60}")
    print(f"PDF: {pdf_path.name}")
    print(f"{'─'*60}")

    dist_name, state = infer_from_filename(pdf_path.name)
    print(f"  Distributor: {dist_name} ({state})")

    producers = set()
    try:
        with pdfplumber.open(pdf_path) as pdf:
            print(f"  Pages: {len(pdf.pages)}")

            for page in pdf.pages:
                text = page.extract_text() or ""

                # Extract from tables
                tables = page.extract_tables()
                for table in tables:
                    if table:
                        for row in table:
                            if row:
                                for cell in row:
                                    if cell:
                                        cell = cell.strip()
                                        if is_valid(cell) and not re.match(r"^\$?\d", cell):
                                            producers.add(cell)

                # Extract from text lines
                for line in text.split("\n"):
                    line = line.strip()
                    if not line or len(line) < 3:
                        continue
                    # ALL CAPS headers (likely producer names in price lists)
                    if re.match(r"^[A-Z][A-Z\s&'\-\.]{3,40}$", line):
                        name = line.strip().title()
                        if is_valid(name):
                            producers.add(name)
                    # Title case short lines
                    elif re.match(r"^[A-Z][a-z]", line) and len(line) < 50:
                        parts = line.split(",")[0].split("(")[0].strip()
                        if is_valid(parts):
                            producers.add(parts)

    except Exception as e:
        print(f"  Parse error: {e}")
        continue

    # Filter noise
    filtered = set()
    for name in producers:
        if is_valid(name) and not re.match(r"^(February|March|January|April|May|June|July|August|September|October|November|December|Monday|Tuesday|Wednesday|Volume|Description|Category|Effective)", name, re.I):
            filtered.add(name)

    print(f"  Producers extracted: {len(filtered)}")

    # Store in database
    matched = 0
    new_added = 0
    dists_created = 0

    for pname in filtered:
        pid, existed = upsert_producer(pname)
        if existed:
            matched += 1
        else:
            new_added += 1

        # Add FL distribution
        action = upsert_dist(pid, state, dist_name, "pdf_upload")
        if action == "added":
            dists_created += 1

        # Also ensure NY distribution exists
        ny_existing = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='NY'", (pid,)).fetchone()
        if not ny_existing:
            upsert_dist(pid, "NY", "Empire Merchants", "pdf_upload")
            dists_created += 1

    conn.commit()

    print(f"  Matched to existing DB: {matched}")
    print(f"  New producers added: {new_added}")
    print(f"  Distribution records created: {dists_created}")

    # Move to processed
    dest = PROCESSED_DIR / pdf_path.name
    shutil.move(str(pdf_path), str(dest))
    print(f"  Moved to processed/")

conn.commit()

# Final stats
total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
fl = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'").fetchone()[0]
ny = conn.execute("SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'").fetchone()[0]

print(f"\n{'='*60}")
print(f"  PDF PROCESSING COMPLETE")
print(f"{'='*60}")
print(f"  PDFs processed: {len(pdf_files)}")
print(f"  Total producers: {total:,}")
print(f"  FL coverage: {fl:,} ({round(100*fl/total,1)}%)")
print(f"  NY coverage: {ny:,} ({round(100*ny/total,1)}%)")

conn.close()
