"""Offline enrollment checks. No AWS credentials, real invitations or browser."""

import io
import secrets
import unittest
from contextlib import redirect_stderr
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from backend.scripts.cognito_enroll import Callback, Loopback, ORIGIN, login_urls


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

            def request(url, expected, host="localhost:5173"):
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
                    self.assertEqual(response.getheader("Location"), server.logout if expected == 303 else None)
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
            self.assertEqual(log.getvalue(), "")
