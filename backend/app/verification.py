"""Out-of-band development challenges. No HTTP issuance or plaintext storage."""

import hashlib
import secrets
from datetime import datetime, timedelta
from uuid import uuid4

from .contracts.blanket_run import ContractModel, Delivery, Volunteer
from .matching import eligible
from .records import VerificationCode
from .repositories import RuleViolation, Transaction, WritableRepository
from .security import Principal

MAX_FAILURES = 5
VALID_FOR = timedelta(minutes=5)


class Issued(ContractModel):
    delivery_id: str
    expires_at: datetime


def issue_demo_code(repo: WritableRepository, actor: Principal, delivery_id: str,
                    now: datetime, *, backup_id: str = "") -> str:
    """Private local recipient only. The API and scheduled jobs never call this."""
    purpose = "handover" if backup_id else "receipt"
    token = secrets.token_urlsafe(16)
    expires = now + VALID_FOR

    def issue(tx: Transaction) -> Issued:
        task = tx.get(Delivery, delivery_id)
        recipient = ("volunteer", task.volunteer_id) if backup_id else ("shelter", task.shelter_id)
        if (actor.role, actor.entity_id) != recipient:
            raise RuleViolation(403, "Only the designated recipient can access a demo code")
        expected = "handover_pending" if backup_id else "in_transit"
        if task.status != expected or tx.details(Delivery, delivery_id).get("custodian") != task.volunteer_id:
            raise RuleViolation(409, "A code cannot be issued at this stage")
        if backup_id:
            backup = tx.get(Volunteer, backup_id)
            if not eligible(backup) or backup.capacity_blankets < task.quantity or backup_id == task.volunteer_id:
                raise RuleViolation(409, "Backup cannot take custody")
        record = VerificationCode(
            delivery_id=delivery_id, purpose=purpose, volunteer_id=task.volunteer_id,
            backup_volunteer_id=backup_id, digest=hashlib.sha256(token.encode()).hexdigest(),
            expires_at=expires,
        )
        try:
            previous = tx.get(VerificationCode, delivery_id)
        except RuleViolation as exc:
            if exc.status != 404:
                raise
            tx.insert(record)
        else:
            tx.update(previous, record)
        return Issued(delivery_id=delivery_id, expires_at=expires)

    repo.execute(actor, "issueDemoCode", uuid4().hex, delivery_id, Issued, issue)
    return token


def verify(tx: Transaction, task: Delivery, now: datetime, supplied: str, backup_id: str = "") -> bool:
    """Commit a failed attempt with its idempotency result before returning a 409."""
    try:
        record = tx.get(VerificationCode, task.delivery_id)
    except RuleViolation as exc:
        if exc.status != 404:
            raise
        raise RuleViolation(409, "Verification required") from exc
    if (record.used or record.expires_at <= now or record.attempts >= MAX_FAILURES
            or record.purpose != ("handover" if backup_id else "receipt")
            or record.volunteer_id != task.volunteer_id or record.backup_volunteer_id != backup_id):
        raise RuleViolation(409, "Verification unavailable or expired")
    valid = secrets.compare_digest(record.digest, hashlib.sha256(supplied.encode()).hexdigest())
    tx.update(record, record.model_copy(update={
        "used": valid, "attempts": record.attempts + int(not valid),
        "digest": "" if valid else record.digest,
    }))
    return valid
