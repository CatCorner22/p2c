"""Route observations into independent A/B/C findings (Basis: taxonomy red_flags)."""
from __future__ import annotations

from p2c.models import (
    CoercionObservationLabel,
    CollisionOutcome,
    DiscrepancyKind,
    EvidenceTier,
    Finding,
    FindingStrength,
    InterviewerActLabel,
    QuestionType,
    RedFlagPriority,
    SubjectResponseLabel,
)


def _not_assessable(result, utterance_id: str = "") -> bool:
    g1 = result.gate("verbatim_reconciliation")
    return bool(
        result.session.plaud.auto_polish_suspected
        or (g1 and g1.blocked and any(
            d.utterance_id == utterance_id and d.is_critical for d in result.discrepancies
        ))
    )


def _strength(audio: bool, *, factual=False, authenticated=False, blocked=False):
    if blocked:
        return FindingStrength.NOT_ASSESSABLE
    if factual and audio and authenticated:
        return FindingStrength.ESTABLISHED
    return FindingStrength.SUPPORTED if audio else FindingStrength.AMBIGUOUS


def _finding(
    track, title, priority, summary, item=None, *, factual=False, authenticated=False,
    alternative="", verification="", basis=None, result=None, quote=None, timestamp=None,
    utterance_id=None, claim_id=None, fact_id=None, annotation_ids=None, audio_verified=None,
):
    """Build a finding while preserving the source identifier used for deduplication."""
    source_utterance = utterance_id if utterance_id is not None else getattr(item, "utterance_id", "")
    source_quote = quote if quote is not None else (
        getattr(item, "verbatim_quote", getattr(item, "text", "")) if item else ""
    )
    source_timestamp = timestamp if timestamp is not None else (getattr(item, "start_ms", None) if item else None)
    source_audio = (
        bool(audio_verified) if audio_verified is not None
        else bool(getattr(item, "audio_verified", False)) if item else False
    )
    ids = list(annotation_ids or [])
    if not ids and item and getattr(item, "annotation_id", ""):
        ids.append(item.annotation_id)
    return Finding(
        track=track, title=title, priority=priority, summary=summary,
        strength=_strength(
            source_audio, factual=factual, authenticated=authenticated,
            blocked=_not_assessable(result, source_utterance) if result else False,
        ),
        evidence_tier=getattr(item, "evidence_tier", EvidenceTier.INFERENCE) if item else EvidenceTier.INFERENCE,
        verbatim_quote=source_quote, timestamp_ms=source_timestamp,
        utterance_ids=[source_utterance] if source_utterance else [],
        claim_ids=[claim_id] if claim_id else [], fact_ids=[fact_id] if fact_id else [],
        annotation_ids=ids,
        alternative_interpretation=alternative or _default_alternative(title),
        verification_required=verification or "Verify the source record and surrounding context.",
        audio_verified=source_audio, detector=getattr(item, "detector", "rule") if item else "rule:router",
        rule_id=getattr(item, "rule_id", None) if item else None,
        research_basis=[basis] if basis else [],
    )


