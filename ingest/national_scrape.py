"""Re-scrape top US wine importers, then pull Florida where-to-buy pages.

Producer scrape = importer_book (no invented distributor).
Where-to-buy = only if the page names exactly one Florida house.
"""
from __future__ import annotations

import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from ingest.scrape_fl_importers import PATHS, extract_producers
from wineroutes.normalize.names import canonicalize_org
from wineroutes.ops.fl_wheretobuy import WTB_PATHS, decide_fl_distributor
from wineroutes.store.api import Candidate, write_candidates

HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}


def _fetch(url: str, timeout: int = 8) -> str | None:
    try:
        time.sleep(0.4)
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code >= 400:
            return None
        return r.text
    except Exception:
        return None


BOOK_JUNK = {
    "our company", "our people", "our story", "knowledge center", "pay bills",
    "read our story", "autopay with fintech", "all brands", "trade tools",
    "by-the-glass wine list", "imports (wbi)", "90+ ratings", "back to top",
    "skip to content", "skip to main content", "terms of sale", "terms of service",
    "store locator", "site map", "home page", "social media", "all posts",
    "all wineries", "all distributors all distributors", "brand asset",
    "brand assets", "who we are", "what we stand for", "media kits",
    "media & trade", "producers list", "customer resources",
}


def _is_book_junk(name: str) -> bool:
    n = name.lower().strip()
    if n in BOOK_JUNK:
        return True
    if "points wine" in n or "igt " in n:
        return True
    if "apply " in n and " filter" in n:
        return True
    if "skip to " in n or n.startswith("scroll to top"):
        return True
    return False


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def scrape_book(website: str, max_names: int = 80) -> set[str]:
    origin = _origin(website)
    names: set[str] = set()
    for path in PATHS:
        html = _fetch(urljoin(origin + "/", path.lstrip("/")))
        if not html:
            continue
        names |= extract_producers(html, origin)
        if len(names) >= max_names:
            break
    return names


def scrape_wheretobuy(
    website: str,
    importer_name: str | None = None,
) -> tuple[str | None, list[str], str | None]:
    origin = _origin(website)
    soup_home = None
    home = _fetch(origin)
    extra = []
    if home:
        soup_home = BeautifulSoup(home, "html.parser")
        for a in soup_home.find_all("a", href=True):
            href = a["href"].lower()
            label = a.get_text(" ", strip=True).lower()
            if any(k in href or k in label for k in (
                "where-to-buy", "wheretobuy", "distributor", "florida", "/fl",
                "find-us", "trade", "locations",
            )):
                extra.append(urljoin(origin + "/", a["href"]))

    seen = set()
    urls = []
    for path in WTB_PATHS:
        urls.append(urljoin(origin + "/", path.lstrip("/")))
    urls.extend(extra)
    combined = []
    hit_url = None
    for url in urls:
        key = url.split("?")[0].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        html = _fetch(url)
        if not html or len(html) < 200:
            continue
        combined.append(html)
        assign, found = decide_fl_distributor(html, importer_name=importer_name)
        if found:
            hit_url = url
            if assign:
                return assign, found, url
    if combined:
        assign, found = decide_fl_distributor("\n".join(combined), importer_name=importer_name)
        return assign, found, hit_url
    return None, [], None


def apply_fl_distributor(conn, importer_name: str, dist_name: str, source_url: str) -> int:
    """Fill null FL distributor on this importer's producers. Never overwrite a name."""
    canon = canonicalize_org(dist_name, "distributor", state="FL")
    cur = conn.execute(
        """UPDATE distributions
           SET distributor_name = ?,
               confidence = CASE WHEN confidence = 'low' THEN 'medium' ELSE confidence END,
               source_url = ?,
               source_name = 'fl_wheretobuy',
               notes = CASE
                   WHEN notes IS NULL OR TRIM(notes)='' THEN ?
                   WHEN notes LIKE '%fl_wheretobuy:%' THEN notes
                   ELSE notes || '; ' || ?
               END,
               updated_at = datetime('now')
           WHERE importer_id = (
               SELECT importer_id FROM importers WHERE LOWER(importer_name)=LOWER(?)
           )
             AND state='FL'
             AND (distributor_name IS NULL OR TRIM(distributor_name)='')""",
        (
            canon,
            source_url,
            f"fl_wheretobuy:{canon}",
            f"fl_wheretobuy:{canon}",
            importer_name,
        ),
    )
    conn.commit()
    return cur.rowcount


