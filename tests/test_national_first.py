from wineroutes.ops.national_first import TOP_US_WINE_IMPORTERS, _norm_tokens


def test_top_list_has_core_houses():
    names = {n for _, n, _ in TOP_US_WINE_IMPORTERS}
    assert "Skurnik Wines & Spirits" in names
    assert "Winebow" in names
    assert "Kermit Lynch Wine Merchant" in names
    assert len(TOP_US_WINE_IMPORTERS) >= 120


def test_token_overlap_does_not_match_unrelated():
    a = _norm_tokens("Vias Imports")
    b = _norm_tokens("Sylvia's Angels")
    assert not (a <= b or b <= a)
