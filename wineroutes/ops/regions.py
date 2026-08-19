"""Canonical wine-region atlas. Region string → (country, display region)."""
from __future__ import annotations

import re

from wineroutes.normalize.names import normalize_name

# ~60 world regions the coverage pass treats as first-class.
# Aliases (loire, toscana, rias baixas) map to the same display name.
REGION_ATLAS: dict[str, tuple[str, str]] = {}


def _add(country: str, display: str, *aliases: str) -> None:
    keys = {display, *aliases}
    for key in keys:
        REGION_ATLAS[normalize_name(key)] = (country, display)


_add("France", "Bordeaux", "bordeaux/left bank", "left bank", "medoc", "médoc",
     "pauillac", "margaux", "saint-julien", "st-julien", "saint-estephe",
     "st-estephe", "pessac-leognan", "graves", "pomerol", "saint-emilion",
     "st-emilion", "sauternes")
_add("France", "Burgundy", "bourgogne", "cote d'or", "côte d'or", "cote de nuits",
     "côte de nuits", "cote de beaune", "côte de beaune", "chablis",
     "burgundy (chablis)", "maconnais", "mâconnais", "cote chalonnaise")
_add("France", "Champagne")
_add("France", "Rhône Valley", "rhone", "rhone valley", "northern rhone",
     "southern rhone", "chateauneuf-du-pape", "châteauneuf-du-pape",
     "hermitage", "cote-rotie", "côte-rôtie", "gigondas", "cotes du rhone")
_add("France", "Loire Valley", "loire", "sancerre", "pouilly-fume", "vouvray",
     "chinon", "muscadet", "anjou", "saumur")
_add("France", "Alsace")
_add("France", "Provence", "bandol", "cotes de provence")
_add("France", "Languedoc", "languedoc-roussillon", "roussillon", "minervois",
     "corbieres", "pic saint-loup")
_add("France", "Beaujolais", "moulin-a-vent", "fleurie", "morgon")
_add("France", "Jura", "arbois")
_add("France", "Southwest France", "southwest", "cahors", "madiran", "bergerac",
     "gascony", "cotes de gascogne")

_add("Italy", "Piedmont", "piemonte", "barolo", "barbaresco", "roero", "gavi",
     "langhe", "asti")
_add("Italy", "Tuscany", "toscana", "chianti", "chianti classico", "brunello",
     "montalcino", "brunello di montalcino", "bolgheri", "maremma",
     "montepulciano")
_add("Italy", "Veneto", "valpolicella", "amarone", "soave", "prosecco",
     "valdobbiadene", "veneto (valdobbiadene)")
_add("Italy", "Sicily", "sicilia", "etna", "sicily (etna)")
_add("Italy", "Alto Adige", "trentino-alto adige", "sudtirol", "südtirol",
     "alto-adige")
_add("Italy", "Friuli", "friuli-venezia giulia", "collio", "friuli venezia giulia")
_add("Italy", "Umbria", "montefalco")
_add("Italy", "Campania", "taurasi", "irpinia")
_add("Italy", "Puglia", "salento", "primitivo")
_add("Italy", "Marche", "verdicchio")
_add("Italy", "Abruzzo")
_add("Italy", "Lombardy", "lombardia", "franciacorta")
_add("Italy", "Sardinia", "sardegna")
_add("Italy", "Emilia-Romagna", "emilia", "romagna", "lambrusco")
_add("Italy", "Calabria")

_add("Spain", "Rioja", "rioja alta", "rioja alavesa", "rioja oriental")
_add("Spain", "Ribera del Duero")
_add("Spain", "Priorat", "priorato")
_add("Spain", "Rías Baixas", "rias baixas", "rias-baixas")
_add("Spain", "Jerez", "sherry", "manzanilla")
_add("Spain", "Rueda")
_add("Spain", "Penedès", "penedes", "cava")
_add("Spain", "Bierzo")
_add("Spain", "Toro")
_add("Spain", "Castilla y León", "castilla y leon", "castilla-leon")
_add("Spain", "Galicia", "ribeiro", "ribeira sacra", "valdeorras")
_add("Spain", "Priorat")

_add("Germany", "Mosel", "mosel-saar-ruwer")
_add("Germany", "Rheingau")
_add("Germany", "Pfalz", "palatinate")
_add("Germany", "Rheinhessen")
_add("Germany", "Nahe")
_add("Germany", "Baden")
_add("Germany", "Franken", "franconia")

_add("Austria", "Wachau")
_add("Austria", "Kamptal")
_add("Austria", "Kremstal")
_add("Austria", "Burgenland")

_add("Portugal", "Douro", "douro valley")
_add("Portugal", "Alentejo")
_add("Portugal", "Vinho Verde")
_add("Portugal", "Dão", "dao")
_add("Portugal", "Colares")

_add("USA", "Napa Valley", "napa", "oakville", "rutherford", "stags leap",
     "howell mountain", "spring mountain", "calistoga")
