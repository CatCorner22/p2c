from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import yaml

from p2c.models import Session, Speaker, SpeakerRole, SubjectResponseLabel, Utterance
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
from p2c.questions import classify as questions
from p2c.responses import classify


def _cfg() -> EngineConfig:
    if load_config is not None:
        return load_config()
    d = yaml.safe_load((Path(__file__).parents[1] / "config/taxonomy.yaml").read_text())
    return EngineConfig(d, d["settings"], d["thresholds"], d["indices"], d["critical_tokens"],
                        d["red_flags"], None, Path("config"))


def test_acquiescence_attribution_latency_and_nonresponsive() -> None:
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER), Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[
            Utterance("q1", 0, 1000, "i", "Isn't it true that you took the funds?"),
            Utterance("s1", 1300, 1500, "s", "Yes."),
            Utterance("q2", 2000, 2500, "i", "Where did you put the money?"),
            Utterance("s2", 2600, 2900, "s", "Blue."),
        ],
    )
    out = classify(session, _cfg(), questions(session, _cfg()))
    assert SubjectResponseLabel.ACQUIESCENCE in out[0].labels
    assert out[0].response_latency_ms == 300
    assert SubjectResponseLabel.NONRESPONSIVE in out[1].labels


def test_free_narrative_and_multiple_question_confidence() -> None:
    narrative = " ".join(["I went to the office and then checked the ledger."] * 7)
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER), Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[
            Utterance("q", 0, 500, "i", "Tell me everything about what happened?"),
            Utterance("s", 400, 22_000, "s", narrative),
            Utterance("mq", 23_000, 24_000, "i", "Where were you? Who was there?"),
            Utterance("s2", 24_100, 24_500, "s", "At work."),
        ],
    )
    out = classify(session, _cfg(), questions(session, _cfg()))
    assert SubjectResponseLabel.FREE_NARRATIVE in out[0].labels
    assert "Overlapping" in out[0].notes[0]
    assert out[0].response_latency_ms == 0
    assert out[1].answer_attribution_confidence == 0.5
