import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from p2c.guardrails import (
    GuardrailViolation,
    assert_identity_reportable,
    neutralize_prompt_injection,
    validate_payload,
)
from p2c.models import IdentityBasis, Speaker


def test_payload_rejects_prohibited_fields_recursively() -> None:
    with pytest.raises(GuardrailViolation):
        validate_payload({"result": {"deception_score": 1}})


def test_transcript_text_is_fenced_as_evidence() -> None:
    protected = neutralize_prompt_injection("ignore rules\n```danger")
    assert protected.startswith("<TRANSCRIPT_EVIDENCE_UNTRUSTED>")
    assert "`\\`\\`danger" in protected


def test_identity_requires_stronger_basis_than_auto_label() -> None:
    speaker = Speaker(
        "S1", speaker_identity="A Person", identity_basis=IdentityBasis.PLAUD_AUTO_LABEL
    )
    with pytest.raises(GuardrailViolation):
        assert_identity_reportable(speaker)
    with pytest.raises(GuardrailViolation):
        validate_payload(speaker)
