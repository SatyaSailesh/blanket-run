"""Empty-store HTTP workflow shared by SQLite and the opt-in DynamoDB emulator."""

import asyncio
import secrets
import time
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import jwt

from backend.app.config import Settings
from backend.app.contracts.blanket_run import Application, VolunteerApply
from backend.app.management import Mutation
from backend.app.factory import create_app
from backend.app.repositories import RuleViolation
from backend.app.security import AUDIENCE, ISSUER, Principal
from backend.app.verification import issue_demo_code
from backend.tests.test_phase2 import example


class DonationToReceipt:
    def test_simultaneous_volunteer_applications_cannot_change_contact_to_duplicate(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        barrier = Barrier(2)
        applicant = Principal(sub="scoped", role="volunteer", entity_id="V001")

        def apply(index):
            profile = VolunteerApply.model_validate(example("applyVolunteer", contact_number=f"DEMO-{index}"))
            write = Mutation(self.repo, applicant, "applyVolunteer", uuid4().hex, {})
            barrier.wait(timeout=10)
            try:
                write.run(profile, Application, lambda service: service.apply(profile))
                return 200
            except RuleViolation as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(apply, (1, 2))), [200, 409])
        self.assertEqual(len(self.repo.snapshot().applications), 1)

    def test_donation_to_verified_receipt(self):
        asyncio.run(self.workflow())

    async def workflow(self):
        settings = Settings(auth_mode="local", local_jwt_secret=secrets.token_urlsafe(48))
        now = datetime.now(timezone.utc)
        app = create_app(settings, repository=self.repo, clock=lambda: now)
        admin = Principal(sub="operator", role="admin")
        codes = []
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost/api/v1/",
        ) as client:
            async def send(path, user=admin, body=None, *, post=False, key=None, status=200):
                timestamp = int(time.time())
                token = jwt.encode(dict(user.model_dump(), iss=ISSUER, aud=AUDIENCE, iat=timestamp,
                                        exp=timestamp + 120), settings.local_jwt_secret, algorithm="HS256")
                headers = {"Authorization": "Bearer " + token}
                if post or body is not None:
                    headers["Idempotency-Key"] = key or uuid4().hex
                    response = await client.post(path, json=body, headers=headers)
                else:
                    response = await client.get(path, headers=headers)
                self.assertEqual(response.status_code, status, path)
                self.assertTrue(all(code not in response.text for code in codes))
                return response.json()

            centre = await send("centres", body=example("createCentre", initial_stock=0))
            facility = await send("shelters", body=example("createShelter", location={
                "latitude": 28.62, "longitude": 77.21,
            }))
            cid, sid = centre["centre_id"], facility["shelter_id"]
            origin = Principal(sub="centre", role="centre", entity_id=cid)
            shelter = Principal(sub="shelter", role="shelter", entity_id=sid)
            drivers = [Principal(sub=v, role="volunteer", entity_id=v) for v in ("V1", "V2")]
            for v in drivers:
                form = example("applyVolunteer", contact_number="DEMO-" + v.sub)
                application = await send("volunteers/apply", v, form)
                path = "volunteer-applications/" + application["application_id"] + "/review"
                await send(path, body=example("reviewApplication"))

            donor = Principal(sub="donor", role="donor")
            gift = await send("donations", donor, {"centre_id": cid, "quantity": 30, "donor_name": "Demo"})
            self.assertEqual((await send("dashboard"))["available_blankets"], 0)
            for _ in range(2):
                await send("donations/" + gift["donation_id"] + "/verify", origin,
                           {"accepted_quantity": 30}, key="verify")
            self.assertEqual((await send("dashboard"))["available_blankets"], 30)
            request = await send("requests", shelter, {"shelter_id": sid, "requested_quantity": 30,
                                                        "urgency": "high", "reason": "Winter"})
            ranking, = await send("priorities")
            self.assertEqual(ranking["shelter_id"], sid)
            self.assertIn(request["request_id"], ranking["priority"]["explanation"])
            plan = await send("allocations", body={"request_id": request["request_id"]})
            self.assertEqual((await send("dashboard"))["reserved_blankets"], 0)
            approved = await send("allocations/approve", body={"plan_id": plan["plan_id"]})
            task, = approved["deliveries"]
            self.assertEqual((await send("dashboard"))["reserved_blankets"], 30)
            self.assertEqual(task["volunteer_id"], drivers[0].entity_id)
            did = task["delivery_id"]
            path = "deliveries/" + did + "/"
            await send(path + "claim", drivers[0], post=True)
            await send(path + "start", drivers[0], post=True)
            await send(path + "pickup", origin, {"quantity": 30})
            self.assertEqual((await send("centres", origin))[0]["physical_stock"], 0)
            await send(path + "emergency", drivers[0], {
                "reason": "vehicle_breakdown", "position": centre["location"], "note": "Safe stop",
            })
            self.assertEqual((await send("dashboard"))["in_transit_blankets"], 30)
            for wrong in (admin, donor, drivers[1], shelter):
                with self.assertRaises(RuleViolation) as denial:
                    issue_demo_code(self.repo, wrong, did, now, backup_id="V2")
                self.assertEqual(denial.exception.status, 403)
            codes.append(issue_demo_code(self.repo, drivers[0], did, now, backup_id="V2"))
            await send(path + "handover", body={"backup_volunteer_id": "V2", "quantity": 30,
                                                "confirmation_code": codes[0]})
            for wrong in (admin, donor, drivers[1], shelter.model_copy(update={"entity_id": "other"})):
                with self.assertRaises(RuleViolation) as denial:
                    issue_demo_code(self.repo, wrong, did, now)
                self.assertEqual(denial.exception.status, 403)
            codes.append(issue_demo_code(self.repo, shelter, did, now))
            await send("map")
            await send(path[:-1], drivers[1])
            for _ in range(2):
                await send(path + "complete", shelter, {"received_quantity": 30,
                           "confirmation_code": codes[1]}, key="receipt")
            await send("deliveries")
            final = await send("dashboard")
            self.assertEqual([final[k] for k in ("delivered_blankets", "in_transit_blankets",
                                                 "reserved_blankets", "available_blankets")], [30, 0, 0, 0])
            self.assertEqual((await send("shelters", shelter))[0]["existing_blankets"], 50)
            self.assertEqual((await send("analytics"))["confirmed_deliveries"], 1)
