"""Print one local development code to the trusted operator, never to an API client."""

import argparse
import sys
from datetime import datetime, timezone

from backend.app.config import Settings
from backend.app.contracts.blanket_run import Delivery
from backend.app.repositories import RuleViolation
from backend.app.security import Principal
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.verification import issue_demo_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery_id")
    parser.add_argument("--backup-id", help="Bind a handover code to this volunteer")
    args = parser.parse_args()
    settings = Settings.load()
    if settings.app_env != "development" or not settings.database_path.is_file():
        raise SystemExit("Requires an initialized local development database.")
    repository = SQLiteRepository(settings.database_path)
    try:
        task, private = repository.read(Delivery, args.delivery_id)
        if task.status == "handover_pending" and not args.backup_id:
            suggestion = private.get("suggested_backup") or "none"
            raise SystemExit(f"Check the physical handover and supply --backup-id. Suggested backup: {suggestion}")
        token = issue_demo_code(repository, Principal(role="admin", sub="local-demo-operator"),
                                task.delivery_id, datetime.now(timezone.utc), backup_id=args.backup_id or "")
    except RuleViolation as exc:
        raise SystemExit(str(exc)) from exc
    print("Development only. Valid for five minutes. Do not share or log.", file=sys.stderr)
    print(token)


if __name__ == "__main__":
    main()
