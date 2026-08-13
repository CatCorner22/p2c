from p2c.config import load_config
from p2c.pipeline import load_case, analyze_session
from p2c.report import render_json, render_markdown
from p2c.models import AnalysisResult, EvidenceTier, Finding, FindingStrength, RedFlagPriority, Session

def test_report_has_required_sections_and_valid_json():
 s,e,_=load_case('samples/case_demo',reference='samples/case_demo/reference_transcript.srt',evidence='samples/case_demo/evidence.yaml')
 r=analyze_session(s,load_config(policy_pack='us_tn_employment'),exhibits=e); text=render_markdown(r)
 for heading in ('## DISCLAIMER','## Track A','## Track B','### Escalation timeline','### Question-type profile','### Interviewer-act frequency','### Subject-response coding','### Multi-turn interaction sequences','### Interaction conditions relevant to interpretation','### Interaction metrics','### Indices','### Research-only measures (non-diagnostic)','## Track C','### Claim decomposition','### Collision matrix','#### Unexamined evidence callout','### Fact provenance','## Appendices','### Sources'): assert heading in text
 assert 'Transcript-only review — no audio verification possible' in text
 assert 'Engine: `0.1.0`' in text and 'critical_tokens' not in text
 assert all(finding.verbatim_quote and finding.timestamp_ms is not None for finding in r.findings if finding.track=='C')
 assert 'deception score' not in text.casefold() and render_json(r).startswith('{')


def test_graded_findings_are_priority_sorted_and_quotes_are_truncated():
 long_quote = "x" * 200
 result = AnalysisResult(session=Session(), findings=[
  Finding(track='B',title='High',priority=RedFlagPriority.HIGH_INVESTIGATIVE,
          strength=FindingStrength.AMBIGUOUS,evidence_tier=EvidenceTier.OBSERVATION,
          verbatim_quote='short',timestamp_ms=0),
  Finding(track='A',title='Critical',priority=RedFlagPriority.CRITICAL_FACTUAL_INTEGRITY,
          strength=FindingStrength.AMBIGUOUS,evidence_tier=EvidenceTier.OBSERVATION,
          verbatim_quote=long_quote,timestamp_ms=1000),
 ])
 text=render_markdown(result)
 graded=text.split('## Graded findings',1)[1]
 assert graded.index('| A | Critical') < graded.index('| B | High')
 assert ('x' * 159) + '…' in graded
 assert 'x' * 160 not in graded
