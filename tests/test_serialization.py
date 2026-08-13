from __future__ import annotations

import json
from pathlib import Path

import pytest

from p2c.models import AnalysisResult, Metric, Session, Utterance
from p2c.serialization import AnalysisFormatError, dump_analysis, load_analysis


def test_numeric_union_preserves_integer_type(tmp_path: Path) -> None:
    source = tmp_path / "analysis.json"
    source.write_text(
        dump_analysis(
            AnalysisResult(
                session=Session(),
                metrics=[Metric(name="question_count", value=3)],
            )
        ),
        encoding="utf-8",
    )

    restored = load_analysis(source)

    assert restored.metrics[0].value == 3
    assert type(restored.metrics[0].value) is int


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_dump_rejects_non_finite_numbers(value: float) -> None:
    result = AnalysisResult(
        session=Session(), metrics=[Metric(name="invalid", value=value)]
    )

    with pytest.raises(AnalysisFormatError, match="Non-finite"):
        dump_analysis(result)


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_load_rejects_non_finite_json_numbers(tmp_path: Path, token: str) -> None:
    source = tmp_path / "analysis.json"
    document = dump_analysis(
        AnalysisResult(
            session=Session(), metrics=[Metric(name="invalid", value=None)]
        )
    ).replace('"value": null', f'"value": {token}')
    source.write_text(document, encoding="utf-8")

    with pytest.raises(AnalysisFormatError, match="Non-finite"):
        load_analysis(source)


@pytest.mark.parametrize(
    "utterances",
    [
        [
            Utterance("duplicate", 0, 1, "speaker", "first"),
            Utterance("duplicate", 2, 3, "speaker", "second"),
        ],
        [Utterance("negative", -1, 1, "speaker", "text")],
        [Utterance("reversed", 2, 1, "speaker", "text")],
    ],
)
def test_dump_rejects_invalid_utterance_identity_and_timeline(
    utterances: list[Utterance],
) -> None:
    with pytest.raises(AnalysisFormatError):
        dump_analysis(AnalysisResult(session=Session(utterances=utterances)))


def test_load_rejects_tampered_timeline(tmp_path: Path) -> None:
    source = tmp_path / "analysis.json"
    document = json.loads(
        dump_analysis(
            AnalysisResult(
                session=Session(
                    utterances=[Utterance("u1", 0, 1, "speaker", "text")]
                )
            )
        )
    )
    document["analysis"]["session"]["utterances"][0]["end_ms"] = -1
    source.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(AnalysisFormatError, match="Negative|Reversed"):
        load_analysis(source)
