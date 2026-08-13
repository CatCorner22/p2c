"""Method audit checklist (Basis: peace-free-recall and escalation-ladder)."""
from __future__ import annotations
from typing import Any
from p2c.models import InterviewerActLabel, SubjectResponseLabel

def audit(session, cfg, questions, acts, responses, escalation, claims) -> dict[str, Any]:
    """Return source-anchored, non-conclusory method checklist."""
    def row(identifier, question, answer, basis, quote="", timestamp=None):
        return {"id": identifier, "question": question, "answer": answer, "basis": basis, "quote": quote, "timestamp_ms": timestamp}
    free = [r for r in responses if SubjectResponseLabel.FREE_NARRATIVE in r.labels]
    open_acts = [a for a in acts if InterviewerActLabel.OPEN_ACCOUNT_REQUEST in a.labels]
    verify = [a for a in acts if InterviewerActLabel.VERIFIABILITY_PROMPT in a.labels]
    first_acc = escalation.first_accusatorial_ms
    return {"checklist": [
        row("MA-01", "Was an open account requested?", "yes" if open_acts else "no", "peace-free-recall",
            open_acts[0].verbatim_quote if open_acts else "", open_acts[0].start_ms if open_acts else None),
        row("MA-02", "Was a prior free narrative recorded before escalation?", "yes" if free and (first_acc is None or free[0].start_ms < first_acc) else "no", "peace-free-recall"),
        row("MA-03", "Were verifiable details prompted?", "yes" if verify else "no", "verifiability-approach"),
        row("MA-04", "Did accusatorial escalation precede open account/evidence disclosure?", "yes" if escalation.premature_escalation else "no", "escalation-ladder"),
        row("MA-05", "How many claims were decomposed for record navigation?", str(len(claims)), "statement-evidence-consistency"),
    ], "summary": "Checklist records sequence and record-navigation conditions; it does not determine truth, legality, or voluntariness."}
