from wineroutes.ops.producer_identity import canonicalize_estate_name
from wineroutes.ops.regions import confirm_geo


def test_keeps_a_vita():
    d = canonicalize_estate_name("'A Vita")
    assert d.action in {"keep", "rename"}
    assert "vita" in d.name.lower()
    assert d.country == "Italy"


def test_deletes_comments_and_blog():
    assert canonicalize_estate_name("0 comments").action == "delete"
    assert canonicalize_estate_name("2018: A Nice Year At Domaine Olga Raffault").action == "delete"
    assert canonicalize_estate_name("A Love Affair with Vermentino — and Jankara").action == "delete"


def test_deletes_label_not_estate():
    assert canonicalize_estate_name('"Seta" Toscana IGT').action == "delete"
    assert canonicalize_estate_name("'Brillant' Wagram Zweigelt").action == "delete"


def test_champagne_prefix_becomes_house():
    d = canonicalize_estate_name("Champagne Delamotte")
    assert d.action == "rename"
    assert d.name == "Delamotte"
    assert d.region == "Champagne"
    assert d.country == "France"


def test_champagne_suffix_becomes_house():
    d = canonicalize_estate_name("Egly-Ouriet Champagne")
    assert d.name == "Egly-Ouriet"
    assert d.region == "Champagne"


def test_strips_country_region_tail():
    d = canonicalize_estate_name("Andrea Oberto Piedmont, Italy")
    assert d.action == "rename"
    assert d.name == "Andrea Oberto"
    assert d.country == "Italy"
    assert d.region == "Piedmont"


def test_deletes_category_and_spirits():
    assert canonicalize_estate_name("Champagne & Sparkling Wines").action == "delete"
    assert canonicalize_estate_name("100 Pipers").action == "delete"
    assert canonicalize_estate_name("Acqua di Parma").action == "delete"


def test_strips_cuvee_words_from_champagne_house():
    d = canonicalize_estate_name("Champagne Autreau Roualet Brut Reserve")
    assert d.name == "Autreau Roualet"
    assert d.region == "Champagne"


def test_badenhorst_is_not_baden():
    country, region = confirm_geo("A.A. Badenhorst", "Germany", "Baden")
    assert country == "South Africa"
    assert region == "Swartland"


def test_does_not_peel_region_that_is_the_estate():
    assert canonicalize_estate_name("Marchesi di Barolo").name == "Marchesi di Barolo"
    assert canonicalize_estate_name("Bodegas Enrique Mendoza").name == "Bodegas Enrique Mendoza"
    assert canonicalize_estate_name("Cascina delle Rose").name == "Cascina delle Rose"
    assert canonicalize_estate_name("Do Ferreiro").action != "delete"
    assert canonicalize_estate_name("Royal Tokaji").name == "Royal Tokaji"
