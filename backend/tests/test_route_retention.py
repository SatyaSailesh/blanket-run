import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.app.contracts.blanket_run import Delivery
from backend.app.repositories import RuleViolation
from backend.app.sqlite_repository import SQLiteRepository, SQLiteTransaction
from backend.tests.lifecycle_cases import LifecycleCases
from backend.tests.reservation_cases import ReservationCases
from backend.tests.retention_cases import RetentionCases


class SQLiteRetention(RetentionCases, unittest.TestCase):
    load = ReservationCases.load
    plan = ReservationCases.plan
    approve = ReservationCases.approve
    act = LifecycleCases.act
    journey = LifecycleCases.journey
    collect = LifecycleCases.collect
    issue = LifecycleCases.issue
    conservation = LifecycleCases.conservation

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = SQLiteRepository(Path(directory.name, "db.sqlite3"))
        with self.repo._transaction(setup=True):
            pass

    def enable_routes(self):
        pass

    def operational_dump(self):
        with closing(sqlite3.connect(self.repo.path)) as db:
            return "\n".join(db.iterdump())

    def payload_count(self):
        with closing(sqlite3.connect(self.repo.route_path)) as db:
            return db.execute("SELECT count(*) FROM payloads").fetchone()[0]

    def drop_payloads(self):
        self.repo.route_path.unlink()

    def reject_road_writes(self):
        original = SQLiteTransaction.flush_routes

        def fail(tx):
            original(tx)
            if tx.routes.pending:
                raise sqlite3.OperationalError("Injected failure")

        return patch.object(SQLiteTransaction, "flush_routes", fail)

    def test_rollback_both_files_when_road_write_fails(self):
        self.load_road()
        before = self.operational_dump()
        with self.reject_road_writes(), self.assertRaises(RuleViolation):
            self.plan(key="preview")
        self.assertEqual(self.operational_dump(), before)
        self.plan(key="preview")
        self.assertEqual(self.payload_count(), 1)

    def test_restore_backup_without_transient_routes(self):
        self.load_road()
        plan = self.plan()
        task, = self.approve(plan, "approve").deliveries
        dest = self.repo.path.with_name("restored.sqlite3")
        with closing(sqlite3.connect(dest)) as db:
            self.repo.backup_operations(db)
        self.assertNotIn(b"28.691234", dest.read_bytes())
        restored = SQLiteRepository(dest, route_clock=lambda: self.now)
        self.assertFalse(restored.route_path.exists())
        self.assert_empty(restored.read(Delivery, task.delivery_id)[0].route)
        self.repo = restored
        self.conservation((70, 30, 0, 0))
        self.assert_empty(self.approve(plan, "approve").deliveries[0].route)
        self.conservation((70, 30, 0, 0))

    def test_legacy_inline_data_never_served_or_archived(self):
        self.load_road()
        plan = self.plan(key="preview")
        with closing(sqlite3.connect(self.repo.path)) as db, db:
            db.execute("UPDATE idempotency SET response=? WHERE key='preview'", (plan.model_dump_json(),))
        self.assert_empty(self.plan(key="preview").candidates[0].route)
        with closing(sqlite3.connect(":memory:")) as dest:
            with self.assertRaisesRegex(ValueError, "Legacy"):
                self.repo.backup_operations(dest)
            self.assertEqual(dest.execute("SELECT COUNT(*) FROM records").fetchone(), (0,))
