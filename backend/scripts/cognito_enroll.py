"""Hosted Sydney demo enrollment. Optional private email verification needs no AWS profile."""

import argparse
import base64
import getpass
import hashlib
import logging
import re
import secrets
import socket
import sys
import time
import warnings
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit


ORIGIN = "http://localhost:5173"
SELF_SERVICE = "aws.cognito.signin.user.admin"
API_SCOPES = "openid email blanket-run/access"
ENROLLMENT_SCOPES = "openid email " + SELF_SERVICE


def login_urls(domain, client, state, *, verifier=None, nonce=None, enrollment=False):
    if not re.fullmatch(r"blanket-run-[a-f0-9]{12,24}", domain) or not re.fullmatch(
        r"[a-zA-Z0-9]{1,128}", client
    ):
        raise ValueError("Expected a public domain prefix and client ID")
    base = f"https://{domain}.auth.ap-southeast-2.amazoncognito.com"
    # A login without an exchange callback deliberately discards its verifier.
    digest = hashlib.sha256((verifier or secrets.token_urlsafe(48)).encode("ascii")).digest()
    authorize = base + "/oauth2/authorize?" + urlencode({
        "client_id": client, "response_type": "code",
        "scope": ENROLLMENT_SCOPES if enrollment else API_SCOPES,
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
    enrollment = False
    pending_code = None
    ready_to_logout = False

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

    def reply(self, status, message="", location=None, refresh=False):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(message.encode())))
        if location:
            self.send_header("Location", location)
        if refresh:
            self.send_header("Refresh", "2; url=/signout")
        self.end_headers()
        self.wfile.write(message.encode())

    def exchange(self, code):
        try:
            self.server.exchange(code)
        except (Exception, KeyboardInterrupt):
            # Still end the hosted session. Do not display exceptions with user data.
            self.server.failed = True

    def do_GET(self):
        if self.headers.get_all("Host") != ["localhost:5173"]:
            return self.send_error(400)
        if self.path == "/continue" and self.server.pending_code:
            code, self.server.pending_code = self.server.pending_code, None
            self.reply(200, "Return to your private terminal to complete verification. "
                       "Leave this tab open for sign-out.", refresh=True)
            self.wfile.flush()
            self.exchange(code)
            self.server.ready_to_logout = True
            return
        if self.path == "/signout" and self.server.ready_to_logout:
            return self.reply(303, location=self.server.logout)
        if self.path == "/" and self.server.ready_to_logout:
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
        if self.server.enrollment:
            # Remove the query from the active page before waiting for private input.
            self.server.pending_code = values["code"][0]
            return self.reply(303, location="/continue")
        if self.server.exchange is not None:
            self.exchange(values["code"][0])
        self.server.ready_to_logout = True
        self.reply(303, location=self.server.logout)


def browser_login(domain, client, exchange=None, *, enrollment=False):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48) if exchange else None
    nonce = secrets.token_urlsafe(32)
    login, logout = login_urls(domain, client, state, verifier=verifier, nonce=nonce, enrollment=enrollment)
    try:
        server = Loopback(("127.0.0.1", 5173), Callback)
    except OSError:
        raise SystemExit("Port 5173 unavailable. Stop the local frontend before sign-in.") from None
    with server:
        server.enrollment = enrollment
        if exchange:
            server.exchange = lambda code: exchange(code, verifier, nonce)
        server.state, server.logout = state, logout
        server.timeout = 1
        print("Enter passwords and authenticator codes only on", urlsplit(login).hostname)
        if enrollment:
            print("After sign-in, return here for the private email prompt. Keep the browser open.")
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


def private_input(prompt):
    # getpass normally falls back to echoed input when a terminal is unavailable.
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("Interactive terminal required")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt).strip()


def read_account(idp, access, subject, email):
    user = idp.get_user(AccessToken=access)
    attributes = {a["Name"]: a["Value"] for a in user["UserAttributes"]}
    if attributes.get("sub") != subject or attributes.get("email") != email:
        raise ValueError("Unexpected account")
    return (attributes.get("email_verified") == "true",
            "SOFTWARE_TOKEN_MFA" in user.get("UserMFASettingList", []))


def verify_account(idp, access, subject, email):
    verified, mfa = read_account(idp, access, subject, email)
    if not verified:
        print("All responses below are hidden. Type the invited email to check the signed-in account.")
        if private_input("Email (blank cancels) > ").casefold() != email.casefold():
            print("Email did not match or verification was cancelled. No message requested.")
            return
        choice = private_input("Type SEND to request one verification email, USE for an existing code, "
                               "or Enter to cancel > ")
        if choice == "SEND":
            idp.get_user_attribute_verification_code(AccessToken=access, AttributeName="email")
            print("One email requested. No automatic resends.")
        elif choice != "USE":
            print("Cancelled. No message requested.")
            return
        for _ in range(3):
            code = private_input("Email code only (blank cancels) > ")
            if not code:
                print("Verification cancelled.")
                return
            try:
                idp.verify_user_attribute(AccessToken=access, AttributeName="email", Code=code)
            except idp.exceptions.CodeMismatchException:
                print("Code did not match.")
                continue
            except idp.exceptions.ExpiredCodeException:
                print("Code expired. Start a new session when ready.")
                return
            finally:
                del code
            break
        else:
            print("Attempt limit reached. No additional email requested.")
            return
        verified, mfa = read_account(idp, access, subject, email)
    if not verified:
        print("Email verification is still pending.")
        return
    print("Cognito confirmed email verification.")
    if not mfa:
        print("Cognito does not report active software MFA. Only proceed if you already registered "
              "an authenticator on Cognito.")
        if private_input("Type ENABLE to activate that registered authenticator, or Enter to skip > ") == "ENABLE":
            # This operation cannot create, reset or replace an authenticator.
            idp.set_user_mfa_preference(AccessToken=access, SoftwareTokenMfaSettings={
                "Enabled": True, "PreferredMfa": True,
            })
            _, mfa = read_account(idp, access, subject, email)
    print("Authenticator active." if mfa else "Authenticator pending. Complete setup on Cognito.")


