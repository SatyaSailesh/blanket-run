"""Offline checks only. No real profile resolution, account requests or writes."""

import json
import os
import secrets
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from backend.app.config import Settings
from backend.app.dynamo_access import connect, key_schema
from backend.app.dynamo_repository import KEYS, DynamoRepository
from backend.app.factory import create_app
from backend.scripts import import_seed
from backend.scripts.deployment_plan import plan
from backend.scripts.dynamo_template import TEMPLATE, template
from backend.tests import aws_reservations

PROFILE, REGION, ACCOUNT, PREFIX = "blanket-run", "ap-southeast-2", "000000000000", "test-dev-synthetic"


def describe(TableName):
    name = TableName.removeprefix(PREFIX + "-")
    return {"Table": {
        "TableArn": f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{TableName}",
        "TableStatus": "ACTIVE", "BillingModeSummary": {"BillingMode": "PAY_PER_REQUEST"},
        **key_schema(KEYS[name]),
    }}


class DynamoIntegration(unittest.TestCase):
    def setUp(self):
        patcher = patch("backend.app.dynamo_access.boto3.Session")
        self.session = patcher.start()
        self.addCleanup(patcher.stop)
        self.db, self.sts = Mock(), Mock()
        self.sts.get_caller_identity.return_value = {"Account": ACCOUNT}
        self.db.describe_table.side_effect = describe
        self.session.return_value.client.side_effect = lambda service, config: {
            "dynamodb": self.db, "sts": self.sts,
        }[service]

    def test_template_matches_all_table_keys_and_only_tables(self):
        saved = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.assertEqual(saved, template())
        self.assertEqual(set(saved["Resources"]), set(KEYS))
        self.assertEqual(len(KEYS), 17)
        for name, resource in saved["Resources"].items():
            self.assertEqual(resource["Type"], "AWS::DynamoDB::Table")
            p = resource["Properties"]
            self.assertEqual(p["TableName"], {"Fn::Sub": "${TablePrefix}-" + name})
            self.assertEqual(p["KeySchema"], [{"AttributeName": KEYS[name], "KeyType": "HASH"}])
            self.assertEqual(p["AttributeDefinitions"], [{"AttributeName": KEYS[name], "AttributeType": "S"}])
            self.assertEqual(p["BillingMode"], "PAY_PER_REQUEST")
            for key in ("LocalSecondaryIndexes", "GlobalSecondaryIndexes", "TimeToLiveSpecification"):
                self.assertNotIn(key, p)

    def test_settings_and_repository_use_explicit_profile_without_implicit_seeding(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory, ".env")
            path.write_text("APP_ENV=development\nAUTH_MODE=local\n"
                            f"AWS_PROFILE={PROFILE}\nAWS_REGION={REGION}\nTABLE_PREFIX={PREFIX}\n"
                            f"AWS_EXPECTED_ACCOUNT_ID={ACCOUNT}\nLOCAL_JWT_SECRET={secrets.token_hex(32)}\n",
                            encoding="utf-8")
            self.assertEqual(Settings.load(path).repository_backend, "sqlite")
            os.environ["REPOSITORY_BACKEND"] = "dynamodb"
            app = create_app(Settings.load(path))
        self.assertIsInstance(app.state.repository, DynamoRepository)
        self.assertEqual(app.state.repository.prefix, PREFIX)
        self.session.assert_called_once_with(profile_name=PROFILE, region_name=REGION)
        self.assertTrue(all(call.kwargs["config"].ignore_configured_endpoint_urls
                            for call in self.session.return_value.client.call_args_list))
        self.assertEqual([call[0] for call in self.db.method_calls], ["describe_table"] * len(KEYS))

    def test_bad_config_or_account_stops_before_dynamo(self):
        with self.assertRaises(ValueError):
            Settings(repository_backend="dynamo")
        for prefix, env in [("test-synthetic", "development"), (PREFIX, "production"),
                            ("jobs-race-synthetic", "development")]:
            with self.assertRaises(ValueError):
                create_app(Settings(app_env=env, auth_mode="local", repository_backend="dynamodb", table_prefix=prefix,
                                    local_jwt_secret=secrets.token_hex(32), aws_profile=PROFILE,
                                    aws_region=REGION, aws_expected_account=ACCOUNT))
        for args in (("", REGION, ACCOUNT, PREFIX), (PROFILE, "", ACCOUNT, PREFIX),
                     (PROFILE, REGION, "", PREFIX), (PROFILE, REGION, ACCOUNT, "live")):
            with self.assertRaises(ValueError):
                connect(*args)
        self.session.assert_not_called()
        self.sts.get_caller_identity.return_value = {"Account": "111111111111"}
        with self.assertRaisesRegex(ValueError, "account mismatch"):
            connect(PROFILE, REGION, ACCOUNT, PREFIX)
        self.assertFalse(self.db.method_calls)

    def test_schema_billing_or_arn_drift_stops_before_writes(self):
        self.db.describe_table.side_effect = None
        for change in ({"TableArn": "other"}, {"TableStatus": "CREATING"}, {"KeySchema": []},
                       {"AttributeDefinitions": []}, {"GlobalSecondaryIndexes": [{}]},
                       {"BillingModeSummary": {"BillingMode": "PROVISIONED"}}):
            table = describe(PREFIX + "-Centres")["Table"]
            self.db.describe_table.return_value = {"Table": table | change}
            with self.assertRaisesRegex(ValueError, "configuration"):
                connect(PROFILE, REGION, ACCOUNT, PREFIX)
        self.db.transact_write_items.assert_not_called()

    def test_write_commands_need_explicit_guards(self):
        args = ["--region", REGION, "--approved-account", ACCOUNT, "--profile", PROFILE]
        race = ["--prefix", "test-race-synthetic"]
        dev = ["--prefix", PREFIX]
        for main, argv in (
            (import_seed.main, ["apply", *dev]),
            (import_seed.main, ["apply", *dev, "--expected-sha256", "unreviewed"]),
            (import_seed.main, ["apply", *race]),
            (aws_reservations.main, ["--case", "stock", *race]),
            (aws_reservations.main, ["--case", "stock", *dev, "--allow-test-writes"]),
        ):
            with (patch.object(sys, "argv", ["command", *argv, *args]), redirect_stderr(StringIO()),
                  self.assertRaises(SystemExit) as failure):
                main()
            self.assertNotEqual(failure.exception.code, 0)
        self.session.assert_not_called()

    def test_import_offline_plan_and_read_only_verification(self):
        output = StringIO()
        with patch.object(sys, "argv", ["import_seed"]), redirect_stdout(output):
            import_seed.main()
        self.session.assert_not_called()
        summary = json.loads(output.getvalue())
        self.assertEqual((summary["rows"], summary["transactions"]), (1270, 16))
        for operation in ("verify", "apply"):
            argv = ["import_seed", operation, "--profile", PROFILE, "--region", REGION,
                    "--approved-account", ACCOUNT, "--prefix", PREFIX, "--expected-sha256", summary["sha256"]]
            with (patch.object(sys, "argv", argv), patch.object(import_seed, "import_or_verify") as run,
                  redirect_stdout(StringIO())):
                run.return_value = {}
                import_seed.main()
            self.assertEqual(run.call_args.kwargs, {"apply": operation == "apply"})
            self.assertIs(run.call_args.args[0].client, self.db)

    def test_review_policies_separate_metadata_verification_and_transactions(self):
        iam = plan()["iam"]
        for role in ("metadata", "verify"):
            for statement in iam[role]["Statement"]:
                self.assertTrue(set(statement["Action"]) <= {
                    "dynamodb:DescribeTable", "dynamodb:GetItem", "dynamodb:Scan",
                })
        for role in ("race", "import", "development"):
            for statement in iam[role]["Statement"]:
                if set(statement["Action"]) & {"dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem"}:
                    if role == "development" and statement["Resource"][0].endswith("-AuditEvents"):
                        continue
                    self.assertEqual(statement["Condition"]["StringEquals"]["dynamodb:EnclosingOperation"],
                                     "TransactWriteItems")
        self.assertNotIn("Users", json.dumps(iam["development"]))
        self.assertNotIn("geo-routes", json.dumps(iam["development"]))
