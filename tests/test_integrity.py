from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.config import load_config
from p2c.integrity import run
from p2c.models import AudioIntegrity, GateStatus, Session, Utterance


def test_integrity_transcript_only_is_a_nonblocking_warning() -> None:
    session = Session(utterances=[Utterance("u1", 0, 1000, "S1", "text")])
    gate = run(session, load_config())
    assert gate.status is GateStatus.PASS_WITH_WARNINGS
    check = next(item for item in gate.checks if item.check_id == "transcript_only_mode")
    assert not check.passed and not check.blocking
    assert "no span can be audio-verified" in check.detail


def test_integrity_passes_reconciled_hashed_audio() -> None:
    session = Session(audio=AudioIntegrity(path="original.wav", sha256="a" * 64, duration_ms=1000, probe_backend="ffprobe"),
                      utterances=[Utterance("u1", 0, 1000, "S1", "text")])
    gate = run(session, load_config())
    assert gate.status is GateStatus.PASS


def test_integrity_blocks_when_supplied_audio_lacks_hash() -> None:
    session = Session(audio=AudioIntegrity(path="original.wav", duration_ms=1000, probe_backend="ffprobe"),
                      utterances=[Utterance("u1", 0, 1000, "S1", "text")])
    assert run(session, load_config()).status is GateStatus.BLOCKED