#: Default benign readings, applied when a caller supplies no explicit alternative.
#: Every finding must carry one: a report that offers no competing reading of the same
#: words invites the reader to treat an observation as a conclusion (Basis: no-demeanor-inference).
_DEFAULT_ALTERNATIVES: tuple[tuple[str, str], ...] = (
    ("negation discrepancy", "Automatic transcription may have dropped or added the negation; the original audio governs."),
    ("number discrepancy", "Automatic transcription may have misheard the figure; the original audio and the underlying record govern."),
    ("discrepancy", "The divergence may be a transcription artifact rather than a difference in what was said."),
    ("hallucination", "The span may be a transcription artifact rather than speech; verify against audio before treating it as words spoken."),
    ("denial interruption", "The overlap may be an ordinary conversational collision rather than a suppression of the denial."),
    ("post-confrontation", "The response may be an independent recollection whose timing is coincidental."),
    ("interviewer-originated", "The subject may have known the fact independently and simply had no earlier occasion to state it."),
    ("account change", "The statements may address different questions, time frames, or topics rather than conflicting."),
    ("evidence contradiction", "The claim and the exhibit may describe different transactions, or the exhibit may be incomplete."),
    ("unexamined", "A corroborating or contradicting record may exist but was not produced or authenticated."),
    ("minimization", "The language may be ordinary rapport or de-escalation rather than a consequence-framing tactic."),
    ("maximization", "The language may be an accurate explanation of process consequences rather than pressure."),
    ("leading question", "Leading form may reflect efficient summarizing of already-established facts."),
    ("question stacking", "Stacked questions may reflect conversational pace rather than technique."),
    ("interruption rate", "A high overlap rate may reflect speaking style or poor audio conditions."),
    ("closed question", "Closed questioning may be appropriate at a confirmatory stage of the interview."),
    ("topic", "Topic movement may follow the subject's own answers rather than a deliberate churn."),
    ("verifiability", "Verification may have been pursued outside the recorded session."),
    ("policy mismatch", "The required event may be documented outside this recording."),
    ("premature escalation", "A prior off-record or omitted preparatory exchange may exist."),
)


def _default_alternative(title: str) -> str:
    lowered = title.lower()
    for needle, text in _DEFAULT_ALTERNATIVES:
        if needle in lowered:
            return text
    return "Consider a benign reading of the same span before drawing any conclusion from it."


def _source_key(finding: Finding) -> tuple[str, str]:
    """Return a typed source key so different claims/facts can never collapse."""
    if finding.claim_ids:
        return "claim", finding.claim_ids[0]
    if finding.fact_ids:
        return "fact", finding.fact_ids[0]
    if finding.utterance_ids:
        return "utterance", finding.utterance_ids[0]
    return "none", ""


def _deduplicate(findings: list[Finding]) -> list[Finding]:
    """Collapse duplicate annotations only when they identify the same source record."""
    grouped: dict[tuple[str, str, str, str, int | None], list[Finding]] = {}
    for finding in findings:
        source_kind, source_id = _source_key(finding)
        key = (finding.track, finding.title, source_kind, source_id, finding.timestamp_ms)
        grouped.setdefault(key, []).append(finding)

    collapsed: list[Finding] = []
    for items in grouped.values():
        primary = items[0]
        annotations = list(dict.fromkeys(
            annotation_id for item in items for annotation_id in item.annotation_ids if annotation_id
        ))
        primary.annotation_ids = annotations
        primary.utterance_ids = list(dict.fromkeys(
            source_id for item in items for source_id in item.utterance_ids if source_id
        ))
        primary.claim_ids = list(dict.fromkeys(
            source_id for item in items for source_id in item.claim_ids if source_id
        ))
        primary.fact_ids = list(dict.fromkeys(
            source_id for item in items for source_id in item.fact_ids if source_id
        ))
        if not primary.verbatim_quote:
            primary.verbatim_quote = next((item.verbatim_quote for item in items if item.verbatim_quote), "")
        rendered_ids = ", ".join(f"`{value}`" for value in annotations) or "none recorded"
        primary.summary = (
            f"{primary.summary.rstrip()} Occurrence count: {len(items)}. "
            f"Contributing annotation_ids: {rendered_ids}."
        )
        collapsed.append(primary)
    return collapsed


def _metric_value(result, name: str):
    metric = result.metric(name)
    return metric.value if metric else None


def _first_act(result, label):
    return next((act for act in result.interviewer_acts if label in act.labels), None)


def _first_question(result, label):
    return next((question for question in result.questions if label in question.question_types), None)


