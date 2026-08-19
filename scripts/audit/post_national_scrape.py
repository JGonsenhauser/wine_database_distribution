"""Audit national_book ingest and FL where-to-buy fills. Read-only."""
from __future__ import annotations

from wineroutes.db import get_db
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

NAV_RE = (
    r"(apply \w+ filter|skip to |terms of |privacy policy|do not sell|"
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
    r"visit us$|check it out|wine on tap|"
    r"imported by |rescued red grape|latest news|"
    r"media & trade|who we are|customer resources|"
    r"other products|ready to drink|pa . alcohol|"
    r"contract bottling|creative services|current job|"
    r"national brands|maine/new hampshire|"
    r"careers overview|company overview|customers overview|"
    r"rndc completes|rndc important|terms & conditions|"
    r"terms of sale|terms of service|beer services|"
    r"bitters, garnishes|industry perspective|"
    r"among the giants|welcome to|click to|"
    r"c o n t a c t|h o m e|p r o d u c e r s|e v e n t s)"
)


def main() -> None:
    conn = get_db()
    print("=== national houses ===")
    houses = conn.execute(
        """SELECT COUNT(*) n,
                  SUM(CASE WHEN importer_website IS NOT NULL AND TRIM(importer_website)!='' THEN 1 ELSE 0 END) with_site,
                  SUM(CASE WHEN notes LIKE '%fl_registrant:%' THEN 1 ELSE 0 END) fl_ok
           FROM importers WHERE notes LIKE '%national_rank:%'"""
    ).fetchone()
    print(dict(houses))

    print("\n=== national_book rows ===")
    nb = conn.execute(
        """SELECT COUNT(*) n,
                  SUM(CASE WHEN created_at >= '2026-08-17' THEN 1 ELSE 0 END) today
           FROM distributions WHERE source_name='national_book'"""
    ).fetchone()
    print(dict(nb))

    print("\n=== fl_wheretobuy notes ===")
    for row in conn.execute(
        """SELECT i.importer_name, d.distributor_name, COUNT(*) n
           FROM distributions d
           JOIN importers i ON i.importer_id = d.importer_id
           WHERE d.state='FL' AND d.notes LIKE '%fl_wheretobuy:%'
           GROUP BY 1, 2 ORDER BY n DESC"""
    ):
        print(f"  {row['n']:4d}  {row['importer_name']} -> {row['distributor_name']}")

    print("\n=== FL named dist by source (top) ===")
    for row in conn.execute(
        """SELECT source_name, COUNT(*) n
           FROM distributions
           WHERE state='FL' AND distributor_name IS NOT NULL AND TRIM(distributor_name)!=''
           GROUP BY 1 ORDER BY n DESC LIMIT 15"""
    ):
        print(f"  {row['n']:4d}  {row['source_name']}")

    print("\n=== 4011 / registrant used as distributor? ===")
    sneak = conn.execute(
        """SELECT COUNT(*) n FROM distributions
           WHERE state='FL' AND (
             notes LIKE '%fl_registrant:%'
             OR source_name LIKE '%registrant%'
             OR source_name LIKE '%4011%'
           ) AND distributor_name IS NOT NULL AND TRIM(distributor_name)!=''"""
    ).fetchone()["n"]
    print(f"  named FL rows from registrant source: {sneak}")

    print("\n=== national_book name samples that look like junk ===")
    import re

    rows = conn.execute(
        """SELECT p.producer_id, p.producer_name, d.source_name, d.notes
           FROM distributions d
           JOIN producers p ON p.producer_id = d.producer_id
           WHERE d.source_name='national_book'"""
    ).fetchall()
    junk = []
    for r in rows:
        name = r["producer_name"]
        cleaned = clean_producer_name(name)
        bad = False
        if not validate_producer_name(cleaned, allow_single_word=False):
            bad = True
        if re.search(NAV_RE, name, re.I):
            bad = True
        if re.search(r"\(\d+\)\s*Apply", name, re.I):
            bad = True
        if name.isupper() and len(name.split()) <= 4:
            bad = True
        if bad:
            junk.append(name)
    print(f"  flagged: {len(junk)} / {len(rows)}")
    for n in sorted(set(junk))[:60]:
        print(f"    - {n}")
    if len(set(junk)) > 60:
        print(f"    ... +{len(set(junk))-60} more")

    print("\n=== largest FL-confirmed books with null FL dist ===")
    for row in conn.execute(
        """SELECT i.importer_name, COUNT(*) n
           FROM distributions d
           JOIN importers i ON i.importer_id = d.importer_id
           WHERE d.state='FL'
             AND (d.distributor_name IS NULL OR TRIM(d.distributor_name)='')
             AND i.notes LIKE '%national_rank:%'
             AND i.notes LIKE '%fl_registrant:%'
           GROUP BY 1 ORDER BY n DESC LIMIT 20"""
    ):
        print(f"  {row['n']:4d}  {row['importer_name']}")

    conn.close()


if __name__ == "__main__":
    main()
