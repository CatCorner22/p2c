"""G1 deterministic verbatim reconciliation and critical-token screening."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

from p2c.config import EngineConfig
from p2c.models import (
    Discrepancy,
    DiscrepancyKind,
    EvidenceTier,
    GateCheck,
    GateResult,
    Metric,
    Session,
)
from p2c.util import normalize_text

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?")
_CAPITALIZED_RE = re.compile(r"\b[A-Z][A-Za-z]*(?:['’][A-Za-z]+)?\b")
_COMMON_CAPITALIZED_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "but", "by", "for", "from", "he", "her", "his", "i",
    "if", "in", "it", "its", "let", "may", "my", "no", "of", "on", "or", "our", "she", "so", "the",
    "their", "there", "they", "this", "that", "these", "those", "to", "we", "what", "when", "where",
    "which", "who", "why", "will", "with", "you", "your", "yes", "okay",
})


def _tokens(text: str) -> list[str]:
    return [token.casefold().replace("’", "'") for token in _TOKEN_RE.findall(text)]


def _name_entities(text: str) -> list[str]:
    entities: list[str] = []
    for match in _CAPITALIZED_RE.finditer(text):
        before = text[:match.start()].rstrip()
        is_sentence_initial = not before or before.endswith((".", "!", "?"))
        value = match.group(0)
        if not is_sentence_initial and value.casefold() not in _COMMON_CAPITALIZED_WORDS:
            entities.append(value)
    return entities


def critical_tokens(text: str, cfg: EngineConfig) -> dict[str, list[str]]:
    """Extract G1-sensitive token classes (Basis: leading-contamination)."""
    output: dict[str, list[str]] = {}
    for label, definition in cfg.critical_tokens.items():
        if not isinstance(definition, dict):
            continue
        if label == "NAME_ENTITY":
            output[label] = _name_entities(text)
            continue
        words = definition.get("words")
        pattern = definition.get("pattern")
        if isinstance(words, list):
            wanted = {str(word).casefold().replace("’", "'") for word in words}
            output[label] = [token for token in _tokens(text) if token in wanted]
        elif isinstance(pattern, str):
            try:
                matches = list(re.finditer(pattern, text, re.IGNORECASE))
                # "may" is both a month and an ordinary modal verb.  The configured
                # date pattern must not turn "may as well" into a date discrepancy.
                # A lowercase standalone "may" is only date-like when followed by a
                # numeric day; capitalized May remains a month name.
                if label == "DATE_TIME":
                    matches = [
                        match for match in matches
                        if match.group(0).casefold() != "may"
                        or match.group(0) == "May"
                        or bool(re.match(r"\s+\d{1,2}(?:st|nd|rd|th)?\b", text[match.end():]))
                    ]
                output[label] = [match.group(0) for match in matches]
            except re.error:
                output[label] = []
        else:
            output[label] = []
    return output


def _alignment(reference: list[str], hypothesis: list[str]) -> tuple[list[str], dict[str, int]]:
    """Return Levenshtein operations and standard WER components."""
    rows, columns = len(reference) + 1, len(hypothesis) + 1
    costs = [[0] * columns for _ in range(rows)]
    for i in range(rows):
        costs[i][0] = i
    for j in range(columns):
        costs[0][j] = j
    for i in range(1, rows):
        for j in range(1, columns):
            substitution = costs[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1])
            costs[i][j] = min(substitution, costs[i - 1][j] + 1, costs[i][j - 1] + 1)
    operations: list[str] = []
    i, j = len(reference), len(hypothesis)
    counts = {"S": 0, "D": 0, "I": 0, "N": len(reference)}
    while i or j:
        if i and j and reference[i - 1] == hypothesis[j - 1] and costs[i][j] == costs[i - 1][j - 1]:
            operations.append("M")
            i, j = i - 1, j - 1
        elif i and j and costs[i][j] == costs[i - 1][j - 1] + 1:
            operations.append("S")
            counts["S"] += 1
            i, j = i - 1, j - 1
        elif i and costs[i][j] == costs[i - 1][j] + 1:
            operations.append("D")
            counts["D"] += 1
            i -= 1
        else:
            operations.append("I")
            counts["I"] += 1
            j -= 1
    operations.reverse()
    return operations, counts


def wer(reference: str, hypothesis: str) -> tuple[float, dict[str, int]]:
    """Calculate Levenshtein word-error rate (Basis: process-transparency)."""
    _, counts = _alignment(_tokens(reference), _tokens(hypothesis))
    rate = (counts["S"] + counts["D"] + counts["I"]) / counts["N"] if counts["N"] else (0.0 if not _tokens(hypothesis) else 1.0)
    return rate, counts


def _cer(reference: str, hypothesis: str) -> tuple[float, dict[str, int]]:
    reference_chars = list(re.sub(r"\s+", "", normalize_text(reference)))
    hypothesis_chars = list(re.sub(r"\s+", "", normalize_text(hypothesis)))
    _, counts = _alignment(reference_chars, hypothesis_chars)
    rate = (counts["S"] + counts["D"] + counts["I"]) / counts["N"] if counts["N"] else (0.0 if not hypothesis_chars else 1.0)
    return rate, counts


def _critical_kind(label: str) -> DiscrepancyKind:
    try:
        return DiscrepancyKind(label)
    except ValueError:
        return DiscrepancyKind.OTHER_SUBSTITUTION


def _critical_differences(plaud: str, reference: str, cfg: EngineConfig) -> Iterable[tuple[str, str, str]]:
    plaud_terms, reference_terms = critical_tokens(plaud, cfg), critical_tokens(reference, cfg)
    for label in cfg.critical_tokens:
        actual = list(plaud_terms.get(label, []))
        expected = list(reference_terms.get(label, []))
        actual_counter = Counter(term.casefold() for term in actual)
        expected_counter = Counter(term.casefold() for term in expected)
        missing: list[str] = []
        extra: list[str] = []
        for token, count in (expected_counter - actual_counter).items():
            missing.extend([token] * count)
        for token, count in (actual_counter - expected_counter).items():
            extra.extend([token] * count)
        for index in range(max(len(missing), len(extra))):
            yield label, extra[index] if index < len(extra) else "", missing[index] if index < len(missing) else ""


def _absent_runs(source: list[str], other: set[str], threshold: int = 5) -> list[list[str]]:
    runs: list[list[str]] = []
    current: list[str] = []
    for token in source:
        if token not in other:
            current.append(token)
        else:
            if len(current) >= threshold:
                runs.append(current)
            current = []
    if len(current) >= threshold:
        runs.append(current)
    return runs


def _filler_density(text: str, cfg: EngineConfig) -> tuple[float, int]:
    words = _tokens(text)
    signals = cfg.taxonomy.get("auto_polish_signals", {})
    fillers = signals.get("filler_tokens", []) if isinstance(signals, dict) else []
    normalized = normalize_text(text)
    count = 0
    for filler in fillers:
        phrase = normalize_text(str(filler))
        if phrase:
            count += len(re.findall(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", normalized))
    return (count / len(words) if words else 0.0), len(words)


def reconcile(session: Session, cfg: EngineConfig) -> tuple[GateResult, list[Discrepancy], list[Metric]]:
    """Run G1 reconciliation; no text layer is overwritten (Basis: leading-contamination)."""
    gate = GateResult(gate_id="verbatim_reconciliation")
    discrepancies: list[Discrepancy] = []
    compared = 0
    total_counts = {"S": 0, "D": 0, "I": 0, "N": 0}
    total_char_counts = {"S": 0, "D": 0, "I": 0, "N": 0}
    omission_ids: set[str] = set()
    hallucination_count = 0

    for utterance in session.utterances:
        comparator = utterance.reference_text or utterance.independent_asr_text
        layer = "plaud_vs_reference" if utterance.reference_text else "plaud_vs_independent_asr"
        if not comparator:
            continue
        compared += 1
        _, word_counts = _alignment(_tokens(comparator), _tokens(utterance.plaud_text))
        _, char_counts = _cer(comparator, utterance.plaud_text)
        for key in total_counts:
            total_counts[key] += word_counts[key]
            total_char_counts[key] += char_counts[key]
        for label, actual, expected in _critical_differences(utterance.plaud_text, comparator, cfg):
            invert = bool(cfg.critical_tokens.get(label, {}).get("inverts_meaning", False))
            discrepancies.append(Discrepancy(
                utterance_id=utterance.utterance_id, start_ms=utterance.start_ms, end_ms=utterance.end_ms,
                verbatim_quote=utterance.plaud_text, matched_text=actual or expected,
                rule_id=f"G1-CRITICAL-{label}", detector="rule:critical-token-diff",
                confidence=1.0, evidence_tier=EvidenceTier.MEASUREMENT, kind=_critical_kind(label),
                plaud_span=actual, reference_span=expected, is_critical=True, inverts_meaning=invert,
                layer_compared=layer,
            ))
        for run in _absent_runs(_tokens(comparator), set(_tokens(utterance.plaud_text))):
            omission_ids.add(utterance.utterance_id)
            discrepancies.append(Discrepancy(
                utterance_id=utterance.utterance_id, start_ms=utterance.start_ms, end_ms=utterance.end_ms,
                verbatim_quote=" ".join(run), matched_text=" ".join(run), rule_id="G1-OMISSION-RUN",
                detector="rule:omission-screen", confidence=1.0, evidence_tier=EvidenceTier.MEASUREMENT,
                kind=DiscrepancyKind.OMISSION, plaud_span="", reference_span=" ".join(run), layer_compared=layer,
            ))
        for run in _absent_runs(_tokens(utterance.plaud_text), set(_tokens(comparator))):
            hallucination_count += 1
            discrepancies.append(Discrepancy(
                utterance_id=utterance.utterance_id, start_ms=utterance.start_ms, end_ms=utterance.end_ms,
                verbatim_quote=" ".join(run), matched_text=" ".join(run), rule_id="G1-INSERTION-RUN",
                detector="rule:insertion-screen", confidence=1.0, evidence_tier=EvidenceTier.MEASUREMENT,
                kind=DiscrepancyKind.INSERTION_HALLUCINATION_CANDIDATE, plaud_span=" ".join(run), reference_span="",
                layer_compared=layer, is_critical=True,
            ))

    combined_plaud = " ".join(utterance.plaud_text for utterance in session.utterances)
    filler_density, word_count = _filler_density(combined_plaud, cfg)
    polish = cfg.taxonomy.get("auto_polish_signals", {})
    min_words = int(polish.get("zero_filler_min_words", 400)) if isinstance(polish, dict) else 400
    threshold = float(polish.get("low_filler_density_threshold", 0.002)) if isinstance(polish, dict) else 0.002
    if word_count >= min_words and filler_density < threshold:
        basis = f"filler density {filler_density:.4f} below configured {threshold:.4f} across {word_count} words"
        session.plaud.auto_polish_suspected = True
        session.plaud.auto_polish_basis.append(basis)
        discrepancies.append(Discrepancy(
            utterance_id="", start_ms=0, end_ms=session.transcript_duration_ms, verbatim_quote="",
            rule_id="G1-POLISH-NORMALIZATION", detector="rule:auto-polish", confidence=1.0,
            evidence_tier=EvidenceTier.MEASUREMENT, kind=DiscrepancyKind.POLISH_NORMALIZATION,
            plaud_span="", reference_span="", layer_compared="plaud_session", notes=[basis],
        ))

    if compared == 0:
        gate.add(GateCheck("independent_verification", False,
                           "No independent verification layer was supplied; all spans are unverified.", False))
    else:
        gate.add(GateCheck("independent_verification", True, f"Compared {compared} utterance(s) against a reference or independent ASR layer."))
    unresolved = [item for item in discrepancies if item.is_critical and item.review_status == "unreviewed"]
    gate.add(GateCheck("critical_token_discrepancies", not unresolved,
                       "No unresolved critical-token discrepancies." if not unresolved else f"{len(unresolved)} unresolved critical-token discrepancy/discrepancies require review.", True))

    wer_rate = ((total_counts["S"] + total_counts["D"] + total_counts["I"]) / total_counts["N"]
                if total_counts["N"] else None)
    cer_rate = ((total_char_counts["S"] + total_char_counts["D"] + total_char_counts["I"]) / total_char_counts["N"]
                if total_char_counts["N"] else None)
    omitted_ms = sum(
        utterance.duration_ms
        for utterance in session.utterances
        if utterance.utterance_id in omission_ids
    )
    negations = sum(1 for item in discrepancies if item.kind is DiscrepancyKind.NEGATION)
    critical = sum(1 for item in discrepancies if item.is_critical)
    metrics = [
        Metric("wer", wer_rate, "ratio", components={key: float(value) for key, value in total_counts.items()}, basis="process-transparency"),
        Metric("cer", cer_rate, "ratio", components={key: float(value) for key, value in total_char_counts.items()}, basis="process-transparency"),
        Metric("critical_token_error_count", critical, "count", basis="leading-contamination"),
        Metric("negation_error_count", negations, "count", basis="leading-contamination"),
        Metric("omission_ms_total", omitted_ms, "ms", basis="process-transparency"),
        Metric("hallucination_candidate_count", hallucination_count, "count", basis="process-transparency"),
        Metric("filler_density", filler_density, "ratio", basis="process-transparency"),
    ]
    return gate, discrepancies, metrics
