"""Read declared exhibit and claim registries from YAML."""

from __future__ import annotations

from pathlib import Path

import yaml

from p2c.models import Exhibit

_EXHIBIT_FIELDS = {
    "id",
    "exhibit_id",
    "description",
    "kind",
    "authenticated",
    "source",
    "content_summary",
    "keywords",
}


def load(path: str | Path) -> tuple[list[Exhibit], list[str]]:
    """Load YAML exhibits without treating descriptions as proof (Basis: verifiability-approach)."""
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise TypeError("Evidence YAML must contain a top-level mapping.")
    unknown_top_level = set(data) - {"exhibits", "claims"}
    if unknown_top_level:
        fields = ", ".join(sorted(str(field) for field in unknown_top_level))
        raise ValueError(f"Evidence YAML has unknown top-level field(s): {fields}.")
    raw_exhibits = data.get("exhibits", [])
    if not isinstance(raw_exhibits, list):
        raise TypeError("Evidence YAML 'exhibits' must be a list.")
    exhibits: list[Exhibit] = []
    exhibit_ids: set[str] = set()
    for index, item in enumerate(raw_exhibits, 1):
        if not isinstance(item, dict):
            raise TypeError(f"Exhibit {index} must be a mapping.")
        unknown_fields = set(item) - _EXHIBIT_FIELDS
        if unknown_fields:
            fields = ", ".join(sorted(str(field) for field in unknown_fields))
            raise ValueError(f"Exhibit {index} has unknown field(s): {fields}.")
        if "id" in item and "exhibit_id" in item:
            raise ValueError(
                f"Exhibit {index} must use either 'id' or 'exhibit_id', not both."
            )
        exhibit_id = item.get("id", item.get("exhibit_id"))
        description = item.get("description")
        if not isinstance(exhibit_id, str) or not isinstance(description, str):
            raise TypeError(f"Exhibit {index} requires string id and description.")
        if not exhibit_id.strip() or not description.strip():
            raise ValueError(f"Exhibit {index} id and description cannot be empty.")
        if exhibit_id in exhibit_ids:
            raise ValueError(f"Duplicate exhibit id: {exhibit_id!r}.")
        exhibit_ids.add(exhibit_id)
        kind = item.get("kind", "document")
        source_name = item.get("source")
        content_summary = item.get("content_summary")
        keywords = item.get("keywords", [])
        authenticated = item.get("authenticated", False)
        if not isinstance(kind, str):
            raise TypeError(f"Exhibit {index} 'kind' must be a string.")
        if not isinstance(authenticated, bool):
            raise TypeError(f"Exhibit {index} 'authenticated' must be a boolean.")
        if source_name is not None and not isinstance(source_name, str):
            raise TypeError(f"Exhibit {index} 'source' must be a string or null.")
        if content_summary is not None and not isinstance(content_summary, str):
            raise TypeError(
                f"Exhibit {index} 'content_summary' must be a string or null."
            )
        if not isinstance(keywords, list) or not all(
            isinstance(value, str) for value in keywords
        ):
            raise TypeError(f"Exhibit {index} 'keywords' must be a list of strings.")
        exhibits.append(
            Exhibit(
                exhibit_id=exhibit_id,
                description=description,
                kind=kind,
                authenticated=authenticated,
                source=source_name,
                content_summary=content_summary,
                keywords=list(keywords),
            )
        )
    claims = data.get("claims", [])
    if not isinstance(claims, list) or not all(
        isinstance(item, str) for item in claims
    ):
        raise ValueError("Evidence YAML 'claims' must be a list of strings.")
    return exhibits, list(claims)


load_evidence = load
