from p2c.config import load_config
from p2c.models import AnalysisResult, Discrepancy, DiscrepancyKind, GateResult, GateStatus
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
