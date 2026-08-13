"""Ingest Plaud transcript and comparison artifacts without modifying source text."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from p2c.models import Speaker, SummaryArtifact, Utterance

from .evidence import load as load_evidence
from .plaud_json import parse as _parse_json
from .plaud_srt import parse as _parse_srt
from .plaud_summary import load as load_summary
from .plaud_txt import parse as _parse_txt


def load_transcript(path: str | Path, fmt: str | None = None) -> tuple[list[Utterance], list[Speaker], dict[str, Any]]:
    """Auto-detect and parse SRT, TXT, or JSON exports (Basis: process-transparency)."""
    source = Path(path)
    selected = (fmt or source.suffix.lstrip(".")).casefold()
    parsers = {"srt": _parse_srt, "txt": _parse_txt, "text": _parse_txt, "json": _parse_json}
    if selected not in parsers:
        raise ValueError(f"Unsupported transcript format {selected!r}; expected srt, txt, or json.")
    return parsers[selected](source)


__all__ = ["load_transcript", "load_summary", "load_evidence", "SummaryArtifact"]
