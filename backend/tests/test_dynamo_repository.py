"""Entirely mocked I/O, with real Boto3 request-shape validation."""

import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

import botocore.session
from botocore.exceptions import ClientError, EndpointConnectionError
from botocore.validate import validate_parameters

from backend.app.contracts.blanket_run import (
    AllocationCandidate, AllocationPlan, Centre, Delivery, Shelter, ShelterRequest, Volunteer,
)
from backend.app.dynamo_repository import DynamoRepository, TABLES, _encode_record
from backend.app.matching import journey_inputs
from backend.app.repositories import RuleViolation
from backend.app.reservations import reserve
from backend.app.routing import SimulatedRouting
from backend.tests.reservation_cases import ACTOR, example


class MockedDynamoTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.repo = DynamoRepository(self.client, "test")
        self.c, self.v, self.s = example(Centre), example(Volunteer), example(Shelter)
        self.r = example(ShelterRequest)
        self.inputs = journey_inputs(self.v, self.c, self.s)
        self.candidate = example(AllocationCandidate, quantity=30,
                                 route=SimulatedRouting().route(self.v, self.c, self.s).model_dump(mode="json"))
        self.plan = example(AllocationPlan, candidates=[self.candidate.model_dump(mode="json")])
        self.items = {}
        for obj in (self.c, self.v, self.s, self.r, self.plan):
            details = {"budget": 30} if obj == self.plan else {}
            self.items[self.repo.table(TABLES[type(obj)])] = _encode_record(obj, details, 7)

        def read(TableName, Key, ConsistentRead):
            self.assertTrue(ConsistentRead)
            return {"Item": self.items[TableName]} if TableName in self.items else {}

        self.client.get_item.side_effect = read

    def submit(self):
        return self.repo.execute(ACTOR, "approveAllocation.task.0", "approval", "fingerprint", Delivery,
                                 lambda tx: reserve(
                                     tx, self.plan.plan_id, "owner", 0, self.candidate, self.inputs,
                                     datetime(2026, 12, 18, tzinfo=timezone.utc), 900,
                                 ))

    def test_atomic_conditional_write_has_all_resources_audit_and_replay(self):
        result = self.submit()
        self.assertEqual(result.quantity, 30)
        self.client.transact_write_items.assert_called_once()
        params = self.client.transact_write_items.call_args.kwargs
        model = botocore.session.get_session().get_service_model("dynamodb")
        validate_parameters(params, model.operation_model("TransactWriteItems").input_shape)
        actions = params["TransactItems"]
        self.assertEqual(len(actions), 9)
        by_table = {item["TableName"]: item for action in actions for item in action.values()}
        self.assertEqual(set(by_table), {self.repo.table(name) for name in (
            "Centres", "Volunteers", "Shelters", "Requests", "Plans",
            "Reservations", "Deliveries", "Idempotency", "AuditEvents",
        )})
        for name in ("Centres", "Shelters", "Requests", "Volunteers", "Plans"):
            update = by_table[self.repo.table(name)]
            self.assertIn("#version = :expected", update["ConditionExpression"])
            self.assertEqual(update["ExpressionAttributeValues"][":expected"], {"N": "7"})
        for name in ("Reservations", "Deliveries", "AuditEvents", "Idempotency"):
            self.assertIn("attribute_not_exists", by_table[self.repo.table(name)]["ConditionExpression"])
        self.items["test-Idempotency"] = by_table["test-Idempotency"]["Item"]
        self.assertEqual(self.submit(), result)
        self.client.transact_write_items.assert_called_once()

    def test_conditional_conflict_bounded_and_dependency_error_distinct(self):
        self.client.transact_write_items.side_effect = ClientError({
            "Error": {"Code": "TransactionCanceledException"},
            "CancellationReasons": [{"Code": "ConditionalCheckFailed"}],
        }, "TransactWriteItems")
        with self.assertRaises(RuleViolation) as conflict:
            self.submit()
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(self.client.transact_write_items.call_count, 3)
        self.client.transact_write_items.side_effect = EndpointConnectionError(endpoint_url="offline")
        with self.assertRaises(RuleViolation) as failure:
            self.submit()
        self.assertEqual(failure.exception.status, 503)

    def test_changed_stock_is_reread_after_conflict(self):
        def change_stock(**kwargs):
            changed = self.c.model_copy(update={"available_blankets": 0, "reserved_blankets": 150})
            self.items["test-Centres"] = _encode_record(changed, {}, 8)
            raise ClientError({"Error": {"Code": "TransactionCanceledException"}}, "TransactWriteItems")

        self.client.transact_write_items.side_effect = change_stock
        with self.assertRaises(RuleViolation) as conflict:
            self.submit()
        self.assertEqual(conflict.exception.status, 409)
        self.client.transact_write_items.assert_called_once()
