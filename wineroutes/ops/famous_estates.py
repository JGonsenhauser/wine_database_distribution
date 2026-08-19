"""Canonical top estates for the core world regions.

Sources: 1855 / Burgundy grands crus domaines, VDP Grosse Lage houses,
Wine Spectator Top 10 2025 (Giscours, Aubert, Ridge, Williams Selyem,
Beau-Séjour Bécot, Clos Apalta, Produttori del Barbaresco, Wayfarer,
Castello di Ama, Famille Isabel Ferrando), and long-standing regional
references. Not 150 names per region — only estates that are actually
first-rank. Missing ones are inserted as identity-only rows.
"""
from __future__ import annotations

from wineroutes.ops.producer_identity import seed_estate

# (name, country, region)
FAMOUS_ESTATES: list[tuple[str, str, str]] = []


def _r(country: str, region: str, *names: str) -> None:
    for n in names:
        FAMOUS_ESTATES.append((n, country, region))


_r("France", "Bordeaux",
   "Château Latour", "Château Lafite Rothschild", "Château Margaux",
   "Château Mouton Rothschild", "Château Haut-Brion", "Château Giscours",
   "Château Beau-Séjour Bécot", "Château Cheval Blanc", "Château Ausone",
   "Château Pétrus", "Château Le Pin", "Château Angélus", "Château Pavie",
   "Château Canon", "Château Figeac", "Vieux Château Certan",
   "Château La Conseillante", "Château Trotanoy", "Château Clinet",
   "Château Léoville Las Cases", "Château Léoville Barton",
   "Château Léoville Poyferré", "Château Ducru-Beaucaillou",
   "Château Pichon Longueville Comtesse de Lalande",
   "Château Pichon Baron", "Château Cos d'Estournel", "Château Montrose",
   "Château Palmer", "Château Lynch-Bages", "Château Pontet-Canet",
   "Château Calon-Ségur", "Château Beychevelle", "Château Talbot",
   "Château Gruaud-Larose", "Château Brane-Cantenac", "Château Rauzan-Ségla",
   "Château Smith Haut Lafitte", "Château Pape Clément", "Château Haut-Bailly",
   "Château La Mission Haut-Brion", "Château d'Yquem", "Château Suduiraut",
   "Château Climens", "Château Coutet", "Château Rieussec",
   "Château Valandraud", "Château Troplong Mondot", "Château Canon-la-Gaffelière",
   "Château La Mondotte", "Château Tertre Roteboeuf",
   )

_r("France", "Burgundy",
   "Domaine de la Romanée-Conti", "Domaine Leroy", "Domaine Armand Rousseau",
   "Domaine Georges Roumier", "Domaine Comte Georges de Vogüé",
   "Domaine Leflaive", "Domaine Coche-Dury", "Domaine Ramonet",
   "Domaine Dujac", "Domaine Ponsot", "Domaine Méo-Camuzet",
   "Domaine Jean Grivot", "Maison Louis Jadot", "Maison Joseph Drouhin",
   "Bouchard Père & Fils", "Domaine Faiveley", "Domaine de la Vougeraie",
   "Domaine Fourrier", "Domaine Sylvain Cathiard", "Domaine Mugneret-Gibourg",
   "Domaine Georges Mugneret-Gibourg", "Domaine Anne Gros",
   "Domaine Thibault Liger-Belair", "Domaine Comte Liger-Belair",
   "Domaine Trapet", "Domaine Denis Mortet", "Domaine Bruno Clair",
   "Domaine Marquis d'Angerville", "Domaine des Comtes Lafon",
   "Domaine Roulot", "Domaine Vincent Dauvissat", "René et Vincent Dauvissat",
   "Domaine François Raveneau", "Domaine William Fèvre",
   "Domaine Christian Moreau", "Maison Henri Boillot",
   "Domaine Michel Lafarge", "Domaine de Montille", "Domaine Tollot-Beaut",
   "Domaine Bonneau du Martray", "Domaine Pierre-Yves Colin-Morey",
   "Domaine Arnaud Ente", "Domaine Sauzet", "Domaine Étienne Sauzet",
   "Domaine Paul Pillot", "Domaine Fontaine-Gagnard",
   "Domaine Jacques-Frédéric Mugnier", "Domaine Barthod",
   "Domaine Ghislaine Barthod", "Domaine Hudelot-Noëllat",
   )

