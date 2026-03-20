# Data Sources — Priority Queue

The agent works through this list top to bottom. Each source has a `source_id`, priority tier, expected yield, and status. Mark `[DONE]` when exhausted. Mark `[PARTIAL]` if scraped but not fully complete.

---

## TIER 1 — National Importers (Highest yield per effort)

Each importer represents a portfolio of 40–300 producers. Cracking one = batch insert. Start here.

| source_id | Name | URL | FL distributor | NY distributor | Status | Notes |
|---|---|---|---|---|---|---|
| `pasternak` | Pasternak Wine Imports | https://www.pasternakwine.com/wines | Southern Glazer's | Various | [DONE] | Acquired by Esprit du Vin / Palm Bay International in Jan 2017. Domain parked. Portfolio now under palm_bay. |
| `winebow` | Winebow Group | https://www.winebow.com/our-wines | Winebow FL | Winebow NY | [DONE] | 154 producers scraped 2026-03-19. Self-distributes in FL and NY. Page cap 120 prevents timeout. |
| `skurnik` | Skurnik Wines & Spirits | https://www.skurnik.com/producers | Various | Empire Merchants (NY) | [PARTIAL] | JS-rendered site — generic scraper got 0. Need dedicated scraper. skurnik_ny (distribution page) got 44 producers via scrape_boutique_fl. |
| `frederick_wildman` | Frederick Wildman & Sons | https://www.frederickwildman.com/portfolio | Southern Glazer's | RNDC NY | [PARTIAL] | JS-rendered site — generic scraper got 0. Need dedicated scraper. |
| `palm_bay` | Palm Bay International | https://www.palmbay.com/wines/ | Southern Glazer's FL | Palm Bay NY division | [DONE] | Italy, France, Argentina, NZ, Spain, Chile. 71 producers scraped 2026-03-19. |
| `kermit_lynch` | Kermit Lynch Wine Merchant | https://www.kermitlynch.com/our-wines | Various | Various | [ ] | France and Italy focus |
| `folio` | Folio Fine Wine Partners | https://foliowine.com/our-wines | Southern Glazer's | Breakthru Beverage NY | [PARTIAL] | JS-rendered site — generic scraper got 0. Need dedicated scraper. |
| `vineyard_brands` | Vineyard Brands | https://www.vineyardbrands.com/portfolio | Southern Glazer's | Winebow NY | [PARTIAL] | JS-rendered site — generic scraper got 0. Need dedicated scraper. |
| `martine_saunier` | Martine's Wines | https://martineswines.com/producers | Various | Various | [ ] | Boutique French/European |
| `vias` | Vias Imports | https://viasimports.com/portfolio | Southern Glazer's | Empire/RNDC NY | [ ] | Italian specialist |
| `dalla_terra` | Dalla Terra Winery Direct | https://www.dallaterra.com/producers | Various | Various | [ ] | Italian family estates |
| `indie_wineries` | Indie Wineries | https://www.indiewineries.com | Various | Various | [ ] | |
| `banville_jones` | Banville & Jones Wine Co | https://banvilleandjones.com/portfolio | Various | Various | [ ] | |

---

## TIER 2 — Florida-Specific Distributors

Scrape their producer portfolios directly. These give you confirmed FL distribution per producer.

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `sglazers_fl` | Southern Glazer's FL portfolio | https://www.southernglazers.com/wines | [DONE] | 29 producers added 2026-03-19. Site only shows top portfolio — not full 1,178. |
| `rndc_fl` | RNDC Florida | https://www.rndc-usa.com/brands/wine | [DONE] | 0 extracted — JS-rendered brand grid |
| `breakthru_fl` | Breakthru Beverage FL | https://www.breakthrubev.com/brands | [DONE] | 33 producers added 2026-03-19 via /brands/portfolio/ |
| `winebow_fl` | Winebow FL | https://www.winebow.com/states/florida | [DONE] | 0 extracted — state page has no portfolio grid |
| `florida_fine_wine` | Florida Fine Wine & Spirits | https://floridafinewine.com | [ ] | FL boutique distributor |

---

## TIER 2B — Florida Boutique Distributors

Smaller FL-licensed distributors, often specialising in fine/allocated wines not carried by the majors. Producers found here frequently lack an NY distributor — those records are flagged `needs_review: true` automatically. Scraped via `scrape_boutique_fl()`.

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `fl_wine_co` | Florida Wine Company | https://floridawinecompany.com/ | [DONE] | 60 producers added 2026-03-19 |
| `allocated_wine` | Allocated Wine and Spirits | https://allocatedws.com/ | [DONE] | 148 producers added 2026-03-19 |
| `consortium_wine` | Consortium Wine & Spirits | https://www.consortiumwines.com/ | [DONE] | 14 producers added 2026-03-19 |
| `maverick_bev` | Maverick Beverage Florida | https://www.maverickbev.com/ | [DONE] | 2 producers added 2026-03-19 |
| `cellar_wine` | Cellar Wine Distributors | (no website found) | [DONE] | No website found — skipped |
| `impero_wine` | Impero Wine Distributors South Florida | https://www.imperowinesouthflorida.com/ | [DONE] | Already scraped in prior session |
| `premium_world` | Premium World Wines | https://www.premiumworldwines.com/ | [DONE] | 2 producers added 2026-03-19 |
| `vine_n_ale` | Vine N Ale Distributors | http://www.vinenale.com | [DONE] | 7 producers added 2026-03-19 |
| `coastal_boutique` | Coastal Boutique Wine Distributors LLC | (no website found) | [DONE] | No website found — skipped |
| `ck_french` | CK French Wine Imports LLC | (no website found) | [DONE] | No website found — skipped |
| `centonze` | Centonze Company | (no website found) | [DONE] | No website found — skipped |
| `fl_happy_hours` | Florida Happy Hours Wine Distributors | https://floridahappyhourdistro.com/ | [DONE] | No producer names extractable from site |
| `divino_imports` | Divino Imports & Distributors LLC | https://divinowinesmiami.com/ | [DONE] | No producer names extractable from site |
| `dialect_imports` | Dialect Imports | https://dialectimports.com/ | [DONE] | Already scraped in prior session |
| `df_rosati` | DF Rosati | https://www.dfrosati.com/ | [DONE] | Already scraped in prior session |

