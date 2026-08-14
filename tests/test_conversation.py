from __future__ import annotations

from p2c.config import load_config
from p2c.models import (
    ContextSource,
    ConversationSetting,
    DocumentedContextFactor,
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
        InterviewerActLabel.LEXICAL_REFRAMING in act.labels and act.utterance_id == "i3"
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


def test_explicit_context_does_not_attribute_quoted_third_party_speech() -> None:
    session = Session(
        speakers=[
            Speaker("i", SpeakerRole.INTERVIEWER),
            Speaker("s", SpeakerRole.SUBJECT),
        ],
        utterances=[
            Utterance("s0", 0, 400, "s", "John said I'm tired."),
            Utterance("s0b", 450, 850, "s", "My doctor said I'm exhausted."),
            Utterance("s0c", 860, 1_000, "s", "john said i'm tired."),
            Utterance("s0d", 1_010, 1_180, "s", "My doctor told me I'm tired."),
            Utterance("s0e", 1_190, 1_350, "s", "I was told I'm exhausted."),
            Utterance("s1", 1_400, 1_800, "s", 'She wrote, "I\'m tired."'),
            Utterance("i1", 1_900, 2_300, "i", 'Did the note say, "I\'m confused"?'),
            Utterance("s2", 2_400, 2_800, "s", "She wrote that I'm exhausted."),
            Utterance("s3", 2_900, 3_300, "s", "I'm tired."),
        ],
    )

    result = analyze_session(session, load_config())
    stated = [
        condition
        for condition in result.interaction_conditions
        if condition.label in {"STATED_FATIGUE", "STATED_CONFUSION"}
    ]

    assert len(stated) == 1
    assert stated[0].utterance_ids == ["s3"]


def test_explicit_fatigue_requires_a_direct_nonconditional_assertion() -> None:
    session = Session(
        speakers=[Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[
            Utterance("echo", 0, 400, "s", "You keep saying I'm tired."),
            Utterance(
                "source",
                500,
                900,
                "s",
                "According to my doctor, I'm exhausted.",
            ),
            Utterance(
                "conditional",
                1_000,
                1_400,
                "s",
                "If I'm tired, I'll take a break.",
            ),
            Utterance("idiom", 1_500, 1_900, "s", "I'm tired of repeating it."),
            Utterance("deny", 1_910, 2_000, "s", "I deny I'm tired."),
            Utterance("not_true", 2_010, 2_100, "s", "It isn't true that I'm tired."),
            Utterance("directive", 2_110, 2_200, "s", "Don't say I'm tired."),
            Utterance("dispute", 2_210, 2_300, "s", "I dispute that I'm tired."),
            Utterance("qualified", 2_310, 2_400, "s", "Maybe I'm tired."),
            Utterance("direct_tired", 2_500, 2_900, "s", "I'm tired."),
            Utterance("direct_exhausted", 3_000, 3_400, "s", "I'm exhausted."),
        ],
    )

    result = analyze_session(session, load_config())
    fatigue_ids = {
        condition.utterance_ids[0]
        for condition in result.interaction_conditions
        if condition.label == "STATED_FATIGUE"
    }

    assert fatigue_ids == {"direct_tired", "direct_exhausted"}


def test_unknown_documented_context_maps_to_neutral_other() -> None:
    session = Session(
        documented_context=[
            DocumentedContextFactor(
                kind="unclassified_case_context",
                description="A context item that has not been taxonomically classified.",
            )
        ]
    )

    result = analyze_session(session, load_config())

    assert (
        result.interaction_conditions[0].category is InteractionConditionCategory.OTHER
    )


def test_manifest_self_report_cannot_assign_condition_from_free_form_kind() -> None:
    session = Session(
        speakers=[Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[Utterance("s1", 0, 500, "s", "Nothing happened.")],
        documented_context=[
            DocumentedContextFactor(
                kind="sleep_loss",
                source=ContextSource.SELF_REPORTED_ON_RECORD,
                description="I have not slept.",
                utterance_id="s1",
                start_ms=0,
                verbatim_quote="Nothing happened.",
            )
        ],
    )

    result = analyze_session(session, load_config())
    context = [
        condition
        for condition in result.interaction_conditions
        if condition.source is ContextSource.SELF_REPORTED_ON_RECORD
    ]

    assert [condition.label for condition in context] == ["DOCUMENTED_SELF_REPORT"]
    assert context[0].category is InteractionConditionCategory.OTHER
    assert "I have not slept" not in context[0].observable_basis


def test_sequence_responses_do_not_cross_intervening_interviewer_questions() -> None:
    cfg = load_config()
    speakers = [
        Speaker("i", SpeakerRole.INTERVIEWER),
        Speaker("s", SpeakerRole.SUBJECT),
    ]

    repair = analyze_session(
        Session(
            speakers=speakers,
            utterances=[
                Utterance("rq1", 0, 500, "i", "What exact time did you arrive?"),
                Utterance("rs1", 600, 1_000, "s", "I don't understand the question."),
                Utterance("rq2", 1_100, 1_600, "i", "What time did you get there?"),
                Utterance("rq3", 1_700, 2_200, "i", "What is your name?"),
                Utterance("rs2", 2_300, 2_800, "s", "Blake."),
            ],
        ),
        cfg,
    )
    repair_sequence = next(
        sequence
        for sequence in repair.interaction_sequences
        if sequence.kind is InteractionSequenceKind.REPAIR
    )
    assert repair_sequence.response_utterance_id is None
    assert "rs2" not in repair_sequence.utterance_ids

    formulation = analyze_session(
        Session(
            speakers=speakers,
            utterances=[
                Utterance("fs0", 0, 500, "s", "Around nine."),
                Utterance(
                    "fq1",
                    600,
                    1_100,
                    "i",
                    "So what you're saying is you arrived at nine, correct?",
                ),
                Utterance("fq2", 1_200, 1_700, "i", "What is your name?"),
                Utterance("fs2", 1_800, 2_300, "s", "Blake."),
            ],
        ),
        cfg,
    )
    formulation_sequence = next(
        sequence
        for sequence in formulation.interaction_sequences
        if sequence.kind is InteractionSequenceKind.FORMULATION
    )
    assert formulation_sequence.outcome is InteractionSequenceOutcome.NO_RESPONSE
    assert formulation_sequence.response_utterance_id is None

    challenge = analyze_session(
        Session(
            speakers=speakers,
            utterances=[
                Utterance(
                    "cq1",
                    0,
                    500,
                    "i",
                    "But the report shows ten. How do you explain this?",
                ),
                Utterance("cq2", 600, 1_100, "i", "What is your name?"),
                Utterance("cs2", 1_200, 1_700, "s", "Blake."),
            ],
        ),
        cfg,
    )
    challenge_sequence = next(
        sequence
        for sequence in challenge.interaction_sequences
        if sequence.kind is InteractionSequenceKind.CHALLENGE
    )
    assert challenge_sequence.outcome is InteractionSequenceOutcome.NO_RESPONSE
    assert challenge_sequence.response_utterance_id is None

    memory = analyze_session(
        Session(
            speakers=speakers,
            utterances=[
                Utterance("mq1", 0, 500, "i", "What exact time did you arrive?"),
                Utterance("mq2", 600, 1_100, "i", "What is your name?"),
                Utterance("ms2", 1_200, 1_700, "s", "Blake."),
            ],
        ),
        cfg,
    )
    memory_sequence = next(
        sequence
        for sequence in memory.interaction_sequences
        if sequence.kind is InteractionSequenceKind.MEMORY_DEMAND
    )
    assert memory_sequence.outcome is InteractionSequenceOutcome.NO_RESPONSE
    assert memory_sequence.response_utterance_id is None


def test_repair_does_not_cross_an_intervening_representative_turn() -> None:
    session = Session(
        speakers=[
            Speaker("i", SpeakerRole.INTERVIEWER),
            Speaker("s", SpeakerRole.SUBJECT),
            Speaker("r", SpeakerRole.REPRESENTATIVE),
        ],
        utterances=[
            Utterance("q1", 0, 500, "i", "What exact time did you arrive?"),
            Utterance("s1", 600, 1_000, "s", "I don't understand the question."),
            Utterance("r1", 1_100, 1_400, "r", "Please give us a moment."),
            Utterance("q2", 1_500, 2_000, "i", "What time did you get there?"),
            Utterance("s2", 2_100, 2_500, "s", "Around nine."),
        ],
    )

    result = analyze_session(session, load_config())

    assert not any(
        sequence.kind is InteractionSequenceKind.REPAIR
        for sequence in result.interaction_sequences
    )
    assert not any(
        InterviewerActLabel.QUESTION_REPHRASED in act.labels
        for act in result.interviewer_acts
    )
