import asyncio
import json
import secrets
import shutil
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import httpx
import jwt
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.config import BACKEND, FIXTURES, Settings
from backend.app.contracts.blanket_run import Error
from backend.app.factory import create_app
from backend.app.security import AUDIENCE, ISSUER
from backend.app.sqlite_repository import SQLiteRepository
from backend.scripts.generate_dataset import generate

API = yaml.safe_load((BACKEND.parent / "docs/openapi.yaml").read_text(encoding="utf-8"))
EXAMPLES = json.loads(FIXTURES.read_text(encoding="utf-8"))
ADMIN = ("admin", None)
CENTRE = ("centre", "C001")
SHELTER = ("shelter", "S001")
DONOR = ("donor", "D1")
VOLUNTEER = ("volunteer", "V001")
LIFECYCLE = {
    "claimDelivery", "startPickupJourney", "confirmPickup", "updateLocation",
    "completeDelivery", "reportEmergency", "confirmHandover", "cancelDelivery",
}
OPERATIONS = {
    "health", "dashboard", "listCentres", "listShelters", "listVolunteers",
    "createCentre", "createShelter", "applyVolunteer", "reviewApplication",
    "listApplications", "updateAvailability", "createDonation", "verifyDonation",
    "listDonations", "createRequest", "listRequests",
    "listPriorities", "planAllocation", "approveAllocation", "listDeliveries", "getDelivery",
    "getMap", "analytics", *LIFECYCLE,
}


def example(operation, **updates):
    return {**EXAMPLES[operation]["request"], **updates}


class PhaseTwoTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.template = Path(folder.name, "initial.sqlite3")
        SQLiteRepository(cls.template).initialize(generate)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "test.sqlite3")
        shutil.copyfile(self.template, self.path)
        self.settings = Settings(database_path=self.path, auth_mode="local", local_jwt_secret=secrets.token_urlsafe(32))
        self.start_app()

    def start_app(self):
        self.app = create_app(self.settings)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://localhost/api/v1/",
        )
        self.addAsyncCleanup(self.client.aclose)

    def headers(self, actor, key=None):
        headers = {}
        if actor:
            role, entity = actor
            now = int(time.time())
            token = jwt.encode({
                "sub": f"demo-{role}-{entity or 'local'}", "role": role, "entity_id": entity,
                "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 300,
            }, self.settings.local_jwt_secret, algorithm="HS256")
            headers["Authorization"] = f"Bearer {token}"
        if key is not None:
            headers["Idempotency-Key"] = key
        return headers

    def check(self, response, status):
        self.assertEqual(response.status_code, status, response.text[:300])
        if status != 200:
            error = Error.model_validate_json(response.content)
            self.assertTrue(error.request_id and error.message and error.code)
        return response.json()

    async def get(self, path, actor=ADMIN, status=200):
        return self.check(await self.client.get(path, headers=self.headers(actor)), status)

    async def post(self, path, body, actor=ADMIN, status=200, key=None):
        response = await self.client.post(
            path, json=body, headers=self.headers(actor, key if key is not None else uuid4().hex),
        )
        return self.check(response, status)

    def rows(self, query):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(query).fetchall()

    async def test_seeded_dashboard_and_scoped_reads(self):
        self.assertEqual(await self.get("dashboard", DONOR), {
            "centres": 20, "shelters": 50, "volunteers": 100, "available_blankets": 5000,
            "reserved_blankets": 0, "in_transit_blankets": 0, "delivered_blankets": 1000,
            "pending_requests": 10, "active_deliveries": 0, "emergency_requests": 0,
            "unmet_demand": 3460, "data_mode": "synthetic",
        })
        for path, count in (("centres", 20), ("shelters", 50), ("volunteers", 100),
                            ("donations", 500), ("requests", 110), ("volunteer-applications", 0)):
            self.assertEqual(len(await self.get(path)), count)
        donations = await self.get("donations", CENTRE)
        self.assertEqual(len(donations), 25)
        self.assertEqual({d["centre_id"] for d in donations}, {"C001"})
        self.assertEqual(await self.get("donations", DONOR), [])
        requests = await self.get("requests", SHELTER)
        self.assertEqual(len(requests), 2)
        self.assertTrue(all(r["shelter_id"] == "S001" and r["status"] == "fulfilled" for r in requests))
        self.assertEqual(len(await self.get("centres", CENTRE)), 1)
        self.assertEqual(await self.get("shelters", CENTRE), [])
        self.assertEqual(self.rows("SELECT count(*) FROM records WHERE kind='NeedRecord'"), [(200,)])
        self.assertEqual(self.rows("SELECT count(*) FROM records WHERE kind='EmergencyCase'"), [(20,)])

    async def test_all_operations_match_openapi_and_post_replays(self):
        document = (await self.client.get("http://localhost/openapi.json")).json()
        seen = set()
        application_id = donation_id = plan_id = delivery_id = None
        for url, methods in document["paths"].items():
            path = url.removeprefix("/api/v1")
            for method, actual in methods.items():
                expected = API["paths"][path][method]
                op = expected["operationId"]
                seen.add(op)
                self.assertEqual(actual["operationId"], op)
                self.assertEqual(actual["x-roles"], expected["x-roles"])
                self.assertEqual(actual["security"], expected.get("security", API["security"]))
                self.assertEqual(set(actual["responses"]), set(expected["responses"]))
                for status, spec in expected["responses"].items():
                    schema = actual["responses"][status]["content"]["application/json"]["schema"].copy()
                    schema.pop("title", None)
                    self.assertEqual(schema, spec["content"]["application/json"]["schema"])
                if method == "post":
                    params = actual["parameters"]
                    for param in params:
                        param["schema"].pop("title", None)
                    self.assertEqual(params, expected["parameters"])
                    self.assertEqual(actual.get("requestBody"), expected.get("requestBody"))
                    if op in LIFECYCLE:
                        # These require a sequence of actors, codes and states.
                        # The HTTP workflow in test_lifecycle_api exercises their responses.
                        continue
                    ids = {"reviewApplication": application_id, "verifyDonation": donation_id,
                           "updateAvailability": "V001"}
                    target = path.replace("{id}", ids.get(op) or "")
                    body = example(op)
                    if "contact_number" in body:
                        body["contact_number"] += "-NEW"
                    if op == "createRequest":
                        body["requested_quantity"] = 10
                    if op == "planAllocation":
                        body["request_id"] = "OPEN-S005"
                    if op == "approveAllocation":
                        body["plan_id"] = plan_id
                    payload = await self.post(target, body, key="each-operation")
                    self.assertEqual(await self.post(target, body, key="each-operation"), payload)
                    if op == "applyVolunteer":
                        application_id = payload["application_id"]
                    if op == "createDonation":
                        donation_id = payload["donation_id"]
                    if op == "planAllocation":
                        plan_id = payload["plan_id"]
                    if op == "approveAllocation":
                        delivery_id = payload["deliveries"][0]["delivery_id"]
                else:
                    payload = await self.get(path.replace("{id}", delivery_id or ""))
                schema = expected["responses"]["200"]["content"]["application/json"]["schema"]
                Draft202012Validator(
                    dict(schema, components=API["components"]), format_checker=FormatChecker(),
                ).validate(payload)
        self.assertEqual(seen, OPERATIONS)
        events = self.rows("SELECT operation, actor, changes FROM audit WHERE operation != 'initialize'")
        self.assertEqual(len(events), 11)  # ten POSTs and the atomic reservation child
        self.assertEqual(self.rows("SELECT count(*) FROM idempotency JOIN audit USING(event_id)"), [(11,)])
        for _, actor, changes in events:
            self.assertEqual(actor, "demo-admin-local")
            self.assertTrue(json.loads(changes))
            self.assertNotIn("document_id", changes)

    async def test_roles_auth_and_required_key_on_every_operation(self):
        actors = [ADMIN, CENTRE, SHELTER, DONOR, VOLUNTEER]
        for path, methods in API["paths"].items():
            for method, operation in methods.items():
                op = operation["operationId"]
                if op not in OPERATIONS or op == "health":
                    continue
                url = path.replace("{id}", "V001")
                roles = operation["x-roles"]
                denied = [actor for actor in actors if "authenticated" not in roles and actor[0] not in roles]
                for actor in [None, *denied]:
                    status = 403 if actor else 401
                    if method == "post":
                        await self.post(url, example(op) if "requestBody" in operation else None, actor, status)
                    else:
                        await self.get(url, actor, status)
                if method == "post":
                    for key in (None, "", "   ", "x" * 129):
                        permitted = next(a for a in actors if a[0] in roles or "authenticated" in roles)
                        body = example(op) if "requestBody" in operation else None
                        response = await self.client.post(url, json=body, headers=self.headers(permitted, key))
                        self.check(response, 422)
        self.assertEqual(self.rows("SELECT count(*) FROM idempotency"), [(0,)])

    async def test_cors_allows_keyed_posts_only_from_exact_origins(self):
        headers = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "authorization, idempotency-key, content-type"}
        result = await self.client.options("donations", headers=headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["access-control-allow-origin"], headers["Origin"])
        headers["Origin"] += "0"
        self.check(await self.client.options("donations", headers=headers), 400)

    async def test_centre_opening_balance_and_unique_contacts(self):
        body = example("createCentre", contact_number="DEMO-EXTRA", initial_stock=23)
        centre = await self.post("centres", body)
        self.assertEqual(centre["available_blankets"], 23)
        self.assertEqual(centre["physical_stock"], 23)
        self.assertEqual(centre["reserved_blankets"], 0)
        self.assertEqual(await self.get("centres", ("centre", centre["centre_id"])), [centre])
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5023)
        await self.post("centres", body, status=409)
        await self.post("shelters", example("createShelter", contact_number="demo extra"), status=409)
        await self.post("volunteers/apply", example("applyVolunteer", contact_number="demo.extra"), status=409)
        for bad in ({"initial_stock": -1}, {"initial_stock": True}, {"name": " "},
                    {"location": {"latitude": 91, "longitude": 0}}, {"stock": 5}):
            await self.post("centres", {**body, **bad}, status=422)

    async def test_shelter_population_registration_and_approval_scope(self):
        body = example("createShelter", contact_number="DEMO-NEW-S")
        for population in ({**body["population"], "total": 99}, {**body["population"], "elderly_90_plus": -1}):
            await self.post("shelters", {**body, "population": population}, status=422)
        actor = ("shelter", "NEW-S")
        shelter = await self.post("shelters", body, actor)
        self.assertEqual(shelter["shelter_id"], "NEW-S")
        self.assertEqual(shelter["status"], "pending_verification")
        self.assertEqual(shelter["unallocated_demand"], 80)
        self.assertEqual(shelter["weather"]["source"], "unavailable")
        self.assertEqual(await self.get("shelters", actor), [shelter])
        await self.post("requests", example("createRequest", shelter_id="NEW-S"), actor, 409)
        await self.post("shelters", {**body, "contact_number": "DEMO-OTHER"}, actor, 409)
        over = await self.post("shelters", {**body, "contact_number": "DEMO-FULL", "existing_blankets": 101})
        self.assertEqual(over["unallocated_demand"], 0)
        self.assertEqual(over["status"], "active")
        await self.post("requests", example("createRequest", shelter_id=over["shelter_id"]), status=409)

    async def test_volunteer_application_review_and_availability(self):
        actor = ("volunteer", "NEW-V")
        body = example("applyVolunteer", contact_number="DEMO-NEW-V")
        application = await self.post("volunteers/apply", body, actor)
        self.assertEqual(application["status"], "pending_verification")
        self.assertEqual(set(application), {"application_id", "status"})
        self.assertEqual(await self.get("volunteer-applications"), [application])
        self.assertEqual((await self.get("dashboard"))["volunteers"], 100)
        url = "volunteers/NEW-V/availability"
        await self.post(url, example("updateAvailability"), actor, 404)
        await self.post("volunteers/apply", body, actor, 409)
        review = "volunteer-applications/" + application["application_id"] + "/review"
        result = await self.post(review, example("reviewApplication"))
        self.assertEqual(result["status"], "approved")
        await self.post(review, example("reviewApplication"), status=409)
        self.assertEqual((await self.get("dashboard"))["volunteers"], 101)
        await self.post(url, example("updateAvailability"), VOLUNTEER, 403)
        update = example("updateAvailability", available=False, location={"latitude": 27.8, "longitude": 77.2})
        volunteer = await self.post(url, update, actor)
        self.assertEqual(volunteer["status"], "unavailable")
        self.assertEqual(volunteer["location"], update["location"])
        self.assertEqual(volunteer["capacity_blankets"], body["capacity_blankets"])
        self.assertNotIn("verification_document_id", volunteer)
        self.assertIn(volunteer, await self.get("volunteers"))
        await self.post(url, {**update, "capacity_blankets": 900}, actor, 422)

    async def test_rejection_private_documents_and_capacity_rules(self):
        body = example("applyVolunteer", contact_number="DEMO-REJECT")
        for bad in ({"capacity_blankets": 0}, {"capacity_blankets": -5}, {"vehicle_type": "none"},
                    {"email": "bad"}, {"license_document_id": ""}, {"verification_document_id": "upload.pdf"}):
            await self.post("volunteers/apply", {**body, **bad}, DONOR, 422)
        result = await self.post("volunteers/apply", body, DONOR)
        review = "volunteer-applications/" + result["application_id"] + "/review"
        rejected = await self.post(review, example("reviewApplication", approved=False))
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(len(await self.get("volunteers")), 100)
        await self.post(review, example("reviewApplication"), status=409)
        no_car = {**body, "vehicle_type": "none", "available": False,
                  "license_document_id": "", "capacity_blankets": 0}
        result = await self.post("volunteers/apply", no_car, ("volunteer", "WALK"))
        await self.post("volunteer-applications/" + result["application_id"] + "/review", example("reviewApplication"))
        await self.post("volunteers/WALK/availability", example("updateAvailability"), status=422)
        await self.post("volunteer-applications/unknown/review", example("reviewApplication"), status=404)

    async def test_one_donation_receipt_across_retries_and_restarts(self):
        body = example("createDonation", quantity=30)
        pending = await self.post("donations", body, DONOR, key="gift")
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(await self.get("donations", DONOR), [pending])
        self.assertEqual(await self.get("donations", ("donor", "D2")), [])
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5000)
        before = (await self.get("centres", CENTRE))[0]
        url = "donations/" + pending["donation_id"] + "/verify"
        receipt = {"accepted_quantity": 25}
        await self.post(url, receipt, ("centre", "C002"), 403)
        await self.post(url, {"accepted_quantity": 31}, CENTRE, 422)
        await self.post(url, {"accepted_quantity": -1}, CENTRE, 422)
        approved = await self.post(url, receipt, CENTRE, key="receipt")
        self.assertEqual(approved["status"], "verified")
        self.start_app()
        self.assertEqual(await self.post("donations", body, DONOR, key="gift"), pending)
        self.assertEqual(await self.post(url, receipt, CENTRE, key="receipt"), approved)
        self.assertEqual(await self.get("donations", DONOR), [approved])
        await self.post(url, receipt, CENTRE, 409)
        await self.post(url, {"accepted_quantity": 22}, CENTRE, 409, "receipt")
        await self.post("donations", {**body, "quantity": 8}, DONOR, 409, "gift")
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5025)
        after = (await self.get("centres", CENTRE))[0]
        self.assertEqual(after["available_blankets"], before["available_blankets"] + 25)
        self.assertEqual(after["physical_stock"], after["available_blankets"] + after["reserved_blankets"])
        events = self.rows("SELECT changes FROM audit WHERE operation='verifyDonation'")
        self.assertEqual(len(events), 1)
        self.assertEqual(json.loads(events[0][0])[0]["before"]["physical_stock"], before["physical_stock"])

    async def test_donation_invalid_input_rejection_and_scope(self):
        donation = example("createDonation")
        for qty in (0, -1, 1.5, "5", True):
            await self.post("donations", {**donation, "quantity": qty}, DONOR, 422)
        await self.post("donations", {**donation, "centre_id": "missing"}, DONOR, 404)
        await self.post("donations", donation, ("centre", "C002"), 403)
        await self.post("donations/missing/verify", {"accepted_quantity": 1}, status=404)
        created = await self.post("donations", donation, CENTRE)
        url = "donations/" + created["donation_id"] + "/verify"
        result = await self.post(url, {"accepted_quantity": 0})
        self.assertEqual(result["status"], "rejected")
        await self.post(url, {"accepted_quantity": 1}, status=409)
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5000)

    async def test_key_scope_includes_actor_operation_target_and_entity(self):
        body = example("createDonation")
        first = await self.post("donations", body, DONOR, key="one")
        second = await self.post("donations", body, ("donor", "D2"), key="one")
        self.assertNotEqual(first["donation_id"], second["donation_id"])
        for record, status in ((first, 200), (second, 409)):
            url = "donations/" + record["donation_id"] + "/verify"
            await self.post(url, {"accepted_quantity": 1}, CENTRE, status, "single-target")
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5001)

    async def test_requests_only_cover_unrequested_demand(self):
        await self.post("requests", example("createRequest", shelter_id="missing"), status=404)
        for qty in (0, -5, "3", True):
            await self.post("requests", example("createRequest", requested_quantity=qty), SHELTER, 422)
        request = example("createRequest", requested_quantity=10)
        await self.post("requests", request, ("shelter", "S002"), 403)
        created = await self.post("requests", request, SHELTER, key="request")
        self.assertEqual(await self.post("requests", request, SHELTER, key="request"), created)
        self.assertEqual(created["status"], "pending_allocation")
        self.assertEqual(created["remaining_quantity"], 10)
        self.assertEqual(created["committed_quantity"], 0)
        self.assertIn(created, await self.get("requests", SHELTER))
        self.assertNotIn(created, await self.get("requests", ("shelter", "S002")))
        self.assertEqual((await self.get("dashboard"))["pending_requests"], 11)
        remaining = (await self.get("shelters", SHELTER))[0]["unallocated_demand"] - 10
        await self.post("requests", {**request, "requested_quantity": remaining + 1}, status=409)
        await self.post("requests", {**request, "requested_quantity": remaining})
        await self.post("requests", request, SHELTER, 409)
        self.assertEqual((await self.get("dashboard"))["unmet_demand"], 3460)

    async def test_concurrent_duplicates_and_conflicting_receipts(self):
        body = example("createDonation")
        a, b = await asyncio.gather(*(
            self.post("donations", body, DONOR, key="duplicate") for _ in range(2)
        ))
        self.assertEqual(a, b)
        url = "donations/" + a["donation_id"] + "/verify"
        responses = await asyncio.gather(*(
            self.client.post(url, json={"accepted_quantity": 30}, headers=self.headers(CENTRE, key))
            for key in ("a", "b")
        ))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5030)
        self.assertEqual(len(await self.get("donations", DONOR)), 1)

    async def test_competing_requests_use_one_shelter_balance(self):
        target = await self.post("shelters", example("createShelter", contact_number="DEMO-COMPETE"))
        request = example("createRequest", requested_quantity=50, shelter_id=target["shelter_id"])
        responses = await asyncio.gather(*(
            self.client.post("requests", json=request, headers=self.headers(ADMIN, key))
            for key in ("first", "second")
        ))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        await self.post("requests", {**request, "requested_quantity": 30})
        await self.post("requests", {**request, "requested_quantity": 1}, status=409)

    async def test_existing_commitments_and_open_requests_are_not_double_counted(self):
        # Simulate imported commitments without implementing an allocation route.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                UPDATE records SET payload=json_set(payload,
                    '$.required_blankets',100,'$.existing_blankets',20,
                    '$.committed_blankets',50,'$.unallocated_demand',30)
                WHERE kind='Shelter' AND id='S001'
            """)
        await self.post("requests", example("createRequest", requested_quantity=31), SHELTER, 409)
        await self.post("requests", example("createRequest", requested_quantity=30), SHELTER)
        await self.post("requests", example("createRequest", requested_quantity=1), SHELTER, 409)

    async def test_inactive_centre_and_unapproved_or_busy_volunteers(self):
        gift = await self.post("donations", example("createDonation"), DONOR)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                UPDATE records SET payload=json_set(payload,'$.status','inactive')
                WHERE kind='Centre' AND id='C001'
            """)
            db.execute("""
                UPDATE records SET payload=json_set(payload,'$.verification_status','pending_verification')
                WHERE kind='Volunteer' AND id='V001'
            """)
            db.execute("""
                UPDATE records SET payload=json_set(payload,'$.status','assigned','$.active_delivery_id','BUSY')
                WHERE kind='Volunteer' AND id='V002'
            """)
        await self.post("donations", example("createDonation"), DONOR, 409)
        url = "donations/" + gift["donation_id"] + "/verify"
        await self.post(url, example("verifyDonation"), CENTRE, 409)
        self.assertEqual((await self.get("dashboard"))["available_blankets"], 5000)
        await self.post("volunteers/V001/availability", example("updateAvailability"), VOLUNTEER, 403)
        await self.post("volunteers/V002/availability", example("updateAvailability"), ADMIN, 409)

    async def test_concurrent_review_creates_one_approved_volunteer(self):
        body = example("applyVolunteer", contact_number="DEMO-REVIEW")
        result = await self.post("volunteers/apply", body, DONOR)
        path = "volunteer-applications/" + result["application_id"] + "/review"
        responses = await asyncio.gather(*(
            self.client.post(path, json=example("reviewApplication"), headers=self.headers(ADMIN, key))
            for key in ("first", "second")
        ))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual((await self.get("dashboard"))["volunteers"], 101)

    async def test_duplicate_headers_unsupported_fields_and_unscoped_mode(self):
        headers = list(self.headers(ADMIN, "one").items()) + [("Idempotency-Key", "two")]
        result = await self.client.post("donations", json=example("createDonation"), headers=headers)
        self.check(result, 422)
        await self.post("requests", example("createRequest", status="fulfilled"), status=422)
        await self.post("donations", example("createDonation", donor_id="fake"), status=422)
        path = self.path.with_name("outside-development.sqlite3")
        app = create_app(Settings(app_env="production", database_path=path))
        self.assertFalse(path.exists())
        self.assertNotIn("/api/v1/donations", app.openapi()["paths"])

    async def test_failed_audit_rolls_back_record_and_retry_key(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TRIGGER fail_audit BEFORE INSERT ON audit
                          BEGIN SELECT RAISE(ABORT, 'test'); END""")
        body = example("createDonation")
        await self.post("donations", body, DONOR, 503, "retry")
        self.assertEqual(await self.get("donations", DONOR), [])
        self.assertEqual(self.rows("SELECT count(*) FROM idempotency"), [(0,)])
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TRIGGER fail_audit")
        await self.post("donations", body, DONOR, key="retry")
