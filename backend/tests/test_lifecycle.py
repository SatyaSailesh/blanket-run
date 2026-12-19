import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from backend.app.contracts.blanket_run import Completion, Coordinate, Delivery, LocationUpdate
from backend.app.recovery import progress
from backend.app.records import VerificationCode
from backend.app.sqlite_repository import SQLiteRepository
from backend.tests.lifecycle_cases import DRIVER, LifecycleCases, SHELTER
from backend.tests.reservation_cases import ReservationCases
from backend.tests.integration_flow import DonationToReceipt


class SQLiteLifecycle(LifecycleCases, DonationToReceipt, unittest.TestCase):
    load = ReservationCases.load
    plan = ReservationCases.plan
    approve = ReservationCases.approve

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = SQLiteRepository(Path(folder.name, "test.sqlite3"))
        with self.repo._transaction(setup=True):
            pass

    def test_receipt_failure_rolls_back_code_custody_and_stock(self):
        self.prepare()
        self.collect()
        body = Completion(received_quantity=30, confirmation_code=self.issue())
        with closing(sqlite3.connect(self.repo.path)) as db:
            db.execute("""CREATE TRIGGER reject_completion BEFORE UPDATE ON records
                          WHEN NEW.kind='Delivery' BEGIN SELECT RAISE(ABORT,'failure'); END""")
            self.reject(503, "completeDelivery", SHELTER, body, "retry")
            db.execute("DROP TRIGGER reject_completion")
            self.assertFalse(self.repo.read(VerificationCode, self.identity)[0].used)
            self.conservation((70, 0, 30, 0))
            self.act("completeDelivery", SHELTER, body, "retry")
            self.conservation((70, 0, 0, 30))
            self.assertNotIn(body.confirmation_code, " ".join(db.iterdump()))

    def test_route_progress_and_declared_tracking_mode_do_not_complete_a_task(self):
        self.prepare()
        self.journey()
        line = [Coordinate(latitude=28., longitude=x) for x in (77., 77.1, 77.2)]
        route = self.task.route.model_copy(update={"geometry": line})
        self.assertAlmostEqual(progress(route, line[1]), 50)
        for mode in ("gps", "simulated"):
            body = LocationUpdate(position=line[-1], tracking_mode=mode)
            result = self.act("updateLocation", DRIVER, body)
            self.assertEqual(result.tracking_mode, mode)
            self.assertEqual(result.status, "en_route_pickup")
            self.assertEqual(result.route.source, "simulated")
            self.assertIn("progress_percent", self.repo.read(Delivery, self.identity)[1])
        self.conservation((70, 30, 0, 0))
