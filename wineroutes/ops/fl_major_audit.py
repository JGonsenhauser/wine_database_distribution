"""Flag low-evidence Florida Southern Glazer's / Breakthru assignments for review.

Does not delete rows and does not invent replacements. Dedicated importer
scrapes (skurnik, kysela, …) are left alone; inferred/gap-fix/winelist
sources are marked needs_review=1.
"""
from __future__ import annotations

INFERRED_SOURCES = (
    "fl_gap_fix",
    "known-import-relationship",
    "gap_fix",
    "target-enrichment",
    "specific_gap_fill",
    "winelist_bern's_steak_house",
    "winelist_cote_nyc",
    "winelist_crush_wine_&_spirits",
    "winelist_chambers_street_wines",
)

MAJOR_CLAUSE = """
    state = 'FL'
    AND (
        distributor_name LIKE '%Glazer%'
        OR LOWER(distributor_name) LIKE '%breakthru%'
    )
"""


def summarize(conn) -> dict:
    total = conn.execute(
        f"SELECT COUNT(*) FROM distributions WHERE {MAJOR_CLAUSE}"
    ).fetchone()[0]
    already = conn.execute(
        f"SELECT COUNT(*) FROM distributions WHERE {MAJOR_CLAUSE} AND needs_review=1"
    ).fetchone()[0]
    inferred = conn.execute(
        f"""SELECT COUNT(*) FROM distributions
            WHERE {MAJOR_CLAUSE}
              AND source_name IN ({",".join("?" * len(INFERRED_SOURCES))})
              AND IFNULL(needs_review,0)=0""",
        INFERRED_SOURCES,
    ).fetchone()[0]
    by_source = conn.execute(
        f"""SELECT source_name, COUNT(*) n
            FROM distributions WHERE {MAJOR_CLAUSE}
            GROUP BY source_name ORDER BY n DESC LIMIT 20"""
    ).fetchall()
    return {
        "fl_major_rows": total,
        "already_needs_review": already,
        "inferred_unflagged": inferred,
        "by_source": [(r[0], r[1]) for r in by_source],
    }


def flag_inferred(conn) -> int:
    """Mark inferred FL SG/Breakthru rows needs_review=1. Returns rows changed."""
    cur = conn.execute(
        f"""UPDATE distributions
            SET needs_review = 1,
                notes = CASE
                    WHEN notes IS NULL OR TRIM(notes)='' THEN 'fl_major_inferred'
                    WHEN notes LIKE '%fl_major_inferred%' THEN notes
                    ELSE notes || '; fl_major_inferred'
                END,
                updated_at = datetime('now')
            WHERE {MAJOR_CLAUSE}
              AND source_name IN ({",".join("?" * len(INFERRED_SOURCES))})
              AND IFNULL(needs_review,0)=0""",
        INFERRED_SOURCES,
    )
    conn.commit()
    return cur.rowcount
