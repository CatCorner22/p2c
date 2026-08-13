from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import yaml

from p2c.models import GateStatus, Session, Speaker, SpeakerRole, Utterance
try:
    from p2c.config import EngineConfig, load_config
except ImportError:
    @dataclass
    class EngineConfig:  # type: ignore[no-redef]
        taxonomy: dict; settings: dict; thresholds: dict; indices: dict
        critical_tokens: dict; red_flags: dict; policy_pack: dict | None; config_dir: Path
        def rules(self, s: str, l: str) -> list[dict]: return self.taxonomy.get(s, {}).get(l, [])
        def compiled(self, s: str) -> dict:
            return {k: [(r["id"], re.compile(r["pattern"], re.I)) for r in v if "pattern" in r]
                    for k, v in self.taxonomy.get(s, {}).items()}
    load_config = None
from p2c.interaction import analyze


def _cfg() -> EngineConfig:
    if load_config is not None: return load_config()
    d = yaml.safe_load((Path(__file__).parents[1] / "config/taxonomy.yaml").read_text())
    return EngineConfig(d, d["settings"], d["thresholds"], d["indices"], d["critical_tokens"],
                        d["red_flags"], None, Path("config"))


def test_interruption_backchannel_silence_and_warning_gate() -> None:
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER), Speaker("s", SpeakerRole.SUBJECT),
                  Speaker("u", SpeakerRole.UNKNOWN)],
        utterances=[
            Utterance("s1", 0, 2_000, "s", "I did not take it"),
            Utterance("i1", 1_500, 1_900, "i", "Okay."),
            Utterance("s2", 2_100, 3_000, "s", "I need to explain."),
            Utterance("i2", 2_600, 3_500, "i", "Did you take the cash?"),
            Utterance("s3", 4_000, 5_000, "s", "No."),
            Utterance("i3", 10_000, 10_800, "i", "What happened next?"),
            Utterance("u1", 11_000, 12_000, "u", "unassigned"),
        ],
    )
    gate, metrics, payload = analyze(session, _cfg())
    assert gate.status is GateStatus.PASS_WITH_WARNINGS
    assert [item["kind"] for item in payload["interruptions"]] == ["backchannel", "competitive_overlap"]
    assert payload["silences"][0]["duration_ms"] == 5_000
    assert payload["turn_index"]["i3"] == 5
    assert next(metric for metric in metrics if metric.name == "response_latency_median_ms").evidence_tier.value == "RESEARCH_ONLY"
