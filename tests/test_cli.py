from pathlib import Path
from p2c.cli import main

def test_cli_ingest_analyze_report_verify(tmp_path):
 root=tmp_path/'case'; sample=Path('samples/case_demo')
 assert main(['ingest','--transcript',str(sample/'plaud_transcript.srt'),'--out',str(root)])==0
 assert main(['analyze','--case',str(root),'--reference',str(sample/'reference_transcript.srt'),'--evidence',str(sample/'evidence.yaml'),'--policy','us_tn_employment'])==0
 out=tmp_path/'report.md'; assert main(['report','--case',str(root),'--out',str(out)])==0 and out.exists()
 assert main(['verify','--case',str(root)])==0
