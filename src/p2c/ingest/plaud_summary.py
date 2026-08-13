"""Read Plaud-generated summary artifacts as comparison-only material."""

from __future__ import annotations

from pathlib import Path
import re

from p2c.audio import hash_file
from p2c.models import SummaryArtifact


def load(path: str | Path) -> SummaryArtifact:
    """Load and hash a Markdown summary (Basis: process-transparency)."""
    source = Path(path)
    text = source.read_text(encoding="utf-8-sig")
    heading = re.search(r"(?m)^\s*#{1,6}\s+(.+?)\s*$", text)
    return SummaryArtifact(path=str(source), sha256=hash_file(source), text=text,
                           template_name=heading.group(1).strip() if heading else None)


load_summary = load
