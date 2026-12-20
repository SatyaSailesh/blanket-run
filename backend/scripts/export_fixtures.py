"""Export the public synthetic seed records, never a developer's database or profiles."""

import argparse
import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.dashboard import build_dashboard
from backend.app.repositories import Snapshot
from backend.app.route_retention import export_data
from backend.scripts.generate_dataset import generate

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"

# Explicitly select the response models and match the repository's ID ordering.
LISTS = {
    "centres": "centre_id",
    "shelters": "shelter_id",
    "volunteers": "volunteer_id",
    "donations": "donation_id",
    "requests": "request_id",
    "deliveries": "delivery_id",
}


def fixtures() -> dict[str, list | dict]:
    seed = generate()
    snapshot = Snapshot(**{
        name: sorted(getattr(seed, name), key=lambda item: getattr(item, key))
        for name, key in LISTS.items()
    })
    payloads = {
        f"{name}.json": records
        for name, records in export_data(snapshot, include=set(LISTS)).items()
    }
    payloads["dashboard.json"] = build_dashboard(snapshot).model_dump(mode="json")

    # These are offline seed records, not additional API operations.
    payloads["reference/needs.json"] = [
        row.model_dump(mode="json", include={
            "need_id", "shelter_id", "observed_at", "population",
            "existing_blankets", "required_blankets",
        })
        for row in seed.needs
    ]
    payloads["reference/emergencies.json"] = [
        row.model_dump(mode="json", include={
            "scenario_id", "delivery_id", "stage", "report", "backup_volunteer_id",
        })
        for row in seed.emergencies
    ]

    api = yaml.safe_load((ROOT / "docs/openapi.yaml").read_text(encoding="utf-8"))
    for name in (*LISTS, "dashboard"):
        response = api["paths"][f"/{name}"]["get"]["responses"]["200"]
        schema = response["content"]["application/json"]["schema"]
        Draft202012Validator(
            dict(schema, components=api["components"]), format_checker=FormatChecker(),
        ).validate(payloads[f"{name}.json"])
    return payloads


def export(directory: Path, *, check: bool) -> None:
    for filename, payload in fixtures().items():
        path = directory / filename
        expected = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                raise ValueError(f"Missing or stale fixture: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8", newline="\n")
        print(f"{filename}: {len(payload) if isinstance(payload, list) else 1}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify committed fixtures without writing")
    export(DATASETS, check=parser.parse_args().check)
