"""Quality cleanup: junk orphans + low-evidence Florida major-distributor defaults."""
from __future__ import annotations

import re

from wineroutes.validate.producer import clean_producer_name, validate_producer_name

# Keep a named FL major only when the source is a real state book / upload
# or an importer's own Florida where-to-buy page.
FL_MAJOR_KEEP_SOURCES = {
    "sglazers_fl",
    "sglazers_fl_portfolio",
    "portfolio_upload",
    "breakthru_fl",
    "fl_wheretobuy",
}

# Importer books, gap fills, winelists — these invented SG/Breakthru.
FL_MAJOR_CLEAR_PREFIXES = (
    "fl_gap_fix",
    "gap_fix",
    "known-import",
    "target-enrichment",
    "specific_gap_fill",
    "winelist_",
    "skurnik",
    "kysela",
    "polaner",
    "kermit",
    "t_edward",
    "louis_dressner",
    "vineyard_brands",
    "north_berkeley",
    "weygandt",
    "gallo",
    "vias",
    "brazos",
    "elite_wines",
    "wine_traditions",
    "palm_bay",
    "kobrand",
    "frederick_wildman",
    "quintessential",
    "wilson_daniels",
    "winesellers",
    "de_maison",
    "eric_solomon",
    "broadbent",
    "farm_wine",
    "danch",
    "freixenet",
    "domaine_select",
    "jorge_ordonez",
    "cape_classics",
    "diamond_wine",
    "folio",
    "terlato",
    "vine_connections",
    "demeine",
    "deutsch",
    "decanter",
    "baron_francois",
    "vinattieri",
    "prestige_wine",
    "grape_collective",
    "ws_top100",
    "selection_massale",
    "maze_row",
    "pdf_upload",
)

MAJOR_NAME = """(
    distributor_name LIKE '%Glazer%'
    OR LOWER(distributor_name) LIKE '%breakthru%'
)"""


def sweep_junk_orphans(conn) -> dict:
    """Delete no-route producers that fail the name gate. Real estates stay."""
    rows = conn.execute(
        """SELECT producer_id, producer_name FROM producers p
           WHERE NOT EXISTS (
               SELECT 1 FROM distributions d WHERE d.producer_id = p.producer_id
           )"""
    ).fetchall()
    deleted = []
    kept = 0
    for row in rows:
        cleaned = clean_producer_name(row["producer_name"])
        if validate_producer_name(cleaned, allow_single_word=True):
            kept += 1
            continue
        conn.execute("DELETE FROM producers WHERE producer_id=?", (row["producer_id"],))
        deleted.append(row["producer_name"])
    conn.commit()
    return {"deleted": deleted, "kept_real_orphans": kept}


def _should_clear(source_name: str | None) -> bool:
    src = (source_name or "").lower()
    if src in FL_MAJOR_KEEP_SOURCES:
        return False
    return any(src.startswith(p) or p in src for p in FL_MAJOR_CLEAR_PREFIXES) or True


def clear_low_evidence_fl_majors(conn) -> dict:
    """Null FL Southern Glazer's / Breakthru when the source is not a state book.

    Zero current FL SG rows come from southernglazers.com. Importer defaults
    and gap-fills are cleared; importer_id is kept. Row is not deleted.
    """
    rows = conn.execute(
        f"""SELECT dist_id, source_name, source_url, notes
            FROM distributions
            WHERE state='FL' AND {MAJOR_NAME}"""
    ).fetchall()
    cleared = 0
    kept = 0
    for row in rows:
        src = row["source_name"] or ""
        url = (row["source_url"] or "").lower()
        notes = row["notes"] or ""
        if (
            src in FL_MAJOR_KEEP_SOURCES
            or "southernglazers.com" in url
            or "breakthrubev.com" in url
            or "fl_wheretobuy:" in notes
        ):
            kept += 1
            continue
        if not _should_clear(src):
            kept += 1
            continue
        conn.execute(
            """UPDATE distributions
               SET distributor_name = NULL,
                   confidence = 'medium',
                   needs_review = 1,
                   notes = CASE
                       WHEN notes IS NULL OR TRIM(notes)='' THEN 'cleared_importer_default_fl_major'
                       WHEN notes LIKE '%cleared_importer_default_fl_major%' THEN notes
                       ELSE notes || '; cleared_importer_default_fl_major'
                   END,
                   updated_at = datetime('now')
               WHERE dist_id=?""",
            (row["dist_id"],),
        )
        cleared += 1
    conn.commit()
    return {"cleared": cleared, "kept": kept, "examined": len(rows)}


