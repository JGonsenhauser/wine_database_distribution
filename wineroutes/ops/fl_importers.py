"""Florida importer registry from the TTB federal permit list.

A Florida-premises TTB importer permit is the cleanest public identity
source for 'importers in the Florida market.' Producer links from their
websites are importer-only — no invented state distributor.
"""
from __future__ import annotations

import csv
import io
import re
import uuid
from pathlib import Path

import requests

from wineroutes.normalize.names import normalize_name
from wineroutes.paths import FL_TTB_IMPORTERS, TTB_IMPORTER_CSV, ensure_dirs

TTB_URL = "https://www.ttb.gov/system/files/2025-04/FRL_Alcohol_Importer_Permit_List.csv"

WINE_HINTS = (
    "wine", "wines", "vino", "vinos", "vine", "vineyard", "cellar", "cellars",
    "selection", "selections", "merchant", "bodega", "domaine", "import",
    "imports", "importer", "vinum", "chateau", "château",
)
SKIP_OWNERS = (
    "southern glazer", "republic national", "rndc", "breakthru", "bacardi",
    "diageo", "pernod", "brown-forman", "constellation brands",
)


def download_ttb_list(dest: Path | None = None) -> Path:
    dest = dest or TTB_IMPORTER_CSV
    ensure_dirs()
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(
        TTB_URL,
        timeout=120,
        headers={"User-Agent": "WineRoutes research bot (research@wineroutes.app)"},
    )
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def _decode(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _display_name(row: dict) -> str:
    return (row.get("Operating_Name") or row.get("Owner_Name") or "").strip()


def _is_wineish(row: dict) -> bool:
    blob = f"{row.get('Owner_Name') or ''} {row.get('Operating_Name') or ''}".lower()
    if any(s in blob for s in SKIP_OWNERS):
        return False
    return any(h in blob for h in WINE_HINTS)


def load_fl_importers(path: Path | None = None, *, wine_only: bool = True) -> list[dict]:
    src = path or TTB_IMPORTER_CSV
    if not src.exists():
        download_ttb_list(src)
    rows = list(csv.DictReader(io.StringIO(_decode(src))))
    out = []
    for row in rows:
        permit = (row.get("Permit_Number") or "").strip().upper()
        if not permit.startswith("FL-"):
            continue
        if wine_only and not _is_wineish(row):
            continue
        name = _display_name(row)
        if not name:
            continue
        out.append(
            {
                "permit": permit,
                "name": name,
                "legal_name": (row.get("Owner_Name") or "").strip(),
                "city": (row.get("City") or "").strip().title(),
                "street": (row.get("Street") or "").strip(),
                "zip": (row.get("Prem_Zip") or "").strip(),
            }
        )
    return out


def write_fl_csv(rows: list[dict], dest: Path | None = None) -> Path:
    dest = dest or FL_TTB_IMPORTERS
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["permit", "name", "legal_name", "city", "street", "zip"])
        w.writeheader()
        w.writerows(rows)
    return dest


def upsert_importers(conn, rows: list[dict]) -> dict:
    """Insert FL TTB importers. Does not attach producers."""
    added = 0
    updated = 0
    for row in rows:
        existing = conn.execute(
            "SELECT importer_id, notes, address FROM importers WHERE LOWER(importer_name)=?",
            (normalize_name(row["name"]),),
        ).fetchone()
        address = ", ".join(p for p in (row["street"], row["city"], "FL", row["zip"]) if p)
        note = f"ttb:{row['permit']}"
        if existing:
            notes = existing["notes"] or ""
            if "ttb:" not in notes:
                notes = f"{notes}; {note}".strip("; ")
            conn.execute(
                """UPDATE importers SET
                    notes=?,
                    address=COALESCE(address, ?),
                    states_active=CASE
                        WHEN states_active IS NULL OR TRIM(states_active)='' THEN 'FL'
                        WHEN INSTR(states_active, 'FL')>0 THEN states_active
                        ELSE states_active || ',FL'
                    END
                   WHERE importer_id=?""",
                (notes or note, address, existing["importer_id"]),
            )
            updated += 1
        else:
            conn.execute(
                """INSERT INTO importers
                   (importer_id, importer_name, national_coverage, notes, address, states_active)
                   VALUES (?,?,0,?,?,?)""",
                (str(uuid.uuid4()), row["name"], note, address, "FL"),
            )
            added += 1
    conn.commit()
    return {"added": added, "updated": updated, "total": len(rows)}
