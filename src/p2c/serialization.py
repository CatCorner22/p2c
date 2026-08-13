"""Safe, versioned JSON persistence for analysis results."""

from __future__ import annotations

import enum
import json
import types
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

from p2c.guardrails import validate_payload
from p2c.models import AnalysisResult

ANALYSIS_SCHEMA_VERSION = 1


class AnalysisFormatError(ValueError):
    """Raised when persisted analysis JSON does not match the declared schema."""


def _decode(value: Any, annotation: Any, path: str) -> Any:
    if annotation in {Any, object}:
        return value
    if annotation is type(None):
        if value is not None:
            raise AnalysisFormatError(f"Expected null at {path}")
        return None

    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in {Union, types.UnionType}:
        if value is None and type(None) in arguments:
            return None
        failures: list[str] = []
        for candidate in arguments:
            if candidate is type(None):
                continue
            try:
                return _decode(value, candidate, path)
            except (AnalysisFormatError, TypeError, ValueError) as exc:
                failures.append(str(exc))
        raise AnalysisFormatError(
            f"Value at {path} did not match any allowed type: {failures}"
        )
    if origin is list:
        if not isinstance(value, list):
            raise AnalysisFormatError(f"Expected an array at {path}")
        item_type = arguments[0] if arguments else Any
        return [
            _decode(item, item_type, f"{path}[{index}]")
            for index, item in enumerate(value)
        ]
    if origin is dict:
        if not isinstance(value, dict):
            raise AnalysisFormatError(f"Expected an object at {path}")
        key_type, value_type = arguments if len(arguments) == 2 else (Any, Any)
        return {
            _decode(key, key_type, f"{path}.<key>"): _decode(
                item, value_type, f"{path}.{key}"
            )
            for key, item in value.items()
        }
    if origin is tuple:
        if not isinstance(value, list):
            raise AnalysisFormatError(f"Expected an array at {path}")
        if len(arguments) == 2 and arguments[1] is Ellipsis:
            return tuple(
                _decode(item, arguments[0], f"{path}[{index}]")
                for index, item in enumerate(value)
            )
        if len(value) != len(arguments):
            raise AnalysisFormatError(
                f"Expected {len(arguments)} tuple items at {path}"
            )
        return tuple(
            _decode(item, item_type, f"{path}[{index}]")
            for index, (item, item_type) in enumerate(zip(value, arguments))
        )

    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        try:
            return annotation(value)
        except ValueError as exc:
            raise AnalysisFormatError(
                f"Invalid {annotation.__name__} value at {path}: {value!r}"
            ) from exc
    if isinstance(annotation, type) and is_dataclass(annotation):
        if not isinstance(value, dict):
            raise AnalysisFormatError(
                f"Expected an object for {annotation.__name__} at {path}"
            )
        declared = {field.name for field in fields(annotation)}
        unknown = sorted(set(value) - declared)
        if unknown:
            raise AnalysisFormatError(
                f"Unknown field(s) at {path}: {', '.join(unknown)}"
            )
        hints = get_type_hints(annotation)
        decoded = {
            field.name: _decode(
                value[field.name], hints.get(field.name, Any), f"{path}.{field.name}"
            )
            for field in fields(annotation)
            if field.name in value
        }
        try:
            return annotation(**decoded)
        except TypeError as exc:
            raise AnalysisFormatError(
                f"Invalid {annotation.__name__} object at {path}: {exc}"
            ) from exc

    if annotation is bool:
        if not isinstance(value, bool):
            raise AnalysisFormatError(f"Expected a boolean at {path}")
        return value
    if annotation is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise AnalysisFormatError(f"Expected an integer at {path}")
        return value
    if annotation is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AnalysisFormatError(f"Expected a number at {path}")
        return float(value)
    if annotation is str:
        if not isinstance(value, str):
            raise AnalysisFormatError(f"Expected text at {path}")
        return value
    return value


def dump_analysis(result: AnalysisResult) -> str:
    """Serialize an analysis result without executable object payloads."""
    validate_payload(result)
    envelope = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "analysis": asdict(result),
    }
    validate_payload(envelope)
    return json.dumps(
        envelope,
        indent=2,
        default=lambda value: (
            value.value if isinstance(value, enum.Enum) else str(value)
        ),
    )


def load_analysis(path: str | Path) -> AnalysisResult:
    """Load and strictly validate a versioned analysis JSON document."""
    source = Path(path)
    try:
        envelope = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisFormatError(
            f"Unable to read analysis JSON {source}: {exc}"
        ) from exc
    if not isinstance(envelope, dict):
        raise AnalysisFormatError("Analysis document must be a JSON object")
    if envelope.get("schema_version") != ANALYSIS_SCHEMA_VERSION:
        raise AnalysisFormatError(
            f"Unsupported analysis schema version {envelope.get('schema_version')!r}; "
            f"expected {ANALYSIS_SCHEMA_VERSION}"
        )
    if set(envelope) != {"schema_version", "analysis"}:
        raise AnalysisFormatError(
            "Analysis envelope contains unknown or missing fields"
        )
    result = _decode(envelope["analysis"], AnalysisResult, "$.analysis")
    validate_payload(result)
    return result
