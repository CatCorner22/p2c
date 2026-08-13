"""Small deterministic text and time helpers used across P2C."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import re

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "for",
    "from", "has", "have", "he", "her", "him", "his", "i", "if", "in", "is",
    "it", "its", "me", "my", "no", "not", "of", "on", "or", "our", "she", "so",
    "that", "the", "their", "them", "there", "they", "this", "to", "was", "we",
    "were", "what", "when", "where", "which", "who", "will", "with", "would", "you",
    "your",
})


def fmt_ts(milliseconds: int | float | None) -> str:
    """Format an offset as ``[HH:MM:SS.mmm]`` (Basis: process-transparency)."""
    value = max(0, int(milliseconds or 0))
    hours, remainder = divmod(value, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"[{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}]"


def normalize_text(text: str) -> str:
    """Case-fold text into stable whitespace-normalized comparison form."""
    return " ".join(text.casefold().replace("’", "'").split())


def content_words(text: str) -> list[str]:
    """Return normalized non-stopword tokens for structural comparison."""
    return [word.casefold() for word in _WORD_RE.findall(text) if word.casefold() not in _STOPWORDS]


def token_set_similarity(left: str, right: str) -> float:
    """Compute Dice similarity for distinct content words (Basis: rapid-topic-change)."""
    a, b = set(content_words(left)), set(content_words(right))
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return 2.0 * len(a & b) / (len(a) + len(b))


def trigram_similarity(left: str, right: str) -> float:
    """Compute Dice similarity over normalized character trigrams (Basis: contamination-adoption)."""
    def grams(value: str) -> Counter[str]:
        value = f"  {normalize_text(value)}  "
        return Counter(value[index:index + 3] for index in range(max(0, len(value) - 2)))

    a, b = grams(left), grams(right)
    if not a and not b:
        return 1.0
    denominator = sum(a.values()) + sum(b.values())
    if not denominator:
        return 1.0
    return 2.0 * sum((a & b).values()) / denominator


def sentences(text: str) -> list[str]:
    """Split prose into non-empty, display-ready sentences."""
    return [part.strip() for part in _SENTENCE_RE.split(text.strip()) if part.strip()]


def now_utc_iso() -> str:
    """Return a timezone-aware UTC timestamp suitable for audit records."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