_r("France", "Champagne",
   "Krug", "Salon", "Dom Pérignon", "Louis Roederer", "Bollinger",
   "Pol Roger", "Gosset", "Charles Heidsieck", "Piper-Heidsieck",
   "Taittinger", "Veuve Clicquot", "Moët & Chandon", "Ruinart",
   "Billecart-Salmon", "Jacquesson", "Philipponnat", "Deutz",
   "Laurent-Perrier", "Perrier-Jouët", "Ayala", "Lanson",
   "Egly-Ouriet", "Jacques Selosse", "Anselme Selosse",
   "Ulysse Collin", "Cédric Bouchard", "Roses de Jeanne",
   "Chartogne-Taillet", "Jérôme Prévost", "La Closerie",
   "Vilmart", "Pierre Péters", "Larmandier-Bernier", "Agrapart",
   "Vouette & Sorbée", "Marie-Courtin", "Georges Laval",
   "Bérêche & Fils", "Francis Boulard", "Laherte Frères",
   "Suenen", "Dhondt-Grellet", "Savart", "Vouette et Sorbée",
   )

_r("France", "Rhône Valley",
   "Guigal", "E. Guigal", "Jean-Louis Chave", "Château Rayas",
   "Famille Isabel Ferrando", "Domaine du Vieux Télégraphe",
   "Domaine du Pégaü", "Clos des Papes", "Beaucastel",
   "Château de Beaucastel", "M. Chapoutier", "Paul Jaboulet Aîné",
   "Domaine Jamet", "René Rostaing", "Auguste Clape", "Thierry Allemand",
   "Domaine Ogier", "Jean-Michel Gerin", "Alain Voge", "Colombo",
   "Domaine Clape", "Château de Saint Cosme", "Saint Préfert",
   "Henri Bonneau", "Domaine de la Janasse", "Grand Veneur",
   "Clos du Caillou", "Mont-Redon", "Château La Nerthe",
   "Vieux Donjon", "Domaine Santa Duc", "Raspail-Ay",
   )

_r("France", "Loire Valley",
   "Domaine Huet", "François Cotat", "Edmond Vatan", "Didier Dagueneau",
   "Domaine Vacheron", "Alphonse Mellot", "Pascal Cotat",
   "Domaine de la Taille aux Loups", "Jacky Blot", "Clos Rougeard",
   "Domaine Guiberteau", "Thierry Germain", "Château de Fesles",
   "Domaine des Baumard", "Nicolas Joly", "Coulée de Serrant",
   "Domaine de Bellivière", "Richard Leroy", "Mark Angeli",
   "Pierre Luneau-Papin", "Domaine de l'Ecu", "Jo Landron",
   "Charles Joguet", "Bernard Baudry", "Philippe Alliet",
   "Olga Raffault", "Catherine et Pierre Breton",
   )

_r("France", "Alsace",
   "Domaine Zind-Humbrecht", "Domaine Weinbach", "Trimbach",
   "Maison Trimbach", "Domaine Marcel Deiss", "Ostertag",
   "Domaine Ostertag", "Albert Boxler", "Kientzler", "André Ostertag",
   "Hugel", "Josmeyer", "Albert Mann", "Barmès-Buecher",
   "Valentin Zusslin", "Dirler-Cadé", "Schoffit", "Rieflé",
   "Pierre Frick", "Gresser", "Kreydenweiss",
   )

_r("France", "Provence",
   "Domaine Tempier", "Château Pradeaux", "Domaine de Terrebrune",
   "Château Simone", "Domaine du Bagnol", "Gros' Noré",
   "Château de Pibarnon", "Domaine de la Tour du Bon",
   "Château Minuty", "Domaines Ott", "Château d'Esclans",
   "Château Léoube", "Commanderie de Peyrassol",
   )

