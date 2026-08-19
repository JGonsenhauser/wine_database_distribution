"""Canonical filesystem paths for the WineRoutes repo."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "db" / "wineroutes.db"
BACKUP_DIR = ROOT / "data" / "db" / "backups"
PROCESSED_DIR = ROOT / "data" / "processed"
JSON_EXPORT = PROCESSED_DIR / "producers.json"
CSV_EXPORT = PROCESSED_DIR / "producers.csv"
LOG_DIR = ROOT / "logs"
UPLOAD_DIR = ROOT / "data" / "raw" / "uploads"
SUBMIT_DIR = ROOT / "data" / "raw" / "submissions"
FL_GOV_LIST = ROOT / "data" / "raw" / "fl_distributors_gov.txt"
FL_NEW_LIST = ROOT / "data" / "raw" / "new_fl_distributors.txt"
TTB_IMPORTER_CSV = ROOT / "data" / "raw" / "ttb_importer_permits.csv"
FL_TTB_IMPORTERS = ROOT / "data" / "raw" / "fl_ttb_importers.csv"
BORDEAUX_TOP300 = ROOT / "data" / "raw" / "Bordeaux_Top_300_Producers_By_Territory.xlsx"


def ensure_dirs() -> None:
    for p in (DB_PATH.parent, BACKUP_DIR, PROCESSED_DIR, LOG_DIR, UPLOAD_DIR, SUBMIT_DIR):
        p.mkdir(parents=True, exist_ok=True)
