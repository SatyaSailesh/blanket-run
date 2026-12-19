"""Role-scoped HTTP workflow using a disposable SQLite store and the shared v1 schemas."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import httpx
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.config import Settings
from backend.app.contracts.blanket_run import Delivery, Error
from backend.app.factory import create_app
from backend.app.priority import PriorityPolicy
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.verification import issue_demo_code
from backend.tests.lifecycle_cases import CENTRE, DRIVER, REPORT, SHELTER, actor
from backend.tests.reservation_cases import ACTOR, ReservationCases
from backend.tests.test_phase2 import API


class LifecycleAPI(unittest.IsolatedAsyncioTestCase):
    load = ReservationCases.load

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = SQLiteRepository(Path(folder.name, "test.sqlite3"))
        with self.repo._transaction(setup=True):
            pass
        self.load(capacities=(50, 50), requests=(5,), shared_demand=35)
        auth = Mock()
        auth.authenticate.side_effect = lambda token: self.user
        self.app = create_app(Settings(priority=PriorityPolicy(medium=20, high=40)),
                              repository=self.repo, identity_provider=auth, clock=lambda: self.now)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                        base_url="http://localhost/api/v1/")
        self.addAsyncCleanup(self.client.aclose)
        self.schema = Draft202012Validator({
            "$ref": "#/components/schemas/Delivery", "components": API["components"],
        }, format_checker=FormatChecker())

    async def call(self, path, user=ACTOR, body=None, status=200, key=None, *, post=False):
        self.user = user
        headers = {"Authorization": "Bearer demo"}
        if post or body is not None:
            headers["Idempotency-Key"] = key or uuid4().hex
            result = await self.client.post(path, json=body, headers=headers)
        else:
            result = await self.client.get(path, headers=headers)
        self.assertEqual(result.status_code, status, result.text[:200])
        if status != 200:
            Error.model_validate_json(result.content)
        elif path.startswith("deliveries/"):
            self.schema.validate(result.json())
        return result.json()

    async def allocate(self):
        request = await self.call("requests", SHELTER, {
            "shelter_id": "S0", "requested_quantity": 30, "urgency": "high", "reason": "Cold",
        })
        self.assertEqual(request["priority"]["level"], "high")
        plan = await self.call("allocations", ACTOR, {"request_id": request["request_id"]})
        result = await self.call("allocations/approve", ACTOR, {"plan_id": plan["plan_id"]})
        task, = result["deliveries"]
        self.assertEqual(task["volunteer_id"], "V0")
        self.identity = task["delivery_id"]
        self.base = "deliveries/" + self.identity + "/"

    async def test_request_to_verified_handover_and_impact(self):
        await self.allocate()
        await self.call(self.base + "claim", actor("volunteer", "V1"), status=403, post=True)
        for step in ("claim", "start"):
            first = await self.call(self.base + step, DRIVER, key=step, post=True)
            self.assertEqual(await self.call(self.base + step, DRIVER, key=step, post=True), first)
        await self.call(self.base + "pickup", CENTRE, {"quantity": 30})
        loc = {"position": REPORT.position.model_dump(), "tracking_mode": "simulated"}
        moved = await self.call(self.base + "location", DRIVER, loc)
        self.assertEqual(moved["tracking_mode"], "simulated")
        self.assertEqual((await self.call("map"))["deliveries"], [moved])
        self.assertEqual((await self.call("dashboard"))["in_transit_blankets"], 30)
        self.assertEqual((await self.call("analytics"))["confirmed_deliveries"], 0)
        await self.call(self.base + "cancel", DRIVER, {"reason": "Emergency"}, 409)
        pending = await self.call(self.base + "emergency", DRIVER, REPORT.model_dump())
        self.assertEqual(pending["status"], "handover_pending")
        self.assertEqual((await self.call("dashboard"))["emergency_requests"], 1)
        code = issue_demo_code(self.repo, DRIVER, self.identity, self.now, backup_id="V1")
        body = {"backup_volunteer_id": "V1", "quantity": 30, "confirmation_code": code}
        task = await self.call(self.base + "handover", ACTOR, body, key="handover")
        self.assertEqual(await self.call(self.base + "handover", ACTOR, body, key="handover"), task)
        self.assertEqual(task["volunteer_id"], "V1")
        await self.call(self.base[:-1], DRIVER, status=403)
        self.assertEqual(await self.call(self.base[:-1], actor("volunteer", "V1")), task)
        code = issue_demo_code(self.repo, SHELTER, self.identity, self.now)
        self.assertNotIn(code, str(await self.call("map")))
        self.assertNotIn(code, str(await self.call("deliveries", SHELTER)))
        receipt = {"received_quantity": 30, "confirmation_code": code}
        await self.call(self.base + "complete", actor("shelter", "S1"), receipt, 403)
        done = await self.call(self.base + "complete", SHELTER, receipt, key="finish")
        self.assertEqual(await self.call(self.base + "complete", SHELTER, receipt, key="finish"), done)
        await self.call(self.base + "complete", SHELTER, receipt, 409)
        self.assertEqual((await self.call("map"))["deliveries"], [])
        summary = await self.call("dashboard")
        self.assertEqual((summary["delivered_blankets"], summary["active_deliveries"]), (30, 0))
        self.assertEqual(await self.call("analytics"), {
            "blocked_conflicts": 2, "confirmed_deliveries": 1, "data_mode": "synthetic",
            "demand_fulfilment_percent": 85.71, "critical_fulfilment_percent": 85.71,
            "total_distance_km": done["route"]["distance_km"],
        })
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["progress_percent"], 100)
        self.assertEqual((await self.call("shelters", SHELTER))[0]["existing_blankets"], 50)

    async def test_cancel_and_synthetic_map(self):
        await self.allocate()
        await self.call("map", DRIVER, status=403)
        await self.call("analytics", SHELTER, status=403)
        self.assertEqual((await self.call("map"))["deliveries"][0]["route"]["source"], "simulated")
        result = await self.call(self.base + "cancel", DRIVER, {"reason": "Unavailable"})
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual((await self.call("dashboard"))["available_blankets"], 100)
        self.assertEqual((await self.call("analytics"))["demand_fulfilment_percent"], 0)
        self.assertNotIn("verification-codes", str(self.app.openapi()["paths"]))
