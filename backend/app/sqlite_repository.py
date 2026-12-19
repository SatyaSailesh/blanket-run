"""Local-only adapter. Each write holds a SQLite transaction through audit and replay."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .contracts.blanket_run import (
    Application, Centre, Delivery, Donation, Shelter, ShelterRequest, Volunteer,
)
from .repositories import RuleViolation, Snapshot, T, Transaction
from .records import IDS, Reservation, audit_details, contact, summary
from .security import Principal
from .seed_data import Seed

SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS records (
    kind TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
    private TEXT NOT NULL, contact TEXT UNIQUE, PRIMARY KEY(kind, id)
);
CREATE TABLE IF NOT EXISTS audit (
    event_id TEXT PRIMARY KEY, actor TEXT NOT NULL, role TEXT NOT NULL, scope TEXT,
    operation TEXT NOT NULL, occurred_at TEXT NOT NULL, changes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS idempotency (
    subject TEXT NOT NULL, operation TEXT NOT NULL, key TEXT NOT NULL,
    fingerprint TEXT NOT NULL, response TEXT NOT NULL, event_id TEXT NOT NULL REFERENCES audit,
    PRIMARY KEY(subject, operation, key)
);
"""


class SQLiteTransaction:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.changes = []

    def _row(self, model: type[T], identity: str) -> sqlite3.Row:
        row = self.db.execute(
            "SELECT payload, private FROM records WHERE kind=? AND id=?",
            (model.__name__, identity),
        ).fetchone()
        if row is None:
            raise RuleViolation(404, f"{model.__name__} not found")
        return row

    def get(self, model: type[T], identity: str) -> T:
        return model.model_validate_json(self._row(model, identity)["payload"])

    def details(self, model: type[T], identity: str) -> dict:
        return json.loads(self._row(model, identity)["private"])

    def list(self, model: type[T]) -> list[T]:
        rows = self.db.execute(
            "SELECT payload FROM records WHERE kind=? ORDER BY id", (model.__name__,)
        )
        return [model.model_validate_json(row["payload"]) for row in rows]

    def insert(self, record: T, details: dict | None = None) -> None:
        kind = type(record).__name__
        identity = getattr(record, IDS[type(record)])
        details = details or {}
        self.db.execute(
            "INSERT INTO records(kind,id,payload,private,contact) VALUES(?,?,?,?,?)",
            (kind, identity, record.model_dump_json(), json.dumps(details), contact(record, details)),
        )
        self.changes.append({"kind": kind, "id": identity, "before": None, "after": summary(record)})

    def update(self, old: T, new: T, details: dict | None = None) -> None:
        kind = type(old).__name__
        identity = getattr(old, IDS[type(old)])
        if details is None:
            details = self.details(type(old), identity)
        self.db.execute(
            "UPDATE records SET payload=?,private=?,contact=? WHERE kind=? AND id=?",
            (new.model_dump_json(), json.dumps(details), contact(new, details), kind, identity),
        )
        self.changes.append({
            "kind": kind, "id": identity, "before": summary(old),
            "after": summary(new) | audit_details(details),
        })

    def replay(self, scope, fingerprint: str, model: type[T]) -> T | None:
        row = self.db.execute(
            "SELECT fingerprint,response FROM idempotency WHERE subject=? AND operation=? AND key=?",
            scope,
        ).fetchone()
        if not row:
            return None
        if row["fingerprint"] != fingerprint:
            raise RuleViolation(409, "Idempotency key was used for a different request")
        return model.model_validate_json(row["response"])

    def audit(self, actor: Principal, operation: str) -> str:
        event_id = uuid4().hex
        self.db.execute(
            "INSERT INTO audit VALUES(?,?,?,?,?,?,?)",
            (event_id, actor.sub, actor.role, actor.entity_id, operation,
             datetime.now(timezone.utc).isoformat(), json.dumps(self.changes)),
        )
        return event_id


