"""Operator-only hosted sign-in test. Never writes to DynamoDB or invites users."""

import argparse
import asyncio
import json
import logging
import re
import time

import boto3
import httpx
import jwt
from botocore.config import Config
from dotenv import dotenv_values

from backend.app.config import BACKEND, Settings
from backend.app.factory import create_app
from backend.scripts.cognito_enroll import ORIGIN, browser_login

REGION = "ap-southeast-2"
PROFILE = "blanket-run"
PREFIX = "blanket-run-dev-synthetic"
SCOPES = {"admin": None, "centre": "C002", "shelter": "S002", "volunteer": "V002", "donor": None}


def require(condition):
    if not condition:
        raise ValueError("Cognito demo check failed")


def runtime():
    # Load just the expected operator target. Do not inherit local JWT or routing settings.
    env = dotenv_values(BACKEND / ".env", interpolate=False)
    account = env.get("AWS_EXPECTED_ACCOUNT_ID") or ""
    require(re.fullmatch(r"[0-9]{12}", account) and env.get("AWS_REGION") == REGION
            and env.get("AWS_PROFILE") == PROFILE)
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    config = Config(ignore_configured_endpoint_urls=True, connect_timeout=4, read_timeout=10,
                    retries={"total_max_attempts": 1})
    require(session.client("sts", config=config).get_caller_identity()["Account"] == account)
    name = PREFIX + "-cognito"
    stack = session.client("cloudformation", config=config).describe_stacks(StackName=name)["Stacks"][0]
    require(stack["StackId"].startswith(f"arn:aws:cloudformation:{REGION}:{account}:stack/{name}/")
            and stack["StackStatus"] in {"CREATE_COMPLETE", "UPDATE_COMPLETE"}
            and stack["EnableTerminationProtection"])
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stack["Outputs"]}
    domain = outputs["HostedBaseUrl"].split(".")[0].removeprefix("https://")
    require(re.fullmatch(r"blanket-run-[a-f0-9]{12,24}", domain)
            and outputs["HostedBaseUrl"] == f"https://{domain}.auth.{REGION}.amazoncognito.com"
            and outputs["RedirectUri"] == ORIGIN + "/auth/callback" and outputs["LogoutUri"] == ORIGIN + "/")
    app = create_app(Settings(
        auth_mode="cognito", repository_backend="dynamodb", routing_mode="simulated",
        aws_profile=PROFILE, aws_region=REGION, aws_expected_account=account, table_prefix=PREFIX,
        cognito_user_pool_id=outputs["UserPoolId"], cognito_client_id=outputs["ClientId"],
        cognito_scope=outputs["AccessScope"],
    ))
    require(outputs["Issuer"] == app.state.identity_provider.issuer)
    return app, domain


def binding(app, role):
    repo = app.state.repository
    event = repo.lookup("AuditEvents", "demo-6b-prepare-" + role)
    require(event and event["operation"] == {"S": "prepareDemoBinding"})
    change, = json.loads(event["changes"]["S"])
    require(change["kind"] == "User" and change["before"] is None
            and change["after"] == {"role": role, "entity_id": SCOPES[role], "approved": False})
    subject = change["id"]
    row = repo.lookup("Users", subject)
    require(row and row["user_id"] == {"S": subject} and row["role"] == {"S": role}
            and row["issuer"] == {"S": app.state.identity_provider.issuer}
            and row.get("entity_id") == ({"S": SCOPES[role]} if SCOPES[role] else None))
    approved = row["approved"]["BOOL"]
    require(type(approved) is bool)
    return subject, approved


def claims(provider, token, use, subject):
    # Confirm the signed-in identity before any business read, even for pending grants.
    header = jwt.get_unverified_header(token)
    require(header["alg"] == "RS256" and re.fullmatch(r"[A-Za-z0-9+/=_-]{1,256}", header["kid"])
            and not {"crit", "jku", "jwk", "x5u", "x5c"}.intersection(header))
    key = provider.keys.get_signing_key(header["kid"])
    payload = jwt.decode(token, key.key, algorithms=["RS256"], issuer=provider.issuer,
                         audience=provider.client_id,
                         options={"require": ["exp", "iat", "iss", "sub", "token_use"],
                                  "verify_aud": use == "id"})
    require(payload["sub"] == subject and payload["token_use"] == use)
    if use == "access":
        require(payload["client_id"] == provider.client_id
                and payload.get("aud", provider.client_id) == provider.client_id
                and provider.scope in payload["scope"].split())
    return payload


