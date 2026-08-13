"""Optional local independent-ASR adapters; none require network access."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Protocol

from p2c.models import Utterance


class IndependentASR(Protocol):
    """Protocol for an independently produced timestamped transcript."""

    name: str

    def transcribe(self, audio_path: str) -> list[Utterance]:
        """Transcribe a local audio path into utterances."""


class NullASR:
    """Explicit unavailable-ASR backend; returns no independent transcript."""

    name = "none"

    def transcribe(self, audio_path: str) -> list[Utterance]:
        return []


class WhisperCLIASR:
    """Use a locally installed Whisper CLI when available (Basis: process-transparency)."""

    name = "whisper-cli"

    def __init__(self, executable: str = "whisper") -> None:
        self.executable = executable

    def transcribe(self, audio_path: str) -> list[Utterance]:
        executable = shutil.which(self.executable)
        if executable is None:
            return []
        try:
            with tempfile.TemporaryDirectory(prefix="p2c_whisper_") as directory:
                completed = subprocess.run(
                    [executable, audio_path, "--output_dir", directory, "--output_format", "srt"],
                    capture_output=True, text=True, check=False, timeout=3600,
                )
                if completed.returncode != 0:
                    return []
                outputs = list(Path(directory).glob("*.srt"))
                if not outputs:
                    return []
                from p2c.ingest.plaud_srt import parse
                utterances, _, _ = parse(outputs[0])
                for utterance in utterances:
                    utterance.independent_asr_text = utterance.plaud_text
                    utterance.plaud_text = ""
                return utterances
        except (OSError, subprocess.SubprocessError):
            return []


def get_backend(name: str) -> IndependentASR:
    """Return a named optional ASR backend or fail clearly for unsupported names."""
    selected = name.casefold().strip()
    if selected in {"", "none", "null"}:
        return NullASR()
    if selected in {"whisper", "whisper-cli", "whisper_cli"}:
        return WhisperCLIASR()
    raise ValueError(f"Unsupported ASR backend {name!r}; expected 'none' or 'whisper'.")
