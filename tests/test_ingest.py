from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.ingest import load_evidence, load_summary, load_transcript

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def test_srt_extracts_prefixed_and_unknown_speakers() -> None:
    utterances, speakers, provenance = load_transcript(SAMPLES / "fixture_ingest_transcript.srt")
    assert [item.speaker_cluster for item in utterances] == ["Speaker 1", "Alex", "SPK_UNKNOWN"]
    assert provenance["timestamps_present"] and provenance["speaker_labels_present"]
    assert len(speakers) == 3


def test_txt_supports_both_timestamp_forms_and_synthetic_offsets() -> None:
    utterances, _, provenance = load_transcript(SAMPLES / "fixture_ingest_transcript.txt")
    assert [item.start_ms for item in utterances] == [1000, 3000, 5000]
    assert utterances[2].speaker_cluster == "SPK_UNKNOWN"
    untimed, _, untimed_provenance = load_transcript(SAMPLES / "fixture_ingest_notimestamps.txt")
    assert not untimed_provenance["timestamps_present"]
    assert untimed[0].start_ms < untimed[1].start_ms
    assert untimed_provenance["warnings"]


def test_json_summary_and_evidence_load() -> None:
    utterances, _, provenance = load_transcript(SAMPLES / "fixture_ingest_transcript.json")
    assert [item.start_ms for item in utterances] == [1250, 3000]
    assert utterances[1].end_ms == 4500
    assert provenance["speaker_labels_present"]
    summary = load_summary(SAMPLES / "fixture_ingest_summary.md")
    assert summary.template_name == "Meeting Summary" and summary.sha256
    exhibits, claims = load_evidence(SAMPLES / "fixture_ingest_evidence.yaml")
    assert exhibits[0].authenticated and claims == ["The invoice was approved."]