async def dashboard_status(app, access):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://localhost/api/v1/") as api:
        return (await api.get("dashboard", headers={"Authorization": "Bearer " + access})).status_code


async def api_checks(app, role, access, identity, approved):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://localhost/api/v1/") as api:
        async def read(path, token, status):
            response = await api.get(path, headers={"Authorization": "Bearer " + token})
            print(path, response.status_code, flush=True)
            require(response.status_code == status and response.headers["cache-control"] == "no-store")
            return response.json()

        await read("dashboard", identity, 401)
        await read("dashboard", access, 200 if approved else 403)
        for delivery in ("DEL001", "DEL002"):
            visible = approved and (role == "admin" or (delivery == "DEL002" and SCOPES[role]))
            body = await read("deliveries/" + delivery, access, 200 if visible else 403)
            if visible:
                require(body["delivery_id"] == delivery)
                if SCOPES[role]:
                    require(body[role + "_id"] == SCOPES[role])
        if approved:
            await read("volunteers", access, 200 if role == "admin" else 403)
            if role == "donor":
                # The initial demo donor owns none of the 500 seed donations.
                require(await read("donations", access, 200) == [])


def exercise(app, role, http, code, verifier, nonce):
    provider = app.state.identity_provider
    client = provider.client_id
    subject, approved = binding(app, role)
    response = http.post("/oauth2/token", data={
        "grant_type": "authorization_code", "client_id": client, "redirect_uri": ORIGIN + "/auth/callback",
        "code": code, "code_verifier": verifier,
    })
    print("PKCE exchange", response.status_code, flush=True)
    require(response.status_code == 200)
    initial = response.json()
    current = initial["refresh_token"]

    def refresh(value):
        return http.post("/oauth2/token", data={"grant_type": "refresh_token",
                                               "client_id": client, "refresh_token": value})

    def revoke(value):
        result = http.post("/oauth2/revoke", data={"client_id": client, "token": value})
        print("Revocation", result.status_code, flush=True)
        require(result.status_code == 200)

    def rejected(value):
        result = refresh(value)
        if result.status_code == 200:
            revoke(result.json()["refresh_token"])
        require(result.status_code == 400 and result.json().get("error") == "invalid_grant")

    try:
        identity = claims(provider, initial["id_token"], "id", subject)
        require(identity["nonce"] == nonce)
        claims(provider, initial["access_token"], "access", subject)
        require(not approved or identity.get("email_verified") is True)
        print("Subject matched. Email verified", identity.get("email_verified") is True,
              "application approval", approved, flush=True)
        initial_status = asyncio.run(dashboard_status(app, initial["access_token"]))
        print("Initial access on dashboard", initial_status, flush=True)
        require(initial_status == (200 if approved else 403))
        rotated = refresh(current)
        print("Refresh", rotated.status_code, flush=True)
        require(rotated.status_code == 200)
        fresh = rotated.json()
        old, current = current, fresh["refresh_token"]
        require(current and current != old)
        claims(provider, fresh["access_token"], "access", subject)
        # The deployed public client has a five-second retry grace period.
        time.sleep(6)
        rejected(old)
        print("Rotated-out refresh token rejected", flush=True)
        asyncio.run(api_checks(app, role, fresh["access_token"], initial["id_token"], approved))
    finally:
        revoke(current)
    rejected(current)
    print("Revoked refresh token rejected. No application grants changed.", flush=True)
    # A local signature check cannot observe a Cognito revocation. Measure this
    # separately from the online refresh rejection, without caching the decision.
    status = asyncio.run(dashboard_status(app, fresh["access_token"]))
    print("FastAPI dashboard after Cognito revocation", status, flush=True)
    require(status in ({200, 401, 403} if approved else {401, 403}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=SCOPES, help="Expected demo role, never a grant")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        app, domain = runtime()
        binding(app, args.role)
        base = f"https://{domain}.auth.{REGION}.amazoncognito.com"
        print("Check the browser host before signing in", base, flush=True)
        with httpx.Client(base_url=base, timeout=10, follow_redirects=False, trust_env=False) as http:
            def exchange(code, verifier, nonce):
                exercise(app, args.role, http, code, verifier, nonce)

            browser_login(domain, app.state.identity_provider.client_id, exchange)
    except Exception:
        raise SystemExit("Stopped. Check the approved profile, stack, account and directory.") from None


if __name__ == "__main__":
    main()
