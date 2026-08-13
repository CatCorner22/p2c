"""Configured policy mismatch evaluator (Basis: process-events)."""
from __future__ import annotations
from p2c.models import InterviewerActLabel, PolicyMismatch, ProcessFlagLabel
_MESSAGE = "Potential mismatch with configured policy; legal/process review required."

def _applies(session, condition) -> bool:
    if not condition: return True
    notes = " ".join(session.notes).casefold()
    for key, expected in condition.items():
        marker = f"{key}={str(expected).lower()}"
        if marker not in notes and not (expected is True and key.casefold() in notes): return False
    return True

def evaluate(session, cfg, process_events, coercion, escalation) -> list[PolicyMismatch]:
    """Evaluate declared policy shapes and emit only configured-policy mismatches."""
    pack = cfg.policy_pack or {}; mismatches: list[PolicyMismatch] = []
    flags = {flag for event in process_events for flag in event.flags}
    coercion_labels = {label.value for event in coercion for label in event.labels}
    acts = getattr(session, "_p2c_acts", [])
    act_labels = {label.value for event in acts for label in event.labels}
    for requirement in pack.get("requirements", []):
        if not isinstance(requirement, dict) or not _applies(session, requirement.get("applies_when")): continue
        observed = None
        if "expect_process_flag" in requirement:
            flag = str(requirement["expect_process_flag"]); present = any(x.value == flag for x in flags)
            window = requirement.get("within_first_ms")
            if present and window is not None:
                present = any(any(x.value == flag for x in event.flags) and event.start_ms <= int(window) for event in process_events)
            if not present: observed = f"{flag} not recorded" + (f" within first {window} ms" if window is not None else "")
        elif "forbid_coercion_observation" in requirement:
            forbidden = requirement["forbid_coercion_observation"]; forbidden = forbidden if isinstance(forbidden, list) else [forbidden]
            hits = [str(x) for x in forbidden if str(x) in coercion_labels]
            if hits: observed = f"observed coercion label(s): {', '.join(hits)}"
        elif "forbid_interviewer_act" in requirement:
            forbidden = requirement["forbid_interviewer_act"]; forbidden = forbidden if isinstance(forbidden, list) else [forbidden]
            hits = [str(x) for x in forbidden if str(x) in act_labels]
            if hits: observed = f"observed interviewer act(s): {', '.join(hits)}"
        elif requirement.get("expect_open_account_before_accusatorial"):
            if escalation.premature_escalation: observed = "accusatorial act recorded before open account/evidence disclosure"
        elif requirement.get("expect_no_recording_gaps"):
            if session.recording_gaps_ms: observed = f"recording gaps recorded: {session.recording_gaps_ms!r}"
        elif "max_duration_ms" in requirement:
            if session.transcript_duration_ms > int(requirement["max_duration_ms"]): observed = f"duration {session.transcript_duration_ms} ms exceeds configured maximum"
        elif requirement.get("manual_attestation"):
            if not any("attestation" in note.casefold() for note in session.notes): observed = "manual attestation not recorded"
        if observed:
            mismatches.append(PolicyMismatch(str(pack.get("policy_pack", "configured_policy")), str(requirement.get("id", "unknown")),
                                             str(requirement.get("text", "Configured requirement")), observed, _MESSAGE))
    return mismatches
