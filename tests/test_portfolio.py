from wineroutes.ingest.portfolio import parse_portfolio


def test_parse_txt_list():
    data = b"Domaine Tempier\nChateau Margaux\ncontact\nZusslin\n"
    result = parse_portfolio("book.txt", data, allow_single_word=True)
    assert "Domaine Tempier" in result.names
    assert "Chateau Margaux" in result.names
    assert "Zusslin" in result.names
    assert "contact" not in result.names


def test_parse_csv_uses_producer_column():
    data = b"sku,producer,price\nAB1,Domaine Tempier,42\nAB2,contact,0\n"
    result = parse_portfolio("book.csv", data)
    assert result.names == ["Domaine Tempier"]