# Nav chrome and faceted-filter labels that leaked through generic HTML extractors.
NATIONAL_BOOK_JUNK_RE = re.compile(
    r"(apply .+\s+filter|skip to |terms of |privacy policy|do not sell|"
    r"job opening|employee |hosting provider|scroll to top|back to top|"
    r"points wine|90\+ ratings|credit application|media kits|"
    r"supply chains act|career|our company|our people|our story|"
    r"knowledge center|pay bills|autopay|what we stand for|"
    r"go to homepage|go to main|customer login|existing customers|"
    r"new customer|policies & announcements|select another country|"
    r"all distributors|all wineries|all brands|all posts|"
    r"cocktail recipes|annual report|annual general|"
    r"analysts and consensus|brand homes|brand portfolio|"
    r"fleet advertising|insights hub|liquid insights|"
    r"accelerate program|elevate program|account services|"
    r"search opportunities|spirit of responsibility|"
    r"functional beverages|employment opportunities|"
    r"contact your hosting|california wholesale|"
    r"distribution partners|producers list|"
    r"brand asset|by-the-glass|read our story|"
    r"site map|home page|social media|store locator|"
    r"imported by |rescued red grape|latest news|"
    r"media & trade|who we are|customer resources|"
    r"other products|ready to drink|"
    r"contract bottling|creative services|current job|"
    r"national brands|maine/new hampshire|"
    r"careers overview|company overview|customers overview|"
    r"rndc completes|rndc important|terms & conditions|"
    r"terms of sale|terms of service|beer services|"
    r"bitters, garnishes|industry perspective|"
    r"among the giants|check it out|wine on tap|"
    r"c o n t a c t|h o m e|p r o d u c e r s|e v e n t s)",
    re.IGNORECASE,
)


def is_national_book_junk(name: str) -> bool:
    if not name or not name.strip():
        return True
    cleaned = clean_producer_name(name)
    if not validate_producer_name(cleaned, allow_single_word=False):
        return True
    if re.search(r"\(\d+\)\s*Apply", name, re.I):
        return True
    if NATIONAL_BOOK_JUNK_RE.search(name):
        return True
    return False


def sweep_national_book_junk(conn) -> dict:
    """Delete national_book producers whose names are nav chrome or filter UI."""
    rows = conn.execute(
        """SELECT DISTINCT p.producer_id, p.producer_name
           FROM producers p
           JOIN distributions d ON d.producer_id = p.producer_id
           WHERE d.source_name = 'national_book'"""
    ).fetchall()
    deleted = []
    kept = 0
    for row in rows:
        if not is_national_book_junk(row["producer_name"]):
            kept += 1
            continue
        conn.execute("DELETE FROM distributions WHERE producer_id=?", (row["producer_id"],))
        conn.execute("DELETE FROM producers WHERE producer_id=?", (row["producer_id"],))
        deleted.append(row["producer_name"])
    conn.commit()
    return {"deleted": deleted, "kept": kept}


def mark_wheretobuy_source(conn) -> int:
    """Point existing FL where-to-buy fills at source_name=fl_wheretobuy."""
    cur = conn.execute(
        """UPDATE distributions
           SET source_name = 'fl_wheretobuy'
           WHERE notes LIKE '%fl_wheretobuy:%'
             AND (source_name IS NULL OR source_name != 'fl_wheretobuy')"""
    )
    conn.commit()
    return cur.rowcount
