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
from .records import IDS, Reservation, audit_details, contact, operational_details, summary
from .route_retention import RouteCodec, check_archive, utc_now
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
    def __init__(self, db: sqlite3.Connection, route_path: Path, clock):
        self.db = db
        self.changes = []
        self.route_path = route_path
        self.routes = RouteCodec(self._fetch_route, clock)
        self.attached = False

    def _attach(self):
        if self.attached:
            return
        # SQLite's atomic multi-file commit requires an on-disk main DB and
        # rollback journals. Never silently switch an operator's WAL setting.
        self.db.execute("ATTACH DATABASE ? AS transient_routes", (str(self.route_path),))
        for name in ("main", "transient_routes"):
            mode = self.db.execute(f"PRAGMA {name}.journal_mode").fetchone()[0]
            if mode not in ("delete", "truncate"):
                raise RuleViolation(503, "Route storage requires SQLite rollback journals")
        self.db.execute("PRAGMA transient_routes.secure_delete=ON")
        self.db.execute("""CREATE TABLE IF NOT EXISTS transient_routes.payloads (
            route_id TEXT PRIMARY KEY, expires_at INTEGER NOT NULL, payload TEXT NOT NULL
        )""")
        self.attached = True

    def _fetch_route(self, ref):
        if not self.route_path.exists():
            return None
        self._attach()
        return self.db.execute(
            "SELECT expires_at, payload FROM transient_routes.payloads WHERE route_id=?", (ref,),
        ).fetchone()

    def flush_routes(self):
        if self.routes.pending:
            self._attach()
            self.db.executemany(
                "INSERT INTO transient_routes.payloads VALUES(?,?,?)",
                [(ref, expires, data) for ref, (expires, data) in self.routes.pending.items()],
            )

    def _row(self, model: type[T], identity: str) -> sqlite3.Row:
        row = self.db.execute(
            "SELECT payload, private FROM records WHERE kind=? AND id=?",
            (model.__name__, identity),
        ).fetchone()
        if row is None:
            raise RuleViolation(404, f"{model.__name__} not found")
        return row

    def get(self, model: type[T], identity: str) -> T:
        return self.routes.decode(model, self._row(model, identity)["payload"])

    def details(self, model: type[T], identity: str) -> dict:
        return json.loads(self._row(model, identity)["private"])

    def list(self, model: type[T]) -> list[T]:
        rows = self.db.execute(
            "SELECT payload FROM records WHERE kind=? ORDER BY id", (model.__name__,)
        )
        return [self.routes.decode(model, row["payload"]) for row in rows]

    def volunteer_registered_or_pending(self, volunteer_id: str) -> bool:
        return self.db.execute("""
            SELECT 1 FROM records WHERE (kind='Volunteer' AND id=?)
            OR (kind='Application' AND json_extract(payload,'$.status')='pending_verification'
                AND json_extract(private,'$.volunteer_id')=?) LIMIT 1
        """, (volunteer_id, volunteer_id)).fetchone() is not None

    def insert(self, record: T, details: dict | None = None) -> None:
        kind = type(record).__name__
        identity = getattr(record, IDS[type(record)])
        details = operational_details(record, details or {})
        self.db.execute(
            "INSERT INTO records(kind,id,payload,private,contact) VALUES(?,?,?,?,?)",
            (kind, identity, self.routes.encode(record), json.dumps(details), contact(record, details)),
        )
        self.changes.append({"kind": kind, "id": identity, "before": None, "after": summary(record)})

    def update(self, old: T, new: T, details: dict | None = None) -> None:
        kind = type(old).__name__
        identity = getattr(old, IDS[type(old)])
        if details is None:
            details = self.details(type(old), identity)
        details = operational_details(new, details)
        self.db.execute(
            "UPDATE records SET payload=?,private=?,contact=? WHERE kind=? AND id=?",
            (self.routes.encode(new), json.dumps(details), contact(new, details), kind, identity),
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
        return self.routes.decode(model, row["response"])

    def audit(self, actor: Principal, operation: str) -> str:
        event_id = uuid4().hex
        self.db.execute(
            "INSERT INTO audit VALUES(?,?,?,?,?,?,?)",
            (event_id, actor.sub, actor.role, actor.entity_id, operation,
             datetime.now(timezone.utc).isoformat(), json.dumps(self.changes)),
        )
        return event_id


class SQLiteRepository:
    def __init__(self, path: Path, *, route_clock=utc_now):
        self.path = path
        self.route_path = path.with_name(path.name + ".routes")
        self.route_clock = route_clock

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
                tx = SQLiteTransaction(db, self.route_path, self.route_clock)
                yield tx
                tx.flush_routes()
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode in (
                sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY, sqlite3.SQLITE_CONSTRAINT_UNIQUE,
            ):
                raise RuleViolation(409, "Contact or record already registered") from exc
            raise RuleViolation(503, "Local storage rejected the transaction") from exc
        except sqlite3.DatabaseError as exc:
            raise RuleViolation(503, "Local storage unavailable") from exc

    def purge_routes(self):
        if not self.route_path.exists():
            return 0
        with self._transaction(write=True) as tx:
            tx._attach()
            return tx.db.execute(
                "DELETE FROM transient_routes.payloads WHERE expires_at <= ?",
                (self.route_clock().timestamp(),),
            ).rowcount

    def backup_operations(self, destination: sqlite3.Connection):
        """Logical copy into an empty database. Exclude old pages, sidecars and journals."""
        if destination.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            raise ValueError("Backup destination must be empty")
        with self._transaction() as tx, destination:
            destination.executescript(SCHEMA)
            for table in ("metadata", "records", "audit", "idempotency"):
                for row in tx.db.execute(f"SELECT * FROM {table}"):
                    # Reject pre-isolation stores pending manual review. A raw
                    # database file copy can also carry historical free pages.
                    for field in ("payload", "private", "changes", "response"):
                        if field in row.keys():
                            check_archive(json.loads(row[field]))
                    columns = ",".join("?" for _ in row)
                    destination.execute(f"INSERT INTO {table} VALUES({columns})", tuple(row))

    def initialize(self, seed_factory: Callable[[], Seed]) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction(write=True, setup=True) as tx:
            if tx.db.execute("SELECT 1 FROM metadata WHERE name='seed'").fetchone():
                return False
            seed = seed_factory()
            for record, private in seed.storage_rows():
                tx.insert(record, private)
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
                (*scope, fingerprint, tx.routes.encode(result), event_id),
            )
        return tx.routes.result(result)
