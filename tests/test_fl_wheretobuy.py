from wineroutes.ops.fl_wheretobuy import decide_fl_distributor, extract_fl_distributors


def test_single_florida_house():
    html = "<p>Florida: Winebow</p><p>New York: Empire Merchants</p>"
    assign, names = decide_fl_distributor(html)
    assert assign == "Winebow"
    assert "Winebow" in names


def test_multiple_florida_houses_no_assign():
    html = "In Florida we work with Winebow and also Maverick Beverage."
    assign, names = decide_fl_distributor(html)
    assert assign is None
    assert "Winebow" in names
    assert "JB Maverick of Florida" in names


def test_no_florida_mention_ignores_sg():
    html = "Our national partner is Southern Glazer's Wine & Spirits."
    assign, names = decide_fl_distributor(html)
    assert assign is None
    assert names == []


def test_explicit_sg_florida():
    html = "Florida — Southern Glazer's Wine & Spirits"
    found = extract_fl_distributors(html)
    assert found == ["Southern Glazer's Wine & Spirits"]


def test_importer_own_name_not_assigned_without_self_dist():
    html = "Visit Skurnik in Florida at our trade tasting."
    assign, names = decide_fl_distributor(html, importer_name="Skurnik Wines & Spirits")
    assert assign is None
    assert names == []


def test_self_distribute_allows_own_name():
    html = "We self-distribute in Florida through Skurnik."
    assign, names = decide_fl_distributor(html, importer_name="Skurnik Wines & Spirits")
    assert assign is not None
    assert "skurnik" in assign.lower()


def test_importer_alias_not_assigned_as_distributor():
    html = "Visit Skurnik in Florida at our trade tasting."
    assign, names = decide_fl_distributor(html, importer_name="Skurnik Wines NY")
    assert assign is None
    assert names == []
