from wineroutes.ops.search_geo import decide_from_text, countries_in


def test_countries_in_heading():
    assert countries_in("2Vite — Campania, Italy winery") == ["Italy"]


def test_wine_heading_sets_country():
    hit = decide_from_text(
        "Glaetzer",
        "Glaetzer Wines | Barossa Valley, Australia",
        "Family winery in the Barossa",
        "test",
    )
    assert hit.verdict == "wine"
    assert hit.country == "Australia"
    assert hit.region == "Barossa Valley"


def test_tequila_is_not_wine():
    hit = decide_from_text(
        "Patron",
        "Patrón Tequila",
        "Premium tequila from Jalisco, Mexico",
        "test",
    )
    assert hit.verdict == "not_wine"


def test_two_countries_is_unknown():
    hit = decide_from_text(
        "Mystery",
        "Mystery Winery",
        "Locations in France and Italy",
        "test",
    )
    assert hit.country is None
    assert hit.verdict in {"wine", "unknown"}
