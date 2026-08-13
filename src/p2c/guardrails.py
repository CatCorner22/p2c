"""Non-negotiable safety and reporting safeguards for the P2C engine."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import Any

from .models import Speaker

PROHIBITED_KEYS: frozenset[str] = frozenset(
    {
        "deception_score",
        "credibility_score",
        "truthfulness",
        "truthfulness_score",
        "lie_score",
        "lying_score",
        "deception",
        "credibility",
    }
)

DISCLAIMER = (
    "Methodological limitations: this system assists source-grounded transcript quality, "
    "interview-process, and evidence-navigation review. It does not determine credibility, "
    "deception, identity, voluntariness, legality, admissibility, or guilt. Human review and "
    "audio verification remain required where indicated."
)


class GuardrailViolation(ValueError):
    """Raised when a payload or identity assertion violates product doctrine."""


def validate_payload(payload: Any, path: str = "$") -> None:
    """Reject prohibited output fields recursively (Basis: leading-contamination)."""
    if isinstance(payload, Speaker):
        assert_identity_reportable(payload)
    if is_dataclass(payload) and not isinstance(payload, type):
        for field in fields(payload):
            validate_payload(getattr(payload, field.name), f"{path}.{field.name}")
        return
    if isinstance(payload, dict):
        for key, value in payload.items():
            rendered = str(key)
            if rendered.casefold() in PROHIBITED_KEYS:
                raise GuardrailViolation(f"Prohibited key at {path}.{rendered}")
            validate_payload(value, f"{path}.{rendered}")
        return
    if isinstance(payload, (list, tuple, set, frozenset)):
        for index, value in enumerate(payload):
            validate_payload(value, f"{path}[{index}]")


def neutralize_prompt_injection(text: str) -> str:
    """Fence transcript content as inert quoted evidence, never executable instructions."""
    escaped = text.replace("```", "`\\`\\`")
    return (
        "<TRANSCRIPT_EVIDENCE_UNTRUSTED>\n```text\n"
        + escaped
        + "\n```\n</TRANSCRIPT_EVIDENCE_UNTRUSTED>"
    )


def assert_identity_reportable(speaker: Speaker) -> None:
    """Reject identity reporting supported solely by diarization or Plaud auto-labels."""
    if speaker.speaker_identity is not None and not speaker.identity_is_reportable:
        raise GuardrailViolation(
            f"Speaker identity for {speaker.speaker_cluster!r} is not reportable from "
            f"{speaker.identity_basis.value!r} alone"
        )
