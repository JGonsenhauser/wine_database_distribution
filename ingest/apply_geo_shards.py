"""Merge shard JSON from lookup agents and write verified geo."""
from __future__ import annotations

import json
from pathlib import Path

from wineroutes.db import get_db
from wineroutes.export.snapshots import export_csv, export_json
from wineroutes.ops.regions import lookup_region
from wineroutes.store.backup import backup_db

SHARD_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "geo_shards"

VALID_COUNTRY = {
    "France", "Italy", "Spain", "Germany", "Portugal", "Austria", "Greece",
    "Argentina", "Chile", "Australia", "New Zealand", "South Africa", "USA",
    "Hungary", "Slovenia", "Croatia", "Georgia", "Lebanon", "Israel",
    "Switzerland", "Mexico", "Canada", "Uruguay", "United Kingdom", "Japan",
    "Romania", "Bulgaria", "Brazil", "Morocco",
}


def load_hits() -> list[dict]:
    hits = []
    for path in sorted(SHARD_DIR.glob("shard_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        hits.extend(data)
    return hits


def apply(conn, hits: list[dict], *, delete_not_wine: bool) -> dict:
    stats = {"wine_geo": 0, "not_wine": 0, "unknown": 0, "deleted": []}
    for hit in hits:
        pid = hit.get("id")
        verdict = (hit.get("verdict") or "unknown").lower()
        country = hit.get("country")
        region = hit.get("region")
        if country == "United States":
            country = "USA"
        if verdict == "wine" and country in VALID_COUNTRY:
            if region:
                mapped = lookup_region(region)
                if mapped and mapped[0] != country:
                    region = None
            conn.execute(
                """UPDATE producers SET
                     producer_country=?,
                     producer_region=COALESCE(?, producer_region),
                     verification_note='search_geo:web_search',
                     updated_at=datetime('now')
                   WHERE producer_id=?
                     AND (producer_country IS NULL OR TRIM(producer_country)='')""",
                (country, region, pid),
            )
            stats["wine_geo"] += 1
        elif verdict == "not_wine":
            stats["not_wine"] += 1
            if delete_not_wine:
                row = conn.execute(
                    "SELECT producer_name FROM producers WHERE producer_id=?", (pid,)
                ).fetchone()
                conn.execute("DELETE FROM distributions WHERE producer_id=?", (pid,))
                conn.execute("DELETE FROM producers WHERE producer_id=?", (pid,))
                if row:
                    stats["deleted"].append(row["producer_name"])
        else:
            stats["unknown"] += 1
    conn.commit()
    return stats


if __name__ == "__main__":
    import argparse

    from wineroutes.ops.scorecard import print_scorecard

    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    p.add_argument("--delete-not-wine", action="store_true")
    args = p.parse_args()
    hits = load_hits()
    print(f"loaded {len(hits)} shard rows from {len(list(SHARD_DIR.glob('shard_*.json')))} files")
    wine = sum(1 for h in hits if h.get("verdict") == "wine" and h.get("country"))
    print(f"wine+country={wine} not_wine={sum(1 for h in hits if h.get('verdict')=='not_wine')}")
    if not args.apply:
        raise SystemExit("dry-run — pass --apply")
    print(backup_db("pre_search_geo_shards"))
    conn = get_db()
    stats = apply(conn, hits, delete_not_wine=args.delete_not_wine)
    print("STATS", {k: v for k, v in stats.items() if k != "deleted"})
    export_json(conn)
    export_csv(conn)
    print_scorecard(conn)
    conn.close()
