"""Florida boutique distributor/importer ingest.

Each house is a state book: we set the FL distributor (and importer when
the house is the importer). No Southern Glazer's defaults.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from wineroutes.store.api import Candidate, write_candidates
from wineroutes.validate.producer import clean_producer_name, validate_producer_name

HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}

NOISE = {
    "home", "about", "contact", "shop", "cart", "login", "search", "menu",
    "portfolio", "producers", "wines", "wine", "brands", "our wines",
    "read more", "learn more", "view all", "privacy", "terms",
}


@dataclass
class House:
    name: str
    website: str
    phone: str | None
    email: str | None
    paths: tuple[str, ...]
    is_importer: bool = True


HOUSES = [
    House("Alberello Wines", "https://www.alberellowines.com", None, None,
          ("/", "/portfolio", "/producers", "/wines", "/our-wines")),
    House("Alphapac Fine Wines", "https://alphapacfinewines.com", "(786) 268-7998",
          "alphapac@alphapacfinewines.com", ("/", "/portfolio", "/wines", "/producers")),
    House("Canopy Wine Selections", "https://www.canopywines.com", None, None,
          ("/", "/wineries", "/producers", "/portfolio", "/our-wines")),
    House("Arte Vino", "https://www.artevino.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Bertin Henri Selections", "https://www.bertinhenri.com", None, None,
          ("/", "/portfolio", "/producers", "/wines")),
    House("Artisanal Nation Wine and Spirits", "https://www.artisanalnation.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Bayvino", "https://www.bayvino.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("BBC Wine Imports", "https://www.bbcwineimports.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Classic Wines Florida", "https://www.classicwinesflorida.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Florida Fine Wine & Spirits", "https://floridafinewine.com", None, None,
          ("/", "/portfolio", "/wines", "/brands", "/producers")),
    House("Cellar2Sellers", "https://www.cellar2sellers.com", None, None,
          ("/", "/portfolio", "/wines")),
    House("Alday Wines", "https://www.aldaywines.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Anchor Wines", "https://www.anchorwines.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
    House("Elevated Wine and Spirits", "https://www.elevatedwineandspirits.com", None, None,
          ("/", "/portfolio", "/wines")),
    House("Silk Road Wines", "https://www.silkroadwines.com", None, None,
          ("/", "/portfolio", "/wines", "/producers")),
]


def _fetch(url: str) -> str | None:
    try:
        time.sleep(1.2)
        r = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
        if r.status_code >= 400:
            return None
        return r.text
    except Exception:
        return None


def _looks_like_producer(text: str) -> str | None:
    name = clean_producer_name(text.strip())
    if not name or name.lower() in NOISE:
        return None
    if not validate_producer_name(name, allow_single_word=True):
        return None
    if len(name) < 3 or len(name) > 70:
        return None
    if re.search(r"\d{3}[-.\s]\d{3}", name):
        return None
    return name


def extract_names(html: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    found: set[str] = set()
    for a in soup.find_all("a"):
        text = a.get_text(" ", strip=True)
        href = (a.get("href") or "").lower()
        if any(k in href for k in ("producer", "winery", "brand", "estate", "domaine", "portfolio")):
            name = _looks_like_producer(text)
            if name:
                found.add(name)
    for tag in soup.find_all(["h2", "h3", "h4", "figcaption", "strong"]):
        name = _looks_like_producer(tag.get_text(" ", strip=True))
        if name:
            found.add(name)
    return found


def upsert_house_contacts(conn, house: House) -> None:
    row = conn.execute(
        "SELECT distributor_id FROM distributors WHERE LOWER(distributor_name)=? AND state='FL'",
        (house.name.lower(),),
    ).fetchone()
    if row:
        conn.execute(
            """UPDATE distributors SET
                website=COALESCE(website, ?),
                phone=COALESCE(phone, ?)
               WHERE distributor_id=?""",
            (house.website, house.phone, row["distributor_id"]),
        )
    else:
        import uuid

        conn.execute(
            "INSERT INTO distributors (distributor_id, distributor_name, state, website, phone) "
            "VALUES (?,?,?,?,?)",
            (str(uuid.uuid4()), house.name, "FL", house.website, house.phone),
        )
    conn.commit()


def scrape_house(conn, house: House) -> dict:
    upsert_house_contacts(conn, house)
    names: set[str] = set()
    pages = 0
    for path in house.paths:
        url = house.website.rstrip("/") + path
        html = _fetch(url)
        if not html:
            continue
        pages += 1
        names |= extract_names(html)
    candidates = [
        Candidate(
            producer_name=name,
            state="FL",
            distributor_name=house.name,
            importer_name=house.name if house.is_importer else None,
            evidence_kind="state_book",
            confidence="high",
            source_name="fl_boutique",
            source_url=house.website,
            notes=f"FL boutique book: {house.name}",
            allow_single_word=True,
            importer_website=house.website if house.is_importer else None,
        )
        for name in sorted(names)
    ]
    result = write_candidates(conn, candidates, source_id="fl_boutique") if candidates else None
    return {
        "house": house.name,
        "pages": pages,
        "names": len(names),
        "added": getattr(result, "added", 0),
        "updated": getattr(result, "updated", 0),
        "rejected": getattr(result, "rejected", 0),
        "sample": sorted(names)[:12],
    }


def scrape_all(conn) -> list[dict]:
    reports = []
    for house in HOUSES:
        print(f"\n--- {house.name} ---")
        try:
            report = scrape_house(conn, house)
        except Exception as exc:
            report = {"house": house.name, "error": str(exc)}
        print(report)
        reports.append(report)
    return reports


if __name__ == "__main__":
    from wineroutes.db import get_db
    from wineroutes.export.snapshots import export_json
    from wineroutes.store.backup import backup_db

    print(backup_db("pre_fl_boutiques"))
    conn = get_db()
    scrape_all(conn)
    export_json(conn)
    conn.close()
