"""P2C Review Engine public entry points."""

from __future__ import annotations

from typing import Any

__version__ = "0.1.0"
__all__ = ["__version__", "load_config", "analyze_session"]


def __getattr__(name: str) -> Any:
    """Load public entry points only when requested to avoid sibling import cycles."""
    if name == "load_config":
        from .config import load_config
        return load_config
    if name == "analyze_session":
        from .pipeline import analyze_session
        return analyze_session
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
