"""Ingest Bordeaux_Top_300_Producers_By_Territory.xlsx.

All 300 rows are Bordeaux, France. Region is the file's primary appellation
(Pauillac, Margaux, …), not the six broad territories. Overlap-territory
duplicates keep the more specific appellation. Existing estates are matched
(Ch. / Château / accent / hyphen) and not inserted twice. No importer or
Florida distributor is invented.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from wineroutes.db import get_db
from wineroutes.export.snapshots import export_csv, export_json
from wineroutes.normalize.names import normalize_name
from wineroutes.ops.producer_identity import _merge_distributions, canonicalize_estate_name
from wineroutes.ops.regions import canonical_region_label
from wineroutes.paths import BORDEAUX_TOP300
from wineroutes.store.api import Candidate, write_candidates
from wineroutes.store.backup import backup_db

SOURCE = "bordeaux_top300"
XLSX = BORDEAUX_TOP300

# More specific first. Compound file cells pick the first hit.
APPELLATION_RANK: list[tuple[str, str]] = [
    ("saint emilion grand cru", "Saint-Émilion"),
    ("saint-emilion grand cru", "Saint-Émilion"),
    ("moulis-en-medoc", "Moulis-en-Médoc"),
    ("moulis en medoc", "Moulis-en-Médoc"),
    ("pessac-leognan", "Pessac-Léognan"),
    ("cadillac cotes de bordeaux", "Cadillac Côtes de Bordeaux"),
    ("sainte-foy cotes de bordeaux", "Sainte-Foy Côtes de Bordeaux"),
    ("sainte foy cotes de bordeaux", "Sainte-Foy Côtes de Bordeaux"),
    ("sainte-croix-du-mont", "Sainte-Croix-du-Mont"),
    ("cremant de bordeaux", "Crémant de Bordeaux"),
    ("cotes de bourg", "Côtes de Bourg"),
    ("blaye cotes de bordeaux", "Blaye"),
    ("canon-fronsac", "Canon-Fronsac"),
    ("saint-estephe", "Saint-Estèphe"),
    ("saint estephe", "Saint-Estèphe"),
    ("saint-julien", "Saint-Julien"),
    ("saint julien", "Saint-Julien"),
    ("saint-emilion", "Saint-Émilion"),
    ("saint emilion", "Saint-Émilion"),
    ("entre-deux-mers", "Entre-deux-Mers"),
    ("entre deux mers", "Entre-deux-Mers"),
    ("haut-medoc", "Haut-Médoc"),
    ("haut medoc", "Haut-Médoc"),
    ("pomerol", "Pomerol"),
    ("pauillac", "Pauillac"),
    ("margaux", "Margaux"),
    ("sauternes", "Sauternes"),
    ("barsac", "Barsac"),
    ("fronsac", "Fronsac"),
    ("loupiac", "Loupiac"),
    ("graves", "Graves"),
    ("medoc", "Médoc"),
    ("cadillac", "Cadillac Côtes de Bordeaux"),
    ("premieres cotes", "Cadillac Côtes de Bordeaux"),
    ("sainte-foy", "Sainte-Foy Côtes de Bordeaux"),
    ("sainte foy", "Sainte-Foy Côtes de Bordeaux"),
    ("bordeaux superieur", "Bordeaux Supérieur"),
    ("bordeaux", "Bordeaux"),
]

REGION_SPECIFICITY = {
    "Pauillac": 100,
    "Margaux": 100,
    "Saint-Julien": 100,
    "Saint-Estèphe": 100,
    "Saint-Émilion": 100,
    "Pomerol": 100,
    "Pessac-Léognan": 100,
    "Sauternes": 100,
    "Barsac": 100,
    "Moulis-en-Médoc": 95,
    "Haut-Médoc": 90,
    "Médoc": 80,
    "Fronsac": 100,
    "Canon-Fronsac": 100,
    "Blaye": 90,
    "Côtes de Bourg": 90,
    "Cadillac Côtes de Bordeaux": 90,
    "Entre-deux-Mers": 85,
    "Sainte-Foy Côtes de Bordeaux": 90,
    "Sainte-Croix-du-Mont": 100,
    "Loupiac": 100,
    "Graves": 90,
    "Crémant de Bordeaux": 40,
    "Bordeaux Supérieur": 30,
    "Bordeaux": 10,
}

BORDEAUX_FAMILY = set(REGION_SPECIFICITY) | {
    "Bordeaux - Pauillac",
    "Bordeaux - Margaux",
    "Bordeaux - Saint-Julien",
    "Bordeaux - Saint-Estèphe",
    "Bordeaux - Saint-Émilion",
    "Bordeaux - Pomerol",
    "Bordeaux - Pessac-Léognan",
    "Bordeaux - Haut-Médoc",
    "Bordeaux - Médoc",
    "Bordeaux - Graves",
    "Bordeaux - Sauternes",
    "Bordeaux - Fronsac",
    "Bordeaux - Côtes de Bourg",
    "Bordeaux - Blaye Côtes de Bordeaux",
    "Bordeaux - Cadillac Côtes de Bordeaux",
    "Bordeaux - Moulis-en-Médoc",
    "Bordeaux - Bordeaux Supérieur",
    "Bordeaux - Graves de Vayres",
    "Bordeaux - Castillon Côtes de Bordeaux",
    "Bordeaux - Lalande-de-Pomerol",
    "Bordeaux - Montagne-Saint-Émilion",
}

# Extra match keys for official short / former names. Values are file names.
ESTATE_ALIASES: dict[str, str] = {
    "pichon longueville baron": "Château Pichon Baron",
    "pichon-longueville baron": "Château Pichon Baron",
    "pichon baron": "Château Pichon Baron",
    "pichon lalande": "Château Pichon Longueville Comtesse de Lalande",
    "pichon longueville comtesse": "Château Pichon Longueville Comtesse de Lalande",
    "pichon comtesse": "Château Pichon Longueville Comtesse de Lalande",
    "pichon comtesse de lalande": "Château Pichon Longueville Comtesse de Lalande",
    "lafite rothschild": "Château Lafite Rothschild",
    "chateau lafite": "Château Lafite Rothschild",
    "mouton rothschild": "Château Mouton Rothschild",
    "duhart milon rothschild": "Château Duhart-Milon",
    "chateau duhart milon rothschild": "Château Duhart-Milon",
    "d armailhac": "Château d'Armailhac",
    "darmailhac": "Château d'Armailhac",
    "d'armailhac": "Château d'Armailhac",
    "mouton baronne philippe": "Château d'Armailhac",
    "leoville las cases": "Château Léoville Las Cases",
    "leoville-las-cases": "Château Léoville Las Cases",
    "leoville barton": "Château Léoville Barton",
    "leoville poyferre": "Château Léoville Poyferré",
    "cos d estournel": "Château Cos d'Estournel",
    "cos destournel": "Château Cos d'Estournel",
    "ducru beaucaillou": "Château Ducru-Beaucaillou",
    "haut brion": "Château Haut-Brion",
    "mission haut brion": "Château La Mission Haut-Brion",
    "la mission haut brion": "Château La Mission Haut-Brion",
    "petrus": "Château Pétrus",
}

PREFIX_RE = re.compile(
    r"^(chateau|château|ch\.|domaine|dom\.|clos)\s+",
    re.I,
)


def map_appellation(raw: str | None) -> str:
    text = normalize_name(raw or "")
    if not text:
        return "Bordeaux"
    best: tuple[int, str] | None = None
    for needle, display in APPELLATION_RANK:
        if needle in text:
            spec = REGION_SPECIFICITY.get(display, 0)
            if best is None or spec > best[0]:
                best = (spec, display)
    return best[1] if best else "Bordeaux"


def name_keys(name: str) -> set[str]:
    keys: set[str] = set()
    n = normalize_name(name)
    n = n.replace("-", " ").replace("'", "").replace("'", "").replace("`", "")
    n = re.sub(r"^ch\.\s*", "chateau ", n)
    n = re.sub(r"\s+", " ", n).strip()
    if not n:
        return keys
    keys.add(n)
    stripped = PREFIX_RE.sub("", n).strip()
    if stripped:
        keys.add(stripped)
        if n.startswith("chateau "):
            keys.add("chateau " + stripped)
    alias_hit = ESTATE_ALIASES.get(n) or ESTATE_ALIASES.get(stripped)
    if alias_hit and normalize_name(alias_hit) != normalize_name(name):
        keys |= name_keys(alias_hit)
    return {k for k in keys if k}


def _plain(name: str) -> str:
    n = normalize_name(name).replace("-", " ").replace("'", "").replace("'", "").replace("`", "")
    return re.sub(r"\s+", " ", n).strip()


def prefer_display(file_name: str, dest_name: str | None) -> str:
    """Keep Château Pétrus when the file says Petrus; otherwise use the book name."""
    if not dest_name:
        return file_name
    if _plain(dest_name) in {_plain("Château " + file_name), _plain("Chateau " + file_name)}:
        return dest_name
    return file_name


def _is_bordeaux_row(country: str | None, region: str | None) -> bool:
    if country and country not in {"France", ""}:
        return False
    if not region or region in BORDEAUX_FAMILY:
        return True
    return "bordeaux" in (region or "").lower() or region in REGION_SPECIFICITY


@dataclass
class Estate:
    name: str
    region: str
    territory: str
    rank: int | None
    appellation_raw: str
    classification: str | None


def load_estates(path: Path = XLSX) -> list[Estate]:
    wb = load_workbook(path, data_only=True)
    ws = wb["Master List"]
    best: dict[str, Estate] = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not row[2]:
            continue
        terr, rank, raw_name, app, klass = row[0], row[1], str(row[2]).strip(), row[3], row[4]
        dec = canonicalize_estate_name(raw_name)
        if dec.action == "delete":
            continue
        name = dec.name or raw_name
        region = map_appellation(str(app) if app else "")
        region, _ = canonical_region_label(region, "France")
        region = region or "Bordeaux"
        key = normalize_name(name)
        estate = Estate(
            name=name,
            region=region,
            territory=str(terr or ""),
            rank=int(rank) if rank is not None else None,
            appellation_raw=str(app or ""),
            classification=str(klass) if klass else None,
        )
        prev = best.get(key)
        if prev is None or REGION_SPECIFICITY.get(region, 0) > REGION_SPECIFICITY.get(prev.region, 0):
            best[key] = estate
    wb.close()
    return sorted(best.values(), key=lambda e: (e.region, e.name))


@dataclass
class Plan:
    insert: list[Estate] = field(default_factory=list)
    update: list[tuple[str, str, str, Estate]] = field(default_factory=list)  # pid, old_name, old_region, estate
    merge: list[tuple[str, str, list[str], Estate]] = field(default_factory=list)
    skipped_conflict: list[tuple[str, str, str, Estate]] = field(default_factory=list)


def _existing_index(conn) -> dict[str, list[dict]]:
    by_key: dict[str, list[dict]] = defaultdict(list)
    seen_pid: dict[str, set[str]] = defaultdict(set)
    rows = conn.execute(
        """SELECT producer_id, producer_name, producer_country, producer_region, producer_name_alt
           FROM producers"""
    ).fetchall()
    for row in rows:
        rec = dict(row)
        blob = [rec["producer_name"], rec.get("producer_name_alt") or ""]
        for part in blob:
            for token in str(part).split(","):
                token = token.strip()
                if not token:
                    continue
                for key in name_keys(token):
                    if rec["producer_id"] in seen_pid[key]:
                        continue
                    seen_pid[key].add(rec["producer_id"])
                    by_key[key].append(rec)
    return by_key


def plan_ingest(conn) -> Plan:
    estates = load_estates()
    index = _existing_index(conn)
    plan = Plan()
    claimed: set[str] = set()

    for estate in estates:
        hits: dict[str, dict] = {}
        for key in name_keys(estate.name):
            for rec in index.get(key, []):
                if rec["producer_id"] in claimed:
                    continue
                if not _is_bordeaux_row(rec["producer_country"], rec["producer_region"]):
                    same_label = _plain(rec["producer_name"]) == _plain(estate.name)
                    if rec["producer_country"] == "France" and same_label:
                        hits[rec["producer_id"]] = rec
                        continue
                    plan.skipped_conflict.append(
                        (
                            rec["producer_id"],
                            rec["producer_name"],
                            f"{rec['producer_country']}/{rec['producer_region']}",
                            estate,
                        )
                    )
                    continue
                hits[rec["producer_id"]] = rec
        if not hits:
            plan.insert.append(estate)
            continue
        rows = list(hits.values())
        dest = _pick_dest(rows, estate.name)
        extras = [r for r in rows if r["producer_id"] != dest["producer_id"]]
        claimed.add(dest["producer_id"])
        for extra in extras:
            claimed.add(extra["producer_id"])
        display = prefer_display(estate.name, dest["producer_name"])
        estate = Estate(
            name=display,
            region=estate.region,
            territory=estate.territory,
            rank=estate.rank,
            appellation_raw=estate.appellation_raw,
            classification=estate.classification,
        )
        if extras:
            plan.merge.append(
                (
                    dest["producer_id"],
                    dest["producer_name"],
                    [e["producer_name"] for e in extras],
                    estate,
                )
            )
        else:
            plan.update.append(
                (dest["producer_id"], dest["producer_name"], dest["producer_region"] or "", estate)
            )
    return plan


def _pick_dest(rows: list[dict], file_name: str) -> dict:
    def score(row: dict) -> tuple:
        n = normalize_name(row["producer_name"])
        target = normalize_name(file_name)
        exact = 1 if n == target else 0
        chateau = 1 if n.startswith("chateau ") or n.startswith("château ") else 0
        length = len(row["producer_name"] or "")
        return (exact, chateau, length)

    return sorted(rows, key=score, reverse=True)[0]


def apply_plan(conn, plan: Plan) -> dict:
    updated = 0
    merged = 0
    for pid, _old_name, _old_region, estate in plan.update:
        _write_estate(conn, pid, estate, extra_alts=[])
        updated += 1
    for pid, old_name, extra_names, estate in plan.merge:
        extra_ids = []
        for extra_name in extra_names:
            row = conn.execute(
                "SELECT producer_id FROM producers WHERE producer_name = ?",
                (extra_name,),
            ).fetchone()
            if row and row["producer_id"] != pid:
                extra_ids.append(row["producer_id"])
        for extra_id in extra_ids:
            _merge_distributions(conn, extra_id, pid)
            conn.execute("DELETE FROM producers WHERE producer_id=?", (extra_id,))
            merged += 1
        _write_estate(conn, pid, estate, extra_alts=extra_names + [old_name])
        updated += 1

    candidates = [
        Candidate(
            producer_name=e.name,
            country="France",
            region=e.region,
            source_name=SOURCE,
            allow_single_word=True,
        )
        for e in plan.insert
    ]
    write = write_candidates(conn, candidates, source_id=SOURCE) if candidates else None
    conn.commit()
    return {
        "updated": updated,
        "merged_away": merged,
        "inserted": write.skipped + write.added if write else 0,
        "rejected": write.rejected_names if write else [],
    }


def _write_estate(conn, pid: str, estate: Estate, extra_alts: list[str]) -> None:
    row = conn.execute(
        "SELECT producer_name, producer_name_alt FROM producers WHERE producer_id=?",
        (pid,),
    ).fetchone()
    alts = [p.strip() for p in (row["producer_name_alt"] or "").split(",") if p.strip()]
    if row["producer_name"] != estate.name and row["producer_name"] not in alts:
        alts.append(row["producer_name"])
    for name in extra_alts:
        if name and name != estate.name and name not in alts:
            alts.append(name)
    conn.execute(
        """UPDATE producers SET
             producer_name = ?,
             producer_country = 'France',
             producer_region = ?,
             producer_name_alt = ?,
             updated_at = datetime('now')
           WHERE producer_id = ?""",
        (estate.name, estate.region, ", ".join(alts) or None, pid),
    )


def print_plan(plan: Plan) -> None:
    print(f"unique estates in file: {len(plan.insert) + len(plan.update) + len(plan.merge)}")
    print(f"insert {len(plan.insert)}")
    print(f"update {len(plan.update)}")
    print(f"merge  {len(plan.merge)}")
    print(f"conflict skips {len(plan.skipped_conflict)}")
    by_region: dict[str, int] = defaultdict(int)
    for e in plan.insert:
        by_region[e.region] += 1
    for *_, e in plan.update:
        by_region[e.region] += 0  # already counted as unique via totals
    print("\n--- new inserts by region ---")
    ins: dict[str, int] = defaultdict(int)
    for e in plan.insert:
        ins[e.region] += 1
    for region, n in sorted(ins.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {n:3d}  {region}")
    print("\n--- region upgrades ---")
    upgrades: dict[tuple[str, str], int] = defaultdict(int)
    for _pid, _n, old_r, e in plan.update:
        if (old_r or "") != e.region:
            upgrades[(old_r or "(blank)", e.region)] += 1
    for (old, new), n in sorted(upgrades.items(), key=lambda kv: -kv[1]):
        print(f"  {n:3d}  {old}  ->  {new}")
    print("\n--- merges ---")
    for _pid, dest, extras, e in plan.merge:
        print(f"  {extras}  +  {dest!r}  ->  {e.name!r} [{e.region}]")
    print("\n--- conflicts (not matched) ---")
    for _pid, name, geo, e in plan.skipped_conflict:
        print(f"  existing {name!r} [{geo}]  vs file {e.name!r} [{e.region}]")
    print("\n--- insert sample ---")
    for e in plan.insert[:25]:
        print(f"  + {e.name}  [{e.region}]  ({e.appellation_raw})")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--xlsx", type=Path, default=XLSX)
    args = parser.parse_args(argv)

    if not args.xlsx.exists():
        raise SystemExit(f"missing {args.xlsx}")

    conn = get_db()
    plan = plan_ingest(conn)
    print_plan(plan)
    if not args.apply:
        print("\ndry-run only (pass --apply to write)")
        return 0

    dest = backup_db("pre_bordeaux_top300")
    print(f"\nbackup: {dest}")
    stats = apply_plan(conn, plan)
    print(f"applied: {stats}")
    export_json(conn)
    export_csv(conn)
    from wineroutes.ops.consistency import print_consistency

    print_consistency(conn)
    print("\n--- post counts ---")
    for row in conn.execute(
        """SELECT producer_region, COUNT(*) n FROM producers
           WHERE producer_country='France'
             AND producer_region IN (
               'Pauillac','Margaux','Saint-Julien','Saint-Estèphe','Saint-Émilion',
               'Pomerol','Pessac-Léognan','Sauternes','Barsac','Haut-Médoc','Médoc',
               'Fronsac','Blaye','Côtes de Bourg','Entre-deux-Mers','Bordeaux',
               'Cadillac Côtes de Bordeaux','Moulis-en-Médoc','Canon-Fronsac',
               'Crémant de Bordeaux','Bordeaux Supérieur','Sainte-Foy Côtes de Bordeaux',
               'Sainte-Croix-du-Mont','Loupiac','Graves'
             )
           GROUP BY 1 ORDER BY 2 DESC"""
    ):
        print(f"  {row['n']:4d}  {row['producer_region']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
