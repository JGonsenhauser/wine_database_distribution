"""CLI: python -m wineroutes <command>"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="wineroutes", description="WineRoutes data platform")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("scorecard", help="Print layered FL-first coverage metrics")
    sub.add_parser("export", help="Rebuild JSON + CSV from the database")
    sub.add_parser("consistency", help="Compare producers.json to the database")
    p_backup = sub.add_parser("backup", help="Copy the live DB into data/db/backups/")
    p_backup.add_argument("--label", default="manual")
    sub.add_parser("ingest-fl-registry", help="Load FL gov wholesale names into distributors")
    p_audit = sub.add_parser("audit-fl-majors", help="Summarize or flag inferred FL SG/Breakthru rows")
    p_audit.add_argument("--apply", action="store_true", help="Set needs_review=1 on inferred rows")
    p_clean = sub.add_parser("cleanup", help="Junk orphan sweep + clear low-evidence FL SG/Breakthru")
    p_clean.add_argument("--apply", action="store_true", help="Write changes (default is dry-run summary)")
    sub.add_parser("seed-aliases", help="Seed importer/distributor alias table")
    p_imp = sub.add_parser("ingest-fl-importers", help="Load TTB Florida importer permits")
    p_imp.add_argument("--discover", type=int, default=0, help="Look up websites for N importers")
    p_imp.add_argument("--scrape", type=int, default=0, help="Scrape N importer sites for producers")
    p_nat = sub.add_parser(
        "national-first",
        help="Seed top 150 US wine importers and cross-ref Florida brand registrants",
    )
    p_nat.add_argument("--seed", action="store_true")
    p_nat.add_argument("--crossref", action="store_true")
    p_nat.add_argument("--books", action="store_true", help="Re-scrape producer books")
    p_nat.add_argument("--wheretobuy", action="store_true", help="Scrape FL where-to-buy pages")
    p_nat.add_argument("--limit", type=int, default=None)
    p_id = sub.add_parser(
        "clean-producers",
        help="Normalize estate names, drop non-producers, confirm country/region",
    )
    p_id.add_argument("--apply", action="store_true")
    p_id.add_argument("--seed", action="store_true", help="Add missing canonical estates")
    p_geo = sub.add_parser(
        "search-geo",
        help="Search each null-country producer; write country only if a winery heading names one",
    )
    p_geo.add_argument("--apply", action="store_true")
    p_geo.add_argument("--delete-not-wine", action="store_true")
    p_geo.add_argument("--limit", type=int, default=None)

    args = parser.parse_args(argv)

    from wineroutes.db import get_db

    conn = get_db()
    try:
        if args.cmd == "scorecard":
            from wineroutes.ops.scorecard import print_scorecard

            print_scorecard(conn)
            return 0
        if args.cmd == "export":
            from wineroutes.export.snapshots import export_csv, export_json

            export_json(conn)
            export_csv(conn)
            return 0
        if args.cmd == "consistency":
            from wineroutes.ops.consistency import print_consistency

            return print_consistency(conn)
        if args.cmd == "backup":
            from wineroutes.store.backup import backup_db

            dest = backup_db(args.label)
            print(f"backup: {dest}")
            return 0
        if args.cmd == "ingest-fl-registry":
            from wineroutes.ops.fl_registry import ingest_fl_gov_lists

            result = ingest_fl_gov_lists(conn)
            print(f"FL registry ingest: added={result['added']} skipped={result['skipped']}")
            return 0
        if args.cmd == "audit-fl-majors":
            from wineroutes.ops.fl_major_audit import flag_inferred, summarize

            summary = summarize(conn)
            print("FL SG/Breakthru rows:", summary["fl_major_rows"])
            print("already needs_review:", summary["already_needs_review"])
            print("inferred unflagged:", summary["inferred_unflagged"])
            for name, n in summary["by_source"][:12]:
                print(f"  {name}: {n}")
            if args.apply:
                from wineroutes.store.backup import backup_db

                dest = backup_db("pre_fl_major_audit")
                print(f"backup: {dest}")
                changed = flag_inferred(conn)
                print(f"flagged: {changed}")
            return 0
        if args.cmd == "seed-aliases":
            from wineroutes.ops.aliases import seed_aliases

            n = seed_aliases(conn)
            print(f"aliases seeded: +{n}")
            return 0
        if args.cmd == "cleanup":
            from wineroutes.ops.cleanup import (
                clear_low_evidence_fl_majors,
                mark_wheretobuy_source,
                sweep_junk_orphans,
                sweep_national_book_junk,
            )
            from wineroutes.ops.scorecard import print_scorecard

            if not args.apply:
                print("dry-run: pass --apply to write. Current scorecard:")
                print_scorecard(conn)
                return 0
            from wineroutes.store.backup import backup_db

            dest = backup_db("pre_cleanup")
            print(f"backup: {dest}")
            junk = sweep_junk_orphans(conn)
            print(f"junk orphans deleted: {len(junk['deleted'])} kept_real={junk['kept_real_orphans']}")
            for name in junk["deleted"]:
                print(f"  - {name!r}")
            book = sweep_national_book_junk(conn)
            print(f"national_book junk deleted: {len(book['deleted'])} kept={book['kept']}")
            for name in book["deleted"][:40]:
                print(f"  - {name!r}")
            if len(book["deleted"]) > 40:
                print(f"  ... +{len(book['deleted'])-40} more")
            marked = mark_wheretobuy_source(conn)
            print(f"fl_wheretobuy source tagged: {marked}")
            majors = clear_low_evidence_fl_majors(conn)
            print(f"FL majors cleared: {majors}")
            print_scorecard(conn)
            return 0
        if args.cmd == "ingest-fl-importers":
            from wineroutes.export.snapshots import export_json
            from wineroutes.ops.fl_importers import (
                download_ttb_list,
                load_fl_importers,
                upsert_importers,
                write_fl_csv,
            )
            from wineroutes.store.backup import backup_db

            print(backup_db("pre_ttb_fl_importers"))
            download_ttb_list()
            rows = load_fl_importers(wine_only=True)
            dest = write_fl_csv(rows)
            stats = upsert_importers(conn, rows)
            print(f"TTB FL wine importers: {len(rows)} written to {dest}")
            print(f"DB upsert: {stats}")
            if args.discover or args.scrape:
                from ingest.scrape_fl_importers import fill_websites, scrape_known_sites

                if args.discover:
                    print(fill_websites(conn, limit=args.discover))
                if args.scrape:
                    print(scrape_known_sites(conn, limit=args.scrape))
                    export_json(conn)
            return 0
        if args.cmd == "national-first":
            from wineroutes.ops.national_first import (
                crossref_florida_registrants,
                florida_market_report,
                seed_top_importers,
                write_top150_csv,
            )

            dest = write_top150_csv()
            print(f"top150 csv: {dest}")
            if args.seed:
                print("seed:", seed_top_importers(conn))
            if args.crossref:
                print("fl crossref:", crossref_florida_registrants(conn))
                print("top FL-confirmed national books:")
                for name, n, notes in florida_market_report(conn, 25):
                    print(f"  {n:4d}  {name}")
            if args.books or args.wheretobuy:
                from ingest.national_scrape import run
                from wineroutes.export.snapshots import export_json
                from wineroutes.ops.scorecard import print_scorecard
                from wineroutes.store.backup import backup_db

                print(backup_db("pre_national_scrape"))
                stats = run(conn, books=args.books, wheretobuy=args.wheretobuy, limit=args.limit)
                print("STATS", stats)
                export_json(conn)
                print_scorecard(conn)
            return 0
        if args.cmd == "clean-producers":
            from wineroutes.ops.producer_identity import apply_identity, canonicalize_estate_name
            from wineroutes.ops.scorecard import print_scorecard

            if not args.apply and not args.seed:
                from collections import Counter

                c = Counter()
                for (name,) in conn.execute("SELECT producer_name FROM producers"):
                    c[canonicalize_estate_name(name).action] += 1
                print("dry-run:", dict(c), "— pass --apply to write, --seed to add canonical estates")
                return 0
            from wineroutes.store.backup import backup_db
            from wineroutes.export.snapshots import export_csv, export_json

            print(backup_db("pre_clean_producers"))
            if args.apply:
                stats = apply_identity(conn)
                print(
                    f"deleted={stats['deleted']} renamed={stats['renamed']} "
                    f"merged={stats['merged']} geo={stats['geo']} kept={stats['kept']}"
                )
                for name, reason in stats["deleted_names"][:30]:
                    print(f"  - {name!r} [{reason}]")
            if args.seed:
                from wineroutes.ops.famous_estates import seed_famous_estates

                seeded = seed_famous_estates(conn)
                print(f"canonical estates added: {seeded['added']} already={seeded['existing']}")
            export_json(conn)
            export_csv(conn)
            print_scorecard(conn)
            return 0
        if args.cmd == "search-geo":
            from wineroutes.export.snapshots import export_csv, export_json
            from wineroutes.ops.scorecard import print_scorecard
            from wineroutes.ops.search_geo import apply_lookups, lookup_producer, pending_null_country
            from wineroutes.store.backup import backup_db

            rows = pending_null_country(conn, limit=args.limit)
            print(f"null-country producers to search: {len(rows)}", flush=True)
            lookups = []
            for i, row in enumerate(rows, 1):
                hit = lookup_producer(row["producer_name"])
                lookups.append((row["producer_id"], hit))
                print(
                    f"  {i}/{len(rows)} {row['producer_name']!r} -> "
                    f"{hit.verdict} {hit.country or '-'} {hit.region or '-'} [{hit.source}]",
                    flush=True,
                )
            if not args.apply:
                wine = sum(1 for _, h in lookups if h.verdict == "wine" and h.country)
                print(f"dry-run wine+country={wine} — pass --apply to write")
                return 0
            print(backup_db("pre_search_geo"))
            stats = apply_lookups(conn, lookups, delete_not_wine=args.delete_not_wine)
            print("STATS", {k: v for k, v in stats.items() if k != "deleted"})
            for name in stats["deleted"][:30]:
                print(f"  deleted {name!r}")
            export_json(conn)
            export_csv(conn)
            print_scorecard(conn)
            return 0
    finally:
        conn.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
