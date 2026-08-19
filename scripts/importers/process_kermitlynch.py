"""
process_kermitlynch.py — Ingest Kermit Lynch Wine Merchant producer list
Importer: Kermit Lynch Wine Merchant
NY Distributor: Kermit Lynch Wine Merchant (self-distributes)
FL Distributor: null (unknown — no FL record created)
Confidence: high
"""
import sqlite3, uuid, re
from pathlib import Path
from unidecode import unidecode
from datetime import date

ROOT = Path(__file__).resolve().parents[2]

conn = sqlite3.connect(str(ROOT / "data" / "db" / "wineroutes.db"))
conn.row_factory = sqlite3.Row

def normalize(name):
    if not name: return ""
    n = unidecode(name).lower().strip()
    n = re.sub(r"[^\w\s]", " ", n)
    n = re.sub(r"\s+", " ", n)
    return n

french_producers = [
    "Domaine Gramenon", "Jean-Francois Ganevat", "Nicolas Maillart",
    "Domaine Follin-Arbelet", "Domaine Ostertag", "Kuentz-Bas",
    "Chateau d'Epire", "Albert Boxler", "Meyer-Fonne",
    "Domaine Francois Raveneau", "Domaine de l'Alliance", "Chateau Ducasse",
    "Chateau Roumieu-Lacoste", "Chateau Graville-Lacoste", "Domaine Antoine Jobard",
    "Domaine de la Cadette", "Domaine Roulot", "Domaine Taupenot-Merme",
    "Domaine Jean-Marc Vincent", "Domaine Coche-Dury", "Domaine du Gros Nore",
    "Domaine de Terrebrune", "Domaine de la Tour du Bon", "Domaine Tempier",
    "Domaine La Tour Vieille", "Bruno Colin", "Domaine Dupeuble",
    "M. & C. Lapierre", "Jean Paul et Charly Thevenet", "Domaine de la Prebende",
    "Chateau Thivin", "Domaine Robert-Denogent", "Guy Breton",
    "Domaine de Durban", "Champagne Paul Bara", "Comtesse de Cherisey",
    "Domaine Larue", "Champagne J. Lassalle", "Patrick Bottex",
    "Clos La Coutale", "Chateau La Grave", "Chateau Moulin",
    "Chateau Moulin Pey-Labrie", "Clos Sainte Magdeleine", "Famille Savary",
    "Domaine Roland Lavantureux", "Domaine Costal",
    "Domaine Gachot-Monot", "Domaine Meo-Camuzet", "Domaine Bizot",
    "Domaine de Villaine", "Domaine Montanet-Thoden", "Domaine Robert Chevillon",
    "Rene Bouvier", "Domaine Lucien Boillot et Fils",
    "Catherine & Pierre Breton", "Domaine de la Chanteleuserie",
    "Domaine Thillardon", "Domaine Clape", "Thierry Allemand",
    "Domaine Maestracci", "Clos Canarelli", "Domaine Achard-Vincent",
    "Lionel Faury", "Andre Perret", "Domaine Jamet", "Barruol Lynch",
    "Nicole Chanrion", "Alex Foillard", "Jean Foillard",
    "Les Vignes Oubliees", "Pascal Janvier", "Domaine du Salvard",
    "Bernard Baudry", "Charles Joguet", "Domaine Chignard",
    "Maxime Magnon", "Domaine de Fontsainte", "Domaine Gallety",
    "Maxime Francois Laurent", "Chateau de Trinquevedel",
    "Gael Petit", "Domaine Leon Barral", "Chateau Haut-Lariveau",
    "Chateau Belles-Graves", "Chateau La Roque", "Domaine d'Aupilhac",
    "Chateau Fontanes", "Heritage du Pic Saint Loup", "Pierre Gonon",
    "Domaine Jean-Claude Marsanne", "Domaine Frederic Pierro",
    "Bernard Faurie", "Domaine Monier", "Domaine Jolivet",
    "Domaine La Roquete", "Domaine du Vieux Telegraphe",
    "Famille Brunier", "Les Pallieres", "Domaine Le Sang des Cailloux",
    "Domaine de Reuilly", "Daniel Chotard", "Domaine Roger Neveu",
    "Domaine Hippolyte Reverdy", "Regis Minet", "Domaine Trotereau",
    "Prieure de Saint-Ceols", "Eric Chevalier", "Domaine Michel Bregeon",
    "Henri Perrusset", "Chateau Aney", "Domaine Les Hauts Lieux",
    "Chateau de Bellevue", "Domaine Arnaud Ente",
    "Domaine Pierre Guillemot", "Didier Meuzard", "Domaine Francois Lumpp",
    "Lambert de Seyssel", "Andre & Michel Quenard", "Veuve Fourny & Fils",
    "Domaine Giudicelli", "Antoine-Marie Arena", "Antoine Arena",
    "Jean-Baptiste Arena", "Domaine Giacometti", "Yves Leccia",
    "Domaine de Marquiliani", "Domaine Comte Abbatucci",
    "Clos Saint-Joseph", "Domaine Hauvette",
    "Benoit Cantin", "Maison Arretxea", "Christine de Mianville",
    "Clos Larrouyat", "Chateau Gombaude-Guillot", "Francois Rousset-Martin",
    "Champalou", "Thierry Germain",
    "Grange des Peres", "Mas Champart", "Domaine Les Eminades",
    "Chateau Tertre de la Mouleyre",
    "Ludovic Engelvin", "Grange Saint-Sauveur", "Clairette de Die",
]

