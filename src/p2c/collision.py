"""Claim/exhibit collision matrix (Basis: statement-evidence-consistency)."""
from __future__ import annotations

import re

from p2c.config import EngineConfig
from p2c.models import (
    CollisionOutcome,
    EvidenceLink,
    EvidenceTier,
    Exhibit,
    GateCheck,
    GateResult,
)
from p2c.util import content_words, token_set_similarity

_NUMBER = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
_DATE = re.compile(
    r"\b(?:\d{1,2}(?:st|nd|rd|th)|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|january|february|march|april|may|june|july|august|"
    r"september|october|november|december|first|second|third|fourth|fifth|sixth|"
    r"seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|"
    r"sixteenth|seventeenth|eighteenth|nineteenth|twentieth|yesterday|today|tomorrow|last\s+"
    r"(?:week|month|year))\b",
    re.IGNORECASE,
)
_IDENTIFIER = re.compile(
    r"\b[A-Z]{2,}[-#]?\d{2,}\b|\b(?:account|invoice|claim|patient|check|txn|transaction)\s*#?\s*\d+\b",
    re.IGNORECASE,
)
_SYSTEM = re.compile(r"\b(?:audit\s+log|payment\s+log|day[- ]sheet|log|ledger|system|software|database)\b", re.IGNORECASE)
_PERSON = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b")
_WORD_NUMBER = re.compile(
    r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|and)\s*)+\b",
    re.IGNORECASE,
)
_ONES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_NON_NAMES = {
    "Okay", "No", "Yes", "That", "This", "The", "If", "I", "We", "It",
    "Account", "Audit", "Database", "Invoice", "Ledger", "Log", "Payment",
    "Record", "Software", "System", "Transaction",
}
_NEGATION = re.compile(
    r"\b(?:no|not|never|none|nothing|nobody|neither|nor|cannot|can't|couldn't|"
    r"didn't|doesn't|don't|hadn't|hasn't|haven't|isn't|wasn't|weren't|won't|"
    r"wouldn't|without)\b",
    re.IGNORECASE,
)
_PROPOSITION_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+(?:\.\d+)?", re.IGNORECASE)
_PROPOSITION_NOISE = {
    "a", "an", "the", "dollar", "dollars", "record", "records", "said", "says",
    "show", "showed", "shows", "state", "stated", "states", "indicate",
    "indicated", "indicates",
}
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
    date_matches = list(_DATE.finditer(text))
    identifier_matches = list(_IDENTIFIER.finditer(text))
    dates = {date_value(match.group(0)) for match in date_matches}
    identifiers = {match.group(0).casefold() for match in identifier_matches}
    systems = {match.group(0).casefold().replace(" ", "-") for match in _SYSTEM.finditer(text)}
    people = {
        match.group(0) for match in _PERSON.finditer(text)
        if match.group(0) not in _NON_NAMES
    }
    # A numeric date such as "18th" must not also be treated as an amount.
    bound_number_spans = [match.span() for match in [*date_matches, *identifier_matches]]
    amounts = {
        _normal_number(match.group(0)) for match in _NUMBER.finditer(text)
        if not any(start <= match.start() and match.end() <= end for start, end in bound_number_spans)
        and not re.search(r"(?:st|nd|rd|th)$", match.group(0), re.IGNORECASE)
    }
    for match in _WORD_NUMBER.finditer(text):
        parsed = _word_number_value(match.group(0))
        if parsed and match.group(0).casefold() not in dates:
            amounts.add(parsed)
    # "No entry references 340" records an absence of that value; it cannot create
    # a shared amount anchor or corroborate a claim of 340.
    for absent in re.finditer(r"\bno\s+(?:entry|record|reference)[^.]{0,100}", text, re.IGNORECASE):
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

def _matched(claim, exhibit) -> bool:
    words = set(content_words(claim.text))
    exhibit_words = set(content_words(" ".join([exhibit.description, exhibit.content_summary or "", *exhibit.keywords])))
    return bool(words & exhibit_words) or token_set_similarity(claim.text, exhibit.content_summary or exhibit.description) >= .22


def _context_text(claim) -> str:
    """Use explicitly retained immediate interview context only for deictic claims."""
    if not re.search(r"\b(?:that|this|what\s+the\s+(?:log|record|system)|if\s+the\s+(?:log|record|system))\b", claim.text, re.IGNORECASE):
        return ""
    return next((note.removeprefix("immediate_interviewer_context: ") for note in claim.notes
                 if note.startswith("immediate_interviewer_context: ")), "")


