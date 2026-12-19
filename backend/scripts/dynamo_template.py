"""Offline CloudFormation handoff, derived from the repository's actual keys."""

import argparse
import json

from backend.app.config import BACKEND
from backend.app.dynamo_access import key_schema
from backend.app.dynamo_repository import KEYS

TEMPLATE = BACKEND / "aws" / "dynamodb.template.json"


def template():
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Blanket Run disposable synthetic DynamoDB tables only. No data or IAM resources.",
        "Parameters": {
            "TablePrefix": {
                "Type": "String", "AllowedPattern": "[a-z][a-z0-9-]*-(dev|race)-synthetic",
                "MaxLength": 61, "Description": "Unique prefix ending in -dev-synthetic or -race-synthetic",
            },
        },
        "Resources": {
            name: {
                "Type": "AWS::DynamoDB::Table",
                "DeletionPolicy": "Delete", "UpdateReplacePolicy": "Retain",
                "Properties": {
                    "TableName": {"Fn::Sub": "${TablePrefix}-" + name},
                    "BillingMode": "PAY_PER_REQUEST", "TableClass": "STANDARD",
                    **key_schema(key),
                    "Tags": [
                        {"Key": "Project", "Value": "blanket-run"},
                        {"Key": "Environment", "Value": {"Ref": "TablePrefix"}},
                        {"Key": "DataMode", "Value": "synthetic"},
                    ],
                },
            } for name, key in KEYS.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the local template only")
    args = parser.parse_args()
    body = json.dumps(template(), indent=2) + "\n"
    if args.write:
        TEMPLATE.parent.mkdir(exist_ok=True)
        TEMPLATE.write_text(body, encoding="utf-8")
    elif not TEMPLATE.exists() or TEMPLATE.read_text(encoding="utf-8") != body:
        parser.error("Template differs from repository. Regenerate with --write and review.")
    print(f"Verified {len(KEYS)} table definitions offline in {TEMPLATE.name}")


if __name__ == "__main__":
    main()
