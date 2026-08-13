"""Read declared exhibit and claim registries from YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from p2c.models import Exhibit


def load(path: str | Path) -> tuple[list[Exhibit], list[str]]:
    """Load YAML exhibits without treating descriptions as proof (Basis: verifiability-approach)."""
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError("Evidence YAML must contain a top-level mapping.")
    raw_exhibits = data.get("exhibits", [])
    if not isinstance(raw_exhibits, list):
        raise ValueError("Evidence YAML 'exhibits' must be a list.")
    exhibits: list[Exhibit] = []
    for index, item in enumerate(raw_exhibits, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Exhibit {index} must be a mapping.")
        exhibit_id = item.get("id", item.get("exhibit_id"))
        description = item.get("description")
        if not isinstance(exhibit_id, str) or not isinstance(description, str):
            raise ValueError(f"Exhibit {index} requires string id and description.")
        keywords = item.get("keywords", [])
        exhibits.append(Exhibit(
            exhibit_id=exhibit_id, description=description, kind=str(item.get("kind", "document")),
            authenticated=bool(item.get("authenticated", False)), source=item.get("source"),
            content_summary=item.get("content_summary"),
            keywords=[str(value) for value in keywords] if isinstance(keywords, list) else [],
        ))
    claims = data.get("claims", [])
    if not isinstance(claims, list) or not all(isinstance(item, str) for item in claims):
        raise ValueError("Evidence YAML 'claims' must be a list of strings.")
    return exhibits, list(claims)


load_evidence = load
