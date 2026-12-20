"""Offline enrollment checks. No AWS credentials, real invitations or browser."""

import io
import getpass
import secrets
import unittest
import warnings
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from threading import Thread
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import boto3
import httpx
import jwt
from botocore import UNSIGNED
from botocore.config import Config
from botocore.stub import Stubber

from backend.scripts import cognito_enroll as enroll
from backend.scripts.cognito_enroll import Callback, Loopback, ORIGIN, login_urls
from backend.tests.cognito_support import OfflinePool


class Enrollment(unittest.TestCase):
    def test_public_client_and_single_use_challenge(self):
        urls = [login_urls("blanket-run-abcdef123456", "offline", secrets.token_urlsafe(32))
                for _ in range(2)]
        first, second = [parse_qs(urlsplit(login).query) for login, _ in urls]
        for key in ("code_challenge", "nonce", "state"):
            self.assertNotEqual(first[key], second[key])
        self.assertEqual(first["code_challenge_method"], ["S256"])
        self.assertNotIn("code_verifier", first)
        self.assertEqual(first["redirect_uri"], [ORIGIN + "/auth/callback"])
        self.assertEqual(first["response_type"], ["code"])
        self.assertEqual(parse_qs(urlsplit(urls[0][1]).query)["logout_uri"], [ORIGIN + "/"])
        with self.assertRaises(ValueError):
            login_urls("blanket-run-abcdef123456.example.org", "offline", "state")

    def test_callback_rejects_wrong_state_host_errors_and_replay_without_logging(self):
        with Loopback(("127.0.0.1", 0), Callback) as server, redirect_stderr(io.StringIO()) as log:
            server.state = secrets.token_urlsafe(32)
            _, server.logout = login_urls("blanket-run-abcdef123456", "offline", server.state)
            path = "/auth/callback?state=" + server.state + "&code=" + secrets.token_urlsafe(32)

            def request(url, expected, host="localhost:5173", destination=None):
                server.timeout = 3
                worker = Thread(target=server.handle_request)
                worker.start()
                conn = HTTPConnection(*server.server_address, timeout=3)
                try:
                    conn.request("GET", url, headers={"Host": host})
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
                    self.assertEqual(response.getheader("Location"),
                                     (destination or server.logout) if expected == 303 else None)
                    self.assertNotIn(server.state.encode(), response.read())
                finally:
                    conn.close()
                    worker.join(4)

            request("/", 400)
            request(path, 400, "example.org")
            request(path.replace(server.state, "wrong"), 400)
            request(path + "&state=duplicate", 400)
            request(path + "&error=denied", 400)
            request(path, 303)
            request(path, 400)
            request("/", 200)
            self.assertTrue(server.finished)
            server.returned = server.finished = server.ready_to_logout = False
            server.enrollment = True
            server.exchange = Mock()
            request("/continue", 400)
            request(path + "&code=duplicate", 400)
            server.exchange.assert_not_called()
            request(path, 303, destination="/continue")
            request(path, 400)
            request("/continue", 200)
            request("/continue", 400)
            server.exchange.assert_called_once()
            request("/signout", 303)
            request("/", 200)
            self.assertTrue(server.finished)
            self.assertEqual(log.getvalue(), "")


