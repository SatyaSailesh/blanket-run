"""Show one demo code privately to its authenticated recipient."""

import argparse
import getpass
import sys
from datetime import datetime, timezone

from backend.app.config import Settings
from backend.app.repositories import RuleViolation
from backend.app.security import LocalIdentityProvider
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.verification import issue_demo_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery_id")
    parser.add_argument("--backup-id", help="Bind a handover code to this volunteer")
    args = parser.parse_args()
    settings = Settings.load()
    if (settings.app_env != "development" or settings.repository_backend != "sqlite"
            or not settings.database_path.is_file()):
        raise SystemExit("Requires an initialized local development database.")
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise SystemExit("Use a private interactive terminal without redirection.")
    actor = LocalIdentityProvider.from_settings(settings).authenticate(
        getpass.getpass("Recipient development JWT (hidden): ").strip()
    )
    if actor is None:
        raise SystemExit("Recipient authentication failed.")
    repository = SQLiteRepository(settings.database_path)
    try:
        token = issue_demo_code(repository, actor, args.delivery_id,
                                datetime.now(timezone.utc), backup_id=args.backup_id or "")
    except RuleViolation as exc:
        raise SystemExit(str(exc)) from exc
    print("Development only. Valid for five minutes. Do not share or log.", file=sys.stderr)
    print(token)


if __name__ == "__main__":
    main()
