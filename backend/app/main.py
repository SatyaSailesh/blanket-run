"""Uvicorn entry point. Import the factory directly for isolated tests."""

import os

from .factory import create_app

if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
    raise RuntimeError("Use the dedicated Lambda handler")

app = create_app()
