"""G0 intake-integrity gate for original recording provenance."""

from __future__ import annotations

from p2c.config import EngineConfig
from p2c.models import GateCheck, GateResult, GateStatus, Session


def run(session: Session, cfg: EngineConfig) -> GateResult:
    """Check hashes, readability, duration agreement, and recording gaps (Basis: process-transparency)."""
    gate = GateResult(gate_id="intake_integrity")
    audio = session.audio
    if not audio.path:
        gate.add(GateCheck(
            "transcript_only_mode", False,
            "No original audio was provided; no span can be audio-verified and every quoted line remains UNVERIFIED.",
            False,
        ))
        gate.add(GateCheck(
            "recording_gaps", not session.recording_gaps_ms,
            "No declared recording gaps." if not session.recording_gaps_ms else f"Declared recording gaps: {session.recording_gaps_ms!r}",
            False,
        ))
        return gate
    gate.add(GateCheck("original_audio_hash", bool(audio.sha256),
                       "Original audio SHA-256 captured." if audio.sha256 else "Original audio hash is missing.", True))
    unreadable = any("unavailable" in note.casefold() or "no audio stream" in note.casefold() for note in audio.notes)
    gate.add(GateCheck("audio_readable", not unreadable,
                       "Audio appears readable." if not unreadable else "Audio media is unavailable or unreadable.", True))
    tolerance = int(cfg.settings.get("duration_reconciliation_tolerance_ms", 2000))
    if audio.duration_ms is None:
        gate.add(GateCheck("duration_reconciliation", False, "Audio duration unavailable; duration reconciliation cannot be completed.", False))
    elif session.utterances:
        difference = abs(audio.duration_ms - session.transcript_duration_ms)
        gate.add(GateCheck("duration_reconciliation", difference <= tolerance,
                           f"Audio/transcript duration difference is {difference} ms (tolerance {tolerance} ms).", difference > tolerance))
    else:
        gate.add(GateCheck("duration_reconciliation", False, "No transcript utterances supplied for duration reconciliation.", False))
    gate.add(GateCheck("recording_gaps", not session.recording_gaps_ms,
                       "No declared recording gaps." if not session.recording_gaps_ms else f"Declared recording gaps: {session.recording_gaps_ms!r}", False))
    if audio.probe_backend == "none":
        gate.notes.append("Media probing was unavailable; hash-only intake metadata may be incomplete.")
    return gate
