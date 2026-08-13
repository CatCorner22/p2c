"""Constrained interaction and evidence metrics (Basis: information-gathering-vs-accusatorial)."""
from __future__ import annotations
from statistics import mean, pstdev
from p2c.config import EngineConfig
from p2c.models import (CollisionOutcome, EvidenceTier, InterviewerActLabel, Metric, QuestionType,
                        Session, SubjectResponseLabel)

def _rate(count: int, denominator: int) -> float: return count / denominator if denominator else 0.0

def compute(session: Session, cfg: EngineConfig, questions, responses, acts, interaction, claims, facts) -> list[Metric]:
    """Compute declared indices and constrained non-deception metrics only."""
    nq = len(questions); na = len(acts); subject_turns = max(1, len(responses))
    q_count = lambda label: sum(label in q.question_types for q in questions)
    a_count = lambda label: sum(label in a.labels for a in acts)
    by_name = {m.name: m for m in []}
    open_inv = _rate(q_count(QuestionType.OPEN_INVITATION), nq)
    uninterrupted = _rate(sum(1 for r in responses if SubjectResponseLabel.FREE_NARRATIVE in r.labels), subject_turns)
    clarification = _rate(q_count(QuestionType.CLARIFICATION), nq)
    ver_prompt = _rate(a_count(InterviewerActLabel.VERIFIABILITY_PROMPT), max(1, na))
    leading = _rate(q_count(QuestionType.LEADING), nq)
    stacking = _rate(q_count(QuestionType.MULTIPLE_QUESTION), nq)
    igi_components = {"open_invitation_rate": open_inv, "uninterrupted_narrative_share": uninterrupted,
                      "clarification_rate": clarification, "verifiability_prompt_rate": ver_prompt,
                      "leading_rate": leading, "stacking_rate": stacking}
    igi_cfg = cfg.indices.get("information_gathering_index", {}); igi_w = igi_cfg.get("weights", {})
    igi = sum(float(igi_w.get(k, 0)) * v for k, v in igi_components.items())
    interruption = len(interaction.get("interruptions", [])) / subject_turns
    break_pressure = sum(any(x.value == "BREAK_REQUEST_DENIED" for x in getattr(c, "labels", [])) for c in [])
    ipi_components = {
        "accusation_rate": _rate(a_count(InterviewerActLabel.ACCUSATION), max(1, na)),
        "guilt_assertion_rate": _rate(a_count(InterviewerActLabel.GUILT_ASSERTION), max(1, na)),
        "interruption_rate": interruption,
        "denial_interruption_rate": _rate(a_count(InterviewerActLabel.DENIAL_INTERRUPTION), max(1, na)),
        "repeated_proposition_rate": _rate(a_count(InterviewerActLabel.REPETITION), max(1, na)),
        "minimization_rate": _rate(a_count(InterviewerActLabel.MINIMIZATION), max(1, na)),
        "maximization_rate": _rate(a_count(InterviewerActLabel.MAXIMIZATION), max(1, na)),
        "consequence_reference_rate": _rate(a_count(InterviewerActLabel.CONSEQUENCE_REFERENCE), max(1, na)),
        "implied_leniency_rate": _rate(a_count(InterviewerActLabel.IMPLIED_LENIENCY), max(1, na)),
        "forced_choice_rate": _rate(q_count(QuestionType.FORCED_CHOICE), nq),
        "duration_pressure": float(interaction.get("fatigue", {}).get("extreme_duration", False)),
        "break_pressure": float(any("BREAK_REQUEST_DENIED" in "|".join(getattr(a, "labels", [])) for a in acts)),
    }
    ipi_cfg = cfg.indices.get("interaction_pressure_index", {}); ipi_w = ipi_cfg.get("weights", {})
    ipi = sum(float(ipi_w.get(k, 0)) * v for k, v in ipi_components.items())
    details = sum(len(c.verifiable_details) + len(c.unverifiable_details) for c in claims)
    verifiable = sum(len(c.verifiable_details) for c in claims)
    links = getattr(session, "_p2c_evidence_links", [])
    evidence_consistency = _rate(sum(link.outcome is CollisionOutcome.CORROBORATED for link in links), len(links)) if links else None
    total_facts = len(facts)
    yield_value = _rate(sum(f.subject_first_statement_ms is not None and not f.interviewer_originated for f in facts), total_facts)
    contamination = _rate(sum(f.interviewer_originated for f in facts), total_facts)
    # Opposed statements with high content overlap are a bounded within-account conflict counter.
    conflicts = 0
    for left in claims:
        for right in claims:
            if left.claim_id >= right.claim_id: continue
            if ("never" in left.text.casefold() or "not" in left.text.casefold()) and any(w in right.text.casefold() for w in ("did ", "moved", "took")):
                conflicts += 1
    explicit_uncertainty = sum(SubjectResponseLabel.EXPLICIT_UNCERTAINTY in r.labels for r in responses)
    latencies = [r.response_latency_ms for r in responses if r.response_latency_ms is not None]
    latency_z = None
    if len(latencies) >= 2 and pstdev(latencies): latency_z = (latencies[-1] - mean(latencies)) / pstdev(latencies)
    return [
        Metric("information_gathering_index", igi, "index", components=igi_components,
               basis="information-gathering-vs-accusatorial", caveat=str(igi_cfg.get("caveat", ""))),
        Metric("interaction_pressure_index", ipi, "index", components=ipi_components,
               basis="information-gathering-vs-accusatorial", caveat=str(ipi_cfg.get("caveat", ""))),
        Metric("verifiability_density", _rate(verifiable, details) if details else None, "ratio", basis="verifiability-approach"),
        Metric("evidence_consistency", evidence_consistency, "ratio", basis="statement-evidence-consistency"),
        Metric("new_information_yield", yield_value, "ratio", basis="fact-provenance"),
        Metric("within_account_conflict", conflicts, "count", basis="statement-evidence-consistency"),
        Metric("source_contamination_probability", contamination, "ratio", basis="fact-provenance"),
        Metric("uncertainty_language_explicit", explicit_uncertainty, "count", basis="explicit-uncertainty"),
        Metric("response_latency_z", latency_z, "z", EvidenceTier.RESEARCH_ONLY, basis="no-demeanor-inference",
               caveat="Research-only timing statistic; excluded from red-flag routing."),
    ]
