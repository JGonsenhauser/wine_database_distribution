# Data Sources — Priority Queue

**Florida first.** New York is parked until FL routes are high-confidence and contactable. Do not default a Florida distributor to Southern Glazer's or Breakthru from an importer book.

**National-first, then Florida (preferred):** seed the top ~150 US wine importers, scrape their producer books (importer only), then confirm Florida presence against the official ABT brand-registrant extract (`data/raw/fl_brand_registrants.csv`). Command: `python -m wineroutes national-first --seed --crossref`. A `fl_registrant:` tag means they are licensed to put wine into Florida. Do **not** invent a FL distributor from that match — distributor comes from a state book, a brand/PASS record, or an explicit FL where-to-buy page.

**FL-premises TTB list (supplement):** `data/raw/fl_ttb_importers.csv` — smaller Florida-based houses. `python ingest/scrape_fl_importers.py --ingest --discover 40 --scrape 50`.

Mark `[DONE]` only when a source actually yielded records. Yield 0 because of JS/login is `[BLOCKED]`, not `[DONE]`.

Smaller FL houses not yet attached to producers: `data/raw/fl_distributors_unscraped.txt` (from DABT wholesale lists). Prefer wine specialists over beer/spirits-only names. Ingest via the dashboard **Upload** page or `write_candidates`.

The agent works through this list top to bottom. Each source has a `source_id`, priority tier, expected yield, and status. Mark `[DONE]` when exhausted. Mark `[PARTIAL]` if scraped but not fully complete.

---

## TIER 1 — National Importers (Highest yield per effort)

Each importer represents a portfolio of 40–300 producers. Cracking one = batch insert. Start here.

| source_id | Name | URL | FL distributor | NY distributor | Status | Notes |
|---|---|---|---|---|---|---|
| `pasternak` | Pasternak Wine Imports | https://www.pasternakwine.com/wines | Southern Glazer's | Palm Bay International | [PARTIAL] | Domain parked since 2017 acquisition. Wayback Machine never archived the site (always 1747-char error page). TTB COLA connection reset. DDG returned 0 results. Importer record exists in DB with 0 producers — genuinely unrecoverable without manual research. |
| `winebow` | Winebow Group | https://www.winebow.com/our-wines | Winebow FL | Winebow NY | [DONE] | 154 producers scraped 2026-03-19. Self-distributes in FL and NY. Page cap 120 prevents timeout. |
| `skurnik` | Skurnik Wines & Spirits | https://www.skurnik.com/wp-sitemap-posts-producer-{1..3}.xml | Southern Glazer's | Skurnik (self) | [DONE] | 1,835 producers added 2026-03-20 via WP producer sitemap (3 pages × 1000/1000/835 slugs). |
| `frederick_wildman` | Frederick Wildman & Sons | https://www.frederickwildman.com/portfolio | (importer only) | — | [PARTIAL] | Playwright 2026-08-17 recovered the book as **importer-only** (no invented FL SG). Names cleaned of country/region prefixes. |
| `palm_bay` | Palm Bay International | https://www.palmbay.com/wines/ | Southern Glazer's FL | Palm Bay NY division | [DONE] | Italy, France, Argentina, NZ, Spain, Chile. 71 producers scraped 2026-03-19. |
| `kermit_lynch` | Kermit Lynch Wine Merchant | https://www.kermitlynch.com/our-wines | Various | Various | [ ] | France and Italy focus |
| `folio` | Folio Fine Wine Partners | https://foliowine.com/our-wines | (importer only) | — | [PARTIAL] | Playwright 2026-08-17 recovered brands as importer-only. |
| `vineyard_brands` | Vineyard Brands | https://www.vineyardbrands.com/portfolio | (importer only) | — | [PARTIAL] | Playwright 2026-08-17 recovered listing as importer-only. |
| `martine_saunier` | Martine's Wines | https://martineswines.com/producers | Various | Various | [ ] | Boutique French/European |
| `vias` | Vias Imports | https://viasimports.com/portfolio | (importer only) | — | [BLOCKED] | Playwright 2026-08-17 still 0. See Phase 7 row. |
| `dalla_terra` | Dalla Terra Winery Direct | https://www.dallaterra.com/producers | Various | Various | [ ] | Italian family estates |
| `indie_wineries` | Indie Wineries | https://www.indiewineries.com | Various | Various | [ ] | |
| `banville_jones` | Banville & Jones Wine Co | https://banvilleandjones.com/portfolio | Various | Various | [ ] | |

---

## PHASE 7 — New National Importers (added 2026-03-20)

