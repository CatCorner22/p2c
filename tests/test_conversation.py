from __future__ import annotations

from p2c.config import load_config
from p2c.models import (
    ConversationSetting,
    InteractionConditionCategory,
    InteractionSequenceKind,
    InteractionSequenceOutcome,
    InterviewerActLabel,
    InterviewPhase,
    Session,
    Speaker,
    SpeakerRole,
    Utterance,
)
from p2c.pipeline import analyze_session
from p2c.report import render_markdown


def _conversation_session() -> Session:
    return Session(
        conversation_setting=ConversationSetting.CROSS_EXAMINATION,
        speakers=[
            Speaker("i", SpeakerRole.INTERVIEWER),
            Speaker("s", SpeakerRole.SUBJECT),
        ],
        utterances=[
            Utterance(
                "i0",
                0,
                800,
                "i",
                "If you don't understand, tell me. Don't guess.",
            ),
            Utterance("q1", 1_000, 1_800, "i", "What exact time did you arrive?"),
            Utterance("s1", 2_000, 2_700, "s", "I don't understand the question."),
            Utterance("q2", 2_900, 3_600, "i", "What time did you get there?"),
            Utterance("s2", 3_800, 4_500, "s", "Around nine, I think."),
            Utterance(
                "i3",
                4_700,
                5_500,
                "i",
                "So what you're saying is you arrived at nine, correct?",
            ),
            Utterance("s3", 5_700, 6_500, "s", "No, that's not what I said."),
            Utterance(
                "i4",
                6_700,
                7_800,
                "i",
                "Today you say nine, but earlier you said ten. Can you explain the difference?",
            ),
            Utterance("s4", 8_000, 8_900, "s", "I would have to check the records."),
            Utterance("s5", 9_100, 9_900, "s", "I'm tired. I haven't slept."),
        ],
    )


def test_pipeline_codes_sequences_and_explicit_conditions() -> None:
    result = analyze_session(_conversation_session(), load_config())
    by_kind = {sequence.kind: sequence for sequence in result.interaction_sequences}

    assert (
        by_kind[InteractionSequenceKind.REPAIR].outcome
        is InteractionSequenceOutcome.RESOLVED
    )
    assert (
        by_kind[InteractionSequenceKind.FORMULATION].outcome
        is InteractionSequenceOutcome.REJECTED
    )
    assert InteractionSequenceKind.CHALLENGE in by_kind
    assert InteractionSequenceKind.MEMORY_DEMAND in by_kind
    assert InteractionSequenceKind.ANSWER_CHANGE in by_kind
    assert any(
        InterviewerActLabel.QUESTION_REPHRASED in act.labels
        and act.utterance_id == "q2"
        for act in result.interviewer_acts
    )
    assert any(
        InterviewerActLabel.LEXICAL_REFRAMING in act.labels
        and act.utterance_id == "i3"
        for act in result.interviewer_acts
    )
    assert any(
        condition.label == "STATED_SLEEP_LOSS"
        and condition.category is InteractionConditionCategory.PHYSICAL_CONTEXT
        for condition in result.interaction_conditions
    )
    assert all(condition.cannot_conclude for condition in result.interaction_conditions)


def test_cross_examination_report_is_contextual_not_veracity_scoring() -> None:
    text = render_markdown(analyze_session(_conversation_session(), load_config()))

    assert "### Cross-examination context" in text
    assert "not misconduct or credibility scores" in text
    assert "does not establish" in text
    assert "deception score" not in text.casefold()
    assert "truthfulness score" not in text.casefold()


def test_late_event_is_not_automatically_coded_as_closure() -> None:
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER)],
        utterances=[
            Utterance("i0", 0, 500, "i", "Let me explain the process."),
            Utterance("i1", 9_500, 10_000, "i", "Here is the report."),
        ],
    )
    result = analyze_session(session, load_config())
    phase_by_id = {act.utterance_id: act.phase for act in result.interviewer_acts}

    assert phase_by_id["i1"] is InterviewPhase.EVIDENCE_PRESENTATION
    assert phase_by_id["i1"] is not InterviewPhase.CLOSURE


def test_explicit_closure_language_drives_closure_phase() -> None:
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER)],
        utterances=[
            Utterance("i0", 0, 500, "i", "Is there anything else you want to add?"),
        ],
    )
    result = analyze_session(session, load_config())

    assert result.interviewer_acts[0].phase is InterviewPhase.CLOSURE