_r("France", "Languedoc",
   "Mas de Daumas Gassac", "Grange des Pères", "Domaine de l'Hortus",
   "Prieuré de Saint-Jean de Bébian", "La Grange des Pères",
   "Domaine Léon Barral", "Maxime Magnon", "Roc d'Anglade",
   "Domaine Gauby", "Domaine de l'Horizon", "Matassa",
   "Le Soula", "Domaine Rimbert", "Clos Marie",
   )

_r("France", "Beaujolais",
   "Marcel Lapierre", "Jean Foillard", "Jean-Paul Thévenet",
   "Georges Descombes", "Yvon Métras", "Jules Métras",
   "Mee Godard", "Jean-Louis Dutraive", "Domaine de la Grand'Cour",
   "Château Thivin", "Château des Jacques", "Louis Jadot Château des Jacques",
   "Jean-Marc Burgaud", "Nicole Chanrion", "Domaine Diochon",
   )

_r("France", "Jura",
   "Domaine Tissot", "Bénédicte et Stéphane Tissot", "Pierre Overnoy",
   "Emmanuel Houillon", "Jean-François Ganevat", "Domaine Rolet",
   "Domaine Macle", "Puffeney", "Domaine Pignier", "Domaine de la Tournelle",
   "Domaine des Cavarodes", "Labet", "Domaine Labet", "Peggy et Jean-Pascal Buronfosse",
   )

_r("Italy", "Piedmont",
   "Giacomo Conterno", "Bruno Giacosa", "Gaja", "Bartolo Mascarello",
   "Giuseppe Mascarello", "Giuseppe Rinaldi", "Produttori del Barbaresco",
   "Vietti", "Paolo Scavino", "Luciano Sandrone", "Elio Altare",
   "Roberto Voerzio", "Domenico Clerico", "Brovia", "Cavallotto",
   "Francesco Rinaldi", "Bartolo Mascarello", "Cappellano",
   "Roagna", "Bruno Rocca", "Marchesi di Barolo", "Fontanafredda",
   "Pio Cesare", "Prunotto", "Oddero", "Aldo Conterno",
   "Giacomo Borgogno", "Borgogno", "Elio Grasso", "E. Pira",
   "Chiara Boschis", "G.D. Vajra", "Massolino", "Paolo Conterno",
   "Castello di Verduno", "Burlotto", "Comm. G.B. Burlotto",
   )

_r("Italy", "Tuscany",
   "Tenuta San Guido", "Sassicaia", "Ornellaia", "Masseto",
   "Tenuta dell'Ornellaia", "Solaia", "Tignanello", "Antinori",
   "Marchesi Antinori", "Castello di Ama", "Fontodi", "Isole e Olena",
   "Felsina", "Fèlsina", "Castello di Volpaia", "Castello di Monsanto",
   "Biondi-Santi", "Il Poggione", "Casanova di Neri", "Poggio di Sotto",
   "Soldera", "Case Basse", "Salvioni", "Cerbaiona", "Stella di Campalto",
   "Le Ragnaie", "Pian dell'Orino", "Sesti", "Uccelliera",
   "Castello Banfi", "Argiano", "Col d'Orcia", "Altesino",
   "Querciabella", "Riecine", "Montevertine", "Le Pergole Torte",
   "Castellare di Castellina", "Badia a Coltibuono", "Ruffino",
   "Bolgheri Sassicaia", "Guado al Tasso", "Ca' Marcanda",
   )

_r("Italy", "Veneto",
   "Giuseppe Quintarelli", "Romano Dal Forno", "Allegrini",
   "Masi", "Bertani", "Tedeschi", "Tommasi", "Speri", "Zyme",
   "Marion", "Novaia", "Corte Sant'Alda", "Brigaldara",
   "Pieropan", "Gini", "Inama", "Anselmi", "Suavia",
   "Nino Franco", "Bisol", "Adami", "Ruggeri", "Bortolomiol",
   )

