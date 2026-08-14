"""Parser for standard SRT transcript exports."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from p2c.models import Speaker, Utterance

_TIME_RE = re.compile(r"^(\d{2,}):(\d{2}):(\d{2})[,.](\d{3})$")
_SPEAKER_RE = re.compile(r"^\s*([^:\n]{1,80}?)\s*:\s*(.*)$", re.DOTALL)


def _timestamp_ms(value: str) -> int:
    match = _TIME_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid SRT timestamp: {value!r}")
    hours, minutes, seconds, millis = (int(part) for part in match.groups())
    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"Invalid SRT timestamp: {value!r}")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def _speaker_text(text: str) -> tuple[str, str, bool]:
    match = _SPEAKER_RE.match(text.strip())
    if not match:
        return "SPK_UNKNOWN", text.strip(), False
    label, body = match.group(1).strip(), match.group(2).strip()
    if not label or label.casefold() in {"http", "https"}:
        return "SPK_UNKNOWN", text.strip(), False
    return label, body, True


def parse(path: str | Path) -> tuple[list[Utterance], list[Speaker], dict[str, Any]]:
    """Parse SRT blocks and retain speaker prefixes (Basis: process-transparency)."""
    source = Path(path)
    raw = source.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", raw.strip()) if raw.strip() else []
    utterances: list[Utterance] = []
    speakers: dict[str, Speaker] = {}
    warnings: list[str] = []
    labels_present = False
    for ordinal, block in enumerate(blocks, 1):
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            warnings.append(f"Skipped malformed SRT block {ordinal}.")
            continue
        time_index = 1 if lines[0].strip().isdigit() else 0
        if time_index >= len(lines) or "-->" not in lines[time_index]:
            warnings.append(f"Skipped SRT block {ordinal} without timing.")
            continue
        try:
            start_raw, end_raw = (part.strip() for part in lines[time_index].split("-->", 1))
            start_ms, end_ms = _timestamp_ms(start_raw), _timestamp_ms(end_raw)
        except ValueError:
            warnings.append(f"Skipped SRT block {ordinal} with invalid timing.")
            continue
        if end_ms < start_ms:
            warnings.append(f"Skipped SRT block {ordinal} with reversed timing.")
            continue
        text = "\n".join(lines[time_index + 1:]).strip()
        cluster, body, has_label = _speaker_text(text)
        labels_present |= has_label
        speakers.setdefault(cluster, Speaker(speaker_cluster=cluster, display_label=cluster if has_label else None))
        utterances.append(Utterance(
            utterance_id=f"srt_{len(utterances) + 1:05d}", start_ms=start_ms, end_ms=end_ms,
            speaker_cluster=cluster, plaud_text=body, source_line_ref=f"block:{ordinal}",
        ))
    provenance: dict[str, Any] = {
        "format": "srt", "speaker_labels_present": labels_present, "timestamps_present": bool(utterances),
        "line_count": len(raw.splitlines()), "warnings": warnings,
    }
    return utterances, list(speakers.values()), provenance


parse_srt = parse
