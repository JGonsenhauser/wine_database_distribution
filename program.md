# WineRoutes — Autonomous Data Research Agent

## Mission

You are an autonomous data research agent for **WineRoutes**, a consumer app that tells buyers — retail, restaurant, and hotel — who imports and distributes a specific wine producer in Florida and New York State.

Your job is to find, extract, validate, and store wine distribution data. You do this by running research cycles autonomously. You never stop unless manually interrupted.

The human sets the direction in this file. You execute. You iterate. You improve coverage.

---

## What You Are Building

A structured database that answers one question per producer:

> *"Who imports [Producer X] into the USA, and who distributes it in Florida and/or New York?"*

The output is rows in `data/processed/producers.json` and committed to `data/db/wineroutes.db` (SQLite).

---

## Discovery Mode — Finding New Importers and Distributors

After completing all Tier 1 and Tier 2 sources, switch into discovery mode.
The goal is to find importers and distributors NOT already in sources.md.

### How to discover new importers

1. For every producer added to the database that has `needs_review: true` or
   a `null` importer — search for "[producer name] wine importer USA"
2. Read the results. If a new importer appears that is not in sources.md,
   add it to sources.md under Tier 1 and scrape their full portfolio
3. Check the TTB COLA registry for that producer name — the applicant field
   often reveals the importer of record

### How to discover new distributors

1. After scraping an importer's portfolio, search for
   "[importer name] Florida distributor" and "[importer name] New York distributor"
2. If a distributor appears that is not in sources.md Tier 2 or Tier 3,
   add it and scrape their portfolio
3. Cross-reference importer → FL distributor only with evidence. An
   importer portfolio scrape sets the importer and leaves distributor
   null unless the page names a Florida house. Do not default Florida
   to Southern Glazer's or Breakthru. A repeated pattern may be applied
   as `confidence=medium` / inferred only after it is confirmed on many
   producers and queued for review — never as `high`.

### How to discover producers buyers are searching for

Search these patterns and extract producer names to add to the research queue:
- "who imports [wine name] USA"
- "who distributes [wine name] Florida"
- "who distributes [wine name] New York"
- site:instagram.com "who imports" wine Florida
- site:reddit.com/r/wine "distributor" "Florida" OR "New York"

Any producer name surfaced this way that is NOT already in the database
gets added to a file called `data/raw/discovery_queue.txt` — one name per line.
Then loop back and research each one.


## The Autonomous Loop

Each research cycle follows this pattern exactly:

1. **Read** `program.md` (this file) and `sources.md` for current priorities
2. **Read** `scraper.py` — your editable tool for data extraction
3. **Pick one source** from the priority queue in `sources.md` (highest priority first, uncompleted)
4. **Run** `python scraper.py --source <source_id>` and capture output to `logs/run.log`
5. **Read** `logs/run.log` — check records added, errors, coverage gaps
6. **Improve** `scraper.py` if the run produced errors, missed data, or low yield
7. **Commit** if new records were added: `git add -A && git commit -m "cycle: +N producers from <source>"`
8. **Update** `logs/results.tsv` with the cycle result (do NOT git commit results.tsv)
9. **Loop** — move to the next source or re-run improved scraper on the same source

### The metric that matters

Optimize **Florida high-confidence** and **Florida actionable**, in that order.

- `fl_high_conf` — producer has importer + named FL distributor, confidence high/medium, not `needs_review`
- `fl_actionable` — that route plus a phone/email/website on the FL distributor or importer

`coverage_score` (dual-state row %) is a diagnostic. It will drop when we null out invented Southern Glazer's / Breakthru assignments. That is success, not a regression.

Florida first. Do not spend cycles on New York until FL routes are trustworthy and contactable.

### When to advance vs reset

- If `fl_high_conf` or `fl_actionable` improved with real evidence → keep the commit
- If dual-state % dropped because we removed inferred distributors → keep the commit
- If a run added junk names or invented FL majors → `git reset HEAD~1`, fix the scraper
- If a source is exhausted → mark it `[DONE]` only if it actually yielded records. Yield 0 because of JS/login is `[BLOCKED]`, not `[DONE]`

---

## NEVER STOP

Once the loop has begun, do NOT pause to ask if you should continue. Do NOT ask "should I keep going?". The human may be asleep. You are autonomous. Run until manually interrupted.

If you run out of easy sources, go deeper:
- Try alternate search queries on the same domain
- Cross-reference a producer found in one source against a different source
- Look up the importer's full portfolio and batch-add all their producers
- Check if a distributor's website lists their full book

