import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from backend.app.config import BACKEND
from backend.app.seed_data import Seed
from backend.app.sqlite_repository import SQLiteRepository
from backend.scripts.generate_dataset import generate


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = generate()

    def test_reproducible_export_and_verified_history(self):
        data = self.data
        exported = data.model_dump_json()
        self.assertEqual(generate().model_dump_json(), exported)
        self.assertEqual(Seed.model_validate_json(exported), data)
        self.assertEqual(data.summary(), {
            "seed": 20261219, "centres": 20, "shelters": 50, "volunteers": 100,
            "donations": 500, "needs": 200, "deliveries": 100, "emergencies": 20,
            "requests": 110, "verified_blankets": 6000, "delivered_blankets": 1000,
            "available_blankets": 5000,
        })
        stock = Counter()
        for donation in data.donations:
            self.assertEqual(donation.status, "verified")
            stock[donation.centre_id] += donation.quantity
        for delivery in data.deliveries:
            stock[delivery.centre_id] -= delivery.quantity
        self.assertEqual(stock, {c.centre_id: c.available_blankets for c in data.centres})
        self.assertEqual(Counter(n.shelter_id for n in data.needs),
                         {s.shelter_id: 4 for s in data.shelters})
        self.assertEqual({c.stage for c in data.emergencies}, {"before_pickup", "after_pickup"})
        self.assertTrue(any(c.backup_volunteer_id is None for c in data.emergencies))

    def test_all_generated_contract_records_pass_shared_json_schemas(self):
        api = yaml.safe_load((BACKEND.parent / "docs/openapi.yaml").read_text(encoding="utf-8"))
        data = self.data
        for records in (
            data.centres, data.shelters, data.volunteers, data.profiles.values(),
            data.donations, data.deliveries, data.requests, [n.population for n in data.needs],
            [case.report for case in data.emergencies],
        ):
            name = type(next(iter(records))).__name__
            validator = Draft202012Validator(
                {"$ref": "#/components/schemas/" + name, "components": api["components"]},
                format_checker=FormatChecker(),
            )
            for record in records:
                validator.validate(record.model_dump(mode="json"))

    def test_corrupt_seed_rejected_before_import(self):
        for group, field, value in (
            ("centres", "centre_id", "C002"),
            ("centres", "physical_stock", 0),
            ("shelters", "contact_number", "DEMO-C001"),
            ("shelters", "unallocated_demand", 0),
            ("volunteers", "location", {"latitude": 91, "longitude": 0}),
            ("donations", "centre_id", "missing"),
            ("donations", "created_at", "2026-01-01T03:00:00"),
            ("needs", "shelter_id", "missing"),
            ("deliveries", "received_quantity", 0),
            ("emergencies", "backup_volunteer_id", "missing"),
        ):
            with self.subTest(group=group, field=field):
                payload = self.data.model_dump(mode="json")
                payload[group][0][field] = value
                with self.assertRaises(ValidationError):
                    Seed.model_validate_json(json.dumps(payload))
        payload = self.data.model_dump(mode="json")
        payload["needs"][0]["population"]["total"] += 1
        with self.assertRaises(ValidationError):
            Seed.model_validate_json(json.dumps(payload))

    def test_repeat_initialization_preserves_database(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = SQLiteRepository(Path(folder, "local.sqlite3"))
            self.assertTrue(repo.initialize(lambda: self.data))
            self.assertFalse(repo.initialize(lambda: self.fail("Unexpected reseed")))
            data = repo.snapshot()
            self.assertEqual(data.centres, tuple(self.data.centres))
            self.assertEqual(len(data.volunteers), 100)
            self.assertEqual(len(data.donations), 500)
