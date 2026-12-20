"""Offline trust-boundary checks. Only JWKS transport and DynamoDB are mocked."""

import io
import json
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import URLError

import httpx
import jwt
from botocore.exceptions import ClientError

from backend.app.config import Settings
from backend.app.dynamo_repository import DynamoRepository
from backend.app.factory import create_app
from backend.app.repositories import LocalRepository
from backend.app.routing import SimulatedRouting
from backend.app.security import AUDIENCE, ISSUER, LocalIdentityProvider
from backend.tests.cognito_support import OfflinePool, configuration
from backend.tests.test_phase2 import API


class AuthenticationConfiguration(unittest.TestCase):
    def test_no_implicit_local_tokens_or_cognito_fallback(self):
        secret = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            env = Path(folder) / ".env"
            env.write_text(f"APP_ENV=development\nLOCAL_JWT_SECRET={secret}\n", encoding="utf-8")
            self.assertFalse(LocalIdentityProvider.from_settings(Settings.load(env)).secret)
            os.environ["AUTH_MODE"] = "local"
            self.assertEqual(LocalIdentityProvider.from_settings(Settings.load(env)).secret, secret)
            os.environ["AUTH_MODE"] = "cognito"
            with self.assertRaises(ValueError):
                Settings.load(env)
        with patch.dict(os.environ, {"AUTH_MODE": "local", "LOCAL_JWT_SECRET": secret}, clear=True):
            with self.assertRaises(ValueError):
                Settings.load(None)
        self.assertFalse(LocalIdentityProvider.from_settings(configuration()).secret)
        with self.assertRaises(ValueError):
            create_app(configuration(), identity_provider=LocalIdentityProvider(secret))
        with self.assertRaises(ValueError):
            create_app(configuration(), repository=LocalRepository())

    def test_reject_unsafe_settings_before_aws_clients(self):
        with patch("boto3.Session") as session:
            for changes in (
                {"auth_mode": "unknown"}, {"repository_backend": "sqlite"}, {"cognito_user_pool_id": ""},
                {"cognito_user_pool_id": "ap-south-1_Mismatch"}, {"cognito_user_pool_id": "ap-southeast-2_/path"},
                {"cognito_client_id": ""}, {"cognito_scope": "openid"}, {"cognito_scope": ""},
                {"local_jwt_secret": secrets.token_hex(32)}, {"routing_mode": "amazon_location"},
            ):
                with self.subTest(keys=list(changes)), self.assertRaises(ValueError):
                    create_app(configuration(**changes))
            for env in ("production", "staging", "test"):
                with self.assertRaises(ValueError):
                    Settings(auth_mode="local", app_env=env, local_jwt_secret=secrets.token_hex(32))
            with self.assertRaises(ValueError):
                Settings(auth_mode="local", local_jwt_secret="short")
            with patch.dict(os.environ, {"COGNITO_CLIENT_SECRET": secrets.token_hex(24)}, clear=True):
                with self.assertRaises(ValueError):
                    Settings.load(None)
            session.assert_not_called()

    def test_local_profile_cognito_bootstrap_with_no_local_key(self):
        with patch("backend.app.dynamo_access.connect") as connect, patch("boto3.Session") as session:
            settings = configuration(aws_expected_account="000000000000")
            connect.return_value = DynamoRepository(Mock(), settings.table_prefix)
            app = create_app(settings)
            connect.assert_called_once_with("blanket-run", "ap-southeast-2", "000000000000", settings.table_prefix)
            self.assertIsInstance(app.state.allocator.routes.provider, SimulatedRouting)
            self.assertFalse(app.state.repository.route_storage)
            session.assert_not_called()


