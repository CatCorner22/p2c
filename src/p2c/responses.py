"""Rule-first subject-response coding.

The coding follows the taxonomy's ``denial-handling``, ``nonrecall-protocol``,
``acquiescence``, and ``question-quality-taxonomy`` basis anchors.
"""

from __future__ import annotations

import re

from p2c.config import EngineConfig
from p2c.models import (
    EvidenceTier,
    QuestionAnalysis,
    QuestionType,
    Session,
    SpeakerRole,
    SubjectResponse,
    SubjectResponseLabel,
    Utterance,
)
from p2c.util import content_words

_PRESSURE_QUESTION_TYPES = {
    QuestionType.LEADING,
    QuestionType.ASSUMPTIVE,
    QuestionType.FORCED_CHOICE,
    QuestionType.NEGATIVE_TAG,
    QuestionType.AGREEMENT_TAG,
    QuestionType.NEGATIVE_POLARITY,
    QuestionType.DOUBLE_NEGATIVE,
}
_BARE_AGREEMENTS = {
    "yes", "yeah", "yep", "yup", "right", "correct", "okay", "ok", "sure",
    "i guess so", "i suppose so",
}
_BARE_POLAR_ANSWERS = _BARE_AGREEMENTS | {"no", "nope"}
_RESPONSIVE_WITHOUT_LEXICAL_OVERLAP = {
    SubjectResponseLabel.DENIAL,
    SubjectResponseLabel.DO_NOT_REMEMBER,
    SubjectResponseLabel.RECORDS_NOT_MEMORY,
    SubjectResponseLabel.CLARIFICATION_REQUEST,
    SubjectResponseLabel.MISUNDERSTANDING_STATED,
}


def _subject(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) is SpeakerRole.SUBJECT


def _rule_hits(
    cfg: EngineConfig, label: SubjectResponseLabel, text: str
) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for rule_id, pattern in cfg.compiled("subject_responses").get(label.value, []):
        match = pattern.search(text)
        if not match and "\\\\" in pattern.pattern:
            match = re.search(pattern.pattern.replace("\\\\", "\\"), text, re.IGNORECASE)
        if match:
            hits.append((rule_id, match.group(0)))
    return hits


def _bare_agreement(text: str) -> bool:
    normalized = re.sub(r"[^\w\s']", "", text.lower()).strip()
    return len(re.findall(r"\b[\w']+\b", normalized)) < 6 and normalized in _BARE_AGREEMENTS


def _bare_polar_answer(text: str) -> bool:
    normalized = re.sub(r"[^\w\s']", "", text.lower()).strip()
    return normalized in _BARE_POLAR_ANSWERS


def _nearest_question(
    session: Session,
    utterance: Utterance,
    questions: list[QuestionAnalysis],
) -> QuestionAnalysis | None:
    """Return only an adjacent prior question, not an indefinitely stale one."""
    prior = [question for question in questions if question.start_ms <= utterance.start_ms]
    question = max(prior, key=lambda item: (item.start_ms, item.end_ms), default=None)
    if question is None:
        return None
    ordered = sorted(
        session.utterances,
        key=lambda item: (item.start_ms, item.end_ms, item.utterance_id),
    )
    positions = {item.utterance_id: index for index, item in enumerate(ordered)}
    question_index = positions.get(question.utterance_id)
    response_index = positions.get(utterance.utterance_id)
    if (
        question_index is None
        or response_index is None
        or question_index >= response_index
    ):
        return None
    return question if response_index == question_index + 1 else None


