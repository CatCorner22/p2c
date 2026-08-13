import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.align import critical_tokens, reconcile, wer
from p2c.config import load_config
from p2c.models import DiscrepancyKind, GateStatus, Session, Utterance


def test_wer_returns_levenshtein_components() -> None:
    rate, counts = wer("a b c", "a x c d")
    assert rate == 2 / 3
    assert counts == {"S": 1, "D": 0, "I": 1, "N": 3}


def test_critical_tokens_include_names_and_configured_classes() -> None:
    tokens = critical_tokens("I did not pay $100 to Alice on Monday.", load_config())
    assert "not" in tokens["NEGATION"]
    assert "$100" in tokens["MONEY"]
    assert "Alice" in tokens["NAME_ENTITY"]


def test_reconciliation_blocks_critical_differences_and_emits_metrics() -> None:
    utterance = Utterance("u1", 0, 3000, "S1", "I did pay $200 to Bob on Tuesday.",
                          reference_text="I did not pay $100 to Alice on Monday.")
    gate, discrepancies, metrics = reconcile(Session(utterances=[utterance]), load_config())
    kinds = {item.kind for item in discrepancies}
    assert gate.status is GateStatus.BLOCKED
    assert DiscrepancyKind.NEGATION in kinds
    assert DiscrepancyKind.NUMBER in kinds
    assert DiscrepancyKind.NAME_ENTITY in kinds
    assert {item.name for item in metrics} >= {"wer", "cer", "filler_density"}


def test_reconciliation_warns_when_no_verification_layer_exists() -> None:
    gate, _, _ = reconcile(Session(utterances=[Utterance("u1", 0, 0, "S1", "unverified")]), load_config())
    assert gate.status is GateStatus.PASS_WITH_WARNINGS
    assert "all spans are unverified" in gate.checks[0].detail


def test_lowercase_modal_may_is_not_a_date_time_discrepancy() -> None:
    utterance = Utterance(
        "u1", 0, 1000, "S1", "You may as well tell me now.",
        reference_text="You will tell me now.",
    )
    _, discrepancies, _ = reconcile(Session(utterances=[utterance]), load_config())
    assert DiscrepancyKind.DATE_TIME not in {item.kind for item in discrepancies}


def test_insertion_candidate_blocks_substantive_use_until_reviewed() -> None:
    utterance = Utterance(
        "u1",
        0,
        1_000,
        "S1",
        "The package was under an old heavy wooden office desk yesterday.",
        reference_text="The package was there.",
    )

    gate, discrepancies, _ = reconcile(Session(utterances=[utterance]), load_config())
    insertions = [
        item
        for item in discrepancies
        if item.kind is DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE
    ]

    assert gate.status is GateStatus.BLOCKED
    assert insertions and all(item.is_critical for item in insertions)
