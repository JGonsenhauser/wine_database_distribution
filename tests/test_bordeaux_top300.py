from ingest.bordeaux_top300 import (
    map_appellation,
    name_keys,
    prefer_display,
    load_estates,
)


def test_appellation_picks_commune_not_territory():
    assert map_appellation("Pauillac") == "Pauillac"
    assert map_appellation("Saint-Émilion Grand Cru") == "Saint-Émilion"
    assert map_appellation("Pomerol (historic estate location)") == "Pomerol"
    assert map_appellation("Blaye Côtes de Bordeaux") == "Blaye"
    assert map_appellation("Entre-deux-Mers / Bordeaux Supérieur") == "Entre-deux-Mers"
    assert map_appellation("Bordeaux / Crémant de Bordeaux") == "Crémant de Bordeaux"
    assert map_appellation("Premières Côtes / Bordeaux") == "Cadillac Côtes de Bordeaux"


def test_name_keys_match_chateau_variants():
    a = name_keys("Château Lafite Rothschild")
    b = name_keys("Ch. Lafite Rothschild")
    assert a & b
    assert name_keys("Château Pichon Baron") & name_keys("Chateau Pichon-Longueville Baron")
    assert name_keys("Petrus") & name_keys("Château Pétrus")
    assert name_keys("Ch. Lafite") & name_keys("Château Lafite Rothschild")
    # Do not treat a second wine as the first growth
    assert not (name_keys("Carrudes de Lafite") & name_keys("Château Lafite Rothschild"))


def test_prefer_chateau_petrus_display():
    assert prefer_display("Petrus", "Château Pétrus") == "Château Pétrus"
    assert prefer_display("Château Lynch-Bages", "Ch. Lynch Bages") == "Château Lynch-Bages"
    assert prefer_display("Château de Fontenille", "Chateau De Fontenille") == "Château de Fontenille"
    assert name_keys("Domaine de Lalliance") & name_keys("Domaine de l'Alliance")


def test_file_has_unique_estates_and_pauillac():
    estates = load_estates()
    names = [e.name for e in estates]
    assert len(names) == len(set(names))
    pauillac = [e for e in estates if e.region == "Pauillac"]
    assert len(pauillac) == 16
    assert any(e.name == "Château Lafite Rothschild" for e in pauillac)
    assert all(e.region != "Médoc" or "Médoc" in e.appellation_raw for e in estates)
