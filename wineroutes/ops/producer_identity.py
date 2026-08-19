"""Classify, rename, and geo-confirm producer rows.

Estate name only. Appellation / country / grape tails belong in region/country.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from wineroutes.normalize.names import normalize_name
from wineroutes.ops.regions import confirm_geo, lookup_region
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

COUNTRIES = (
    "Italy", "Spain", "France", "Germany", "Portugal", "Austria", "Greece",
    "Argentina", "Chile", "Australia", "Switzerland", "Hungary", "USA",
    "United States", "New Zealand", "South Africa",
)

GRAPES = (
    "Tempranillo", "Zweigelt", "Chardonnay", "Pinot Noir", "Cabernet Sauvignon",
    "Cabernet Franc", "Sauvignon Blanc", "Riesling", "Syrah", "Shiraz", "Merlot",
    "Malbec", "Sangiovese", "Nebbiolo", "Grenache", "Pinot Gris", "Pinot Grigio",
    "Viognier", "Chenin Blanc", "Gewurztraminer", "Gewürztraminer",
    "Sauvignon blanc",
)

CUVEE_NOISE = re.compile(
    r"\b(brut|extra dry|demi-sec|tech sheet|millesime|millésime|riserva|"
    r"gran seleccion|gran selección|bio\b|late harvest)\b",
    re.I,
)

BLOG = re.compile(
    r"(comments|love affair|nice year at|spared from|another good year|"
    r"rainy but|winery listing|a-z winery|unprecedented glory|"
    r"full of electrolytes|live life on the edge|"
    r"one of the most ambitious|refreshing and herbal)",
    re.I,
)

CATEGORY = re.compile(
    r"^(champagne\s*(&|and)\s*sparkling|sparkling wine champagne|"
    r"champagne demi-sec is the title|champagne de$|"
    r"cabernet sauvignon|pinot noir|chardonnay|merlot|riesling|"
    r"by ava|three mvps)",
    re.I,
)

SPIRITS_OR_OTHER = re.compile(
    r"\b(whisky|whiskey|bourbon|mezcal|tequila|gin|vodka|rum|cognac|"
    r"perfume|parfum|cider|pipers|acqua di parma|distillery|"
    r"johnnie walker|ardbeg)\b",
    re.I,
)

KEEP_AS_IS = {
    normalize_name("'A Vita"),
    normalize_name("A Vita"),
    normalize_name("14 Hands"),
    normalize_name("A to Z Wineworks"),
    normalize_name("A Tribute To Grace"),
    normalize_name("Dom Pérignon"),
    normalize_name("Dom Perignon"),
}


@dataclass
class Decision:
    action: str  # keep | rename | delete
    name: str
    reason: str
    country: str | None = None
    region: str | None = None


_STICKY_LAST = {
    "di", "de", "delle", "del", "du", "la", "le", "des", "do", "da", "van", "von",
}


def _strip_geo_tail(name: str) -> tuple[str, str | None, str | None]:
    """Peel ', Italy' and a region that only appears with that country suffix.

    Never peel Mendoza / Barolo / Graves from a name that has no ', Country'
    — those words are often the estate.
    """
    country = None
    region = None
    work = name.strip()
    m = re.search(
        r",\s*(" + "|".join(COUNTRIES) + r")\s*$",
        work,
        re.I,
    )
    if not m:
        return work, None, None
    country = m.group(1)
    if country.lower() == "united states":
        country = "USA"
    work = work[: m.start()].strip()
    parts = work.split()
    for nwords in (3, 2, 1):
        if len(parts) <= nwords:
            continue
        tail = " ".join(parts[-nwords:])
        hit = lookup_region(tail)
        if not hit:
            continue
        remain = parts[:-nwords]
        if not remain or remain[-1].lower() in _STICKY_LAST:
            continue
        if len(" ".join(remain)) < 6:
            continue
        country = country or hit[0]
        region = hit[1]
        work = " ".join(remain).strip(" ,")
        break
    return work, country, region


def _strip_appellation_codes(name: str) -> str:
    name = re.sub(
        r"\s+[,–—-]?\s*\b(igt|docg|doc|dac|aoc|aop|igp|ava)\b.*$",
        "",
        name,
        flags=re.I,
    )
    return name.strip(" ,-–—")


def _strip_champagne(name: str) -> tuple[str, bool]:
    work = name.strip()
    flagged = False
    if re.match(r"^champagne\s+", work, re.I):
        work = re.sub(r"^champagne\s+", "", work, flags=re.I)
        flagged = True
    if re.search(r"(?:&|,)?\s*champagne\s*$", work, re.I):
        work = re.sub(r"(?:&|,)?\s*champagne\s*$", "", work, flags=re.I)
        flagged = True
    return work.strip(" ,-"), flagged


def _strip_quotes_and_cuvee(name: str) -> str:
    work = name.strip()
    # leading quoted cuvée: "Seta" Toscana IGT  /  'Brillant' Wagram Zweigelt
    m = re.match(r'^[\"“”\'‘’]([^\"“”\'‘’]+)[\"“”\'‘’]\s+(.+)$', work)
    if m:
        rest = m.group(2)
        if lookup_region(rest.split()[0]) or re.search(
            r"\b(igt|doc|dac|aoc|zweigelt|tempranillo)\b", rest, re.I
        ):
            return ""  # label, not estate
    # whole name is a quoted wine
    if re.match(r'^[\"“”].+[\"“”]', work) and CUVEE_NOISE.search(work):
        return ""
    work = work.strip("\"“”")
    return work


def _strip_grape_tail(name: str) -> str:
    return re.sub(
        r",?\s+(" + "|".join(re.escape(g) for g in GRAPES) + r")\s*$",
        "",
        name,
        flags=re.I,
    ).strip(" ,")


def canonicalize_estate_name(raw: str) -> Decision:
    original = (raw or "").strip()
    if not original:
        return Decision("delete", original, "empty")

    if normalize_name(original) in KEEP_AS_IS:
        country, region = confirm_geo(original, None, None)
        if normalize_name(original) == normalize_name("'A Vita"):
            return Decision("rename", "'A Vita", "calabria-estate", "Italy", "Calabria")
        return Decision("keep", original, "known-estate", country, region)

    if original.startswith("&") or re.search(r"\bel jefe\b", original, re.I):
        return Decision("delete", original, "not-wine")
    if re.match(r"^4 copas$", original, re.I):
        return Decision("delete", original, "not-wine")
    if re.search(r"world in the winelands|aciano aciano", original, re.I):
        return Decision("delete", original, "blog-or-category")
    if BLOG.search(original) or CATEGORY.search(original):
        return Decision("delete", original, "blog-or-category")
    if SPIRITS_OR_OTHER.search(original) and "wine" not in original.lower():
        return Decision("delete", original, "not-wine")
    if re.match(r"^\d{4}\s*:", original):
        return Decision("delete", original, "blog-title")
    if re.match(r"^\d+\s+comments$", original, re.I):
        return Decision("delete", original, "comments")
    if "apply " in original.lower() and "filter" in original.lower():
        return Decision("delete", original, "filter-ui")

    work = original
    work = _strip_quotes_and_cuvee(work)
    if not work:
        return Decision("delete", original, "wine-label")

    work = clean_producer_name(work)
    work, c1, r1 = _strip_geo_tail(work)
    work, champagne = _strip_champagne(work)
    work = _strip_appellation_codes(work)
    work = _strip_grape_tail(work)
    if "/" in work and not re.search(r"\d/\d", work):
        left, right = [p.strip() for p in work.split("/", 1)]
        if right and len(right) >= 6 and not right.startswith("http"):
            work = right
    work = re.sub(r"\s+", " ", work).strip(" ,-/")
    work = re.sub(r"\b(brut reserve|brut réserve)\s*$", "", work, flags=re.I).strip()
    work = re.sub(r"\bros[eé]\s+champagne\s*$", "", work, flags=re.I).strip()

    if champagne and (not work or len(work) < 3 or work.lower() in {"de", "et", "the"}):
        return Decision("delete", original, "champagne-fragment")

    if CUVEE_NOISE.search(work) and re.search(r"[\"“”]", original):
        return Decision("delete", original, "wine-label")

    if not work or not validate_producer_name(work, allow_single_word=True):
        return Decision("delete", original, "failed-name-gate")

    # Bare grape / appellation leftovers
    if normalize_name(work) in {normalize_name(g) for g in GRAPES}:
        return Decision("delete", original, "grape-only")
    if normalize_name(work) in {
        "bourgogne", "burgundy", "champagne", "rioja", "barolo",
        "yountville", "middleburg", "winegrowers", "ava",
    }:
        return Decision("delete", original, "appellation-only")

    country, region = confirm_geo(work, c1, "Champagne" if champagne else r1)
    if champagne:
        country, region = "France", "Champagne"

    if normalize_name(work) != normalize_name(original):
        return Decision("rename", work, "normalized", country, region)
    return Decision("keep", original, "ok", country, region)


def _merge_distributions(conn, src_pid: str, dest_pid: str) -> None:
    src_rows = conn.execute(
        "SELECT * FROM distributions WHERE producer_id=?", (src_pid,)
    ).fetchall()
    for row in src_rows:
        existing = conn.execute(
            "SELECT dist_id, distributor_name, importer_id, notes, source_name "
            "FROM distributions WHERE producer_id=? AND state=?",
            (dest_pid, row["state"]),
        ).fetchone()
        if not existing:
            conn.execute(
                "UPDATE distributions SET producer_id=? WHERE dist_id=?",
                (dest_pid, row["dist_id"]),
            )
            continue
        # Keep a named distributor over a null; never invent.
        if (not existing["distributor_name"] or not str(existing["distributor_name"]).strip()) and row["distributor_name"]:
            conn.execute(
                """UPDATE distributions SET
                     distributor_name=?, importer_id=COALESCE(importer_id, ?),
                     source_name=?, notes=?, updated_at=datetime('now')
                   WHERE dist_id=?""",
                (
                    row["distributor_name"],
                    row["importer_id"],
                    row["source_name"],
                    row["notes"],
                    existing["dist_id"],
                ),
            )
        conn.execute("DELETE FROM distributions WHERE dist_id=?", (row["dist_id"],))


def apply_identity(conn) -> dict:
    """Rewrite or delete every producer row according to canonicalize_estate_name."""
    rows = conn.execute(
        "SELECT producer_id, producer_name, producer_country, producer_region, producer_name_alt "
        "FROM producers"
    ).fetchall()
    by_norm: dict[str, str] = {}
    for r in rows:
        by_norm[normalize_name(r["producer_name"])] = r["producer_id"]

    stats = {"deleted": 0, "renamed": 0, "merged": 0, "geo": 0, "kept": 0}
    deleted_names = []
    renamed_pairs = []

    for row in rows:
        pid = row["producer_id"]
        still = conn.execute(
            "SELECT 1 FROM producers WHERE producer_id=?", (pid,)
        ).fetchone()
        if not still:
            continue
        dec = canonicalize_estate_name(row["producer_name"])
        country, region = confirm_geo(
            dec.name,
            dec.country or row["producer_country"],
            dec.region or row["producer_region"],
        )

        if dec.action == "delete":
            conn.execute("DELETE FROM distributions WHERE producer_id=?", (pid,))
            conn.execute("DELETE FROM producers WHERE producer_id=?", (pid,))
            stats["deleted"] += 1
            deleted_names.append((row["producer_name"], dec.reason))
            continue

        target_norm = normalize_name(dec.name)
        dest = by_norm.get(target_norm)
        if dest and dest != pid and dec.action == "rename":
            _merge_distributions(conn, pid, dest)
            conn.execute("DELETE FROM producers WHERE producer_id=?", (pid,))
            stats["merged"] += 1
            renamed_pairs.append((row["producer_name"], dec.name, "merged"))
            # refresh dest geo if empty
            dest_row = conn.execute(
                "SELECT producer_country, producer_region, producer_name_alt FROM producers WHERE producer_id=?",
                (dest,),
            ).fetchone()
            if dest_row:
                new_c = dest_row["producer_country"] or country
                new_r = dest_row["producer_region"] or region
                alt = dest_row["producer_name_alt"] or ""
                if row["producer_name"] not in alt:
                    alt = ", ".join(x for x in (alt, row["producer_name"]) if x)
                conn.execute(
                    """UPDATE producers SET producer_country=?, producer_region=?,
                       producer_name_alt=?, updated_at=datetime('now')
                       WHERE producer_id=?""",
                    (new_c, new_r, alt or None, dest),
                )
            continue

        updates = {}
        if dec.action == "rename" and dec.name != row["producer_name"]:
            updates["producer_name"] = dec.name
            alt = row["producer_name_alt"] or ""
            if row["producer_name"] not in alt:
                updates["producer_name_alt"] = ", ".join(
                    x for x in (alt, row["producer_name"]) if x
                ) or None
            stats["renamed"] += 1
            renamed_pairs.append((row["producer_name"], dec.name, dec.reason))
            by_norm[target_norm] = pid
        if country and country != row["producer_country"]:
            updates["producer_country"] = country
        old_region = row["producer_region"]
        if region != old_region and (region or (old_region or "").lower() in {"various", "n/a", "unknown", "other"}):
            updates["producer_region"] = region
        if updates:
            if "producer_name" not in updates and (
                updates.get("producer_country") or updates.get("producer_region")
            ):
                stats["geo"] += 1
            sets = ", ".join(f"{k}=?" for k in updates)
            conn.execute(
                f"UPDATE producers SET {sets}, updated_at=datetime('now') WHERE producer_id=?",
                (*updates.values(), pid),
            )
        else:
            stats["kept"] += 1

    conn.commit()
    stats["deleted_names"] = deleted_names
    stats["renamed_pairs"] = renamed_pairs
    return stats


def seed_estate(conn, name: str, country: str, region: str, source: str) -> str | None:
    """Insert a famous estate if missing. No distributor invented."""
    cleaned = canonicalize_estate_name(name)
    if cleaned.action == "delete":
        return None
    estate = cleaned.name
    existing = conn.execute(
        "SELECT producer_id FROM producers WHERE LOWER(producer_name)=LOWER(?)",
        (estate,),
    ).fetchone()
    if existing:
        conn.execute(
            """UPDATE producers SET
                 producer_country = COALESCE(producer_country, ?),
                 producer_region = COALESCE(producer_region, ?),
                 updated_at = datetime('now')
               WHERE producer_id=?""",
            (country, region, existing["producer_id"]),
        )
        conn.commit()
        return None
    pid = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO producers
           (producer_id, producer_name, producer_country, producer_region, verification_note)
           VALUES (?,?,?,?,?)""",
        (pid, estate, country, region, source),
    )
    conn.commit()
    return estate
