"""Parser for Plaud MCP and transcription-API JSON segment shapes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from p2c.models import Speaker, Utterance


def _milliseconds(value: Any) -> int:
    """Normalize float-second and integer-millisecond timestamps."""
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return max(0, value)
    try:
        return max(0, round(float(value) * 1000))
    except (TypeError, ValueError):
        return 0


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
        text = str(item.get("text", item.get("content", ""))).strip()
        if not text:
            warnings.append(f"Skipped JSON segment {index} without text.")
            continue
        start_raw = item.get("start_time", item.get("start", 0))
        end_raw = item.get("end_time", item.get("end", start_raw))
        start_ms, end_ms = _milliseconds(start_raw), _milliseconds(end_raw)
        label = item.get("speaker", item.get("speaker_id", "SPK_UNKNOWN"))
        cluster = str(label).strip() or "SPK_UNKNOWN"
        speakers.setdefault(cluster, Speaker(speaker_cluster=cluster, display_label=cluster if cluster != "SPK_UNKNOWN" else None))
        utterances.append(Utterance(
            utterance_id=f"json_{len(utterances) + 1:05d}", start_ms=start_ms, end_ms=max(start_ms, end_ms),
            speaker_cluster=cluster, plaud_text=text, source_line_ref=f"segment:{index}",
        ))
    labels = any(item.speaker_cluster != "SPK_UNKNOWN" for item in utterances)
    times = any((item.start_ms or item.end_ms) for item in utterances)
    return utterances, list(speakers.values()), {
        "format": "json", "speaker_labels_present": labels, "timestamps_present": times,
        "line_count": len(raw.splitlines()), "warnings": warnings,
    }


parse_json = parse
