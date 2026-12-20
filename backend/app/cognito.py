"""Verify Cognito access tokens and resolve current, operator-controlled permissions."""

import json
import re
from collections.abc import Callable

import jwt
from jwt.exceptions import PyJWKClientConnectionError, PyJWKSetError

from .config import cognito_issuer
from .repositories import RuleViolation
from .security import Principal


class CognitoIdentityProvider:
    def __init__(self, region: str, pool_id: str, client_id: str, scope: str,
                 lookup: Callable[[str, str], dict | None]):
        self.issuer = cognito_issuer(region, pool_id, client_id, scope)
        self.client_id = client_id
        self.scope = scope
        self.lookup = lookup
        # Cache only the pool's public keys. Never cache authentication decisions.
        self.keys = jwt.PyJWKClient(
            self.issuer + "/.well-known/jwks.json", timeout=2, lifespan=300,
            cooldown_duration=30,
        )

    def authenticate(self, token: str) -> Principal | None:
        if len(token) > 8192 or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII):
            return None
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (header.get("alg") != "RS256" or not isinstance(kid, str)
                    or not re.fullmatch(r"[A-Za-z0-9+/=_-]{1,256}", kid)
                    or {"crit", "jku", "jwk", "x5u", "x5c"} & header.keys()):
                return None
            key = self.keys.get_signing_key(kid)
            claims = jwt.decode(
                token, key.key, algorithms=["RS256"], issuer=self.issuer,
                options={"require": ["sub", "iat", "exp", "iss", "token_use", "client_id", "scope"],
                         "verify_aud": False},
            )
            # Access tokens normally carry client_id without aud. Mirror the Gateway
            # audience policy if aud is present. No resource-bound tokens in v1.
            if (claims["token_use"] != "access" or claims["client_id"] != self.client_id
                    or claims.get("aud", self.client_id) != self.client_id
                    or not isinstance(claims["scope"], str) or self.scope not in claims["scope"].split(" ")
                    or not isinstance(claims["sub"], str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", claims["sub"])
                    or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                    or claims["iat"] >= claims["exp"]):
                return None
        except (PyJWKClientConnectionError, PyJWKSetError, json.JSONDecodeError) as exc:
            raise RuleViolation(503, "Identity provider unavailable") from exc
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
            return None

        # A signed-in user has no application access until independently approved.
        # Attributes, email addresses and group membership cannot assign a role.
        principal = self._binding(claims["sub"])
        if principal is None:
            raise RuleViolation(403, "Forbidden")
        return principal

    def _binding(self, sub: str) -> Principal | None:
        row = self.lookup("Users", sub)
        if (not isinstance(row, dict) or row.get("user_id") != {"S": sub}
                or row.get("issuer") != {"S": self.issuer}):
            return None
        approval = row.get("approved")
        if not isinstance(approval, dict) or len(approval) != 1 or approval.get("BOOL") is not True:
            return None
        try:
            role = row["role"]["S"]
            if row["role"] != {"S": role}:
                return None
            scoped = role in {"shelter", "volunteer", "centre"}
            if scoped != ("entity_id" in row):
                return None
            entity = row["entity_id"]["S"] if scoped else None
            if scoped and (row["entity_id"] != {"S": entity} or not isinstance(entity, str)
                           or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", entity)):
                return None
            principal = Principal(sub=sub, role=role, entity_id=entity)
            if role == "volunteer":
                # A Users grant alone cannot bypass application review. Seeded
                # volunteers have no application owner and need a reviewed mapping.
                volunteer = self.lookup("Volunteers", entity)
                if (not volunteer or volunteer["volunteer_id"] != {"S": entity}
                        or volunteer["verification_status"] != {"S": "approved"}):
                    return None
                details = json.loads(volunteer["private"]["S"])
                if not isinstance(details, dict) or details.get("owner", sub) != sub:
                    return None
                if "application_id" in details and "owner" not in details:
                    return None
            return principal
        except (KeyError, TypeError, ValueError):
            return None
