"""Best-effort local audio metadata capture for the G0 integrity gate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from .models import AudioIntegrity


def hash_file(path: str | Path) -> str:
    """Return a streaming SHA-256 file hash for chain-of-custody records."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def probe(path: str | Path) -> AudioIntegrity:
    """Read audio metadata with ffprobe, falling back to hash-only (Basis: process-transparency)."""
    source = Path(path)
    result = AudioIntegrity(path=str(source))
    try:
        result.byte_size = source.stat().st_size
        result.sha256 = hash_file(source)
    except OSError as exc:
        result.notes.append(f"Audio file unavailable: {exc}")
        return result

    executable = shutil.which("ffprobe")
    if executable is None:
        result.notes.append("ffprobe unavailable; captured hash and byte size only.")
        return result
    try:
        completed = subprocess.run(
            [executable, "-v", "error", "-show_entries", "format=duration,format_name:stream=codec_name,codec_type,sample_rate,channels", "-of", "json", str(source)],
            capture_output=True, text=True, check=False, timeout=20,
        )
        if completed.returncode != 0:
            result.notes.append("ffprobe could not read media; captured hash and byte size only.")
            return result
        data = json.loads(completed.stdout)
        fmt = data.get("format", {})
        result.container = str(fmt.get("format_name") or "") or None
        try:
            result.duration_ms = round(float(fmt["duration"]) * 1000)
        except (KeyError, TypeError, ValueError):
            result.notes.append("ffprobe did not provide duration.")
        streams = data.get("streams", [])
        audio_stream = next((item for item in streams if item.get("codec_type") == "audio"), None)
        if isinstance(audio_stream, dict):
            result.codec = audio_stream.get("codec_name")
            try:
                result.sample_rate_hz = int(audio_stream["sample_rate"])
            except (KeyError, TypeError, ValueError):
                pass
            try:
                result.channels = int(audio_stream["channels"])
            except (KeyError, TypeError, ValueError):
                pass
        else:
            result.notes.append("No audio stream found in media.")
        result.probe_backend = "ffprobe"
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        result.notes.append(f"ffprobe unavailable or failed: {exc}")
    return result