---

## TIER 3 — New York-Specific Distributors

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `empire_merchants` | Empire Merchants NY | https://www.empiremerchants.com/portfolio | [DONE] | 17 producers added 2026-03-19 via /portfolio/portfolio/ |
| `rndc_ny` | RNDC New York | https://www.rndc-usa.com/brands/wine | [DONE] | 0 extracted — same JS-rendered site as rndc_fl |
| `breakthru_ny` | Breakthru Beverage NY | https://www.breakthrubev.com/brands | [DONE] | 31 updated (already in DB from FL run) — 0 new |
| `winebow_ny` | Winebow NY | https://www.winebow.com/states/new-york | [DONE] | 0 extracted — state page has no portfolio grid |
| `skurnik_ny` | Skurnik NY (self-distributes) | https://www.skurnik.com/distribution | [DONE] | 44 producers added 2026-03-19 via /distribution/portfolio/ |
| `ipo_wines` | IPO Wines NY & NJ | https://ipowines.com/portfolio | [DONE] | 0 extracted — portfolio requires login |
| `usa_wine_imports` | USA Wine Imports NY | https://www.usawineimports.com | [DONE] | 5 producers added 2026-03-19. Portal login-gated. |

---

## TIER 4 — Federal Registry (TTB COLA)

Systematic but requires cross-referencing. Use for validation and to find importers not yet in the list.

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `ttb_cola` | TTB Public COLA Registry | https://www.ttbonline.gov/colasonline/publicSearchColasBasic.do | [ ] | Search by brand name. Returns importer of record on COLA. Use to validate importer assignments. |

---

## PHASE 6 — Boutique Fine Wine Importers

High-value importers carrying allocated/prestige producers. Scraped directly via dedicated functions to fill the ~720 producers that failed discovery queue lookup.

| source_id | Name | URL | FL distributor | NY distributor | Status | Notes |
|---|---|---|---|---|---|---|
| `kysela` | Kysela Pere et Fils | https://www.kysela.com | Southern Glazer's | Empire Merchants | [DONE] | 388 wine producers added 2026-03-19 via /producers/producer.html (26 non-wine filtered). Correct domain is kysela.com not kyselawine.com. |
| `wine_traditions` | Wine Traditions | https://winetraditions.com | Southern Glazer's | Empire Merchants | [DONE] | 70 producers added 2026-03-19 via /portfolio/?type=wines |
| `polaner` | Polaner Selections | https://www.polanerselections.com | Southern Glazer's | RNDC New York | [DONE] | 316 producers added 2026-03-19 via /producers anchor links |
| `prestige_wine` | Prestige Wine Imports | https://www.prestigewineimports.com | Southern Glazer's | Empire Merchants | [DONE] | 12 brands added 2026-03-19 via /brands/ slug regex |
| `vine_connections` | Vine Connections | https://www.vineconnections.com | Southern Glazer's | Empire Merchants | [DONE] | 18 producers added 2026-03-19 via homepage /{type}-wine/{slug}/ links |
| `wilson_daniels` | Wilson Daniels | https://wilsondaniels.com | Southern Glazer's | Wilson Daniels (self) | [DONE] | 58 producers added 2026-03-19 (DRC, Faiveley, Leflaive, Gosset, etc.). All regional pages return same global portfolio — JS-filtered client-side. |
| `jorge_ordonez` | Jorge Ordonez Selections | https://www.jorgeordonezselections.com | Southern Glazer's | Empire Merchants | [DONE] | 26 Spanish producers added 2026-03-19 via wineries.php. Site is latin-1 encoded. |

---

## TIER 5 — Aggregator / Cross-Reference Sources

Use these to fill gaps, not as primary sources. Lower confidence scores.

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `wine_searcher` | Wine-Searcher producer pages | https://www.wine-searcher.com/find/ | [ ] | Often shows importer in product detail |
| `vivino` | Vivino producer pages | https://www.vivino.com | [ ] | Importer sometimes listed on wine detail pages |
| `beverage_trade` | Beverage Trade Network | https://beveragetradenetwork.com | [ ] | Importer directory |
| `guild_somm` | GuildSomm producer database | https://www.guildsomm.com | [ ] | Trade resource, importer listed |

---

## TIER 6 — Social / Crowdsourced Signals

Mine these for producer names to add to the research queue. Do not use as primary distribution source — use them to surface producers buyers are actively asking about.

| source_id | Name | Target | Status | Notes |
|---|---|---|---|---|
| `ig_fl_buyers` | Instagram FL wine buyer posts | Search: "who imports" + "Florida" + wine | [ ] | Surface new producer names only |
| `ig_ny_buyers` | Instagram NY wine buyer posts | Search: "who distributes" + "New York" + wine | [ ] | Surface new producer names only |
| `linkedin_buyers` | LinkedIn trade posts | Search: importer distributor wine Florida OR "New York" | [ ] | Buyers posting about specific producers |

---

## Coverage Target

The agent should aim for:

- **Phase 1 target**: 500 unique producers with confirmed importer + FL or NY distributor
- **Phase 2 target**: 2,000 producers with both FL AND NY distributor mapped
- **Stretch**: Cross-reference every producer against TTB COLA to validate importer accuracy
