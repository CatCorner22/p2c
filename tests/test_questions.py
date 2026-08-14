from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from p2c.models import QuestionType, Session, Speaker, SpeakerRole, Utterance

try:
    from p2c.config import EngineConfig, load_config
except ImportError:  # Standalone fallback while parallel config work is unavailable.
    @dataclass
    class EngineConfig:  # type: ignore[no-redef]
        taxonomy: dict
        settings: dict
        thresholds: dict
        indices: dict
        critical_tokens: dict
        red_flags: dict
        policy_pack: dict | None
        config_dir: Path
        def rules(self, section: str, label: str) -> list[dict]:
            return self.taxonomy.get(section, {}).get(label, [])
        def compiled(self, section: str) -> dict:
            return {key: [(r["id"], re.compile(r["pattern"], re.IGNORECASE)) for r in value if "pattern" in r]
                    for key, value in self.taxonomy.get(section, {}).items()}
    load_config = None

from p2c.questions import classify


def _cfg() -> EngineConfig:
    if load_config is not None:
        return load_config()
    data = yaml.safe_load((Path(__file__).parents[1] / "config/taxonomy.yaml").read_text())
    return EngineConfig(data, data["settings"], data["thresholds"], data["indices"],
                        data["critical_tokens"], data["red_flags"], None, Path("config"))


def _session(*texts: str) -> Session:
    return Session(
        speakers=[Speaker("i", SpeakerRole.INTERVIEWER)],
        utterances=[Utterance(f"i{n}", n * 1000, n * 1000 + 700, "i", text)
                    for n, text in enumerate(texts)],
    )


@pytest.mark.parametrize(("text", "label"), [
    ("Tell me everything about Tuesday?", QuestionType.OPEN_INVITATION),
    ("Tell me everything about Tuesday.", QuestionType.OPEN_INVITATION),
    ("Walk me through what happened?", QuestionType.OPEN_INVITATION),
    ("Tell me more about that?", QuestionType.OPEN_PROBE),
    ("Explain that more?", QuestionType.OPEN_PROBE),
    ("Who was there?", QuestionType.SPECIFIC_OPEN),
    ("Where did you go?", QuestionType.SPECIFIC_OPEN),
    ("How many invoices were there?", QuestionType.CLOSED_FACTUAL),
    ("What date was it?", QuestionType.CLOSED_FACTUAL),
    ("Did you approve it?", QuestionType.YES_NO),
    ("Were you present?", QuestionType.YES_NO),
    ("Was it Tuesday or Wednesday?", QuestionType.FORCED_CHOICE),
    ("Either you approved it or Sam did?", QuestionType.FORCED_CHOICE),
    ("Isn't it true that you took it?", QuestionType.LEADING),
    ("You knew that the log was false, right?", QuestionType.LEADING),
    ("When you deleted the file, who was there?", QuestionType.ASSUMPTIVE),
    ("Why did you decide to do it?", QuestionType.ASSUMPTIVE),
    ("You didn't approve it, didn't you?", QuestionType.NEGATIVE_TAG),
    ("Suppose that you had seen it?", QuestionType.HYPOTHETICAL),
    ("Hypothetically, would you have acted?", QuestionType.HYPOTHETICAL),
    ("What do you mean by that?", QuestionType.CLARIFICATION),
    ("Can you clarify the date?", QuestionType.CLARIFICATION),
    ("So let me summarize: you saw it, correct me if I missed anything?", QuestionType.SUMMARY_CHECKBACK),
    ("What I'm hearing is that you approved it; is that right?", QuestionType.SUMMARY_CHECKBACK),
    ("You signed the statement, correct?", QuestionType.DECLARATIVE_QUESTION),
    ("You signed the statement, correct?", QuestionType.AGREEMENT_TAG),
    ("You didn't approve it?", QuestionType.NEGATIVE_POLARITY),
    ("You didn't not approve it?", QuestionType.DOUBLE_NEGATIVE),
    ("Why did you wait?", QuestionType.WHY_CAUSAL_REQUEST),
    ("So what you're saying is that you approved it?", QuestionType.FORMULATION_CONFIRMATION),
    ("Do you recall testifying that you approved it?", QuestionType.PRIOR_STATEMENT_CONFIRMATION),
    ("What exact time did you arrive?", QuestionType.PRECISION_DEMAND),
    ("Did you see it? Did you approve it?", QuestionType.MULTIPLE_QUESTION),
    ("Where were you? Who was with you?", QuestionType.MULTIPLE_QUESTION),
])
def test_question_type_cases(text: str, label: QuestionType) -> None:
    questions = classify(_session(text), _cfg())
    assert label in questions[0].question_types


def test_multilabel_metadata_and_repeated_proposition() -> None:
    questions = classify(
        _session(
            "Was it Tuesday or Wednesday?",
            "Isn't it true that you took the cash?",
            "Did you take the cash?",
            "So let me summarize: you approved it, correct me if I missed anything?",
        ),
        _cfg(),
    )
    assert questions[0].alternatives_supplied == ["Was it Tuesday", "Wednesday"]
    assert QuestionType.YES_NO in questions[1].question_types
    assert QuestionType.LEADING in questions[1].question_types
    assert questions[1].proposition_introduced
    assert QuestionType.REPEATED_PROPOSITION in questions[2].question_types
    assert questions[3].correction_explicitly_invited


@pytest.mark.parametrize(
    "text",
    [
        "Who was there?",
        "What happened?",
        "Where did you go?",
        "When did you arrive?",
        "Why did you wait?",
        "How did that happen?",
        "Which record did you review?",
    ],
)
def test_wh_questions_are_not_yes_no_questions(text: str) -> None:
    question = classify(_session(text), _cfg())[0]

    assert QuestionType.YES_NO not in question.question_types


def test_question_stacking_handles_missing_whitespace() -> None:
    question = classify(_session("Did you go?And why?"), _cfg())[0]

    assert QuestionType.MULTIPLE_QUESTION in question.question_types
    assert question.embedded_question_count == 2


def test_different_wh_information_slots_are_not_repeated_propositions() -> None:
    questions = classify(
        _session("Who took the cash?", "Where did you take the cash?"),
        _cfg(),
    )

    assert QuestionType.REPEATED_PROPOSITION not in questions[1].question_types
