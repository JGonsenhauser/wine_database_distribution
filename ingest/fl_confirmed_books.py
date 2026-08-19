"""Curated Florida boutique books — names confirmed from the house websites."""
from wineroutes.db import get_db
from wineroutes.export.snapshots import export_json
from wineroutes.store.api import Candidate, write_candidates

BOOKS = [
    {
        "org": "Alday Wines",
        "website": "https://aldaywines.com",
        "phone": None,
        "source_url": "https://aldaywines.com/",
        "producers": [
            ("Talacasto", "Argentina"),
            ("RPB & RJ Viñedos", "Argentina", "Mendoza"),
            ("San Huberto", "Argentina", "La Rioja"),
            ("Secreto Patagónico", "Argentina", "Neuquén"),
            ("Yacochuya", "Argentina", "Salta"),
        ],
    },
    {
        "org": "Canopy Wine Selections",
        "website": "https://www.canopywines.com",
        "phone": None,
        "source_url": "https://www.canopywines.com/portfolio/",
        "producers": [
            ("Angus Paul Wines", "South Africa"),
            ("Badenhorst", "South Africa"),
            ("Black Elephant Vintners", "South Africa"),
            ("Bloem", "South Africa"),
            ("De Grendel", "South Africa"),
            ("Ladismith", "South Africa"),
            ("Natte Valleij", "South Africa"),
            ("Naude Wines", "South Africa"),
            ("Noble Hill", "South Africa"),
            ("Pienaar & Son", "South Africa"),
            ("Rall Wines", "South Africa"),
            ("Saurwein", "South Africa"),
            ("The Foundry", "South Africa"),
        ],
    },
    {
        "org": "Consortium Wine & Spirits",
        "website": "https://www.consortiumwines.com",
        "phone": None,
        "source_url": "https://www.consortiumwines.com/producers",
        "producers": [
            ("Albaflor", None),
            ("Arkas", None),
            ("Altieri", None),
            ("Angwin Estate Vineyards", "USA"),
            ("Balbas", "Spain"),
        ],
    },
    {
        "org": "Alberello Wines",
        "website": "https://www.alberellowines.com",
        "phone": None,
        "source_url": "https://www.alberellowines.com/",
        "producers": [
            ("Felline", "Italy", "Puglia"),
            ("Conte Collalto", "Italy"),
            ("La Cappuccina", "Italy"),
            ("Costarosa", "Italy"),
        ],
    },
    {
        "org": "DiBacco Imports",
        "website": "https://www.dibaccoimports.com",
        "phone": "(239) 219-8950",
        "source_url": "https://www.dibaccoimports.com/wine",
        "producers": [
            ("Ancien Wines", "USA"),
            ("Andis Wines", "USA"),
            ("Barkers Marque Wines", None),
            ("Boheme Wines", "USA"),
            ("Il Palazzo", "Italy"),
            ("Chris Hamilton Cellars", "USA"),
            ("Clarice Wine Company", "USA"),
            ("Covert Estate", "USA"),
            ("D.R. Stephens Estate", "USA"),
            ("Daniele Conterno", "Italy"),
            ("Del Dotto Napa Valley", "USA", "Napa Valley"),
            ("Donati Family Vineyard", "USA"),
            ("Eric Kent Wines", "USA"),
            ("Icario", "Italy", "Tuscany"),
            ("J Dusi Wines", "USA"),
            ("Fayard Wines", "USA"),
            ("Gamba Winery", "USA"),
            ("Grey Stack Vineyards", "USA"),
            ("Heritage School Vineyards", "USA"),
            ("Honey Bubbles", None),
            ("Hunnicutt", "USA"),
            ("Lang & Reed Napa Valley", "USA", "Napa Valley"),
            ("Moret Brealynn", "USA"),
            ("Nicholson Jones Napa Valley", "USA", "Napa Valley"),
            ("Riverain Vineyards", "USA", "Napa Valley"),
            ("St Helena Winery", "USA", "Napa Valley"),
            ("Simon Family Estate", "USA"),
            ("Spence Vineyards", "USA"),
            ("Thompson 31Fifty", "USA"),
        ],
    },
]


def _triple(item):
    if len(item) == 2:
        return item[0], item[1], None
    return item[0], item[1], item[2]


def main():
    conn = get_db()
    import uuid

    for book in BOOKS:
        row = conn.execute(
            "SELECT distributor_id FROM distributors WHERE LOWER(distributor_name)=? AND state='FL'",
            (book["org"].lower(),),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE distributors SET website=COALESCE(website,?), phone=COALESCE(phone,?) WHERE distributor_id=?",
                (book["website"], book.get("phone"), row["distributor_id"]),
            )
        else:
            conn.execute(
                "INSERT INTO distributors (distributor_id, distributor_name, state, website) VALUES (?,?,?,?)",
                (str(uuid.uuid4()), book["org"], "FL", book["website"]),
            )
        conn.commit()

        cands = []
        for item in book["producers"]:
            name, country, region = _triple(item)
            cands.append(
                Candidate(
                    producer_name=name,
                    country=country,
                    region=region,
                    state="FL",
                    distributor_name=book["org"],
                    importer_name=book["org"],
                    importer_website=book["website"],
                    evidence_kind="state_book",
                    confidence="high",
                    source_name="fl_boutique_confirmed",
                    source_url=book["source_url"],
                    notes=f"Confirmed FL book: {book['org']}",
                    allow_single_word=True,
                )
            )
        result = write_candidates(conn, cands, source_id="fl_boutique_confirmed")
        print(f"{book['org']}: added={result.added} updated={result.updated} rejected={result.rejected}")

    # DiBacco contacts (portfolio is login/JS; contacts are public)
    conn.execute(
        """UPDATE distributors SET
            website=COALESCE(website, ?),
            phone=COALESCE(phone, ?)
           WHERE state='FL' AND (
             LOWER(distributor_name) LIKE '%dibacco%'
           )""",
        ("https://www.dibaccoimports.com", "(239) 219-8950"),
    )
    conn.commit()
    export_json(conn)
    conn.close()


if __name__ == "__main__":
    main()
