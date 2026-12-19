"""Persist advisory previews and approve them one idempotent task at a time."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import uuid4

from .config import Settings
from .contracts.blanket_run import (
    AllocationApprove, AllocationInput, AllocationPlan, AllocationResult, Delivery, ShelterRequest,
)
from .management import Mutation
from .matching import propose
from .repositories import RuleViolation, Transaction
from .reservations import StaleCandidate, reserve
from .routing import RoutingProvider


class Allocator:
    def __init__(self, settings: Settings, routes: RoutingProvider, clock: Callable[[], datetime]):
        self.settings = settings
        self.routes = routes
        self.clock = clock

    def preview(self, write: Mutation, body: AllocationInput) -> AllocationPlan:
        repo = write.repository
        scope = (write.actor, write.operation, write.key, write.fingerprint(body), AllocationPlan)
        previous = repo.replay(*scope)
        if previous is not None:
            return previous
        # No provider call while holding a database write transaction.
        tasks, outstanding = propose(repo.snapshot(), body.request_id, self.routes)
        plan = AllocationPlan(
            plan_id="PLAN-" + uuid4().hex, request_id=body.request_id,
            candidates=[task for task, _ in tasks], unallocated_quantity=outstanding,
            expires_at=self.clock() + timedelta(seconds=self.settings.plan_seconds),
        )

        def persist(tx: Transaction):
            tx.insert(plan, {
                "inputs": [inputs for _, inputs in tasks],
                "budget": sum(c.quantity for c in plan.candidates),
                "algorithm": "greedy-v1",
            })
            return plan

        return repo.execute(*scope, persist)

    def approve(self, write: Mutation, body: AllocationApprove) -> AllocationResult:
        repo = write.repository
        fingerprint = write.fingerprint(body)
        scope = (write.actor, write.operation, write.key, fingerprint, AllocationResult)
        previous = repo.replay(*scope)
        if previous is not None:
            return previous
        owner = hashlib.sha256(json.dumps([write.actor.sub, write.key, fingerprint]).encode()).hexdigest()
        plan, state = repo.read(AllocationPlan, body.plan_id)
        if state.get("owner", owner) != owner:
            raise RuleViolation(409, "Plan already approved or in progress")
        if not plan.candidates:
            raise RuleViolation(409, "No feasible task. Leave pending and replan.")

        tasks = list(zip(plan.candidates, state["inputs"], strict=True))
        budget = sum(c.quantity for c in plan.candidates)
        committed = []
        retries = 0

        # Replaying each durable child reconstructs the original response even
        # after an interrupted approval, a different worker, or later expiry.
        while budget:
            index = len(committed)
            child = (write.actor, f"approveAllocation.task.{index}", write.key, fingerprint, Delivery)
            delivery = repo.replay(*child)
            if delivery is None:
                if self.clock() >= plan.expires_at:
                    if committed:
                        break
                    raise RuleViolation(409, "Preview expired. Generate a fresh plan.")
                if tasks is None:
                    # A previous worker committed a replacement. Its split may
                    # differ from the preview, so rebuild only the unused budget.
                    try:
                        tasks, _ = propose(repo.snapshot(), plan.request_id, self.routes, budget)
                    except RuleViolation as exc:
                        if exc.status in {409, 503}:
                            break
                        raise
                if not tasks:
                    break
                candidate, inputs = tasks[0]
                try:
                    delivery = repo.execute(*child, lambda tx: reserve(
                        tx, plan.plan_id, owner, index, candidate, inputs, self.clock(),
                        self.settings.reservation_seconds,
                    ))
                except StaleCandidate:
                    retries += 1
                    if retries > 2:
                        if committed:
                            break
                        raise
                    try:
                        alternatives, _ = propose(repo.snapshot(), plan.request_id, self.routes, budget)
                    except RuleViolation as exc:
                        if committed and exc.status in {409, 503}:
                            break
                        raise
                    # A contested 30 cannot silently become a second 20 from 50.
                    if sum(c.quantity for c, _ in alternatives) < candidate.quantity:
                        if committed:
                            break
                        raise
                    tasks = alternatives
                    continue
            committed.append(delivery)
            budget -= delivery.quantity
            if tasks:
                expected, _ = tasks.pop(0)
                if (delivery.centre_id, delivery.volunteer_id, delivery.quantity) != (
                    expected.centre_id, expected.volunteer_id, expected.quantity,
                ):
                    tasks = None
            elif budget:
                tasks = None
            retries = 0

        def finish(tx: Transaction):
            current = tx.get(AllocationPlan, plan.plan_id)
            progress = tx.details(AllocationPlan, plan.plan_id)
            if (progress.get("owner") != owner or progress.get("step") != len(committed)
                    or progress.get("closed")):
                raise RuleViolation(409, "Approval progress changed. Retry with the original key.")
            progress["closed"] = True
            tx.update(current, current, progress)
            request = tx.get(ShelterRequest, plan.request_id)
            return AllocationResult(deliveries=committed, unallocated_quantity=request.remaining_quantity)

        return repo.execute(*scope, finish)
