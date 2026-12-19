import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.config import Settings
from backend.app.dynamo_repository import KEYS
from backend.app.factory import create_app
from backend.app.sqlite_repository import SQLiteRepository
from backend.scripts.benchmark import run
from backend.scripts.deployment_plan import plan
from backend.scripts.issue_demo_code import main as display_code
from backend.tests.test_phase2 import API


def normalized(value):
    if isinstance(value, list):
        return [normalized(child) for child in value]
    if isinstance(value, dict):
        node = {key: normalized(child) for key, child in value.items()
                if key not in {"title", "description", "examples", "example"}}
        if "const" in node:
            node["enum"] = [node.pop("const")]
        return node
    return value


class Readiness(unittest.TestCase):
    def test_all_openapi_components_parameters_and_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = SQLiteRepository(Path(directory, "test.sqlite3"))
            actual = create_app(Settings(), repository=repo).openapi()
        self.assertEqual(normalized(actual["components"]["schemas"]), normalized(API["components"]["schemas"]))
        expected = {"/api/v1" + path: ops for path, ops in API["paths"].items()}
        self.assertEqual(set(actual["paths"]), set(expected))
        for path, ops in expected.items():
            self.assertEqual(set(ops), set(actual["paths"][path]))
            for method, op in ops.items():
                found = actual["paths"][path][method]
                for key in ("operationId", "parameters", "requestBody", "responses", "x-roles"):
                    self.assertEqual(normalized(found.get(key)), normalized(op.get(key)), (path, key))

    def test_offline_plan_covers_roles_tables_and_proxy(self):
        output = plan()
        routes = output["http_api"]["routes"]
        self.assertEqual(len(routes), 31)
        self.assertEqual([k for k, v in routes.items() if v == "NONE"], ["GET /api/v1/health"])
        self.assertEqual(output["tables_string_partition_keys"], KEYS)
        for name, role in output["iam"].items():
            raw = json.dumps(role)
            self.assertNotIn("dynamodb:CreateTable", raw)
            self.assertNotIn("dynamodb:DeleteTable", raw)
            if name != "api":
                self.assertNotIn("geo-routes:", raw)
            for statement in role["Statement"]:
                self.assertNotIn("*", statement["Action"])
                self.assertNotEqual(statement["Resource"], "*")
                resources = statement["Resource"]
                if isinstance(resources, list):
                    for resource in resources:
                        self.assertIn(resource.split("<prefix>-")[1], KEYS)
        self.assertNotIn("Users", json.dumps(output["iam"]["import"]))

    def test_cli_rejects_redirected_output_before_prompts_or_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory, "test.sqlite3")
            db.touch()
            with (patch.object(Settings, "load", return_value=Settings(database_path=db)),
                  patch.object(sys, "argv", ["issue_demo_code", "id"]),
                  patch("sys.stdout.isatty", return_value=False),
                  patch("backend.scripts.issue_demo_code.issue_demo_code") as issue,
                  self.assertRaisesRegex(SystemExit, "interactive")):
                display_code()
            issue.assert_not_called()

    def test_benchmark_checks_equal_inputs_and_conservation(self):
        result = run()
        for mode in ("seeded", "cold_wave_five_drivers"):
            runs = result[mode]
            self.assertEqual(len(runs), 4)
            self.assertEqual(len({r["input_sha256"] for r in runs}), 1)
            for row in runs:
                self.assertEqual(row["inventory_error_blankets"], 0)
                self.assertEqual(row["reconciled_centres"], 20)
                self.assertLessEqual(row["confirmed_blankets"], row["requested"])
                self.assertEqual(row["stale_approvals_rejected"], row["tasks"])
                self.assertGreater(row["median_planning_ms"], 0)
        self.assertEqual(result["separate_breakdown_drills"], {"recovered": 1, "stranded": 1})
