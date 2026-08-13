"""Claim/exhibit collision matrix (Basis: statement-evidence-consistency)."""
from __future__ import annotations

import re

from p2c.config import EngineConfig
from p2c.models import CollisionOutcome, EvidenceLink, EvidenceTier, Exhibit, GateCheck, GateResult
from p2c.util import content_words, token_set_similarity

_NUMBER = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
_DATE = re.compile(
    r"\b(?:\d{1,2}(?:st|nd|rd|th)|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|january|february|march|april|may|june|july|august|"
    r"september|october|november|december|first|second|third|fourth|fifth|sixth|"
    r"seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|"
    r"sixteenth|seventeenth|eighteenth|nineteenth|twentieth|yesterday|today|tomorrow|last\s+"
    r"(?:week|month|year))\b",
    re.I,
)
_IDENTIFIER = re.compile(
    r"\b[A-Z]{2,}[-#]?\d{2,}\b|\b(?:account|invoice|claim|patient|check|txn|transaction)\s*#?\s*\d+\b",
    re.I,
)
_SYSTEM = re.compile(r"\b(?:audit\s+log|payment\s+log|day[- ]sheet|log|ledger|system|software|database)\b", re.I)
_PERSON = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b")
_WORD_NUMBER = re.compile(
    r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|and)\s*)+\b",
    re.I,
)
_ONES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_NON_NAMES = {"Okay", "No", "Yes", "That", "This", "The", "If", "I", "We", "It"}
_ORDINAL = {
    "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",
    "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10", "eleventh": "11",
    "twelfth": "12", "thirteenth": "13", "fourteenth": "14", "fifteenth": "15",
    "sixteenth": "16", "seventeenth": "17", "eighteenth": "18", "nineteenth": "19",
    "twentieth": "20",
}


def _normal_number(value: str) -> str:
    return str(float(value.replace(",", ""))).rstrip("0").rstrip(".")


def _word_number_value(value: str) -> str | None:
    total = current = 0
    for token in value.casefold().split():
        if token in _ONES:
            current += _ONES[token]
        elif token in _TENS:
            current += _TENS[token]
        elif token == "hundred":
            current = max(1, current) * 100
        elif token == "thousand":
            total += max(1, current) * 1000
            current = 0
        elif token == "and":
            continue
        else:
            return None
    return str(total + current) if total + current else None


def _anchors(text: str) -> dict[str, set[str]]:
    """Return only concrete cross-record anchors, never generic content words."""
    def date_value(value: str) -> str:
        value = value.casefold()
        if value in _ORDINAL:
            return _ORDINAL[value]
        ordinal = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)", value)
        return ordinal.group(1) if ordinal else value
    dates = {date_value(match.group(0)) for match in _DATE.finditer(text)}
    identifiers = {match.group(0).casefold() for match in _IDENTIFIER.finditer(text)}
    systems = {match.group(0).casefold().replace(" ", "-") for match in _SYSTEM.finditer(text)}
    people = {
        match.group(0) for match in _PERSON.finditer(text)
        if match.group(0) not in _NON_NAMES
    }
    # A numeric date such as "18th" must not also be treated as an amount.
    date_spans = {match.group(0) for match in _DATE.finditer(text)}
    amounts = {
        _normal_number(match.group(0)) for match in _NUMBER.finditer(text)
        if match.group(0) not in date_spans and not re.search(r"(?:st|nd|rd|th)$", match.group(0), re.I)
    }
    for match in _WORD_NUMBER.finditer(text):
        parsed = _word_number_value(match.group(0))
        if parsed and match.group(0).casefold() not in dates:
            amounts.add(parsed)
    # "No entry references 340" records an absence of that value; it cannot create
    # a shared amount anchor or corroborate a claim of 340.
    for absent in re.finditer(r"\bno\s+(?:entry|record|reference)[^.]{0,100}", text, re.I):
        fragment = absent.group(0)
        amounts.difference_update(_normal_number(match.group(0)) for match in _NUMBER.finditer(fragment))
        amounts.difference_update(
            parsed for match in _WORD_NUMBER.finditer(fragment)
            if (parsed := _word_number_value(match.group(0)))
        )
    return {"date": dates, "identifier": identifiers, "system": systems, "person": people, "amount": amounts}


def _shared_anchors(left: dict[str, set[str]], right: dict[str, set[str]]) -> list[tuple[str, str]]:
    return [
        (kind, value)
        for kind in ("date", "identifier", "person", "system", "amount")
        for value in sorted(left[kind] & right[kind])
    ]

