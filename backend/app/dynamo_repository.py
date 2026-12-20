"""Boto3 low-level DynamoDB adapter for pre-existing, versioned tables.

The caller injects the client. No configuration lookup, table creation, or network
traffic occurs on import. Reads used to decide mutations are guarded at commit.
"""

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from time import sleep
from uuid import uuid4

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import BotoCoreError, ClientError

from .contracts.blanket_run import (
    AllocationPlan, Application, Centre, Delivery, Donation, Shelter, ShelterRequest, Volunteer,
)
from .records import (
    IDS, Reservation, VerificationCode, WeatherEntry, audit_details, contact, operational_details, summary,
)
from .repositories import RuleViolation, Snapshot
from .route_retention import RouteCodec, utc_now
from .seed_data import EmergencyCase, NeedRecord

TABLES = {
    Centre: "Centres", Shelter: "Shelters", Volunteer: "Volunteers",
    Application: "Applications", Donation: "Donations", ShelterRequest: "Requests",
    AllocationPlan: "Plans", Reservation: "Reservations", Delivery: "Deliveries",
    VerificationCode: "VerificationCodes", WeatherEntry: "WeatherCache",
    NeedRecord: "Needs", EmergencyCase: "EmergencyScenarios",
}
KEYS = {TABLES[model]: IDS[model] for model in TABLES}
KEYS.update(Users="user_id", AuditEvents="event_id", Idempotency="key", UniqueContacts="key")

_encode = TypeSerializer().serialize
_decode = TypeDeserializer().deserialize


def _item(values):
    return {key: _encode(value) for key, value in values.items()}


def _encode_record(record, details, version, routes=None):
    if routes is None:
        # Standalone encoders (e.g. synthetic import) cannot commit side records.
        routes = RouteCodec(lambda ref: None, utc_now)
        raw = routes.encode(record)
        if routes.pending:
            raise ValueError("Road data requires a transaction")
    else:
        raw = routes.encode(record)
    values = json.loads(raw, parse_float=Decimal)
    return _item(dict(values, version=version, private=json.dumps(details)))


def _decode_record(model, item, routes=None):
    def number(value):
        return int(value) if value == value.to_integral_value() else float(value)

    values = {field: _decode(item[field]) for field in model.model_fields}
    reader = routes or RouteCodec(lambda ref: None, utc_now)
    record = reader.decode(model, json.dumps(values, default=number))
    return record, json.loads(item["private"]["S"]), int(item["version"]["N"])


def _scope_key(actor, operation, key):
    return hashlib.sha256(json.dumps([actor.sub, operation, key]).encode()).hexdigest()


