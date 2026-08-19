from wineroutes.validate.producer import clean_producer_name, validate_producer_name


def test_rejects_junk_copy():
    assert validate_producer_name("This site is still under construction.") is False
    assert validate_producer_name("Bienvenue sur votre espace réservé!") is False
    assert validate_producer_name("Most searched content") is False
    assert validate_producer_name("contact") is False
    assert validate_producer_name("About Us", allow_single_word=True) is False
    assert validate_producer_name("https://example.com") is False


def test_accepts_estate_names():
    assert validate_producer_name("Domaine Tempier") is True
    assert validate_producer_name("Château Margaux") is True
    assert validate_producer_name("Tenuta San Guido") is True


def test_single_word_requires_flag():
    assert validate_producer_name("Zusslin") is False
    assert validate_producer_name("Zusslin", allow_single_word=True) is True


def test_strips_legal_suffix():
    assert clean_producer_name("Domaine X S.A.R.L.") == "Domaine X"
    assert clean_producer_name("Abbazia di Busco – Società Agricola") == "Abbazia di Busco"
