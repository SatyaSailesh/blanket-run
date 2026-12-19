import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from .config import FIXTURES
from .contracts.blanket_run import (
    Application, Centre, ContractModel, Delivery, Donation, Shelter, ShelterRequest, Volunteer,
)
from .security import Principal
from .records import Reservation

T = TypeVar("T", bound=ContractModel)


class RuleViolation(Exception):
    """A safe explanation of a rejected operation, suitable for the Error body."""

    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


class Snapshot(BaseModel):
    """Advisory records for listings and planning. Check fresh rows at commit."""

    model_config = ConfigDict(frozen=True)

    centres: tuple[Centre, ...]
    shelters: tuple[Shelter, ...]
    volunteers: tuple[Volunteer, ...]
    requests: tuple[ShelterRequest, ...]
    deliveries: tuple[Delivery, ...]
    donations: tuple[Donation, ...] = ()
    applications: tuple[Application, ...] = ()
    donor_subjects: dict[str, str] = Field(default_factory=dict)
    urgencies: dict[str, str] = Field(default_factory=dict)


class Repository(Protocol):
    def snapshot(self) -> Snapshot: ...


def read_view(repo: Repository, operation: str) -> Snapshot:
    """Allow adapters to limit reads to the tables actually used by an operation."""
    if hasattr(type(repo), "snapshot_for"):
        return repo.snapshot_for(operation)
    return repo.snapshot()


class Transaction(Protocol):
    def volunteer_registered_or_pending(self, volunteer_id: str) -> bool: ...
    def get(self, model: type[T], identity: str) -> T: ...
    def details(self, model: type[T], identity: str) -> dict: ...
    def list(self, model: type[T]) -> list[T]: ...
    def insert(self, record: T, details: dict | None = None) -> None: ...
    def update(self, old: T, new: T, details: dict | None = None) -> None: ...


@runtime_checkable
class WritableRepository(Repository, Protocol):
    def record_conflict(self, actor: Principal, operation: str) -> None: ...
    def count_conflicts(self) -> int: ...
    def read(self, model: type[T], identity: str) -> tuple[T, dict]: ...
    def due(self, now: datetime) -> list[Reservation]: ...
    def replay(
        self, actor: Principal, operation: str, key: str, fingerprint: str, model: type[T],
    ) -> T | None: ...

    def execute(
        self, actor: Principal, operation: str, key: str, fingerprint: str,
        result_model: type[T], change: Callable[[Transaction], T],
    ) -> T: ...


class LocalRepository:
    """Read-only shared examples, kept for the Phase 1 integration checks."""

    def __init__(self, path: Path = FIXTURES):
        examples = json.loads(path.read_text(encoding="utf-8"))
        # Validate as JSON so the strict shared models parse ISO timestamps.
        records = {
            "centres": examples["listCentres"]["response"],
            "shelters": examples["listShelters"]["response"],
            "volunteers": examples["listVolunteers"]["response"],
            "requests": examples["listRequests"]["response"],
            "deliveries": examples["listDeliveries"]["response"],
        }
        self._snapshot = Snapshot.model_validate_json(json.dumps(records))

    def snapshot(self) -> Snapshot:
        return self._snapshot
