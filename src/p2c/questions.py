"""Rule-first interviewer-question coding.

The detectors in this module implement the taxonomy's ``basis`` anchors,
including ``peace-free-recall``, ``question-quality-taxonomy``,
``leading-contamination``, ``presupposition``, and ``question-stacking``.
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
    Utterance,
)
from p2c.util import normalize_text, sentences, token_set_similarity

_INTERVIEWER_ROLES = {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
_QUESTION_START = re.compile(
    r"^\s*(?:who|what|where|when|why|how|which|did|do|does|is|are|was|were|"
    r"have|has|had|can|could|will|would|should|am|isn't|aren't|wasn't|weren't|"
    r"don't|doesn't|didn't|haven't|hasn't|hadn't)\b",
    re.IGNORECASE,
)
_YES_NO_START = re.compile(
    r"^\s*(?:did|do|does|is|are|was|were|have|has|had|can|could|will|would|"
    r"should|am|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|haven't|"
    r"hasn't|hadn't|can't|couldn't|won't|wouldn't|shouldn't)\b",
    re.IGNORECASE,
)
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does", "for",
    "from", "has", "have", "how", "i", "in", "is", "it", "of", "on", "or", "that",
    "the", "this", "to", "was", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your",
}
_LEMMA_LITE = {
    "took": "take", "taken": "take", "approved": "approve", "approving": "approve",
    "deleted": "delete", "deleting": "delete", "moved": "move", "moving": "move",
    "kept": "keep", "keeping": "keep", "knew": "know", "known": "know",
}


def _rule_hits(
    cfg: EngineConfig, section: str, label: str, text: str
) -> list[tuple[str, str]]:
    """Return taxonomy rule identifiers and matched spans for one label."""
    hits: list[tuple[str, str]] = []
    for rule_id, pattern in cfg.compiled(section).get(label, []):
        match = pattern.search(text)
        # Taxonomy YAML deliberately stores regex escapes visibly.  Accept an
        # over-escaped serialized pattern as the same configured regex.
        if not match and "\\\\" in pattern.pattern:
            match = re.search(pattern.pattern.replace("\\\\", "\\"), text, re.IGNORECASE)
        # The configured negative-tag pattern anchors at end-of-text; a terminal
        # punctuation mark is not propositional content, so preserve its intended
        # match on an otherwise identical interrogative span.
        if not match and label == QuestionType.NEGATIVE_TAG.value:
            match = pattern.search(text.rstrip().rstrip("?").rstrip())
        if match:
            hits.append((rule_id, match.group(0)))
    return hits


def _question_sentences(text: str) -> list[str]:
    """Find independently answerable question-like sentence spans."""
    # Plaud punctuation occasionally omits whitespace between independently
    # answerable questions (``Did you go?And why?``).  Insert only the missing
    # structural boundary; repeated punctuation such as ``Really??`` stays intact.
    separated = re.sub(r"(?<=\?)(?!\?)(?=\S)", " ", text)
    spans = [span.strip() for span in sentences(separated) if span.strip()]
    if not spans:
        spans = [text.strip()] if text.strip() else []
    return [span for span in spans if "?" in span or _QUESTION_START.search(span)]


def _proposition(text: str) -> str:
    """Return a stable, best-effort proposition core for repetition comparison."""
    core = text.strip().rstrip("?.! ")
    core = re.sub(r"^\s*(?:isn'?t it true (?:that )?|wouldn'?t you agree (?:that )?)", "", core,
                  flags=re.IGNORECASE)
    core = re.sub(r"^\s*(?:did|do|does|is|are|was|were|have|has|had|can|could|will|would|should)\s+",
                  "", core, flags=re.IGNORECASE)
    return core.strip() or text.strip()


def _normalized_proposition(text: str) -> str:
    """Normalize a proposition without making a semantic or truth inference."""
    tokens = re.findall(r"[a-z0-9']+", normalize_text(_proposition(text)))
    return " ".join(_LEMMA_LITE.get(token, token) for token in tokens if token not in _STOPWORDS)


def _information_slot(text: str) -> str | None:
    """Retain which requested-information slot a WH question asks for."""
    match = re.match(r"\s*(who|what|where|when|why|how|which)\b", text, re.IGNORECASE)
    return match.group(1).casefold() if match else None


def _independent_question_count(text: str) -> int:
    """Count sentence-level questions, retaining repeated punctuation as one question."""
    question_spans = _question_sentences(text)
    if question_spans:
        return len(question_spans)
    return text.count("?")


def _is_interviewer(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) in _INTERVIEWER_ROLES


def classify(session: Session, cfg: EngineConfig) -> list[QuestionAnalysis]:
    """Classify interviewer turns containing questions.

    The structural stacking detector follows the ``question-stacking`` basis.  The
    regex labels remain intentionally multilabel: a leading or assumptive question
    also retains ``YES_NO`` when its independent yes/no rule matches.
    """
    findings: list[QuestionAnalysis] = []
    prior_propositions: list[tuple[str, str | None]] = []
    for utterance in sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms)):
        if not _is_interviewer(session, utterance):
            continue
        text = utterance.text
        q_spans = _question_sentences(text)
        candidate_spans = q_spans or [text]
        labels: list[QuestionType] = []
        rule_ids: list[str] = []
        matched: list[str] = []
        for label in QuestionType:
            if label in {QuestionType.MULTIPLE_QUESTION, QuestionType.REPEATED_PROPOSITION}:
                continue
            hits = [
                hit
                for span in candidate_spans
                for hit in _rule_hits(cfg, "question_types", label.value, span)
            ]
            if hits:
                labels.append(label)
                rule_ids.extend(rule_id for rule_id, _ in hits)
                matched.extend(span for _, span in hits)
        if (
            QuestionType.YES_NO not in labels
            and any(_YES_NO_START.search(span) and span.rstrip().endswith("?") for span in candidate_spans)
        ):
            labels.append(QuestionType.YES_NO)
            rule_ids.append("Q-YN-STRUCT-1")
            matched.append(text)

        count = _independent_question_count(text)
        if count >= 2:
            labels.append(QuestionType.MULTIPLE_QUESTION)
            rules = cfg.rules("question_types", QuestionType.MULTIPLE_QUESTION.value)
            rule_ids.extend(str(rule.get("id", "Q-MQ-1")) for rule in rules[:1])
            matched.append(text)

        # A question mark is sufficient even when a taxonomy pattern has no hit;
        # taxonomy-matched invitations also remain questions without punctuation.
        if not q_spans and "?" not in text and not labels:
            continue

        proposition = _proposition(text)
        normalized = _normalized_proposition(text)
        information_slot = _information_slot(text)
        if normalized and any(
            information_slot == previous_slot
            and token_set_similarity(normalized, previous) >= cfg.settings["repetition_similarity_threshold"]
            for previous, previous_slot in prior_propositions
        ):
            labels.append(QuestionType.REPEATED_PROPOSITION)
            rule_ids.append("Q-RP-1")
            matched.append(proposition)
        if normalized:
            prior_propositions.append((normalized, information_slot))

        # Preserve one annotation per utterance, even for an unmatched plain question.
        correction_invited = False
        if QuestionType.SUMMARY_CHECKBACK in labels:
            for rule in cfg.rules("question_types", QuestionType.SUMMARY_CHECKBACK.value):
                invited = rule.get("correction_invited_pattern")
                if invited and re.search(str(invited), text, re.IGNORECASE):
                    correction_invited = True
                    break

        alternatives: list[str] = []
        if QuestionType.FORCED_CHOICE in labels:
            parts = re.split(r"\s+\bor\b\s+", text.rstrip("?"), flags=re.IGNORECASE)
            if len(parts) > 1:
                alternatives = [part.strip(" ,;:.") for part in parts if part.strip(" ,;:.")]

        introduced = proposition if (
            QuestionType.LEADING in labels or QuestionType.ASSUMPTIVE in labels
        ) else None
        findings.append(
            QuestionAnalysis(
                utterance_id=utterance.utterance_id,
                start_ms=utterance.start_ms,
                end_ms=utterance.end_ms,
                verbatim_quote=text,
                matched_text=" | ".join(dict.fromkeys(matched)) or text,
                rule_id="|".join(dict.fromkeys(rule_ids)) or "Q-UNCLASSIFIED",
                detector="rule:question_types",
                confidence=1.0,
                evidence_tier=EvidenceTier.OBSERVATION,
                audio_verified=utterance.audio_verified,
                question_types=labels,
                embedded_question_count=max(1, count),
                proposition_introduced=introduced,
                alternatives_supplied=alternatives,
                correction_explicitly_invited=correction_invited,
            )
        )
    return findings