class CognitoHTTP(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pool = OfflinePool()
        self.db = Mock()
        self.row = self.pool.binding()
        self.volunteer = {
            "volunteer_id": {"S": "V001"}, "verification_status": {"S": "approved"},
            "private": {"S": json.dumps({"owner": "subject", "application_id": "APP1"})},
        }
        self.db.get_item.side_effect = lambda **kw: {
            "Item": self.row if kw["TableName"].endswith("-Users") else self.volunteer,
        }
        self.db.scan.return_value = {"Items": []}
        repo = DynamoRepository(self.db, self.pool.settings.table_prefix)
        self.app = create_app(self.pool.settings, repository=repo)
        transport = patch("urllib.request.build_opener", return_value=self.pool.transport)
        transport.start()
        self.addCleanup(transport.stop)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="https://offline/api/v1/")
        self.addAsyncCleanup(self.api.aclose)

    async def check(self, token, status, path="dashboard"):
        response = await self.api.get(path, headers={"Authorization": "Bearer " + token})
        self.assertEqual(response.status_code, status, response.text[:100])
        self.assertEqual(response.headers["cache-control"], "no-store")
        if status != 200:
            self.assertEqual(set(response.json()), {"code", "message", "request_id"})
            self.assertNotIn(token, response.text)
            self.assertNotIn("sensitive-detail", response.text)
        if status == 401:
            self.assertEqual(response.headers["www-authenticate"], "Bearer")
        return response

    async def test_all_operations_and_unauthenticated_access(self):
        paths = self.app.openapi()["paths"]
        seen = 0
        for path, methods in API["paths"].items():
            for verb, op in methods.items():
                seen += 1
                generated = paths["/api/v1" + path][verb]
                self.assertEqual(generated["x-roles"], op["x-roles"])
                self.assertEqual(generated["security"], op.get("security", API["security"]))
                response = await self.api.request(verb, path.replace("{id}", "X"),
                                                  headers={"Idempotency-Key": "offline"})
                self.assertEqual(response.status_code, 200 if path == "/health" else 401, op["operationId"])
        self.assertEqual(seen, 31)
        self.db.get_item.assert_not_called()
        self.db.scan.assert_not_called()
        self.pool.transport.open.assert_not_called()

    async def test_valid_signed_jwks_then_rotation_with_cooldown(self):
        await self.check(self.pool.token(), 200)
        await self.check(self.pool.token(aud=self.pool.settings.cognito_client_id), 200)
        self.pool.transport.open.assert_called_once()
        args = self.pool.transport.open.call_args
        self.assertEqual(args.args[0].full_url, self.pool.issuer + "/.well-known/jwks.json")
        self.assertEqual(args.kwargs["timeout"], 2)
        self.pool.rotate("next")
        await self.check(self.pool.token(), 401)
        self.assertEqual(self.pool.transport.open.call_count, 1)
        with patch("jwt.jwks_client.time.monotonic", return_value=time.monotonic() + 31):
            await self.check(self.pool.token(), 200)
        self.assertEqual(self.pool.transport.open.call_count, 2)

    async def test_contract_rejects_every_disallowed_role_before_business_reads(self):
        token = self.pool.token(role="admin")
        for role, identity in (("admin", None), ("centre", "C001"), ("shelter", "S001"),
                               ("volunteer", "V001"), ("donor", None)):
            self.row = self.pool.binding(role, identity)
            for path, methods in API["paths"].items():
                for verb, op in methods.items():
                    if {"public", "authenticated", role}.intersection(op["x-roles"]):
                        continue
                    response = await self.api.request(
                        verb, path.replace("{id}", "X"),
                        headers={"Authorization": "Bearer " + token, "Idempotency-Key": "offline"},
                    )
                    self.assertEqual(response.status_code, 403, (role, op["operationId"]))
        self.db.scan.assert_not_called()
        self.db.transact_write_items.assert_not_called()
        self.assertTrue(all(c.kwargs["TableName"].endswith(("-Users", "-Volunteers"))
                            for c in self.db.get_item.call_args_list))

    async def test_reject_invalid_or_missing_claims_before_lookup(self):
        now = int(time.time())
        for name in ("sub", "iat", "exp", "iss", "scope", "client_id", "token_use"):
            await self.check(self.pool.token(omit=(name,)), 401)
        for changes in ({"iss": self.pool.issuer + "other"}, {"token_use": "id"}, {"client_id": "other"},
                        {"scope": "openid blanket-run/access-more"}, {"scope": ["blanket-run/access"]},
                        {"aud": "untrusted"}, {"sub": " "}, {"sub": 1}, {"iat": now + 90}, {"nbf": now + 90},
                        {"exp": now - 10}, {"exp": str(now + 120)}, {"iat": True}, {"exp": [now + 600]}):
            with self.subTest(keys=list(changes)):
                await self.check(self.pool.token(**changes), 401)
        other = OfflinePool()
        await self.check(other.token(), 401)
        self.db.get_item.assert_not_called()

    async def test_untrusted_headers_and_local_tokens_cannot_select_keys(self):
        now = int(time.time())
        local = jwt.encode(dict(sub="operator", role="admin", iat=now, exp=now+60, iss=ISSUER, aud=AUDIENCE),
                           secrets.token_bytes(32), algorithm="HS256")
        for token in (local, "x" * 8193, "not.a.token", self.pool.token(headers={"kid": ""}),
                      self.pool.token(headers={"jku": "https://offline.invalid/keys"}),
                      self.pool.token(headers={"x5u": "https://offline.invalid/keys"}),
                      self.pool.token(headers={"crit": ["unknown"]})):
            await self.check(token, 401)
        valid = "Bearer " + self.pool.token()
        duplicate = await self.api.get("dashboard", headers=[("Authorization", valid), ("authorization", valid)])
        self.assertEqual(duplicate.status_code, 401)
        self.db.get_item.assert_not_called()
        self.pool.transport.open.assert_not_called()

    async def test_cognito_self_service_scope_grants_no_application_permissions(self):
        enrollment = "openid email aws.cognito.signin.user.admin"
        self.row = self.pool.binding("admin")
        await self.check(self.pool.token(scope=enrollment), 401, "volunteers")
        self.db.get_item.assert_not_called()
        combined = self.pool.token(scope=enrollment + " blanket-run/access", role="admin",
                                   **{"cognito:groups": ["admin"]})
        self.row = None
        await self.check(combined, 403)
        self.row = self.pool.binding("admin") | {"approved": {"BOOL": False}}
        await self.check(combined, 403, "volunteers")
        self.row = self.pool.binding("donor")
        await self.check(combined, 403, "volunteers")
        await self.check(combined, 200)
        self.db.put_item.assert_not_called()
        self.db.transact_write_items.assert_not_called()

    async def test_user_binding_and_revocation_checked_on_every_request(self):
        token = self.pool.token(role="admin", entity_id="V001", **{"cognito:groups": ["admin"], "custom:role": "admin"})
        await self.check(token, 403, "volunteers")
        await self.check(token, 200)
        self.row = self.pool.binding("admin")
        await self.check(token, 200, "volunteers")
        self.row["approved"] = {"BOOL": False}
        await self.check(token, 403)
        self.assertEqual(self.db.get_item.call_count, 4)
        for call in self.db.get_item.call_args_list:
            self.assertEqual(call.kwargs, {"TableName": "offline-dev-synthetic-Users",
                                           "Key": {"user_id": {"S": "subject"}}, "ConsistentRead": True})
        self.db.put_item.assert_not_called()
        self.db.transact_write_items.assert_not_called()

    async def test_unmapped_or_malformed_binding_never_grants_access(self):
        token = self.pool.token()
        row = self.pool.binding()
        for value in (None, {}, row | {"user_id": {"S": "other"}}, row | {"issuer": {"S": "other"}},
                      row | {"approved": {"S": "true"}}, row | {"approved": {"BOOL": 1}},
                      row | {"role": None}, row | {"role": {"S": "owner"}}, self.pool.binding("admin", "V001"),
                      self.pool.binding("volunteer"), self.pool.binding("centre"), self.pool.binding("shelter", " ")):
            self.row = value
            await self.check(token, 403)
        self.db.scan.assert_not_called()
        self.db.put_item.assert_not_called()

    async def test_scoped_volunteer_requires_approval_and_matching_application_owner(self):
        token = self.pool.token()
        self.row = self.pool.binding("volunteer", "V001")
        await self.check(token, 200, "deliveries")
        valid = self.volunteer
        for change in ({"verification_status": {"S": "pending_verification"}},
                       {"volunteer_id": {"S": "V002"}}, {"private": {"S": "invalid"}},
                       {"private": {"S": json.dumps({"owner": "other"})}},
                       {"private": {"S": json.dumps({"application_id": "APP2"})}}):
            self.volunteer = valid | change
            await self.check(token, 403)
        self.volunteer = None
        await self.check(token, 403)

    async def test_jwks_and_directory_outages_fail_closed(self):
        token = self.pool.token()
        self.pool.transport.open.side_effect = URLError("sensitive-detail")
        await self.check(token, 503)
        self.db.get_item.assert_not_called()
        self.pool.transport.open.side_effect = lambda *a, **kw: io.BytesIO(self.pool.jwks)
        self.db.get_item.side_effect = ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "sensitive-detail"}}, "GetItem")
        await self.check(token, 503)
        self.db.scan.assert_not_called()
