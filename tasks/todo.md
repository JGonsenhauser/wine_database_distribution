# Bordeaux Top 300 ingest (2026-08-18)

- [x] Parse Bordeaux_Top_300_Producers_By_Territory.xlsx
- [x] Map Primary Appellation → display region (not broad Territory)
- [x] Dedup within the file (Bordeaux/Supérieur overlap)
- [x] Match existing producers (Château/accent/alias) — do not add duplicates
- [x] For existing generic "Bordeaux", upgrade region to the file appellation
- [x] Insert missing estates as France + correct appellation
- [x] Do not invent importers or FL distributors
- [x] Backup, apply, export, consistency

## Review
File: 300 rows / 277 unique names / 276 after Olivier Cazenave = Château de Bel.
150 inserted, 77 updated in place, 49 spelling variants merged (56 extra rows removed).
Pauillac now 16 (Lafite, Latour, Mouton, both Pichons, Lynch-Bages, Pontet-Canet, …).
Château Pétrus kept (Pomerol), not a second Petrus. Clos Fourtet Burgundy → Saint-Émilion.
No distributors invented. Export 10,177 / consistency OK. Re-plan insert=0.
