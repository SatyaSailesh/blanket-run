import json
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from .config import FIXTURES
from .contracts.blanket_run import Centre, Delivery, Shelter, ShelterRequest, Volunteer


class Snapshot(BaseModel):
    """The read-only inputs for the Phase 1 lists and dashboard."""

    model_config = ConfigDict(frozen=True)

    centres: tuple[Centre, ...]
    shelters: tuple[Shelter, ...]
    volunteers: tuple[Volunteer, ...]
    requests: tuple[ShelterRequest, ...]
    deliveries: tuple[Delivery, ...]


class Repository(Protocol):
    def snapshot(self) -> Snapshot: ...


class LocalRepository:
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
