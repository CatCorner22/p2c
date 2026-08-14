"""Parser for Plaud plain-text transcript exports."""

from __future__ import annotations

import re
from itertools import pairwise
from pathlib import Path
from typing import Any

from p2c.models import Speaker, Utterance

_CLOCK = r"\d{1,2}:\d{2}:\d{2}(?:[.,]\d{1,3})?"
_BRACKETED = re.compile(rf"^\s*\[({_CLOCK})\]\s*(?:(.+?)\s*:\s*)?(.*)$")
_SPEAKER_TIME = re.compile(rf"^\s*(.+?)\s*\(({_CLOCK})\)\s*:\s*(.*)$")
_PREFIX = re.compile(r"^\s*([^:\n]{1,80}?)\s*:\s*(.*)$")


def _ms(clock: str) -> int:
    hours, minutes, seconds = clock.replace(",", ".").split(":")
    minute_value = int(minutes)
    second_value = float(seconds)
    if minute_value >= 60 or second_value >= 60:
        raise ValueError(f"Invalid TXT timestamp: {clock!r}")
    return round(
        (int(hours) * 3600 + minute_value * 60 + second_value) * 1000
    )


def _split_label(text: str) -> tuple[str, str, bool]:
    found = _PREFIX.match(text)
    if found:
        return found.group(1).strip(), found.group(2).strip(), True
    return "SPK_UNKNOWN", text.strip(), False


def parse(path: str | Path) -> tuple[list[Utterance], list[Speaker], dict[str, Any]]:
    """Parse timestamped or paragraph-only Plaud TXT exports (Basis: process-transparency)."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    lines = raw.splitlines()
    parsed: list[tuple[int | None, str, str, bool, int]] = []
    warnings: list[str] = []
    labels_present = False
    last_explicit_start: int | None = None
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        bracket = _BRACKETED.match(line)
        speaker_time = _SPEAKER_TIME.match(line)
        if bracket:
            stamp, label, text = bracket.groups()
            cluster, body, labelled = (label.strip(), text.strip(), True) if label else _split_label(text)
            try:
                explicit_start = _ms(stamp)
            except ValueError:
                warnings.append(f"Skipped TXT line {line_number} with invalid timing.")
                continue
            if (
                last_explicit_start is not None
                and explicit_start < last_explicit_start
            ):
                warnings.append(
                    f"Skipped TXT line {line_number} with non-monotonic timing."
                )
                continue
            last_explicit_start = explicit_start
            parsed.append((explicit_start, cluster, body, labelled, line_number))
        elif speaker_time:
            label, stamp, text = speaker_time.groups()
            try:
                explicit_start = _ms(stamp)
            except ValueError:
                warnings.append(f"Skipped TXT line {line_number} with invalid timing.")
                continue
            if (
                last_explicit_start is not None
                and explicit_start < last_explicit_start
            ):
                warnings.append(
                    f"Skipped TXT line {line_number} with non-monotonic timing."
                )
                continue
            last_explicit_start = explicit_start
            parsed.append(
                (explicit_start, label.strip(), text.strip(), True, line_number)
            )
        else:
            cluster, body, labelled = _split_label(line)
            parsed.append((None, cluster, body, labelled, line_number))
        labels_present |= parsed[-1][3]

    timestamps_present = any(item[0] is not None for item in parsed)
    if parsed and not timestamps_present:
        warnings.append("TXT export contained no timestamps; synthetic zero-duration offsets were assigned.")
    elif any(item[0] is None for item in parsed):
        warnings.append(
            "TXT export mixed timestamped and untimestamped lines; monotonic "
            "synthetic offsets were assigned to untimestamped lines."
        )

    resolved_starts: list[int] = [0] * len(parsed)
    explicit_indices = [
        index for index, item in enumerate(parsed) if item[0] is not None
    ]
    if not explicit_indices:
        resolved_starts = list(range(len(parsed)))
    else:
        for index in explicit_indices:
            explicit = parsed[index][0]
            assert explicit is not None
            resolved_starts[index] = explicit
        anchors = [-1, *explicit_indices, len(parsed)]
        for left_index, right_index in pairwise(anchors):
            first = left_index + 1
            count = right_index - first
            if count <= 0:
                continue
            left_time = (
                resolved_starts[left_index] if left_index >= 0 else None
            )
            right_time = (
                resolved_starts[right_index]
                if right_index < len(parsed)
                else None
            )
            for offset in range(1, count + 1):
                target = first + offset - 1
                if left_time is not None and right_time is not None:
                    delta = right_time - left_time
                    resolved_starts[target] = (
                        left_time + (delta * offset) // (count + 1)
                    )
                elif left_time is not None:
                    resolved_starts[target] = left_time + offset
                elif right_time is not None:
                    resolved_starts[target] = max(
                        0, right_time - (count - offset + 1)
                    )

    utterances: list[Utterance] = []
    speakers: dict[str, Speaker] = {}
    for index, (_, cluster, text, labelled, line_number) in enumerate(parsed):
        start_ms = resolved_starts[index]
        end_ms = start_ms
        if timestamps_present and index + 1 < len(parsed):
            end_ms = max(start_ms, resolved_starts[index + 1])
        if not text:
            continue
        cluster = cluster or "SPK_UNKNOWN"
        speakers.setdefault(cluster, Speaker(speaker_cluster=cluster, display_label=cluster if labelled else None))
        utterances.append(Utterance(
            utterance_id=f"txt_{len(utterances) + 1:05d}", start_ms=start_ms, end_ms=end_ms,
            speaker_cluster=cluster, plaud_text=text, source_line_ref=f"line:{line_number}",
        ))
    return utterances, list(speakers.values()), {
        "format": "txt", "speaker_labels_present": labels_present, "timestamps_present": timestamps_present,
        "line_count": len(lines), "warnings": warnings,
    }


parse_txt = parse