class DynamoTransaction:
    def __init__(self, repository):
        self.repo = repository
        self.reads = {}
        self.writes = {}
        self.contacts = {}
        self.changes = []
        self.routes = repository.route_codec()

    def _load(self, model, identity):
        key = model, identity
        if key not in self.reads:
            item = self.repo.lookup(TABLES[model], identity)
            if not item:
                raise RuleViolation(404, f"{model.__name__} not found")
            self.reads[key] = _decode_record(model, item, self.routes)
        return self.reads[key]

    def get(self, model, identity):
        return self._load(model, identity)[0]

    def details(self, model, identity):
        return self._load(model, identity)[1].copy()

    def list(self, model):
        return [record for record, _, _ in self.repo.scan(model)]

    def volunteer_registered_or_pending(self, volunteer_id):
        return bool(self.repo.lookup("Volunteers", volunteer_id)
                    or self.repo.lookup("UniqueContacts", "APPLICATION#" + volunteer_id))

    def insert(self, record, details=None):
        self._stage(None, record, details or {})

    def update(self, old, new, details=None):
        model = type(old)
        identity = getattr(old, IDS[model])
        current, private, _ = self._load(model, identity)
        if current != old or getattr(new, IDS[model]) != identity:
            raise RuleViolation(409, "Stale record")
        self._stage(old, new, private if details is None else details)

    def _stage(self, old, new, details):
        details = operational_details(new, details)
        model = type(new)
        identity = getattr(new, IDS[model])
        key = model, identity
        if key in self.writes:
            raise ValueError("Only one write per item is allowed")
        previous = contact(old, self.reads[key][1]) if old else None
        current = contact(new, details)
        if previous != current:
            # Application approval moves a single contact to its new owner.
            if previous:
                self.contacts[previous] = [identity, None]
            if current:
                self.contacts.setdefault(current, [None, None])[1] = identity
        if model is Application:
            # Scanning pending applications alone cannot serialize two submissions
            # by the same scoped volunteer with different contact numbers.
            guard = "APPLICATION#" + details["volunteer_id"]
            if old is None:
                self.contacts[guard] = [None, identity]
            elif new.status == "rejected":
                self.contacts[guard] = [identity, None]
        self.writes[key] = new, details
        self.changes.append({
            "kind": model.__name__, "id": identity, "before": summary(old) if old else None,
            "after": summary(new) | audit_details(details),
        })

    def actions(self):
        for (model, identity), (record, details) in self.writes.items():
            key = model, identity
            table = self.repo.table(TABLES[model])
            if key not in self.reads:
                yield self.repo.create(TABLES[model], _encode_record(record, details, 1, self.routes))
                continue
            old, _, version = self.reads[key]
            item = _encode_record(record, details, version + 1, self.routes)
            pk = {IDS[model]: item.pop(IDS[model])}
            names = {"#version": "version"}
            values = {":expected": _encode(version)}
            predicates = ["#version = :expected"]
            assignments = []
            for i, (field, value) in enumerate(item.items()):
                names[f"#f{i}"] = field
                values[f":v{i}"] = value
                assignments.append(f"#f{i} = :v{i}")
            # Version covers every field. Also bind eligibility and counters to
            # the exact values that passed the domain checks in this transaction.
            guards = {
                Centre: ("status", "available_blankets", "reserved_blankets", "physical_stock"),
                Shelter: ("status", "unallocated_demand", "committed_blankets",
                          "required_blankets", "existing_blankets"),
                ShelterRequest: ("status", "remaining_quantity", "committed_quantity"),
                Volunteer: ("status", "verification_status", "active_delivery_id", "capacity_blankets"),
                Delivery: ("status", "volunteer_id"), Reservation: ("status",),
                VerificationCode: ("used", "attempts", "purpose"),
            }
            for i, field in enumerate(guards.get(model, ())):
                names[f"#g{i}"] = field
                values[f":g{i}"] = _encode(getattr(old, field))
                predicates.append(f"#g{i} = :g{i}")
            yield {"Update": {
                "TableName": table, "Key": pk, "UpdateExpression": "SET " + ", ".join(assignments),
                "ConditionExpression": " AND ".join(predicates),
                "ExpressionAttributeNames": names, "ExpressionAttributeValues": values,
            }}
        for (model, identity), (_, _, version) in self.reads.items():
            if (model, identity) not in self.writes:
                yield {"ConditionCheck": {
                    "TableName": self.repo.table(TABLES[model]), "Key": _item({IDS[model]: identity}),
                    "ConditionExpression": "#v = :expected", "ExpressionAttributeNames": {"#v": "version"},
                    "ExpressionAttributeValues": {":expected": _encode(version)},
                }}
        for contact_id, (old, new) in self.contacts.items():
            if not old:
                yield self.repo.create("UniqueContacts", _item({"key": contact_id, "owner": new}))
            else:
                condition = {
                    "TableName": self.repo.table("UniqueContacts"),
                    "ConditionExpression": "#owner = :old",
                    "ExpressionAttributeNames": {"#owner": "owner"},
                    "ExpressionAttributeValues": {":old": _encode(old)},
                }
                if new:
                    yield {"Put": dict(condition, Item=_item({"key": contact_id, "owner": new}))}
                else:
                    yield {"Delete": dict(condition, Key=_item({"key": contact_id}))}


