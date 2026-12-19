"""Uvicorn entry point. Import the factory directly for isolated tests."""

from .factory import create_app

app = create_app()
