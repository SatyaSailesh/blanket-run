"""Operator smoke test with ephemeral signing keys, mocked OAuth and an offline directory."""

import asyncio
import io
import json
import secrets
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import httpx

from backend.app.dynamo_repository import DynamoRepository
from backend.app.factory import create_app
from backend.scripts.cognito_smoke import api_checks, binding, exercise
from backend.tests.cognito_support import OfflinePool


class Smoke(unittest.TestCase):
    def setUp(self):
        self.pool = OfflinePool()
        self.row = self.pool.binding()
        self.change = {"kind": "User", "before": None, "id": "subject",
                       "after": {"role": "donor", "entity_id": None, "approved": False}}
        self.db = Mock()
        self.db.get_item.side_effect = self.lookup
        self.db.scan.return_value = {"Items": []}
        self.app = create_app(self.pool.settings, repository=DynamoRepository(self.db, "offline"))
        transport = patch("urllib.request.build_opener", return_value=self.pool.transport)
        transport.start()
        self.addCleanup(transport.stop)
        self.verifier, self.code, self.nonce, self.old, self.new = [secrets.token_urlsafe(48) for _ in range(5)]
        self.identity = self.pool.token(token_use="id", nonce=self.nonce, email_verified=True,
                                        aud=self.pool.settings.cognito_client_id)
        self.access = self.pool.token()
        self.calls = []
        self.output = io.StringIO()

    def lookup(self, **kwargs):
        self.assertTrue(kwargs["ConsistentRead"])
        if kwargs["TableName"] == "offline-AuditEvents":
            return {"Item": {"operation": {"S": "prepareDemoBinding"},
                             "changes": {"S": json.dumps([self.change])}}}
        self.assertEqual(kwargs["TableName"], "offline-Users")
        return {"Item": self.row}

    def oauth(self, request):
        data = parse_qs(request.content.decode())
        self.assertEqual(request.method, "POST")
        self.assertFalse(request.url.query)
        self.assertEqual(data["client_id"], [self.pool.settings.cognito_client_id])
        if request.url.path == "/oauth2/revoke":
            self.calls.append("revoke")
            self.assertTrue(data["token"] == [self.new if "rotate" in self.calls else self.old])
            return httpx.Response(200)
        self.assertEqual(request.url.path, "/oauth2/token")
        if data["grant_type"] == ["authorization_code"]:
            self.assertTrue(data["code"] == [self.code] and data["code_verifier"] == [self.verifier])
            self.calls.append("exchange")
            return httpx.Response(200, json={"refresh_token": self.old, "id_token": self.identity,
                                             "access_token": self.access})
        self.assertEqual(data["grant_type"], ["refresh_token"])
        if "rotate" not in self.calls:
            self.assertTrue(data["refresh_token"] == [self.old])
            self.calls.append("rotate")
            return httpx.Response(200, json={"refresh_token": self.new, "access_token": self.pool.token()})
        self.assertTrue(data["refresh_token"] == [self.new if "revoke" in self.calls else self.old])
        self.calls.append("reject")
        return httpx.Response(400, json={"error": "invalid_grant"})

    def simulate(self):
        with httpx.Client(base_url="https://offline.invalid", transport=httpx.MockTransport(self.oauth)) as http:
            with redirect_stdout(self.output), patch("backend.scripts.cognito_smoke.time.sleep"):
                exercise(self.app, "donor", http, self.code, self.verifier, self.nonce)

    def test_rotation_revocation_and_no_sensitive_output(self):
        self.simulate()
        self.assertEqual(self.calls, ["exchange", "rotate", "reject", "revoke", "reject"])
        self.assertIn("deliveries/DEL002 403", self.output.getvalue())
        self.assertIn("FastAPI dashboard after Cognito revocation 200", self.output.getvalue())
        for value in (self.access, self.identity, self.verifier, self.code, self.nonce, self.old, self.new):
            self.assertFalse(value in self.output.getvalue())
        self.db.transact_write_items.assert_not_called()

    def test_pending_then_approved_then_revoked_on_same_access_token(self):
        with redirect_stdout(self.output):
            for approved in (False, True, False):
                self.row["approved"] = {"BOOL": approved}
                self.assertEqual(binding(self.app, "donor"), ("subject", approved))
                asyncio.run(api_checks(self.app, "donor", self.access, self.identity, approved))
        self.assertEqual(self.output.getvalue().count("dashboard 403"), 2)
        self.assertEqual(self.output.getvalue().count("dashboard 200"), 1)

    def test_wrong_nonce_or_subject_stops_before_business_reads_and_revokes(self):
        for override in ({"nonce": "mismatch"}, {"sub": "other"}):
            with self.subTest(fields=list(override)):
                self.calls.clear()
                self.identity = self.pool.token(token_use="id", aud=self.pool.settings.cognito_client_id,
                                                **({"nonce": self.nonce} | override))
                with self.assertRaises(ValueError):
                    self.simulate()
                self.assertEqual(self.calls, ["exchange", "revoke"])
                self.db.scan.assert_not_called()

    def test_mismatched_role_does_not_exchange_or_grant(self):
        self.row = self.pool.binding("admin")
        with self.assertRaises(ValueError):
            self.simulate()
        self.assertEqual(self.calls, [])
        self.db.transact_write_items.assert_not_called()
