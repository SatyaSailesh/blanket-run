"""Opt-in emulator integration. This module never accepts a remote endpoint."""

import asyncio
import io
import json
import os
import re
import secrets
import socket
import subprocess
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import boto3
import httpx
import jwt
from botocore.config import Config

from backend.app.config import BACKEND, Settings
from backend.app.dynamo_repository import KEYS, DynamoRepository, _encode_record
from backend.app.factory import create_app
from backend.app.repositories import RuleViolation
from backend.app.security import AUDIENCE, ISSUER
from backend.tests.reservation_cases import ReservationCases
from backend.tests.retention_cases import RetentionCases
from backend.tests.cognito_support import OfflinePool
from backend.tests.test_phase2 import example as api_example
from backend.tests.lifecycle_cases import LifecycleCases, SHELTER
from backend.tests.weather_cases import WeatherCases
from backend.tests.integration_flow import DonationToReceipt
from backend.app.contracts.blanket_run import Completion, Delivery, Volunteer
from backend.app.records import VerificationCode
from backend.scripts.generate_dataset import generate
from backend.scripts.import_seed import import_or_verify
from backend.scripts.dynamo_check import reconcile, smoke
from backend.tests.aws_reservations import CASES, run_case
from backend.tests.aws_workflow import Meter, exercise
from backend.scripts.dynamo_template import template
from backend.scripts.cognito_smoke import api_checks


