"""Layered coverage scorecard. Optimize FL high-confidence + actionable, not dual-state row count."""
from __future__ import annotations

from typing import Any

NAMED = "distributor_name IS NOT NULL AND TRIM(distributor_name) != ''"
HAS_IMP = "importer_id IS NOT NULL"
TRUSTED = "confidence IN ('high','medium') AND IFNULL(needs_review,0)=0"


def _count(conn, sql: str, params=()) -> int:
    return conn.execute(sql, params).fetchone()[0]


def compute_scorecard(conn) -> dict[str, Any]:
    total = _count(conn, "SELECT COUNT(*) FROM producers")
    importers = _count(conn, "SELECT COUNT(*) FROM importers")
    dist_rows = _count(conn, "SELECT COUNT(*) FROM distributions")

    fl_row = _count(conn, "SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='FL'")
    ny_row = _count(conn, "SELECT COUNT(DISTINCT producer_id) FROM distributions WHERE state='NY'")
    dual_state_rows = _count(conn, """
        SELECT COUNT(*) FROM (
            SELECT producer_id FROM distributions WHERE state='FL'
            INTERSECT
            SELECT producer_id FROM distributions WHERE state='NY'
        )
    """)

    fl_named = _count(conn, f"""
        SELECT COUNT(DISTINCT producer_id) FROM distributions
        WHERE state='FL' AND {NAMED}
    """)
    ny_named = _count(conn, f"""
        SELECT COUNT(DISTINCT producer_id) FROM distributions
        WHERE state='NY' AND {NAMED}
    """)

    fl_route = _count(conn, f"""
        SELECT COUNT(DISTINCT producer_id) FROM distributions
        WHERE state='FL' AND {NAMED} AND {HAS_IMP}
    """)
    fl_high_conf = _count(conn, f"""
        SELECT COUNT(DISTINCT producer_id) FROM distributions
        WHERE state='FL' AND {NAMED} AND {HAS_IMP} AND {TRUSTED}
    """)

    # Actionable FL: high-conf FL route + contact on that FL distributor or the importer
    fl_actionable = _count(conn, f"""
        SELECT COUNT(DISTINCT d.producer_id)
        FROM distributions d
        LEFT JOIN importers i ON i.importer_id = d.importer_id
        LEFT JOIN distributors z
          ON z.distributor_name = d.distributor_name AND z.state = d.state
        WHERE d.state='FL' AND {NAMED.replace('distributor_name', 'd.distributor_name')}
          AND d.importer_id IS NOT NULL
          AND d.confidence IN ('high','medium') AND IFNULL(d.needs_review,0)=0
          AND (
            (z.phone IS NOT NULL AND TRIM(z.phone) != '')
            OR (z.website IS NOT NULL AND TRIM(z.website) != '')
            OR (i.phone IS NOT NULL AND TRIM(i.phone) != '')
            OR (i.email IS NOT NULL AND TRIM(i.email) != '')
          )
    """)

    route_complete = _count(conn, f"""
        SELECT COUNT(*) FROM producers p
        WHERE EXISTS (
            SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id
              AND d.state='FL' AND {NAMED} AND {HAS_IMP}
        ) AND EXISTS (
            SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id
              AND d.state='NY' AND {NAMED} AND {HAS_IMP}
        )
    """)
    high_confidence_complete = _count(conn, f"""
        SELECT COUNT(*) FROM producers p
        WHERE EXISTS (
            SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id
              AND d.state='FL' AND {NAMED} AND {HAS_IMP} AND {TRUSTED}
        ) AND EXISTS (
            SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id
              AND d.state='NY' AND {NAMED} AND {HAS_IMP} AND {TRUSTED}
        )
    """)

    queues = {
        "needs_review": _count(conn, "SELECT COUNT(*) FROM distributions WHERE needs_review=1"),
        "null_distributor": _count(
            conn,
            "SELECT COUNT(*) FROM distributions WHERE distributor_name IS NULL OR TRIM(distributor_name)=''",
        ),
        "null_importer": _count(conn, "SELECT COUNT(*) FROM distributions WHERE importer_id IS NULL"),
        "no_distribution": _count(conn, """
            SELECT COUNT(*) FROM producers p
            WHERE NOT EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id)
        """),
        "missing_fl": _count(conn, """
            SELECT COUNT(*) FROM producers p
            WHERE EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id)
              AND NOT EXISTS (
                  SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id
                    AND d.state='FL' AND distributor_name IS NOT NULL AND TRIM(distributor_name)!=''
              )
        """),
        "unverified_with_claims": _count(conn, """
            SELECT COUNT(*) FROM producers p
            WHERE IFNULL(p.verified,0)=0
              AND EXISTS (SELECT 1 FROM distributions d WHERE d.producer_id=p.producer_id)
        """),
        "fl_major_review": _count(conn, """
            SELECT COUNT(*) FROM distributions
            WHERE state='FL' AND (
                distributor_name LIKE '%Glazer%'
                OR LOWER(distributor_name) LIKE '%breakthru%'
            )
        """),
        "fl_major_needs_review": _count(conn, """
            SELECT COUNT(*) FROM distributions
            WHERE state='FL' AND needs_review=1 AND (
                distributor_name LIKE '%Glazer%'
                OR LOWER(distributor_name) LIKE '%breakthru%'
            )
        """),
    }

    def pct(n: int) -> float:
        return round(100.0 * n / total, 2) if total else 0.0

    return {
        "total": total,
        "importers": importers,
        "distribution_rows": dist_rows,
        "fl_row": fl_row,
        "ny_row": ny_row,
        "fl_named": fl_named,
        "ny_named": ny_named,
        "fl_route": fl_route,
        "fl_high_conf": fl_high_conf,
        "fl_actionable": fl_actionable,
        "dual_state_rows": dual_state_rows,
        "route_complete": route_complete,
        "high_confidence_complete": high_confidence_complete,
        "pct": {
            "fl_named": pct(fl_named),
            "fl_route": pct(fl_route),
            "fl_high_conf": pct(fl_high_conf),
            "fl_actionable": pct(fl_actionable),
            "dual_state_rows": pct(dual_state_rows),
            "route_complete": pct(route_complete),
            "high_confidence_complete": pct(high_confidence_complete),
        },
        "queues": queues,
        # Compat alias for old agent loop
        "score": pct(dual_state_rows),
        "both_covered": dual_state_rows,
        "fl_covered": fl_row,
        "ny_covered": ny_row,
    }