class PrivateVerification(unittest.TestCase):
    def setUp(self):
        self.access = secrets.token_urlsafe(36)
        self.email = secrets.token_hex(8) + "@example.invalid"
        self.code = str(secrets.randbelow(900000) + 100000)
        self.idp = Mock()
        self.idp.exceptions.CodeMismatchException = type("Mismatch", (Exception,), {})
        self.idp.exceptions.ExpiredCodeException = type("Expired", (Exception,), {})
        self.idp.get_user.return_value = self.account()

    def account(self, verified=False, mfa=False):
        attrs = {"email": self.email, "sub": "subject"}
        if verified:
            attrs["email_verified"] = "true"
        return {"Username": "subject", "UserAttributes": [{"Name": k, "Value": v} for k, v in attrs.items()],
                "UserMFASettingList": ["SOFTWARE_TOKEN_MFA"] if mfa else []}

    def interact(self, *answers):
        with patch.object(enroll, "private_input", side_effect=answers), redirect_stdout(io.StringIO()) as out:
            enroll.verify_account(self.idp, self.access, "subject", self.email)
        for value in (self.code, self.email, self.access):
            self.assertFalse(value in out.getvalue())
        return out.getvalue()

    def test_refuse_noninteractive_or_echoed_input(self):
        with patch("sys.stdin.isatty", return_value=False), patch("getpass.getpass") as read:
            with self.assertRaises(ValueError):
                enroll.private_input("prompt")
            read.assert_not_called()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("getpass.getpass", side_effect=lambda _: warnings.warn("echo", getpass.GetPassWarning)):
            with self.assertRaises(getpass.GetPassWarning):
                enroll.private_input("prompt")

    def test_deny_missing_consent_wrong_address_and_changed_subject(self):
        for answers in (("",), ("different",), (self.email, ""), (self.email, "yes")):
            self.interact(*answers)
        self.idp.get_user.return_value["UserAttributes"][1]["Value"] = "other"
        with self.assertRaises(ValueError):
            self.interact(self.email, "SEND")
        self.idp.get_user_attribute_verification_code.assert_not_called()
        self.idp.verify_user_attribute.assert_not_called()
        self.idp.set_user_mfa_preference.assert_not_called()

    def test_official_sdk_calls_once_and_confirm_readback(self):
        client = boto3.client("cognito-idp", region_name="ap-southeast-2",
                              config=Config(signature_version=UNSIGNED))
        with closing(client) as self.idp, Stubber(self.idp) as stub:
            token = {"AccessToken": self.access}
            params = dict(token, AttributeName="email")
            stub.add_response("get_user", self.account(), token)
            stub.add_response("get_user_attribute_verification_code", {}, params)
            stub.add_response("verify_user_attribute", {}, dict(params, Code=self.code))
            stub.add_response("get_user", self.account(True, True), token)
            self.assertIn("Authenticator active", self.interact(self.email, "SEND", self.code))
            stub.assert_no_pending_responses()

    def test_invalid_or_expired_code_never_resends(self):
        self.idp.verify_user_attribute.side_effect = self.idp.exceptions.CodeMismatchException
        self.assertIn("limit", self.interact(self.email, "SEND", self.code, self.code, self.code))
        self.assertEqual(self.idp.verify_user_attribute.call_count, 3)
        self.idp.verify_user_attribute.side_effect = self.idp.exceptions.ExpiredCodeException
        self.assertIn("expired", self.interact(self.email, "USE", self.code))
        self.idp.get_user_attribute_verification_code.assert_called_once()

    def test_existing_verification_skips_email_and_mfa_activation_needs_consent(self):
        self.idp.get_user.side_effect = [self.account(True), self.account(True), self.account(True, True)]
        self.assertIn("pending", self.interact(""))
        self.idp.set_user_mfa_preference.assert_not_called()
        self.assertIn("active", self.interact("ENABLE"))
        self.idp.set_user_mfa_preference.assert_called_once_with(
            AccessToken=self.access, SoftwareTokenMfaSettings={"Enabled": True, "PreferredMfa": True})
        self.idp.get_user_attribute_verification_code.assert_not_called()
        self.idp.verify_user_attribute.assert_not_called()

    def test_enrollment_tokens_bound_to_client_subject_nonce_and_self_service(self):
        pool = OfflinePool()
        client = pool.settings.cognito_client_id
        nonce = secrets.token_urlsafe(32)
        identity = pool.token(token_use="id", aud=client, nonce=nonce, email=self.email)
        access = pool.token(scope=enroll.ENROLLMENT_SCOPES)
        keys = jwt.PyJWKClient(pool.issuer + "/.well-known/jwks.json")
        with patch("urllib.request.build_opener", return_value=pool.transport):
            def validate(token, expected=nonce):
                return enroll.validate_session({"access_token": token, "id_token": identity},
                                               keys, pool.issuer, client, expected)
            self.assertEqual(validate(access), ("subject", self.email))
            with self.assertRaises(ValueError):
                validate(access, "wrong")
            for change in ({"sub": "other"}, {"client_id": "wrong"}, {"scope": enroll.API_SCOPES},
                           {"scope": enroll.ENROLLMENT_SCOPES + " blanket-run/access"}, {"aud": "other"}):
                with self.assertRaises(ValueError):
                    validate(pool.token(**({"scope": enroll.ENROLLMENT_SCOPES} | change)))

    def test_exchange_revokes_even_on_cancel_and_disables_message_retries(self):
        app_client = "offline"
        refresh = secrets.token_urlsafe(40)
        oauth = Mock()
        oauth.post.return_value.json.return_value = {"refresh_token": refresh, "access_token": self.access}
        domain = "blanket-run-abcdef123456"

        def login(prefix, client, exchange, *, enrollment):
            self.assertTrue(enrollment)
            login_url, _ = login_urls(prefix, client, "state", enrollment=enrollment)
            self.assertEqual(parse_qs(urlsplit(login_url).query)["scope"], [enroll.ENROLLMENT_SCOPES])
            exchange(secrets.token_urlsafe(40), secrets.token_urlsafe(48), secrets.token_urlsafe(32))

        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("boto3.client") as sdk, patch.object(httpx, "Client") as http, \
                patch.object(enroll, "browser_login", side_effect=login), \
                patch.object(enroll, "validate_session", return_value=("subject", self.email)), \
                patch.object(enroll, "verify_account", side_effect=EOFError):
            http.return_value.__enter__.return_value = oauth
            with self.assertRaises(EOFError):
                enroll.email_login(domain, app_client, "ap-southeast-2_Offline")
        config = sdk.call_args.kwargs["config"]
        self.assertEqual(config.retries["total_max_attempts"], 1)
        self.assertIs(config.signature_version, UNSIGNED)
        self.assertTrue(config.ignore_configured_endpoint_urls)
        self.assertEqual([c.args[0] for c in oauth.post.call_args_list], ["/oauth2/token", "/oauth2/revoke"])
        self.assertTrue(oauth.post.call_args.kwargs["data"]["token"] == refresh)
