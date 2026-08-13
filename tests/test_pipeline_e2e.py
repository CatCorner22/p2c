from p2c.config import load_config
from p2c.guardrails import validate_payload
from p2c.models import CollisionOutcome, DiscrepancyKind, InterviewerActLabel, RedFlagPriority, SubjectResponseLabel
from p2c.pipeline import analyze_session, load_case
from p2c.report import render_json, render_markdown

def test_demo_full_pipeline():
 s,e,_=load_case('samples/case_demo',reference='samples/case_demo/reference_transcript.srt',evidence='samples/case_demo/evidence.yaml')
 r=analyze_session(s,load_config(policy_pack='us_tn_employment'),exhibits=e)
 assert any(d.kind is DiscrepancyKind.NEGATION and d.is_critical for d in r.discrepancies)
 assert any(d.kind is DiscrepancyKind.NUMBER for d in r.discrepancies)
 assert any(d.kind is DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE for d in r.discrepancies)
 assert r.escalation.premature_escalation
 assert {'BREAK_REQUEST_DENIED','REPRESENTATION_REQUEST_UNHONORED'} <= {label.value for x in r.coercion_observations for label in x.labels}
 assert any(f.interviewer_originated for f in r.facts)
 assert any(x.outcome is CollisionOutcome.CONTRADICTED for x in r.evidence_links)
 assert any(f.priority is RedFlagPriority.CRITICAL_PROCESS for f in r.findings)
 assert any(x.outcome is CollisionOutcome.CONTRADICTED and "anchor '18'" in x.basis and '340' in x.basis and '314' in x.basis for x in r.evidence_links)
 assert not any(x.outcome is CollisionOutcome.CORROBORATED for x in r.evidence_links)
 assert not any(c.text.startswith('Okay.') or 'Can I see whatever' in c.text for c in r.claims)
 assert any(SubjectResponseLabel.QUALIFIED_AGREEMENT in x.labels and SubjectResponseLabel.ACQUIESCENCE in x.labels and x.within_contamination_window for x in r.subject_responses)
 assert any(SubjectResponseLabel.CORRECTION_OF_INTERVIEWER in x.labels or SubjectResponseLabel.RETRACTION in x.labels for x in r.subject_responses)
 assert any(InterviewerActLabel.INTERVIEWER_SUMMARY_ADOPTION_REQUEST in x.labels for x in r.interviewer_acts)
 moderate = [x for x in r.findings if x.priority is RedFlagPriority.MODERATE_INTERACTIONAL]
 assert {'Leading question density','Question stacking','Minimization','Maximization'} <= {x.title for x in moderate}
 assert all('Pattern observation, not a misconduct conclusion.' in x.summary for x in moderate)
 post = next(x for x in r.findings if x.title == 'Post-confrontation admission')
 assert 'elapsed' in post.summary and 'not a finding that the statement is false' in post.summary
 anchored = {x.title: x for x in r.findings}
 assert anchored['Premature escalation'].verbatim_quote and anchored['Premature escalation'].timestamp_ms is not None
 assert anchored['Policy mismatch: TN-EMP-005'].verbatim_quote and anchored['Policy mismatch: TN-EMP-005'].timestamp_ms is not None
 assert anchored['Policy mismatch: TN-EMP-001'].verbatim_quote.startswith('Absence observation')
 assert anchored['Policy mismatch: TN-EMP-013'].verbatim_quote.startswith('Requires reviewer attestation')
 report=render_markdown(r)
 assert '| ACQUIESCENCE | 1 |' in report and '| CORRECTION_OF_INTERVIEWER | 1 |' in report
 assert '## DISCLAIMER' in report; validate_payload(__import__('json').loads(render_json(r)))
