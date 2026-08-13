from __future__ import annotations

from pathlib import Path

import pytest

from p2c.ingest.evidence import load


def test_authenticated_requires_a_yaml_boolean(tmp_path: Path) -> None:
    valid = tmp_path / "valid.yaml"
    valid.write_text(
        "exhibits:\n  - id: EX-1\n    description: Example\n    authenticated: false\n",
        encoding="utf-8",
    )
    exhibits, _ = load(valid)
    assert exhibits[0].authenticated is False

    invalid = tmp_path / "invalid.yaml"
    invalid.write_text(
        "exhibits:\n"
        "  - id: EX-1\n"
        "    description: Example\n"
        "    authenticated: 'false'\n",
        encoding="utf-8",
    )
    with pytest.raises(TypeError, match="authenticated.*boolean"):
        load(invalid)


@pytest.mark.parametrize(
    ("field", "yaml_value", "message"),
    [
        ("kind", "42", "kind.*string"),
        ("source", "{agency: Finance}", "source.*string or null"),
        (
            "content_summary",
            "{finding: variance}",
            "content_summary.*string or null",
        ),
        ("keywords", "invoice", "keywords.*list of strings"),
        ("keywords", "[invoice, 123]", "keywords.*list of strings"),
    ],
)
def test_exhibit_text_fields_require_model_compatible_types(
    tmp_path: Path,
    field: str,
    yaml_value: str,
    message: str,
) -> None:
    evidence = tmp_path / "invalid.yaml"
    evidence.write_text(
        "exhibits:\n"
        "  - id: EX-1\n"
        "    description: Example\n"
        f"    {field}: {yaml_value}\n",
        encoding="utf-8",
    )

    with pytest.raises(TypeError, match=message):
        load(evidence)


def test_duplicate_exhibit_ids_are_rejected(tmp_path: Path) -> None:
    evidence = tmp_path / "duplicates.yaml"
    evidence.write_text(
        "exhibits:\n"
        "  - id: EX-1\n"
        "    description: First copy\n"
        "  - exhibit_id: EX-1\n"
        "    description: Second copy\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate exhibit id.*EX-1"):
        load(evidence)


def test_exhibit_schema_rejects_unknown_and_ambiguous_id_fields(
    tmp_path: Path,
) -> None:
    unknown = tmp_path / "unknown.yaml"
    unknown.write_text(
        "exhibits:\n"
        "  - id: EX-1\n"
        "    description: Example\n"
        "    content_summmary: Typo\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown field.*content_summmary"):
        load(unknown)

    ambiguous = tmp_path / "ambiguous.yaml"
    ambiguous.write_text(
        "exhibits:\n  - id: EX-1\n    exhibit_id: EX-2\n    description: Example\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="either 'id' or 'exhibit_id'"):
        load(ambiguous)


def test_evidence_document_requires_a_strict_top_level_mapping(tmp_path: Path) -> None:
    wrong_shape = tmp_path / "wrong-shape.yaml"
    wrong_shape.write_text("[]\n", encoding="utf-8")
    with pytest.raises(TypeError, match="top-level mapping"):
        load(wrong_shape)

    unknown = tmp_path / "unknown-top-level.yaml"
    unknown.write_text("exhibits: []\nmetadata: {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown top-level field.*metadata"):
        load(unknown)
