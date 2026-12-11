"""Compatibility entry point; all supported launches use the PostgreSQL app."""
from backend.main_pg import app

__all__ = ["app"]
