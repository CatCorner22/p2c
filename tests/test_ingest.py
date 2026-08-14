import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.ingest import load_evidence, load_summary, load_transcript

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def test_srt_extracts_prefixed_and_unknown_speakers() -> None:
    utterances, speakers, provenance = load_transcript(SAMPLES / "fixture_ingest_transcript.srt")
    assert [item.speaker_cluster for item in utterances] == ["Speaker 1", "Alex", "SPK_UNKNOWN"]
    assert provenance["timestamps_present"] and provenance["speaker_labels_present"]
    assert len(speakers) == 3


def test_txt_supports_both_timestamp_forms_and_synthetic_offsets() -> None:
    utterances, _, _provenance = load_transcript(SAMPLES / "fixture_ingest_transcript.txt")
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


def test_json_skips_invalid_text_and_timing_and_normalizes_null_speaker(
    tmp_path: Path,
) -> None:
    source = tmp_path / "segments.json"
    source.write_text(
        json.dumps(
            {
                "segments": [
                    {"text": None, "start": 0, "end": 1},
                    {"text": 42, "start": 0, "end": 1},
                    {"text": "infinite", "start": "Infinity", "end": 2},
                    {"text": "reversed", "start": 3.0, "end": 2.0},
                    {
                        "text": "valid",
                        "speaker": None,
                        "start": 1.0,
                        "end": 2.0,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    utterances, speakers, provenance = load_transcript(source)

    assert [(item.plaud_text, item.speaker_cluster) for item in utterances] == [
        ("valid", "SPK_UNKNOWN")
    ]
    assert [speaker.speaker_cluster for speaker in speakers] == ["SPK_UNKNOWN"]
    assert len(provenance["warnings"]) == 4


def test_mixed_txt_timestamps_remain_in_source_order(tmp_path: Path) -> None:
    source = tmp_path / "mixed.txt"
    source.write_text(
        "[00:00:10] Interviewer: timed first\n"
        "Subject: untimed middle\n"
        "[00:00:20] Interviewer: timed last\n",
        encoding="utf-8",
    )

    utterances, _, provenance = load_transcript(source)

    assert [item.plaud_text for item in utterances] == [
        "timed first",
        "untimed middle",
        "timed last",
    ]
    assert [item.start_ms for item in utterances] == [10_000, 15_000, 20_000]
    assert [item.start_ms for item in utterances] == sorted(
        item.start_ms for item in utterances
    )
    assert provenance["warnings"]


def test_srt_skips_out_of_range_and_reversed_timestamps(tmp_path: Path) -> None:
    source = tmp_path / "invalid-timing.srt"
    source.write_text(
        "1\n00:99:00,000 --> 01:00:00,000\nSpeaker: invalid minute\n\n"
        "2\n00:00:05,000 --> 00:00:04,000\nSpeaker: reversed\n\n"
        "3\n00:00:06,000 --> 00:00:07,000\nSpeaker: valid\n",
        encoding="utf-8",
    )

    utterances, _, provenance = load_transcript(source)

    assert [(item.plaud_text, item.start_ms, item.end_ms) for item in utterances] == [
        ("valid", 6_000, 7_000)
    ]
    assert len(provenance["warnings"]) == 2