def _person_bindings(text: str) -> set[str]:
    """Return named participants so actor/object substitutions cannot compare as equal."""
    return {
        match.group(0).casefold()
        for match in _PERSON.finditer(text)
        if match.group(0) not in _NON_NAMES
    }


def _proposition_signature(text: str) -> tuple[str, ...]:
    """Build a conservative ordered signature with amount values replaced by slots.

    Actor pronouns, verbs, prepositions, named objects, dates, and identifiers remain in
    place.  Only articles, currency units, and narrow record-attribution verbs are ignored.
    This intentionally declines paraphrase matching.
    """
    amounts = _anchors(text)["amount"]

    def number_slot(match: re.Match[str]) -> str:
        value = _normal_number(match.group(0))
        return " amountslot " if value in amounts else f" {match.group(0)} "

    normalized = _NUMBER.sub(number_slot, text.casefold())

    def word_number_slot(match: re.Match[str]) -> str:
        value = _word_number_value(match.group(0))
        return " amountslot " if value and value in amounts else match.group(0)

    normalized = _WORD_NUMBER.sub(word_number_slot, normalized)
    return tuple(
        token
        for token in _PROPOSITION_TOKEN.findall(normalized)
        if token not in _PROPOSITION_NOISE
    )


def _narrowly_aligned(left: str, right: str) -> bool:
    """Accept only the same narrow proposition, including actor/object and polarity."""
    if bool(_NEGATION.search(left)) != bool(_NEGATION.search(right)):
        return False
    if _person_bindings(left) != _person_bindings(right):
        return False
    left_signature = _proposition_signature(left)
    return bool(left_signature) and left_signature == _proposition_signature(right)


def _exhibit_proposition_text(exhibit) -> str:
    """Prefer asserted exhibit content over its catalog description for semantics."""
    return " ".join([exhibit.content_summary or exhibit.description, *exhibit.keywords])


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
            exhibit_text = _exhibit_proposition_text(exhibit)
            exhibit_anchors = _anchors(exhibit_text)
            shared = _shared_anchors(claim_anchors, exhibit_anchors)
            if not exhibit.authenticated:
                outcome = CollisionOutcome.UNEXAMINED
                basis = f"Matched EX-{exhibit.exhibit_id.removeprefix('EX-')} is not authenticated and cannot support a collision outcome."
            elif not shared:
                outcome = CollisionOutcome.UNEXAMINED
                basis = f"Authenticated {exhibit.exhibit_id} has no shared specific anchor with the claim."
            else:
                _, anchor = shared[0]
                claim_values = claim_anchors["amount"]
                exhibit_values = exhibit_anchors["amount"]
                binding = next(
                    (
                        (kind, value)
                        for kind, value in shared
                        if kind in {"date", "identifier", "person"}
                    ),
                    None,
                )
                aligned_conflict = (
                    binding is not None
                    and len(claim_values) == 1
                    and len(exhibit_values) == 1
                    and claim_values.isdisjoint(exhibit_values)
                    and not _NEGATION.search(claim.text)
                    and not _NEGATION.search(exhibit_text)
                    and _narrowly_aligned(claim.text, exhibit_text)
                )
                if aligned_conflict and binding is not None:
                    outcome = CollisionOutcome.CONTRADICTED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{binding[1]}'; "
                        f"claim states {min(claim_values)} while exhibit content states "
                        f"{min(exhibit_values)} for the same narrowly aligned proposition."
                    )
                elif (
                    len(claim_values) == 1
                    and len(exhibit_values) == 1
                    and claim_values == exhibit_values
                    and _narrowly_aligned(claim.text, exhibit_text)
                ):
                    outcome = CollisionOutcome.CORROBORATED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{anchor}'; "
                        "exhibit content states a matching anchored value with aligned relational language and polarity."
                    )
                else:
                    outcome = CollisionOutcome.UNEXAMINED
                    basis = (
                        f"Authenticated {exhibit.exhibit_id} and the claim share anchor '{anchor}', "
                        "but no aligned predicate/polarity comparison supports corroboration or contradiction."
                    )
            links.append(EvidenceLink(
                claim.claim_id, exhibit.exhibit_id, outcome, basis,
                .85 if exhibit.authenticated else .55, EvidenceTier.INFERENCE,
            ))
    gate = GateResult(gate_id="evidence_collision")
    gate.add(GateCheck("collision_matrix", True, f"Produced {len(links)} claim/exhibit row(s)."))
    return gate, links
