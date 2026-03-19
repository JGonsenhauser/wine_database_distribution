# WineRoutes — Autonomous Wine Distribution Data Agent

> *Who imports this wine? Who distributes it in Florida or New York?*

WineRoutes is a consumer app that answers the question buyers — retail, restaurant, hotel — are constantly asking: **who do I call to buy this wine?**

This repository is the autonomous data-gathering engine that powers the app. It is adapted from [Karpathy's autoresearch](https://github.com/karpathy/autoresearch) pattern — a human writes `.md` instruction files, an AI agent runs the data loop autonomously.

---

## How It Works

The agent reads `program.md` for mission and loop instructions, `sources.md` for the priority queue of data sources, and `schema.md` for the data model. It then iterates `scraper.py` — improving it each cycle — to extract producer, importer, and distributor data and store it in a local SQLite database.

```
program.md          ← human-written: mission, loop rules, never-stop directive
sources.md          ← human-written: priority queue of data sources
schema.md           ← human-written: database schema and query patterns
scraper.py          ← agent-edited: all scraping logic lives here
data/db/wineroutes.db    ← SQLite database, grows each cycle
data/processed/producers.json  ← JSON export for the app
logs/results.tsv    ← cycle-by-cycle coverage scores (not committed)
```

---

## Quick Start

### 1. Fork and rename from GitHub

```bash
# Fork karpathy/autoresearch on GitHub, then clone your fork
git clone https://github.com/YOUR_USERNAME/wineroutes.git
cd wineroutes
```

Or start fresh:
```bash
git clone https://github.com/karpathy/autoresearch.git wineroutes
cd wineroutes
git remote set-url origin https://github.com/YOUR_USERNAME/wineroutes.git
git push -u origin main
```

### 2. Install dependencies

```bash
pip install requests beautifulsoup4 unidecode playwright
playwright install chromium  # for JavaScript-rendered pages
```

Or with uv (faster):
```bash
uv pip install requests beautifulsoup4 unidecode playwright
```

### 3. Initialize the database

```bash
python scraper.py --coverage   # initializes DB and shows empty coverage
```

### 4. Start the agent (VS Code)

Open this repo in VS Code. Open the Claude or Copilot chat panel. Paste this:

> "Read program.md, sources.md, and schema.md. Then start the autonomous research loop as described. Begin with the pasternak source. Create a branch wineroutes/[today's date] and start running."

The agent will run autonomously from there.

### 5. Manual test runs

```bash
python scraper.py --source pasternak
python scraper.py --source winebow
python scraper.py --source skurnik
python scraper.py --source ttb_cola --query "Antinori"
python scraper.py --coverage    # check current coverage score
python scraper.py --export      # regenerate producers.json
```

---

## VS Code Setup (Recommended)

1. Install **VS Code** (stable, not Insiders)
2. Install extensions:
   - **GitHub Copilot** or **Claude for VS Code**
   - **SQLite Viewer** (to inspect wineroutes.db visually)
   - **Python**
   - **GitLens**
3. Open the integrated terminal: `Ctrl+`` `
4. Open the Claude/Copilot chat panel and point it at `program.md`

The agent uses VS Code's terminal to run `python scraper.py` commands and the chat panel to write/edit `scraper.py`.

---

## Project Structure

```
wineroutes/
├── program.md          # Agent mission and loop instructions
├── sources.md          # Prioritized list of data sources
├── schema.md           # Database schema reference
├── scraper.py          # Agent-editable scraping engine
├── README.md           # This file
├── data/
│   ├── db/
│   │   └── wineroutes.db       # SQLite database
│   ├── raw/                    # Raw HTML/JSON dumps (for debugging)
│   └── processed/
│       └── producers.json      # Clean JSON export for the app
└── logs/
    ├── run.log                 # Last run output (overwritten each cycle)
    └── results.tsv             # All cycle results (never committed)
```

---

## Coverage Score

The primary metric the agent optimizes. Printed at the end of every run:

```
coverage_score: 34.7%
```

This is the percentage of producers that have **both** a confirmed Florida **and** New York distributor mapped. The agent keeps running until this number is as high as possible.

Phase 1 target: **500 producers, 50% coverage score**
Phase 2 target: **2,000 producers, 70% coverage score**

---

## Data Sources

See `sources.md` for the full priority queue. In order:

1. **Tier 1 — National importers** (highest yield: one importer = batch of 40–300 producers)
2. **Tier 2 — FL distributors** (Southern Glazer's FL, RNDC FL, Breakthru FL, Winebow FL)
3. **Tier 3 — NY distributors** (Empire Merchants, RNDC NY, Skurnik NY, IPO Wines)
4. **Tier 4 — TTB COLA registry** (federal validation of importer of record)
5. **Tier 5 — Aggregators** (Wine-Searcher, Vivino — for gap filling)
6. **Tier 6 — Social signals** (Instagram/LinkedIn buyer posts — surface new producer names)

---

## Adapting the Karpathy Pattern

Original autoresearch: human writes `program.md`, agent iterates `train.py` to lower `val_bpb` (model loss).

WineRoutes adaptation:

| Original | WineRoutes |
|---|---|
| `program.md` | `program.md` — same role |
| `train.py` | `scraper.py` — agent edits this |
| `val_bpb` (lower is better) | `coverage_score` (higher is better) |
| GPU training run | Web scraping cycle |
| 5-minute time budget | One source per cycle |
| git commit on improvement | git commit when records added |

The loop logic is identical: run, measure, keep if better, reset if not, never stop.

---

## Legal & Ethical Notes

- All sources scraped are publicly accessible websites
- The agent identifies itself via User-Agent string: `WineRoutes Research Bot`
- Scraping respects `robots.txt` where applicable
- Rate limiting: 2-second delay between requests (configurable in `scraper.py`)
- This data is for app display only — not for resale as a database product
- TTB COLA data is US government public domain

---

## License

MIT
