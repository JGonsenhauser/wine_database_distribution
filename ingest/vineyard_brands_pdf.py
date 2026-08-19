"""Ingest vineyardbrands_importerlist.pdf.

Country/region come from the PDF section headers and Vineyard Brands
producer pages. Importer only — no Florida distributor is invented.
"""
from __future__ import annotations

from wineroutes.db import get_db
from wineroutes.export.snapshots import export_csv, export_json
from wineroutes.normalize.names import normalize_name
from wineroutes.ops.producer_identity import canonicalize_estate_name
from wineroutes.store.api import Candidate, write_candidates
from wineroutes.store.backup import backup_db

SOURCE = "vineyardbrands_importerlist.pdf"
IMPORTER = "Vineyard Brands"
SITE = "https://www.vineyardbrands.com"

# (name, country, region) — region from the book heading or the house page.
BOOK: list[tuple[str, str, str]] = [
    # Argentina — Mendoza
    ("Ernesto Catena Vineyards", "Argentina", "Mendoza"),
    ("Alma Negra", "Argentina", "Mendoza"),
    ("Animal", "Argentina", "Mendoza"),
    ("Padrillos", "Argentina", "Mendoza"),
    ("Siesta", "Argentina", "Mendoza"),
    ("Tahuan", "Argentina", "Mendoza"),
    ("MAAL Wines", "Argentina", "Mendoza"),
    ("MIL SUELOS", "Argentina", "Mendoza"),
    ("Buscado Vivo o Muerto", "Argentina", "Mendoza"),
    ("Estancia Uspallata", "Argentina", "Mendoza"),
    ("TintoNero", "Argentina", "Mendoza"),
    # Australia
    ("Bass Phillip", "Australia", "Gippsland"),
    ("Calabria Family", "Australia", "Riverina"),
    ("Bulletin Place", "Australia", "South Australia"),
    ("Kings of Prohibition", "Australia", "South Australia"),
    ("Nine Stones", "Australia", "South Australia"),
    ("Three Bridges", "Australia", "Riverina"),
    # Austria
    ("Paul Achs", "Austria", "Burgenland"),
    ("Ingrid Groiss", "Austria", "Weinviertel"),
    ("Loimer", "Austria", "Kamptal"),
    ("Sattlerhof", "Austria", "Südsteiermark"),
    ("Wieninger", "Austria", "Vienna"),
    # Chile
    ("Miguel Torres", "Chile", "Central Valley"),
    # England
    ("Hambledon", "United Kingdom", "Hampshire"),
    # France
    ("Domaine Weinbach", "France", "Alsace"),
    ("Château Climens", "France", "Bordeaux"),
    ("Château Pétrus", "France", "Bordeaux"),
    ("Domaines Comte de Malet Roquefort", "France", "Bordeaux"),
    ("Château Pougelon", "France", "Beaujolais"),
    ("Domaine de la Bonne Tonne", "France", "Beaujolais"),
    ("Domaine David-Beaupère", "France", "Beaujolais"),
    ("Famille Descombe", "France", "Beaujolais"),
    ("Domaine Jean-Marc Boillot", "France", "Burgundy"),
    ("Domaine François Carillon", "France", "Burgundy"),
    ("Domaine Vincent Girardin", "France", "Burgundy"),
    ("Henri Gouges", "France", "Burgundy"),
    ("Domaine Alain & Arthur Gras", "France", "Burgundy"),
    ("Les Astrelles", "France", "Burgundy"),
    ("Michel Briday", "France", "Burgundy"),
    ("Domaine de Courcel", "France", "Burgundy"),
    ("Domaine des Lambrays", "France", "Burgundy"),
    ("Thibault Liger-Belair", "France", "Burgundy"),
    ("Domaine Matrot", "France", "Burgundy"),
    ("Mongeard-Mugneret", "France", "Burgundy"),
    ("Vincent & Sophie Morey", "France", "Burgundy"),
    ("Domaine Ponsot", "France", "Burgundy"),
    ("Laurent Ponsot", "France", "Burgundy"),
    ("Etienne Sauzet", "France", "Burgundy"),
    ("Vincent Dauvissat", "France", "Burgundy"),
    ("Louis Michel", "France", "Burgundy"),
    ("Laurent Tribut", "France", "Burgundy"),
    ("Delamotte", "France", "Champagne"),
    ("Salon", "France", "Champagne"),
    ("Hecht & Bannier", "France", "Languedoc"),
    ("Domaine Xavier & Agnès Amirault", "France", "Loire Valley"),
    ("Bernier", "France", "Loire Valley"),
    ("Domaine des Berthiers", "France", "Loire Valley"),
    ("Domaine Cherrier", "France", "Loire Valley"),
    ("Domaine Delaporte", "France", "Loire Valley"),
    ("Domaine Grosbois", "France", "Loire Valley"),
    ("Patient Cottat", "France", "Loire Valley"),
    ("Domaine Pichot", "France", "Loire Valley"),
    ("Château de la Ragotière", "France", "Loire Valley"),
    ("J. de Villebois", "France", "Loire Valley"),
    ("Château de Beaucastel", "France", "Rhône Valley"),
    ("Coudoulet de Beaucastel", "France", "Rhône Valley"),
    ("Famille Perrin", "France", "Rhône Valley"),
    ("La Vieille Ferme", "France", "Rhône Valley"),
    ("Maison & Domaines Les Alexandrins", "France", "Rhône Valley"),
    ("Denis & Didier Berthollier", "France", "Savoie"),
    # Germany
    ("August Kesseler", "Germany", "Rheingau"),
    # Italy
    ("Ascesa", "Italy", "Valtellina"),
    ("Borghi Ad Est", "Italy", "Friuli"),
    ("Borgo Scopeto", "Italy", "Tuscany"),
    ("Caparzo", "Italy", "Tuscany"),
    ("Gradis'ciutta", "Italy", "Friuli"),
    ("Kurtatsch", "Italy", "Alto Adige"),
    ("Massolino", "Italy", "Piedmont"),
    ("Tenuta di Fessina", "Italy", "Sicily"),
    ("Umani Ronchi", "Italy", "Marche"),
    # New Zealand
    ("Mohua", "New Zealand", "Marlborough"),
    ("Peregrine", "New Zealand", "Central Otago"),
    ("Rippon", "New Zealand", "Central Otago"),
    # Portugal
    ("Altano", "Portugal", "Douro"),
    ("Cossart Gordon", "Portugal", "Madeira"),
    ("Miles Madeira", "Portugal", "Madeira"),
    ("Quinta do Ataíde", "Portugal", "Douro"),
    ("Warre's", "Portugal", "Douro"),
    ("Symington Family Estates", "Portugal", "Douro"),
    # Slovenia
    ("Sinefinis", "Slovenia", "Brda"),
    # South Africa
    ("Hamilton-Russell Vineyards", "South Africa", "Walker Bay"),
    ("Ashbourne", "South Africa", "Walker Bay"),
    ("Boekenhoutskloof", "South Africa", "Franschhoek"),
    ("Cap Maritime", "South Africa", "Walker Bay"),
    ("The Chocolate Block", "South Africa", "Western Cape"),
    ("Constantia Glen", "South Africa", "Constantia"),
    ("Essay", "South Africa", "Western Cape"),
    ("Helderberg Winery", "South Africa", "Stellenbosch"),
    ("Kara-Tara", "South Africa", "Western Cape"),
    ("Lievland", "South Africa", "Stellenbosch"),
    ("MAN Family Wines", "South Africa", "Stellenbosch"),
    ("Porseleinberg", "South Africa", "Swartland"),
    ("Reyneke", "South Africa", "Stellenbosch"),
    ("Southern Right", "South Africa", "Walker Bay"),
    ("Stark-Condé", "South Africa", "Stellenbosch"),
    ("Tesselaarsdal", "South Africa", "Walker Bay"),
    ("The Wolftrap", "South Africa", "Western Cape"),
    # Spain
    ("Finca La Capilla", "Spain", "Ribera del Duero"),
    ("Marqués de Cáceres", "Spain", "Rioja"),
    ("Rivarey", "Spain", "Rioja"),
    # United States
    ("Delmore", "USA", "Central Coast"),
    ("Forman Vineyard", "USA", "Napa Valley"),
    ("Olive Hamilton Russell", "USA", "Willamette Valley"),
    ("Tablas Creek", "USA", "Paso Robles"),
]