def validate_session(tokens, keys, issuer, client, nonce):
    import jwt

    def decode(token, use):
        header = jwt.get_unverified_header(token)
        if (header.get("alg") != "RS256" or not re.fullmatch(r"[A-Za-z0-9+/=_-]{1,256}", header["kid"])
                or {"crit", "jku", "jwk", "x5u", "x5c"}.intersection(header)):
            raise ValueError("Invalid header")
        claims = jwt.decode(token, keys.get_signing_key(header["kid"]).key,
                            algorithms=["RS256"], issuer=issuer, audience=client,
                            options={"require": ["iss", "iat", "exp", "sub", "token_use"],
                                     "verify_aud": use == "id", "strict_aud": True})
        if claims["token_use"] != use or not claims["sub"]:
            raise ValueError("Invalid token purpose")
        return claims

    identity = decode(tokens["id_token"], "id")
    access = decode(tokens["access_token"], "access")
    if (identity.get("nonce") != nonce or not identity.get("email")
            or identity["sub"] != access["sub"] or access.get("client_id") != client
            or access.get("aud", client) != client
            or set(access["scope"].split()) != set(ENROLLMENT_SCOPES.split())):
        raise ValueError("Unexpected verification session")
    return identity["sub"], identity["email"]


def email_login(domain, client, pool):
    import boto3
    import httpx
    import jwt
    from botocore import UNSIGNED
    from botocore.config import Config
    from botocore.exceptions import ClientError

    if not re.fullmatch(r"ap-southeast-2_[a-zA-Z0-9]+", pool):
        raise SystemExit("Use the Sydney pool ID.")
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise SystemExit("Run from a private interactive terminal with hidden input.")
    region = "ap-southeast-2"
    origin = f"https://cognito-idp.{region}.amazonaws.com"
    issuer = f"{origin}/{pool}"
    keys = jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)
    config = Config(signature_version=UNSIGNED, ignore_configured_endpoint_urls=True,
                    retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=10)
    # User access tokens authorize these operations. No IAM keys or operator profile.
    sdk = boto3.client("cognito-idp", region_name=region, config=config, endpoint_url=origin)
    with closing(sdk) as idp, \
            httpx.Client(base_url=f"https://{domain}.auth.{region}.amazoncognito.com",
                         follow_redirects=False, trust_env=False, timeout=10) as http:
        def exchange(code, verifier, nonce):
            result = http.post("/oauth2/token", data={
                "grant_type": "authorization_code", "client_id": client, "code": code,
                "code_verifier": verifier, "redirect_uri": ORIGIN + "/auth/callback",
            })
            result.raise_for_status()
            tokens = result.json()
            try:
                subject, email = validate_session(tokens, keys, issuer, client, nonce)
                verify_account(idp, tokens["access_token"], subject, email)
            except ClientError as error:
                messages = {
                    "LimitExceededException": "Cognito limit reached. Wait before trying again.",
                    "TooManyRequestsException": "Cognito rate limit reached. Wait before trying again.",
                    "NotAuthorizedException": "Session unavailable or expired. Sign in again.",
                    "CodeDeliveryFailureException": "Cognito could not deliver the email.",
                    "InvalidParameterException": "Check the registered email and authenticator setup.",
                }
                print(messages.get(error.response["Error"]["Code"], "Cognito verification was unsuccessful."))
                raise
            finally:
                http.post("/oauth2/revoke", data={"client_id": client,
                                                  "token": tokens["refresh_token"]}).raise_for_status()

        browser_login(domain, client, exchange, enrollment=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", help="Public Cognito domain prefix")
    parser.add_argument("client", help="Public browser client ID")
    parser.add_argument("--verify-email", metavar="POOL_ID", help="Interactive self-service verification")
    args = parser.parse_args()
    if not args.verify_email:
        browser_login(args.domain, args.client)
        return
    logging.disable(logging.CRITICAL)
    try:
        email_login(args.domain, args.client, args.verify_email)
    except ImportError:
        raise SystemExit("Install boto3, httpx and PyJWT[crypto] for private verification.") from None
    except (Exception, KeyboardInterrupt):
        raise SystemExit("Verification stopped. Close the browser session and check account status.") from None


if __name__ == "__main__":
    main()
