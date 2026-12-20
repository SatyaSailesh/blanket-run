"""Offline authentication, adapter and proxy tests. All keys are ephemeral."""

import asyncio
import json
import os
import secrets
import time
import unittest
from unittest.mock import Mock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.app import aws_runtime as runtime
from backend.app.cognito import CognitoIdentityProvider
from backend.app.config import Settings
from backend.app.contracts.blanket_run import Centre, Delivery, Shelter, ShelterRequest, Volunteer
from backend.app.factory import create_app
from backend.app.matching import propose
from backend.app.recovery import find_backup
from backend.app.repositories import RuleViolation, Snapshot
from backend.app.routing import AmazonLocationRouting, limit_routes
from backend.app.security import LocalIdentityProvider
from backend.tests.reservation_cases import example
from backend.scripts.deployment_plan import plan

ENV = dict(APP_ENV="production", DATA_MODE="synthetic", AWS_REGION="ap-south-1",
           COGNITO_USER_POOL_ID="ap-south-1_Example", COGNITO_CLIENT_ID="exampleClient",
           COGNITO_SCOPE="blanket-run/access", TABLE_PREFIX="review-synthetic",
           AUTH_MODE="cognito", REPOSITORY_BACKEND="dynamodb",
           CORS_ORIGINS="http://localhost:5173", ROUTING_MODE="simulated")


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        env = patch.dict(os.environ, ENV, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.row = {"role": {"S": "volunteer"}, "entity_id": {"S": "V001"}, "approved": {"BOOL": True},
                    "user_id": {"S": "operator"}, "issuer": {"S": "https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_Example"}}
        self.volunteer = {"volunteer_id": {"S": "V001"}, "verification_status": {"S": "approved"},
                          "private": {"S": "{}"}}
        self.lookup = Mock(side_effect=lambda table, key: self.row if table == "Users" else self.volunteer)
        self.auth = CognitoIdentityProvider(
            ENV["AWS_REGION"], ENV["COGNITO_USER_POOL_ID"], ENV["COGNITO_CLIENT_ID"],
            ENV["COGNITO_SCOPE"], self.lookup,
        )
        keys = patch.object(jwt.PyJWKClient, "get_signing_key", return_value=Mock(key=self.key.public_key()))
        self.keys = keys.start()
        self.addCleanup(keys.stop)

    def token(self, **claims):
        now = int(time.time())
        payload = dict(sub="operator", exp=now + 300, iat=now, token_use="access", iss=self.auth.issuer,
                       scope=ENV["COGNITO_SCOPE"], client_id=ENV["COGNITO_CLIENT_ID"], role="admin")
        return jwt.encode(payload | claims, self.key, algorithm="RS256", headers={"kid": "local-test"})

    def test_signed_access_token_uses_only_authoritative_scope(self):
        token = self.token()
        user = self.auth.authenticate(token)
        self.assertEqual((user.sub, user.role, user.entity_id), ("operator", "volunteer", "V001"))
        self.assertEqual([c.args for c in self.lookup.call_args_list], [("Users", "operator"), ("Volunteers", "V001")])
        self.row.pop("entity_id")
        with self.assertRaisesRegex(RuleViolation, "Forbidden"):
            self.auth.authenticate(token)
        self.row.update(role={"S": "admin"}, approved={"BOOL": False})
        with self.assertRaisesRegex(RuleViolation, "Forbidden"):
            self.auth.authenticate(token)
        self.row = None
        with self.assertRaisesRegex(RuleViolation, "Forbidden"):
            self.auth.authenticate(token)

    def test_wrong_use_issuer_scope_client_expiry_and_signature_rejected(self):
        for claims in ({"token_use": "id"}, {"iss": "other"}, {"scope": "unrelated"},
                       {"client_id": "unrelated"}, {"aud": "unrelated"}, {"exp": 1}):
            self.assertIsNone(self.auth.authenticate(self.token(**claims)))
        local = jwt.encode({"sub": "local"}, secrets.token_bytes(32), algorithm="HS256")
        self.assertIsNone(self.auth.authenticate(local))
        self.keys.return_value.key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
        self.assertIsNone(self.auth.authenticate(self.token()))
        self.lookup.assert_not_called()
        self.keys.side_effect = jwt.exceptions.PyJWKClientConnectionError("offline")
        with self.assertRaises(RuleViolation) as error:
            self.auth.authenticate(self.token())
        self.assertEqual(error.exception.status, 503)

    def test_unsafe_lambda_settings_fail_closed(self):
        for key, value in {
            "APP_ENV": "development", "ROUTING_MODE": "amazon_location", "AWS_PROFILE": "personal",
            "AUTH_MODE": "disabled", "REPOSITORY_BACKEND": "sqlite",
            "COGNITO_USER_POOL_ID": "wrong", "CORS_ORIGINS": "http://localhost:5174",
            "LOCAL_JWT_SECRET": secrets.token_urlsafe(32), "AWS_ENDPOINT_URL": "http://localhost",
            "TABLE_PREFIX": "operational", "COGNITO_CLIENT_ID": "", "COGNITO_SCOPE": "",
        }.items():
            with self.subTest(key=key), patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                runtime.build_api(Mock())
        with self.assertRaises(ValueError):
            create_app(Settings(app_env="production"), identity_provider=LocalIdentityProvider(secrets.token_urlsafe(32)))
        with self.assertRaises(ValueError):
            runtime.weather_handler({"id": "demo"}, None)

    def test_api_gateway_v2_mangum_cognito_and_scoped_dynamo_reads(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.addCleanup(asyncio.set_event_loop, None)
        self.addCleanup(loop.close)
        session = Mock()
        dynamo, routes = Mock(), Mock()
        session.client.side_effect = lambda name, **kw: {"dynamodb": dynamo, "geo-routes": routes}[name]
        dynamo.get_item.side_effect = lambda **kw: {
            "Item": self.row if kw["TableName"].endswith("-Users") else self.volunteer,
        }
        dynamo.scan.return_value = {"Items": []}
        app = runtime.build_api(session)
        ctx = Mock()
        ctx.get_remaining_time_in_millis.return_value = 29000

        def get(path, method="GET", **headers):
            event = {"version": "2.0", "rawPath": path, "rawQueryString": "",
                     "requestContext": {"http": {"method": method, "path": path, "sourceIp": "127.0.0.1"}},
                     "headers": {"host": "gateway.example.invalid", "origin": ENV["CORS_ORIGINS"], **headers}}
            with patch.object(runtime, "_api", return_value=app):
                return runtime.api_handler(event, ctx)

        self.assertEqual(get("/api/v1/health")["statusCode"], 200)
        preflight = {"access-control-request-method": "POST",
                     "access-control-request-headers": "Authorization, Idempotency-Key, Content-Type"}
        self.assertEqual(get("/api/v1/donations", method="OPTIONS", **preflight)["headers"]
                         ["access-control-allow-origin"], ENV["CORS_ORIGINS"])
        for rejected in ("http://127.0.0.1:5173", "http://localhost:5174", "https://other.example.invalid"):
            response = get("/api/v1/donations", method="OPTIONS", origin=rejected, **preflight)
            self.assertEqual(response["statusCode"], 400)
            self.assertNotIn("access-control-allow-origin", response["headers"])
        self.assertEqual(get("/api/v1/centres")["statusCode"], 401)
        self.assertEqual(get("/openapi.json")["statusCode"], 404)
        self.assertEqual(get("/api/v1/map", authorization="Bearer " + self.token())["statusCode"], 403)
        response = get("/api/v1/deliveries", authorization="Bearer " + self.token())
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(json.loads(response["body"]), [])
        self.assertEqual(response["headers"]["cache-control"], "no-store")
        self.assertEqual(response["headers"]["access-control-allow-origin"], ENV["CORS_ORIGINS"])
        dynamo.scan.assert_called_once_with(TableName="review-synthetic-Deliveries", ConsistentRead=True)
        self.assertEqual([c.kwargs["TableName"] for c in dynamo.get_item.call_args_list],
                         ["review-synthetic-Users", "review-synthetic-Volunteers"] * 2)
        self.assertTrue(all(c.kwargs["ConsistentRead"] for c in dynamo.get_item.call_args_list))
        self.assertEqual([c.args[0] for c in session.client.call_args_list], ["dynamodb"])
        self.assertEqual(get("/api/v1/map", authorization="a,b")["statusCode"], 422)
        routes.calculate_routes.assert_not_called()

    def test_each_deployed_route_reaches_mangum_with_expected_auth_boundary(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.addCleanup(asyncio.set_event_loop, None)
        self.addCleanup(loop.close)
        session = Mock()
        app = runtime.build_api(session)
        context = Mock()
        context.get_remaining_time_in_millis.return_value = 28000
        for key, auth in plan()["http_api"]["routes"].items():
            with self.subTest(route=key), patch.object(runtime, "_api", return_value=app):
                method, path = key.split()
                path = path.replace("{id}", "example")
                response = runtime.api_handler({
                    "version": "2.0", "rawPath": path, "rawQueryString": "",
                    "headers": {"host": "gateway.example.invalid", "content-type": "application/json"},
                    "requestContext": {"http": {"method": method, "path": path, "sourceIp": "127.0.0.1"}},
                    "body": "{}",
                }, context)
                self.assertEqual(response["statusCode"], 401 if auth == "JWT" else 200)
                if auth == "JWT":
                    self.assertEqual(set(json.loads(response["body"])), {"code", "message", "request_id"})
        session.client.return_value.get_item.assert_not_called()

    def test_expiry_failure_logs_only_a_fixed_message_and_fails_the_invocation(self):
        with patch.object(runtime, "_jobs_storage", return_value=(Settings(), Mock())), \
                patch.object(runtime, "expire_due", side_effect=ValueError("private field")), \
                self.assertLogs(runtime.__name__, level="ERROR") as logs:
            with self.assertRaisesRegex(RuntimeError, "^Reservation expiry failed$") as result:
                runtime.expiry_handler({}, None)
        self.assertTrue(result.exception.__suppress_context__)
        self.assertEqual(logs.output, ["ERROR:backend.app.aws_runtime:Reservation expiry failed"])

    def test_real_provider_budget_includes_retries_and_cache_misses(self):
        client = Mock()
        client.calculate_routes.return_value = {"Routes": []}
        provider = AmazonLocationRouting(client)
        args = example(Volunteer), example(Centre), example(Shelter)
        with limit_routes(1, 10):
            self.assertIsNone(provider.route(*args))
            with self.assertRaises(RuleViolation) as error:
                provider.route(*args)
            self.assertEqual(error.exception.status, 503)
        with limit_routes(5, 0), self.assertRaises(RuleViolation):
            provider.route(*args)
        client.calculate_routes.assert_called_once()

    def test_route_cap_preserves_only_evaluated_journeys(self):
        data = Snapshot(
            centres=[example(Centre)], shelters=[example(
                Shelter, required_blankets=150, existing_blankets=20, committed_blankets=30,
                unallocated_demand=100,
            )],
            requests=[example(ShelterRequest, requested_quantity=130, remaining_quantity=100)],
            volunteers=[example(Volunteer, volunteer_id=v) for v in ("V002", "V003")], deliveries=[],
        )
        client = Mock()
        leg = {"Geometry": {"LineString": [[77.1, 28.7], [77.2, 28.6]]},
               "VehicleLegDetails": {"Summary": {"Overview": {"Distance": 300, "Duration": 60}}}}
        client.calculate_routes.return_value = {"Routes": [{"Legs": [leg, leg]}]}
        routes = AmazonLocationRouting(client)
        with limit_routes(1, 10):
            tasks, left = propose(data, "REQ001", routes)
            self.assertEqual((len(tasks), tasks[0][0].quantity, left), (1, 50, 50))
            self.assertEqual(tasks[0][0].route.source, "amazon_location")
            with self.assertRaises(RuleViolation) as missing:
                propose(data, "REQ001", routes)
            self.assertEqual(missing.exception.status, 503)
        with limit_routes(1, 10):
            self.assertEqual(find_backup(data, example(Delivery), routes, None).volunteer_id, "V002")
        self.assertEqual(client.calculate_routes.call_count, 2)

    def test_separate_job_handlers_use_injected_dependencies(self):
        repo = Mock()
        repo.due.return_value = []
        repo.snapshot.return_value.shelters = []
        with patch.object(runtime, "_jobs_storage", return_value=(Settings(), repo)):
            self.assertEqual(runtime.expiry_handler({}, None), {"released": 0})
            with patch.dict(os.environ, {"WEATHER_MODE": "open_meteo"}):
                with self.assertRaises(ValueError):
                    runtime.weather_handler({}, None)
                self.assertEqual(runtime.weather_handler({"id": "daily"}, None)["review_shelter_ids"], [])