def _moderate(findings, result, title, value, threshold, item, *, comparator="exceeds"):
    """Route a thresholded pattern with the required non-conclusory caveat."""
    if item is None:
        item = next((
            utterance for utterance in result.session.utterances
            if result.session.role_of(utterance.speaker_cluster).value in {"interviewer", "second_interviewer"}
        ), None)
    findings.append(_finding(
        "B", title, RedFlagPriority.MODERATE_INTERACTIONAL,
        f"{title} metric {value:.3f} vs threshold {threshold:.3f} ({comparator}). "
        "Pattern observation, not a misconduct conclusion.",
        item, verification="Review the complete interaction pattern and source context.",
        basis="question-quality-taxonomy", result=result,
    ))


def _policy_anchor(result, cfg, mismatch):
    """Return the first record anchor or a deliberately labeled absence observation."""
    requirement = next((
        item for item in (cfg.policy_pack or {}).get("requirements", [])
        if isinstance(item, dict) and str(item.get("id")) == mismatch.requirement_id
    ), {})
    if "forbid_coercion_observation" in requirement:
        forbidden = requirement["forbid_coercion_observation"]
        forbidden = forbidden if isinstance(forbidden, list) else [forbidden]
        item = next((
            observation for observation in result.coercion_observations
            if any(label.value in forbidden for label in observation.labels)
        ), None)
        if item:
            return {"item": item}
    if "forbid_interviewer_act" in requirement:
        forbidden = requirement["forbid_interviewer_act"]
        forbidden = forbidden if isinstance(forbidden, list) else [forbidden]
        item = next((
            act for act in result.interviewer_acts
            if any(label.value in forbidden for label in act.labels)
        ), None)
        if item:
            return {"item": item}
    if "expect_open_account_before_accusatorial" in requirement:
        item = next((
            act for act in result.interviewer_acts
            if act.start_ms == result.escalation.first_accusatorial_ms
            and {InterviewerActLabel.ACCUSATION, InterviewerActLabel.GUILT_ASSERTION,
                 InterviewerActLabel.MAXIMIZATION} & set(act.labels)
        ), None)
        if item:
            return {"item": item}
    if "expect_process_flag" in requirement:
        expected = str(requirement["expect_process_flag"])
        item = next((
            event for event in result.process_events
            if any(flag.value == expected for flag in event.flags)
        ), None)
        if item:
            # A matching event can still violate a configured timing clause.  Preserve
            # that event as the review anchor rather than representing it as absent.
            return {"item": item}
        return {
            "quote": "Absence observation — no matching statement located in the record.",
            "timestamp": None, "utterance_id": "", "audio_verified": False,
        }
    if requirement.get("manual_attestation"):
        return {
            "quote": "Requires reviewer attestation — not derivable from the record.",
            "timestamp": None, "utterance_id": "", "audio_verified": False,
        }
    return {}


def _policy_priority(cfg, mismatch):
    """Map configured policy severity to the closest reportable finding priority."""
    requirement = next((
        item for item in (cfg.policy_pack or {}).get("requirements", [])
        if isinstance(item, dict) and str(item.get("id")) == mismatch.requirement_id
    ), {})
    severity = str(requirement.get("severity", "high")).strip().casefold()
    return {
        "critical": RedFlagPriority.CRITICAL_PROCESS,
        "high": RedFlagPriority.HIGH_INVESTIGATIVE,
        "medium": RedFlagPriority.MODERATE_INTERACTIONAL,
        # RESEARCH_ONLY is reserved for weak-basis features excluded from red-flag
        # surfaces, so a low-severity observed policy mismatch remains reportable.
        "low": RedFlagPriority.MODERATE_INTERACTIONAL,
    }.get(severity, RedFlagPriority.HIGH_INVESTIGATIVE)


