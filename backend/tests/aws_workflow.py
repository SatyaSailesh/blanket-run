"""Opt-in Step 9D rehearsal. Writes only to an approved, empty race stack."""

import argparse
import asyncio
import hashlib
import json
import re
import time
import unittest
from collections import Counter
from pathlib import Path
from threading import Lock

import boto3
import yaml
from botocore.config import Config
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.dynamo_access import check_tables
from backend.app.dynamo_repository import KEYS, DynamoRepository
from backend.scripts.dynamo_check import reconcile
from backend.tests.integration_flow import DonationToReceipt

REGION = "ap-southeast-2"
DEVELOPMENT = "blanket-run-dev-synthetic"
MAX_TEST_REQUESTS = 1800
MAX_TEST_TRANSACTIONS = 90


def guard_tables(operation, params, allowed):
    if operation in {"Scan", "GetItem"}:
        tables = {params["TableName"]}
    elif operation == "PutItem":
        table = params["TableName"]
        if (not table.endswith("-AuditEvents") or
                params.get("ConditionExpression") != "attribute_not_exists(#pk)" or
                params.get("ExpressionAttributeNames") != {"#pk": "event_id"} or
                params.get("Item", {}).get("operation") != {"S": "blockedConflict"}):
            raise ValueError("Only conditional conflict audit appends may use PutItem")
        tables = {table}
    elif operation == "TransactWriteItems":
        tables = set()
        for action in params["TransactItems"]:
            name, arguments = next(iter(action.items()))
            if name not in {"Put", "Update", "ConditionCheck"}:
                raise ValueError("Unexpected rehearsal transaction action")
            tables.add(arguments["TableName"])
    else:
        raise ValueError("Unexpected rehearsal DynamoDB operation")
    if not tables or not tables <= allowed:
        raise ValueError("DynamoDB request escaped the verified table allowlist")


class Meter:
    def __init__(self, client, allowed):
        self.allowed = allowed
        self.lock = Lock()
        self.sent = Counter()
        self.results = Counter()
        self.request_ids = set()
        self.capacity = Counter()
        self.events = client.meta.events
        self.events.register("before-parameter-build.dynamodb.*", self.before)
        self.events.register("after-call.dynamodb.*", self.after)

    def close(self):
        self.events.unregister("before-parameter-build.dynamodb.*", self.before)
        self.events.unregister("after-call.dynamodb.*", self.after)

    def before(self, params, model, **_):
        guard_tables(model.name, params, self.allowed)
        with self.lock:
            if (self.sent.total() >= MAX_TEST_REQUESTS or
                    model.name == "TransactWriteItems" and self.sent[model.name] >= MAX_TEST_TRANSACTIONS):
                raise RuntimeError("Rehearsal request limit reached")
            self.sent[model.name] += 1
        params["ReturnConsumedCapacity"] = "INDEXES"

    def after(self, parsed, model, **_):
        meta = parsed.get("ResponseMetadata", {})
        code = parsed.get("Error", {}).get("Code", str(meta.get("HTTPStatusCode")))
        consumed = parsed.get("ConsumedCapacity", [])
        if isinstance(consumed, dict):
            consumed = [consumed]
        with self.lock:
            self.results[f"{model.name}:{code}"] += 1
            if meta.get("RequestId"):
                self.request_ids.add(meta["RequestId"])
            for entry in consumed:
                self.capacity["total"] += entry.get("CapacityUnits", 0)
                self.capacity["reads"] += entry.get("ReadCapacityUnits", 0)
                self.capacity["writes"] += entry.get("WriteCapacityUnits", 0)


def checked_stack(cf, name, prefix, account):
    stack, = cf.describe_stacks(StackName=name)["Stacks"]
    expected_arn = f"arn:aws:cloudformation:{REGION}:{account}:stack/{name}/"
    parameters = {item["ParameterKey"]: item["ParameterValue"] for item in stack["Parameters"]}
    if (not stack["StackId"].startswith(expected_arn) or stack["StackStatus"] != "CREATE_COMPLETE"
            or parameters != {"TablePrefix": prefix}):
        raise ValueError("Stack identity or parameters do not match the rehearsal")
    resources = [
        resource for page in cf.get_paginator("list_stack_resources").paginate(StackName=stack["StackId"])
        for resource in page["StackResourceSummaries"]
    ]
    expected = {(name, f"{prefix}-{name}", "AWS::DynamoDB::Table", "CREATE_COMPLETE") for name in KEYS}
    actual = {(r["LogicalResourceId"], r["PhysicalResourceId"], r["ResourceType"], r["ResourceStatus"])
              for r in resources}
    if actual != expected or len(resources) != len(expected):
        raise ValueError("The rehearsal stack does not contain exactly the verified 17 tables")
    return {r["PhysicalResourceId"] for r in resources}