def _record_amounts(text: str) -> set[str]:
    """Extract values asserted as the record amount, excluding explicit absences."""
    def nearby(cues: str) -> set[str]:
        values: set[str] = set()
        for match in re.finditer(cues, text, re.I):
            fragment = text[max(0, match.start() - 60):match.end() + 60]
            if re.search(r"\bno\s+(?:entry|record|reference)", fragment, re.I):
                continue
            candidates: list[tuple[int, str]] = []
            for number in _NUMBER.finditer(text):
                if re.search(r"(?:st|nd|rd|th)$", number.group(0), re.I):
                    continue
                candidates.append((abs(number.start() - match.start()), _normal_number(number.group(0))))
            for words in _WORD_NUMBER.finditer(text):
                parsed = _word_number_value(words.group(0))
                if parsed:
                    candidates.append((abs(words.start() - match.start()), parsed))
            if candidates:
                nearest = min(distance for distance, _ in candidates)
                values.update(value for distance, value in candidates if distance == nearest)
        return values
    # Record-condition language is more specific than a broad "payment" mention
    # in an exhibit title or date range.
    values = nearby(r"\b(?:variance|missing|short|dollars?|amount)\b")
    return values or nearby(r"\b(?:payment|ledger)\b")


def _matched(claim, exhibit) -> bool:
    words = set(content_words(claim.text))
    exhibit_words = set(content_words(" ".join([exhibit.description, exhibit.content_summary or "", *exhibit.keywords])))
    return bool(words & exhibit_words) or token_set_similarity(claim.text, exhibit.content_summary or exhibit.description) >= .22


def _context_text(claim) -> str:
    """Use explicitly retained immediate interview context only for deictic claims."""
    if not re.search(r"\b(?:that|this|what\s+the\s+(?:log|record|system)|if\s+the\s+(?:log|record|system))\b", claim.text, re.I):
        return ""
    return next((note.removeprefix("immediate_interviewer_context: ") for note in claim.notes
                 if note.startswith("immediate_interviewer_context: ")), "")


def match(claims, exhibits: list[Exhibit], cfg: EngineConfig) -> tuple[GateResult, list[EvidenceLink]]:
    """Match claims only when a concrete anchor permits a bounded comparison."""
    links: list[EvidenceLink] = []
    for claim in claims:
        if not claim.verifiable_details:
            links.append(EvidenceLink(
                claim.claim_id, None, CollisionOutcome.UNVERIFIABLE_AS_FRAMED,
                "Claim contains no nameable record, person, date, amount, system, or location.", .9,
            ))
            continue
        candidates = [exhibit for exhibit in exhibits if _matched(claim, exhibit)]
        if not candidates:
            links.append(EvidenceLink(
                claim.claim_id, None, CollisionOutcome.UNEXAMINED,
                "No exhibit matched the claim's content words.", .7,
            ))
            continue
        context = _context_text(claim)
        claim_anchors = _anchors(f"{claim.text} {context}")
        for exhibit in candidates:
            exhibit_text = " ".join([exhibit.description, exhibit.content_summary or "", *exhibit.keywords])
            shared = _shared_anchors(claim_anchors, _anchors(exhibit_text))
            if not exhibit.authenticated:
                outcome = CollisionOutcome.UNEXAMINED
                basis = f"Matched EX-{exhibit.exhibit_id.removeprefix('EX-')} is not authenticated and cannot support a collision outcome."
            elif not shared:
                outcome = CollisionOutcome.UNEXAMINED
                basis = f"Authenticated {exhibit.exhibit_id} has no shared specific anchor with the claim."
            else:
                anchor_kind, anchor = shared[0]
                claim_values = _record_amounts(f"{claim.text} {context}")
                exhibit_values = _record_amounts(exhibit_text)
                # A value conflict needs a *different* shared binding anchor (for example,
                # 340 and 314 both tied to the 18th), not merely unrelated bare numbers.
                binding = next(((kind, value) for kind, value in shared if kind != "amount"), None)
                if binding and claim_values and exhibit_values and claim_values.isdisjoint(exhibit_values):
                    outcome = CollisionOutcome.CONTRADICTED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{binding[1]}'; "
                        f"claim/interview context states {sorted(claim_values)[0]} while exhibit content states "
                        f"{sorted(exhibit_values)[0]} variance."
                    )
                elif anchor_kind == "amount" or (claim_values & exhibit_values):
                    outcome = CollisionOutcome.CORROBORATED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{anchor}'; "
                        "exhibit content states a matching anchored value."
                    )
                else:
                    outcome = CollisionOutcome.UNEXAMINED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{anchor}', "
                        "but no comparable value is stated."
                    )
            links.append(EvidenceLink(
                claim.claim_id, exhibit.exhibit_id, outcome, basis,
                .85 if exhibit.authenticated else .55, EvidenceTier.INFERENCE,
            ))
    gate = GateResult(gate_id="evidence_collision")
    gate.add(GateCheck("collision_matrix", True, f"Produced {len(links)} claim/exhibit row(s)."))
    return gate, links
