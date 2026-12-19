"""Render review material from the frozen contract. No AWS clients or changes."""

import json

import yaml

from backend.app.config import BACKEND
from backend.app.dynamo_repository import KEYS

# Replace placeholders in the reviewed deployment account. Keep roles separate.
REGION = "<region>"
ACCOUNT = "<account-id>"
PREFIX = "<prefix>"
BASE = f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{PREFIX}-"
CORE = "Centres Shelters Volunteers Requests Deliveries"
RESOURCES = CORE + " Reservations"
MANAGED = RESOURCES + " Donations Applications Plans"
SEED = CORE + " Donations Needs EmergencyScenarios UniqueContacts AuditEvents"


def tables(actions, names, *, transactional=False):
    statement = {
        "Effect": "Allow", "Action": ["dynamodb:" + op for op in actions.split()],
        "Resource": [BASE + name for name in names.split()],
    }
    if transactional:
        statement["Condition"] = {"StringEquals": {"dynamodb:EnclosingOperation": "TransactWriteItems"}}
    return statement


def policy(role, *statements):
    output = list(statements)
    if role in {"api", "expiry", "weather"}:
        output.append({
            "Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
            "Resource": f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/{PREFIX}-{role}:*",
        })
    return {"Version": "2012-10-17", "Statement": output}


def plan():
    spec = yaml.safe_load((BACKEND.parent / "docs/openapi.yaml").read_text(encoding="utf-8"))
    routes = {}
    for path, operations in spec["paths"].items():
        for verb, operation in operations.items():
            routes[verb.upper() + " /api/v1" + path] = (
                "NONE" if operation.get("security") == [] else "JWT"
            )
    business = [
        tables("GetItem", MANAGED + " VerificationCodes Idempotency UniqueContacts"),
        tables("Scan", CORE + " Donations Applications AuditEvents"),
        tables("PutItem", MANAGED + " Idempotency UniqueContacts", transactional=True),
        tables("PutItem", "AuditEvents"),
        tables("UpdateItem", MANAGED + " VerificationCodes", transactional=True),
        tables("ConditionCheckItem", "Centres Shelters Volunteers Requests Reservations Applications Deliveries",
               transactional=True),
        tables("DeleteItem", "UniqueContacts", transactional=True),
    ]
    api = policy(
        "api", *business, tables("GetItem", "Users"),
        {"Effect": "Allow", "Action": ["geo-routes:CalculateRoutes"],
         "Resource": f"arn:aws:geo-routes:{REGION}::provider/default"},
    )
    expiry = policy(
        "expiry", tables("Scan", "Reservations"), tables("GetItem", RESOURCES + " Idempotency"),
        tables("UpdateItem", RESOURCES, transactional=True),
        tables("PutItem", "AuditEvents Idempotency", transactional=True),
    )
    weather = policy(
        "weather", tables("Scan", "Shelters"), tables("GetItem", "Shelters WeatherCache Idempotency"),
        tables("UpdateItem ConditionCheckItem", "Shelters WeatherCache", transactional=True),
        tables("PutItem", "WeatherCache AuditEvents Idempotency", transactional=True),
    )
    importer = policy(
        "import", tables("Scan", " ".join(k for k in KEYS if k != "Users")),
        tables("PutItem", SEED, transactional=True),
    )
    metadata = policy("metadata", tables("DescribeTable", " ".join(KEYS)))
    verify = policy("verify", importer["Statement"][0], tables("GetItem", "Centres Deliveries"))
    # Local profile permissions for a dedicated synthetic stack only.
    development = policy("development", *business)
    race = policy(
        "race", tables("Scan", " ".join(k for k in KEYS if k != "Users")),
        dict(tables("Scan", "Users"), Condition={"StringEquals": {"dynamodb:Select": "COUNT"}}),
        tables("GetItem", CORE + " Plans Idempotency"),
        tables("PutItem", RESOURCES + " Plans UniqueContacts AuditEvents Idempotency", transactional=True),
        tables("UpdateItem", "Centres Shelters Volunteers Requests Plans", transactional=True),
        tables("ConditionCheckItem", "Requests", transactional=True),
    )
    return {
        "tables_string_partition_keys": KEYS,
        "handlers": {name: "backend.app.aws_runtime." + name + "_handler"
                     for name in ("api", "expiry", "weather")},
        "iam": {"api": api, "expiry": expiry, "weather": weather, "import": importer,
                "metadata": metadata, "verify": verify, "development": development, "race": race},
        "http_api": {
            "payloadFormatVersion": "2.0", "stage": "$default", "routes": routes,
            "jwt": {"issuer": "https://cognito-idp.<region>.amazonaws.com/<pool-id>",
                    "audience": ["<app-client-id>"], "authorizationScopes": ["blanket-run/access"]},
            "cors": {"allowOrigins": ["https://<frontend-host>"], "allowMethods": ["GET", "POST", "OPTIONS"],
                     "allowHeaders": ["Authorization", "Content-Type", "Idempotency-Key"]},
        },
    }


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