italian_producers = [
    "Chateau Feuillet", "Ferruccio Carlotto", "Giuseppe Quintarelli",
    "Berto", "Tintero", "Silvio Giamello", "Punta Crena",
    "Guido Porro", "Benevelli Piero", "Cantine Valpane",
    "Corte Gardoni", "Giulia Negri", "A. & G. Fantino",
    "Sesti", "Colleoni", "Ferretti", "J. G. Benda",
    "Terre del Vescovo", "Cantina Favaro", "Giovanni Montisci",
    "Vigneti Vecchio", "La Marca di San Michele", "Kante",
    "Villa di Geggiano", "Castagnoli", "Podere Campriano",
    "Tenuta La Pergola", "Gregoletto", "Vignai da Duline",
    "Il Palazzotto", "Riofavara", "Fattoria Moretto",
    "Peter Dipoli", "Manni Nossing", "CUNA di Federico Staderini",
    "Grottafumata", "Deperu Holler", "Colleleva",
    "Sommariva", "Davide Vignato", "Masseria del Pino",
    "Steiger-Kalena", "Cantine Garrone", "Tenuta Anfosso",
    "I Pastini", "Vignedimare",
]

# Skip non-wine
SKIP = {"Distilleria Quaglia", "Kermit Lynch Blends - Southern Rhone"}

# Get or create importer
importer_row = conn.execute(
    "SELECT importer_id FROM importers WHERE LOWER(importer_name) LIKE ?", ("%kermit lynch%",)
).fetchone()
if importer_row:
    importer_id = importer_row[0]
    print("Importer found: Kermit Lynch Wine Merchant")
else:
    importer_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO importers (importer_id, importer_name, importer_website, national_coverage) VALUES (?,?,?,?)",
        (importer_id, "Kermit Lynch Wine Merchant", "https://www.kermitlynch.com", 1)
    )
    print("Importer created: Kermit Lynch Wine Merchant")

today = date.today().isoformat()
added = []
updated_list = []
ny_created = ny_existed = country_updated = 0
seen_normalized = set()

