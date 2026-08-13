"""Safe, versioned JSON persistence for analysis results."""

from __future__ import annotations

import enum
import json
import math
import types
from collections.abc import Sequence
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

from p2c.guardrails import validate_payload
from p2c.models import AnalysisResult

ANALYSIS_SCHEMA_VERSION = 1


class AnalysisFormatError(ValueError):
    """Raised when persisted analysis JSON does not match the declared schema."""


def _validate_finite_values(value: Any, path: str = "$") -> None:
    """Reject non-finite numbers anywhere, including fields typed as ``Any``."""
    if isinstance(value, float) and not math.isfinite(value):
        raise AnalysisFormatError(f"Non-finite number at {path}")
    if is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            _validate_finite_values(getattr(value, field.name), f"{path}.{field.name}")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _validate_finite_values(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple, set, frozenset)):
        for index, item in enumerate(value):
            _validate_finite_values(item, f"{path}[{index}]")


def _validate_span(value: Any, path: str) -> None:
    start_ms = value.start_ms
    end_ms = value.end_ms
    for name, timestamp in (("start_ms", start_ms), ("end_ms", end_ms)):
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise AnalysisFormatError(f"Expected a millisecond integer at {path}.{name}")
        if timestamp < 0:
            raise AnalysisFormatError(f"Negative timestamp at {path}.{name}")
    if end_ms < start_ms:
        raise AnalysisFormatError(f"Reversed timeline at {path}")


def _validate_unique_ids(items: Sequence[Any], attribute: str, path: str) -> None:
    seen: set[str] = set()
    for index, item in enumerate(items):
        identifier = getattr(item, attribute)
        item_path = f"{path}[{index}].{attribute}"
        if not isinstance(identifier, str) or not identifier.strip():
            raise AnalysisFormatError(f"Expected a non-empty identifier at {item_path}")
        if identifier in seen:
            raise AnalysisFormatError(f"Duplicate identifier at {item_path}: {identifier!r}")
        seen.add(identifier)


def _validate_analysis(result: AnalysisResult) -> None:
    """Validate identity and timeline invariants not expressible in type hints."""
    session = result.session
    _validate_unique_ids(session.utterances, "utterance_id", "$.analysis.session.utterances")
    _validate_unique_ids(session.speakers, "speaker_cluster", "$.analysis.session.speakers")
    for index, utterance in enumerate(session.utterances):
        _validate_span(utterance, f"$.analysis.session.utterances[{index}]")
    for index, gap in enumerate(session.recording_gaps_ms):
        start_ms, end_ms = gap
        if (
            isinstance(start_ms, bool)
            or isinstance(end_ms, bool)
            or not isinstance(start_ms, int)
            or not isinstance(end_ms, int)
            or start_ms < 0
            or end_ms < start_ms
        ):
            raise AnalysisFormatError(
                f"Invalid recording gap at $.analysis.session.recording_gaps_ms[{index}]"
            )

    annotation_groups: list[Sequence[Any]] = [
        result.questions,
        result.interviewer_acts,
        result.subject_responses,
        result.coercion_observations,
        result.process_events,
        result.discrepancies,
    ]
    annotations: list[Any] = [
        item for group in annotation_groups for item in group
    ]
    _validate_unique_ids(annotations, "annotation_id", "$.analysis.annotations")
    for index, annotation in enumerate(annotations):
        _validate_span(annotation, f"$.analysis.annotations[{index}]")

    identified_groups: list[tuple[Sequence[Any], str, str]] = [
        (result.interaction_sequences, "sequence_id", "interaction_sequences"),
        (result.interaction_conditions, "condition_id", "interaction_conditions"),
        (result.claims, "claim_id", "claims"),
        (result.exhibits, "exhibit_id", "exhibits"),
        (result.facts, "fact_id", "facts"),
        (result.findings, "finding_id", "findings"),
        (result.gates, "gate_id", "gates"),
        (result.metrics, "name", "metrics"),
    ]
    for items, attribute, name in identified_groups:
        _validate_unique_ids(items, attribute, f"$.analysis.{name}")

    for name, items in (
        ("interaction_sequences", result.interaction_sequences),
        ("interaction_conditions", result.interaction_conditions),
        ("escalation.phases", result.escalation.phases),
    ):
        for index, item in enumerate(items):
            _validate_span(item, f"$.analysis.{name}[{index}]")

    for index, claim in enumerate(result.claims):
        if isinstance(claim.start_ms, bool) or not isinstance(claim.start_ms, int) or claim.start_ms < 0:
            raise AnalysisFormatError(
                f"Invalid timestamp at $.analysis.claims[{index}].start_ms"
            )
    for index, finding in enumerate(result.findings):
        if finding.timestamp_ms is not None and (
            isinstance(finding.timestamp_ms, bool)
            or not isinstance(finding.timestamp_ms, int)
            or finding.timestamp_ms < 0
        ):
            raise AnalysisFormatError(
                f"Invalid timestamp at $.analysis.findings[{index}].timestamp_ms"
            )


def _exact_union_match(value: Any, annotation: Any) -> bool:
    if annotation is bool:
        return type(value) is bool
    if annotation is int:
        return type(value) is int
    if annotation is float:
        return type(value) is float
    if annotation is str:
        return type(value) is str
    return False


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
        candidates = [candidate for candidate in arguments if candidate is not type(None)]
        candidates.sort(
            key=lambda candidate: not _exact_union_match(value, candidate)
        )
        for candidate in candidates:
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
        converted = float(value)
        if not math.isfinite(converted):
            raise AnalysisFormatError(f"Expected a finite number at {path}")
        return converted
    if annotation is str:
        if not isinstance(value, str):
            raise AnalysisFormatError(f"Expected text at {path}")
        return value
    return value


def dump_analysis(result: AnalysisResult) -> str:
    """Serialize an analysis result without executable object payloads."""
    _validate_finite_values(result, "$.analysis")
    _validate_analysis(result)
    validate_payload(result)
    envelope = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "analysis": asdict(result),
    }
    validate_payload(envelope)
    try:
        return json.dumps(
            envelope,
            indent=2,
            allow_nan=False,
            default=lambda value: (
                value.value if isinstance(value, enum.Enum) else str(value)
            ),
        )
    except (TypeError, ValueError) as exc:
        raise AnalysisFormatError(f"Analysis is not strict JSON: {exc}") from exc


def load_analysis(path: str | Path) -> AnalysisResult:
    """Load and strictly validate a versioned analysis JSON document."""
    source = Path(path)
    try:
        envelope = json.loads(
            source.read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(
                AnalysisFormatError(f"Non-finite JSON number {value!r}")
            ),
        )
    except AnalysisFormatError:
        raise
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisFormatError(
            f"Unable to read analysis JSON {source}: {exc}"
        ) from exc
    if not isinstance(envelope, dict):
        raise AnalysisFormatError("Analysis document must be a JSON object")
    _validate_finite_values(envelope)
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
    _validate_analysis(result)
    validate_payload(result)
    return result
