"""Explicit deployment adapters. Importing this module performs no I/O."""

import json
import logging
import os
import re
from datetime import datetime, timezone
from functools import lru_cache

import boto3
import httpx
from botocore.config import Config
from mangum import Mangum

from .config import LOCAL_FRONTEND_ORIGIN, Settings, synthetic_prefix
from .dynamo_repository import DynamoRepository
from .errors import error_response
from .factory import create_app
from .jobs import ScheduledJobs
from .reservations import expire_due
from .routing import limit_routes
from .weather import OpenMeteo

logger = logging.getLogger(__name__)


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Missing deployment variable {name}")
    return value


def configuration():
    settings = Settings.load(env_file=None)
    if (settings.app_env != "production" or settings.local_jwt_secret
            or os.environ.get("AWS_PROFILE") or os.environ.get("LOCAL_DB_PATH")):
        raise ValueError("Production Lambda disallows development authentication, profiles and databases")
    if any(name == "AWS_ENDPOINT_URL" or name.startswith("AWS_ENDPOINT_URL_") for name in os.environ):
        raise ValueError("Endpoint overrides are disabled in Lambda")
    prefix = required("TABLE_PREFIX")
    region = required("AWS_REGION")
    if not synthetic_prefix(prefix) or not re.fullmatch(r"[a-z]{2}-[a-z]+-\d+", region):
        raise ValueError("Invalid table prefix or AWS region")
    return settings, prefix, region


def storage(session, prefix):
    return DynamoRepository(session.client("dynamodb", config=Config(
        connect_timeout=1, read_timeout=3, retries={"mode": "standard", "total_max_attempts": 2},
        ignore_configured_endpoint_urls=True,
    )), prefix)


def build_api(session):
    settings, prefix, _ = configuration()
    if (not settings.cors_origins or any(origin != LOCAL_FRONTEND_ORIGIN and not origin.startswith("https://")
                                         for origin in settings.cors_origins)
            or settings.auth_mode != "cognito" or settings.routing_mode != "simulated"):
        raise ValueError("Require exact frontend origins, Cognito and synthetic simulated routing")
    repository = storage(session, prefix)
    app = create_app(settings, repository=repository)
    # Mangum logs the raw path at INFO, including user-supplied path parameters.
    # Gateway access logs provide request IDs, latency and status instead.
    logging.getLogger("mangum.http").disabled = True
    return Mangum(app, lifespan="off")


@lru_cache(maxsize=1)
def _api():
    _, _, region = configuration()
    return build_api(boto3.Session(region_name=region))


def api_handler(event, context):
    """HTTP API v2 proxy only. Preserve /api/v1 and reject ambiguous merged headers."""
    if event.get("version") != "2.0" or "http" not in event.get("requestContext", {}):
        raise ValueError("Expected API Gateway HTTP API payload v2")
    for key, value in (event.get("headers") or {}).items():
        if key.lower() in {"authorization", "idempotency-key"} and "," in value:
            error = error_response(422)
            return {"statusCode": error.status_code, "body": error.body.decode(),
                    "headers": {"content-type": "application/json", "cache-control": "no-store"}}
    calls = int(os.environ.get("ROUTE_CALL_LIMIT", "50"))
    if not 1 <= calls <= 100:
        raise ValueError("ROUTE_CALL_LIMIT must be 1 to 100")
    handler = _api()
    with limit_routes(calls, min(18, context.get_remaining_time_in_millis() / 1000 - 6)):
        response = handler(event, context)
    # API Gateway wraps and escapes JSON. Keep large list responses within
    # the Lambda synchronous response envelope until pagination is agreed.
    if len(json.dumps(response).encode()) > 5_900_000:
        error = error_response(503, detail="Response exceeds the gateway limit")
        return {"statusCode": error.status_code, "body": error.body.decode(),
                "headers": {"content-type": "application/json", "cache-control": "no-store"}}
    return response


@lru_cache(maxsize=1)
def _jobs_storage():
    settings, prefix, region = configuration()
    return settings, storage(boto3.Session(region_name=region), prefix)


def expiry_handler(event, context):
    _, repository = _jobs_storage()
    try:
        released = len(expire_due(repository, datetime.now(timezone.utc)))
    except Exception:
        # Preserve async Lambda failure delivery without recording row-level errors.
        logger.error("Reservation expiry failed")
        raise RuntimeError("Reservation expiry failed") from None
    logger.info("Reservation expiry released=%d", released)
    return {"released": released}


def weather_handler(event, context):
    if required("WEATHER_MODE") != "open_meteo":
        raise ValueError("External forecast access must be explicitly enabled")
    settings, repository = _jobs_storage()
    with httpx.Client() as client:
        return ScheduledJobs(repository, OpenMeteo(client), settings.weather).weather(event, context)