class SQLiteRepository:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def _transaction(self, *, write=False, setup=False):
        try:
            with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                if setup:
                    db.executescript(SCHEMA)
                # Acquire the write lock before reading stock, demand, or replay state.
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield SQLiteTransaction(db)
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode in (
                sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY, sqlite3.SQLITE_CONSTRAINT_UNIQUE,
            ):
                raise RuleViolation(409, "Contact or record already registered") from exc
            raise RuleViolation(503, "Local storage rejected the transaction") from exc
        except sqlite3.DatabaseError as exc:
            raise RuleViolation(503, "Local storage unavailable") from exc

    def initialize(self, seed_factory: Callable[[], Seed]) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction(write=True, setup=True) as tx:
            if tx.db.execute("SELECT 1 FROM metadata WHERE name='seed'").fetchone():
                return False
            seed = seed_factory()
            for record in [*seed.centres, *seed.shelters, *seed.deliveries,
                           *seed.needs, *seed.emergencies]:
                tx.insert(record)
            for v in seed.volunteers:
                tx.insert(v, {"profile": seed.profiles[v.volunteer_id].model_dump()})
            for d in seed.donations:
                tx.insert(d, {"owner": f"demo-donor-{d.donation_id}", "accepted_quantity": d.quantity})
            for r in seed.requests:
                tx.insert(r, {"urgency": "medium", "reason": "Synthetic winter relief"})
            tx.audit(Principal(sub="synthetic-seed", role="admin"), "initialize")
            tx.db.execute("INSERT INTO metadata VALUES('seed',?)", (json.dumps(seed.summary()),))
            return True

    def snapshot(self) -> Snapshot:
        with self._transaction() as tx:
            owners = tx.db.execute(
                "SELECT id, json_extract(private,'$.owner') FROM records WHERE kind='Donation'"
            )
            urgencies = tx.db.execute(
                "SELECT id, json_extract(private,'$.urgency') FROM records WHERE kind='ShelterRequest'"
            )
            return Snapshot(
                urgencies={rid: urgency or "medium" for rid, urgency in urgencies},
                centres=tx.list(Centre), shelters=tx.list(Shelter), volunteers=tx.list(Volunteer),
                requests=tx.list(ShelterRequest), deliveries=tx.list(Delivery),
                donations=tx.list(Donation), applications=tx.list(Application),
                donor_subjects={identity: subject for identity, subject in owners},
            )

    def read(self, model: type[T], identity: str) -> tuple[T, dict]:
        with self._transaction() as tx:
            return tx.get(model, identity), tx.details(model, identity)

    def record_conflict(self, actor: Principal, operation: str) -> None:
        with self._transaction(write=True) as tx:
            tx.changes.append({"rejected_operation": operation})
            tx.audit(actor, "blockedConflict")

    def count_conflicts(self) -> int:
        with self._transaction() as tx:
            return tx.db.execute("SELECT count(*) FROM audit WHERE operation='blockedConflict'").fetchone()[0]

    def due(self, now: datetime) -> list[Reservation]:
        with self._transaction() as tx:
            return [r for r in tx.list(Reservation) if r.status == "active" and r.expires_at <= now]

    def replay(self, actor, operation, key, fingerprint, model):
        with self._transaction() as tx:
            return tx.replay((actor.sub, operation, key), fingerprint, model)

    def execute(
        self, actor: Principal, operation: str, key: str, fingerprint: str,
        result_model: type[T], change: Callable[[Transaction], T],
    ) -> T:
        with self._transaction(write=True) as tx:
            scope = (actor.sub, operation, key)
            replay = tx.replay(scope, fingerprint, result_model)
            if replay is not None:
                return replay

            result = change(tx)
            event_id = tx.audit(actor, operation)
            tx.db.execute(
                "INSERT INTO idempotency VALUES(?,?,?,?,?,?)",
                (*scope, fingerprint, result.model_dump_json(), event_id),
            )
            return result
