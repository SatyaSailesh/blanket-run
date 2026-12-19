import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import httpx

from backend.app.config import Settings
from backend.app.contracts.blanket_run import Error
from backend.app.factory import create_app
from backend.app.security import Principal


class DispatchAPI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
        self.actor = Principal(sub="operator", role="admin")
        auth = Mock()
        auth.authenticate.side_effect = lambda token: self.actor
        self.app = create_app(
            Settings(database_path=Path(folder.name, "db.sqlite3")),
            identity_provider=auth, clock=lambda: self.now,
        )
        self.client = httpx.AsyncClient(
            base_url="http://localhost/api/v1/",
            transport=httpx.ASGITransport(app=self.app),
            headers={"Authorization": "Bearer synthetic"},
        )
        self.addAsyncCleanup(self.client.aclose)

    async def post(self, path, key, body):
        return await self.client.post(path, headers={"Idempotency-Key": key}, json=body)

    async def test_priority_visibility_urgency_and_time(self):
        first = (await self.client.get("priorities")).json()
        self.assertEqual(len(first), 10)
        scores = [s["priority"]["score"] for s in first]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.actor = Principal(sub="shelter", role="shelter", entity_id="S001")
        self.assertEqual((await self.client.get("priorities")).json(), [])
        request = await self.post("requests", "urgent", {
            "shelter_id": "S001", "requested_quantity": 5, "urgency": "high", "reason": "Cold",
        })
        self.assertEqual(request.json()["priority"]["urgency"], 100)
        self.now += timedelta(hours=24)
        ranked = (await self.client.get("priorities")).json()
        self.assertEqual([row["shelter_id"] for row in ranked], ["S001"])
        self.assertEqual(ranked[0]["priority"]["waiting"], 50)
        self.assertEqual((await self.client.get("shelters")).json(), ranked)
        self.assertIn(ranked[0]["priority"], [r["priority"] for r in (await self.client.get("requests")).json()])

    async def test_concurrent_same_key_approval_and_delivery_ownership(self):
        response = await self.post("allocations", "preview", {"request_id": "OPEN-S005"})
        plan = response.json()
        self.assertEqual(plan["candidates"][0]["route"]["source"], "simulated")
        before = (await self.client.get("dashboard")).json()
        self.assertEqual(before["available_blankets"], 5000)
        body = {"plan_id": plan["plan_id"]}
        a, b = await asyncio.gather(*(self.post("allocations/approve", "one", body) for _ in range(2)))
        self.assertEqual((a.status_code, b.status_code), (200, 200))
        self.assertEqual(a.json(), b.json())
        delivery, = a.json()["deliveries"]
        after = (await self.client.get("dashboard")).json()
        self.assertEqual(after["active_deliveries"], 1)
        self.assertEqual(after["reserved_blankets"], 15)
        self.assertEqual(after["available_blankets"], 4985)
        self.assertEqual(after["pending_requests"], 9)
        self.assertEqual(after["unmet_demand"], before["unmet_demand"] - 15)
        self.assertEqual(delivery["status"], "pending_acceptance")
        self.assertNotIn("reservation_id", delivery)
        url = "deliveries/" + delivery["delivery_id"]
        for role in ("shelter", "centre", "volunteer"):
            self.actor = Principal(sub=role, role=role, entity_id=delivery[role + "_id"])
            self.assertEqual((await self.client.get(url)).json(), delivery)
            self.assertIn(delivery, (await self.client.get("deliveries")).json())
            self.actor = Principal(sub=role, role=role, entity_id="unrelated")
            self.assertEqual((await self.client.get(url)).status_code, 403)
            self.assertEqual((await self.client.get("deliveries")).json(), [])

    async def test_invalid_targets_expiry_and_key_conflicts(self):
        self.assertEqual((await self.client.get("deliveries/missing")).status_code, 404)
        missing = await self.post("allocations", "missing", {"request_id": "absent"})
        self.assertEqual(missing.status_code, 404)
        missing = await self.post("allocations/approve", "missing", {"plan_id": "absent"})
        self.assertEqual(missing.status_code, 404)
        preview = await self.post("allocations", "same", {"request_id": "OPEN-S005"})
        conflict = await self.post("allocations", "same", {"request_id": "OPEN-S010"})
        self.assertEqual(conflict.status_code, 409)
        self.now += timedelta(minutes=5)
        expired = await self.post("allocations/approve", "approve", {"plan_id": preview.json()["plan_id"]})
        self.assertEqual(expired.status_code, 409)
        self.assertEqual(Error.model_validate(expired.json()).code, "CONFLICT")

    async def test_routing_failure_leaves_stock_and_demand_unchanged(self):
        before = self.app.state.repository.snapshot()
        provider = Mock()
        provider.route.side_effect = TimeoutError("internal")
        self.app.state.allocator.routes.provider = provider
        result = await self.post("allocations", "offline", {"request_id": "OPEN-S005"})
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("internal", Error.model_validate(result.json()).message)
        self.assertEqual(self.app.state.repository.snapshot(), before)
