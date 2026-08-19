"""Timestamped DB backup. Usage: python scripts/ops/backup_db.py [--label pre_bulk]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from wineroutes.store.backup import backup_db


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="manual")
    args = parser.parse_args()
    print(backup_db(args.label))
