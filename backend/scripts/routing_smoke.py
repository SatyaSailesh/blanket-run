"""Print one proposed Routes v2 request offline. Only --live can send it."""

import argparse
import json
from time import perf_counter

from botocore.exceptions import BotoCoreError, ClientError

from backend.app.config import BACKEND, Settings
from backend.app.contracts.blanket_run import Centre, Shelter, ShelterRequest, Volunteer
from backend.app.matching import available, eligible, remaining
from backend.app.repositories import RuleViolation
from backend.app.routing import AmazonLocationRouting, limit_routes, route_request

PROFILE = "blanket-run"
REGION = "ap-southeast-2"
DATASETS = BACKEND.parent / "datasets"


def _row(name, model, key, identity):
    rows = json.loads((DATASETS / f"{name}.json").read_text(encoding="utf-8"))
    row, = (item for item in rows if item[key] == identity)
    return model.model_validate_json(json.dumps(row))


def journey():
    driver = _row("volunteers", Volunteer, "volunteer_id", "V022")
    centre = _row("centres", Centre, "centre_id", "C005")
    shelter = _row("shelters", Shelter, "shelter_id", "S005")
    request = _row("requests", ShelterRequest, "request_id", "OPEN-S005")
    if (not eligible(driver) or driver.vehicle_type != "car" or not available(centre)
            or remaining(request, shelter) != 15
            or min(driver.capacity_blankets, centre.available_blankets) < 15):
        raise ValueError("Synthetic trip no longer matches the approved scenario")
    return driver, centre, shelter


def run(live=False):
    trip = journey()
    payload = route_request(*trip)
    if not live:
        return {"mode": "dry_run", "requests_sent": 0, "region": REGION, "operation": "CalculateRoutes",
                "proposed_request": payload}

    settings = Settings.load()
    if (settings.app_env != "development" or settings.aws_profile != PROFILE
            or settings.aws_region != REGION):
        raise ValueError("Use the approved development profile and Sydney region")
    provider = AmazonLocationRouting.from_profile(PROFILE, REGION, settings.aws_expected_account)
    evidence = {}

    def capture(parsed, **kwargs):
        metadata = parsed["ResponseMetadata"]
        evidence.update(http_status=metadata["HTTPStatusCode"], request_id=metadata["RequestId"],
                        pricing_bucket=parsed.get("PricingBucket"))

    provider.client.meta.events.register("after-call.geo-routes.CalculateRoutes", capture)
    start = perf_counter()
    # Bypass the application cache, fallback, storage and application retries.
    with limit_routes(1, 5):
        route = provider.route(*trip)
    if not route or route.source != "amazon_location":
        raise ValueError("No usable two-leg road route returned")
    return dict(evidence, mode="live", source=route.source, elapsed_ms=round((perf_counter() - start) * 1000, 2),
                distance_km=route.distance_km, duration_minutes=route.duration_minutes,
                geometry_points=len(route.geometry), calculated_at=route.calculated_at.isoformat())


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="After approval only. Sends one billable request.")
    args = parser.parse_args()
    try:
        result = run(args.live)
    except ClientError as exc:
        raise SystemExit("AWS request failed: " + exc.response["Error"]["Code"]) from None
    except (BotoCoreError, RuleViolation, ValueError, LookupError, TypeError, OSError) as exc:
        raise SystemExit(f"Routing check failed ({type(exc).__name__}). Check settings and fixtures.") from None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