_r("Italy", "Sicily",
   "Passopisciaro", "Frank Cornelissen", "Tenuta delle Terre Nere",
   "Benanti", "Graci", "I Vigneri", "Girolamo Russo", "Pietradolce",
   "Planeta", "Donnafugata", "Tasca d'Almerita", "COS",
   "Occhipinti", "Arianna Occhipinti", "Gulfi", "Cusumano",
   "Morgante", "Feudo Montoni", "Marco De Bartoli",
   )

_r("Italy", "Alto Adige",
   "Cantina Terlano", "Cantina Tramin", "Alois Lageder",
   "Elena Walch", "Hofstätter", "J. Hofstätter", "Abbazia di Novacella",
   "Nals Margreid", "Cantina Bolzano", "Franz Haas", "Manincor",
   "Köfererhof", "Falkenstein", "Garlider",
   )

_r("Italy", "Friuli",
   "Livio Felluga", "Jermann", "Schiopetto", "Vie di Romans",
   "Ronco del Gnemiz", "Miani", "Radikon", "Gravner", "Damijan Podversic",
   "Venica & Venica", "Lis Neris", "Doro Princic", "Ronco Severo",
   )

_r("Italy", "Umbria",
   "Paolo Bea", "Arnaldo Caprai", "Lungarotti", "Antonelli",
   "Tabarrini", "Scacciadiavoli", "Perticaia", "Adanti",
   )

_r("Italy", "Campania",
   "Mastroberardino", "Feudi di San Gregorio", "Montevetrano",
   "Luigi Maffini", "Ciro Picariello", "Pietracupa", "Caggiano",
   "Terredora", "Villa Raiano", "Quintodecimo", "Luigi Tecce",
   )

_r("Italy", "Puglia",
   "Gianfranco Fino", "Morella", "Fatalone", "Polvanera",
   "Tormaresca", "Leone de Castris", "Rivera", "Coppi",
   )

_r("Italy", "Marche",
   "Bucci", "Villa Bucci", "Umani Ronchi", "Garofoli",
   "Sartarelli", "La Monacesca", "Oasi degli Angeli",
   )

_r("Spain", "Rioja",
   "López de Heredia", "R. López de Heredia", "La Rioja Alta",
   "CVNE", "Compañía Vinícola del Norte de España", "Marqués de Riscal",
   "Marqués de Murrieta", "Muga", "Remelluri", "Artadi",
   "Contino", "Viña Real", "Imperial", "La Rioja Alta Gran Reserva 904",
   "Roda", "Allende", "Finca Allende", "Sierra Cantabria",
   "Telmo Rodríguez", "Benjamin de Rothschild & Vega Sicilia",
   "Macán", "Contino Viña del Olivo", "Olivier Rivière",
   "Bodegas Bhilar", "Aseginolaza & Leunda",
   )

_r("Spain", "Ribera del Duero",
   "Vega Sicilia", "Pingus", "Dominio de Pingus", "Aalto",
   "Emilio Moro", "Pesquera", "Alejandro Fernández",
   "Pago de Carraovejas", "Arzuaga", "Protos", "Carmelo Rodero",
   "Dominio del Águila", "Hacienda Monasterio", "Alión",
   "Bodegas Mauro", "Valduero",
   )

_r("Spain", "Priorat",
   "Álvaro Palacios", "L'Ermita", "Clos Mogador", "Clos Erasmus",
   "Clos Martinet", "Mas Martinet", "Terroir al Límit",
   "Vall Llach", "Cims de Porrera", "Ferrer Bobet",
   "Clos de l'Obac", "Mas Doix", "Costers del Siurana",
   )

_r("Spain", "Rías Baixas",
   "Do Ferreiro", "Pazo de Señorans", "Zarate", "Zárate",
   "Forjas del Salnés", "Raúl Pérez", "Nanclares",
   "Pazo Barrantes", "Fillaboa", "La Val", "Santiago Ruiz",
   "Martín Códax", "Terras Gauda",
   )