_add("USA", "Sonoma", "sonoma county", "russian river", "russian river valley",
     "alexander valley", "dry creek", "sonoma coast")
_add("USA", "Willamette Valley", "oregon", "dundee hills", "yamhill-carlton")
_add("USA", "Washington", "columbia valley", "walla walla", "horse heaven hills")
_add("USA", "Santa Barbara", "sta. rita hills", "santa maria valley",
     "santa ynez")
_add("USA", "Paso Robles")
_add("USA", "Finger Lakes")

_add("Australia", "Barossa Valley", "barossa")
_add("Australia", "McLaren Vale", "mclaren vale")
_add("Australia", "Hunter Valley")
_add("Australia", "Margaret River")
_add("Australia", "Yarra Valley")
_add("Australia", "Tasmania")
_add("Australia", "Clare Valley")
_add("Australia", "Coonawarra")

_add("New Zealand", "Marlborough")
_add("New Zealand", "Central Otago")
_add("New Zealand", "Hawke's Bay", "hawkes bay", "hawke's bay")

_add("South Africa", "Stellenbosch")
_add("South Africa", "Swartland")
_add("South Africa", "Western Cape")

_add("Argentina", "Mendoza", "uco valley", "lujan de cuyo", "maipu")
_add("Chile", "Maipo", "maipo valley")
_add("Chile", "Colchagua", "colchagua valley")
_add("Chile", "Casablanca", "casablanca valley")

_add("Hungary", "Tokaj", "tokaji")
_add("Greece", "Santorini")
_add("Greece", "Naoussa")
_add("Lebanon", "Bekaa Valley", "bekaa")
_add("Georgia", "Kakheti")
_add("Israel", "Galilee")
_add("Uruguay", "Canelones")
_add("Canada", "Niagara", "niagara peninsula")
_add("Canada", "Okanagan", "okanagan valley")


# The 60 first-class regions used for the coverage seed.
CORE_REGIONS: list[tuple[str, str]] = [
    ("France", "Bordeaux"),
    ("France", "Burgundy"),
    ("France", "Champagne"),
    ("France", "Rhône Valley"),
    ("France", "Loire Valley"),
    ("France", "Alsace"),
    ("France", "Provence"),
    ("France", "Languedoc"),
    ("France", "Beaujolais"),
    ("France", "Jura"),
    ("Italy", "Piedmont"),
    ("Italy", "Tuscany"),
    ("Italy", "Veneto"),
    ("Italy", "Sicily"),
    ("Italy", "Alto Adige"),
    ("Italy", "Friuli"),
    ("Italy", "Umbria"),
    ("Italy", "Campania"),
    ("Italy", "Puglia"),
    ("Italy", "Marche"),
    ("Spain", "Rioja"),
    ("Spain", "Ribera del Duero"),
    ("Spain", "Priorat"),
    ("Spain", "Rías Baixas"),
    ("Spain", "Jerez"),
    ("Germany", "Mosel"),
    ("Germany", "Rheingau"),
    ("Germany", "Pfalz"),
    ("Germany", "Rheinhessen"),
    ("Germany", "Nahe"),
    ("Austria", "Wachau"),
    ("Austria", "Kamptal"),
    ("Austria", "Burgenland"),
    ("Portugal", "Douro"),
    ("Portugal", "Alentejo"),
    ("Portugal", "Vinho Verde"),
    ("USA", "Napa Valley"),
    ("USA", "Sonoma"),
    ("USA", "Willamette Valley"),
    ("USA", "Washington"),
    ("USA", "Santa Barbara"),
    ("USA", "Paso Robles"),
    ("Australia", "Barossa Valley"),
    ("Australia", "McLaren Vale"),
    ("Australia", "Hunter Valley"),
    ("Australia", "Margaret River"),
    ("Australia", "Yarra Valley"),
    ("New Zealand", "Marlborough"),
    ("New Zealand", "Central Otago"),
    ("New Zealand", "Hawke's Bay"),
    ("South Africa", "Stellenbosch"),
    ("South Africa", "Swartland"),
    ("Argentina", "Mendoza"),
    ("Chile", "Maipo"),
    ("Chile", "Colchagua"),
    ("Chile", "Casablanca"),
    ("Hungary", "Tokaj"),
    ("Greece", "Santorini"),
    ("Lebanon", "Bekaa Valley"),
    ("Georgia", "Kakheti"),
]


# Same-place display aliases only. Never map a subregion onto its parent
# (Chablis stays Chablis; Oregon stays Oregon).
REGION_DISPLAY_ALIASES: dict[tuple[str, str | None], tuple[str, str | None]] = {}


def _alias(src: str, dest: str, country: str | None = None, dest_country: str | None = None) -> None:
    REGION_DISPLAY_ALIASES[(normalize_name(src), country)] = (dest, dest_country)


