from __future__ import annotations

import json
from pathlib import Path

import pytest

from p2c.models import (
    AnalysisResult,
    ContextSource,
    ConversationSetting,
    IdentityBasis,
    InteractionCondition,
    InteractionConditionCategory,
    InteractionSequence,
    InteractionSequenceKind,
    Session,
    SpeakerRole,
)
from p2c.pipeline import ManifestIntegrityError, ingest_case, load_case, verify_case
from p2c.serialization import dump_analysis, load_analysis


def _transcript(path: Path, first: str = "Alpha", second: str = "Beta") -> Path:
    path.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\n"
        f"{first}: What happened?\n\n"
        "2\n00:00:01,100 --> 00:00:02,000\n"
        f"{second}: Nothing happened.\n",
        encoding="utf-8",
    )
    return path


def test_ingest_hashes_sources_and_detects_tampering(tmp_path: Path) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    manifest = json.loads((case / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == 2
    assert set(manifest["sources"]["transcript"]) == {"path", "sha256", "byte_size"}
    assert verify_case(case)["transcript"].is_file()

    preserved = case / manifest["sources"]["transcript"]["path"]
    preserved.write_text("tampered", encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="failed integrity verification"):
        verify_case(case)


def test_manifest_drives_speaker_roles_and_rejects_weak_identity(
    tmp_path: Path,
) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    manifest_path = case / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["speakers"] = [
        {"speaker_cluster": "Alpha", "role": "interviewer"},
        {
            "speaker_cluster": "Beta",
            "role": "subject",
            "speaker_identity": "Reviewer-confirmed person",
            "identity_basis": "manual_confirmed_against_audio",
        },
    ]
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    session, _, _ = load_case(case)
    assert session.role_of("Alpha") is SpeakerRole.INTERVIEWER
    assert session.role_of("Beta") is SpeakerRole.SUBJECT

    manifest["speakers"][1]["identity_basis"] = IdentityBasis.PLAUD_AUTO_LABEL.value
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="not reportable"):
        load_case(case)


def test_analysis_json_round_trip_preserves_typed_models(tmp_path: Path) -> None:
    result = AnalysisResult(
        session=Session(conversation_setting=ConversationSetting.DEPOSITION),
        interaction_sequences=[
            InteractionSequence(kind=InteractionSequenceKind.FORMULATION)
        ],
        interaction_conditions=[
            InteractionCondition(
                category=InteractionConditionCategory.MEMORY,
                source=ContextSource.OBSERVED_ON_RECORD,
            )
        ],
    )
    path = tmp_path / "analysis.json"
    path.write_text(dump_analysis(result), encoding="utf-8")
    restored = load_analysis(path)
    assert isinstance(restored, AnalysisResult)
    assert restored.session.session_id == result.session.session_id
    assert restored.session.conversation_setting is ConversationSetting.DEPOSITION
    assert restored.interaction_sequences[0].kind is InteractionSequenceKind.FORMULATION
    assert (
        restored.interaction_conditions[0].category
        is InteractionConditionCategory.MEMORY
    )


def test_manifest_declares_setting_and_documented_context(tmp_path: Path) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    manifest_path = case / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["conversation"] = {
        "setting": "cross_examination",
        "documented_context": [
            {
                "kind": "language_access",
                "source": "documented_metadata",
                "description": "An interpreter was scheduled for the session.",
            }
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    session, _, _ = load_case(case)

    assert session.conversation_setting is ConversationSetting.CROSS_EXAMINATION
    assert session.documented_context[0].source is ContextSource.DOCUMENTED_METADATA
    assert session.documented_context[0].kind == "language_access"

    manifest["conversation"]["documented_context"][0]["source"] = "observed_on_record"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="engine-generated"):
        load_case(case)
