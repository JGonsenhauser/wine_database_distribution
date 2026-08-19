"""Parse an importer's Florida / where-to-buy page for a named FL distributor.

Only an explicit Florida mention counts. Multiple FL houses → no auto-assign.
"""
from __future__ import annotations

import re

from wineroutes.normalize.names import canonicalize_org, normalize_name

KNOWN_FL = [
    ("southern glazer", "Southern Glazer's Wine & Spirits"),
    ("sgws", "Southern Glazer's Wine & Spirits"),
    ("winebow", "Winebow"),
    ("rndc", "RNDC Florida"),
    ("republic national", "RNDC Florida"),
    ("breakthru", "Breakthru Beverage Florida"),
    ("maverick", "JB Maverick of Florida"),
    ("df rosati", "DF Rosati"),
    ("impero", "Impero Wine Distributors South Florida"),
    ("ace wine", "ACE Wine and Spirits"),
    ("flowstate", "FlowState"),
    ("flow state", "FlowState"),
    ("florida wine company", "Florida Wine Company"),
    ("allocated", "Allocated Wine and Spirits"),
    ("dialect", "Dialect Imports"),
    ("stacole", "Stacole Fine Wines"),
    ("dibacco", "DiBacco Imports"),
    ("consortium", "Consortium Wine & Spirits"),
    ("alday", "Alday Wines"),
    ("alberello", "Alberello Wines"),
    ("canopy", "Canopy Wine Selections"),
    ("skurnik", "Skurnik Wines & Spirits"),
    ("self-distribut", "Self-distributed"),
    ("self distribut", "Self-distributed"),
]

# Normalize the mixed tuple/str entries
_KNOWN: list[tuple[str, str]] = []
for item in KNOWN_FL:
    if isinstance(item, tuple):
        _KNOWN.append(item)
    else:
        _KNOWN.append((item, item.title()))

WTB_PATHS = (
    "/where-to-buy", "/wheretobuy", "/where-to-buy/", "/distributors",
    "/distributor", "/distribution", "/find-us", "/find-a-distributor",
    "/our-distributors", "/trade", "/for-the-trade", "/states",
    "/states/florida", "/florida", "/fl", "/locations",
    "/buy", "/retailers", "/on-premise",
)

FL_HEADING = re.compile(
    r"(?:florida|\bfl\b)[:\s\-–—|]+(.{3,80})",
    re.IGNORECASE,
)


def extract_fl_distributors(html: str) -> list[str]:
    """Return canonical FL distributor names explicitly tied to Florida on the page."""
    if not html:
        return []
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    found: list[str] = []

    for m in FL_HEADING.finditer(text):
        window = m.group(0) + " " + m.group(1)
        for needle, canon in _KNOWN:
            if needle in normalize_name(window):
                if canon not in found:
                    found.append(canon)

    # Broader: Florida mentioned in the same sentence as a known house
    sentences = re.split(r"(?<=[.!?])\s+", text)
    for sent in sentences:
        if not re.search(r"\bflorida\b|\bfl\b", sent, re.I):
            continue
        for needle, canon in _KNOWN:
            if needle in normalize_name(sent) and canon not in found:
                found.append(canon)
    return found


_GENERIC_ORG = {
    "wine", "wines", "spirit", "spirits", "import", "imports", "importer",
    "importers", "selection", "selections", "merchant", "merchants",
    "family", "group", "international", "usa", "inc", "llc", "ltd",
    "and", "the", "of", "fine", "partners", "corporation", "co",
    "ny", "fl", "sons", "son",
}


def same_org(a: str, b: str) -> bool:
    """True when two labels are the same house, including aliases like Skurnik NY."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True

    def _sig(n: str) -> set[str]:
        return {
            t for t in re.split(r"[^a-z0-9]+", n)
            if t and t not in _GENERIC_ORG and len(t) >= 4
        }

    sa, sb = _sig(na), _sig(nb)
    return bool(sa and sb and sa & sb)


def decide_fl_distributor(
    html: str,
    *,
    importer_name: str | None = None,
) -> tuple[str | None, list[str]]:
    """Single FL house → assign. Several → return None plus the list.

    The importer's own name only counts if the page says they self-distribute
    in Florida. Otherwise Skurnik/Winebow trade pages match themselves.
    """
    names = extract_fl_distributors(html)
    names = [n for n in names if "empire" not in normalize_name(n)]
    if any("self-distributed" == normalize_name(n) for n in names) and importer_name:
        names = [importer_name] + [n for n in names if "self-distributed" != normalize_name(n)]
        # collapse importer + self-dist to one
        deduped = []
        for n in names:
            if any(same_org(n, x) for x in deduped):
                continue
            deduped.append(n)
        names = deduped
    if importer_name:
        self_ok = bool(re.search(r"self[-\s]?distribut", html or "", re.I))
        filtered = []
        for n in names:
            if same_org(importer_name, n):
                if self_ok:
                    filtered.append(n)
            else:
                filtered.append(n)
        names = filtered
    if len(names) == 1:
        return names[0], names
    return None, names
