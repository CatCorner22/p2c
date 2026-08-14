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
from p2c.pipeline import (
    ManifestIntegrityError,
    ingest_case,
    load_case,
    preserve_case_artifact,
    verify_case,
)
from p2c.serialization import dump_analysis, load_analysis


def _transcript(
    path: Path,
    first: str = "Alpha",
    second: str = "Beta",
    *,
    second_text: str = "Nothing happened.",
) -> Path:
    path.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\n"
        f"{first}: What happened?\n\n"
        "2\n00:00:01,100 --> 00:00:02,000\n"
        f"{second}: {second_text}\n",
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


def test_indexed_artifact_tampering_blocks_verify_and_load(tmp_path: Path) -> None:
    source = _transcript(tmp_path / "source.srt")
    reference = _transcript(tmp_path / "reference.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    preserved = preserve_case_artifact(
        case,
        reference,
        layer="10_reference",
        kind="reference_transcript",
    )
    assert verify_case(case)["transcript"].is_file()

    preserved.write_text("tampered", encoding="utf-8")

    with pytest.raises(ManifestIntegrityError, match="failed integrity verification"):
        verify_case(case)
    with pytest.raises(ManifestIntegrityError, match="failed integrity verification"):
        load_case(case)


def test_artifact_index_rejects_path_traversal(tmp_path: Path) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    index = case / "layers" / "10_reference" / "artifacts.jsonl"
    index.write_text(
        json.dumps(
            {
                "kind": "reference_transcript",
                "path": "../../outside.srt",
                "sha256": "0" * 64,
                "byte_size": 0,
                "recorded_at_utc": "2026-08-13T00:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestIntegrityError, match="outside the case directory"):
        verify_case(case)


@pytest.mark.parametrize("layer", ["../../escaped", "../reports"])
def test_preserve_rejects_layer_traversal_before_copy(
    tmp_path: Path, layer: str
) -> None:
    source = _transcript(tmp_path / "source.srt")
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    case = ingest_case(out=tmp_path / "case", transcript=source)

    with pytest.raises(ManifestIntegrityError, match="outside the case directory"):
        preserve_case_artifact(
            case,
            artifact,
            layer=layer,
            kind="test",
        )

    assert not (tmp_path / "escaped").exists()
    assert not list((case / "reports").glob("artifact_*.txt"))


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
        "jurisdiction": "US-FED",
        "interview_type": "subject",
        "custody_context": "custodial",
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
    assert session.jurisdiction == "US-FED"
    assert session.interview_type == "subject"
    assert session.custody_context == "custodial"
    assert session.documented_context[0].source is ContextSource.DOCUMENTED_METADATA
    assert session.documented_context[0].kind == "language_access"

    manifest["conversation"]["documented_context"][0]["source"] = "observed_on_record"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="engine-generated"):
        load_case(case)


def test_reference_transcript_rejects_shifted_or_unequal_segmentation(
    tmp_path: Path,
) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    reference = tmp_path / "reference.srt"
    reference.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nAlpha: What happened? Nothing happened.\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestIntegrityError, match="one-to-one by timestamp"):
        load_case(case, reference=reference)


def test_g1_blocked_spans_do_not_feed_substantive_analysis() -> None:
    from p2c.config import load_config
    from p2c.models import GateStatus, Speaker, Utterance
    from p2c.pipeline import analyze_session

    session = Session(
        speakers=[Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[
            Utterance(
                "s1",
                0,
                1_000,
                "s",
                "I did take 340 dollars.",
                reference_text="I did not take 340 dollars.",
            )
        ],
    )

    result = analyze_session(session, load_config())

    assert result.gate("verbatim_reconciliation").status is GateStatus.BLOCKED
    assert result.gate("method_audit_report").status is GateStatus.BLOCKED
    assert all(
        result.gate(gate_id).status is GateStatus.BLOCKED
        for gate_id in (
            "interaction_structure",
            "tactic_coding",
            "claims_provenance",
            "evidence_collision",
        )
    )
    assert result.questions == []
    assert result.subject_responses == []
    assert result.interviewer_acts == []
    assert result.interaction_sequences == []
    assert result.interaction_conditions == []
    assert result.claims == []
    assert result.policy_mismatches == []
    assert result.method_audit["checklist"] == []
    assert {finding.track for finding in result.findings} == {"A"}
    assert "not_assessable" in result.session.utterances[0].meta


def test_self_reported_manifest_context_is_grounded_to_linked_utterance(
    tmp_path: Path,
) -> None:
    source = _transcript(tmp_path / "source.srt")
    case = ingest_case(out=tmp_path / "case", transcript=source)
    manifest_path = case / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    factor = {
        "kind": "reported_context",
        "source": "self_reported_on_record",
        "description": "The speaker described the event.",
        "utterance_id": "srt_00002",
    }
    manifest["conversation"] = {
        "setting": "unknown",
        "documented_context": [factor],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    session, _, _ = load_case(case)

    grounded = session.documented_context[0]
    assert grounded.start_ms == 1_100
    assert grounded.verbatim_quote == "Nothing happened."

    factor["verbatim_quote"] = "Nothing happened"
    factor["start_ms"] = 1_100
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    session, _, _ = load_case(case)
    assert session.documented_context[0].verbatim_quote == "Nothing happened"

    factor["verbatim_quote"] = "fabricated quote"
    factor.pop("start_ms")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="must be contained"):
        load_case(case)

    factor["verbatim_quote"] = "Nothing happened."
    factor["start_ms"] = 1_200
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="must match"):
        load_case(case)

    factor.pop("start_ms")
    factor.pop("utterance_id")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with pytest.raises(ManifestIntegrityError, match="requires an utterance_id"):
        load_case(case)


def test_self_reported_manifest_context_rejects_third_party_attribution(
    tmp_path: Path,
) -> None:
    source = _transcript(
        tmp_path / "source.srt",
        second_text='She wrote, "I\'m tired."',
    )
    case = ingest_case(out=tmp_path / "case", transcript=source)
    manifest_path = case / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["conversation"] = {
        "setting": "unknown",
        "documented_context": [
            {
                "kind": "fatigue",
                "source": "self_reported_on_record",
                "description": "A quoted statement attributed to someone else.",
                "utterance_id": "srt_00002",
            }
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(ManifestIntegrityError, match="third-party speech"):
        load_case(case)
