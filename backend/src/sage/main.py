"""ASGI entrypoint for Sage."""

from sage.bootstrap.app import app, create_app

__all__ = ["app", "create_app"]
