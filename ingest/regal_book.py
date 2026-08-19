"""Scrape Regal Wine Imports' wine-producer book.

Source of truth: each /producer/ page on regalwine.com.
NY distributor is Regal (they sell NY/NJ/DE). Never invent a Florida house.
"""
from __future__ import annotations

import re
import time
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from wineroutes.ops.producer_identity import canonicalize_estate_name
from wineroutes.ops.regions import confirm_geo, lookup_region
from wineroutes.store.api import Candidate, write_candidates

HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}
SITEMAP = "https://www.regalwine.com/producer-sitemap.xml"
SPIRIT_SITEMAP = "https://www.regalwine.com/spirit_producer-sitemap.xml"
SAKE_SITEMAP = "https://www.regalwine.com/sakeproducer-sitemap.xml"
BREWERY_SITEMAP = "https://www.regalwine.com/brewery-sitemap.xml"

# Cognac/armagnac pages sometimes sit in the wine CPT. They are not wine estates.
NOT_WINE_REGION = {"cognac", "armagnac", "calvados", "whisky", "whiskey"}


def _fetch(url: str, timeout: int = 12) -> str | None:
    try:
        time.sleep(0.25)
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code >= 400:
            return None
        return r.text
    except Exception:
        return None


def sitemap_urls(url: str) -> list[str]:
    xml = _fetch(url, timeout=20) or ""
    return re.findall(r"<loc>(https://www\.regalwine\.com/[^<]+)</loc>", xml)


def parse_geo_line(text: str) -> tuple[str | None, str | None]:
    """'Campania, Italy' → (Italy, Campania). Verified line from the page."""
    if not text or "," not in text:
        hit = lookup_region(text or "")
        return (hit[0], hit[1]) if hit else (None, None)
    left, right = [p.strip() for p in text.rsplit(",", 1)]
    country = right
    if country.lower() in {"united states", "usa", "u.s.", "u.s.a."}:
        country = "USA"
    region = left
    hit = lookup_region(region) or lookup_region(text)
    if hit:
        return hit
    return country, region


