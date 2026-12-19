"""Explicit profile-based access for local operators. Lambda uses its execution role."""

import re

import boto3
from botocore.config import Config

from .config import Settings, synthetic_prefix
from .dynamo_repository import DynamoRepository, KEYS


def key_schema(key):
    return {
        "KeySchema": [{"AttributeName": key, "KeyType": "HASH"}],
        "AttributeDefinitions": [{"AttributeName": key, "AttributeType": "S"}],
    }


def check_tables(repo: DynamoRepository, region: str, account: str):
    """Check every table before accessing data. Never repair or create resources."""
    for name, key in KEYS.items():
        table = repo.table(name)
        info = repo.client.describe_table(TableName=table)["Table"]
        if (info["TableArn"] != f"arn:aws:dynamodb:{region}:{account}:table/{table}"
                or info["TableStatus"] != "ACTIVE"
                or any(info.get(k) != v for k, v in key_schema(key).items())
                or info.get("GlobalSecondaryIndexes") or info.get("LocalSecondaryIndexes")
                or info.get("BillingModeSummary", {}).get("BillingMode") != "PAY_PER_REQUEST"):
            raise ValueError(f"Unexpected DynamoDB configuration for {name}")


def connect(profile: str, region: str, account: str, prefix: str) -> DynamoRepository:
    if (not profile or not profile.strip() or not synthetic_prefix(prefix or "")
            or not re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+", region or "")
            or not re.fullmatch(r"[0-9]{12}", account or "")):
        raise ValueError("Require a named profile, region, expected account and synthetic table prefix")
    config = Config(ignore_configured_endpoint_urls=True, connect_timeout=3, read_timeout=10,
                    retries={"mode": "standard", "total_max_attempts": 3})
    session = boto3.Session(profile_name=profile, region_name=region)
    if session.client("sts", config=config).get_caller_identity()["Account"] != account:
        raise ValueError("AWS account mismatch")
    repo = DynamoRepository(session.client("dynamodb", config=config), prefix)
    check_tables(repo, region, account)
    return repo


def development_repository(settings: Settings) -> DynamoRepository:
    # Keep locally issued credentials confined to dedicated synthetic development tables.
    if (settings.app_env != "development" or not settings.local_jwt_secret
            or len(settings.local_jwt_secret.encode()) < 32
            or not (settings.table_prefix or "").endswith("-dev-synthetic")):
        raise ValueError("Development DynamoDB requires local authentication and a -dev-synthetic prefix")
    return connect(settings.aws_profile, settings.aws_region, settings.aws_expected_account,
                   settings.table_prefix)