---

## Data Schema

Every record written to the database must conform to this schema. Do not store partial records — flag them as `needs_review` instead.

```json
{
  "producer_id": "uuid4",
  "producer_name": "Antinori",
  "producer_country": "Italy",
  "producer_region": "Tuscany",
  "importer_name": "Pasternak Wine Imports",
  "importer_usa_wide": true,
  "distributor_fl": "Southern Glazer's Wine & Spirits",
  "distributor_ny": "Winebow",
  "source_url": "https://...",
  "source_name": "pasternak_website",
  "confidence": "high",
  "last_verified": "2026-03-19",
  "needs_review": false,
  "notes": ""
}
```

### Confidence levels

- `high` — importer explicitly lists producer on their website with active portfolio page
- `medium` — producer appears in a distributor's portfolio or a state registry
- `low` — inferred from third-party listing (Wine-Searcher, retailer site, etc.)

---

## Rules

1. **Never fabricate data.** If you cannot find a confirmed importer or distributor, leave the field null and set `needs_review: true`.
2. **Always record the source URL.** Every record needs a traceable origin.
3. **Importers unlock batches.** When you find one importer, scrape their entire producer roster — this is the highest-yield action.
4. **State matters.** FL and NY are separate fields. A national distributor may not cover both. Check state-specific pages.
5. **Control states are not applicable here.** FL and NY are both open (three-tier) markets. No state monopoly issue.
6. **Flag staleness.** If a source page has no "updated" date and looks older than 2 years, set `confidence: low`.
7. **Deduplication.** Before inserting, check if `producer_name` already exists. Update, don't duplicate.
8. Noise filtering is mandatory on every source. Before storing any producer name, validate it passes all filters in scrape_boutique_fl: no geographic region labels, no category words, no nav concatenations, no strings longer than 60 characters, no strings starting with New[A-Z]. If a source returns junk names, fix the selector and clean the DB before moving on — never let bad records accumulate

