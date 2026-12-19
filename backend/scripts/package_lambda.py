"""Prepare a Linux Python 3.12 x86-64 ZIP locally, with no deployment actions."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build():
    output = ROOT / ".local"
    output.mkdir(exist_ok=True)
    archive = output / "blanket-run-lambda.zip"
    with tempfile.TemporaryDirectory(dir=output) as folder:
        directory = Path(folder)
        subprocess.run([
            "uv", "pip", "install", "--python", sys.executable, "--python-version", "3.12",
            "--python-platform", "x86_64-manylinux_2_34", "--only-binary", ":all:",
            "--require-hashes", "--no-deps", "--target", str(directory),
            "-r", str(ROOT / "requirements-lambda.txt"),
        ], check=True)
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
            for path in sorted(directory.rglob("*")):
                relative = path.relative_to(directory)
                if (not path.is_file() or relative.parts[0] in {"bin", "Scripts"}
                        or "__pycache__" in relative.parts or path.name.startswith(".")):
                    continue
                package.write(path, relative.as_posix())
            for path in sorted((ROOT / "app").rglob("*.py")):
                if path.name not in {"main.py", "sqlite_repository.py", "dev_token.py"}:
                    package.write(path, path.relative_to(ROOT.parent).as_posix())
    with ZipFile(archive) as package:
        names = set(package.namelist())
        size = sum(i.file_size for i in package.infolist())
        if (package.testzip() or "backend/app/aws_runtime.py" not in names
                or not any("pydantic_core" in n and n.endswith(".so") for n in names)
                or not any("cryptography" in n and n.endswith(".so") for n in names)
                or any(n.endswith((".pyd", ".exe", ".sqlite3", ".env")) for n in names)
                or size > 250 * 1024**2):
            raise ValueError("Invalid Linux Lambda bundle")
    return {"file": archive.name, "bytes": archive.stat().st_size, "expanded_bytes": size,
            "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}


if __name__ == "__main__":
    print(json.dumps(build()))
