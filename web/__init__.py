"""AegisStack web dashboard package."""

from web.app import create_app, is_available, serve

__all__ = ["create_app", "serve", "is_available"]
