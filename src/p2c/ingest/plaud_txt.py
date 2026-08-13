"""Parser for Plaud plain-text transcript exports."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from p2c.models import Speaker, Utterance

_CLOCK = r"\d{1,2}:\d{2}:\d{2}(?:[.,]\d{1,3})?"
_BRACKETED = re.compile(rf"^\s*\[({_CLOCK})\]\s*(?:(.+?)\s*:\s*)?(.*)$")
_SPEAKER_TIME = re.compile(rf"^\s*(.+?)\s*\(({_CLOCK})\)\s*:\s*(.*)$")
_PREFIX = re.compile(r"^\s*([^:\n]{1,80}?)\s*:\s*(.*)$")


def _ms(clock: str) -> int:
    hours, minutes, seconds = clock.replace(",", ".").split(":")
    return round((int(hours) * 3600 + int(minutes) * 60 + float(seconds)) * 1000)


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
    labels_present = False
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        bracket = _BRACKETED.match(line)
        speaker_time = _SPEAKER_TIME.match(line)
        if bracket:
            stamp, label, text = bracket.groups()
            cluster, body, labelled = (label.strip(), text.strip(), True) if label else _split_label(text)
            parsed.append((_ms(stamp), cluster, body, labelled, line_number))
        elif speaker_time:
            label, stamp, text = speaker_time.groups()
            parsed.append((_ms(stamp), label.strip(), text.strip(), True, line_number))
        else:
            cluster, body, labelled = _split_label(line)
            parsed.append((None, cluster, body, labelled, line_number))
        labels_present |= parsed[-1][3]

    timestamps_present = any(item[0] is not None for item in parsed)
    warnings: list[str] = []
    if parsed and not timestamps_present:
        warnings.append("TXT export contained no timestamps; synthetic zero-duration offsets were assigned.")
    utterances: list[Utterance] = []
    speakers: dict[str, Speaker] = {}
    for index, (start, cluster, text, labelled, line_number) in enumerate(parsed):
        start_ms = start if start is not None else index
        if start is not None:
            later = next((candidate[0] for candidate in parsed[index + 1:] if candidate[0] is not None), None)
            end_ms = max(start_ms, later if later is not None else start_ms)
        else:
            end_ms = start_ms
        if not text:
            continue
        speakers.setdefault(cluster, Speaker(speaker_cluster=cluster, display_label=cluster if labelled else None))
        utterances.append(Utterance(
            utterance_id=f"txt_{len(utterances) + 1:05d}", start_ms=start_ms, end_ms=end_ms,
            speaker_cluster=cluster or "SPK_UNKNOWN", plaud_text=text, source_line_ref=f"line:{line_number}",
        ))
    return utterances, list(speakers.values()), {
        "format": "txt", "speaker_labels_present": labels_present, "timestamps_present": timestamps_present,
        "line_count": len(lines), "warnings": warnings,
    }


parse_txt = parse
