"""Merge same-place wine-region aliases. Transfer producers to the surviving name.

Does not flatten subregions (Chablis stays Chablis, Pomerol stays Pomerol,
Oregon stays Oregon). Only spelling / Valley / accent twins.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from wineroutes.normalize.names import normalize_name
from wineroutes.ops.producer_identity import _merge_distributions
from wineroutes.paths import BACKUP_DIR, DB_PATH

# (source_region, source_country or None) -> (dest_region, dest_country or None)
# None country means "any / keep existing country".
# dest_country is only written when set (country correction).
ALIASES: list[tuple[str, str | None, str, str | None]] = [
    # Valley / short-name twins
    ("Loire", "France", "Loire Valley", None),
    ("Rhône", "France", "Rhône Valley", None),
    ("Rhone", "France", "Rhône Valley", None),
    ("Napa", "USA", "Napa Valley", None),
    ("Barossa", "Australia", "Barossa Valley", None),
    ("Bekaa", "Lebanon", "Bekaa Valley", None),
    ("Colchagua Valley", "Chile", "Colchagua", None),
    ("Casablanca Valley", "Chile", "Casablanca", None),
    ("Maipo Valley", "Chile", "Maipo", None),
    ("Itata Valley", "Chile", "Itata", None),
    ("Maule", "Chile", "Maule Valley", None),
    ("Valle de Maule", "Chile", "Maule Valley", None),
    ("Maule Valley", "France", "Maule Valley", "Chile"),
    ("San Antonio", "Chile", "San Antonio Valley", None),
    ("Bío-Bío", "Chile", "Bío-Bío Valley", None),
    ("Elgin Valley", "South Africa", "Elgin", None),
    ("Mosel Valley", "Germany", "Mosel", None),
    ("Vipava Valley", "Slovenia", "Vipava", None),
    ("Vipavska Dolina", "Slovenia", "Vipava", None),
    ("Waiheke", "New Zealand", "Waiheke Island", None),
    # Political / official name twins
    ("Friuli-Venezia Giulia", "Italy", "Friuli", None),
    ("Friuli Venezia Giulia", "Italy", "Friuli", None),
    ("Fruili", "Italy", "Friuli", None),
    ("Le Marche", "Italy", "Marche", None),
    ("Emilia Romagna", "Italy", "Emilia-Romagna", None),
    ("Valle d'Aosta", "Italy", "Aosta Valley", None),
    ("Valle D'Aosta", "Italy", "Aosta Valley", None),
    ("Southwest", "France", "Southwest France", None),
    ("Andalusia", "Spain", "Andalucía", None),
    ("Andalucia", "Spain", "Andalucía", None),
    ("Aragon", "Spain", "Aragón", None),
    ("Catalunya", "Spain", "Catalonia", None),
    ("Castile and León", "Spain", "Castilla y León", None),
    ("Castile and Leon", "Spain", "Castilla y León", None),
    ("La Rioja", "Spain", "Rioja", None),
    ("Wurttemberg", "Germany", "Württemberg", None),
    ("Steiermark", "Austria", "Styria", None),
    ("Lisbon", "Portugal", "Lisboa", None),
    ("Lisbon", "Italy", "Lisboa", "Portugal"),
    ("Estremadura", "Portugal", "Lisboa", None),
    ("West Australia", "Australia", "Western Australia", None),
    ("Mendocino County", "USA", "Mendocino", None),
    # Accent / transliteration twins
    ("Goriska Brda", "Slovenia", "Goriška Brda", None),
    ("Brda", "Slovenia", "Goriška Brda", None),
    ("Karst", "Slovenia", "Kras", None),
    ("Kefalonia", "Greece", "Cephalonia", None),
    # Same place, parenthetical / prefixed label
    ("Alella (Catalonia)", "Spain", "Alella", None),
    ("Catalonia (Terra Alta)", "Spain", "Terra Alta", None),
    ("California (Carneros)", "USA", "Carneros", None),
    ("Nemea Peloponnese", "Greece", "Nemea", None),
    ("Patagonia (Neuquén)", "Argentina", "Neuquén", None),
    ("Patagonia (Rio Negro)", "Argentina", "Rio Negro", None),
    ("Bordeaux - Saint-Émilion", "France", "Saint-Émilion", None),
    ("Bordeaux - Haut-Médoc", "France", "Haut-Médoc", None),
    ("Bordeaux - Margaux", "France", "Margaux", None),
    ("Bordeaux - Saint-Estèphe", "France", "Saint-Estèphe", None),
    ("Bordeaux - Saint-Julien", "France", "Saint-Julien", None),
    ("Bordeaux - Pomerol", "France", "Pomerol", None),
    ("Bordeaux - Graves", "France", "Graves", None),
    ("Bordeaux - Médoc", "France", "Médoc", None),
    ("Bordeaux - Blaye Côtes de Bordeaux", "France", "Blaye", None),
    # Country label twins for the same English county
    ("Hampshire", "England", "Hampshire", "United Kingdom"),
    ("Sussex", "England", "Sussex", "United Kingdom"),
    ("East Sussex", "United Kingdom", "Sussex", "United Kingdom"),
]


def connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def find_dest_twin(con: sqlite3.Connection, name: str, dest_region: str) -> str | None:
    """Another producer with the same normalized name already on the dest region."""
    target = normalize_name(name)
    rows = con.execute(
        "SELECT producer_id, producer_name FROM producers WHERE producer_region = ?",
        (dest_region,),
    ).fetchall()
    for row in rows:
        if normalize_name(row["producer_name"]) == target:
            return row["producer_id"]
    return None


def apply(con: sqlite3.Connection, dry_run: bool) -> dict:
    transferred = 0
    merged = 0
    skipped_same = 0
    missing = []
    moves: list[tuple] = []
    merges: list[tuple] = []

    for src_region, src_country, dest_region, dest_country in ALIASES:
        if src_region == dest_region and dest_country is None:
            continue
        sql = "SELECT producer_id, producer_name, producer_country, producer_region FROM producers WHERE producer_region = ?"
        params: list = [src_region]
        if src_country:
            sql += " AND producer_country = ?"
            params.append(src_country)
        # Don't rewrite a row that is already the dest pair
        if src_region == dest_region and dest_country:
            sql += " AND (producer_country IS NULL OR producer_country != ?)"
            params.append(dest_country)
        rows = con.execute(sql, params).fetchall()
        if not rows:
            missing.append((src_region, src_country, dest_region))
            continue
        for row in rows:
            new_country = dest_country or row["producer_country"]
            new_region = dest_region
            if (
                row["producer_region"] == new_region
                and row["producer_country"] == new_country
            ):
                skipped_same += 1
                continue
            twin = None
            if row["producer_region"] != new_region:
                twin = find_dest_twin(con, row["producer_name"], new_region)
            if twin and twin != row["producer_id"]:
                twin_name = con.execute(
                    "SELECT producer_name FROM producers WHERE producer_id=?",
                    (twin,),
                ).fetchone()["producer_name"]
                merges.append(
                    (
                        row["producer_name"],
                        row["producer_region"],
                        twin_name,
                        new_region,
                    )
                )
                if not dry_run:
                    _merge_distributions(con, row["producer_id"], twin)
                    alt = con.execute(
                        "SELECT producer_name_alt FROM producers WHERE producer_id=?",
                        (twin,),
                    ).fetchone()["producer_name_alt"]
                    parts = [p.strip() for p in (alt or "").split(",") if p.strip()]
                    if row["producer_name"] not in parts and row["producer_name"] != twin_name:
                        parts.append(row["producer_name"])
                    con.execute(
                        """UPDATE producers SET
                             producer_country = COALESCE(producer_country, ?),
                             producer_name_alt = ?,
                             updated_at = datetime('now')
                           WHERE producer_id = ?""",
                        (new_country, ", ".join(parts) or None, twin),
                    )
                    con.execute(
                        "DELETE FROM producers WHERE producer_id=?",
                        (row["producer_id"],),
                    )
                merged += 1
            else:
                moves.append(
                    (
                        row["producer_name"],
                        row["producer_country"],
                        row["producer_region"],
                        new_country,
                        new_region,
                    )
                )
                if not dry_run:
                    con.execute(
                        """UPDATE producers SET
                             producer_country = ?,
                             producer_region = ?,
                             updated_at = datetime('now')
                           WHERE producer_id = ?""",
                        (new_country, new_region, row["producer_id"]),
                    )
                transferred += 1

    # Same estate listed under two labels / wrong country.
    extra = _merge_named_twins(
        con,
        dry_run,
        keep_name="Dominó",
        drop_name="Dominó - Vitor Claro",
        country="Portugal",
        region="Lisboa",
    )
    if extra:
        merges.append(extra)
        merged += 1

    deleted_chrome = _delete_chrome(
        con,
        dry_run,
        (
            "Stay Connected",
            "Stay Connected to Long Island Wine Country",
        ),
    )

    if not dry_run:
        con.commit()
    return {
        "transferred": transferred,
        "merged": merged,
        "skipped_same": skipped_same,
        "empty_aliases": missing,
        "moves": moves,
        "merges": merges,
        "deleted_chrome": deleted_chrome,
    }


def _merge_named_twins(
    con: sqlite3.Connection,
    dry_run: bool,
    keep_name: str,
    drop_name: str,
    country: str,
    region: str,
) -> tuple | None:
    keep = con.execute(
        "SELECT producer_id, producer_name FROM producers WHERE producer_name = ?",
        (keep_name,),
    ).fetchone()
    drop = con.execute(
        "SELECT producer_id, producer_name, producer_region FROM producers WHERE producer_name = ?",
        (drop_name,),
    ).fetchone()
    if not keep or not drop:
        return None
    if not dry_run:
        _merge_distributions(con, drop["producer_id"], keep["producer_id"])
        alt_row = con.execute(
            "SELECT producer_name_alt FROM producers WHERE producer_id=?",
            (keep["producer_id"],),
        ).fetchone()
        parts = [p.strip() for p in (alt_row["producer_name_alt"] or "").split(",") if p.strip()]
        if drop_name not in parts:
            parts.append(drop_name)
        con.execute(
            """UPDATE producers SET
                 producer_country=?, producer_region=?,
                 producer_name_alt=?, updated_at=datetime('now')
               WHERE producer_id=?""",
            (country, region, ", ".join(parts) or None, keep["producer_id"]),
        )
        con.execute("DELETE FROM producers WHERE producer_id=?", (drop["producer_id"],))
    return (drop_name, drop["producer_region"], keep_name, region)


def _delete_chrome(con: sqlite3.Connection, dry_run: bool, names: tuple[str, ...]) -> list[str]:
    deleted = []
    for name in names:
        row = con.execute(
            "SELECT producer_id FROM producers WHERE producer_name = ?", (name,)
        ).fetchone()
        if not row:
            continue
        deleted.append(name)
        if not dry_run:
            con.execute("DELETE FROM distributions WHERE producer_id=?", (row["producer_id"],))
            con.execute("DELETE FROM producers WHERE producer_id=?", (row["producer_id"],))
    return deleted


def report_oddities(con: sqlite3.Connection) -> None:
    print("\n--- odd country/region rows ---")
    for q in (
        ("Italy", "Lisbon"),
        ("Greece", "New York"),
        ("France", "Maule Valley"),
        ("Chile", "Patagonia"),
    ):
        rows = con.execute(
            "SELECT producer_name, producer_country, producer_region FROM producers "
            "WHERE producer_country=? AND producer_region=?",
            q,
        ).fetchall()
        for r in rows:
            print(f"  {r['producer_name']!r}  [{r['producer_country']}] {r['producer_region']}")


def remaining_near_dups(con: sqlite3.Connection) -> None:
    rows = con.execute(
        """
        SELECT producer_region, producer_country, COUNT(*) n
        FROM producers
        WHERE producer_region IS NOT NULL AND producer_region != ''
        GROUP BY 1, 2
        """
    ).fetchall()
    by_norm: dict[str, list] = defaultdict(list)
    for r in rows:
        by_norm[normalize_name(r["producer_region"])].append(
            (r["producer_region"], r["producer_country"], r["n"])
        )
    print("\n--- remaining same-normalized region strings ---")
    hits = 0
    for key, items in sorted(by_norm.items()):
        displays = {x[0] for x in items}
        if len(displays) > 1:
            hits += 1
            print(f"  {key}: {items}")
    if not hits:
        print("  none")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    con = connect(DB_PATH)
    report_oddities(con)
    stats = apply(con, dry_run=not args.apply)
    print(f"\ndry_run={not args.apply}")
    print(f"transferred={stats['transferred']} merged={stats['merged']} skipped={stats['skipped_same']}")
    if stats.get("deleted_chrome"):
        print(f"deleted_chrome={stats['deleted_chrome']}")
    print(f"aliases with no rows: {len(stats['empty_aliases'])}")
    print("\n--- merges (same estate on both labels) ---")
    for item in stats["merges"]:
        print(f"  {item[0]!r} [{item[1]}]  ->  {item[2]!r} [{item[3]}]")
    print(f"\n--- transfers ({len(stats['moves'])}) sample ---")
    by_pair: dict[tuple, int] = defaultdict(int)
    for _n, c, r, nc, nr in stats["moves"]:
        by_pair[(f"{c}/{r}", f"{nc}/{nr}")] += 1
    for (src, dest), n in sorted(by_pair.items(), key=lambda kv: -kv[1]):
        print(f"  {n:4d}  {src}  ->  {dest}")
    if args.apply:
        remaining_near_dups(con)
        total = con.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
        regions = con.execute(
            "SELECT COUNT(DISTINCT producer_region) FROM producers WHERE producer_region IS NOT NULL AND producer_region != ''"
        ).fetchone()[0]
        print(f"\nproducers={total} distinct_regions={regions}")
    con.close()


if __name__ == "__main__":
    main()
