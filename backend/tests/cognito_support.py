"""Generate ephemeral offline tokens and serve the public key at the SDK transport boundary."""

import io
import json
import time
from unittest.mock import Mock

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.app.config import Settings


def configuration(**overrides):
    return Settings(**{
        "auth_mode": "cognito", "repository_backend": "dynamodb", "aws_region": "ap-southeast-2",
        "aws_profile": "blanket-run", "table_prefix": "offline-dev-synthetic",
        "cognito_user_pool_id": "ap-southeast-2_Offline", "cognito_client_id": "offlineBrowser",
        "cognito_scope": "blanket-run/access", **overrides,
    })


class OfflinePool:
    def __init__(self):
        self.settings = configuration()
        self.issuer = f"https://cognito-idp.{self.settings.aws_region}.amazonaws.com/{self.settings.cognito_user_pool_id}"
        self.rotate("first")
        self.transport = Mock()
        self.transport.open.side_effect = lambda *a, **kw: io.BytesIO(self.jwks)

    def rotate(self, kid):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = kid
        public = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        self.jwks = json.dumps({"keys": [dict(public, kid=kid, alg="RS256", use="sig")]}).encode()

    def token(self, sub="subject", *, headers=None, omit=(), **overrides):
        now = int(time.time())
        claims = {
            "sub": sub, "iss": self.issuer, "client_id": self.settings.cognito_client_id,
            "token_use": "access", "scope": "openid email blanket-run/access", "iat": now, "exp": now + 600,
            **overrides,
        }
        for name in omit:
            claims.pop(name)
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": self.kid, **(headers or {})})

    def binding(self, role="donor", entity=None, sub="subject"):
        item = {"user_id": {"S": sub}, "role": {"S": role}, "issuer": {"S": self.issuer},
                "approved": {"BOOL": True}}
        if entity is not None:
            item["entity_id"] = {"S": entity}
        return item
