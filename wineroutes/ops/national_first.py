"""National-first importer pipeline.

1. Seed the top ~150 US wine importers (not FL-premises TTB long-tail).
2. Attach producer books from their websites (importer only).
3. Cross-reference Florida ABT brand-registrant file (profession 4011).
   A name match means that importer is licensed to put wine into Florida.
4. Do NOT invent a Florida distributor. Distributor comes later from a
   state book, PASS/brand evidence, or an explicit FL 'where to buy' page.
"""
from __future__ import annotations

import csv
import uuid
from pathlib import Path

from wineroutes.normalize.names import canonicalize_org, normalize_name
from wineroutes.paths import ROOT

FL_REGISTRANTS = ROOT / "data" / "raw" / "fl_brand_registrants.csv"
TOP150_CSV = ROOT / "data" / "raw" / "top150_us_wine_importers.csv"

# Ranked by typical US fine-wine presence. Websites are starting points.
TOP_US_WINE_IMPORTERS: list[tuple[int, str, str]] = [
    (1, "Winebow", "https://www.winebow.com"),
    (2, "Skurnik Wines & Spirits", "https://www.skurnik.com"),
    (3, "Kobrand Corporation", "https://www.kobrandwineandspirits.com"),
    (4, "Vineyard Brands", "https://www.vineyardbrands.com"),
    (5, "Folio Fine Wine Partners", "https://www.foliowine.com"),
    (6, "Frederick Wildman & Sons", "https://www.frederickwildman.com"),
    (7, "Palm Bay International", "https://www.palmbay.com"),
    (8, "Vias Imports", "https://viasimports.com"),
    (9, "Kermit Lynch Wine Merchant", "https://www.kermitlynch.com"),
    (10, "Louis/Dressner Selections", "https://www.louisdressner.com"),
    (11, "Polaner Selections", "https://www.polanerselections.com"),
    (12, "Kysela Pere et Fils", "https://www.kysela.com"),
    (13, "T. Edward Wines & Spirits", "https://www.tedwardwines.com"),
    (14, "North Berkeley Imports", "https://www.northberkeleyimports.com"),
    (15, "Rosenthal Wine Merchant", "https://www.madrosewines.com"),
    (16, "Wilson Daniels", "https://wilsondaniels.com"),
    (17, "Banville Wine Merchants", "https://www.banvillewine.com"),
    (18, "Deutsch Family Wine & Spirits", "https://www.deutschfamily.com"),
    (19, "Terlato Wines International", "https://www.terlatowines.com"),
    (20, "Banfi Vintners", "https://www.banfivintners.com"),
    (21, "Dalla Terra Winery Direct", "https://www.dallaterra.com"),
    (22, "Empson USA", "https://empsonusa.com"),
    (23, "Quintessential Wines", "https://www.quintessentialwines.com"),
    (24, "Broadbent Selections", "https://broadbent.com"),
    (25, "Eric Solomon / European Cellars", "https://www.europeancellars.com"),
    (26, "Winesellers Ltd", "https://www.winesellersltd.com"),
    (27, "Martine's Wines", "https://martineswines.com"),
    (28, "Weygandt-Metzler", "https://www.weygandt.com"),
    (29, "Haus Alpenz", "https://www.alpenz.com"),
    (30, "Vintage Point", "https://www.vintagepoint.com"),
    (31, "Opici Wine Group", "https://www.opici.com"),
    (32, "Jenny & Francois Selections", "https://www.jennyandfrancois.com"),
    (33, "Jose Pastor Selections", "https://josepastorselections.com"),
    (34, "Bowler Wine", "https://www.bowlerwine.com"),
    (35, "Regal Wine Imports", "https://www.regalwine.com"),
    (36, "Vintage Imports", "https://vntgimports.com"),
    (37, "Selection Massale", "https://www.selectionmassale.com"),
    (38, "Schatzi Wines", "https://schatziwines.com"),
    (39, "Europvin USA", "https://www.europvin.com"),
    (40, "Vine Connections", "https://www.vineconnections.com"),
    (41, "Jorge Ordonez Selections", "https://www.jorgeordonezselections.com"),
    (42, "Prestige Wine Imports", "https://www.prestigewineimports.com"),
    (43, "Cape Classics", "https://www.capeclassics.com"),
    (44, "Domaine Select Wine Estates", "https://www.domaineselect.com"),
    (45, "Wine Traditions", "https://winetraditions.com"),
    (46, "Brazos Wine Imports", "https://www.brazoswine.com"),
    (47, "Elite Wines Imports", "https://www.elitewines.com"),
    (48, "AP Wine Imports", "https://www.apwine.com"),
    (49, "Grand Cru Selections", "https://www.grandcruselections.com"),
    (50, "H. Mercer Imports", "https://www.hmercerimports.com"),
    (51, "Vintage '59 Imports", "https://vintage59.com"),
    (52, "The Sorting Table", "https://www.thesortingtable.com"),
    (53, "Vine Street Imports", "https://www.vsimports.com"),
    (54, "De Maison Selections", "https://www.demaisonselections.com"),
    (55, "Classic Wines", "https://www.classicwines.us"),
    (56, "Serendipity Wines", "https://serendipitywines.com"),
    (57, "Maverick Wine Company", "https://www.maverickwine.com"),
    (58, "USA Wine West", "https://www.usawinewest.com"),
    (59, "USA Wine Imports", "https://www.usawineimports.com"),
    (60, "IPO Wines", "https://ipowines.com"),
    (61, "Fruit of the Vines", "https://fruitofthevines.com"),
    (62, "Neal Rosenthal Selections", "https://www.madrosewines.com"),
    (63, "Billington Wines", "https://www.billingtonwines.com"),
    (64, "Pasternak Wine Imports", "https://www.pasternakwine.com"),
    (65, "Indie Wineries", "https://www.indiewineries.com"),
    (66, "Savio Soares Selections", "https://www.saviosoaresselections.com"),
    (67, "Olmstead Wine Co", "https://www.olmsteadwine.com"),
    (68, "T. Elenteny Imports", "https://www.telentenyimports.com"),
    (69, "Zev Rovine Selections", "https://www.zevrovinselections.com"),
    (70, "Selection Massale", "https://www.selectionmassale.com"),
    (71, "Terroir Selections", "https://www.terroirselections.com"),
    (72, "Avant Garde Wine & Spirits", "https://avantgardewine.com"),
    (73, "Louis/Dressner Selections", "https://www.louisdressner.com"),
    (74, "David Bowler Wine", "https://www.bowlerwine.com"),
    (75, "Michael Skurnik Wines", "https://www.skurnik.com"),
    (76, "Gallo Wine Importers", "https://www.gallo.com"),
    (77, "Ste. Michelle Wine Estates", "https://www.smwe.com"),
    (78, "Treasury Wine Estates", "https://www.tweglobal.com"),
    (79, "Constellation Brands", "https://www.cbrands.com"),
    (80, "Trinchero Family Estates", "https://www.tfewines.com"),
    (81, "Jackson Family Wines", "https://www.jacksonfamilywines.com"),
    (82, "Delicato Family Wines", "https://www.delicato.com"),
    (83, "The Wine Group", "https://www.thewinegroup.com"),
    (84, "Pernod Ricard USA", "https://www.pernod-ricard.com"),
    (85, "Moet Hennessy USA", "https://www.moet-hennessy.com"),
    (86, "Bacchus Importers", "https://www.bacchusimporters.com"),
    (87, "M.S. Walker", "https://www.mswalker.com"),
    (88, "Southern Glazer's Wine & Spirits", "https://www.southernglazers.com"),
    (89, "RNDC", "https://www.rndc-usa.com"),
    (90, "Breakthru Beverage", "https://www.breakthrubev.com"),
    (91, "Empire Merchants", "https://www.empiremerchants.com"),
    (92, "Young's Market / Republic National", "https://www.rndc-usa.com"),
    (93, "Wine Warehouse", "https://www.winewarehouse.com"),
    (94, "Johnson Brothers", "https://www.johnsonbrothers.com"),
    (95, "Heidelberg Distributing", "https://www.heidelbergdistributing.com"),
    (96, "Horizon Beverage", "https://www.horizonbeverage.com"),
    (97, "Federated Wine & Spirits", ""),
    (98, "Candid Wines", "https://www.candidwines.com"),
    (99, "Skurnik Wines", "https://www.skurnik.com"),
    (100, "Winebow Fine Wine", "https://www.winebow.com"),
    (101, "T. Edward Wines", "https://www.tedwardwines.com"),
    (102, "VOS Selections", "https://www.vosselections.com"),
    (103, "Michael Corso Selections", "https://www.michaelcorsoselections.com"),
    (104, "Wineberry America", "https://www.wineberry.com"),
    (105, "Baron Francois", "https://www.baronfrancois.com"),
    (106, "Metro Wines / Metropolis", "https://www.metropoliswine.com"),
    (107, "Hand Picked Selections", "https://www.handpickedselections.com"),
    (108, "Vignaioli Selection", "https://www.vignaioli.com"),
    (109, "Maze Row Wine Merchant", "https://www.mazerow.com"),
    (110, "Independence Wine", "https://www.independencewine.com"),
    (111, "De Maison Selections", "https://www.demaisonselections.com"),
    (112, "Opici Family Distributing", "https://www.opici.com"),
    (113, "Circo Vino", "https://www.circovino.com"),
    (114, "Farm Wine Imports", "https://www.farmwineimports.com"),
    (115, "Danch & Granger Selections", "https://www.danchandgranger.com"),
    (116, "Diamond Wine Importers", "https://www.diamondwineimporters.com"),
    (117, "Vitis Imports", ""),
    (118, "Ole Imports", "https://www.oleimports.com"),
    (119, "Classical Wines", "https://www.classicalwines.com"),
    (120, "Winebow Imports", "https://www.winebow.com"),
    (121, "Skurnik Wines NY", "https://www.skurnik.com"),
    (122, "LDM Wines", "https://www.louisdressner.com"),
    (123, "European Cellars", "https://www.europeancellars.com"),
    (124, "Avanti Fine Wine", ""),
    (125, "Capstone International", ""),
    (126, "Premium Port Wines", "https://www.premiumport.com"),
    (127, "Augustan Wine Imports", ""),
    (128, "Iberia Wines", ""),
    (129, "Vinamericas Selections", ""),
    (130, "Winesource International", "https://www.winesource.com"),
    (131, "Graziano Import & Export", "https://www.grazianoimport.com"),
    (132, "Blend Wine and Spirits Importers", ""),
    (133, "Mediterranean Wines", ""),
    (134, "Strategic Importers", ""),
    (135, "First World Imports", "https://www.firstworldimports.com"),
    (136, "Legacy Imports", ""),
    (137, "Vino de Vino", ""),
    (138, "Victor Wines", ""),
    (139, "Condal Imports", ""),
    (140, "Universal Liquor Import", ""),
    (141, "Cape Imports", ""),
    (142, "Altamira Wine Distributors", ""),
    (143, "Orvino Imports", "https://www.orvinoimports.com"),
    (144, "Wine Clearing", ""),
    (145, "A.I.G. Wine & Spirits", ""),
    (146, "Unfiltered Unfined Wines", "https://www.unfilteredunfined.com"),
    (147, "GOS Wines & Spirits", "https://www.goswines.com"),
    (148, "Cremaschi Imports", "https://www.cremaschibarrel.com"),
    (149, "Terranova Wine & Spirits", "https://www.terranovawines.com"),
    (150, "Vineyard Selections", "https://www.vineyardselections.com"),
]


