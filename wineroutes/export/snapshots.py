"""JSON/CSV snapshots. Always built from the database — never the other way around."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from wineroutes.paths import CSV_EXPORT, JSON_EXPORT, PROCESSED_DIR


def _rows(conn):
    return conn.execute(
        """
        SELECT
          p.producer_id, p.producer_name, p.producer_country, p.producer_region,
          COALESCE(ifl.importer_name, iny.importer_name) AS importer_name,
          dfl.distributor_name AS fl_distributor,
          dfl.confidence AS fl_confidence,
          dfl.last_verified AS fl_last_verified,
          dfl.needs_review AS fl_needs_review,
          dny.distributor_name AS ny_distributor,
          dny.confidence AS ny_confidence,
          dny.last_verified AS ny_last_verified,
          dny.needs_review AS ny_needs_review
        FROM producers p
        LEFT JOIN distributions dfl ON dfl.producer_id = p.producer_id AND dfl.state = 'FL'
        LEFT JOIN distributions dny ON dny.producer_id = p.producer_id AND dny.state = 'NY'
        LEFT JOIN importers ifl ON ifl.importer_id = dfl.importer_id
        LEFT JOIN importers iny ON iny.importer_id = dny.importer_id
        ORDER BY p.producer_name COLLATE NOCASE
        """
    ).fetchall()


def export_json(conn, dest: Path | None = None) -> Path:
    dest = dest or JSON_EXPORT
    dest.parent.mkdir(parents=True, exist_ok=True)
    output = []
    for r in _rows(conn):
        output.append(
            {
                "producer_id": r["producer_id"],
                "producer_name": r["producer_name"],
                "producer_country": r["producer_country"],
                "producer_region": r["producer_region"],
                "importer_name": r["importer_name"],
                "fl": {
                    "distributor": r["fl_distributor"],
                    "confidence": r["fl_confidence"],
                    "last_verified": r["fl_last_verified"],
                    "needs_review": bool(r["fl_needs_review"]),
                }
                if r["fl_distributor"] is not None or r["fl_confidence"] is not None
                else None,
                "ny": {
                    "distributor": r["ny_distributor"],
                    "confidence": r["ny_confidence"],
                    "last_verified": r["ny_last_verified"],
                    "needs_review": bool(r["ny_needs_review"]),
                }
                if r["ny_distributor"] is not None or r["ny_confidence"] is not None
                else None,
            }
        )
    dest.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"  Exported {len(output)} producers to {dest}")
    return dest


def export_csv(conn, dest: Path | None = None) -> Path:
    dest = dest or CSV_EXPORT
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = _rows(conn)
    with dest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Producer", "Country", "Region", "Importer",
                "FL Distributor", "FL Confidence", "NY Distributor", "NY Confidence",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["producer_name"], r["producer_country"], r["producer_region"],
                    r["importer_name"], r["fl_distributor"], r["fl_confidence"],
                    r["ny_distributor"], r["ny_confidence"],
                ]
            )
    print(f"  Exported {len(rows)} producers to {dest}")
    return dest


# silence unused import warning if PROCESSED_DIR is referenced by callers
_ = PROCESSED_DIR
