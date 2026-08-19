"""Look up producer country from live search headings/snippets.

Wikipedia + DuckDuckGo. Write a country only when the result is a winery
and a single country is named. No distributor is invented.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from wineroutes.normalize.names import normalize_name
from wineroutes.ops.regions import lookup_region

HEADERS = {
    "User-Agent": "WineRoutes/1.0 (research bot; geo lookup; research@wineroutes.app)"
}

COUNTRIES = {
    "france": "France",
    "italy": "Italy",
    "spain": "Spain",
    "germany": "Germany",
    "portugal": "Portugal",
    "austria": "Austria",
    "greece": "Greece",
    "argentina": "Argentina",
    "chile": "Chile",
    "australia": "Australia",
    "new zealand": "New Zealand",
    "south africa": "South Africa",
    "united states": "USA",
    "usa": "USA",
    "u.s.": "USA",
    "u.s.a.": "USA",
    "hungary": "Hungary",
    "slovenia": "Slovenia",
    "croatia": "Croatia",
    "georgia": "Georgia",
    "lebanon": "Lebanon",
    "israel": "Israel",
    "switzerland": "Switzerland",
    "mexico": "Mexico",
    "canada": "Canada",
    "uruguay": "Uruguay",
    "england": "United Kingdom",
    "united kingdom": "United Kingdom",
    "uk": "United Kingdom",
    "japan": "Japan",
    "romania": "Romania",
    "bulgaria": "Bulgaria",
    "brazil": "Brazil",
    "morocco": "Morocco",
}

DEMONYM = {
    "french": "France",
    "italian": "Italy",
    "spanish": "Spain",
    "german": "Germany",
    "portuguese": "Portugal",
    "austrian": "Austria",
    "greek": "Greece",
    "argentine": "Argentina",
    "argentinian": "Argentina",
    "chilean": "Chile",
    "australian": "Australia",
    "south african": "South Africa",
    "american": "USA",
    "hungarian": "Hungary",
    "slovenian": "Slovenia",
    "croatian": "Croatia",
    "lebanese": "Lebanon",
    "israeli": "Israel",
    "swiss": "Switzerland",
    "mexican": "Mexico",
    "canadian": "Canada",
    "uruguayan": "Uruguay",
    "english": "United Kingdom",
    "british": "United Kingdom",
    "japanese": "Japan",
}

WINE_OK = re.compile(
    r"\b(winery|wineries|vineyard|vineyards|wine estate|wine producer|"
    r"wine grower|winegrowing|wine-growing|winemaker|viticult|"
    r"oenolog|enolog|domaine|chateau|château|weingut|bodega|bodegas|"
    r"cantina|cantine|tenuta|quinta|cellar door|vintner|vigneron|"
    r"wine company|winegrowing estate|wine cooperative|winzer|"
    r"wines of |producer of wine|makes wine|winegrowing)\b",
    re.I,
)
NOT_WINE = re.compile(
    r"\b(tequila|mezcal|gin distillery|vodka|rum brand|bourbon|"
    r"whisky brand|whiskey brand|brewery|breweries|craft beer|"
    r"sake brewery|perfume|footballer|soccer player|politician|"
    r"album\b|song\b|film director| rapper)\b",
    re.I,
)


@dataclass
class Lookup:
    name: str
    verdict: str  # wine | not_wine | unknown
    country: str | None = None
    region: str | None = None
    source: str = ""
    evidence: str = ""


def countries_in(text: str) -> list[str]:
    blob = normalize_name(text)
    found: list[str] = []
    for key, label in sorted(COUNTRIES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(key)}\b", blob) and label not in found:
            found.append(label)
    if not found:
        for key, label in DEMONYM.items():
            if re.search(rf"\b{re.escape(key)}\b", blob) and label not in found:
                found.append(label)
    return found


def region_in(text: str) -> str | None:
    blob = normalize_name(text)
    best = None
    best_len = 0
    from wineroutes.ops.regions import REGION_ATLAS

    for alias, pair in REGION_ATLAS.items():
        if len(alias) < 5:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", blob) and len(alias) > best_len:
            best = pair[1]
            best_len = len(alias)
    return best


def decide_from_text(name: str, title: str, snippet: str, source: str) -> Lookup:
    blob = f"{title} {snippet}"
    wine = bool(WINE_OK.search(blob))
    bad = bool(NOT_WINE.search(blob)) and not wine
    countries = countries_in(blob)
    region = region_in(blob)
    if bad:
        return Lookup(name, "not_wine", source=source, evidence=title[:180])
    if wine and len(countries) == 1:
        country = countries[0]
        if region:
            hit = lookup_region(region)
            if hit and hit[0] != country:
                region = None
        return Lookup(name, "wine", country, region, source, title[:180])
    if wine and not countries:
        return Lookup(name, "wine", None, region, source, title[:180])
    return Lookup(name, "unknown", evidence=title[:180])


def wikipedia_lookup(name: str) -> Lookup:
    q = f"{name} wine"
    try:
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": q,
                "srlimit": 4,
                "format": "json",
            },
            headers=HEADERS,
            timeout=12,
        )
        r.raise_for_status()
        hits = r.json().get("query", {}).get("search", [])
    except Exception:
        return Lookup(name, "unknown", source="wikipedia")
    for hit in hits:
        title = hit.get("title") or ""
        snippet = re.sub(r"<[^>]+>", " ", hit.get("snippet") or "")
        if normalize_name(name).split()[0] not in normalize_name(title + " " + snippet):
            # first token of the estate should appear
            if normalize_name(name) not in normalize_name(title + " " + snippet):
                continue
        dec = decide_from_text(name, title, snippet, "wikipedia")
        if dec.verdict == "wine" and dec.country:
            return dec
        if dec.verdict == "not_wine":
            return dec
    return Lookup(name, "unknown", source="wikipedia")


def duckduckgo_lookup(name: str) -> Lookup:
    q = f'"{name}" winery OR "wine producer" OR vineyard'
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(q)}"
    try:
        time.sleep(0.45)
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code >= 400:
            return Lookup(name, "unknown", source="ddg")
        html = r.text
    except Exception:
        return Lookup(name, "unknown", source="ddg")
    soup = BeautifulSoup(html, "html.parser")
    titles, snips = [], []
    for a in soup.select("a.result__a"):
        titles.append(a.get_text(" ", strip=True))
    for s in soup.select("a.result__snippet, td.result__snippet"):
        snips.append(s.get_text(" ", strip=True))
    blob_title = " | ".join(titles[:5])
    blob_snip = " | ".join(snips[:5])
    return decide_from_text(name, blob_title, blob_snip, "duckduckgo")


def lookup_producer(name: str) -> Lookup:
    wiki = wikipedia_lookup(name)
    if wiki.verdict == "wine" and wiki.country:
        return wiki
    if wiki.verdict == "not_wine":
        return wiki
    ddg = duckduckgo_lookup(name)
    if ddg.verdict == "wine" and ddg.country:
        return ddg
    if ddg.verdict == "not_wine":
        return ddg
    if wiki.verdict == "wine":
        return wiki
    return ddg if ddg.verdict != "unknown" else wiki


def pending_null_country(conn, limit: int | None = None) -> list:
    rows = conn.execute(
        """SELECT producer_id, producer_name FROM producers
           WHERE producer_country IS NULL OR TRIM(producer_country)=''
           ORDER BY producer_name COLLATE NOCASE"""
    ).fetchall()
    if limit:
        rows = rows[:limit]
    return rows


def apply_lookups(conn, lookups: list[tuple[str, Lookup]], *, delete_not_wine: bool) -> dict:
    stats = {"wine_geo": 0, "wine_no_country": 0, "not_wine": 0, "unknown": 0, "deleted": []}
    for pid, hit in lookups:
        if hit.verdict == "wine" and hit.country:
            conn.execute(
                """UPDATE producers SET
                     producer_country=?,
                     producer_region=COALESCE(producer_region, ?),
                     verification_note=COALESCE(verification_note, ?),
                     updated_at=datetime('now')
                   WHERE producer_id=?""",
                (hit.country, hit.region, f"search_geo:{hit.source}", pid),
            )
            stats["wine_geo"] += 1
        elif hit.verdict == "wine":
            stats["wine_no_country"] += 1
        elif hit.verdict == "not_wine":
            stats["not_wine"] += 1
            if delete_not_wine:
                name = conn.execute(
                    "SELECT producer_name FROM producers WHERE producer_id=?", (pid,)
                ).fetchone()
                conn.execute("DELETE FROM distributions WHERE producer_id=?", (pid,))
                conn.execute("DELETE FROM producers WHERE producer_id=?", (pid,))
                if name:
                    stats["deleted"].append(name["producer_name"])
        else:
            stats["unknown"] += 1
    conn.commit()
    return stats