def main() -> None:
    print(backup_db("pre_vineyard_brands_pdf"))
    conn = get_db()
    cands = []
    skipped = []
    for name, country, region in BOOK:
        dec = canonicalize_estate_name(name)
        if dec.action == "delete":
            skipped.append((name, dec.reason))
            continue
        estate = dec.name
        cands.append(
            Candidate(
                producer_name=estate,
                country=country,
                region=region,
                importer_name=IMPORTER,
                importer_website=SITE,
                state="FL",
                evidence_kind="importer_book",
                confidence="high",
                source_name="vineyard_brands_pdf",
                source_url=SITE,
                notes=f"vineyardbrands_importerlist.pdf; {country} / {region}",
                allow_single_word=True,
            )
        )
    result = write_candidates(conn, cands, source_id="vineyard_brands_pdf")
    print(
        f"write added={result.added} updated={result.updated} "
        f"skipped={result.skipped} rejected={result.rejected}"
    )
    if result.rejected_names:
        print("rejected", result.rejected_names)

    # PDF heading is the geo source — fill blanks; do not invent a distributor.
    by_norm = {normalize_name(c.producer_name): c for c in cands}
    geo = 0
    for row in conn.execute("SELECT producer_id, producer_name, producer_country, producer_region FROM producers"):
        cand = by_norm.get(normalize_name(row["producer_name"]))
        if not cand:
            continue
        if row["producer_country"] and row["producer_region"]:
            continue
        conn.execute(
            """UPDATE producers SET
                 producer_country=COALESCE(producer_country, ?),
                 producer_region=COALESCE(producer_region, ?),
                 updated_at=datetime('now')
               WHERE producer_id=?""",
            (cand.country, cand.region, row["producer_id"]),
        )
        geo += 1
    conn.commit()
    print(f"geo filled={geo} skipped_identity={skipped}")

    missing_country = []
    for name, country, region in BOOK:
        row = conn.execute(
            "SELECT producer_name, producer_country, producer_region FROM producers "
            "WHERE LOWER(producer_name)=LOWER(?)",
            (canonicalize_estate_name(name).name,),
        ).fetchone()
        if not row:
            missing_country.append(name)
        elif not row["producer_country"]:
            missing_country.append(name)
    print("still missing after ingest", missing_country)
    export_json(conn)
    export_csv(conn)
    conn.close()


if __name__ == "__main__":
    main()
