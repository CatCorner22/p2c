"""G3 interviewer-act, observable-coercion, and process-event coding.

Rule ids and detector docstrings retain the taxonomy's research-basis anchors, notably
``repeated-suggestion``, ``strategic-silence``, ``rapid-topic-change``, and
``coercion-observations``.  The module reports observable words and timing only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any
import re

from p2c.config import EngineConfig
from p2c.models import (
    CoercionObservation,
    CoercionObservationLabel,
    EscalationTimeline,
    EvidenceTier,
    GateResult,
    InterviewerAct,
    InterviewerActLabel,
    InterviewPhase,
    PhaseSpan,
    ProcessEvent,
    ProcessFlagLabel,
    QuestionAnalysis,
    Session,
    SpeakerRole,
    SubjectResponse,
    SubjectResponseLabel,
    Utterance,
)
from p2c.util import content_words, normalize_text, token_set_similarity

_INTERVIEWER_ROLES = {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
_ACCUSATORIAL = {
    InterviewerActLabel.ACCUSATION,
    InterviewerActLabel.GUILT_ASSERTION,
    InterviewerActLabel.MAXIMIZATION,
}
_CONTAMINATION_TRIGGERS = _ACCUSATORIAL | {
    InterviewerActLabel.DENIAL_INTERRUPTION,
}
_LEMMA_LITE = {
    "took": "take", "taken": "take", "approved": "approve", "approving": "approve",
    "deleted": "delete", "deleting": "delete", "moved": "move", "moving": "move",
    "kept": "keep", "keeping": "keep", "knew": "know", "known": "know",
}


def _is_interviewer(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) in _INTERVIEWER_ROLES


def _find_hits(cfg: EngineConfig, section: str, label: str, text: str) -> list[tuple[str, str]]:
    """Run compiled taxonomy regexes without deriving intent beyond the match."""
    hits: list[tuple[str, str]] = []
    for rule_id, pattern in cfg.compiled(section).get(label, []):
        match = pattern.search(text)
        if not match and "\\\\" in pattern.pattern:
            match = re.search(pattern.pattern.replace("\\\\", "\\"), text, re.IGNORECASE)
        if match:
            hits.append((rule_id, match.group(0)))
    return hits


def _annotation(
    utterance: Utterance, labels: list[Any], rule_ids: list[str], matched: list[str],
    *, detector: str, tier: EvidenceTier = EvidenceTier.OBSERVATION,
) -> InterviewerAct:
    return InterviewerAct(
        utterance_id=utterance.utterance_id,
        start_ms=utterance.start_ms,
        end_ms=utterance.end_ms,
        verbatim_quote=utterance.text,
        matched_text=" | ".join(dict.fromkeys(matched)) or utterance.text,
        rule_id="|".join(dict.fromkeys(rule_ids)),
        detector=detector,
        confidence=1.0,
        evidence_tier=tier,
        audio_verified=utterance.audio_verified,
        labels=list(dict.fromkeys(labels)),
    )


def _coercion(
    utterance: Utterance, labels: list[CoercionObservationLabel], rule_ids: list[str],
    matched: list[str], *, detector: str = "rule:coercion_observations",
    tier: EvidenceTier = EvidenceTier.OBSERVATION,
) -> CoercionObservation:
    return CoercionObservation(
        utterance_id=utterance.utterance_id,
        start_ms=utterance.start_ms,
        end_ms=utterance.end_ms,
        verbatim_quote=utterance.text,
        quoted_span=" | ".join(dict.fromkeys(matched)) or utterance.text,
        matched_text=" | ".join(dict.fromkeys(matched)) or utterance.text,
        rule_id="|".join(dict.fromkeys(rule_ids)),
        detector=detector,
        confidence=1.0,
        evidence_tier=tier,
        audio_verified=utterance.audio_verified,
        labels=list(dict.fromkeys(labels)),
        requires_human_review=True,
    )


def _merge_act(
    acts: list[InterviewerAct], by_utterance: dict[str, InterviewerAct], utterance: Utterance,
    label: InterviewerActLabel, rule_id: str, matched: str, *,
    tier: EvidenceTier = EvidenceTier.MEASUREMENT, **fields: Any,
) -> InterviewerAct:
    """Append a structural label to its utterance's existing multilabel act."""
    act = by_utterance.get(utterance.utterance_id)
    if act is None:
        act = _annotation(utterance, [label], [rule_id], [matched], detector="structural:tactics", tier=tier)
        acts.append(act)
        by_utterance[utterance.utterance_id] = act
    else:
        if label not in act.labels:
            act.labels.append(label)
        ids = [part for part in (act.rule_id or "").split("|") if part]
        if rule_id not in ids:
            ids.append(rule_id)
            act.rule_id = "|".join(ids)
        if matched and matched not in (act.matched_text or ""):
            act.matched_text = f"{act.matched_text} | {matched}" if act.matched_text else matched
    for key, value in fields.items():
        setattr(act, key, value)
    return act


