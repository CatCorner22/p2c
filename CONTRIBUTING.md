# Contributing

## Ground rules

1. Read [docs/DOCTRINE.md](docs/DOCTRINE.md) first. The ten operating rules are not
   negotiable, and a pull request that weakens one will be rejected on that basis alone.
2. No field, metric, label, or report line may express or imply a judgment about
   truthfulness, credibility, deception, guilt, legality, admissibility, or voluntariness.
   `p2c.guardrails` enforces the first part mechanically; the rest is on review.
3. Every new detector needs four things: a rule with a stable `rule_id` in
   `config/taxonomy.yaml`, an enum in `src/p2c/models.py`, a `basis:` anchor documented in
   [docs/RESEARCH_BASIS.md](docs/RESEARCH_BASIS.md), and a fixture test.
4. Every reportable item must carry a verbatim quote, a millisecond timestamp, an evidence
   tier, and a detector/rule id. If you cannot quote it, do not report it.
5. Append-only. Never add code that edits or overwrites `layers/00_plaud`.

## Adding a rule

```yaml
# config/taxonomy.yaml
interviewer_acts:
  MY_NEW_ACT:
    - id: A-XX-1
      pattern: "\\b(exact phrasing alternatives)\\b"
      basis: anchor-in-research-basis
```

Then add `MY_NEW_ACT` to `InterviewerActLabel`, add a section or anchor-index row in
`docs/RESEARCH_BASIS.md`, and add a test that asserts the rule fires on a positive case and
does **not** fire on a near-miss negative case. Negative cases matter more than positive
ones here: a false-positive tactic label in a report about a real person is a serious defect.

## Evidence tiers

Choose conservatively.

| Use | When |
|---|---|
| `OBSERVATION` | The words or the event are literally in the record |
| `MEASUREMENT` | Computed from timing or audio |
| `INFERENCE` | Any interpretation, including sequence-based ones |
| `RESEARCH_ONLY` | Latency, hedging, prosody, speech rate — anything with weak basis |

If you are unsure between `OBSERVATION` and `INFERENCE`, it is `INFERENCE`.

## Tests

```bash
python -m pytest -q
```

Required for any change to detection logic: a fixture with the exact utterance timing, a
positive assertion, and a negative assertion. Required for any change to `report.py`: an
assertion that the disclaimer is present and that no prohibited term appears.

## Style

Python 3.11+, full type hints, dataclasses over dicts, stdlib plus `pyyaml` for core code.
Docstrings on detectors name the research-basis anchor. No printing outside `cli.py`.

## What not to add

- A composite credibility or reliability score of any kind.
- Voice-stress, micro-expression, or prosody-based veracity scoring.
- SCAN-style statement analysis as a detector (its use by an interviewer is an audit
  observation, not a method this engine performs).
- Any automated legality determination.
- Any feature that reads demeanor as evidence.