def write_top150_csv(dest: Path | None = None) -> Path:
    dest = dest or TOP150_CSV
    dest.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    with dest.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "importer_name", "website"])
        for rank, name, url in TOP_US_WINE_IMPORTERS:
            key = normalize_name(name)
            if key in seen:
                continue
            seen.add(key)
            w.writerow([rank, name, url])
    return dest


def seed_top_importers(conn) -> dict:
    """Ensure each top house exists as an importer. Does not invent distributors."""
    added = updated = 0
    for rank, name, url in TOP_US_WINE_IMPORTERS:
        canon = canonicalize_org(name, "importer")
        row = conn.execute(
            "SELECT importer_id, importer_website, notes FROM importers WHERE LOWER(importer_name)=?",
            (normalize_name(canon),),
        ).fetchone()
        note = f"national_rank:{rank}"
        if row:
            notes = row["notes"] or ""
            if "national_rank:" not in notes:
                notes = f"{notes}; {note}".strip("; ")
            website = row["importer_website"] or (url or None)
            conn.execute(
                "UPDATE importers SET notes=?, importer_website=COALESCE(importer_website, ?) WHERE importer_id=?",
                (notes or note, url or None, row["importer_id"]),
            )
            updated += 1
        else:
            conn.execute(
                """INSERT INTO importers
                   (importer_id, importer_name, importer_website, national_coverage, notes)
                   VALUES (?,?,?,?,?)""",
                (str(uuid.uuid4()), canon, url or None, 1, note),
            )
            added += 1
    conn.commit()
    return {"added": added, "updated": updated}


