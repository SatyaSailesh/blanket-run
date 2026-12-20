"""Physically remove expired local road payloads. Never initialize or seed a DB."""

import argparse
import json
from pathlib import Path

from backend.app.sqlite_repository import SQLiteRepository


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="Existing SQLite main file")
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("Expected an existing SQLite main file")
    repo = SQLiteRepository(args.database.resolve(strict=True))
    print(json.dumps({"deleted_routes": repo.purge_routes()}))


if __name__ == "__main__":
    main()
