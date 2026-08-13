"""Subject-claim extraction (Basis: verifiability-approach).

This deterministic extractor preserves the speaker's wording, including negation and
conditional language, and supplies only record-navigation prompts rather than truth
inferences.
"""
from __future__ import annotations

import re
from p2c.config import EngineConfig
from p2c.models import Claim, InterviewerActLabel, Session, SpeakerRole, SubjectResponse, SubjectResponseLabel
from p2c.util import content_words, sentences

_ALLOWED = {SubjectResponseLabel.DENIAL, SubjectResponseLabel.ADMISSION, SubjectResponseLabel.DIRECT_ANSWER,
            SubjectResponseLabel.ELABORATION, SubjectResponseLabel.FREE_NARRATIVE,
            SubjectResponseLabel.RECORDS_NOT_MEMORY, SubjectResponseLabel.DO_NOT_REMEMBER,
            SubjectResponseLabel.QUALIFIED_AGREEMENT}
_AMOUNT = re.compile(r"(?:\$\s?\d[\d,]*(?:\.\d{1,2})?|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred|thousand|\d[\d,]*)\s+(?:dollars?|bucks)\b)", re.I)
_DATE = re.compile(r"\b(?:\d{1,2}(?:st|nd|rd|th)?|monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|june|july|august|september|october|november|december|yesterday|today|tomorrow|last\s+(?:week|month|year)|the\s+\w+teenth)\b", re.I)
_SYSTEM = re.compile(r"\b(?:system|log|ledger|records?|audit\s+log|software|database)\b", re.I)
_LOCATION = re.compile(r"\b(?:drawer\s*\d*|front desk|office|location|room|desk)\b", re.I)
_PERSON = re.compile(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?|nobody|someone|people|staff)\b")
_QUESTION_START = re.compile(
    r"^\s*(?:who|what|where|when|why|how|which|did|do|does|is|are|was|were|have|has|had|"
    r"can|could|will|would|should|am|isn't|aren't|wasn't|weren't|don't|doesn't|didn't)\b", re.I,
)
_BARE_ACK = re.compile(
    r"^\s*(?:okay|ok|yes|yeah|yep|right|sure|uh[\s-]?huh|mm[\s-]?hmm|if you say so|i guess so)\s*[.!]?\s*$",
    re.I,
)
_NEGATION = re.compile(r"\b(?:no|not|never|nothing|nobody|didn't|don't|cannot|can't|won't)\b", re.I)


def _atomic(text: str) -> list[str]:
    """Split at sentence and independent coordinating boundaries without rewriting text."""
    parts: list[str] = []
    for sentence in sentences(text) or [text.strip()]:
        # Keep conditional clauses intact: ``if ... and ...`` remains one proposition.
        chunks = re.split(r"\s*(?:;|\b(?:and|but)\b)\s*(?=(?:I|i|we|they|he|she|that|there|nobody|someone)\b)", sentence)
        parts.extend(chunk.strip(" ,") for chunk in chunks if chunk.strip(" ,"))
    return parts or [text.strip()]


def _details(proposition: str) -> tuple[list[str], list[str], list[str]]:
    verifiable: list[str] = []
    required: list[str] = []
    for value in _AMOUNT.findall(proposition):
        value = value if isinstance(value, str) else value[0]
        verifiable.append(value); required.append(f"payment/ledger record for {value}")
    for value in _DATE.findall(proposition):
        verifiable.append(value); required.append(f"day-sheet or log for {value}")
    for match in _SYSTEM.finditer(proposition):
        value = match.group(0); verifiable.append(value); required.append("audit log export")
    for match in _LOCATION.finditer(proposition):
        value = match.group(0); verifiable.append(value); required.append(f"location/access record for {value}")
    for match in _PERSON.finditer(proposition):
        value = match.group(0)
        if value.casefold() not in {"i", "if", "the", "that", "this", "okay"}:
            verifiable.append(value); required.append(f"statement from {value}")
    # No detected named anchor is a detail needing record navigation, not a defect.
    unverifiable = [] if verifiable else [proposition]
    return list(dict.fromkeys(verifiable)), list(dict.fromkeys(unverifiable)), list(dict.fromkeys(required))

def _is_substantive(proposition: str) -> bool:
    """Keep material propositions while preserving conditional and negative statements."""
    if proposition.rstrip().endswith("?") or _QUESTION_START.match(proposition) or _BARE_ACK.match(proposition):
        return False
    return (
        len(content_words(proposition)) >= 4
        or bool(re.search(r"\bif\b", proposition, re.I))
        or bool(_NEGATION.search(proposition))
    )

def extract(session: Session, cfg: EngineConfig, responses: list[SubjectResponse]) -> list[Claim]:
    """Extract atomic subject propositions with verification prompts.

    ``verification_attempted`` requires a content-overlapping interviewer verifiability
    prompt or evidence disclosure (Basis: verifiability-approach).
    """
    response_by_id = {item.utterance_id: item for item in responses}
    verifier_texts = [
        utterance.text for utterance in session.utterances
        if session.role_of(utterance.speaker_cluster) in {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
        and any(word in utterance.text.casefold() for word in ("record", "log", "verify", "confirm", "show", "evidence", "according"))
    ]
    claims: list[Claim] = []
    for utterance in sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms)):
        if session.role_of(utterance.speaker_cluster) is not SpeakerRole.SUBJECT:
            continue
        response = response_by_id.get(utterance.utterance_id)
        if not response or not (_ALLOWED & set(response.labels)):
            continue
        propositions = [proposition for proposition in _atomic(utterance.text) if _is_substantive(proposition)]
        if not propositions:
            continue
        details: list[str] = []; unverifiable: list[str] = []; required: list[str] = []
        for proposition in propositions:
            yes, no, needs = _details(proposition)
            details.extend(yes); unverifiable.extend(no); required.extend(needs)
        key_words = set(content_words(utterance.text))
        attempted = any(len(key_words & set(content_words(candidate))) >= 1 for candidate in verifier_texts) if key_words else False
        previous_interviewer = next((
            candidate for candidate in reversed(session.utterances[:session.utterances.index(utterance)])
            if session.role_of(candidate.speaker_cluster) in {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
        ), None)
        notes = ["Claim wording is preserved; extraction does not assess truth."]
        if previous_interviewer:
            # Preserve the spoken/Plaud wording for bounded collision context even when
            # a separate reference layer is selected for report quotations.
            notes.append(f"immediate_interviewer_context: {previous_interviewer.plaud_text}")
        claims.append(Claim(text=" ".join(propositions), atomic_propositions=propositions,
                            asserted_by_cluster=utterance.speaker_cluster,
                            source_utterance_ids=[utterance.utterance_id], start_ms=utterance.start_ms,
                            required_evidence=list(dict.fromkeys(required)),
                            verifiable_details=list(dict.fromkeys(details)),
                            unverifiable_details=list(dict.fromkeys(unverifiable)),
                            verification_attempted=attempted,
                            notes=notes))
    return claims