for _src, _dest in (
    ("Loire", "Loire Valley"),
    ("Rhône", "Rhône Valley"),
    ("Rhone", "Rhône Valley"),
    ("Napa", "Napa Valley"),
    ("Barossa", "Barossa Valley"),
    ("Bekaa", "Bekaa Valley"),
    ("Colchagua Valley", "Colchagua"),
    ("Casablanca Valley", "Casablanca"),
    ("Maipo Valley", "Maipo"),
    ("Itata Valley", "Itata"),
    ("Maule", "Maule Valley"),
    ("Valle de Maule", "Maule Valley"),
    ("Friuli-Venezia Giulia", "Friuli"),
    ("Friuli Venezia Giulia", "Friuli"),
    ("Fruili", "Friuli"),
    ("Le Marche", "Marche"),
    ("Emilia Romagna", "Emilia-Romagna"),
    ("Valle d'Aosta", "Aosta Valley"),
    ("Valle D'Aosta", "Aosta Valley"),
    ("Southwest", "Southwest France"),
    ("Andalusia", "Andalucía"),
    ("Andalucia", "Andalucía"),
    ("Aragon", "Aragón"),
    ("Catalunya", "Catalonia"),
    ("Castile and León", "Castilla y León"),
    ("La Rioja", "Rioja"),
    ("Wurttemberg", "Württemberg"),
    ("Steiermark", "Styria"),
    ("Lisbon", "Lisboa"),
    ("Estremadura", "Lisboa"),
    ("West Australia", "Western Australia"),
    ("Mendocino County", "Mendocino"),
    ("Goriska Brda", "Goriška Brda"),
    ("Brda", "Goriška Brda"),
    ("Karst", "Kras"),
    ("Kefalonia", "Cephalonia"),
    ("Mosel Valley", "Mosel"),
    ("Vipava Valley", "Vipava"),
    ("Vipavska Dolina", "Vipava"),
    ("Waiheke", "Waiheke Island"),
    ("Elgin Valley", "Elgin"),
    ("San Antonio", "San Antonio Valley"),
    ("Bío-Bío", "Bío-Bío Valley"),
):
    _alias(_src, _dest)


def canonical_region_label(
    region: str | None, country: str | None = None
) -> tuple[str | None, str | None]:
    """Rewrite a same-place alias to the surviving display name."""
    if not region:
        return region, country
    key = normalize_name(region)
    country_key = country.strip() if country else None
    hit = REGION_DISPLAY_ALIASES.get((key, country_key)) or REGION_DISPLAY_ALIASES.get((key, None))
    if not hit:
        return region, country
    dest, dest_country = hit
    return dest, dest_country or country


def lookup_region(text: str | None) -> tuple[str, str] | None:
    if not text:
        return None
    key = normalize_name(text)
    if key in REGION_ATLAS:
        return REGION_ATLAS[key]
    # parenthetical "Burgundy (Chablis)"
    if "(" in text:
        inner = text[text.find("(") + 1 : text.rfind(")")]
        hit = lookup_region(inner)
        if hit:
            return hit
        outer = text[: text.find("(")]
        hit = lookup_region(outer)
        if hit:
            return hit
    return None


KNOWN_ESTATE_GEO: dict[str, tuple[str, str]] = {
    normalize_name("A.A. Badenhorst"): ("South Africa", "Swartland"),
    normalize_name("AA Badenhorst"): ("South Africa", "Swartland"),
    normalize_name("Aalto"): ("Spain", "Ribera del Duero"),
    normalize_name("Abbazia di Novacella"): ("Italy", "Alto Adige"),
    normalize_name("A. Christmann"): ("Germany", "Pfalz"),
    normalize_name("Do Ferreiro"): ("Spain", "Rías Baixas"),
    normalize_name("14 Hands"): ("USA", "Washington"),
    normalize_name("Abacela"): ("USA", "Oregon"),
    normalize_name("Accendo Cellars"): ("USA", "Napa Valley"),
}


def confirm_geo(
    name: str,
    country: str | None,
    region: str | None,
) -> tuple[str | None, str | None]:
    """Return cleaned (country, region). Atlas wins on conflict."""
    known = KNOWN_ESTATE_GEO.get(normalize_name(name))
    if known:
        return known

    region = (region or "").strip() or None
    country = (country or "").strip() or None
    if region and region.lower() in {"various", "n/a", "na", "unknown", "other"}:
        region = None

    from_region = lookup_region(region) if region else None
    from_name = None
    blob = normalize_name(f"{name} {region or ''}")
    for alias, pair in sorted(REGION_ATLAS.items(), key=lambda kv: -len(kv[0])):
        if len(alias) < 4:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", blob):
            from_name = pair
            break

    if from_region:
        return from_region
    if from_name and (not country or not region):
        c, r = from_name
        return country or c, region or r
    if country == "United States":
        country = "USA"
    return country, region