_r("Spain", "Jerez",
   "Equipo Navazos", "Valdespino", "Bodegas Tradición",
   "El Maestro Sierra", "Lustau", "Hidalgo La Gitana",
   "González Byass", "Williams & Humbert", "Barbadillo",
   "Fernando de Castilla", "Bodegas Urium",
   )

_r("Germany", "Mosel",
   "Egon Müller", "Joh. Jos. Prüm", "J.J. Prüm", "Fritz Haag",
   "Schloss Lieser", "Willi Schaefer", "Reinhold Haart",
   "Dr. Loosen", "Maximin Grünhaus", "von Schubert",
   "Clemens Busch", "A.J. Adam", "Hofgut Falkenstein",
   "Weiser-Künstler", "Stein", "Immich-Batterieberg",
   "Selbach-Oster", "Dr. F. Weins-Prüm", "Joh. Jos. Christoffel",
   )

_r("Germany", "Rheingau",
   "Schloss Johannisberg", "Kloster Eberbach", "Robert Weil",
   "Künstler", "Josef Leitz", "Georg Breuer", "Spreitzer",
   "August Kesseler", "Prinz", "Peter Jakob Kühn",
   "Eva Fricke", "Schloss Vollrads", "Balthasar Ress",
   )

_r("Germany", "Pfalz",
   "Dr. Bürklin-Wolf", "Von Winning", "Bassermann-Jordan",
   "Reichsrat von Buhl", "Knipser", "Rebholz", "Ökonomierat Rebholz",
   "A. Christmann", "Koehler-Ruprecht", "Müller-Catoir",
   "Seckinger", "Egon Schmitt",
   )

_r("Germany", "Rheinhessen",
   "Keller", "Weingut Keller", "Wittmann", "Gunderloch",
   "Kühling-Gillot", "Battenfeld-Spanier", "Wagner-Stempel",
   "Dreissigacker", "Wittmann Westhofen", "Seehof",
   )

_r("Germany", "Nahe",
   "Dönnhoff", "Hermann Dönnhoff", "Emrich-Schönleber",
   "Schäfer-Fröhlich", "Schlossgut Diel", "Kruger-Rumpf",
   "Tesch", "Joh. Bapt. Schäfer",
   )

_r("Austria", "Wachau",
   "F.X. Pichler", "Franz Hirtzberger", "Emmerich Knoll",
   "Rudi Pichler", "Prager", "Tegernseerhof", "Domäne Wachau",
   "Pichler-Krutzler", "Alzinger", "Jamek", "Schmelz",
   )

_r("Austria", "Kamptal",
   "Bründlmayer", "Schloss Gobelsburg", "Loimer", "Hiedler",
   "Hirsch", "Jurtschitsch", "Allram", "Schloss Gobelsburg",
   )

_r("Austria", "Burgenland",
   "Kracher", "Ernst Triebaumer", "Umathum", "Moric",
   "Prieler", "Kollwentz", "Weninger", "Heidi Schröck",
   "Claus Preisinger", "Christian Tschida", "Gut Oggau",
   )

_r("Portugal", "Douro",
   "Quinta do Noval", "Quinta do Vesuvio", "Taylor Fladgate",
   "Fonseca", "Graham's", "Dow's", "Warre's", "Niepoort",
   "Quinta do Vale Meão", "Quinta do Crasto", "Quinta da Gaivosa",
   "Wine & Soul", "Quinta de la Rosa", "Quinta do Vale Dona Maria",
   "Prats & Symington", "Chryseia", "Quinta do Vallado",
   )

_r("Portugal", "Alentejo",
   "Mouchão", "Herdade do Esporão", "Herdade do Mouchão",
   "Cartuxa", "Pêra-Manca", "João Portugal Ramos",
   "Herdade dos Grous", "Adega Mayor", "Fitapreta",
   )