| source_id | Name | URL | FL distributor | NY distributor | Status | Notes |
|---|---|---|---|---|---|---|
| `louis_dressner` | Louis/Dressner Selections | https://www.louisdressner.com/producers | Southern Glazer's | Empire Merchants | [DONE] | 139 producers added 2026-03-20 via /producers anchor links. |
| `broadbent` | Broadbent Selections | https://broadbent.com/our-wines-producers/?result_type=producer | Southern Glazer's | Empire Merchants | [DONE] | 44 producers added 2026-03-20 via h2 headings on portfolio page. |
| `eric_solomon` | Eric Solomon / European Cellars | https://www.europeancellars.com/producers/ | Southern Glazer's | Skurnik Wines & Spirits | [DONE] | 40 producers added 2026-03-20 via /producer/{slug}/ anchor links. Anchor text has trailing "Region, Country" stripped. |
| `quintessential` | Quintessential Wines | https://www.quintessentialwines.com/wineries/ | Southern Glazer's | RNDC New York | [DONE] | 56 producers added 2026-03-20 via /wineries/{country}/{slug}/ anchor links. |
| `north_berkeley` | North Berkeley Imports | https://www.northberkeleyimports.com/wordpress/wine-portfolio/ | Southern Glazer's | Empire Merchants | [DONE] | 124 producers added 2026-03-20 via /project/{slug}/ anchor links. |
| `winesellers` | Winesellers Ltd | https://www.winesellersltd.com/portfolio/ | Southern Glazer's | Empire Merchants | [DONE] | 57 brands added 2026-03-20 via /brand/{slug}/ hrefs on /portfolio/. |
| `kobrand` | Kobrand Corporation | https://www.kobrandwineandspirits.com/wp-sitemap-posts-brand-page-1.xml | Southern Glazer's | Breakthru Beverage New York | [DONE] | 68 wine brands added 2026-03-20 via WP brand-page sitemap (17 spirits slugs filtered). |
| `deutsch` | Deutsch Family Wine & Spirits | https://www.deutschfamily.com/our-brands/ | Southern Glazer's | Southern Glazer's | [DONE] | 21 brands added 2026-03-20 via h3 headings (Josh Cellars, yellow tail, Fleurs De Prairie, Barone Fini, etc.). |
| `t_edward` | T. Edward Wines & Spirits | https://www.tedwardwines.com/products.json | Southern Glazer's | Empire Merchants | [DONE] | 164 producers added 2026-03-20 via Shopify products.json vendor field (648 products → 170 raw vendors → 164 after legal entity filter). |
| `rosenthal` | Rosenthal Wine Merchant | https://www.rosenthalwine.com/ | Southern Glazer's | Empire Merchants | [PARTIAL] | SSL connection timeout on all attempts including verify=False. Site unreachable. |
| `weygandt` | Weygandt-Metzler | https://www.weygandt.com/ | Southern Glazer's | Weygandt-Metzler | [PARTIAL] | Site shows "Launching Soon" — no portfolio accessible. |
| `martines` | Martine's Wines | https://martineswines.com/producers | Southern Glazer's | Skurnik Wines & Spirits | [PARTIAL] | SSLv3 handshake failure on all attempts — old TLS not supported by Python 3.14. Try with curl or downgraded TLS. |
| `vias` | Vias Imports | https://viasimports.com/portfolio | (importer only) | — | [BLOCKED] | Playwright 2026-08-17 still 0 (SPA/TLS). Do not mark DONE. |
| `dalla_terra` | Dalla Terra Winery Direct | https://www.dallaterra.com/producers | Southern Glazer's | Winebow | [PARTIAL] | All URLs return 4073-char placeholder page (site under construction). |
| `empson` | Empson USA | https://empsonusa.com/ | (importer only) | — | [PARTIAL] | Playwright 2026-08-17 recovered portfolio as importer-only. |
| `banfi` | Banfi Vintners | https://www.banfivintners.com/ | Southern Glazer's | Empire Merchants | [PARTIAL] | Site appears hijacked with Indonesian spam content. |
| `terlato` | Terlato Wines International | https://www.terlatowines.com/ | Southern Glazer's | RNDC New York | [PARTIAL] | 403 Forbidden on all attempts. |
| `stacole` | Stacole Fine Wines | https://www.stacole.com/ | Stacole Fine Wines | Unknown | [PARTIAL] | Domain appears hijacked with unrelated content. |
| `prestige_bev` | Prestige Beverage Group | https://www.prestigebeverage.com/ | Various | Various | [PARTIAL] | Site shows news/events only — no producer portfolio accessible on any path. |
| `billington` | Billington Wines | https://www.billingtonwines.com/ | (importer only) | — | [BLOCKED] | Playwright 2026-08-17 still 0. |
| `vintage_point` | Vintage Point | https://www.vintagepoint.com/ | Southern Glazer's | Empire Merchants | [PARTIAL] | SSL connection timeout on all attempts. |
| `haus_alpenz` | Haus Alpenz | https://www.hausalpenz.com/ | Southern Glazer's | Empire Merchants | [PARTIAL] | Redirects to alpenz.com which loops (301→301→...). |
| `fruit_of_vines` | Fruit of the Vines | https://fruitofthevines.com/ | Various | Various | [PARTIAL] | SSL connection timeout on all attempts. |
| `neal_rosenthal` | Neal Rosenthal Selections | https://www.madebyhand.net/ | Southern Glazer's | Empire Merchants | [PARTIAL] | All URLs return 114 chars (JS-only SPA). |

---

## TIER 2 — Florida-Specific Distributors

Scrape their producer portfolios directly. These give you confirmed FL distribution per producer.

| source_id | Name | URL | Status | Notes |
|---|---|---|---|---|
| `sglazers_fl` | Southern Glazer's FL portfolio | https://www.southernglazers.com/wines | [BLOCKED] | Public site is a tiny slice. All previous FL SG rows were importer defaults and were nulled 2026-08-17. |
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
