"""Issue a short-lived development token on the local machine only."""

import argparse
from datetime import datetime, timedelta, timezone
from typing import get_args

import jwt

from .config import Settings
from .security import AUDIENCE, ISSUER, LocalIdentityProvider, Role


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=get_args(Role))
    parser.add_argument("entity_id", nargs="?")
    args = parser.parse_args()
    if args.role in {"centre", "shelter", "volunteer"} and not args.entity_id:
        parser.error("Supply the scoped entity ID for this role")
    provider = LocalIdentityProvider.from_settings(Settings.load())
    if not provider.secret:
        parser.error("Set APP_ENV=development, AUTH_MODE=local and LOCAL_JWT_SECRET")
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": f"demo-{args.role}-{args.entity_id or 'local'}",
        "role": args.role,
        "entity_id": args.entity_id,
        "iat": now,
        "exp": now + timedelta(hours=1),
    }
    print(jwt.encode(claims, provider.secret, algorithm="HS256"))


if __name__ == "__main__":
    main()
