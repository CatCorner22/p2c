from p2c.config import load_config
from p2c.guardrails import validate_payload
from p2c.models import DiscrepancyKind, GateStatus
from p2c.pipeline import analyze_session, load_case
from p2c.report import render_json, render_markdown


def test_demo_full_pipeline():
 s,e,_=load_case('samples/case_demo',reference='samples/case_demo/reference_transcript.srt',evidence='samples/case_demo/evidence.yaml')
 r=analyze_session(s,load_config(policy_pack='us_tn_employment'),exhibits=e)
 assert any(d.kind is DiscrepancyKind.NEGATION and d.is_critical for d in r.discrepancies)
 assert any(d.kind is DiscrepancyKind.NUMBER for d in r.discrepancies)
 assert any(
  d.kind is DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE and d.is_critical
  for d in r.discrepancies
 )
 assert r.gate('verbatim_reconciliation').status is GateStatus.BLOCKED
 assert r.gate('method_audit_report').status is GateStatus.BLOCKED
 assert r.session.utterance('srt_00005').meta.get('not_assessable')
 assert not r.questions
 assert not r.subject_responses
 assert not r.interviewer_acts
 assert not r.coercion_observations
 assert not r.interaction_sequences
 assert not r.interaction_conditions
 assert not r.claims
 assert not r.evidence_links
 assert not r.facts
 assert not r.policy_mismatches
 assert r.method_audit['checklist'] == []
 assert r.findings and all(finding.track == 'A' for finding in r.findings)
 report=render_markdown(r)
 assert 'Not assessable while unresolved critical transcript spans remain' in report
 assert 'NOT_ASSESSABLE - unresolved critical transcript discrepancies' in report
 assert 'No qualifying sequence was detected' not in report
 assert 'No claims decomposed' not in report
 assert 'No graded Track B findings' not in report
 assert 'No graded Track C findings' not in report
 assert '## DISCLAIMER' in report; validate_payload(__import__('json').loads(render_json(r)))