class DynamoRepository:
    # Leave headroom below the 400 KiB item limit for replay metadata.
    replay_limit = 380 * 1024

    def __init__(self, client, prefix: str, *, route_storage=False, route_clock=utc_now):
        if not prefix:
            raise ValueError("An environment-specific table prefix is required")
        self.client = client
        self.prefix = prefix
        self.route_storage = route_storage
        self.route_clock = route_clock

    def route_codec(self):
        return RouteCodec(self._fetch_route, self.route_clock)

    def _fetch_route(self, ref):
        if not self.route_storage:
            return None
        try:
            item = self.client.get_item(
                TableName=self.table("RouteData"), Key=_item({"route_id": ref}), ConsistentRead=True,
            ).get("Item")
        except (ClientError, BotoCoreError) as exc:
            raise RuleViolation(503, "Route storage unavailable") from exc
        if item:
            return int(item["expires_at"]["N"]), item["payload"]["S"]
        return None

    def _route_actions(self, routes):
        if routes.pending and not self.route_storage:
            raise RuleViolation(503, "Isolated road storage is disabled")
        for ref, (deadline, payload) in routes.pending.items():
            if len(payload.encode()) > self.replay_limit:
                raise RuleViolation(503, "Route exceeds the storage limit")
            yield {"Put": {
                "TableName": self.table("RouteData"),
                "Item": _item({"route_id": ref, "expires_at": deadline, "payload": payload}),
                "ConditionExpression": "attribute_not_exists(route_id)",
            }}

    def purge_routes(self):
        """Only the isolated table can be deleted from. Each delete rechecks expiry."""
        if not self.route_storage:
            raise RuleViolation(503, "Isolated road storage is disabled")
        deleted = 0
        table = self.table("RouteData")
        values = _item({":now": int(self.route_clock().timestamp())})
        pages = self.client.get_paginator("scan").paginate(
            TableName=table, ConsistentRead=True, ProjectionExpression="route_id",
            FilterExpression="expires_at <= :now", ExpressionAttributeValues=values,
        )
        for page in pages:
            for row in page["Items"]:
                try:
                    self.client.delete_item(
                        TableName=table, Key={"route_id": row["route_id"]},
                        ConditionExpression="expires_at <= :now", ExpressionAttributeValues=values,
                    )
                except self.client.exceptions.ConditionalCheckFailedException:
                    continue
                deleted += 1
        return deleted

    def table(self, name):
        return f"{self.prefix}-{name}"

    def create(self, name, item):
        return {"Put": {
            "TableName": self.table(name), "Item": item,
            "ConditionExpression": "attribute_not_exists(#pk)",
            "ExpressionAttributeNames": {"#pk": KEYS[name]},
        }}

    def lookup(self, name, identity):
        try:
            return self.client.get_item(
                TableName=self.table(name), Key=_item({KEYS[name]: identity}), ConsistentRead=True,
            ).get("Item")
        except (ClientError, BotoCoreError) as exc:
            raise RuleViolation(503, "Storage read unavailable") from exc

    def scan(self, model):
        params = {"TableName": self.table(TABLES[model]), "ConsistentRead": True}
        rows = []
        try:
            while True:
                page = self.client.scan(**params)
                rows.extend(_decode_record(model, item, self.route_codec()) for item in page["Items"])
                if not page.get("LastEvaluatedKey"):
                    return sorted(rows, key=lambda row: getattr(row[0], IDS[model]))
                params["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        except (ClientError, BotoCoreError) as exc:
            raise RuleViolation(503, "Storage scan unavailable") from exc

    def snapshot(self):
        return self.snapshot_for("all")

    def snapshot_for(self, operation: str):
        # Scans are advisory. Mutations always re-read and condition the relevant items.
        views = {
            "listCentres": {Centre}, "listVolunteers": {Volunteer},
            "listDonations": {Donation}, "listApplications": {Application},
            "listRequests": {Shelter, ShelterRequest}, "listPriorities": {Shelter, ShelterRequest},
            "listShelters": {Shelter, ShelterRequest}, "refreshWeather": {Shelter},
            "listDeliveries": {Delivery}, "getDelivery": {Delivery},
            "analytics": {Delivery, ShelterRequest},
            "planning": {Centre, Shelter, ShelterRequest, Volunteer},
            "recovery": {Centre, Shelter, Volunteer},
            "dashboard": {Centre, Shelter, ShelterRequest, Volunteer, Delivery},
            "getMap": {Centre, Shelter, ShelterRequest, Volunteer, Delivery},
        }
        selected = views.get(operation, TABLES)

        def rows(model):
            return self.scan(model) if model in selected else []

        def public(model):
            return [item for item, _, _ in rows(model)]

        donations = rows(Donation)
        requests = rows(ShelterRequest)
        return Snapshot(
            centres=public(Centre), shelters=public(Shelter), volunteers=public(Volunteer),
            deliveries=public(Delivery), applications=public(Application),
            requests=[r for r, _, _ in requests], donations=[d for d, _, _ in donations],
            donor_subjects={d.donation_id: p["owner"] for d, p, _ in donations},
            urgencies={r.request_id: p["urgency"] for r, p, _ in requests},
        )

    def read(self, model, identity):
        tx = DynamoTransaction(self)
        return tx.get(model, identity), tx.details(model, identity)

    def due(self, now):
        return [r for r, _, _ in self.scan(Reservation) if r.status == "active" and r.expires_at <= now]

    def record_conflict(self, actor, operation):
        try:
            self.client.put_item(**self.create("AuditEvents", _item({
                "event_id": uuid4().hex, "actor": actor.sub, "role": actor.role, "scope": actor.entity_id,
                "operation": "blockedConflict", "occurred_at": datetime.now(timezone.utc).isoformat(),
                "changes": json.dumps([{"rejected_operation": operation}]),
            }))["Put"])
        except (ClientError, BotoCoreError) as exc:
            raise RuleViolation(503, "Conflict counter unavailable") from exc

    def count_conflicts(self):
        params = dict(TableName=self.table("AuditEvents"), ConsistentRead=True, Select="COUNT",
                      FilterExpression="#op = :op", ExpressionAttributeNames={"#op": "operation"},
                      ExpressionAttributeValues={":op": _encode("blockedConflict")})
        total = 0
        try:
            while True:
                page = self.client.scan(**params)
                total += page["Count"]
                if not page.get("LastEvaluatedKey"):
                    return total
                params["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        except (ClientError, BotoCoreError) as exc:
            raise RuleViolation(503, "Conflict counter unavailable") from exc

    def replay(self, actor, operation, key, fingerprint, model):
        item = self.lookup("Idempotency", _scope_key(actor, operation, key))
        if item is None:
            return None
        if item["fingerprint"]["S"] != fingerprint:
            raise RuleViolation(409, "Idempotency key was used for a different request")
        return self.route_codec().decode(model, item["response"]["S"])

    def execute(self, actor, operation, key, fingerprint, result_model, change):
        scope = actor, operation, key, fingerprint, result_model
        for attempt in range(3):
            previous = self.replay(*scope)
            if previous is not None:
                return previous
            tx = DynamoTransaction(self)
            try:
                result = change(tx)
            except RuleViolation:
                # An overlapping same-key writer can commit between our reads.
                replay = self.replay(*scope)
                if replay is not None:
                    return replay
                raise
            event = uuid4().hex
            actions = list(tx.actions())
            actions.append(self.create("AuditEvents", _item({
                "event_id": event, "actor": actor.sub, "role": actor.role, "scope": actor.entity_id,
                "operation": operation, "occurred_at": datetime.now(timezone.utc).isoformat(),
                "changes": json.dumps(tx.changes),
            })))
            response = tx.routes.encode(result)
            if len(response.encode()) > self.replay_limit:
                raise RuleViolation(503, "Result exceeds the storage limit. Reduce the batch size.")
            actions.append(self.create("Idempotency", _item({
                "key": _scope_key(actor, operation, key), "fingerprint": fingerprint,
                "response": response, "event_id": event,
            })))
            actions.extend(self._route_actions(tx.routes))
            if len(actions) > 100 or (tx.routes.pending and len(json.dumps(actions).encode()) > 3_900_000):
                raise RuleViolation(503, "Route transaction exceeds the storage limit")
            try:
                self.client.transact_write_items(TransactItems=actions, ClientRequestToken=event)
                return tx.routes.result(result)
            except ClientError as exc:
                code = exc.response["Error"]["Code"]
                reasons = {r.get("Code") for r in exc.response.get("CancellationReasons", [])}
                if code not in {"TransactionCanceledException", "TransactionConflictException"} or (
                    reasons - {"ConditionalCheckFailed", "TransactionConflict", "None", None}
                ):
                    raise RuleViolation(503, "Storage transaction unavailable") from exc
                if attempt == 2:
                    replay = self.replay(*scope)
                    if replay is not None:
                        return replay
                    raise RuleViolation(409, "Concurrent change. Refresh or retry.") from exc
                sleep(.01 * (2 ** attempt))
            except BotoCoreError as exc:
                # Ambiguous outcome. The same caller key can safely recover it.
                raise RuleViolation(503, "Storage unavailable. Retry with the same key.") from exc