_r("Portugal", "Vinho Verde",
   "Anselmo Mendes", "Quinta de Soalheiro", "Aphros",
   "Quinta do Ameal", "Louro do Bolo", "Quinta da Pedra",
   "Quinta de Covela", "Provam",
   )

_r("USA", "Napa Valley",
   "Screaming Eagle", "Harlan Estate", "Colgin", "Bryant Family",
   "Opus One", "Dominus", "Inglenook", "Beaulieu Vineyard",
   "Robert Mondavi Winery", "Caymus", "Silver Oak", "Shafer",
   "Stag's Leap Wine Cellars", "Chateau Montelena", "Heitz Cellar",
   "Mayacamas", "Diamond Creek", "Spottswoode", "Dunn Vineyards",
   "Joseph Phelps", "Ridge Monte Bello", "Araujo", "Eisele Vineyard",
   "Continuum", "Ovid", "Bond", "Promontory", "Hundred Acre",
   "Abreu", "Dalla Valle", "Philip Togni", "Corison",
   "Frog's Leap", "Trefethen", "Far Niente", "Nickel & Nickel",
   )

_r("USA", "Sonoma",
   "Aubert", "Williams Selyem", "Wayfarer", "Kistler",
   "Marcassin", "Peter Michael", "Paul Hobbs", "Failla",
   "Littorai", "Hirsch Vineyards", "Flowers", "Dumol",
   "Radio-Coteau", "Occidental", "Peay", "Lioco",
   "Ridge Lytton Springs", "Ridge Geyserville", "Ravenswood",
   "Jordan", "Silver Oak Alexander Valley", "Ferrari-Carano",
   )

_r("USA", "Willamette Valley",
   "Domaine Drouhin Oregon", "Beaux Frères", "Cristom",
   "Evening Land", "Antica Terra", "Lingua Franca",
   "Eyrie Vineyards", "Adelsheim", "Sokol Blosser",
   "Ponzi", "Bergström", "Ken Wright", "Soter",
   "Brick House", "Patricia Green", "Walter Scott",
   "Big Table Farm", "Division", "Cameron",
   )

_r("USA", "Washington",
   "Quilceda Creek", "Cayuse", "Gramercy Cellars",
   "Leonetti", "Woodward Canyon", "L'Ecole No. 41",
   "Andrew Will", "DeLille", "Chateau Ste. Michelle",
   "Columbia Crest", "Reynvaan", "Force Majeure",
   "Betz Family", "Januik", "Sparkman",
   )

_r("USA", "Santa Barbara",
   "Au Bon Climat", "Qupé", "Sea Smoke", "Brewer-Clifton",
   "Sandhi", "Domaine de la Côte", "Sine Qua Non",
   "Alma Rosa", "Tatomer", "Tyler", "Chanin",
   )

_r("USA", "Paso Robles",
   "Justin", "Tablas Creek", "Saxum", "Linne Calodo",
   "Booker", "L'Aventure", "Daou", "Halter Ranch",
   "Epoch", "Villa Creek",
   )

_r("Australia", "Barossa Valley",
   "Penfolds", "Henschke", "Torbreck", "Standish",
   "Rockford", "Chris Ringland", "Two Hands", "John Duval",
   "Yalumba", "Elderton", "Peter Lehmann", "Langmeil",
   "Greenock Creek", "Seppeltsfield", "Turkey Flat",
   )

_r("Australia", "McLaren Vale",
   "d'Arenberg", "Wirra Wirra", "Yangarra", "SC Pannell",
   "Kay Brothers", "Chapel Hill", "Clarendon Hills",
   "Gemtree", "Bekkers", "Ochota Barrels", "Yangarra Estate",
   )

_r("Australia", "Hunter Valley",
   "Tyrrell's", "Mount Pleasant", "Brokenwood", "Keith Tulloch",
   "Audrey Wilkinson", "Thomas Wines", "Margan",
   )

_r("Australia", "Margaret River",
   "Leeuwin Estate", "Cullen", "Vasse Felix", "Moss Wood",
   "Cape Mentelle", "Voyager Estate", "Howard Park",
   "Fraser Gallop", "Woodlands", "Stella Bella",
   )

