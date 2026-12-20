"""One-time browser enrollment for the Sydney demo. Python 3, no AWS credentials."""

import argparse
import base64
import hashlib
import re
import secrets
import socket
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit


ORIGIN = "http://localhost:5173"


def login_urls(domain, client, state, *, verifier=None, nonce=None):
    if not re.fullmatch(r"blanket-run-[a-f0-9]{12,24}", domain) or not re.fullmatch(
        r"[a-zA-Z0-9]{1,128}", client
    ):
        raise ValueError("Expected a public domain prefix and client ID")
    base = f"https://{domain}.auth.ap-southeast-2.amazoncognito.com"
    # Only the operator smoke test retains a verifier for code exchange.
    digest = hashlib.sha256((verifier or secrets.token_urlsafe(48)).encode("ascii")).digest()
    authorize = base + "/oauth2/authorize?" + urlencode({
        "client_id": client, "response_type": "code", "scope": "openid email blanket-run/access",
        "redirect_uri": ORIGIN + "/auth/callback", "state": state,
        "nonce": nonce or secrets.token_urlsafe(32), "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(digest).decode("ascii").rstrip("="),
    })
    logout = base + "/logout?" + urlencode({"client_id": client, "logout_uri": ORIGIN + "/"})
    return authorize, logout


class Loopback(HTTPServer):
    allow_reuse_address = False
    finished = False
    returned = False
    exchange = None
    failed = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(3)
        return conn, address

    def handle_error(self, request, client_address):
        # Never log a request line, query parameters or callback traceback.
        pass


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_error(self, code, *args, **kwargs):
        self.reply(400, "Invalid enrollment request.")

    def reply(self, status, message="", location=None):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(message.encode())

    def do_GET(self):
        if self.headers.get_all("Host") != ["localhost:5173"]:
            return self.send_error(400)
        if self.path == "/" and self.server.returned:
            self.server.finished = True
            return self.reply(200, "Cognito returned from sign-out. Close this tab. "
                              "Your operator will check enrollment separately.")
        try:
            path = urlsplit(self.path)
            values = parse_qs(path.query, keep_blank_values=True, max_num_fields=8)
        except ValueError:
            return self.send_error(400)
        if (self.server.returned or path.scheme or path.netloc or path.path != "/auth/callback"
                or values.get("state") != [self.server.state] or "error" in values
                or len(values.get("code", [])) != 1 or not values["code"][0]):
            return self.send_error(400)
        self.server.returned = True
        if self.server.exchange is not None:
            try:
                self.server.exchange(values["code"][0])
            except Exception:
                # Even on failed exchange, discard details and end the hosted session.
                self.server.failed = True
        self.reply(303, location=self.server.logout)


def browser_login(domain, client, exchange=None):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48) if exchange else None
    nonce = secrets.token_urlsafe(32)
    login, logout = login_urls(domain, client, state, verifier=verifier, nonce=nonce)
    try:
        server = Loopback(("127.0.0.1", 5173), Callback)
    except OSError:
        raise SystemExit("Port 5173 unavailable. Stop the local frontend before sign-in.") from None
    with server:
        if exchange:
            server.exchange = lambda code: exchange(code, verifier, nonce)
        server.state, server.logout = state, logout
        server.timeout = 1
        print("Use the Cognito page in your browser. Enter no credentials in this terminal.")
        if not webbrowser.open_new_tab(login):
            raise SystemExit("No browser opened. Run this on your own desktop.")
        deadline = time.monotonic() + 900
        while not server.finished and time.monotonic() < deadline:
            server.handle_request()
        if not server.finished:
            raise SystemExit("Browser session timed out. Close the tab and check with the operator.")
        if server.failed:
            raise SystemExit("Browser returned from sign-out. The private exchange or checks failed.")
        print("Browser returned from sign-out.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", help="Public Cognito domain prefix")
    parser.add_argument("client", help="Public browser client ID")
    args = parser.parse_args()
    browser_login(args.domain, args.client)


if __name__ == "__main__":
    main()
