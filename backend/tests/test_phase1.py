import json
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import UUID

import httpx
import jwt
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.config import FIXTURES, Settings
from backend.app.contracts.blanket_run import Error
from backend.app.dependencies import read_snapshot
from backend.app.factory import create_app
from backend.app.repositories import LocalRepository
from backend.app.security import AUDIENCE, ISSUER

API = yaml.safe_load((FIXTURES.parents[1] / "openapi.yaml").read_text(encoding="utf-8"))
EXAMPLES = json.loads(FIXTURES.read_text(encoding="utf-8"))
PATHS = ("/health", "/dashboard", "/centres", "/shelters", "/volunteers")
ORIGIN = "http://localhost:5173"


class PhaseOneTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(32)
        self.app = create_app(Settings(auth_mode="local", local_jwt_secret=self.key), repository=LocalRepository())
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app, raise_app_exceptions=False),
            base_url="http://localhost:8000/api/v1/",
        )
        self.addAsyncCleanup(self.client.aclose)

    def auth(self, role="admin", entity_id=None, *, key=None, **overrides):
        now = int(time.time())
        claims = {
            "sub": "demo-user", "role": role, "entity_id": entity_id,
            "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 60,
            **overrides,
        }
        token = jwt.encode(claims, key or self.key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def assert_error(self, response, status):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers["content-type"], "application/json")
        error = Error.model_validate_json(response.content)
        self.assertTrue(error.message and error.code)
        return UUID(error.request_id)

    async def test_all_five_get_responses_match_frozen_schemas(self):
        for path in PATHS:
            with self.subTest(path=path):
                op = API["paths"][path]["get"]
                headers = {} if path == "/health" else self.auth()
                response = await self.client.get(path, headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers["content-type"], "application/json")
                schema = op["responses"]["200"]["content"]["application/json"]["schema"]
                Draft202012Validator(
                    dict(schema, components=API["components"]), format_checker=FormatChecker()
                ).validate(response.json())
                if path != "/dashboard":
                    self.assertEqual(response.json(), EXAMPLES[op["operationId"]]["response"])

    async def test_dashboard_uses_records_instead_of_the_independent_example(self):
        response = await self.client.get("/dashboard", headers=self.auth("donor"))
        self.assertEqual(response.json(), {
            "centres": 1, "shelters": 1, "volunteers": 1,
            "available_blankets": 120, "reserved_blankets": 30,
            "in_transit_blankets": 0, "delivered_blankets": 0,
            "pending_requests": 1, "active_deliveries": 1, "emergency_requests": 0,
            "unmet_demand": 50, "data_mode": "synthetic",
        })

    async def test_dashboard_counts_transit_handover_and_confirmed_receipts_once(self):
        data = self.app.state.repository.snapshot()
        delivery = data.deliveries[0]
        deliveries = tuple(
            delivery.model_copy(update={
                "delivery_id": str(i), "status": status,
                "received_quantity": 30 if status == "delivered" else 0,
            })
            for i, status in enumerate((
                "in_transit", "handover_pending", "delivered", "expired", "cancelled",
            ))
        )
        repository = Mock()
        repository.snapshot.return_value = data.model_copy(update={
            "deliveries": deliveries, "requests": (), "centres": (), "shelters": (),
        })
        self.app.state.repository = repository
        result = (await self.client.get("/dashboard", headers=self.auth())).json()
        self.assertEqual(result["active_deliveries"], 2)
        self.assertEqual(result["in_transit_blankets"], 60)
        self.assertEqual(result["delivered_blankets"], 30)
        self.assertEqual(result["emergency_requests"], 1)
        for field in ("pending_requests", "centres", "shelters", "available_blankets", "unmet_demand"):
            self.assertEqual(result[field], 0)
        self.assertEqual((await self.client.get("/centres", headers=self.auth())).json(), [])

    async def test_all_protected_routes_require_a_bearer_token(self):
        ids = set()
        for path in PATHS[1:]:
            response = await self.client.get(path)
            ids.add(self.assert_error(response, 401))
            self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(len(ids), 4)

    async def test_invalid_identity_and_forged_roles_are_rejected(self):
        for headers in (
            {"Authorization": "Basic invalid"},
            {"Authorization": "Bearer invalid", "X-Role": "admin"},
            self.auth(key=secrets.token_urlsafe(32)),
            self.auth(exp=1), self.auth(aud="other"), self.auth(iss="other"),
            self.auth("unrecognized"), self.auth("centre"),
        ):
            self.assert_error(await self.client.get("/dashboard", headers=headers), 401)

    async def test_development_auth_is_disabled_outside_development_or_without_key(self):
        for settings in (Settings(app_env="production", local_jwt_secret=self.key), Settings()):
            client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(settings, repository=LocalRepository())),
                base_url="http://localhost:8000/api/v1/",
            )
            async with client:
                self.assert_error(await client.get("/dashboard", headers=self.auth()), 401)
                self.assertEqual((await client.get("/health")).status_code, 200)

    async def test_ownership_and_admin_only_volunteers(self):
        for role, entity_id, centres, shelters in (
            ("centre", "C001", 1, 0), ("centre", "C002", 0, 0),
            ("shelter", "S001", 0, 1), ("shelter", "S002", 0, 0),
            ("donor", None, 0, 0), ("volunteer", "V001", 0, 0),
        ):
            with self.subTest(role=role, entity_id=entity_id):
                headers = {**self.auth(role, entity_id), "X-Role": "admin", "X-Entity-Id": "C001"}
                for path, count in (("/centres", centres), ("/shelters", shelters)):
                    response = await self.client.get(path, headers=headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(len(response.json()), count)
                self.assert_error(await self.client.get("/volunteers", headers=headers), 403)

    async def test_exact_cors_origin_and_bearer_preflight(self):
        headers = {
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        }
        response = await self.client.options("/volunteers", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], ORIGIN)
        response = await self.client.get("/volunteers", headers={"Origin": ORIGIN})
        self.assert_error(response, 401)
        self.assertEqual(response.headers["access-control-allow-origin"], ORIGIN)
        headers["Origin"] = "http://localhost:51730"
        response = await self.client.options("/volunteers", headers=headers)
        self.assert_error(response, 400)
        self.assertNotIn("access-control-allow-origin", response.headers)

    async def test_errors_do_not_leak_internal_details(self):
        self.assert_error(await self.client.get("/allocations"), 404)
        self.assert_error(await self.client.post("/centres"), 405)
        repository = Mock(spec=LocalRepository)
        self.app.state.repository = repository
        for failure, status in ((OSError("private path"), 503), (RuntimeError("private data"), 500)):
            repository.snapshot.side_effect = failure
            response = await self.client.get("/dashboard", headers=self.auth())
            self.assert_error(response, status)
            self.assertNotIn("private", response.text)

    async def test_request_validation_uses_the_error_model(self):
        # The five Phase 1 reads have no parameters, so exercise validation via DI.
        def needs_integer(number: int):
            return self.app.state.repository.snapshot()

        self.app.dependency_overrides[read_snapshot] = needs_integer
        response = await self.client.get("/dashboard?number=invalid", headers=self.auth())
        self.assert_error(response, 422)

    async def test_swagger_documents_only_phase_one_with_contract_roles_and_errors(self):
        docs = await self.client.get("http://localhost:8000/docs")
        self.assertEqual(docs.status_code, 200)
        self.assertIn("swagger-ui", docs.text)
        spec = (await self.client.get("http://localhost:8000/openapi.json")).json()
        self.assertEqual(spec["info"]["version"], API["info"]["version"])
        self.assertEqual(spec["components"]["securitySchemes"], API["components"]["securitySchemes"])
        self.assertEqual(set(spec["paths"]), {"/api/v1" + path for path in PATHS})
        for path in PATHS:
            operations = spec["paths"]["/api/v1" + path]
            self.assertEqual(set(operations), {"get"})
            actual, expected = operations["get"], API["paths"][path]["get"]
            for field in ("operationId", "x-roles"):
                self.assertEqual(actual[field], expected[field])
            self.assertEqual(actual["security"], expected.get("security", API["security"]))
            self.assertEqual(set(actual["responses"]), set(expected["responses"]))
            for code, response in expected["responses"].items():
                schema = actual["responses"][code]["content"]["application/json"]["schema"].copy()
                schema.pop("title", None)
                self.assertEqual(schema, response["content"]["application/json"]["schema"])


class ConfigurationTests(unittest.TestCase):
    def test_process_environment_overrides_local_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text(
                "APP_ENV=development\nCORS_ORIGINS=http://localhost:5173, https://ui.example.org\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"APP_ENV": "test"}, clear=True):
                settings = Settings.load(path)
            self.assertEqual(settings.app_env, "test")
            self.assertEqual(settings.cors_origins, (ORIGIN, "https://ui.example.org"))

    def test_rejects_wildcards_non_origins_and_operational_mode(self):
        for origin in ("*", "https://*.example.org", ORIGIN + "/path", "null"):
            with self.assertRaises(ValueError):
                Settings(cors_origins=(origin,))
        with self.assertRaises(ValueError):
            Settings(data_mode="operational")
