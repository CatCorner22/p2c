"""Fact provenance graph builder (Basis: fact-provenance)."""
from __future__ import annotations
from p2c.config import EngineConfig
from p2c.models import FactNode, GateCheck, GateResult, GateStatus, InterviewerActLabel, QuestionAnalysis, QuestionType, Session, SpeakerRole, Utterance
from p2c.util import token_set_similarity

_INTERVIEWER = {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}

def _substantive(proposition: str) -> bool:
    # Claims has already applied this filter, but retain it here so direct build() callers
    # cannot turn a greeting or interrogative into a fact node.
    from p2c.claims import _is_substantive
    return _is_substantive(proposition)

def _record_anchors(text: str) -> set[str]:
    """Return named record/system anchors for narrowly scoped provenance matching."""
    anchors = {"log", "ledger", "system", "record", "records", "audit", "drawer", "deposit"}
    return {clean for token in text.casefold().replace(".", " ").split()
            if (clean := token.strip(" ,?!:;")) in anchors}

def _form(utterance_id: str, role: SpeakerRole, questions: dict[str, QuestionAnalysis], acts: dict[str, object]) -> str:
    if role is SpeakerRole.SUBJECT:
        return "free_narrative" if False else "direct_answer"
    question = questions.get(utterance_id)
    if question:
        if QuestionType.LEADING in question.question_types: return "leading_question"
        if QuestionType.ASSUMPTIVE in question.question_types: return "assumptive_question"
    act = acts.get(utterance_id)
    labels = set(getattr(act, "labels", []))
    if InterviewerActLabel.EVIDENCE_DISCLOSURE in labels: return "evidence_disclosure"
    if InterviewerActLabel.ACCUSATION in labels or InterviewerActLabel.GUILT_ASSERTION in labels: return "accusation"
    return "direct_answer"

def build(session: Session, cfg: EngineConfig, claims, questions, acts, responses) -> tuple[GateResult, list[FactNode]]:
    """Build one neutral provenance node per atomic proposition.

    First appearance uses configured content-word similarity across all utterances; a
    resulting interviewer-originated flag is sequence information only.
    """
    threshold = float(cfg.settings["wording_similarity_threshold"])
    ordered = sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms))
    q_by = {q.utterance_id: q for q in questions}; a_by = {a.utterance_id: a for a in acts}
    response_by = {r.utterance_id: r for r in responses}
    facts: list[FactNode] = []
    for claim in claims:
        for proposition in claim.atomic_propositions:
            if not _substantive(proposition):
                continue
            anchors = _record_anchors(proposition)
            matches: list[Utterance] = [u for u in ordered if token_set_similarity(proposition, u.text) >= threshold
                       or bool(anchors and anchors & _record_anchors(u.text))]
            if not matches:
                source = session.utterance(claim.source_utterance_ids[0]) if claim.source_utterance_ids else None
                matches = [source] if source is not None else []
            first = min(matches, key=lambda u: (u.start_ms, u.end_ms))
            subject_mentions = [u for u in matches if session.role_of(u.speaker_cluster) is SpeakerRole.SUBJECT]
            first_subject = min(subject_mentions, key=lambda u: (u.start_ms, u.end_ms), default=None)
            interviewer_mentions = [u for u in matches if session.role_of(u.speaker_cluster) in _INTERVIEWER]
            first_interviewer = min(interviewer_mentions, key=lambda u: (u.start_ms, u.end_ms), default=None)
            prior_free = bool(first_subject and any(
                session.role_of(u.speaker_cluster) is SpeakerRole.SUBJECT and u.start_ms < (first_interviewer.start_ms if first_interviewer else 10**30)
                and response_by.get(u.utterance_id) and any(label.value == "FREE_NARRATIVE" for label in response_by[u.utterance_id].labels)
                and token_set_similarity(proposition, u.text) >= threshold for u in ordered))
            similarity = token_set_similarity(proposition, first_interviewer.text) if first_interviewer else None
            # A named system/record can be the entire fact supplied by an interviewer
            # (for example, "the log").  Treat an exact anchor as a narrowly bounded
            # content-word comparison rather than discarding it because surrounding
            # wording differs.
            if first_interviewer and (similarity or 0.0) < threshold:
                subject_anchors, interviewer_anchors = _record_anchors(proposition), _record_anchors(first_interviewer.text)
                if subject_anchors and subject_anchors & interviewer_anchors:
                    similarity = max(similarity or 0.0, token_set_similarity(
                        " ".join(sorted(subject_anchors & interviewer_anchors)),
                        " ".join(sorted(subject_anchors & interviewer_anchors)),
                    ))
            originated = bool(first_interviewer and (not first_subject or first_interviewer.start_ms < first_subject.start_ms) and similarity is not None and similarity >= threshold)
            form = _form(first.utterance_id, session.role_of(first.speaker_cluster), q_by, a_by)
            if first_subject and response_by.get(first_subject.utterance_id) and any(x.value == "FREE_NARRATIVE" for x in response_by[first_subject.utterance_id].labels):
                subject_form = "free_narrative"
            else: subject_form = "direct_answer"
            assessment = (f"Fact first introduced by the {'interviewer' if session.role_of(first.speaker_cluster) in _INTERVIEWER else 'subject'} at [{first.start_ms}] as a {form}; "
                          f"subject {'first stated it at [' + str(first_subject.start_ms) + ']' if first_subject else 'did not state a matching proposition'}"
                          + (f" and reproduced closely similar wording at [{first_subject.start_ms}]." if originated and first_subject else ".")
                          + " This is a sequence observation and does not indicate the fact is false.")
            facts.append(FactNode(statement=proposition, first_appearance_cluster=first.speaker_cluster,
                                  first_appearance_ms=first.start_ms, first_appearance_utterance_id=first.utterance_id,
                                  first_appearance_form=form, subject_first_statement_ms=first_subject.start_ms if first_subject else None,
                                  subject_first_statement_utterance_id=first_subject.utterance_id if first_subject else None,
                                  present_in_prior_free_narrative=prior_free, wording_similarity_to_interviewer=similarity,
                                  interviewer_originated=originated, assessment=assessment,
                                  notes=[f"subject_first_form={subject_form}"]))
    facts.sort(key=lambda fact: (not fact.interviewer_originated, fact.first_appearance_ms or 0, fact.fact_id))
    originated_count = sum(f.interviewer_originated for f in facts)
    gate = GateResult(gate_id="claims_provenance", status=GateStatus.PASS_WITH_WARNINGS if originated_count else GateStatus.PASS)
    gate.add(GateCheck("fact_provenance", True, f"Built {len(facts)} fact node(s); {originated_count} interviewer-originated by configured similarity."))
    if originated_count: gate.notes.append("Interviewer-originated flags are sequence observations, not truth findings.")
    return gate, facts
