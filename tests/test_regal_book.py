from ingest.regal_book import parse_geo_line, parse_producer_page


def test_parse_2vite_geo():
    country, region = parse_geo_line("Campania, Italy")
    assert country == "Italy"
    assert region == "Campania"


def test_parse_united_states():
    country, region = parse_geo_line("California, United States")
    assert country == "USA"
    assert "California" in (region or "")


def test_parse_2vite_page():
    html = """
    <html><body>
      <h1>2Vite</h1>
      <h3>Campania, Italy</h3>
      <p>Distribution Area New Jersey and New York</p>
    </body></html>
    """
    row = parse_producer_page(html, "https://www.regalwine.com/producer/2vite/")
    assert row["name"] == "2Vite"
    assert row["country"] == "Italy"
    assert row["region"] == "Campania"
    assert row["ny_mentioned"] is True
