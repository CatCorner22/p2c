"""Observable multi-turn conversation analysis.

This module codes repair, formulation, challenge, answer-change, and memory-demand
sequences. It reports what happened in the interaction and plausible alternatives;
it does not infer truthfulness, diagnosis, intent, or hidden emotion.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Protocol, TypeVar

from p2c.config import EngineConfig
from p2c.models import (
    CoercionObservation,
    ContextSource,
    EvidenceTier,
    InteractionCondition,
    InteractionConditionCategory,
    InteractionSequence,
    InteractionSequenceKind,
    InteractionSequenceOutcome,
    InterviewerAct,
    InterviewerActLabel,
    QuestionAnalysis,
    QuestionType,
    Session,
    SpeakerRole,
    SubjectResponse,
    SubjectResponseLabel,
    Utterance,
)
from p2c.util import content_words, normalize_text, token_set_similarity

_INTERVIEWER_ROLES = {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
_MISUNDERSTANDING = {
    SubjectResponseLabel.CLARIFICATION_REQUEST,
    SubjectResponseLabel.MISUNDERSTANDING_STATED,
}
_EXPLICIT_CHANGE = {
    SubjectResponseLabel.CORRECTION_OF_INTERVIEWER,
    SubjectResponseLabel.RETRACTION,
    SubjectResponseLabel.SELF_CORRECTION,
}
_CHALLENGE_ACTS = {
    InterviewerActLabel.EVIDENCE_CHALLENGE,
    InterviewerActLabel.IMPEACHMENT_CHALLENGE,
}
_MEMORY_ACTS = {
    InterviewerActLabel.COGNITIVE_LOAD_DEMAND,
    InterviewerActLabel.MEMORY_SUPPORT_PROMPT,
}
_FORMULATION_QUESTIONS = {
    QuestionType.FORMULATION_CONFIRMATION,
    QuestionType.SUMMARY_CHECKBACK,
}
_BARE_ACCEPTANCE = re.compile(
    r"^\s*(yes|yeah|correct|right|that'?s right)\s*[.!]?\s*$", re.IGNORECASE
)


class _Timed(Protocol):
    start_ms: int
    end_ms: int


_TimedT = TypeVar("_TimedT", bound=_Timed)


def _next_after(items: Iterable[_TimedT], end_ms: int) -> _TimedT | None:
    candidates = [item for item in items if item.start_ms >= end_ms]
    return min(
        candidates,
        key=lambda item: (item.start_ms, item.end_ms),
        default=None,
    )


def _interviewer(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) in _INTERVIEWER_ROLES


def _normalized_words(text: str) -> str:
    return " ".join(content_words(normalize_text(text)))


def _added_language(formulation: str, source: str) -> list[str]:
    source_words = set(content_words(source))
    return sorted(
        {word for word in content_words(formulation) if word not in source_words}
    )


def _sequence_condition(
    sequence: InteractionSequence,
    category: InteractionConditionCategory,
    label: str,
    quote: str,
) -> InteractionCondition:
    alternatives = list(sequence.alternative_explanations)
    return InteractionCondition(
        category=category,
        label=label,
        start_ms=sequence.start_ms,
        end_ms=sequence.end_ms,
        utterance_ids=list(sequence.utterance_ids),
        verbatim_quote=quote,
        observable_basis=sequence.observable_basis,
        can_conclude=f"The record contains the coded {sequence.kind.value.lower()} sequence.",
        cannot_conclude=(
            "This observation does not establish its cause, a psychological or medical "
            "state, intent, credibility, or truthfulness."
        ),
        alternative_explanations=alternatives,
        source=ContextSource.OBSERVED_ON_RECORD,
        evidence_tier=sequence.evidence_tier,
        confidence=sequence.confidence,
    )


def _repair_sequences(
    session: Session,
    cfg: EngineConfig,
    questions: list[QuestionAnalysis],
    responses: list[SubjectResponse],
) -> list[InteractionSequence]:
    utterances = sorted(
        session.utterances, key=lambda item: (item.start_ms, item.end_ms)
    )
    utterance_by_id = {item.utterance_id: item for item in utterances}
    question_by_id = {item.utterance_id: item for item in questions}
    interviewer_turns = [item for item in utterances if _interviewer(session, item)]
    output: list[InteractionSequence] = []
    for response in responses:
        if not (_MISUNDERSTANDING & set(response.labels)):
            continue
        trigger = question_by_id.get(response.responds_to_utterance_id or "")
        followup = _next_after(interviewer_turns, response.end_ms)
        if not trigger or not isinstance(followup, Utterance):
            continue
        trigger_utterance = utterance_by_id.get(trigger.utterance_id)
        if trigger_utterance is None:
            continue
        similarity = token_set_similarity(
            _normalized_words(trigger_utterance.text), _normalized_words(followup.text)
        )
        unchanged = similarity >= float(cfg.settings["repetition_similarity_threshold"])
        answer = _next_after(responses, followup.end_ms)
        if isinstance(answer, SubjectResponse):
            unresolved = bool(_MISUNDERSTANDING & set(answer.labels))
            outcome = (
                InteractionSequenceOutcome.UNRESOLVED
                if unresolved
                else InteractionSequenceOutcome.RESOLVED
            )
            end_ms = answer.end_ms
            response_id = answer.utterance_id
        else:
            outcome = InteractionSequenceOutcome.UNRESOLVED
            end_ms = followup.end_ms
            response_id = None
        ids = [trigger.utterance_id, response.utterance_id, followup.utterance_id]
        if response_id:
            ids.append(response_id)
        strategy = "repeated unchanged" if unchanged else "rephrased"
        output.append(
            InteractionSequence(
                kind=InteractionSequenceKind.REPAIR,
                outcome=outcome,
                start_ms=trigger.start_ms,
                end_ms=end_ms,
                utterance_ids=ids,
                trigger_utterance_id=response.utterance_id,
                response_utterance_id=response_id,
                proposition=trigger_utterance.text,
                source_utterance_ids=[trigger.utterance_id],
                observable_basis=(
                    f"The subject requested clarification or stated misunderstanding; "
                    f"the next interviewer turn was {strategy} (token-set similarity "
                    f"{similarity:.2f})."
                ),
                alternative_explanations=[
                    "The difficulty may concern wording, reference, hearing, language access, or missing context.",
                    "A later answer may reflect clarification, compliance with turn-taking, or continued uncertainty.",
                ],
                evidence_tier=EvidenceTier.MEASUREMENT,
                confidence=1.0,
            )
        )
    return output


def _formulation_sequences(
    session: Session,
    questions: list[QuestionAnalysis],
    responses: list[SubjectResponse],
    acts: list[InterviewerAct],
) -> list[InteractionSequence]:
    utterance_by_id = {item.utterance_id: item for item in session.utterances}
    act_by_id = {item.utterance_id: item for item in acts}
    candidate_ids = {
        question.utterance_id
        for question in questions
        if _FORMULATION_QUESTIONS & set(question.question_types)
    }
    candidate_ids.update(
        act.utterance_id
        for act in acts
        if InterviewerActLabel.FORMULATION in act.labels
    )
    output: list[InteractionSequence] = []
    ordered_responses = sorted(responses, key=lambda item: (item.start_ms, item.end_ms))
    for utterance_id in sorted(
        candidate_ids,
        key=lambda item: (
            utterance_by_id[item].start_ms if item in utterance_by_id else 0
        ),
    ):
        formulation = utterance_by_id.get(utterance_id)
        if formulation is None:
            continue
        sources = [
            item for item in ordered_responses if item.end_ms <= formulation.start_ms
        ]
        source = sources[-1] if sources else None
        answer = _next_after(ordered_responses, formulation.end_ms)
        if not isinstance(source, SubjectResponse):
            continue
        if isinstance(answer, SubjectResponse):
            if (
                _EXPLICIT_CHANGE & set(answer.labels)
                or SubjectResponseLabel.DENIAL in answer.labels
            ):
                outcome = InteractionSequenceOutcome.REJECTED
            elif _BARE_ACCEPTANCE.match(answer.verbatim_quote):
                outcome = InteractionSequenceOutcome.ACCEPTED
            else:
                outcome = InteractionSequenceOutcome.TRANSFORMED
            end_ms = answer.end_ms
            response_id = answer.utterance_id
        else:
            outcome = InteractionSequenceOutcome.NO_RESPONSE
            end_ms = formulation.end_ms
            response_id = None
        source_utterance = utterance_by_id.get(source.utterance_id)
        source_text = (
            source_utterance.text if source_utterance else source.verbatim_quote
        )
        added = _added_language(formulation.text, source_text)
        formulation_act = act_by_id.get(formulation.utterance_id)
        if added and formulation_act is not None:
            if InterviewerActLabel.LEXICAL_REFRAMING not in formulation_act.labels:
                formulation_act.labels.append(InterviewerActLabel.LEXICAL_REFRAMING)
            rule_ids = [
                value for value in (formulation_act.rule_id or "").split("|") if value
            ]
            if "A-LR-1" not in rule_ids:
                formulation_act.rule_id = "|".join([*rule_ids, "A-LR-1"])
        ids = [source.utterance_id, formulation.utterance_id]
        if response_id:
            ids.append(response_id)
        output.append(
            InteractionSequence(
                kind=InteractionSequenceKind.FORMULATION,
                outcome=outcome,
                start_ms=source.start_ms,
                end_ms=end_ms,
                utterance_ids=ids,
                trigger_utterance_id=formulation.utterance_id,
                response_utterance_id=response_id,
                proposition=formulation.text,
                source_utterance_ids=[source.utterance_id],
                added_language=added,
                observable_basis=(
                    "The interviewer reformulated a preceding subject turn and the next "
                    f"subject turn was coded {outcome.value.lower()}. Added-language tokens "
                    "are lexical differences only, not a semantic judgment."
                ),
                alternative_explanations=[
                    "The formulation may summarize, clarify, narrow, or inadvertently alter the prior account.",
                    "A short acceptance may acknowledge the summary, the turn, or only part of the formulation.",
                ],
            )
        )
    return output


def _challenge_sequences(
    session: Session,
    responses: list[SubjectResponse],
    acts: list[InterviewerAct],
) -> list[InteractionSequence]:
    utterance_by_id = {item.utterance_id: item for item in session.utterances}
    ordered_responses = sorted(responses, key=lambda item: (item.start_ms, item.end_ms))
    output: list[InteractionSequence] = []
    for act in acts:
        if not (_CHALLENGE_ACTS & set(act.labels)):
            continue
        answer = _next_after(ordered_responses, act.end_ms)
        if isinstance(answer, SubjectResponse):
            outcome = InteractionSequenceOutcome.RESPONDED
            response_id = answer.utterance_id
            end_ms = answer.end_ms
        else:
            outcome = InteractionSequenceOutcome.NO_RESPONSE
            response_id = None
            end_ms = act.end_ms
        ids = [act.utterance_id] + ([response_id] if response_id else [])
        challenge_text = utterance_by_id.get(act.utterance_id)
        explanation_invited = InterviewerActLabel.EXPLANATION_INVITED in act.labels
        output.append(
            InteractionSequence(
                kind=InteractionSequenceKind.CHALLENGE,
                outcome=outcome,
                start_ms=act.start_ms,
                end_ms=end_ms,
                utterance_ids=ids,
                trigger_utterance_id=act.utterance_id,
                response_utterance_id=response_id,
                proposition=challenge_text.text
                if challenge_text
                else act.verbatim_quote,
                observable_basis=(
                    "An evidence or prior-statement challenge was followed by "
                    f"{'an invitation to explain and ' if explanation_invited else ''}"
                    f"{outcome.value.lower().replace('_', ' ')}."
                ),
                alternative_explanations=[
                    "The challenge may test accuracy, expose a genuine discrepancy, or reflect incomplete context.",
                    "In cross-examination, controlled and leading challenge forms may be procedurally ordinary.",
                ],
            )
        )
    return output


def _answer_change_sequences(
    responses: list[SubjectResponse],
) -> list[InteractionSequence]:
    output: list[InteractionSequence] = []
    ordered = sorted(responses, key=lambda item: (item.start_ms, item.end_ms))
    for index, response in enumerate(ordered):
        if not (_EXPLICIT_CHANGE & set(response.labels)):
            continue
        prior = ordered[index - 1] if index else None
        ids = ([prior.utterance_id] if prior else []) + [response.utterance_id]
        output.append(
            InteractionSequence(
                kind=InteractionSequenceKind.ANSWER_CHANGE,
                outcome=InteractionSequenceOutcome.CHANGED,
                start_ms=prior.start_ms if prior else response.start_ms,
                end_ms=response.end_ms,
                utterance_ids=ids,
                trigger_utterance_id=response.responds_to_utterance_id,
                response_utterance_id=response.utterance_id,
                source_utterance_ids=[prior.utterance_id] if prior else [],
                observable_basis=(
                    "The subject used language coded as correction, self-correction, or "
                    "retraction. The nearest earlier subject turn is retained for context; "
                    "human review must determine what proposition, if any, changed."
                ),
                alternative_explanations=[
                    "The change may correct wording, reference, detail, transcription, or substance.",
                    "A change alone does not identify which version is accurate or why it changed.",
                ],
            )
        )
    return output


def _memory_sequences(
    questions: list[QuestionAnalysis],
    responses: list[SubjectResponse],
    acts: list[InterviewerAct],
) -> list[InteractionSequence]:
    candidate_ids = {
        question.utterance_id
        for question in questions
        if QuestionType.PRECISION_DEMAND in question.question_types
    }
    candidate_ids.update(
        act.utterance_id for act in acts if _MEMORY_ACTS & set(act.labels)
    )
    starts = {
        item.utterance_id: item
        for item in [*questions, *acts]
        if item.utterance_id in candidate_ids
    }
    ordered_responses = sorted(responses, key=lambda item: (item.start_ms, item.end_ms))
    output: list[InteractionSequence] = []
    for utterance_id, trigger in sorted(
        starts.items(), key=lambda item: item[1].start_ms
    ):
        answer = _next_after(ordered_responses, trigger.end_ms)
        response_id = (
            answer.utterance_id if isinstance(answer, SubjectResponse) else None
        )
        end_ms = (
            answer.end_ms if isinstance(answer, SubjectResponse) else trigger.end_ms
        )
        output.append(
            InteractionSequence(
                kind=InteractionSequenceKind.MEMORY_DEMAND,
                outcome=(
                    InteractionSequenceOutcome.RESPONDED
                    if response_id
                    else InteractionSequenceOutcome.NO_RESPONSE
                ),
                start_ms=trigger.start_ms,
                end_ms=end_ms,
                utterance_ids=[utterance_id] + ([response_id] if response_id else []),
                trigger_utterance_id=utterance_id,
                response_utterance_id=response_id,
                proposition=trigger.verbatim_quote,
                observable_basis=(
                    "The interviewer requested exact detail, imposed an explicit cognitive "
                    "load, or supplied a memory-support prompt."
                ),
                alternative_explanations=[
                    "Response detail can vary with elapsed time, question wording, records, attention, and ordinary uncertainty.",
                    "The sequence does not measure memory capacity or accuracy.",
                ],
            )
        )
    return output


def _explicit_conditions(
    session: Session, cfg: EngineConfig
) -> list[InteractionCondition]:
    output: list[InteractionCondition] = []
    for utterance in session.utterances:
        for label, rules in cfg.taxonomy.get("interaction_conditions", {}).items():
            for rule in rules if isinstance(rules, list) else []:
                pattern = rule.get("pattern") if isinstance(rule, dict) else None
                if not isinstance(pattern, str):
                    continue
                match = re.search(pattern, utterance.text, re.IGNORECASE)
                if not match:
                    continue
                category_name = str(rule.get("category", "COMPREHENSION_LANGUAGE"))
                category = InteractionConditionCategory(category_name)
                output.append(
                    InteractionCondition(
                        category=category,
                        label=str(label),
                        start_ms=utterance.start_ms,
                        end_ms=utterance.end_ms,
                        utterance_ids=[utterance.utterance_id],
                        verbatim_quote=match.group(0),
                        observable_basis=(
                            "A speaker explicitly stated this condition on the record; the "
                            "engine did not infer it from speech or behavior."
                        ),
                        can_conclude="The quoted self-report appears in the supplied transcript.",
                        cannot_conclude=(
                            "The engine cannot verify the condition, diagnose its cause or "
                            "severity, or infer its effect on accuracy or truthfulness."
                        ),
                        alternative_explanations=[
                            "The statement may be literal, approximate, situational, or affected by transcript quality."
                        ],
                        source=ContextSource.SELF_REPORTED_ON_RECORD,
                    )
                )
                break
    return output


def _context_conditions(session: Session) -> list[InteractionCondition]:
    output: list[InteractionCondition] = []
    for factor in session.documented_context:
        normalized = factor.kind.lower()
        if any(
            term in normalized for term in ("language", "interpreter", "comprehension")
        ):
            category = InteractionConditionCategory.COMPREHENSION_LANGUAGE
        elif "memor" in normalized:
            category = InteractionConditionCategory.MEMORY
        elif any(
            term in normalized for term in ("fatigue", "sleep", "pain", "medical")
        ):
            category = InteractionConditionCategory.PHYSICAL_CONTEXT
        elif any(term in normalized for term in ("emotion", "anxiety", "fear", "state")):
            category = InteractionConditionCategory.SELF_REPORTED_CONTEXT
        else:
            category = InteractionConditionCategory.SOCIAL_PRESSURE
        output.append(
            InteractionCondition(
                category=category,
                label=f"DOCUMENTED_{factor.kind.upper()}",
                start_ms=factor.start_ms or 0,
                end_ms=factor.start_ms or 0,
                utterance_ids=[factor.utterance_id] if factor.utterance_id else [],
                verbatim_quote=factor.verbatim_quote,
                observable_basis=f"Case metadata records: {factor.description}",
                can_conclude="The factor was supplied in case metadata or linked to an on-record statement.",
                cannot_conclude=(
                    "Metadata alone does not verify the factor, establish diagnosis or "
                    "causation, or show an effect on accuracy or truthfulness."
                ),
                alternative_explanations=[
                    "The factor may be incomplete, disputed, time-limited, or unrelated to the exchange."
                ],
                source=factor.source,
            )
        )
    return output


def _observed_conditions(
    session: Session,
    sequences: list[InteractionSequence],
    acts: list[InterviewerAct],
    coercion: list[CoercionObservation],
) -> list[InteractionCondition]:
    utterance_by_id = {item.utterance_id: item for item in session.utterances}
    output: list[InteractionCondition] = []
    mapping = {
        InteractionSequenceKind.REPAIR: (
            InteractionConditionCategory.COMPREHENSION_LANGUAGE,
            "REPAIR_SEQUENCE",
        ),
        InteractionSequenceKind.FORMULATION: (
            InteractionConditionCategory.COMPREHENSION_LANGUAGE,
            "FORMULATION_SEQUENCE",
        ),
        InteractionSequenceKind.CHALLENGE: (
            InteractionConditionCategory.SOCIAL_PRESSURE,
            "CHALLENGE_SEQUENCE",
        ),
        InteractionSequenceKind.ANSWER_CHANGE: (
            InteractionConditionCategory.RESPONSE_SHIFT,
            "EXPLICIT_ANSWER_CHANGE",
        ),
        InteractionSequenceKind.MEMORY_DEMAND: (
            InteractionConditionCategory.MEMORY,
            "MEMORY_DEMAND_SEQUENCE",
        ),
    }
    for sequence in sequences:
        category, label = mapping[sequence.kind]
        trigger = utterance_by_id.get(sequence.trigger_utterance_id or "")
        output.append(
            _sequence_condition(
                sequence,
                category,
                label,
                trigger.text if trigger else sequence.proposition,
            )
        )
    for act in acts:
        if not (
            {
                InterviewerActLabel.AUTONOMY_SUPPORT,
                InterviewerActLabel.GROUND_RULES_EXPLAINED,
            }
            & set(act.labels)
        ):
            continue
        output.append(
            InteractionCondition(
                category=InteractionConditionCategory.AUTONOMY_SUPPORT,
                label="EXPLICIT_SUPPORT_LANGUAGE",
                start_ms=act.start_ms,
                end_ms=act.end_ms,
                utterance_ids=[act.utterance_id],
                verbatim_quote=act.verbatim_quote,
                observable_basis="The interviewer used explicit autonomy-support or ground-rule language.",
                can_conclude="The quoted support language appears in the transcript.",
                cannot_conclude="Its presence does not establish understanding, voluntariness, or practical effect.",
                alternative_explanations=[
                    "The language may be routine procedure, genuine support, or inconsistent with later conduct."
                ],
                source=ContextSource.OBSERVED_ON_RECORD,
            )
        )
    for observation in coercion:
        output.append(
            InteractionCondition(
                category=InteractionConditionCategory.SOCIAL_PRESSURE,
                label="OBSERVABLE_PRESSURE_LANGUAGE",
                start_ms=observation.start_ms,
                end_ms=observation.end_ms,
                utterance_ids=[observation.utterance_id],
                verbatim_quote=observation.quoted_span,
                observable_basis="The existing coercion-observation layer coded explicit words or timing.",
                can_conclude="The coded words or event appear in the supplied record.",
                cannot_conclude="This is not a legal coercion finding and does not establish psychological effect or truthfulness.",
                alternative_explanations=[
                    "Meaning and impact depend on full context, delivery, authority, setting, and applicable law or policy."
                ],
                source=ContextSource.OBSERVED_ON_RECORD,
                evidence_tier=observation.evidence_tier,
                confidence=observation.confidence,
            )
        )
    return output


def analyze(
    session: Session,
    cfg: EngineConfig,
    questions: list[QuestionAnalysis],
    responses: list[SubjectResponse],
    acts: list[InterviewerAct],
    coercion: list[CoercionObservation],
) -> tuple[list[InteractionSequence], list[InteractionCondition]]:
    """Return observable sequences and bounded interpretation conditions."""
    sequences = [
        *_repair_sequences(session, cfg, questions, responses),
        *_formulation_sequences(session, questions, responses, acts),
        *_challenge_sequences(session, responses, acts),
        *_answer_change_sequences(responses),
        *_memory_sequences(questions, responses, acts),
    ]
    sequences.sort(
        key=lambda item: (
            item.start_ms,
            item.end_ms,
            item.kind.value,
            item.trigger_utterance_id or "",
        )
    )
    conditions = [
        *_explicit_conditions(session, cfg),
        *_context_conditions(session),
        *_observed_conditions(session, sequences, acts, coercion),
    ]
    conditions.sort(
        key=lambda item: (
            item.start_ms,
            item.end_ms,
            item.category.value,
            item.label,
        )
    )
    return sequences, conditions
