from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.util import content_words, fmt_ts, normalize_text, sentences, token_set_similarity, trigram_similarity


def test_time_and_text_helpers() -> None:
    assert fmt_ts(3_723_004) == "[01:02:03.004]"
    assert normalize_text(" A  B\nC ") == "a b c"
    assert content_words("The quick fox") == ["quick", "fox"]
    assert sentences("One. Two?\n\nThree") == ["One.", "Two?", "Three"]


def test_similarity_helpers() -> None:
    assert token_set_similarity("alpha beta", "beta alpha") == 1.0
    assert trigram_similarity("same", "same") == 1.0
    assert 0.0 <= trigram_similarity("alpha", "beta") <= 1.0