def _load_registrants() -> list[dict]:
    if not FL_REGISTRANTS.exists():
        return []
    raw = FL_REGISTRANTS.read_bytes()
    text = raw.decode("cp1252", errors="replace")
    return list(csv.DictReader(text.splitlines()))


def _norm_tokens(name: str) -> set[str]:
    stop = {
        "inc", "llc", "ltd", "corp", "co", "the", "and", "of", "wine", "wines",
        "imports", "import", "importer", "importers", "selections", "selection",
        "spirits", "usa", "company", "group", "international",
    }
    return {t for t in normalize_name(name).replace("&", " ").split() if t not in stop and len(t) > 2}


def _core_key(name: str) -> str:
    return " ".join(sorted(_norm_tokens(name)))


def crossref_florida_registrants(conn) -> dict:
    """Tag importers that appear on the Florida brand-registrant (4011) file."""
    regs = _load_registrants()
    if not regs:
        return {"error": f"missing {FL_REGISTRANTS}", "matched": 0}

    index: dict[str, list[dict]] = {}
    core_index: dict[str, list[dict]] = {}
    for r in regs:
        for field in (r.get("Owner Name") or "", r.get("DBA") or ""):
            key = normalize_name(field)
            if key:
                index.setdefault(key, []).append(r)
            ck = _core_key(field)
            if ck:
                core_index.setdefault(ck, []).append(r)

    # Clear previous auto-tags so a tighter matcher can replace them
    for imp in conn.execute("SELECT importer_id, notes FROM importers WHERE notes LIKE '%fl_registrant:%'"):
        cleaned = "; ".join(
            p for p in (imp["notes"] or "").split(";") if "fl_registrant:" not in p
        ).strip("; ").strip()
        conn.execute("UPDATE importers SET notes=? WHERE importer_id=?", (cleaned or None, imp["importer_id"]))

    importers = conn.execute(
        "SELECT importer_id, importer_name, notes FROM importers"
    ).fetchall()
    matched = 0
    unmatched_national = 0
    for imp in importers:
        name = imp["importer_name"]
        key = normalize_name(canonicalize_org(name, "importer"))
        hits = index.get(key) or index.get(normalize_name(name)) or []
        if not hits:
            hits = core_index.get(_core_key(name)) or []
        if not hits:
            distinctive = [t for t in _norm_tokens(name) if len(t) >= 6]
            if distinctive:
                for rk, rows in index.items():
                    hay = set(rk.split()) | _norm_tokens(rk)
                    if all(t in hay for t in distinctive):
                        hits = rows
                        break
        if not hits:
            if imp["notes"] and "national_rank:" in (imp["notes"] or ""):
                unmatched_national += 1
            continue
        lic = hits[0].get("License Number") or ""
        series = hits[0].get("Series") or ""
        tag = f"fl_registrant:{series}:{lic}"
        notes = imp["notes"] or ""
        if "fl_registrant:" not in notes:
            notes = f"{notes}; {tag}".strip("; ")
            conn.execute("UPDATE importers SET notes=? WHERE importer_id=?", (notes, imp["importer_id"]))
        states = conn.execute(
            "SELECT states_active FROM importers WHERE importer_id=?", (imp["importer_id"],)
        ).fetchone()
        active = (states["states_active"] if states else None) or ""
        if "FL" not in active.split(","):
            new_states = "FL" if not active.strip() else active + ",FL"
            conn.execute(
                "UPDATE importers SET states_active=? WHERE importer_id=?",
                (new_states, imp["importer_id"]),
            )
        matched += 1
    conn.commit()
    return {
        "registrants": len(regs),
        "matched": matched,
        "national_unmatched": unmatched_national,
    }


def florida_market_report(conn, limit: int = 40) -> list[tuple]:
    rows = conn.execute(
        """
        SELECT i.importer_name, COUNT(DISTINCT d.producer_id) n, i.notes
        FROM importers i
        LEFT JOIN distributions d ON d.importer_id = i.importer_id
        WHERE i.notes LIKE '%fl_registrant:%'
        GROUP BY i.importer_id
        ORDER BY n DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]
