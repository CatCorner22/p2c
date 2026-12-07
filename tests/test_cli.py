from pathlib import Path

import pytest

from p2c.cli import main


def test_cli_ingest_analyze_report_verify(tmp_path):
    root = tmp_path / "case"
    sample = Path("samples/case_demo")
    assert (
        main(
            [
                "ingest",
                "--transcript",
                str(sample / "plaud_transcript.srt"),
                "--out",
                str(root),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "analyze",
                "--case",
                str(root),
                "--reference",
                str(sample / "reference_transcript.srt"),
                "--evidence",
                str(sample / "evidence.yaml"),
                "--policy",
                "us_tn_employment",
            ]
        )
        == 0
    )
    assert not list(root.rglob("*.pkl"))
    assert len(list((root / "layers" / "20_auto").glob("*/annotations.json"))) == 1
    assert (root / "layers" / "10_reference" / "artifacts.jsonl").exists()
    out = tmp_path / "report.md"
    assert (
        main(["report", "--case", str(root), "--out", str(out)]) == 0 and out.exists()
    )
    assert main(["verify", "--case", str(root)]) == 0

    analysis_path = next((root / "layers" / "20_auto").glob("*/annotations.json"))
    analysis_path.write_text(
        analysis_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="byte-size mismatch"):
        main(["verify", "--case", str(root)])


def test_cli_rejects_pre_manifest_case_layout(tmp_path):
    root = tmp_path / "case"
    sample = Path("samples/case_demo")
    assert (
        main(
            [
                "ingest",
                "--transcript",
                str(sample / "plaud_transcript.srt"),
                "--out",
                str(root),
            ]
        )
        == 0
    )
    auto = root / "layers" / "20_auto"
    auto.mkdir(parents=True, exist_ok=True)
    (auto / "annotations.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Pre-manifest case layout is unsupported"):
        main(["verify", "--case", str(root)])
    with pytest.raises(ValueError, match="Pre-manifest case layout is unsupported"):
        main(["report", "--case", str(root)])
