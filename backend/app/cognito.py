"""Cognito access-token verifier with authoritative, revocable user bindings."""

import re
from collections.abc import Callable

import jwt
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import ValidationError

from .repositories import RuleViolation
from .security import Principal


class CognitoIdentityProvider:
    def __init__(self, region: str, pool_id: str, client_id: str, scope: str,
                 lookup: Callable[[str], dict | None]):
        if (not re.fullmatch(r"[a-z]{2}-[a-z]+-\d+", region)
                or not re.fullmatch(re.escape(region) + r"_[A-Za-z0-9]+", pool_id)
                or not re.fullmatch(r"[A-Za-z0-9]+", client_id)
                or not re.fullmatch(r"[^\s/]+/[^\s/]+", scope)):
            raise ValueError("Invalid regional Cognito configuration")
        self.issuer = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"
        self.client_id = client_id
        self.scope = scope
        self.lookup = lookup
        self.keys = jwt.PyJWKClient(
            self.issuer + "/.well-known/jwks.json", timeout=2, lifespan=300,
            cooldown_duration=30,
        )

    def authenticate(self, token: str) -> Principal | None:
        if len(token) > 8192:
            return None
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not header["kid"]:
                return None
            key = self.keys.get_signing_key(header["kid"])
            claims = jwt.decode(
                token, key.key, algorithms=["RS256"], issuer=self.issuer,
                options={"require": ["sub", "iat", "exp", "iss", "token_use", "client_id", "scope"],
                         "verify_aud": False},
            )
            # Cognito access tokens normally carry client_id and no aud. Match
            # Gateway's configured audience as well when the claim is present.
            if (claims["token_use"] != "access" or claims["client_id"] != self.client_id
                    or claims.get("aud", self.client_id) != self.client_id
                    or not isinstance(claims["scope"], str) or self.scope not in claims["scope"].split()
                    or not claims["sub"]):
                return None
        except PyJWKClientConnectionError as exc:
            raise RuleViolation(503, "Identity provider unavailable") from exc
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            return None

        # Never grant roles from self-editable attributes, request data or groups.
        row = self.lookup(claims["sub"])
        if not row or row.get("approved", {}).get("BOOL") is not True:
            return None
        try:
            principal = Principal(sub=claims["sub"], role=row["role"]["S"],
                                  entity_id=row.get("entity_id", {}).get("S"))
        except (KeyError, ValidationError):
            return None
        if principal.role in {"shelter", "volunteer", "centre"} and not principal.entity_id:
            return None
        return principal