def parse_producer_page(html: str, url: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if not h1:
        return None
    name = h1.get_text(" ", strip=True)
    if not name or name.lower() in {"producers", "wines"}:
        return None
    geo_el = h1.find_next(["h2", "h3"])
    geo_line = geo_el.get_text(" ", strip=True) if geo_el else ""
    country, region = parse_geo_line(geo_line)
    text = soup.get_text(" ", strip=True)
    dist_ny = bool(re.search(r"distribution area.{0,80}new york", text, re.I))
    dist_any = bool(re.search(r"distribution area", text, re.I))
    return {
        "name": name,
        "country": country,
        "region": region,
        "geo_line": geo_line,
        "url": url,
        "ny_mentioned": dist_ny or not dist_any,
    }


def scrape_wine_book() -> list[dict]:
    rows = []
    for url in sitemap_urls(SITEMAP):
        if "/producer/" not in url:
            continue
        html = _fetch(url)
        if not html:
            continue
        parsed = parse_producer_page(html, url)
        if not parsed:
            continue
        if parsed["region"] and normalize_key(parsed["region"]) in NOT_WINE_REGION:
            continue
        rows.append(parsed)
    return rows


def non_wine_names() -> set[str]:
    names: set[str] = set()
    for sm in (SPIRIT_SITEMAP, SAKE_SITEMAP, BREWERY_SITEMAP):
        for url in sitemap_urls(sm):
            slug = urlparse(url).path.strip("/").split("/")[-1]
            label = slug.replace("-", " ").strip()
            if label:
                names.add(label)
    return names


def normalize_key(s: str) -> str:
    from wineroutes.normalize.names import normalize_name

    return normalize_name(s)


def apply_regal_book(conn, rows: list[dict]) -> dict:
    """Write NY route + overwrite geo from the page."""
    from wineroutes.normalize.names import normalize_name

    stats = {"considered": len(rows), "added": 0, "updated": 0, "geo": 0, "rejected": 0}
    cands = []
    for row in rows:
        dec = canonicalize_estate_name(row["name"])
        if dec.action == "delete":
            stats["rejected"] += 1
            continue
        name = dec.name
        country, region = confirm_geo(name, row["country"], row["region"])
        cands.append(
            Candidate(
                producer_name=name,
                country=country,
                region=region,
                importer_name="Regal Wine Imports",
                importer_website="https://www.regalwine.com",
                state="NY",
                distributor_name="Regal Wine Imports",
                evidence_kind="state_book",
                confidence="high",
                source_name="regal_wine_ny",
                source_url=row["url"],
                notes="regalwine.com wine producer page; NY self-dist",
                allow_single_word=True,
            )
        )
    result = write_candidates(conn, cands, source_id="regal_wine_ny")
    stats["added"] = result.added
    stats["updated"] = result.updated
    stats["rejected"] += result.rejected

    # Page geo wins — importer stated it; do not COALESCE-keep a wrong country.
    index_names = {normalize_name(c.producer_name): c for c in cands}
    for prod in conn.execute("SELECT producer_id, producer_name FROM producers"):
        cand = index_names.get(normalize_name(prod["producer_name"]))
        if not cand:
            continue
        if not cand.country and not cand.region:
            continue
        conn.execute(
            """UPDATE producers SET
                 producer_country = COALESCE(?, producer_country),
                 producer_region = COALESCE(?, producer_region),
                 updated_at = datetime('now')
               WHERE producer_id=?""",
            (cand.country, cand.region, prod["producer_id"]),
        )
        # force overwrite when we have both from the page
        if cand.country and cand.region:
            conn.execute(
                """UPDATE producers SET producer_country=?, producer_region=?,
                   updated_at=datetime('now') WHERE producer_id=?""",
                (cand.country, cand.region, prod["producer_id"]),
            )
            stats["geo"] += 1
    conn.commit()
    return stats


def delete_non_wine_book_names(conn, names: set[str]) -> list[str]:
    """Remove beer/sake/spirit houses that leaked into the wine producer table.

    Never delete a name that is also on the wine /producer/ sitemap (Pax).
    """
    from wineroutes.normalize.names import normalize_name

    wine_slugs = set()
    for url in sitemap_urls(SITEMAP):
        slug = urlparse(url).path.strip("/").split("/")[-1]
        wine_slugs.add(normalize_name(slug.replace("-", " ")))

    want = {normalize_name(n) for n in names if n} - wine_slugs
    deleted = []
    for row in conn.execute("SELECT producer_id, producer_name FROM producers"):
        if normalize_name(row["producer_name"]) not in want:
            continue
        conn.execute("DELETE FROM distributions WHERE producer_id=?", (row["producer_id"],))
        conn.execute("DELETE FROM producers WHERE producer_id=?", (row["producer_id"],))
        deleted.append(row["producer_name"])
    conn.commit()
    return deleted


def fill_country_from_known_region(conn) -> int:
    """If a region is already stored and maps to one country, fill country.

    Does not invent a region. Only confirms country from the region already on the row.
    """
    n = 0
    for row in conn.execute(
        "SELECT producer_id, producer_name, producer_country, producer_region FROM producers"
    ):
        if not row["producer_region"]:
            continue
        hit = lookup_region(row["producer_region"])
        if not hit:
            continue
        country, region = hit
        if row["producer_country"] == country and row["producer_region"] == region:
            continue
        conn.execute(
            """UPDATE producers SET producer_country=?, producer_region=?,
               updated_at=datetime('now') WHERE producer_id=?""",
            (country, region, row["producer_id"]),
        )
        n += 1
    conn.commit()
    return n


if __name__ == "__main__":
    from wineroutes.db import get_db
    from wineroutes.export.snapshots import export_csv, export_json
    from wineroutes.ops.scorecard import print_scorecard
    from wineroutes.store.backup import backup_db

    print(backup_db("pre_regal_book"))
    conn = get_db()
    print("scraping wine producer pages…", flush=True)
    rows = scrape_wine_book()
    print(f"wine pages parsed: {len(rows)}", flush=True)
    print("STATS", apply_regal_book(conn, rows), flush=True)
    print("scraping beer/spirit/sake names…", flush=True)
    gone = delete_non_wine_book_names(conn, non_wine_names())
    print(f"non-wine names deleted: {len(gone)}", flush=True)
    for n in gone[:25]:
        print(f"  - {n}")
    filled = fill_country_from_known_region(conn)
    print(f"country filled from stored region: {filled}", flush=True)
    export_json(conn)
    export_csv(conn)
    print_scorecard(conn)
    conn.close()