def process(producer_list, country):
    global ny_created, ny_existed, country_updated
    for producer_name in producer_list:
        if producer_name in SKIP:
            continue
        n = normalize(producer_name)
        if n in seen_normalized:
            continue  # Skip duplicates within the list
        seen_normalized.add(n)

        # Find existing
        existing = conn.execute(
            "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) = ?", (n,)
        ).fetchone()
        if not existing and len(n) > 6:
            candidates = conn.execute(
                "SELECT producer_id, producer_name, producer_country FROM producers WHERE LOWER(producer_name) LIKE ?",
                (n[:20] + "%",)
            ).fetchall()
            for cand in candidates:
                cn = normalize(cand[1])
                words_a = set(n.split())
                words_b = set(cn.split())
                common = len(words_a & words_b)
                total = max(len(words_a), len(words_b))
                if total > 0 and common / total >= 0.5:
                    existing = cand
                    break

        if existing:
            producer_id = existing[0]
            if not existing[2] and country:
                conn.execute("UPDATE producers SET producer_country=?, updated_at=datetime('now') WHERE producer_id=?",
                             (country, producer_id))
                country_updated += 1
            updated_list.append(f"{producer_name} -> {existing[1]}")
            print(f"  EXISTING: {producer_name} (matched: {existing[1]})")
        else:
            producer_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO producers (producer_id, producer_name, producer_country) VALUES (?,?,?)",
                (producer_id, producer_name.strip(), country)
            )
            added.append(producer_name)
            print(f"  NEW: {producer_name} ({country})")

        # NY distribution — Kermit Lynch self-distributes
        ny_ex = conn.execute("SELECT dist_id FROM distributions WHERE producer_id=? AND state='NY'", (producer_id,)).fetchone()
        if ny_ex:
            # Update importer link and distributor to Kermit Lynch with high confidence
            conn.execute(
                "UPDATE distributions SET distributor_name=?, importer_id=?, confidence='high', needs_review=0, "
                "source_name='kermit_lynch_manual', last_verified=?, notes=?, updated_at=datetime('now') WHERE dist_id=?",
                ("Kermit Lynch Wine Merchant", importer_id, today,
                 "NY: Kermit Lynch self-distributes. Confirmed from portfolio doc.", ny_ex[0])
            )
            ny_existed += 1
        else:
            conn.execute(
                "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
                "confidence, source_name, last_verified, needs_review, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), producer_id, importer_id, "NY", "Kermit Lynch Wine Merchant", "high",
                 "kermit_lynch_manual", today, 0, "NY: Kermit Lynch self-distributes. Confirmed from portfolio doc.")
            )
            ny_created += 1

        # FL: NO record created — distributor unknown

    conn.commit()

print("\n--- French Producers ---")
process(french_producers, "France")
print("\n--- Italian Producers ---")
process(italian_producers, "Italy")

print(f"\n{'='*60}")
print(f"  KERMIT LYNCH WINE MERCHANT - SUMMARY")
print(f"{'='*60}")
print(f"  Producers processed:  {len(seen_normalized)}")
print(f"  New added:            {len(added)}")
print(f"  Existing matched:     {len(updated_list)}")
print(f"  Country updated:      {country_updated}")
print(f"  NY dists created:     {ny_created}")
print(f"  NY dists updated:     {ny_existed}")
print(f"  FL dists created:     0 (distributor unknown)")

# Spot checks
print(f"\n  Spot check (5 random Kermit Lynch NY records):")
rows = conn.execute(
    "SELECT p.producer_name, p.producer_country, d.distributor_name, d.confidence "
    "FROM distributions d JOIN producers p ON p.producer_id=d.producer_id "
    "WHERE d.importer_id=? AND d.state='NY' ORDER BY RANDOM() LIMIT 5", (importer_id,)
).fetchall()
for r in rows:
    print(f"    {r[0]:40s} {r[1]:8s} NY:{r[2]} ({r[3]})")

# Verify specific names
print(f"\n  Named verification:")
for vname in ["Domaine Tempier", "Domaine Coche-Dury", "Giuseppe Quintarelli", "Jean Foillard", "Domaine Clape"]:
    row = conn.execute(
        "SELECT p.producer_name, p.producer_country, i.importer_name, "
        "f.distributor_name as fl, f.confidence as flc, n.distributor_name as ny, n.confidence as nyc "
        "FROM producers p "
        "LEFT JOIN distributions f ON f.producer_id=p.producer_id AND f.state='FL' "
        "LEFT JOIN distributions n ON n.producer_id=p.producer_id AND n.state='NY' "
        "LEFT JOIN importers i ON i.importer_id=COALESCE(n.importer_id, f.importer_id) "
        "WHERE LOWER(p.producer_name) = LOWER(?)", (vname,)
    ).fetchone()
    if row:
        fl_info = f"{row[3]}({row[4]})" if row[3] else "None"
        ny_info = f"{row[5]}({row[6]})" if row[5] else "None"
        print(f"    {row[0]:35s} {row[1]:8s} Imp:{row[2] or '?':30s} FL:{fl_info:20s} NY:{ny_info}")
    else:
        print(f"    {vname}: NOT FOUND")

total = conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0]
print(f"\n  Total DB producers: {total:,}")
conn.close()
