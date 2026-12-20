"""Offline tests for the rehearsal write boundary."""

import unittest

from backend.tests.aws_workflow import guard_tables


class WorkflowGuardTests(unittest.TestCase):
    def test_reject_development_table_in_transaction(self):
        allowed = {"blanket-run-9d-a1b2c3d4-race-synthetic-Centres"}
        good, = allowed
        guard_tables("TransactWriteItems", {"TransactItems": [{"Update": {"TableName": good}}]}, allowed)
        with self.assertRaisesRegex(ValueError, "escaped"):
            guard_tables("TransactWriteItems", {"TransactItems": [
                {"Update": {"TableName": good}},
                {"Put": {"TableName": "blanket-run-dev-synthetic-Centres"}},
            ]}, allowed)

    def test_reject_table_deletion_and_unreviewed_operations(self):
        allowed = {"isolated"}
        with self.assertRaisesRegex(ValueError, "Unexpected rehearsal transaction action"):
            guard_tables("TransactWriteItems", {"TransactItems": [{"Delete": {"TableName": "isolated"}}]}, allowed)
        with self.assertRaisesRegex(ValueError, "Unexpected rehearsal DynamoDB operation"):
            guard_tables("DeleteTable", {"TableName": "isolated"}, allowed)

    def test_only_conditional_conflict_audit_appends_are_allowed(self):
        audit = "isolated-AuditEvents"
        params = {"TableName": audit, "ConditionExpression": "attribute_not_exists(#pk)",
                  "ExpressionAttributeNames": {"#pk": "event_id"},
                  "Item": {"operation": {"S": "blockedConflict"}}}
        guard_tables("PutItem", params, {audit})
        with self.assertRaisesRegex(ValueError, "conflict audit"):
            guard_tables("PutItem", {**params, "Item": {"operation": {"S": "setup"}}}, {audit})
        with self.assertRaisesRegex(ValueError, "escaped"):
            guard_tables("PutItem", params, {"another-AuditEvents"})
