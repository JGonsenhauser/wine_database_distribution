"""
run_loop.py — WineRoutes Autonomous Overnight Loop
Runs all scraping phases in order. Never stops. Logs to logs/run.log.
Commits to git after each phase if new records were added.
"""

import sys
import subprocess
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
LOG = ROOT / "logs" / "run.log"
LOG.parent.mkdir(parents=True, exist_ok=True)

# ── Phase definitions ─────────────────────────────────────────────────────────
PHASES = [
    ("Phase 1: FL Boutique Distributors", [
        "fl_wine_co", "allocated_wine", "consortium_wine", "maverick_bev",
        "cellar_wine", "premium_world", "vine_n_ale", "coastal_boutique",
        "ck_french", "centonze", "fl_happy_hours", "divino_imports",
    ]),
    ("Phase 2: National Importers", [
        "winebow", "skurnik", "frederick_wildman", "folio",
        "vineyard_brands", "kermit_lynch",
    ]),
    ("Phase 3: FL Major Distributors", [
        "sglazers_fl", "rndc_fl", "breakthru_fl", "winebow_fl",
    ]),
    ("Phase 4: NY Distributors", [
        "empire_merchants", "rndc_ny", "breakthru_ny", "skurnik_ny",
        "ipo_wines", "usa_wine_imports",
    ]),
    ("Phase 5: Discovery Queue", [
        "discovery",
    ]),
]


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_source(source_id: str) -> dict:
    """Run one source via subprocess. Returns dict with added/updated counts."""
    log(f"  --> Running source: {source_id}")
    cmd = [sys.executable, str(ROOT / "scraper.py"), "--source", source_id]
    result = {"source": source_id, "added": 0, "updated": 0, "errors": 0, "ok": False}

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            cwd=str(ROOT), timeout=3600  # 1 hour max per source
        )
        output = proc.stdout + proc.stderr

        # Append output to run.log
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(output)

        # Parse key metrics from output
        for line in output.splitlines():
            if "added=" in line:
                try:
                    result["added"] = int(line.split("added=")[1].split(",")[0].split(")")[0].strip())
                except Exception:
                    pass
            if "updated=" in line:
                try:
                    result["updated"] = int(line.split("updated=")[1].split(",")[0].split(")")[0].strip())
                except Exception:
                    pass
            if "coverage_score:" in line:
                try:
                    result["score"] = float(line.split("coverage_score:")[1].strip().rstrip("%"))
                except Exception:
                    pass

        result["ok"] = (proc.returncode == 0)
        if proc.returncode != 0:
            log(f"  [WARN] {source_id} exited with code {proc.returncode}")

    except subprocess.TimeoutExpired:
        log(f"  [ERROR] {source_id} timed out after 1 hour")
    except Exception as e:
        log(f"  [ERROR] {source_id} failed: {e}")

    return result


def git_commit(message: str):
    try:
        subprocess.run(["git", "add", "data/db/wineroutes.db", "data/processed/producers.json",
                        "sources.md", "data/raw/discovery_queue.txt"],
                       cwd=str(ROOT), capture_output=True, timeout=30)
        r = subprocess.run(["git", "commit", "-m", message],
                           cwd=str(ROOT), capture_output=True, text=True, timeout=30)
        if r.returncode == 0:
            log(f"  [GIT] Committed: {message}")
        else:
            log(f"  [GIT] Nothing to commit or error: {r.stdout.strip()}")
    except Exception as e:
        log(f"  [GIT] Commit failed: {e}")


def main():
    log("=" * 60)
    log("WineRoutes Autonomous Loop — START")
    log("=" * 60)

    total_added = 0
    phase_num = 0

    for phase_name, sources in PHASES:
        phase_num += 1
        log(f"\n{'='*60}")
        log(f"{phase_name}")
        log(f"{'='*60}")
        phase_added = 0

        for source_id in sources:
            result = run_source(source_id)
            phase_added += result.get("added", 0)
            total_added += result.get("added", 0)
            score = result.get("score", "?")
            log(f"  [DONE] {source_id}: +{result.get('added',0)} added | coverage={score}%")
            time.sleep(3)  # brief pause between sources

        # Commit after each phase
        if phase_added > 0:
            git_commit(f"cycle: phase {phase_num} +{phase_added} records from {phase_name}")
        else:
            log(f"  [GIT] Phase {phase_num}: no new records — skipping commit")

    log("\n" + "=" * 60)
    log(f"All phases complete. Total added this run: {total_added}")
    log("=" * 60)


if __name__ == "__main__":
    main()
