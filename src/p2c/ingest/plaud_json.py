"""Parser for Plaud MCP and transcription-API JSON segment shapes."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from p2c.models import Speaker, Utterance


def _milliseconds(value: Any) -> int:
    """Normalize float-second and integer-millisecond timestamps."""
    if isinstance(value, bool) or value is None:
        raise ValueError("timestamp must be a finite non-negative number")
    if isinstance(value, int):
        if value < 0:
            raise ValueError("timestamp must be non-negative")
        return value
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("timestamp must be numeric") from exc
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("timestamp must be finite and non-negative")
    return round(seconds * 1000)


def _segments(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        return []
    raw = data.get("source_list", data.get("segments", []))
    if isinstance(raw, dict):
        raw = raw.get("segments", [])
    if not isinstance(raw, list):
        return []
    output: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        nested = item.get("segments")
        if isinstance(nested, list):
            output.extend(part for part in nested if isinstance(part, dict))
        else:
            output.append(item)
    return output


def parse(path: str | Path) -> tuple[list[Utterance], list[Speaker], dict[str, Any]]:
    """Parse ``source_list``/``segments`` records (Basis: process-transparency)."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    utterances: list[Utterance] = []
    speakers: dict[str, Speaker] = {}
    warnings: list[str] = []
    for index, item in enumerate(_segments(data), 1):
        text_value = item.get("text", item.get("content", ""))
        if not isinstance(text_value, str) or not text_value.strip():
            warnings.append(
                f"Skipped JSON segment {index} without non-empty text."
            )
            continue
        text = text_value.strip()
        start_raw = item.get("start_time", item.get("start", 0))
        end_raw = item.get("end_time", item.get("end", start_raw))
        try:
            start_ms, end_ms = _milliseconds(start_raw), _milliseconds(end_raw)
        except ValueError:
            warnings.append(f"Skipped JSON segment {index} with invalid timing.")
            continue
        if end_ms < start_ms:
            warnings.append(f"Skipped JSON segment {index} with reversed timing.")
            continue
        label = item.get("speaker", item.get("speaker_id", "SPK_UNKNOWN"))
        cluster = (
            str(label).strip()
            if label is not None and not isinstance(label, bool)
            else ""
        ) or "SPK_UNKNOWN"
        speakers.setdefault(cluster, Speaker(speaker_cluster=cluster, display_label=cluster if cluster != "SPK_UNKNOWN" else None))
        utterances.append(Utterance(
            utterance_id=f"json_{len(utterances) + 1:05d}", start_ms=start_ms, end_ms=end_ms,
            speaker_cluster=cluster, plaud_text=text, source_line_ref=f"segment:{index}",
        ))
    labels = any(item.speaker_cluster != "SPK_UNKNOWN" for item in utterances)
    times = any((item.start_ms or item.end_ms) for item in utterances)
    return utterances, list(speakers.values()), {
        "format": "json", "speaker_labels_present": labels, "timestamps_present": times,
        "line_count": len(raw.splitlines()), "warnings": warnings,
    }


parse_json = parse
