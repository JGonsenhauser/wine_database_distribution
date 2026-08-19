"""Discover websites for FL TTB importers and scrape producer books.

Writes importer-only distribution rows (distributor stays null).
"""
from __future__ import annotations

import re
import time
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from wineroutes.store.api import Candidate, write_candidates
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}

PATHS = (
    "/", "/producers", "/portfolio", "/our-wines", "/wines", "/brands",
    "/wineries", "/our-producers", "/estates",
)

BAD_HOSTS = (
    "facebook.com", "linkedin.com", "instagram.com", "yelp.com",
    "yellowpages.com", "bbb.org", "wikipedia.org", "zoominfo.com",
)

NAV = {
    "about", "about us", "contact", "contact us", "home", "shop", "cart",
    "login", "search", "menu", "portfolio", "producers", "wines", "brands",
    "privacy", "terms", "news", "press", "careers", "account",
}


def _fetch(url: str, timeout: int = 18) -> str | None:
    try:
        time.sleep(1.1)
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code >= 400:
            return None
        return r.text
    except Exception:
        return None


def _slug(name: str) -> str:
    s = re.sub(r"\b(llc|inc|corp|co|ltd|imports?|importing)\b", "", name, flags=re.I)
    s = re.sub(r"[^a-z0-9]+", "", s.lower())
    return s


def guess_website(name: str) -> str | None:
    slug = _slug(name)
    if len(slug) < 6:
        return None
    for host in (f"https://www.{slug}.com", f"https://{slug}.com", f"https://www.{slug}wines.com"):
        html = _fetch(host, timeout=10)
        if html and len(html) > 400 and "parked" not in html.lower():
            return host
    return None


def discover_website(name: str, city: str = "") -> str | None:
    guessed = guess_website(name)
    if guessed:
        return guessed
    q = f"{name} {city} Florida wine importer".strip()
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(q)}"
    html = _fetch(url, timeout=15)
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.select("a.result__a, a.result__url, a"):
        href = a.get("href") or ""
        if "uddg=" in href:
            m = re.search(r"uddg=([^&]+)", href)
            if m:
                from urllib.parse import unquote

                href = unquote(m.group(1))
        if not href.startswith("http"):
            continue
        host = urlparse(href).netloc.lower()
        if any(b in host for b in BAD_HOSTS):
            continue
        if "duckduckgo" in host:
            continue
        return href.split("?")[0].rstrip("/")
    return None


def _valid_producer(text: str) -> str | None:
    name = clean_producer_name((text or "").strip())
    if not name or name.lower() in NAV:
        return None
    if name.isupper() and len(name.split()) <= 3:
        return None
    if name.endswith("?") or "menu" in name.lower() or "location" in name.lower():
        return None
    if re.search(r"apply .+\s+filter", name, re.I) or re.search(r"skip to ", name, re.I):
        return None
    if re.search(r"\d{3}[-.\s]\d{3}", name):
        return None
    if not validate_producer_name(name, allow_single_word=False):
        return None
    if len(name) < 4 or len(name) > 70:
        return None
    return name


def _slug_to_name(slug: str) -> str | None:
    slug = slug.strip("/").split("/")[-1]
    slug = re.sub(r"[-_]+", " ", slug)
    slug = re.sub(r"\.(html?|php|aspx)$", "", slug, flags=re.I)
    return _valid_producer(slug.title()) if slug else None


