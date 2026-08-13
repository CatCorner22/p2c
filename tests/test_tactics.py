from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import yaml

from p2c.models import (
    CoercionObservationLabel, InterviewerActLabel, Session, Speaker, SpeakerRole,
    SubjectResponseLabel, Utterance,
)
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
from p2c.interaction import analyze as interaction
from p2c.questions import classify as questions
from p2c.responses import classify as responses
from p2c.tactics import analyze
from p2c.pipeline import analyze_session, load_case


def _cfg() -> EngineConfig:
    if load_config is not None: return load_config()
    d = yaml.safe_load((Path(__file__).parents[1] / "config/taxonomy.yaml").read_text())
    return EngineConfig(d, d["settings"], d["thresholds"], d["indices"], d["critical_tokens"],
                        d["red_flags"], None, Path("config"))


def _run(utterances: list[Utterance]):
    session = Session(speakers=[Speaker("i", SpeakerRole.INTERVIEWER), Speaker("s", SpeakerRole.SUBJECT)],
                      utterances=utterances)
    cfg = _cfg()
    qs = questions(session, cfg)
    rs = responses(session, cfg, qs)
    _, _, payload = interaction(session, cfg)
    return qs, rs, analyze(session, cfg, qs, rs, payload)


def test_denial_interruption_repetition_and_evidence_justification() -> None:
    qs, rs, (_, acts, coercion, _, _) = _run([
        Utterance("q1", 0, 500, "i", "Did you take the cash?"),
        Utterance("d1", 600, 2_000, "s", "No, I didn't take the cash"),
        Utterance("q2", 1_500, 2_200, "i", "Did you take the cash?"),
        Utterance("d2", 2_400, 2_900, "s", "No, I didn't take the cash"),
        Utterance("e", 3_000, 3_700, "i", "Here is the report."),
        Utterance("q3", 3_800, 4_500, "i", "Did you take the cash?"),
    ])
    assert any(InterviewerActLabel.DENIAL_INTERRUPTION in act.labels for act in acts)
    repeated = [act for act in acts if InterviewerActLabel.REPETITION in act.labels]
    assert repeated[0].justified_by_new_evidence is False
    assert repeated[-1].justified_by_new_evidence is True
    assert any(CoercionObservationLabel.REPEATED_PRESSURE_AFTER_DENIAL in item.labels for item in coercion)


def test_contamination_boundaries_premature_escalation_and_break_context() -> None:
    qs, rs, (_, acts, coercion, _, timeline) = _run([
        Utterance("a", 0, 1_000, "i", "You took the money."),
        Utterance("admit8", 481_000, 482_000, "s", "I took the money."),
        Utterance("admit20", 1_201_000, 1_202_000, "s", "I took the money."),
        Utterance("br", 1_203_000, 1_204_000, "s", "Can I take a break?"),
        Utterance("deny", 1_204_100, 1_205_000, "i", "No, not yet."),
        Utterance("other", 1_206_000, 1_207_000, "i", "No, not yet."),
        Utterance("open", 1_208_000, 1_209_000, "i", "Tell me what happened?"),
    ])
    assert rs[0].within_contamination_window is True
    assert rs[1].within_contamination_window is False
    assert timeline.premature_escalation is True
    breaks = [item for item in coercion if CoercionObservationLabel.BREAK_REQUEST_DENIED in item.labels]
    assert len(breaks) == 1 and breaks[0].utterance_id == "deny"


def test_demo_topic_shift_detector_does_not_label_every_interviewer_turn() -> None:
    session, exhibits, _ = load_case('samples/case_demo', reference='samples/case_demo/reference_transcript.srt',
                                     evidence='samples/case_demo/evidence.yaml')
    result = analyze_session(session, _cfg(), exhibits=exhibits)
    shifts = [act for act in result.interviewer_acts if InterviewerActLabel.TOPIC_SHIFT in act.labels]
    assert len(shifts) <= 3