def national_houses(conn):
    return conn.execute(
        """
        SELECT importer_id, importer_name, importer_website, notes
        FROM importers
        WHERE notes LIKE '%national_rank:%'
          AND importer_website IS NOT NULL AND TRIM(importer_website) != ''
        ORDER BY CAST(REPLACE(SUBSTR(notes, INSTR(notes,'national_rank:')+14, 4), ';', '') AS INTEGER)
        """
    ).fetchall()


def run(conn, *, books: bool, wheretobuy: bool, limit: int | None = None) -> dict:
    houses = list(national_houses(conn))
    if limit:
        houses = houses[:limit]
    stats = {
        "houses": len(houses),
        "books_names": 0,
        "books_added": 0,
        "wtb_assigned": 0,
        "wtb_rows": 0,
        "wtb_multi": 0,
        "wtb_none": 0,
    }
    for row in houses:
        name = row["importer_name"]
        site = row["importer_website"]
        fl_ok = "fl_registrant:" in (row["notes"] or "")
        print(f"\n=== {name} | {site} | FL-confirmed={fl_ok} ===", flush=True)
        if not _fetch(_origin(site)):
            print("  skip: site unreachable", flush=True)
            continue

        if books:
            found = scrape_book(site)
            stats["books_names"] += len(found)
            print(f"  book names={len(found)} sample={sorted(found)[:8]}", flush=True)
            if found:
                found = {n for n in found if not _is_book_junk(n)}
            if found:
                cands = [
                    Candidate(
                        producer_name=n,
                        state="FL",
                        importer_name=name,
                        importer_website=site,
                        evidence_kind="importer_book",
                        confidence="medium",
                        source_name="national_book",
                        source_url=site,
                        notes=f"national importer book: {name}",
                    )
                    for n in sorted(found)
                ]
                result = write_candidates(conn, cands, source_id="national_book")
                stats["books_added"] += result.added
                print(
                    f"  write added={result.added} updated={result.updated} rejected={result.rejected}",
                    flush=True,
                )

        if wheretobuy and fl_ok:
            assign, found_d, url = scrape_wheretobuy(site, importer_name=name)
            if assign:
                n = apply_fl_distributor(conn, name, assign, url or site)
                stats["wtb_assigned"] += 1
                stats["wtb_rows"] += n
                print(f"  FL distributor={assign} rows={n} url={url}", flush=True)
            elif len(found_d) > 1:
                stats["wtb_multi"] += 1
                print(f"  FL multiple (skip): {found_d} url={url}", flush=True)
            else:
                stats["wtb_none"] += 1
                print("  FL where-to-buy: none", flush=True)
    return stats


if __name__ == "__main__":
    import argparse

    from wineroutes.db import get_db
    from wineroutes.export.snapshots import export_json
    from wineroutes.ops.scorecard import print_scorecard
    from wineroutes.store.backup import backup_db

    parser = argparse.ArgumentParser()
    parser.add_argument("--books", action="store_true")
    parser.add_argument("--wheretobuy", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    if not args.books and not args.wheretobuy:
        parser.error("specify --books and/or --wheretobuy")

    print(backup_db("pre_national_scrape"))
    conn = get_db()
    stats = run(conn, books=args.books, wheretobuy=args.wheretobuy, limit=args.limit)
    print("STATS", stats)
    export_json(conn)
    print_scorecard(conn)
    conn.close()