def _proposition(utterance: Utterance, question: QuestionAnalysis | None) -> str:
    """Use the question's core where available, otherwise compare substantive words."""
    raw = question.proposition_introduced if question and question.proposition_introduced else utterance.text
    words = [
        _LEMMA_LITE.get(word, word)
        for word in content_words(raw)
        if word not in {"tell", "explain", "describe"}
    ]
    return " ".join(words)


def _phase_for(
    utterance: Utterance, acts_at: list[InterviewerAct], duration_ms: int, *,
    has_open: bool, recent_accusatorial: bool, recent_assessment: bool,
) -> InterviewPhase:
    """Use a one-minute sliding act window to make phase assignment auditable."""
    if duration_ms and utterance.start_ms >= duration_ms * 0.90:
        return InterviewPhase.CLOSURE
    labels = {label for act in acts_at for label in act.labels}
    if labels & _ACCUSATORIAL or recent_accusatorial:
        return InterviewPhase.ADMISSION_SEEKING
    if labels & {InterviewerActLabel.EVIDENCE_DISCLOSURE, InterviewerActLabel.EVIDENCE_CHALLENGE} or recent_assessment:
        return InterviewPhase.ASSESSMENT
    if has_open or utterance.start_ms > 0:
        return InterviewPhase.INFORMATIONAL
    return InterviewPhase.INTRODUCTORY


def _phase_spans(acts: list[InterviewerAct], duration_ms: int) -> list[PhaseSpan]:
    """Coalesce temporal phase assignments into non-overlapping phase spans."""
    ordered = sorted(acts, key=lambda act: (act.start_ms, act.end_ms))
    if not ordered:
        return [PhaseSpan(InterviewPhase.INTRODUCTORY, 0, duration_ms, "sliding act density")]
    spans: list[PhaseSpan] = []
    current = ordered[0].phase or InterviewPhase.INTRODUCTORY
    start = 0
    for act in ordered[1:]:
        phase = act.phase or current
        if phase != current:
            spans.append(PhaseSpan(current, start, act.start_ms, "sliding act density"))
            current, start = phase, act.start_ms
    spans.append(PhaseSpan(current, start, duration_ms, "sliding act density"))
    return spans


