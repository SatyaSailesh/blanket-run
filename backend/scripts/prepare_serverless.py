"""Produce an immutable artifact key and CloudFormation parameters offline."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from backend.scripts.serverless_template import template


def prepare(archive, bucket, pool, client, production_origin="", version=None):
    with ZipFile(archive) as package:
        entries = package.namelist()
        if (package.testzip() is not None or "backend/app/aws_runtime.py" not in entries
                or not any(name.startswith("mangum/") for name in entries)
                or not any(name.startswith("pydantic_core/") and name.endswith(".so") for name in entries)
                or any(part.startswith(".env") or part == ".local" or ".sqlite3" in part
                       for name in entries for part in name.split("/"))):
            raise ValueError("Expected a clean Linux Lambda package from package_lambda")
    if archive.stat().st_size > 50 * 1024**2:
        raise ValueError("Artifact exceeds the reviewed upload size")
    digest = hashlib.sha256(archive.read_bytes()).digest()
    values = {
        "ArtifactBucket": bucket, "ArtifactKey": f"blanket-run/releases/{digest.hex()}.zip",
        "ArtifactSHA256": base64.b64encode(digest).decode("ascii"),
        "CognitoUserPoolId": pool, "CognitoClientId": client, "ProductionFrontendOrigin": production_origin,
        "ExpiryState": "DISABLED",
    }
    specs = template()["Parameters"]
    for name, value in values.items():
        if "AllowedPattern" in specs[name] and not re.fullmatch(specs[name]["AllowedPattern"], value):
            raise ValueError(f"Invalid {name}")
    if version is not None:
        if not version.strip() or version == "null":
            raise ValueError("Use an immutable S3 object version")
        values["ArtifactVersion"] = version
    return {"sha256": digest.hex(), "key": values["ArtifactKey"],
            "parameters": [{"ParameterKey": k, "ParameterValue": v} for k, v in values.items()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--client", required=True)
    parser.add_argument("--production-origin", default="", help="Leave empty for the localhost-only release")
    parser.add_argument("--version", help="S3 object version, required for a deployment parameter file")
    args = parser.parse_args()
    try:
        output = prepare(**vars(args))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(output if args.version is None else output["parameters"], indent=2))


if __name__ == "__main__":
    main()
