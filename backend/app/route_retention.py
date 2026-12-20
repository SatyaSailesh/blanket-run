"""Separate disposable road results from durable operational and replay records."""

import json
from datetime import datetime, timedelta, timezone
from math import ceil
from uuid import uuid4

from .contracts.blanket_run import Route

ROAD = {"amazon_location", "cached"}
LIFETIME = timedelta(hours=24)


def utc_now():
    return datetime.now(timezone.utc)


def valid_at(calculated_at, now):
    return (calculated_at.tzinfo is not None and calculated_at <= now
            and now < calculated_at + LIFETIME)


def _walk(value, transform):
    """Covers plans, deliveries and nested command results, including handovers."""
    if isinstance(value, list):
        return [_walk(item, transform) for item in value]
    if isinstance(value, dict):
        if value.get("source") in ROAD and "calculated_at" in value:
            return transform(value)
        return {k: _walk(v, transform) for k, v in value.items()}
    return value


def _empty(route):
    # The frozen v1 Route is required. Empty geometry means no usable estimate.
    # The source label and local calculation timestamp are application metadata.
    return dict(source=route["source"], calculated_at=route["calculated_at"],
                distance_km=0.0, duration_minutes=0.0, geometry=[])


def export_data(model, *, include=None):
    """Export operational fields only, even when a valid road result is in memory."""
    fields = _walk(model.model_dump(mode="json", include=include), _empty)
    # An aggregate cannot tell us which kilometres came from provider data.
    # Keep counts and fulfilment, exclude distance from durable analytics.
    fields.pop("total_distance_km", None)
    return fields


def check_archive(value):
    """Refuse a backup containing inline road results or legacy audit metrics."""
    if isinstance(value, list):
        for item in value:
            check_archive(item)
    elif isinstance(value, dict):
        if ((value.get("source") in ROAD and "calculated_at" in value
             and set(value) - {"source", "calculated_at", "route_ref"})
                or (value.get("route_source") in ROAD and
                    {"duration_minutes", "distance_km", "minutes_per_blanket", "progress_percent"} & value.keys())):
            raise ValueError("Legacy road data requires review before backup")
        for field in value.values():
            check_archive(field)


class RouteCodec:
    """One per transaction. Persist pending side records in the SAME commit."""

    def __init__(self, fetch, clock):
        self.fetch = fetch
        self.clock = clock
        self.pending = {}
        self.references = {}

    def _store(self, raw):
        route = Route.model_validate_json(json.dumps(raw))
        ref = None
        if route.geometry and valid_at(route.calculated_at, self.clock()):
            # Use opaque IDs, never coordinates or hashes of provider geometry.
            payload = route.model_dump_json()
            ref = self.references.get(payload)
            if ref is None:
                ref = uuid4().hex
                self.references[payload] = ref
                expires = ceil((route.calculated_at + LIFETIME).timestamp())
                self.pending[ref] = (expires, payload)
        return dict(route_ref=ref, source=raw["source"], calculated_at=raw["calculated_at"])

    def _resolve(self, marker):
        ref = marker.get("route_ref")
        # Never expose legacy inline provider payloads or fetch an expired result.
        created = datetime.fromisoformat(marker["calculated_at"])
        if not ref or not valid_at(created, self.clock()):
            return _empty(marker)
        row = self.pending.get(ref) or self.fetch(ref)
        if not row or row[0] <= self.clock().timestamp():
            return _empty(marker)
        route = Route.model_validate_json(row[1])
        if (route.source != marker["source"] or route.calculated_at != created
                or not valid_at(route.calculated_at, self.clock())):
            return _empty(marker)
        self.references[route.model_dump_json()] = ref
        return route.model_dump(mode="json")

    def encode(self, record):
        raw = record.model_dump_json()
        if '"amazon_location"' not in raw and '"cached"' not in raw:
            return raw
        return json.dumps(_walk(json.loads(raw), self._store), separators=(",", ":"))

    def decode(self, model, raw):
        if '"amazon_location"' in raw or '"cached"' in raw:
            raw = json.dumps(_walk(json.loads(raw), self._resolve))
        return model.model_validate_json(raw)

    def result(self, model):
        """Recheck the clock on the way out, including across a long commit."""
        def filter_route(raw):
            created = datetime.fromisoformat(raw["calculated_at"])
            return raw if valid_at(created, self.clock()) else _empty(raw)

        raw = model.model_dump_json()
        if '"amazon_location"' in raw or '"cached"' in raw:
            return type(model).model_validate_json(json.dumps(_walk(json.loads(raw), filter_route)))
        return model
