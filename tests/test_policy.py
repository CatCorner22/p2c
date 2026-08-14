from p2c.config import load_config
from p2c.models import (
    CoercionObservation,
    CoercionObservationLabel,
    EscalationTimeline,
    InterviewerAct,
    InterviewerActLabel,
    ProcessEvent,
    ProcessFlagLabel,
    Session,
    Speaker,
    SpeakerRole,
    Utterance,
)
from p2c.policy import evaluate


def test_policy_manual_attestation_is_a_mismatch_without_marker():
    cfg = load_config(policy_pack="us_tn_employment")
    rows = evaluate(Session(), cfg, [], [], EscalationTimeline())
    assert any(
        item.requirement_id == "TN-EMP-013"
        and item.observed
        == "manual attestation required; not derivable from session notes"
        for item in rows
    )
    assert all(
        item.message
        == "Potential mismatch with configured policy; legal/process review required."
        for item in rows
    )


def test_rights_flag_must_precede_first_substantive_question():
    cfg = load_config(policy_pack="us_federal_custodial")
    session = Session(
        speakers=[Speaker("interviewer", SpeakerRole.INTERVIEWER)],
        utterances=[
            Utterance(
                "question",
                1_000,
                1_500,
                "interviewer",
                "Did you take the funds?",
            )
        ],
    )
    rights = ProcessEvent(
        utterance_id="rights",
        start_ms=2_000,
        end_ms=2_500,
        verbatim_quote="You have the right to remain silent.",
        flags=[ProcessFlagLabel.RIGHTS_OR_CAUTION_GIVEN],
    )

    rows = evaluate(session, cfg, [rights], [], EscalationTimeline())
    mismatch = next(item for item in rows if item.requirement_id == "FED-001")
    assert (
        mismatch.observed
        == "RIGHTS_OR_CAUTION_GIVEN not completed before first taxonomy-coded question at 1000 ms"
    )

    rights.start_ms = 500
    rights.end_ms = 900
    rows = evaluate(session, cfg, [rights], [], EscalationTimeline())
    assert all(item.requirement_id != "FED-001" for item in rows)


def test_rights_event_must_finish_before_question_begins() -> None:
    cfg = load_config(policy_pack="us_federal_custodial")
    session = Session(
        speakers=[Speaker("interviewer", SpeakerRole.INTERVIEWER)],
        utterances=[
            Utterance("question", 1_000, 1_500, "interviewer", "Did you take it?")
        ],
    )
    overlapping = ProcessEvent(
        utterance_id="rights",
        start_ms=500,
        end_ms=1_100,
        verbatim_quote="You have the right to remain silent.",
        flags=[ProcessFlagLabel.RIGHTS_OR_CAUTION_GIVEN],
    )

    rows = evaluate(session, cfg, [overlapping], [], EscalationTimeline())

    assert any(item.requirement_id == "FED-001" for item in rows)


def test_every_clause_is_enforced_and_implied_leniency_uses_act_label():
    cfg = load_config(policy_pack="us_tn_employment")
    requirement = next(
        item
        for item in cfg.policy_pack["requirements"]
        if item["id"] == "TN-EMP-006"
    )
    assert requirement["forbid_coercion_observation"] == [
        "EXPLICIT_THREAT",
        "EXPLICIT_PROMISE",
    ]
    assert requirement["forbid_interviewer_act"] == "IMPLIED_LENIENCY"

    session = Session()
    session._p2c_acts = [
        InterviewerAct(labels=[InterviewerActLabel.IMPLIED_LENIENCY])
    ]
    coercion = [
        CoercionObservation(labels=[CoercionObservationLabel.EXPLICIT_PROMISE])
    ]
    rows = evaluate(session, cfg, [], coercion, EscalationTimeline())
    observed = next(
        item.observed for item in rows if item.requirement_id == "TN-EMP-006"
    )
    assert "observed coercion label(s): EXPLICIT_PROMISE" in observed
    assert "observed interviewer act(s): IMPLIED_LENIENCY" in observed


def test_explicit_top_level_metadata_conflict_disables_selected_pack():
    cfg = load_config(policy_pack="us_tn_employment")
    escalation = EscalationTimeline()

    assert evaluate(
        Session(jurisdiction="US-FED"), cfg, [], [], escalation
    ) == []
    assert evaluate(
        Session(interview_type="deposition"), cfg, [], [], escalation
    ) == []
    assert evaluate(
        Session(custody_context="custodial"), cfg, [], [], escalation
    ) == []
    # Missing optional metadata must not silently disable a caller-selected pack.
    assert evaluate(Session(), cfg, [], [], escalation)


def test_conditional_policy_requirement_needs_exact_true_marker() -> None:
    cfg = load_config(policy_pack="us_federal_custodial")
    escalation = EscalationTimeline()

    false_rows = evaluate(
        Session(notes=["interpreter_required=false"]), cfg, [], [], escalation
    )
    true_rows = evaluate(
        Session(notes=["interpreter_required=true"]), cfg, [], [], escalation
    )

    assert all(item.requirement_id != "FED-005" for item in false_rows)
    assert any(item.requirement_id == "FED-005" for item in true_rows)
