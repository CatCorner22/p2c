import pytest

from p2c.config import load_config
from p2c.models import (
 AnalysisResult,
 Discrepancy,
 DiscrepancyKind,
 GateResult,
 GateStatus,
 PolicyMismatch,
 ProcessEvent,
 ProcessFlagLabel,
 RedFlagPriority,
 Session,
)
from p2c.redflags import route


def test_redflags_integrity_block_is_not_assessable():
 r=AnalysisResult(session=__import__('p2c.models',fromlist=['Session']).Session(),gates=[GateResult('verbatim_reconciliation',GateStatus.BLOCKED)],discrepancies=[Discrepancy(utterance_id='u',kind=DiscrepancyKind.NEGATION,is_critical=True)])
 findings=route(r,load_config())
 assert findings[0].strength.value=='NOT_ASSESSABLE'


def test_redflags_collapse_duplicate_annotations_only_for_same_utterance():
 r=AnalysisResult(
  session=__import__('p2c.models',fromlist=['Session']).Session(),
  discrepancies=[
   Discrepancy(annotation_id='ann-1',utterance_id='u1',start_ms=100,kind=DiscrepancyKind.NEGATION,is_critical=True),
   Discrepancy(annotation_id='ann-2',utterance_id='u1',start_ms=100,kind=DiscrepancyKind.NEGATION,is_critical=True),
   Discrepancy(annotation_id='ann-3',utterance_id='u2',start_ms=100,kind=DiscrepancyKind.NEGATION,is_critical=True),
  ],
 )
 findings=route(r,load_config())
 assert len(findings)==2
 merged=next(item for item in findings if item.utterance_ids==['u1'])
 assert merged.annotation_ids==['ann-1','ann-2']
 assert 'Occurrence count: 2.' in merged.summary


def test_every_finding_carries_an_alternative_interpretation() -> None:
    """A finding with no competing reading invites a conclusion (Basis: no-demeanor-inference)."""
    from p2c import redflags

    for title in (
        "Critical transcript negation discrepancy",
        "Denial interruption",
        "Post-confrontation admission",
        "Unexamined evidence",
        "Interviewer-originated fact",
        "Some novel finding type",
    ):
        assert redflags._default_alternative(title).strip()


@pytest.mark.parametrize(
    ("requirement_id", "expected"),
    [
        ("TN-EMP-005", RedFlagPriority.CRITICAL_PROCESS),
        ("TN-EMP-001", RedFlagPriority.HIGH_INVESTIGATIVE),
        ("TN-EMP-003", RedFlagPriority.MODERATE_INTERACTIONAL),
        ("TN-EMP-010", RedFlagPriority.MODERATE_INTERACTIONAL),
    ],
)
def test_policy_mismatch_priority_respects_configured_severity(
    requirement_id, expected
):
    cfg = load_config(policy_pack="us_tn_employment")
    result = AnalysisResult(
        session=Session(),
        policy_mismatches=[
            PolicyMismatch(
                "us_tn_employment",
                requirement_id,
                "Configured requirement",
                "configured observation",
            )
        ],
    )

    finding = next(
        item
        for item in route(result, cfg)
        if item.title == f"Policy mismatch: {requirement_id}"
    )
    assert finding.priority is expected


def test_late_process_event_is_preserved_as_policy_mismatch_anchor():
    cfg = load_config(policy_pack="us_federal_custodial")
    event = ProcessEvent(
        utterance_id="rights",
        start_ms=2_000,
        end_ms=2_500,
        verbatim_quote="You have the right to remain silent.",
        flags=[ProcessFlagLabel.RIGHTS_OR_CAUTION_GIVEN],
    )
    result = AnalysisResult(
        session=Session(),
        process_events=[event],
        policy_mismatches=[
            PolicyMismatch(
                "us_federal_custodial",
                "FED-001",
                "Rights advisement appears before substantive questioning.",
                "RIGHTS_OR_CAUTION_GIVEN not recorded before first substantive question",
            )
        ],
    )

    finding = next(
        item for item in route(result, cfg) if item.title == "Policy mismatch: FED-001"
    )
    assert finding.timestamp_ms == 2_000
    assert finding.verbatim_quote == "You have the right to remain silent."
