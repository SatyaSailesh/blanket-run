"""Opt-in emulator integration. This module never accepts a remote endpoint."""

import os
import re
import secrets
import socket
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import boto3
from botocore.config import Config

from backend.app.config import BACKEND
from backend.app.dynamo_repository import DynamoRepository, KEYS
from backend.app.repositories import RuleViolation
from backend.tests.reservation_cases import ReservationCases
from backend.tests.lifecycle_cases import LifecycleCases, SHELTER
from backend.tests.weather_cases import WeatherCases
from backend.tests.integration_flow import DonationToReceipt
from backend.app.contracts.blanket_run import Completion
from backend.app.records import VerificationCode
from backend.scripts.generate_dataset import generate
from backend.scripts.import_seed import import_or_verify


class LocalDynamoReservations(ReservationCases, LifecycleCases, WeatherCases, DonationToReceipt, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jar = Path(os.environ.get(
            "DYNAMODB_LOCAL_JAR", BACKEND / ".local/dynamodb-local/DynamoDBLocal.jar",
        )).resolve(strict=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        # On Windows the Oracle PATH shim can spawn an orphaned java.exe.
        info = subprocess.run(
            ["java", "-XshowSettings:properties", "-version"], capture_output=True, text=True, check=True,
        )
        home = re.search(r"(?m)^\s*java\.home = (.+)$", info.stderr).group(1).strip()
        java = Path(home, "bin", "java.exe" if os.name == "nt" else "java")
        process = subprocess.Popen([
            str(java), "-Djava.library.path=./DynamoDBLocal_lib", "-jar", jar.name,
            "-sharedDb", "-inMemory", "-disableTelemetry", "-port", str(port),
        ], cwd=jar.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(process.wait, timeout=10)
        cls.addClassCleanup(process.terminate)
        for _ in range(200):
            if process.poll() is not None:
                raise RuntimeError("DynamoDB Local stopped during startup")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise TimeoutError("DynamoDB Local did not start")
        cls.client = boto3.client(
            "dynamodb", endpoint_url=f"http://127.0.0.1:{port}", region_name="ap-south-1",
            aws_access_key_id=secrets.token_hex(10), aws_secret_access_key=secrets.token_hex(20),
            config=Config(proxies={}, connect_timeout=2, read_timeout=45, retries={"total_max_attempts": 1}),
        )
        cls.addClassCleanup(cls.client.close)
        # The JVM can open the TCP socket before its first API request is ready.
        cls.client.list_tables(Limit=1)

    def setUp(self):
        self.repo = DynamoRepository(self.client, "test-" + secrets.token_hex(5))
        for name, key in KEYS.items():
            self.client.create_table(
                TableName=self.repo.table(name), BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": key, "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"}],
            )

    def test_condition_failing_mid_transaction_creates_no_partial_state(self):
        self.load()
        plan = self.plan()
        before = self.repo.snapshot()
        original = self.client.transact_write_items

        def reject(**kwargs):
            for action in kwargs["TransactItems"]:
                update = action.get("Update")
                if update and update["TableName"] == self.repo.table("Volunteers"):
                    update["ExpressionAttributeValues"][":expected"] = {"N": "9999"}
            return original(**kwargs)

        with patch.object(self.client, "transact_write_items", side_effect=reject):
            with self.assertRaises(RuleViolation) as failure:
                self.approve(plan, "rollback")
        self.assertEqual(failure.exception.status, 409)
        self.assertEqual(self.repo.snapshot(), before)
        for name, expected in (("Reservations", 0), ("AuditEvents", 2), ("Idempotency", 2)):
            self.assertEqual(self.client.scan(TableName=self.repo.table(name))["Count"], expected)
        self.assertEqual(self.approve(plan, "rollback").deliveries[0].quantity, 30)

    def test_import_interrupt_resume_reconcile_and_refuse_drift(self):
        seed = generate()
        original = self.client.transact_write_items
        calls = 0

        def stop(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise TimeoutError()
            return original(**kwargs)

        with patch.object(self.client, "transact_write_items", side_effect=stop):
            with self.assertRaises(TimeoutError):
                import_or_verify(self.repo, seed, apply=True)
        with self.assertRaises(ValueError):
            import_or_verify(self.repo, seed)
        result = import_or_verify(self.repo, seed, apply=True)
        self.assertEqual(result["transactions_written"], 14)
        self.assertEqual(result["rows"], 1270)
        self.assertEqual(import_or_verify(self.repo, seed, apply=True)["transactions_written"], 0)
        self.assertTrue(import_or_verify(self.repo, seed)["reconciled"])
        data = self.repo.snapshot()
        self.assertEqual(sum(c.available_blankets for c in data.centres), 5000)
        self.assertEqual(sum(d.received_quantity for d in data.deliveries), 1000)
        self.client.update_item(TableName=self.repo.table("Centres"), Key={"centre_id": {"S": "C001"}},
                                UpdateExpression="SET physical_stock = :n",
                                ExpressionAttributeValues={":n": {"N": "0"}})
        with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
            import_or_verify(self.repo, seed, apply=True)

    def test_rejected_completion_restores_code_and_custody(self):
        self.prepare()
        self.collect()
        body = Completion(received_quantity=30, confirmation_code=self.issue())
        original = self.client.transact_write_items

        def reject(**kwargs):
            for item in kwargs["TransactItems"]:
                action = item.get("Update", {})
                if action.get("TableName") == self.repo.table("Deliveries"):
                    action["ExpressionAttributeValues"][":expected"] = {"N": "9999"}
            return original(**kwargs)

        with patch.object(self.client, "transact_write_items", side_effect=reject):
            self.reject(409, "completeDelivery", SHELTER, body, "retry")
        self.assertFalse(self.repo.read(VerificationCode, self.identity)[0].used)
        self.conservation((70, 0, 30, 0))
        self.act("completeDelivery", SHELTER, body, "retry")
        self.conservation((70, 0, 0, 30))
        self.repo.record_conflict(SHELTER, "completeDelivery")
        self.assertEqual(self.repo.count_conflicts(), 1)
