"""Configured policy mismatch evaluator (Basis: process-events)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from p2c.models import PolicyMismatch

_MESSAGE = "Potential mismatch with configured policy; legal/process review required."


def _applies(session, condition) -> bool:
    """Evaluate requirement-level markers explicitly documented in session notes."""
    if not condition:
        return True
    notes = " ".join(session.notes).casefold()
    for key, expected in condition.items():
        marker = f"{key}={str(expected).lower()}"
        if marker not in notes:
            return False
    return True


def _pack_applies(session, pack: dict[str, Any]) -> bool:
    """Reject only explicit conflicts with typed top-level session metadata.

    Selecting a policy pack remains sufficient when metadata is unavailable.  This avoids
    silently disabling a caller-selected pack merely because an older import omitted the
    optional fields.
    """
    session_jurisdiction = str(session.jurisdiction or "").strip().casefold()
    pack_jurisdiction = str(pack.get("jurisdiction") or "").strip().casefold()
    if session_jurisdiction and pack_jurisdiction and session_jurisdiction != pack_jurisdiction:
        return False

    session_custody = str(session.custody_context or "").strip().casefold()
    pack_custody = str(pack.get("custody_context") or "").strip().casefold()
    if session_custody and pack_custody and session_custody != pack_custody:
        return False

    session_interview_type = str(session.interview_type or "").strip().casefold()
    configured_types = pack.get("interview_types", [])
    if not isinstance(configured_types, list):
        configured_types = [configured_types]
    allowed_types = {
        str(value).strip().casefold()
        for value in configured_types
        if str(value).strip()
    }
    return not (
        session_interview_type
        and allowed_types
        and session_interview_type not in allowed_types
    )


def _first_question_ms(session, cfg) -> int | None:
    """Return the first deterministically coded interviewer question timestamp.

    The model has no separate ``substantive`` question label.  Policy ordering therefore
    uses the earliest question recognized by the configured question taxonomy rather than
    guessing from subject matter or hidden intent.
    """
    from p2c.questions import classify

    return min((question.start_ms for question in classify(session, cfg)), default=None)


def _values(value: Any) -> list[str]:
    values: Iterable[Any] = value if isinstance(value, list) else [value]
    return [str(item) for item in values]


def _requirement_observations(
    session,
    requirement: dict[str, Any],
    process_events,
    coercion_labels: set[str],
    act_labels: set[str],
    escalation,
    first_question_ms: int | None,
) -> list[str]:
    """Evaluate every declared clause in a requirement and return all failures."""
    observed: list[str] = []

    if "expect_process_flag" in requirement:
        flag = str(requirement["expect_process_flag"])
        matching_events = [
            event
            for event in process_events
            if any(candidate.value == flag for candidate in event.flags)
        ]
        if not matching_events:
            observed.append(f"{flag} not recorded")
        else:
            window = requirement.get("within_first_ms")
            if window is not None and not any(
                event.start_ms <= int(window) for event in matching_events
            ):
                observed.append(f"{flag} not recorded within first {window} ms")
            if (
                requirement.get("before_first_substantive_question")
                and first_question_ms is not None
                and not any(event.end_ms <= first_question_ms for event in matching_events)
            ):
                observed.append(
                    f"{flag} not completed before first taxonomy-coded question "
                    f"at {first_question_ms} ms"
                )

    if "forbid_coercion_observation" in requirement:
        hits = [
            label
            for label in _values(requirement["forbid_coercion_observation"])
            if label in coercion_labels
        ]
        if hits:
            observed.append(f"observed coercion label(s): {', '.join(hits)}")

    if "forbid_interviewer_act" in requirement:
        hits = [
            label
            for label in _values(requirement["forbid_interviewer_act"])
            if label in act_labels
        ]
        if hits:
            observed.append(f"observed interviewer act(s): {', '.join(hits)}")

    if (
        requirement.get("expect_open_account_before_accusatorial")
        and escalation.premature_escalation
    ):
        observed.append(
            "accusatorial act recorded before open account/evidence disclosure"
        )

    if requirement.get("expect_no_recording_gaps") and session.recording_gaps_ms:
        observed.append(f"recording gaps recorded: {session.recording_gaps_ms!r}")

    if (
        "max_duration_ms" in requirement
        and session.transcript_duration_ms > int(requirement["max_duration_ms"])
    ):
        observed.append(
            f"duration {session.transcript_duration_ms} ms exceeds configured maximum"
        )

    if requirement.get("manual_attestation"):
        # Free-form notes are not a structured reviewer signature and can even contain
        # a negated phrase such as "attestation not recorded". Until a typed, signed
        # attestation field exists, this requirement remains a manual review item.
        observed.append("manual attestation required; not derivable from session notes")

    return observed


def evaluate(session, cfg, process_events, coercion, escalation) -> list[PolicyMismatch]:
    """Evaluate declared policy shapes and emit only configured-policy mismatches."""
    pack = cfg.policy_pack or {}
    if not pack or not _pack_applies(session, pack):
        return []

    requirements = [
        requirement
        for requirement in pack.get("requirements", [])
        if isinstance(requirement, dict)
    ]
    needs_first_question = any(
        requirement.get("before_first_substantive_question")
        for requirement in requirements
    )
    first_question_ms = _first_question_ms(session, cfg) if needs_first_question else None
    coercion_labels = {label.value for event in coercion for label in event.labels}
    acts = getattr(session, "_p2c_acts", [])
    act_labels = {label.value for event in acts for label in event.labels}

    mismatches: list[PolicyMismatch] = []
    for requirement in requirements:
        if not _applies(session, requirement.get("applies_when")):
            continue
        observations = _requirement_observations(
            session,
            requirement,
            process_events,
            coercion_labels,
            act_labels,
            escalation,
            first_question_ms,
        )
        if observations:
            mismatches.append(
                PolicyMismatch(
                    str(pack.get("policy_pack", "configured_policy")),
                    str(requirement.get("id", "unknown")),
                    str(requirement.get("text", "Configured requirement")),
                    "; ".join(observations),
                    _MESSAGE,
                )
            )
    return mismatches