def extract_producers(html: str, base_url: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    origin = "{0.scheme}://{0.netloc}".format(urlparse(base_url))
    skip_paths = ("contact", "about", "cart", "login", "privacy", "account", "shop", "blog", "news")
    found: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        path = urlparse(urljoin(origin, href)).path.lower()
        if any(s in path for s in skip_paths):
            continue
        text = a.get_text(" ", strip=True)
        name = None
        if any(k in path for k in ("producer", "winery", "wineries", "estate", "domaine", "brand", "/wines/")):
            name = _valid_producer(text) or _slug_to_name(path)
        elif urlparse(urljoin(origin, href)).netloc == urlparse(origin).netloc:
            name = _valid_producer(text)
            if name and len(name.split()) < 2:
                name = None
        if name:
            found.add(name)
    return found


def scrape_importer_site(website: str) -> set[str]:
    parsed = urlparse(website)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    names: set[str] = set()
    for path in PATHS:
        html = _fetch(urljoin(origin + "/", path.lstrip("/")))
        if html:
            names |= extract_producers(html, origin)
        if len(names) >= 8:
            break
    return names


def pending_fl_importers(conn, *, need_website: bool = False, limit: int | None = None):
    sql = """
        SELECT importer_id, importer_name, importer_website, address, notes
        FROM importers
        WHERE notes LIKE 'ttb:FL-%'
          AND (states_active LIKE '%FL%' OR states_active IS NULL)
    """
    if need_website:
        sql += " AND (importer_website IS NULL OR TRIM(importer_website)='')"
    sql += " ORDER BY importer_name"
    rows = conn.execute(sql).fetchall()
    if limit:
        rows = rows[:limit]
    return rows


def fill_websites(conn, limit: int = 40) -> dict:
    rows = pending_fl_importers(conn, need_website=True, limit=limit)
    found = 0
    for row in rows:
        city = ""
        if row["address"] and "," in row["address"]:
            parts = [p.strip() for p in row["address"].split(",")]
            if len(parts) >= 2:
                city = parts[-3] if len(parts) >= 3 else parts[0]
        url = discover_website(row["importer_name"], city)
        print(f"  discover {row['importer_name']}: {url or '—'}", flush=True)
        if url:
            conn.execute(
                "UPDATE importers SET importer_website=? WHERE importer_id=?",
                (url, row["importer_id"]),
            )
            conn.commit()
            found += 1
    return {"tried": len(rows), "found": found}


def scrape_known_sites(conn, limit: int = 40) -> dict:
    rows = conn.execute(
        """
        SELECT importer_id, importer_name, importer_website
        FROM importers
        WHERE notes LIKE 'ttb:FL-%'
          AND importer_website IS NOT NULL AND TRIM(importer_website) != ''
        ORDER BY importer_name
        """
    ).fetchall()
    if limit:
        rows = rows[:limit]
    totals = {"sites": 0, "added": 0, "updated": 0, "rejected": 0, "names": 0}
    for row in rows:
        print(f"\n--- {row['importer_name']} | {row['importer_website']} ---", flush=True)
        try:
            names = scrape_importer_site(row["importer_website"])
        except Exception as exc:
            print(f"  error: {exc}")
            continue
        totals["sites"] += 1
        totals["names"] += len(names)
        print(f"  producers={len(names)} sample={sorted(names)[:8]}")
        if not names:
            continue
        cands = [
            Candidate(
                producer_name=n,
                state="FL",
                importer_name=row["importer_name"],
                importer_website=row["importer_website"],
                evidence_kind="importer_book",
                confidence="medium",
                source_name="fl_ttb_importer",
                source_url=row["importer_website"],
                notes=f"FL TTB importer book: {row['importer_name']}",
                allow_single_word=False,
            )
            for n in sorted(names)
        ]
        result = write_candidates(conn, cands, source_id="fl_ttb_importer")
        totals["added"] += result.added
        totals["updated"] += result.updated
        totals["rejected"] += result.rejected
        print(f"  write added={result.added} updated={result.updated} rejected={result.rejected}")
    return totals


if __name__ == "__main__":
    import argparse

    from wineroutes.db import get_db
    from wineroutes.export.snapshots import export_json
    from wineroutes.ops.fl_importers import (
        download_ttb_list,
        load_fl_importers,
        upsert_importers,
        write_fl_csv,
    )
    from wineroutes.store.backup import backup_db

    parser = argparse.ArgumentParser()
    parser.add_argument("--ingest", action="store_true")
    parser.add_argument("--discover", type=int, default=0)
    parser.add_argument("--scrape", type=int, default=0)
    args = parser.parse_args()

    conn = get_db()
    if args.ingest:
        print(backup_db("pre_ttb_fl_importers"))
        download_ttb_list()
        rows = load_fl_importers(wine_only=True)
        dest = write_fl_csv(rows)
        stats = upsert_importers(conn, rows)
        print(f"TTB FL wine importers: {len(rows)} -> {dest}")
        print(f"DB upsert: {stats}")
    if args.discover:
        print(fill_websites(conn, limit=args.discover))
    if args.scrape:
        print(scrape_known_sites(conn, limit=args.scrape))
        export_json(conn)
    conn.close()
