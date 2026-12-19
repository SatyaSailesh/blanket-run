import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.app.repositories import RuleViolation
from backend.app.sqlite_repository import SQLiteRepository, SQLiteTransaction
from backend.tests.reservation_cases import ReservationCases


class SQLiteReservations(ReservationCases, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = SQLiteRepository(Path(directory.name, "reservation.sqlite3"))
        with self.repo._transaction(setup=True):
            pass

    def test_no_volunteer_leaves_request_pending(self):
        self.load(capacities=())
        plan = self.plan()
        self.assertEqual((plan.candidates, plan.unallocated_quantity), ([], 30))
        with self.assertRaises(RuleViolation):
            self.approve(plan)
        self.assertEqual(self.repo.snapshot().requests[0].status, "pending_allocation")

    def test_failed_delivery_insert_rolls_back_all_changes(self):
        self.load()
        plan = self.plan()
        before = self.repo.snapshot()
        with closing(sqlite3.connect(self.repo.path)) as db:
            db.execute("""CREATE TRIGGER reject_delivery BEFORE INSERT ON records
                          WHEN NEW.kind='Delivery' BEGIN SELECT RAISE(ABORT,'failure'); END""")
        with self.assertRaises(RuleViolation):
            self.approve(plan)
        self.assertEqual(self.repo.snapshot(), before)
        with closing(sqlite3.connect(self.repo.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM records WHERE kind='Reservation'").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM audit").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT count(*) FROM idempotency").fetchone(), (2,))

    def interrupt_second_task(self, plan):
        original = SQLiteTransaction.audit

        def fail_second(tx, actor, operation):
            if operation == "approveAllocation.task.1":
                raise RuleViolation(503, "Storage unavailable")
            return original(tx, actor, operation)

        with patch.object(SQLiteTransaction, "audit", fail_second):
            with self.assertRaises(RuleViolation) as error:
                self.approve(plan, "resume")
        self.assertEqual(error.exception.status, 503)
        self.repo = SQLiteRepository(self.repo.path)

    def test_durable_progress_after_interrupted_multi_task_approval(self):
        self.load(stocks=(100, 70, 30), capacities=(110, 100, 80), requests=(200,))
        plan = self.plan()
        self.interrupt_second_task(plan)
        self.assertEqual(len(self.repo.snapshot().deliveries), 1)
        result = self.approve(plan, "resume")
        self.assertEqual(sum(d.quantity for d in result.deliveries), 200)
        self.assertEqual(len(self.repo.snapshot().deliveries), 3)
        self.assertEqual(self.approve(plan, "resume"), result)

    def test_resume_after_one_stale_task_was_split_into_two(self):
        self.load(stocks=(60, 40, 20), capacities=(60, 40, 20), requests=(60, 60))
        plan = self.plan()
        self.assertEqual([c.quantity for c in plan.candidates], [60])
        self.approve(self.plan("R1"))
        self.interrupt_second_task(plan)
        self.assertEqual(self.repo.snapshot().requests[0].committed_quantity, 40)
        result = self.approve(plan, "resume")
        self.assertEqual([d.quantity for d in result.deliveries], [40, 20])
        self.assertEqual(result.unallocated_quantity, 0)
        self.assertEqual(len(self.repo.snapshot().deliveries), 3)
        self.assertEqual(self.approve(plan, "resume"), result)