class LocalDynamoReservations(ReservationCases, LifecycleCases, WeatherCases, DonationToReceipt,
                              RetentionCases, unittest.TestCase):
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
        self.repo = self.tables()

    def test_step9d_guarded_workflow_against_emulator(self):
        meter = Meter(self.client, {self.repo.table(name) for name in KEYS})
        try:
            expected = exercise(self.repo)
        finally:
            meter.close()
        self.assertEqual(expected["checkpoints"][-1]["accepted"], 80)
        self.assertEqual(expected["checkpoints"][-1]["available"], 50)
        self.assertEqual(expected["http"]["verifyDonation:409"], 1)
        self.assertEqual(expected["http"]["approveAllocation:409"], 1)
        self.assertGreater(meter.results["TransactWriteItems:200"], 0)
        self.assertGreater(meter.capacity["total"], 0)

    def enable_routes(self):
        self.assertTrue(self.client.meta.endpoint_url.startswith("http://127.0.0.1:"))
        self.client.create_table(
            TableName=self.repo.table("RouteData"), BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "route_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "route_id", "AttributeType": "S"}],
        )
        self.repo.route_storage = True

    def operational_dump(self):
        return repr([self.client.scan(TableName=self.repo.table(name), ConsistentRead=True)["Items"]
                     for name in ("Plans", "Deliveries", "Idempotency", "AuditEvents", "Reservations")])

    def payload_count(self):
        return self.client.scan(TableName=self.repo.table("RouteData"), ConsistentRead=True)["Count"]

    def drop_payloads(self):
        self.repo.route_storage = False

    def reject_road_writes(self):
        send = self.client.transact_write_items

        def reject(**kwargs):
            for action in kwargs["TransactItems"]:
                put = action.get("Put", {})
                if put.get("TableName") == self.repo.table("RouteData"):
                    put["ConditionExpression"] = "attribute_exists(route_id)"
            return send(**kwargs)

        return patch.object(self.client, "transact_write_items", reject)

    def test_isolated_table_is_opt_in_and_condition_failure_rolls_everything_back(self):
        self.load_road()
        before = self.operational_dump()
        self.repo.route_storage = False
        with self.assertRaisesRegex(RuleViolation, "disabled"):
            self.plan(key="preview")
        self.assertEqual(before, self.operational_dump())
        self.repo.route_storage = True
        with self.reject_road_writes(), self.assertRaises(RuleViolation):
            self.plan(key="preview")
        self.assertEqual(before, self.operational_dump())
        self.assertEqual(self.payload_count(), 0)
        self.plan(key="preview")
        self.assertEqual(self.payload_count(), 1)

    def tables(self, suffix=""):
        repo = DynamoRepository(self.client, "test-" + secrets.token_hex(5) + suffix)
        for name, resource in template()["Resources"].items():
            props = resource["Properties"]
            self.client.create_table(
                TableName=repo.table(name), BillingMode=props["BillingMode"],
                KeySchema=props["KeySchema"], AttributeDefinitions=props["AttributeDefinitions"],
            )
        return repo

    def test_cloud_race_runner_refuses_dev_and_nonempty_stacks(self):
        with self.assertRaisesRegex(ValueError, "dedicated"):
            run_case(self.repo, "stock")
        for scenario in CASES:
            with self.subTest(scenario=scenario):
                repo = self.tables("-race-synthetic")
                result = run_case(repo, scenario)
                self.assertTrue(result["reconciled"])
                if scenario == "stock":
                    self.assertEqual((result["available"], result["reserved"]), (20, 30))
                with self.assertRaisesRegex(ValueError, "empty"):
                    run_case(repo, scenario)

    def test_ledger_reservation_custody_receipt_and_drift(self):
        self.prepare()
        self.assertEqual(reconcile(self.repo, None)["reserved"], 30)
        self.collect()
        self.assertEqual(reconcile(self.repo, None)["in_transit"], 30)
        self.act("completeDelivery", SHELTER, Completion(received_quantity=30, confirmation_code=self.issue()))
        self.assertEqual(reconcile(self.repo, None)["delivered"], 30)
        self.client.update_item(TableName=self.repo.table("Shelters"), Key={"shelter_id": {"S": "S0"}},
                                UpdateExpression="SET existing_blankets = :n",
                                ExpressionAttributeValues={":n": {"N": "0"}})
        with self.assertRaisesRegex(ValueError, "Shelter balance"):
            reconcile(self.repo, None)

    def test_dev_server_reads_seed_and_reconciles_partial_donation(self):
        seed = generate()
        import_or_verify(self.repo, seed, apply=True)
        settings = Settings(repository_backend="dynamodb", table_prefix="test-dev-synthetic",
                            auth_mode="local", local_jwt_secret=secrets.token_hex(32))
        now = int(time.time())
        token = jwt.encode(dict(sub="operator", role="admin", iss=ISSUER, aud=AUDIENCE, iat=now,
                                exp=now + 120), settings.local_jwt_secret, algorithm="HS256")
        with patch("backend.app.dynamo_access.connect", return_value=self.repo):
            app = create_app(settings)

        async def verify():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost/api/v1/",
                                         headers={"Authorization": "Bearer " + token}) as api:
                self.assertEqual((await api.get("dashboard")).json()["available_blankets"], 5000)
                donation = await api.post("donations", headers={"Idempotency-Key": "gift"},
                                          json={"centre_id": "C001", "quantity": 10, "donor_name": "Demo"})
                self.assertEqual(donation.status_code, 200)
                for _ in range(2):
                    result = await api.post("donations/" + donation.json()["donation_id"] + "/verify",
                                            headers={"Idempotency-Key": "receipt"}, json={"accepted_quantity": 7})
                    self.assertEqual(result.status_code, 200)
                self.assertEqual((await api.get("dashboard")).json()["available_blankets"], 5007)

        asyncio.run(verify())
        self.assertEqual(reconcile(self.repo, seed)["accepted"], 6007)
        with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
            import_or_verify(self.repo, seed, apply=True)

    def test_demo_delivery_matrix_with_offline_jwks_and_exported_records(self):
        self.assertTrue(self.client.meta.endpoint_url.startswith("http://127.0.0.1:"))
        fixtures = BACKEND.parent / "datasets"
        for table, model, field, wanted in (
            ("Deliveries", Delivery, "delivery_id", {"DEL001", "DEL002"}),
            ("Volunteers", Volunteer, "volunteer_id", {"V002"}),
        ):
            records = json.loads((fixtures / (table.lower() + ".json")).read_text(encoding="utf-8"))
            for record in records:
                if record[field] in wanted:
                    row = model.model_validate_json(json.dumps(record))
                    self.client.put_item(TableName=self.repo.table(table), Item=_encode_record(row, {}, 1))

        pool = OfflinePool()
        app = create_app(pool.settings, repository=self.repo)
        for role, entity, expected in (
            ("admin", None, (200, 200)), ("centre", "C002", (403, 200)),
            ("shelter", "S002", (403, 200)), ("volunteer", "V002", (403, 200)),
            ("donor", None, (403, 403)),
        ):
            with self.subTest(role=role), patch("urllib.request.build_opener", return_value=pool.transport):
                self.client.put_item(TableName=self.repo.table("Users"), Item=pool.binding(role, entity, role))
                with redirect_stdout(io.StringIO()) as output:
                    asyncio.run(api_checks(app, role, pool.token(role), pool.token(role, token_use="id"), True))
                for delivery, status in zip(("DEL001", "DEL002"), expected):
                    self.assertIn(f"deliveries/{delivery} {status}", output.getvalue())
        self.assertEqual(self.client.scan(TableName=self.repo.table("AuditEvents"))["Count"], 0)

    def test_grant_withdrawal_and_restore_with_the_same_access_token(self):
        self.assertTrue(self.client.meta.endpoint_url.startswith("http://127.0.0.1:"))
        pool = OfflinePool()
        app = create_app(pool.settings, repository=self.repo)
        subject = "isolated-donor"
        original = pool.binding("donor", sub=subject)
        table = self.repo.table("Users")
        self.client.put_item(TableName=table, Item=original,
                             ConditionExpression="attribute_not_exists(user_id)")
        token = pool.token(subject)

        def update(before, after):
            self.client.update_item(
                TableName=table, Key={"user_id": original["user_id"]},
                UpdateExpression="SET approved = :after",
                ConditionExpression="approved = :before AND issuer = :issuer AND #role = :role",
                ExpressionAttributeNames={"#role": "role"},
                ExpressionAttributeValues={":before": {"BOOL": before}, ":after": {"BOOL": after},
                                           ":issuer": original["issuer"], ":role": original["role"]},
            )

        async def verify():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://localhost/api/v1/",
                                         headers={"Authorization": "Bearer " + token}) as api:
                self.assertEqual((await api.get("dashboard")).status_code, 200)
                update(True, False)
                try:
                    denied = await api.get("dashboard")
                    self.assertEqual(denied.status_code, 403)
                    self.assertEqual(denied.json()["code"], "FORBIDDEN")
                finally:
                    update(False, True)
                self.assertEqual((await api.get("dashboard")).status_code, 200)

        with patch("urllib.request.build_opener", return_value=pool.transport):
            asyncio.run(verify())
        self.assertEqual(self.repo.lookup("Users", subject), original)

    def test_cognito_scopes_donor_ownership_and_volunteer_promotion(self):
        """Local-only directory provisioning and simulated dispatch on the original 17 tables."""
        self.assertTrue(self.client.meta.endpoint_url.startswith("http://127.0.0.1:"))
        self.load(stocks=(100, 50), capacities=(50, 50), requests=(30, 20))
        pool = OfflinePool()
        app = create_app(pool.settings, repository=self.repo)
        users = self.repo.table("Users")

        def grant(sub, role, entity=None):
            self.client.put_item(TableName=users, Item=pool.binding(role, entity, sub))

        async def verify():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://localhost/api/v1/") as api:
                async def call(sub, path, body=None, status=200, *, key=None):
                    token = pool.token(sub, role="admin", entity_id="V0", **{"cognito:groups": ["admin"]})
                    headers = {"Authorization": "Bearer " + token}
                    if body is None and key is None:
                        response = await api.get(path, headers=headers)
                    else:
                        headers["Idempotency-Key"] = key or secrets.token_hex(12)
                        response = await api.post(path, json=body, headers=headers)
                    self.assertEqual(response.status_code, status, (sub, path))
                    return response.json()

                await call("applicant", "dashboard", status=403)
                self.assertEqual(self.client.scan(TableName=users)["Count"], 0)
                grant("operator", "admin")
                grant("applicant", "donor")
                grant("other", "donor")
                for i in (0, 1):
                    grant(f"facility{i}", "centre", f"C{i}")
                    grant(f"recipient{i}", "shelter", f"S{i}")
                    grant(f"driver{i}", "volunteer", f"V{i}")
                self.assertEqual(len(await call("operator", "volunteers")), 2)
                await call("applicant", "volunteers", status=403)
                gift = await call("applicant", "donations", {"centre_id": "C0", "donor_name": "Test", "quantity": 2})
                self.assertEqual(await call("other", "donations"), [])
                self.assertEqual(await call("applicant", "donations"), [gift])
                self.assertEqual(await call("facility1", "donations"), [])
                self.assertEqual(await call("facility0", "donations"), [gift])
                await call("facility1", "donations/" + gift["donation_id"] + "/verify",
                           {"accepted_quantity": 2}, 403)
                self.assertEqual([r["request_id"] for r in await call("recipient0", "requests")], ["R0"])
                await call("recipient1", "requests", api_example("createRequest", shelter_id="S0"), 403)
                preview = await call("operator", "allocations", {"request_id": "R0"})
                task, = (await call("operator", "allocations/approve", {"plan_id": preview["plan_id"]}))["deliveries"]
                self.assertEqual(task["route"]["source"], "simulated")
                self.assertEqual(task["volunteer_id"], "V0")
                path = "deliveries/" + task["delivery_id"]
                await call("driver1", path + "/claim", status=403, key="claim")
                self.assertEqual(await call("driver1", "deliveries"), [])
                self.assertEqual(await call("recipient1", "deliveries"), [])
                self.assertEqual((await call("driver0", path + "/claim", key="claim"))["status"], "reserved")
                self.assertEqual((await call("operator", "dashboard"))["reserved_blankets"], 30)

                application = await call("applicant", "volunteers/apply", api_example("applyVolunteer"))
                self.assertEqual(application["status"], "pending_verification")
                review = "volunteer-applications/" + application["application_id"] + "/review"
                await call("applicant", review, api_example("reviewApplication"), 403)
                await call("operator", review, api_example("reviewApplication"))
                await call("applicant", "deliveries", status=403)
                added, = [v for v in await call("operator", "volunteers") if v["volunteer_id"] not in {"V0", "V1"}]
                grant("other", "volunteer", added["volunteer_id"])
                await call("other", "deliveries", status=403)
                grant("applicant", "volunteer", added["volunteer_id"])
                self.assertEqual(await call("applicant", "deliveries"), [])
                self.assertFalse(self.repo.route_storage)
                self.assertEqual(self.client.scan(TableName=users)["Count"], 9)

        with patch("urllib.request.build_opener", return_value=pool.transport):
            asyncio.run(verify())
        pool.transport.open.assert_called_once()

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
        with patch.object(self.client, "transact_write_items", side_effect=AssertionError("Unexpected write")):
            self.assertEqual(smoke(self.repo)["available_blankets"], 5000)
            self.assertEqual(reconcile(self.repo, seed), {
                "reconciled": True, "opening": 0, "accepted": 6000, "available": 5000, "reserved": 0,
                "delivered": 1000, "in_transit": 0, "active_drivers": 0, "centres": 20,
            })
        data = self.repo.snapshot()
        self.assertEqual(sum(c.available_blankets for c in data.centres), 5000)
        self.assertEqual(sum(d.received_quantity for d in data.deliveries), 1000)
        self.client.update_item(TableName=self.repo.table("Centres"), Key={"centre_id": {"S": "C001"}},
                                UpdateExpression="SET physical_stock = :n",
                                ExpressionAttributeValues={":n": {"N": "0"}})
        with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
            import_or_verify(self.repo, seed, apply=True)
        with self.assertRaisesRegex(ValueError, "Centre balance"):
            reconcile(self.repo, seed)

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