def classify(
    session: Session, cfg: EngineConfig, questions: list[QuestionAnalysis]
) -> list[SubjectResponse]:
    """Classify subject turns and associate each with an adjacent earlier question.

    Response latency is recorded as provenance but is explicitly retained only as a
    ``RESEARCH_ONLY`` input for any later derived metric.
    """
    responses: list[SubjectResponse] = []
    utterance_by_id = {utterance.utterance_id: utterance for utterance in session.utterances}
    for utterance in sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms)):
        if not _subject(session, utterance):
            continue
        question = _nearest_question(session, utterance, questions)
        labels: list[SubjectResponseLabel] = []
        rule_ids: list[str] = []
        matched: list[str] = []
        for label in SubjectResponseLabel:
            if label in {
                SubjectResponseLabel.DIRECT_ANSWER,
                SubjectResponseLabel.FREE_NARRATIVE,
                SubjectResponseLabel.ACQUIESCENCE,
                SubjectResponseLabel.NONRESPONSIVE,
            }:
                continue
            hits = _rule_hits(cfg, label, utterance.text)
            if hits:
                labels.append(label)
                rule_ids.extend(rule_id for rule_id, _ in hits)
                matched.extend(span for _, span in hits)

        word_count = len(re.findall(r"\b[\w']+\b", utterance.text))
        if question and _bare_agreement(utterance.text) and any(
            qtype in _PRESSURE_QUESTION_TYPES for qtype in question.question_types
        ):
            labels.append(SubjectResponseLabel.ACQUIESCENCE)
            rule_ids.append("S-AQ-1")
            matched.append(utterance.text)
        # A qualified agreement after a leading/assumptive prompt is not a bare
        # agreement, but is still a reportable acquiescence sequence label.
        if question and SubjectResponseLabel.QUALIFIED_AGREEMENT in labels and any(
            qtype in _PRESSURE_QUESTION_TYPES for qtype in question.question_types
        ):
            labels.append(SubjectResponseLabel.ACQUIESCENCE)
            rule_ids.append("S-AQ-2")
            matched.append(utterance.text)

        if question:
            question_words = content_words(utterance_by_id[question.utterance_id].text)
            answer_words = content_words(utterance.text)
            if (
                len(question_words) >= 3
                and not (set(question_words) & set(answer_words))
                and not _bare_polar_answer(utterance.text)
                and not (_RESPONSIVE_WITHOUT_LEXICAL_OVERLAP & set(labels))
            ):
                labels.append(SubjectResponseLabel.NONRESPONSIVE)
                rule_ids.append("S-NR-1")
                matched.append(utterance.text)
            responds_to_open = any(
                qtype in {
                    QuestionType.OPEN_INVITATION,
                    QuestionType.OPEN_PROBE,
                }
                for qtype in question.question_types
            )
            if not responds_to_open:
                question_text = utterance_by_id[question.utterance_id].text
                responds_to_open = bool(
                    any(pattern.search(question_text)
                        for _, pattern in cfg.compiled("interviewer_acts").get("OPEN_ACCOUNT_REQUEST", []))
                )
            if (
                word_count >= 60
                or utterance.duration_ms >= 20_000
            ) and (
                responds_to_open
                or any(
                    qtype is QuestionType.SPECIFIC_OPEN for qtype in question.question_types
                )
            ):
                labels.append(SubjectResponseLabel.FREE_NARRATIVE)
                rule_ids.append("S-FN-1")
                matched.append(utterance.text)

        if not labels:
            labels.append(SubjectResponseLabel.DIRECT_ANSWER)
            rule_ids.append("S-DA-1")
            matched.append(utterance.text)

        latency: int | None = None
        notes: list[str] = []
        if question:
            latency = utterance.start_ms - question.end_ms
            if latency < 0:
                latency = 0
                notes.append("Overlapping turn; response latency recorded as 0 ms.")
        responses.append(
            SubjectResponse(
                utterance_id=utterance.utterance_id,
                start_ms=utterance.start_ms,
                end_ms=utterance.end_ms,
                verbatim_quote=utterance.text,
                matched_text=" | ".join(dict.fromkeys(matched)) or utterance.text,
                rule_id="|".join(dict.fromkeys(rule_ids)),
                detector="rule:subject_responses",
                confidence=1.0,
                evidence_tier=EvidenceTier.OBSERVATION,
                audio_verified=utterance.audio_verified,
                notes=notes,
                labels=list(dict.fromkeys(labels)),
                responds_to_utterance_id=question.utterance_id if question else None,
                answer_attribution_confidence=(
                    0.5
                    if question and QuestionType.MULTIPLE_QUESTION in question.question_types
                    else 1.0
                ),
                response_latency_ms=latency,
            )
        )
    return responses