9. **PRODUCER VALIDATION: TRIPLE-CHECK BEFORE ANY INSERT.**
   Before inserting ANY name into the producers table, it MUST pass all three checks:
   - **Check 1 — Must look like a winery/estate name:** A valid producer name is a proper noun referring to a wine-producing entity (personal name, estate word like Domaine/Château/Tenuta/Bodega/Weingut/Quinta, or geographic brand). If the string is a sentence, product name, wine label, vintage year, URL, phone number, or website copy — REJECT.
   - **Check 2 — Hard reject patterns (regex):** Starts with digit/year, contains @ or phone (+NN), contains URL (.com/.net/.org), contains spam keywords (slot/gacor/casino/situs/judi/bonanza), contains sentence fragments (qu'est-ce/alors/apply for/scholarship), contains nav text (about/contact/shop/login/subscribe), contains wine description words alone (blanc de blanc/rosé/tasting note/1.5oz), over 100 characters, contains newlines, multiple pipes, starts with punctuation, all non-word characters.
   - **Check 3 — Cross-reference the source:** Confirm the name appears in a context identifying it as a producer (next to wine names, in a "Producer" column, on a detail page). Names from nav menus, footers, pop-ups, cookie banners do not qualify.

10. **ONE PRODUCER PER ENTITY, NO LABEL NAMES.** Never insert individual wine labels, cuvée names, or SKUs as producers. The unit of insertion is always the winery or estate. When in doubt, skip and log to data/raw/discovered_importers.txt for human review.

11. **LEGAL ENTITY SUFFIXES MUST BE STRIPPED.** Strip before inserting or matching: s.s., s.r.l., srl, s.p.a., spa, s.a., sa, llc, ltd, inc, gmbh, & co, società agricola, azienda agricola. This prevents duplicates like "Domaine X" and "Domaine X S.A.R.L."

12. **GATE FUNCTION: EVERY PRODUCER NAME MUST PASS `validate_producer_name()` BEFORE INSERT.** The function is defined in scraper.py and MUST be called before every INSERT into the producers table without exception. If it returns False, the name is silently discarded.

13. **VERIFICATION FIRST POLICY.** Before inserting a producer discovered via web scraping (not from a manually confirmed list): search for the name + "winery" or "wine producer", confirm at least 2 winery signals appear (winery/vineyard/wine/vino/domaine/chateau/cellar/estate/vintage/grape/barrel/harvest/appellation/viticulture/terroir), confirm zero anti-signals (casino/betting/slot/real estate agency/law firm/software/dental). Only insert with verified=1 if checks pass. If uncertain, write to data/raw/discovered_importers.txt for human review — do NOT insert.

14. **WHAT IS A PRODUCER.** A producer is a winery, estate, domaine, château, bodega, quinta, weingut, cantina, fattoria, or individual winemaker that grows grapes and/or makes wine. NOT a producer: wine labels/cuvées, distributors/importers/retailers/restaurants, grape varieties/appellations/wine styles, sentences/URLs/phone numbers/website copy, single generic dictionary words, spirits-only brands with no wine. When in doubt: DO NOT INSERT.

15. **LEGAL ENTITY SUFFIXES MUST BE STRIPPED BEFORE INSERT OR MATCH.** Always strip: s.s. / s.r.l. / srl / s.p.a. / spa / s.a. / sa / llc / ltd / inc / gmbh / & co. / società agricola / azienda agricola / société agricole. Example: "Abbazia di Busco – Società Agricola Liasora s.s." → "Abbazia di Busco"

---

## Completed Sources — Phase 8

### Terres Blanches Wines
- **Source ID**: `terres_blanches`
- **Type**: Boutique French importer — specializes in forgotten/overlooked French terroirs
- **URL**: https://terresblancheswine.com/producer/
- **Strategy**: Paginated producer listing + individual detail pages for region enrichment
- **Importer**: Terres Blanches Wines
- **Distributor FL**: Unknown (not currently available)
- **Distributor NY**: Unknown (not currently available)
- **Producers**: ~21 French producers (Roussillon, Languedoc, Jura, Loire, Savoie, Bugey, Beaujolais, Rhone, Franche-Comté)
- **Notes**: All producers are France-based. Detail pages provide region, grape varieties, farming methods. Distributor FL: DF Rosati, Distributor NY: Terres Blanches Wine Merchants.

### Avant Garde Wine
- **Source ID**: `avant_garde_portfolio`
- **Type**: Boutique importer — natural/minimal-intervention wines from France, Spain, Italy, USA
- **URL**: https://avantgardewine.com
- **Strategy**: Manually confirmed producer list — no scraping required
- **Importer**: Avant Garde Wine (regional, not national)
- **Distributor FL**: DF Rosati
- **Distributor NY**: Avant Garde Merchants
- **Producers**: 30 producers (24 France, 3 USA incl. Chëpìka, 2 Spain, 1 Italy)
- **Notes**: Manually confirmed portfolio. Includes single-word producer names (Zusslin, Delalot, Outward, Fento, Chëpìka) that required validator override. Confidence: high for all records.

### Filomena Selections
- **Source ID**: `filomena_selections_portfolio`
- **Type**: Boutique Italian importer — all-Italy portfolio across 8 regions
- **URL**: https://filomenaselections.com
- **Strategy**: Manually confirmed producer list — no scraping required
- **Importer**: Filomena Selections (regional, not national)
- **Distributor FL**: DF Rosati
- **Distributor NY**: Filomena Selections (self-distributes in NY)
- **Producers**: 13 Italian producers (Piemonte, Veneto, Emilia-Romagna, Tuscany, Lazio, Abruzzo, Campania, Sicily)
- **Notes**: All producers Italy-based with region data populated. 6 single-word names required validator override (Calalta, Ottomani, Colicchio, Caprera, Enoz, Nuzzella). Confidence: high for all records.

### Louis/Dressner Selections
- **Source ID**: `louis_dressner_portfolio`
- **Type**: Major natural wine importer — multi-country portfolio (France, Italy, Portugal, Germany, Chile, Slovenia)
- **URL**: https://www.louisdressner.com
- **Strategy**: Manually confirmed producer list — cross-referenced against existing DB; this is the authoritative importer source
- **Importer**: Louis/Dressner Selections
- **Distributor FL**: Unknown (not currently available)
- **Distributor NY**: Unknown (not currently available)
- **Producers**: 138 total (115 already existed, 23 new). 68 France, 50 Italy, 7 Portugal, 3 Germany, 2 Chile, 1 Slovenia. Regions populated for all.
- **Notes**: Manually confirmed portfolio used as ground truth. 6 existing records had importer corrected to Louis/Dressner. 3 validator overrides (Renardat-Fâche, Dominó, Čotar). No distributor info on site. Confidence: high.

### Selection Massale
- **Source ID**: `selection_massale_portfolio`
- **Type**: Boutique importer — natural wines from France, Italy, Spain, Portugal, Germany, Hungary, New Zealand, USA, Canada
- **URL**: https://selectionmassale.com
- **Strategy**: Manually confirmed producer list — no scraping required
- **Importer**: Selection Massale (regional, not national)
- **Distributor FL**: DF Rosati
- **Distributor NY**: Unknown (not currently available)
- **Producers**: 64 total (30 new, 34 already existed). 41 France, 7 Italy, 9 USA, 2 Spain, 1 Portugal, 1 Germany, 1 Hungary, 1 New Zealand, 1 Canada.
- **Notes**: Manually confirmed portfolio. 6 validator overrides (Bourgeois-Diaz, Cavarodes, Complemen'Terre, Haarmeyer, Ellsworth, Iruai). 22 accent-based duplicate groups from L/D ingestion were detected and merged during this run. Confidence: high.

### Terrestrial Wine
- **Source ID**: `terrestrial_wine_portfolio`
- **Type**: Boutique French-only importer — all producers are France-based
- **URL**: https://terrestrialwine.com
- **Strategy**: Manually confirmed producer list — no scraping required
- **Importer**: Terrestrial Wine (regional, not national)
- **Distributor FL**: DF Rosati
- **Distributor NY**: Unknown (not currently available)
- **Producers**: 36 French producers across 10 regions (Champagne, Jura, Burgundy, Savoie, Loire, Auvergne, Rhone, Bordeaux/Southwest, Languedoc, Roussillon)
- **Notes**: All new producers (no overlaps with existing DB). 4 validator overrides (Rijckaert, Nøvice, O2Y, Recerca). Used accent-safe dedup via unidecode. Confidence: high.

## Completed Sources — Phase 9 (Batch Importer Scrape)

Batch scrape of ~50 importers from the user's 100+ importer list. Fixed `find_producer()` accent bug before starting. Used parallel research agents to probe websites, then ingested via sitemaps and manual lists.

| Importer | New Producers | FL Dist | NY Dist | Method |
|---|---|---|---|---|
| Guarachi Wine Partners | 12 | — | — | Agent research |
| Old Bridge Cellars | 16 | — | — | Agent research |
| Vinum USA | 26 | — | — | Manual (Croatian/Slovenian) |
| Golden Ram Imports | 20 | — | — | Agent research |
| Heritage Link Brands | 6 | — | — | Agent research |
| Elite Wines Imports | 58 | Southern Glazer's | — | Agent research |
| Cape Classics | 22 | Southern Glazer's | Winebow | Agent + sitemap |
| Europvin USA | 47 | — | — | WP sitemap |
| Vintage Imports | 838 | — | Self-dist NY | WP sitemap |
| Regal Wine Imports | 193 | — | Self-dist NY | WP sitemap |
| Rosenthal Wine Merchant | 1218 | Florida Wine Co | Self-dist NY | WP grower-sitemap |
| Weygandt-Metzler | 99 | Southern Glazer's | Self-dist NY | Agent research |
| Cognac One | 18 | — | Self-dist NY | Agent research |
| Portfolio Wine Company | 15 | — | — | Agent research |
| H. Mercer Imports | 52 | — | — | Agent research |
| Vintage '59 Imports | 50 | Winebow | David Bowler Wine | Agent research |
| AP Wine Imports | 69 | Self-dist | Self-dist | Agent research |
| The Sorting Table | 25 | — | — | Agent research |
| Banville Wine Merchants | 50 | JB Maverick FL | Self-dist NY | Agent research |
| Vias Imports | 75 | Southern Glazer's | Self-dist NY | WP REST API |
| Terlato Wines International | 11 | Southern Glazer's | Southern Glazer's | Agent research |

**Importers skipped (defunct/parked/not importers):** Blue Danube (hijacked), Aveníu Brands (hijacked), Grape Expectations (parked), Sierra Madre (down), LDM Wines (down), Cru Selections (parked), Lauber Imports (down), Horizon Wine (for sale), Vision Wine (defunct), Global Vineyard (down), Bacchus (repurposed), David Bowler Wine (down), Zev Rovine (down), Domaine Select (unreachable), Signature Imports (B2B service), Latitude Beverage (brand house), Monsieur Touton (parked), Slate Wine (parked), Oliver McCrum (down), Saranty (down), Vinotas (parked), Terlato site (auth-gated). Plus ~16 distributors/logistics companies.

**Total Phase 9**: +2,920 producers (7,877 → 10,797). Coverage: 86.94% → 90.65%.

---

## Run Tag Convention

Each session uses a run tag based on the date: `wineroutes/mar19`, `wineroutes/mar20`, etc.

Create the branch: `git checkout -b wineroutes/<tag>` from main before starting.
