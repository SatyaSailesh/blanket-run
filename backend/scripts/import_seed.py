"""Offline plan by default. Conditional import into a dedicated, idle synthetic prefix."""

import argparse
import hashlib
import json
import os
import secrets
from collections import Counter
from datetime import datetime, timezone
from itertools import batched

import boto3
from botocore.config import Config

from backend.app.config import synthetic_prefix
from backend.app.dynamo_access import connect
from backend.app.dynamo_repository import KEYS, TABLES, DynamoRepository, _decode, _encode_record, _item
from backend.app.records import IDS, contact
from backend.app.seed_data import Seed
from backend.scripts.generate_dataset import generate

BATCH = 80


def manifest(seed: Seed):
    seed.validate_history()
    rows = {}
    for record, private in seed.storage_rows():
        model = type(record)
        key = TABLES[model], getattr(record, IDS[model])
        rows[key] = _encode_record(record, private, 1)
        unique = contact(record, private)
        if unique:
            rows["UniqueContacts", unique] = _item({"key": unique, "owner": key[1]})
    return rows


def describe(rows):
    digest = hashlib.sha256()
    size = 0
    for key, item in sorted(rows.items()):
        raw = json.dumps([key, item], sort_keys=True, separators=(",", ":")).encode()
        digest.update(raw)
        size += len(raw)
    return {"sha256": digest.hexdigest(), "tables": dict(Counter(t for t, _ in rows)),
            "rows": len(rows), "encoded_bytes": size, "transactions": (len(rows) + BATCH - 1) // BATCH}


def _read(repo):
    # Scan all application tables except the separately managed Cognito directory.
    for table, pk in KEYS.items():
        if table == "Users":
            continue
        args = dict(TableName=repo.table(table), ConsistentRead=True)
        while True:
            page = repo.client.scan(**args)
            for item in page["Items"]:
                yield (table, item[pk]["S"]), item
            if "LastEvaluatedKey" not in page:
                break
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _values(item):
    return {k: _decode(v) for k, v in item.items()}


def import_or_verify(repo: DynamoRepository, seed: Seed, *, apply=False):
    """A complete chunk and its audit marker either both exist or both stay absent."""
    rows = manifest(seed)
    summary = describe(rows)
    chunks = list(batched(sorted(rows), BATCH))
    markers = {}
    for number, chunk in enumerate(chunks):
        event = f"initialize-{summary['sha256']}-{number}"
        markers["AuditEvents", event] = {
            "event_id": event, "actor": "synthetic-seed", "role": "admin", "operation": "initialize",
            "changes": json.dumps({"sha256": summary["sha256"], "chunk": number, "rows": len(chunk)}),
        }

    def pending():
        present = set()
        for key, item in _read(repo):
            actual = _values(item)
            if key in markers:
                if not actual.pop("occurred_at", None) or actual != markers[key]:
                    raise ValueError("Import audit mismatch")
            elif key not in rows or actual != _values(rows[key]):
                raise ValueError(f"Unexpected or modified {key[0]} data. Refusing to overwrite.")
            present.add(key)
        missing = []
        for chunk, marker in zip(chunks, markers, strict=True):
            keys = set(chunk) | {marker}
            if keys <= present:
                continue
            if keys & present:
                raise ValueError("Incomplete import transaction. Investigate this prefix.")
            missing.append((chunk, marker))
        return missing

    work = pending()
    if work and not apply:
        raise ValueError(f"Reconciliation failed. {len(work)} import chunks missing.")
    for chunk, marker in work:
        actions = [repo.create(table, rows[table, pk]) for table, pk in chunk]
        audit = dict(markers[marker], occurred_at=datetime.now(timezone.utc).isoformat())
        actions.append(repo.create("AuditEvents", _item(audit)))
        repo.client.transact_write_items(TransactItems=actions)
    if work and pending():
        raise ValueError("Import incomplete")
    return dict(summary, transactions_written=len(work), reconciled=True, inventory=seed.summary())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["plan", "apply", "verify"], nargs="?", default="plan")
    parser.add_argument("--prefix")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--local-port", type=int)
    target.add_argument("--approved-account")
    parser.add_argument("--region")
    parser.add_argument("--profile", default=os.environ.get("AWS_PROFILE", "blanket-run"))
    parser.add_argument("--expected-sha256", help="Required for an AWS apply. Use the reviewed offline plan.")
    args = parser.parse_args()
    seed = generate()
    if args.operation == "plan":
        print(json.dumps(describe(manifest(seed)), indent=2))
        return
    if not args.prefix or not synthetic_prefix(args.prefix):
        parser.error("Use a dedicated environment prefix ending in -synthetic")
    if args.local_port and 1 <= args.local_port <= 65535:
        client = boto3.client(
            "dynamodb", endpoint_url=f"http://127.0.0.1:{args.local_port}", region_name="ap-south-1",
            aws_access_key_id=secrets.token_hex(10), aws_secret_access_key=secrets.token_hex(20),
            config=Config(proxies={}),
        )
        repo = DynamoRepository(client, args.prefix)
    elif args.approved_account and args.region:
        if args.prefix.endswith("-race-synthetic"):
            parser.error("Reservation test tables cannot receive a dataset import")
        if args.operation == "apply" and args.expected_sha256 != describe(manifest(seed))["sha256"]:
            parser.error("Provide --expected-sha256 matching the reviewed offline plan")
        repo = connect(args.profile, args.region, args.approved_account, args.prefix)
    else:
        parser.error("Explicit local port or approved AWS account and region required")
    print(json.dumps(import_or_verify(repo, seed, apply=args.operation == "apply"), indent=2))


if __name__ == "__main__":
    main()