def fingerprint(client, repo):
    snapshot = {}
    for table, key in KEYS.items():
        rows = [row for page in client.get_paginator("scan").paginate(
            TableName=repo.table(table), ConsistentRead=True,
        ) for row in page["Items"]]
        snapshot[table] = sorted(rows, key=lambda row: row[key]["S"])
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    return {"records": sum(map(len, snapshot.values())), "sha256": hashlib.sha256(encoded).hexdigest()}


def contract_observer():
    spec = yaml.safe_load((Path(__file__).resolve().parents[2] / "docs/openapi.yaml").read_text(encoding="utf-8"))
    routes = [(re.compile("/".join("[^/]+" if segment.startswith("{") else re.escape(segment)
                                   for segment in path.split("/"))), definitions)
              for path, definitions in spec["paths"].items()]
    results = Counter()

    def observe(method, path, status, body):
        for pattern, definitions in routes:
            operation = definitions.get(method.lower())
            if operation and pattern.fullmatch("/" + path):
                schema = operation["responses"][str(status)]["content"]["application/json"]["schema"]
                validator = Draft202012Validator({**schema, "components": spec["components"]},
                                                 format_checker=FormatChecker())
                if not validator.is_valid(body):
                    raise ValueError(f"OpenAPI response validation failed: {operation['operationId']} {status}")
                results[f"{operation['operationId']}:{status}"] += 1
                return
        raise ValueError("HTTP response has no matching OpenAPI operation")

    return results, observe


def exercise(repo):
    class Workflow(DonationToReceipt, unittest.TestCase):
        pass

    flow = Workflow()
    flow.repo = repo
    statuses, observe = contract_observer()
    checkpoints = []

    def ledger(expected):
        current = reconcile(repo, None)
        fields = ("available", "reserved", "in_transit", "delivered")
        if tuple(current[k] for k in fields) != expected:
            raise ValueError("Repository reconciliation disagrees with HTTP dashboard")
        checkpoints.append(current)

    asyncio.run(flow.workflow(extended=True, observe=observe, ledger=ledger))
    return {"http": dict(statuses), "checkpoints": checkpoints}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--approved-account", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--allow-test-writes", action="store_true", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"blanket-run-9d-[a-f0-9]{8}-race-synthetic", args.prefix):
        parser.error("Only the approved Step 9D disposable prefix is allowed")
    if not re.fullmatch(r"[0-9]{12}", args.approved_account):
        parser.error("Expected an explicitly approved AWS account")

    cfg = Config(ignore_configured_endpoint_urls=True, connect_timeout=4, read_timeout=12,
                 retries={"total_max_attempts": 1})
    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    if session.client("sts", config=cfg).get_caller_identity()["Account"] != args.approved_account:
        raise ValueError("AWS account mismatch")
    allowed = checked_stack(session.client("cloudformation", config=cfg), args.prefix + "-db",
                            args.prefix, args.approved_account)
    client = session.client("dynamodb", config=cfg)
    repo = DynamoRepository(client, args.prefix)
    check_tables(repo, REGION, args.approved_account)
    meter = Meter(client, allowed)
    for name in KEYS:
        count = client.scan(TableName=repo.table(name), ConsistentRead=True, Select="COUNT", Limit=1)
        if count["Count"] or count.get("LastEvaluatedKey"):
            raise ValueError("Rehearsal tables must be empty")

    # Separate client with an SDK-level read-only guard for the development fingerprint.
    dev_client = session.client("dynamodb", config=cfg)
    dev = DynamoRepository(dev_client, DEVELOPMENT)
    dev_tables = {dev.table(name) for name in KEYS}

    def read_only(params, model, **_):
        if model.name != "Scan" or params.get("TableName") not in dev_tables:
            raise ValueError("Only scans of the development snapshot are allowed")

    dev_client.meta.events.register("before-parameter-build.dynamodb.*", read_only)
    before = fingerprint(dev_client, dev)
    if before["records"] < 1286:
        raise ValueError("Development snapshot is incomplete")

    start = time.perf_counter()
    try:
        evidence = exercise(repo)
    finally:
        after = fingerprint(dev_client, dev)
        print(json.dumps({"development_before": before, "development_after": after,
                          "matches": after == before}, sort_keys=True), flush=True)
        if before != after:
            raise ValueError("Development fingerprint changed during the rehearsal")
        print(json.dumps({"aws_requests": dict(meter.sent), "aws_results": dict(meter.results),
                          "requests_with_ids": len(meter.request_ids), "reported_capacity": meter.capacity,
                          "elapsed_seconds": round(time.perf_counter() - start, 3)}, sort_keys=True), flush=True)
    print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