def print_scorecard(conn) -> dict[str, Any]:
    s = compute_scorecard(conn)
    p = s["pct"]
    q = s["queues"]
    print("\n-- WineRoutes scorecard (FL-first) ---------------------")
    print(f"  Producers:                 {s['total']:,}")
    print(f"  Importers:                 {s['importers']:,}")
    print(f"  FL named distributor:      {s['fl_named']:,}  ({p['fl_named']}%)")
    print(f"  FL route (imp+named):      {s['fl_route']:,}  ({p['fl_route']}%)")
    print(f"  FL high-confidence:        {s['fl_high_conf']:,}  ({p['fl_high_conf']}%)")
    print(f"  FL actionable (contact):   {s['fl_actionable']:,}  ({p['fl_actionable']}%)")
    print(f"  Dual-state rows (legacy):  {s['dual_state_rows']:,}  ({p['dual_state_rows']}%)")
    print(f"  Both-state complete:       {s['route_complete']:,}  ({p['route_complete']}%)")
    print(f"  Both-state high-conf:      {s['high_confidence_complete']:,}  ({p['high_confidence_complete']}%)")
    print("  -- queues --")
    print(f"  needs_review:              {q['needs_review']:,}")
    print(f"  null_distributor:          {q['null_distributor']:,}")
    print(f"  null_importer:             {q['null_importer']:,}")
    print(f"  missing_fl:                {q['missing_fl']:,}")
    print(f"  no_distribution:           {q['no_distribution']:,}")
    print(f"  unverified_with_claims:    {q['unverified_with_claims']:,}")
    print(f"  FL SG/Breakthru rows:      {q['fl_major_review']:,}  (needs_review {q['fl_major_needs_review']:,})")
    print("--------------------------------------------------------\n")
    print(f"coverage_score: {s['score']}%")  # legacy line; agent scripts still parse it
    print(f"fl_high_conf: {p['fl_high_conf']}%")
    print(f"fl_actionable: {p['fl_actionable']}%")
    return s
