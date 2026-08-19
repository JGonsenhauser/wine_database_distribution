"""Playwright recovery of JS-only national importer books.

Writes importer only (evidence_kind=importer_book). Does not invent FL/NY
distributors.
"""
from __future__ import annotations

import re
import time

from wineroutes.store.api import Candidate, write_candidates
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

SOURCES = [
    {
        "source_id": "empson",
        "importer": "Empson USA",
        "website": "https://empsonusa.com",
        "urls": ["https://empsonusa.com/", "https://empsonusa.com/producers", "https://empsonusa.com/portfolio"],
    },
    {
        "source_id": "folio",
        "importer": "Folio Fine Wine Partners",
        "website": "https://foliowine.com",
        "urls": [
            "https://www.foliowine.com/our-wines",
            "https://www.foliowine.com/brands",
            "https://www.foliowine.com/wp-sitemap-posts-brand-1.xml",
        ],
    },
    {
        "source_id": "frederick_wildman",
        "importer": "Frederick Wildman & Sons",
        "website": "https://www.frederickwildman.com",
        "urls": ["https://www.frederickwildman.com/portfolio", "https://www.frederickwildman.com/producers"],
    },
    {
        "source_id": "vineyard_brands",
        "importer": "Vineyard Brands",
        "website": "https://www.vineyardbrands.com",
        "urls": [
            "https://www.vineyardbrands.com/",
            "https://www.vineyardbrands.com/producerListing.aspx",
            "https://www.vineyardbrands.com/portfolio",
        ],
    },
    {
        "source_id": "vias",
        "importer": "Vias Imports",
        "website": "https://viasimports.com",
        "urls": ["https://viasimports.com/portfolio", "https://viasimports.com/producers", "https://viasimports.com/"],
    },
    {
        "source_id": "billington",
        "importer": "Billington Wines",
        "website": "https://www.billingtonwines.com",
        "urls": ["https://www.billingtonwines.com/", "https://www.billingtonwines.com/portfolio"],
    },
]


def _valid(name: str) -> str | None:
    name = clean_producer_name(name)
    if not name or not validate_producer_name(name, allow_single_word=True):
        return None
    if len(name) < 3 or len(name) > 70:
        return None
    return name


def _extract_from_html(html: str) -> set[str]:
    names: set[str] = set()
    for m in re.finditer(r"/producers?/([a-z0-9\-]+)", html, re.I):
        n = _valid(m.group(1).replace("-", " ").title())
        if n:
            names.add(n)
    for m in re.finditer(r"/brands?/([a-z0-9\-]+)", html, re.I):
        n = _valid(m.group(1).replace("-", " ").title())
        if n:
            names.add(n)
    for m in re.finditer(r"/winer(?:y|ies)/([a-z0-9\-]+)", html, re.I):
        n = _valid(m.group(1).replace("-", " ").title())
        if n:
            names.add(n)
    return names


def scrape_with_playwright(source: dict) -> set[str]:
    from playwright.sync_api import sync_playwright

    found: set[str] = set()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        for url in source["urls"]:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                time.sleep(2.5)
                for _ in range(4):
                    page.mouse.wheel(0, 1800)
                    time.sleep(0.4)
                html = page.content()
                found |= _extract_from_html(html)
                texts = page.evaluate(
                    """() => Array.from(document.querySelectorAll('a,h2,h3,h4'))
                        .map(el => (el.innerText || '').trim())
                        .filter(t => t && t.length > 2 && t.length < 70)"""
                )
                for t in texts:
                    n = _valid(t)
                    if n:
                        found.add(n)
            except Exception as exc:
                print(f"  {source['source_id']} fail {url}: {exc}")
        browser.close()
    return found


def ingest_source(conn, source: dict) -> dict:
    print(f"\n=== {source['importer']} ===")
    names = scrape_with_playwright(source)
    print(f"  extracted {len(names)}")
    cands = [
        Candidate(
            producer_name=n,
            state="FL",
            importer_name=source["importer"],
            importer_website=source["website"],
            evidence_kind="importer_book",
            confidence="high",
            source_name=source["source_id"],
            source_url=source["website"],
            notes=f"Playwright importer book: {source['importer']}",
            allow_single_word=True,
        )
        for n in sorted(names)
    ]
    result = write_candidates(conn, cands, source_id=source["source_id"]) if cands else None
    return {
        "source": source["source_id"],
        "names": len(names),
        "added": getattr(result, "added", 0),
        "updated": getattr(result, "updated", 0),
        "rejected": getattr(result, "rejected", 0),
        "sample": sorted(names)[:15],
    }


def ingest_all(conn) -> list[dict]:
    return [ingest_source(conn, s) for s in SOURCES]


if __name__ == "__main__":
    from wineroutes.db import get_db
    from wineroutes.export.snapshots import export_json
    from wineroutes.store.backup import backup_db

    print(backup_db("pre_playwright_importers"))
    conn = get_db()
    for report in ingest_all(conn):
        print(report)
    export_json(conn)
    conn.close()
