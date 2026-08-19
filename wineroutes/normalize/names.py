"""Name normalization and org alias map."""
from __future__ import annotations

try:
    from unidecode import unidecode
except ImportError:
    def unidecode(s):  # type: ignore[misc]
        return s


def normalize_name(name: str) -> str:
    """Lowercase, strip accents, collapse whitespace."""
    if not name:
        return ""
    return " ".join(unidecode(name).lower().split())


# Canonical org names. Keys are normalized aliases; values are display names.
DISTRIBUTOR_ALIASES = {
    "southern glazers": "Southern Glazer's Wine & Spirits",
    "southern glazer's": "Southern Glazer's Wine & Spirits",
    "southern glazer's wine & spirits": "Southern Glazer's Wine & Spirits",
    "southern glazers wine & spirits": "Southern Glazer's Wine & Spirits",
    "southern glazers wine and spirits": "Southern Glazer's Wine & Spirits",
    "sgws": "Southern Glazer's Wine & Spirits",
    "sgw": "Southern Glazer's Wine & Spirits",
    "breakthru": "Breakthru Beverage Florida",
    "breakthru beverage": "Breakthru Beverage Florida",
    "breakthru beverage fl": "Breakthru Beverage Florida",
    "breakthru beverage florida": "Breakthru Beverage Florida",
    "breakthru beverage ny": "Breakthru Beverage New York",
    "breakthru beverage new york": "Breakthru Beverage New York",
    "empire": "Empire Merchants",
    "empire merchants": "Empire Merchants",
    "empire merchants ny": "Empire Merchants",
    "rndc": "RNDC Florida",
    "rndc florida": "RNDC Florida",
    "rndc fl": "RNDC Florida",
    "rndc new york": "RNDC New York",
    "rndc ny": "RNDC New York",
    "republic national": "RNDC Florida",
    "republic national distributing": "RNDC Florida",
    "winebow": "Winebow",
    "winebow fl": "Winebow",
    "winebow ny": "Winebow",
    "bowler": "Bowler Wine",
    "bowler wine": "Bowler Wine",
    "david bowler wine": "Bowler Wine",
    "david bowler": "Bowler Wine",
}

IMPORTER_ALIASES = {
    "kermit lynch": "Kermit Lynch Wine Merchant",
    "kermit lynch wine merchant": "Kermit Lynch Wine Merchant",
    "louis dressner": "Louis/Dressner Selections",
    "louis/dressner": "Louis/Dressner Selections",
    "louis/dressner selections": "Louis/Dressner Selections",
    "skurnik": "Skurnik Wines & Spirits",
    "skurnik wines": "Skurnik Wines & Spirits",
    "michael skurnik": "Skurnik Wines & Spirits",
    "vineyard brands": "Vineyard Brands",
    "empson": "Empson USA",
    "empson usa": "Empson USA",
    "baron francois": "Baron Francois",
    "baron francois ltd": "Baron Francois",
    "vinum corp": "Vinum USA",
    "vinum usa": "Vinum USA",
}


def _plain(name: str) -> str:
    return normalize_name(name).replace("'", "").replace("'", "")


def canonicalize_org(name: str, kind: str = "distributor", state: str | None = None) -> str:
    """Return a canonical display name for an importer or distributor."""
    if not name:
        return name
    table = DISTRIBUTOR_ALIASES if kind == "distributor" else IMPORTER_ALIASES
    lookup = {_plain(k): v for k, v in table.items()}
    canon = lookup.get(_plain(name))
    if not canon:
        return name.strip()
    if kind == "distributor" and state == "NY":
        if canon == "Breakthru Beverage Florida":
            return "Breakthru Beverage New York"
        if canon == "RNDC Florida":
            return "RNDC New York"
    return canon
