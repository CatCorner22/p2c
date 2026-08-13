from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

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
            return {k: [(r["id"], re.compile(r["pattern"], re.IGNORECASE)) for r in v if "pattern" in r]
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


def test_polar_and_recognized_dialogue_acts_are_not_nonresponsive() -> None:
    session = Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER), Speaker("s", SpeakerRole.SUBJECT)],
        utterances=[
            Utterance("q1", 0, 500, "i", "Did you approve the invoice today?"),
            Utterance("s1", 600, 800, "s", "Yes."),
            Utterance("q2", 1_000, 1_500, "i", "Did you approve the invoice yesterday?"),
            Utterance("s2", 1_600, 1_800, "s", "No."),
            Utterance("q3", 2_000, 2_500, "i", "Which transaction did you approve yesterday?"),
            Utterance("s3", 2_600, 3_000, "s", "I don't remember."),
            Utterance("q4", 3_200, 3_700, "i", "Which payment record did you review yesterday?"),
            Utterance("s4", 3_800, 4_200, "s", "What do you mean?"),
        ],
    )

    out = classify(session, _cfg(), questions(session, _cfg()))

    assert all(SubjectResponseLabel.NONRESPONSIVE not in item.labels for item in out)


def test_response_link_does_not_cross_intervening_turns() -> None:
    session = Session(
        speakers=[
            Speaker("i", SpeakerRole.INTERVIEWER),
            Speaker("s", SpeakerRole.SUBJECT),
        ],
        utterances=[
            Utterance("q1", 0, 500, "i", "Where did you put the invoice?"),
            Utterance("i2", 600, 900, "i", "Let me find the next page."),
            Utterance("s1", 1_000, 1_300, "s", "Blue."),
            Utterance("q2", 1_500, 2_000, "i", "Who approved the payment?"),
            Utterance("s2", 2_100, 2_400, "s", "I answered already."),
            Utterance("s3", 2_500, 2_800, "s", "Blue."),
        ],
    )

    out = classify(session, _cfg(), questions(session, _cfg()))

    assert out[0].responds_to_utterance_id is None
    assert SubjectResponseLabel.NONRESPONSIVE not in out[0].labels
    assert out[1].responds_to_utterance_id == "q2"
    assert out[2].responds_to_utterance_id is None
    assert SubjectResponseLabel.NONRESPONSIVE not in out[2].labels


def test_response_link_does_not_cross_interpreter_turn() -> None:
    session = Session(
        speakers=[
            Speaker("i", SpeakerRole.INTERVIEWER),
            Speaker("x", SpeakerRole.INTERPRETER),
            Speaker("s", SpeakerRole.SUBJECT),
        ],
        utterances=[
            Utterance("q1", 0, 500, "i", "Where were you?"),
            Utterance("x1", 600, 900, "x", "¿Dónde estaba usted?"),
            Utterance("s1", 1_000, 1_300, "s", "At work."),
        ],
    )

    out = classify(session, _cfg(), questions(session, _cfg()))

    assert out[0].responds_to_utterance_id is None