def route(result, cfg) -> list[Finding]:
    """Create reportable findings without routing research-only metrics as red flags."""
    findings: list[Finding] = []
    critical_kinds = {
        DiscrepancyKind.NEGATION, DiscrepancyKind.NUMBER, DiscrepancyKind.MONEY,
        DiscrepancyKind.DATE_TIME, DiscrepancyKind.NAME_ENTITY,
        DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE,
    }
    for discrepancy in result.discrepancies:
        if discrepancy.kind in critical_kinds:
            title = (
                "Hallucination candidate"
                if discrepancy.kind is DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE
                else f"Critical transcript {discrepancy.kind.value.lower()} discrepancy"
            )
            findings.append(_finding(
                "A", title, RedFlagPriority.CRITICAL_FACTUAL_INTEGRITY,
                "Transcript comparison requires audio verification before the span is used substantively.",
                discrepancy, verification="Compare both text layers against original audio.",
                basis="asr-error-modes", result=result,
            ))
    critical_process = {
        CoercionObservationLabel.EXPLICIT_THREAT, CoercionObservationLabel.EXPLICIT_PROMISE,
        CoercionObservationLabel.JOB_LOSS_THREAT, CoercionObservationLabel.LAW_ENFORCEMENT_REFERRAL_THREAT,
        CoercionObservationLabel.FAMILY_THIRD_PARTY_THREAT,
        CoercionObservationLabel.REPRESENTATION_REQUEST_UNHONORED,
        CoercionObservationLabel.BREAK_REQUEST_DENIED, CoercionObservationLabel.EXIT_REQUEST_UNHONORED,
        CoercionObservationLabel.DEPRIVATION_REFERENCE,
    }
    for item in result.coercion_observations:
        for label in item.labels:
            priority = RedFlagPriority.CRITICAL_PROCESS if label in critical_process else RedFlagPriority.HIGH_INVESTIGATIVE
            findings.append(_finding(
                "B", label.value.replace("_", " ").title(), priority,
                "Observable language or timing event requiring human process review.", item,
                alternative="The surrounding exchange may supply procedural context not captured by the rule match.",
                verification="Review the complete audio context and any process documentation.",
                basis="coercion-observations", result=result,
            ))
    if result.escalation.premature_escalation:
        escalation_anchor = next((
            act for act in result.interviewer_acts
            if act.start_ms == result.escalation.first_accusatorial_ms
            and {InterviewerActLabel.ACCUSATION, InterviewerActLabel.GUILT_ASSERTION,
                 InterviewerActLabel.MAXIMIZATION} & set(act.labels)
        ), None)
        findings.append(_finding(
            "B", "Premature escalation", RedFlagPriority.HIGH_INVESTIGATIVE,
            "Accusatorial acts occurred before an open-account request or evidence disclosure.",
            escalation_anchor,
            alternative="A prior off-record or omitted preparatory exchange may exist.",
            verification="Review the complete session chronology and investigative record.",
            basis="escalation-ladder", result=result,
        ))
    for mismatch in result.policy_mismatches:
        anchor = _policy_anchor(result, cfg, mismatch)
        findings.append(_finding(
            "B", f"Policy mismatch: {mismatch.requirement_id}", _policy_priority(cfg, mismatch),
            mismatch.message, alternative="The required event may be documented outside this recording.",
            verification="Review the configured policy and supporting documentation.",
            basis="process-events", result=result, **anchor,
        ))

    # High-investigative sequence observations.  These describe source timing, never the
    # truth or voluntariness of the subject's statement.
    for act in result.interviewer_acts:
        if InterviewerActLabel.DENIAL_INTERRUPTION in act.labels:
            findings.append(_finding(
                "B", "Denial interruption", RedFlagPriority.HIGH_INVESTIGATIVE,
                "An interviewer turn began during a subject response coded as a denial.",
                act, verification="Review the overlap timing and surrounding audio.",
                basis="denial-handling", result=result,
            ))
    trigger_by_id = {act.annotation_id: act for act in result.interviewer_acts}
    for response in result.subject_responses:
        qualifying = [
            label for label in response.labels
            if label in {
                SubjectResponseLabel.ADMISSION, SubjectResponseLabel.QUALIFIED_AGREEMENT,
                SubjectResponseLabel.ACQUIESCENCE,
            }
        ]
        if not qualifying or not response.within_contamination_window:
            continue
        triggers = [
            trigger_by_id[identifier] for identifier in response.contamination_window_trigger_ids
            if identifier in trigger_by_id
        ]
        trigger = max(triggers, key=lambda act: act.end_ms, default=None)
        if trigger:
            elapsed = max(0, response.start_ms - trigger.end_ms)
            trigger_text = f"{trigger.utterance_id} at {trigger.start_ms} ms; elapsed {elapsed} ms"
        else:
            trigger_text = "the recorded triggering confrontation; elapsed time unavailable"
        findings.append(_finding(
            "B", "Post-confrontation admission", RedFlagPriority.HIGH_INVESTIGATIVE,
            f"Response labeled {' / '.join(label.value for label in qualifying)} falls within the configured contamination window after "
            f"{trigger_text}. This is a sequence observation and not a finding that the statement is false.",
            response, verification="Review the triggering confrontation and the complete response sequence.",
            basis="contamination-adoption", result=result,
        ))
    account_conflict = _metric_value(result, "within_account_conflict")
    if account_conflict and account_conflict > 0:
        claim = next((claim for claim in result.claims if "not" in claim.text.casefold() or "never" in claim.text.casefold()), None)
        utterance = result.session.utterance(claim.source_utterance_ids[0]) if claim and claim.source_utterance_ids else None
        findings.append(_finding(
            "C", "Account change", RedFlagPriority.HIGH_INVESTIGATIVE,
            f"Within-account conflict metric {account_conflict} exceeds zero. This identifies statements for review, not falsity.",
            quote=claim.text if claim else "", timestamp=claim.start_ms if claim else None,
            utterance_id=utterance.utterance_id if utterance else "", audio_verified=utterance.audio_verified if utterance else False,
            verification="Compare the identified statements and source chronology.", basis="statement-evidence-consistency",
            result=result, claim_id=claim.claim_id if claim else None,
        ))

    # Moderate interaction patterns are explicitly not misconduct conclusions.
    igi = result.metric("information_gathering_index")
    components = igi.components if igi else {}
    leading = float(components.get("leading_rate", 0.0))
    leading_threshold = float(cfg.thresholds["leading_question_density_flag"])
    if leading > leading_threshold:
        _moderate(findings, result, "Leading question density", leading, leading_threshold,
                  _first_question(result, QuestionType.LEADING))
    stacking = float(components.get("stacking_rate", 0.0))
    stacking_threshold = float(cfg.thresholds["stacking_rate_flag"])
    if stacking > stacking_threshold:
        _moderate(findings, result, "Question stacking", stacking, stacking_threshold,
                  _first_question(result, QuestionType.MULTIPLE_QUESTION))
    subject_turns = max(1, len(result.subject_responses))
    interruption_rate = float(_metric_value(result, "interviewer_interruptions") or 0) / subject_turns * 10
    interruption_threshold = float(cfg.thresholds["interruption_rate_flag"])
    if interruption_rate > interruption_threshold:
        _moderate(findings, result, "High interruption rate", interruption_rate, interruption_threshold,
                  _first_act(result, InterviewerActLabel.DENIAL_INTERRUPTION))
    closed_types = {QuestionType.YES_NO, QuestionType.CLOSED_FACTUAL, QuestionType.FORCED_CHOICE}
    closed_dominance = (
        sum(bool(closed_types & set(question.question_types)) for question in result.questions) / len(result.questions)
        if result.questions else 0.0
    )
    closed_threshold = float(cfg.thresholds["closed_question_dominance_flag"])
    if closed_dominance > closed_threshold:
        _moderate(findings, result, "Closed question dominance", closed_dominance, closed_threshold,
                  next((question for question in result.questions if closed_types & set(question.question_types)), None))
    interviewer_turns = [
        utterance for utterance in result.session.utterances
        if result.session.role_of(utterance.speaker_cluster).value in {"interviewer", "second_interviewer"}
    ]
    topic_rate = sum(InterviewerActLabel.TOPIC_SHIFT in act.labels for act in result.interviewer_acts) / max(1, len(interviewer_turns))
    topic_threshold = float(cfg.thresholds["topic_churn_flag"])
    if topic_rate > topic_threshold:
        _moderate(findings, result, "Topic churn", topic_rate, topic_threshold,
                  _first_act(result, InterviewerActLabel.TOPIC_SHIFT))
    verifiability = float(components.get("verifiability_prompt_rate", 0.0))
    verifiability_floor = float(cfg.settings["verifiability_low_ratio"])
    if result.questions and verifiability < verifiability_floor:
        _moderate(findings, result, "Low verifiability prompting", verifiability, verifiability_floor,
                  _first_act(result, InterviewerActLabel.VERIFIABILITY_PROMPT), comparator="below minimum")
    for label, title in (
        (InterviewerActLabel.MINIMIZATION, "Minimization"),
        (InterviewerActLabel.MAXIMIZATION, "Maximization"),
    ):
        for act in result.interviewer_acts:
            if label in act.labels:
                findings.append(_finding(
                    "B", title, RedFlagPriority.MODERATE_INTERACTIONAL,
                    f"{title} language was observed. Pattern observation, not a misconduct conclusion.",
                    act, verification="Review the complete interaction pattern and source context.",
                    basis=label.value.casefold(), result=result,
                ))

    claim_by_id = {claim.claim_id: claim for claim in result.claims}
    exhibit_by = {exhibit.exhibit_id: exhibit for exhibit in result.exhibits}
    for link in result.evidence_links:
        claim = claim_by_id.get(link.claim_id)
        utterance = result.session.utterance(claim.source_utterance_ids[0]) if claim and claim.source_utterance_ids else None
        quote = claim.text if claim else ""
        timestamp = claim.start_ms if claim else None
        utterance_id = utterance.utterance_id if utterance else ""
        link_annotation = f"evidence_link:{link.claim_id}:{link.exhibit_id or 'none'}:{link.outcome.value}"
        if link.outcome is CollisionOutcome.CONTRADICTED:
            authenticated = bool(
                link.exhibit_id and exhibit_by.get(link.exhibit_id) and exhibit_by[link.exhibit_id].authenticated
            )
            findings.append(_finding(
                "C", "Evidence contradiction", RedFlagPriority.HIGH_INVESTIGATIVE, link.basis,
                factual=True, authenticated=authenticated,
                verification="Inspect the authenticated exhibit and claim wording.",
                basis="statement-evidence-consistency", result=result, quote=quote, timestamp=timestamp,
                utterance_id=utterance_id, claim_id=link.claim_id, annotation_ids=[link_annotation],
                audio_verified=utterance.audio_verified if utterance else False,
            ))
        elif link.outcome is CollisionOutcome.UNEXAMINED:
            findings.append(_finding(
                "C", "Unexamined evidence", RedFlagPriority.HIGH_INVESTIGATIVE, link.basis,
                verification="Obtain/authenticate a relevant record before drawing factual conclusions.",
                basis="statement-evidence-consistency", result=result, quote=quote, timestamp=timestamp,
                utterance_id=utterance_id, claim_id=link.claim_id, annotation_ids=[link_annotation],
                audio_verified=utterance.audio_verified if utterance else False,
            ))
    for fact in result.facts:
        if fact.interviewer_originated:
            utterance = result.session.utterance(fact.first_appearance_utterance_id or "")
            findings.append(_finding(
                "C", "Interviewer-originated fact", RedFlagPriority.HIGH_INVESTIGATIVE, fact.assessment,
                verification="Compare the first interviewer mention with the subject's later wording.",
                basis="fact-provenance", result=result,
                quote=utterance.text if utterance else fact.statement,
                timestamp=fact.first_appearance_ms, utterance_id=fact.first_appearance_utterance_id or "",
                fact_id=fact.fact_id, annotation_ids=[f"fact:{fact.fact_id}"],
                audio_verified=utterance.audio_verified if utterance else False,
            ))
    return _deduplicate(findings)
