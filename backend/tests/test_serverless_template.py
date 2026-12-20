"""Offline checks for the deployment template and immutable release input."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import yaml

from backend.app.config import BACKEND
from backend.scripts.prepare_serverless import prepare
from backend.scripts.serverless_template import PREFIX, TEMPLATE, template


class ServerlessTemplateTests(unittest.TestCase):
    def setUp(self):
        self.document = template()
        self.resources = self.document["Resources"]

    def props(self, name):
        return self.resources[name]["Properties"]

    def test_template_and_all_routes_match_frozen_openapi(self):
        self.assertEqual(json.loads(TEMPLATE.read_text()), self.document)
        contract = yaml.safe_load((BACKEND.parent / "docs/openapi.yaml").read_text(encoding="utf-8"))
        routes = {r["Properties"]["RouteKey"]: r["Properties"] for r in self.resources.values()
                  if r["Type"] == "AWS::ApiGatewayV2::Route"}
        expected = {f"{method.upper()} /api/v1{path}": operation.get("security") != []
                    for path, methods in contract["paths"].items() for method, operation in methods.items()}
        self.assertEqual(len(expected), 31)
        self.assertEqual(routes.keys(), expected.keys())
        self.assertEqual([key for key, secured in expected.items() if not secured], ["GET /api/v1/health"])
        for key, secured in expected.items():
            self.assertEqual(routes[key]["AuthorizationType"], "JWT" if secured else "NONE")
            self.assertEqual(routes[key].get("AuthorizationScopes"), ["blanket-run/access"] if secured else None)
            self.assertEqual(routes[key]["Target"], {"Fn::Sub": "integrations/${Proxy}"})

    def test_existing_identity_and_tables_are_external_to_stack(self):
        self.assertFalse(any(r["Type"].startswith(("AWS::DynamoDB::", "AWS::Cognito::", "AWS::S3::"))
                             for r in self.resources.values()))
        env = self.props("ApiFunction")["Environment"]["Variables"]
        self.assertEqual(env, {
            "APP_ENV": "production", "DATA_MODE": "synthetic", "TABLE_PREFIX": PREFIX,
            "REPOSITORY_BACKEND": "dynamodb", "ROUTING_MODE": "simulated", "ROUTING_FALLBACK": "disabled",
            "AUTH_MODE": "cognito", "COGNITO_USER_POOL_ID": {"Ref": "CognitoUserPoolId"},
            "COGNITO_CLIENT_ID": {"Ref": "CognitoClientId"}, "COGNITO_SCOPE": "blanket-run/access",
            "CORS_ORIGINS": "http://localhost:5173",
        })
        policies = self.props("ApiRole")["Policies"][0]["PolicyDocument"]["Statement"]
        users = [p for p in policies if "-Users" in json.dumps(p)]
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["Action"], ["dynamodb:GetItem"])
        self.assertNotIn("geo-routes:", json.dumps(self.document))
        self.assertNotIn("RouteData", json.dumps(self.document))
        expiry = self.props("ExpiryRole")["Policies"][0]["PolicyDocument"]["Statement"]
        scans = [p for p in expiry if "dynamodb:Scan" in p["Action"]]
        self.assertEqual(len(scans), 1)
        self.assertEqual(len(scans[0]["Resource"]), 1)
        self.assertTrue(scans[0]["Resource"][0]["Fn::Sub"].endswith("-Reservations"))
        self.assertNotIn("-Users", json.dumps(expiry))

    def test_cors_and_logs_have_narrow_fields(self):
        self.assertEqual(self.props("HttpApi")["CorsConfiguration"]["AllowOrigins"], [
            "http://localhost:5173",
            {"Fn::If": ["HasProductionFrontend", {"Ref": "ProductionFrontendOrigin"}, {"Ref": "AWS::NoValue"}]},
        ])
        self.assertEqual(self.document["Parameters"]["ProductionFrontendOrigin"]["Default"], "")
        self.assertEqual(self.document["Conditions"]["HasProductionFrontend"], {
            "Fn::Not": [{"Fn::Equals": [{"Ref": "ProductionFrontendOrigin"}, ""]}],
        })
        dependents = [name for name, resource in self.resources.items()
                      if "ProductionFrontendOrigin" in json.dumps(resource)]
        self.assertEqual(dependents, ["HttpApi"])
        self.assertFalse(self.props("HttpApi")["CorsConfiguration"]["AllowCredentials"])
        scope = self.props("GatewayInvoke")["SourceArn"]["Fn::Sub"]
        self.assertTrue(scope.endswith("${HttpApi}/$default/*/api/v1/*"))
        self.assertEqual(self.props("Proxy")["PayloadFormatVersion"], "2.0")
        format = self.props("HttpStage")["AccessLogSettings"]["Format"]
        self.assertEqual(set(json.loads(format)), {"request_id", "status", "response_ms", "integration_status"})
        for logs in ("GatewayLogs", "ApiLogs", "ExpiryLogs"):
            self.assertEqual(self.props(logs)["RetentionInDays"], 14)

    def test_expiry_disabled_and_both_failure_paths_are_bound(self):
        self.assertEqual(self.document["Parameters"]["ExpiryState"]["Default"], "DISABLED")
        target = self.props("ExpirySchedule")["Target"]
        self.assertEqual(target["Input"], "{}")
        self.assertEqual(target["Arn"], {"Ref": "ExpiryLive"})
        self.assertEqual(target["RetryPolicy"]["MaximumRetryAttempts"], 1)
        async_config = self.props("ExpiryAsync")
        self.assertEqual(async_config["DestinationConfig"]["OnFailure"]["Destination"],
                         target["DeadLetterConfig"]["Arn"])
        for function in ("ApiFunction", "ExpiryFunction"):
            self.assertNotIn("ReservedConcurrentExecutions", self.props(function))
        self.assertEqual(self.props("HttpStage")["DefaultRouteSettings"],
                         {"ThrottlingBurstLimit": 20, "ThrottlingRateLimit": 10})
        trust, = self.props("SchedulerRole")["AssumeRolePolicyDocument"]["Statement"]
        self.assertEqual(trust["Condition"]["StringEquals"]["aws:SourceArn"], {"Fn::GetAtt": ["ExpiryGroup", "Arn"]})

    def test_artifact_stack_is_private_versioned_and_create_only(self):
        document = yaml.safe_load((BACKEND / "aws/artifacts.template.yaml").read_text(encoding="utf-8"))
        bucket, policy = (document["Resources"][k] for k in ("ArtifactBucket", "ArtifactBucketPolicy"))
        self.assertEqual(set(document["Resources"]), {"ArtifactBucket", "ArtifactBucketPolicy"})
        self.assertEqual(bucket["Type"], "AWS::S3::Bucket")
        self.assertEqual(policy["Type"], "AWS::S3::BucketPolicy")
        for resource in (bucket, policy):
            self.assertEqual(resource["DeletionPolicy"], "Retain")
            self.assertEqual(resource["UpdateReplacePolicy"], "Retain")
        props = bucket["Properties"]
        self.assertEqual(props["VersioningConfiguration"]["Status"], "Enabled")
        self.assertEqual(props["OwnershipControls"]["Rules"], [{"ObjectOwnership": "BucketOwnerEnforced"}])
        self.assertNotIn("AccessControl", props)
        self.assertEqual(props["BucketEncryption"]["ServerSideEncryptionConfiguration"],
                         [{"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}])
        self.assertEqual(props["PublicAccessBlockConfiguration"], {
            key: True for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
        })
        statements = {s["Sid"]: s for s in policy["Properties"]["PolicyDocument"]["Statement"]}
        self.assertTrue(all(s["Effect"] == "Deny" for s in statements.values()))
        self.assertEqual(statements["DenyInsecureTransport"]["Condition"], {"Bool": {"aws:SecureTransport": "false"}})
        upload = statements["RequireCreateOnlyReleaseUploads"]
        self.assertEqual(upload["Action"], "s3:PutObject")
        self.assertEqual(upload["Condition"], {"StringNotEquals": {"s3:if-none-match": "*"}})
        self.assertEqual(statements["PreserveRollbackArtifacts"]["Action"], ["s3:DeleteObject", "s3:DeleteObjectVersion"])

    def test_release_inputs_pin_digest_version_and_exact_https_origin(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Path(root) / "artifact.zip"
            with ZipFile(archive, "w") as package:
                for path in ("backend/app/aws_runtime.py", "mangum/__init__.py", "pydantic_core/wheel.so"):
                    package.writestr(path, "")
            args = (archive, "private-example-bucket", "ap-southeast-2_Test", "testClient")
            release = prepare(*args, version="s3version")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(release["key"], f"blanket-run/releases/{digest}.zip")
            params = {p["ParameterKey"]: p["ParameterValue"] for p in release["parameters"]}
            self.assertEqual(params["ArtifactVersion"], "s3version")
            self.assertEqual(params["ExpiryState"], "DISABLED")
            self.assertEqual(params["ProductionFrontendOrigin"], "")
            hosted = prepare(*args, "https://app.example.invalid", "s3version")
            self.assertIn({"ParameterKey": "ProductionFrontendOrigin", "ParameterValue": "https://app.example.invalid"},
                          hosted["parameters"])
            for origin in ("http://localhost:5173", "https://*.invalid", "*",
                           "https://example.invalid/path", "https://a..invalid", "https://example.invalid/"):
                with self.assertRaisesRegex(ValueError, "ProductionFrontendOrigin"):
                    prepare(*args, origin, "s3version")
            with self.assertRaisesRegex(ValueError, "immutable"):
                prepare(*args, "https://example.invalid", "null")