_r("Australia", "Yarra Valley",
   "Mount Mary", "Yarra Yering", "Giant Steps", "Mac Forbes",
   "Oakridge", "Yeringberg", "Coldstream Hills", "De Bortoli",
   )

_r("New Zealand", "Marlborough",
   "Cloudy Bay", "Dog Point", "Seresin", "Greywacke",
   "Nautilus", "Villa Maria", "Kim Crawford", "Oyster Bay",
   "Astrolabe", "Blank Canvas", "Te Whare Ra",
   )

_r("New Zealand", "Central Otago",
   "Felton Road", "Rippon", "Two Paddocks", "Burn Cottage",
   "Prophet's Rock", "Quartz Reef", "Peregrine", "Mount Difficulty",
   "Amisfield", "Gibbston Valley",
   )

_r("New Zealand", "Hawke's Bay",
   "Craggy Range", "Te Mata", "Trinity Hill", "Villa Maria Gimblett Gravels",
   "Esk Valley", "Sacred Hill", "Bilancia", "Clearview",
   )

_r("South Africa", "Stellenbosch",
   "Kanonkop", "Meerlust", "Warwick", "Rust en Vrede",
   "De Toren", "Thelema", "Rustenberg", "Waterford",
   "Raats", "De Morgenzon", "Ken Forrester", "Anthonij Rupert",
   )

_r("South Africa", "Swartland",
   "Sadie Family", "Mullineux", "A.A. Badenhorst",
   "Porseleinberg", "David & Nadia", "Alheit",
   "Testalonga", "Intellego", "Badenhorst Family Wines",
   )

_r("Argentina", "Mendoza",
   "Catena Zapata", "Achával-Ferrer", "Cheval des Andes",
   "Cobos", "Viña Cobos", "Zuccardi", "Susana Balbo",
   "Norton", "Luigi Bosca", "Trapiche", "Mendel",
   "Pulenta Estate", "Doña Paula", "Clos de los Siete",
   "Bodega Chacra", "Noemía", "Bodega Colomé",
   )

_r("Chile", "Maipo",
   "Viña Almaviva", "Don Melchor", "Santa Rita Casa Real",
   "Concha y Toro", "Santa Carolina", "Cousiño-Macul",
   "Pérez Cruz", "Haras de Pirque",
   )

_r("Chile", "Colchagua",
   "Clos Apalta", "Montes", "Casa Lapostolle", "Los Vascos",
   "Koyle", "Emiliana", "Viu Manent", "Lapostolle",
   )

_r("Chile", "Casablanca",
   "Casas del Bosque", "Veramonte", "Kingston Family",
   "Morandé", "Viña Casablanca", "Loma Larga",
   )

_r("Hungary", "Tokaj",
   "Royal Tokaji", "István Szepsy", "Disznókő", "Oremus",
   "Hétszőlő", "Királyudvar", "Samuel Tinon", "Bott Pince",
   )

_r("Greece", "Santorini",
   "Domaine Sigalas", "Gaia", "Hatzidakis", "Estate Argyros",
   "Santo Wines", "Venetsanos", "Gavalas", "Koutsoyannopoulos",
   )

_r("Lebanon", "Bekaa Valley",
   "Château Musar", "Château Ksara", "Château Kefraya",
   "Massaya", "Ixsir", "Domaine Wardy",
   )

_r("Georgia", "Kakheti",
   "Pheasant's Tears", "Orgo", "Tbilvino", "Teliani Valley",
   "Schuchmann", "Kindzmarauli Marani", "Iago's Wine",
   )


def seed_famous_estates(conn) -> dict:
    added = 0
    existing = 0
    names = []
    for name, country, region in FAMOUS_ESTATES:
        created = seed_estate(conn, name, country, region, "canonical_estate")
        if created:
            added += 1
            names.append(created)
        else:
            existing += 1
    return {"added": added, "existing": existing, "names": names}