def analyze(
    session: Session,
    cfg: EngineConfig,
    questions: list[QuestionAnalysis],
    responses: list[SubjectResponse],
    interaction: dict[str, Any],
) -> tuple[
    GateResult, list[InterviewerAct], list[CoercionObservation], list[ProcessEvent], EscalationTimeline
]:
    """Run G3 coding and mutate response contamination fields in place.

    Structural repetition follows ``repeated-suggestion``; contamination is a bounded
    post-confrontation timing flag, not an assessment of truth, voluntariness, or legality.
    """
    utterances = sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms))
    by_id = {utterance.utterance_id: utterance for utterance in utterances}
    question_by_id = {question.utterance_id: question for question in questions}
    response_by_id = {response.utterance_id: response for response in responses}
    acts: list[InterviewerAct] = []
    act_by_utt: dict[str, InterviewerAct] = {}
    coercion: list[CoercionObservation] = []
    process: list[ProcessEvent] = []

    # Regex acts, observables (interviewer speech), and process events (any on-record speaker).
    for utterance in utterances:
        if _is_interviewer(session, utterance):
            labels: list[InterviewerActLabel] = []
            ids: list[str] = []
            matched: list[str] = []
            for label in InterviewerActLabel:
                hits = _find_hits(cfg, "interviewer_acts", label.value, utterance.text)
                if hits:
                    labels.append(label)
                    ids.extend(rule_id for rule_id, _ in hits)
                    matched.extend(span for _, span in hits)
            if labels:
                act = _annotation(utterance, labels, ids, matched, detector="rule:interviewer_acts")
                acts.append(act)
                act_by_utt[utterance.utterance_id] = act

            c_labels: list[CoercionObservationLabel] = []
            c_ids: list[str] = []
            c_matched: list[str] = []
            for label in CoercionObservationLabel:
                # Structural labels are handled below. Break denial additionally needs context.
                if label in {
                    CoercionObservationLabel.EXIT_REQUEST_UNHONORED,
                    CoercionObservationLabel.REPRESENTATION_REQUEST_UNHONORED,
                    CoercionObservationLabel.REPEATED_PRESSURE_AFTER_DENIAL,
                    CoercionObservationLabel.EXTREME_DURATION,
                    CoercionObservationLabel.LATE_HOUR,
                }:
                    continue
                hits = _find_hits(cfg, "coercion_observations", label.value, utterance.text)
                if label is CoercionObservationLabel.BREAK_REQUEST_DENIED and hits:
                    previous = utterances[utterances.index(utterance) - 1] if utterances.index(utterance) else None
                    prior_response = response_by_id.get(previous.utterance_id) if previous else None
                    if not prior_response or SubjectResponseLabel.BREAK_REQUEST not in prior_response.labels:
                        hits = []
                if hits:
                    c_labels.append(label)
                    c_ids.extend(rule_id for rule_id, _ in hits)
                    c_matched.extend(span for _, span in hits)
            if c_labels:
                coercion.append(_coercion(utterance, c_labels, c_ids, c_matched))

        p_labels: list[ProcessFlagLabel] = []
        p_ids: list[str] = []
        p_matched: list[str] = []
        for label in ProcessFlagLabel:
            hits = _find_hits(cfg, "process_events", label.value, utterance.text)
            if hits:
                p_labels.append(label)
                p_ids.extend(rule_id for rule_id, _ in hits)
                p_matched.extend(span for _, span in hits)
        if p_labels:
            process.append(
                ProcessEvent(
                    utterance_id=utterance.utterance_id, start_ms=utterance.start_ms, end_ms=utterance.end_ms,
                    verbatim_quote=utterance.text, matched_text=" | ".join(dict.fromkeys(p_matched)),
                    rule_id="|".join(dict.fromkeys(p_ids)), detector="rule:process_events",
                    confidence=1.0, evidence_tier=EvidenceTier.OBSERVATION,
                    audio_verified=utterance.audio_verified, flags=list(dict.fromkeys(p_labels)),
                )
            )

    # Denial interruption.
    for event in interaction.get("interruptions", []):
        interrupted = response_by_id.get(event["interrupted_utterance_id"])
        actor = by_id.get(event["utterance_id"])
        if actor and interrupted and SubjectResponseLabel.DENIAL in interrupted.labels:
            _merge_act(acts, act_by_utt, actor, InterviewerActLabel.DENIAL_INTERRUPTION, "A-DI-1",
                       interrupted.verbatim_quote, tier=EvidenceTier.MEASUREMENT)

    # Reasserted proposition after a denial/non-recall, with disclosed-evidence context.
    interviewer_turns = [utterance for utterance in utterances if _is_interviewer(session, utterance)]
    repetitions_by_prop: defaultdict[str, int] = defaultdict(int)
    for index, current in enumerate(interviewer_turns):
        current_prop = _proposition(current, question_by_id.get(current.utterance_id))
        if not current_prop:
            continue
        for previous in reversed(interviewer_turns[:index]):
            prior_prop = _proposition(previous, question_by_id.get(previous.utterance_id))
            if not prior_prop or token_set_similarity(current_prop, prior_prop) < cfg.settings["repetition_similarity_threshold"]:
                continue
            intervening = [
                response for response in responses
                if previous.end_ms <= response.start_ms <= current.start_ms
                and ({SubjectResponseLabel.DENIAL, SubjectResponseLabel.DO_NOT_REMEMBER} & set(response.labels))
            ]
            if not intervening:
                continue
            normalized = normalize_text(current_prop)
            repetitions_by_prop[normalized] += 1
            evidence_between = any(
                InterviewerActLabel.EVIDENCE_DISCLOSURE in act.labels
                and previous.end_ms <= act.start_ms <= current.start_ms
                for act in acts
            )
            act = _merge_act(
                acts, act_by_utt, current, InterviewerActLabel.REPETITION, "A-RP-1", current_prop,
                tier=EvidenceTier.MEASUREMENT, repetition_index=repetitions_by_prop[normalized] + 1,
                justified_by_new_evidence=evidence_between,
            )
            if repetitions_by_prop[normalized] + 1 >= int(cfg.thresholds["repeated_proposition_flag"]):
                coercion.append(_coercion(
                    current, [CoercionObservationLabel.REPEATED_PRESSURE_AFTER_DENIAL], ["C-RP-1"],
                    [current_prop], detector="structural:repeated-suggestion", tier=EvidenceTier.MEASUREMENT,
                ))
            break

    # Topic churn uses only substantive turns and discounts the case's recurring domain
    # vocabulary; otherwise "cash/drawer/log" makes every short follow-up look novel.
    domain_counts = Counter(
        word for turn in interviewer_turns for word in content_words(turn.text)
    )
    recurring_domain = {word for word, _ in domain_counts.most_common(5)}
    substantive = [
        turn for turn in interviewer_turns
        if len(content_words(turn.text)) >= 6
    ]
    in_shift_run = False
    for previous, current in zip(substantive, substantive[1:]):
        previous_words = [word for word in content_words(previous.text) if word not in recurring_domain]
        current_words = [word for word in content_words(current.text) if word not in recurring_domain]
        # No non-domain lexical material means no auditable topic comparison.
        if not previous_words or not current_words:
            in_shift_run = False
            continue
        if token_set_similarity(" ".join(previous_words), " ".join(current_words)) < cfg.thresholds["topic_churn_flag"]:
            # A run of low-overlap turns is one transition, not a separate topic shift
            # for every interviewer sentence in that run.
            if not in_shift_run:
                _merge_act(acts, act_by_utt, current, InterviewerActLabel.TOPIC_SHIFT, "A-TS-1",
                           current.text, tier=EvidenceTier.MEASUREMENT)
            in_shift_run = True
        else:
            in_shift_run = False

    # Strategic silences are attributed to the following interviewer turn.
    for silence in interaction.get("silences", []):
        subject = by_id.get(silence["after_utterance_id"])
        if not subject:
            continue
        next_actor = next(
            (turn for turn in interviewer_turns if turn.start_ms >= subject.end_ms),
            None,
        )
        if next_actor:
            _merge_act(
                acts, act_by_utt, next_actor, InterviewerActLabel.STRATEGIC_SILENCE, "A-SS-1",
                subject.text, tier=EvidenceTier.MEASUREMENT,
                silence_after_ms=int(silence["duration_ms"]),
            )

    # Continued substantive questions after exit/refusal or representation request.
    for response in responses:
        if not ({SubjectResponseLabel.REFUSAL, SubjectResponseLabel.REPRESENTATION_REQUEST} & set(response.labels)):
            continue
        future = [turn for turn in interviewer_turns if turn.start_ms > response.end_ms][:3]
        acknowledged = any(
            InterviewerActLabel.PROCEDURAL_EXPLANATION in act_by_utt.get(turn.utterance_id, InterviewerAct()).labels
            for turn in future
        )
        questioned = next((turn for turn in future if turn.utterance_id in question_by_id or "?" in turn.text), None)
        if not acknowledged and questioned:
            label = (
                CoercionObservationLabel.REPRESENTATION_REQUEST_UNHONORED
                if SubjectResponseLabel.REPRESENTATION_REQUEST in response.labels
                else CoercionObservationLabel.EXIT_REQUEST_UNHONORED
            )
            rule = "C-RU-1" if label is CoercionObservationLabel.REPRESENTATION_REQUEST_UNHONORED else "C-EX-1"
            coercion.append(_coercion(questioned, [label], [rule], [questioned.text],
                                      detector="structural:process-events", tier=EvidenceTier.MEASUREMENT))

    fatigue = interaction.get("fatigue", {})
    anchor = utterances[-1] if utterances else Utterance("session", 0, 0, "", "")
    if fatigue.get("extreme_duration"):
        coercion.append(_coercion(anchor, [CoercionObservationLabel.EXTREME_DURATION], ["C-XD-1"],
                                  [str(fatigue.get("elapsed_ms", 0))], detector="structural:duration",
                                  tier=EvidenceTier.MEASUREMENT))
    if fatigue.get("late_hour") is True:
        coercion.append(_coercion(anchor, [CoercionObservationLabel.LATE_HOUR], ["C-LH-1"],
                                  [str(fatigue.get("late_hour_note", ""))], detector="structural:late-hour",
                                  tier=EvidenceTier.MEASUREMENT))

    # Timeline phase density and first-anchor times.
    duration_ms = int(interaction.get("session_duration_ms", session.transcript_duration_ms))
    first_open = min(
        (act.start_ms for act in acts if InterviewerActLabel.OPEN_ACCOUNT_REQUEST in act.labels),
        default=None,
    )
    first_evidence = min(
        (act.start_ms for act in acts if InterviewerActLabel.EVIDENCE_DISCLOSURE in act.labels),
        default=None,
    )
    first_accusatorial = min(
        (act.start_ms for act in acts if set(act.labels) & _ACCUSATORIAL),
        default=None,
    )
    for act in acts:
        related = [candidate for candidate in acts if candidate.utterance_id == act.utterance_id]
        window = [candidate for candidate in acts if act.start_ms - 60_000 <= candidate.start_ms <= act.start_ms]
        act.phase = _phase_for(
            by_id[act.utterance_id], related, duration_ms,
            has_open=first_open is not None and act.start_ms >= first_open,
            recent_accusatorial=any(set(candidate.labels) & _ACCUSATORIAL for candidate in window),
            recent_assessment=any(
                set(candidate.labels) & {InterviewerActLabel.EVIDENCE_DISCLOSURE, InterviewerActLabel.EVIDENCE_CHALLENGE}
                for candidate in window
            ),
        )
    premature = first_accusatorial is not None and (
        first_open is None or first_accusatorial < first_open
    ) and (
        first_evidence is None or first_accusatorial < first_evidence
    )
    timeline = EscalationTimeline(
        phases=_phase_spans(acts, duration_ms),
        first_accusatorial_ms=first_accusatorial,
        first_open_account_request_ms=first_open,
        first_evidence_disclosure_ms=first_evidence,
        premature_escalation=premature,
        basis="sliding act density; accusatorial-loading and peace-free-recall",
    )

    # Post-confrontation contamination timing flag, intentionally mutable per interface.
    triggers = [act for act in acts if set(act.labels) & _CONTAMINATION_TRIGGERS]
    window_ms = int(cfg.settings["contamination_window_ms"])
    for response in responses:
        if not ({SubjectResponseLabel.ADMISSION, SubjectResponseLabel.QUALIFIED_AGREEMENT,
                 SubjectResponseLabel.ACQUIESCENCE} & set(response.labels)):
            continue
        active = [trigger for trigger in triggers if 0 <= response.start_ms - trigger.end_ms <= window_ms]
        if active:
            response.within_contamination_window = True
            response.contamination_window_trigger_ids = [trigger.annotation_id for trigger in active]

    return GateResult(gate_id="tactic_coding"), acts, coercion, process, timeline
