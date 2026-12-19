"""Bind a repository and provider at deployment. Each handler accepts an EventBridge event."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from .config import WeatherPolicy
from .repositories import WritableRepository
from .reservations import expire_due
from .weather import WeatherProvider, refresh_weather


@dataclass
class ScheduledJobs:
    repository: WritableRepository
    provider: WeatherProvider
    policy: WeatherPolicy
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)

    def expiry(self, event, context):
        return {"released": len(expire_due(self.repository, self.clock()))}

    def route_cleanup(self, event, context):
        """Run separately from reservation expiry. Fail the job on storage errors."""
        removed = self.repository.purge_routes()
        return {"deleted_routes": removed}

    def weather(self, event, context):
        run_id = event.get("id")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("A stable event ID is required")
        return refresh_weather(self.repository, self.provider, self.clock(), self.policy, run_id)
