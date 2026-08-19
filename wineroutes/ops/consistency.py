"""JSON export must match the database. JSON is a build artifact, not a source of truth."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from wineroutes.paths import JSON_EXPORT


def check_json_vs_db(conn, json_path: Path | None = None) -> dict:
    path = json_path or JSON_EXPORT
    db_ids = {r[0] for r in conn.execute("SELECT producer_id FROM producers")}
    db_count = len(db_ids)

    if not path.exists():
        return {
            "ok": False,
            "db_count": db_count,
            "json_count": 0,
            "missing_in_json": db_count,
            "extra_in_json": 0,
            "error": f"JSON export not found: {path}",
        }

    data = json.loads(path.read_text(encoding="utf-8"))
    json_ids = {row.get("producer_id") for row in data if row.get("producer_id")}
    missing = db_ids - json_ids
    extra = json_ids - db_ids
    ok = not missing and not extra and len(data) == db_count
    return {
        "ok": ok,
        "db_count": db_count,
        "json_count": len(data),
        "missing_in_json": len(missing),
        "extra_in_json": len(extra),
    }


def print_consistency(conn, json_path: Path | None = None) -> int:
    r = check_json_vs_db(conn, json_path)
    status = "OK" if r["ok"] else "DRIFT"
    print(f"consistency: {status}")
    print(f"  db={r['db_count']} json={r['json_count']} "
          f"missing_in_json={r['missing_in_json']} extra_in_json={r['extra_in_json']}")
    if r.get("error"):
        print(f"  {r['error']}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    from wineroutes.db import get_db

    conn = get_db()
    code = print_consistency(conn)
    conn.close()
    sys.exit(code)
