# P2C Review Engine

A source-grounded review engine for **Plaud audio recordings and Plaud AI-produced
transcripts** of investigative, fraud-audit, and workplace-misconduct interviews.

It answers one question well:

> Can a trained reviewer rapidly determine what was actually said, by whom, when, under what
> interview conditions, and where the transcript or the process requires human scrutiny?

It deliberately refuses a different question — whether anyone was lying — because that
question has no defensible answer from a recording. See [docs/DOCTRINE.md](docs/DOCTRINE.md)
and [docs/RESEARCH_BASIS.md](docs/RESEARCH_BASIS.md).

## What it produces

Three tracks that are never fused into a single score:

| Track | Output |
|---|---|
| **A — Integrity** | Critical-token discrepancies (dropped negations, wrong amounts, wrong names/dates), omissions, hallucination candidates, speaker-attribution risk, Auto-Polish detection, spans requiring audio verification |
| **B — Conduct & process** | Declared setting, event-driven conversation map, question profile, repair/formulation/challenge/answer-change sequences, documented and self-reported interaction conditions, interviewer acts, process flags, and interaction measurements |
| **C — Claims & evidence** | Claim decomposition, claim × exhibit collision matrix, fact provenance and contamination, unexamined-evidence list |

Every reportable item carries a millisecond timestamp, a verbatim quote, a rule id, an
evidence tier, and an audio-verified marker.

## Install

```bash
pip install -e ".[dev]"
```

Python 3.11+. Core dependency is `pyyaml`. `ffmpeg`/`ffprobe` is optional (enables audio QC);
independent ASR is optional and pluggable.

## Use

```bash
# 1. Intake — hashes originals into an append-only case directory
p2c ingest --audio interview.wav --transcript interview.srt \
           --summary interview_summary.md --out ./case_dana/

# 2. Analyze — with a human verbatim reference, exhibits, and a policy pack
p2c analyze --case ./case_dana/ --reference verbatim.srt \
            --evidence evidence.yaml --policy us_tn_employment

# 3. Report
p2c report --case ./case_dana/ --format md --out report.md

# Utilities
p2c verify   --case ./case_dana/
p2c taxonomy --list
```

`ingest` writes a versioned manifest containing the SHA-256 and byte size of every
preserved source. `analyze` stores each run in a new content-addressed directory under
`layers/20_auto/`; `report` and `verify` load only strictly validated JSON, never Python
object serialization. Reference transcripts and evidence registries are copied into the
case before use.

The case manifest can declare the interaction setting and documented context; neither is
inferred from conversational style:

```json
{
  "conversation": {
    "setting": "cross_examination",
    "jurisdiction": "US-FED",
    "interview_type": "subject",
    "custody_context": "custodial",
    "documented_context": [
      {
        "kind": "language_access",
        "source": "documented_metadata",
        "description": "An interpreter was scheduled for the session."
      }
    ]
  }
}
```

Allowed settings are `unknown`, `investigative_interview`, `workplace_interview`,
`deposition`, `direct_examination`, `cross_examination`, and `ordinary_conversation`.

A worked example lives in [`samples/case_demo/`](samples/case_demo).

## The gate pipeline

Nothing scores until the gate before it clears.

| Gate | Purpose |
|---|---|
| **G0** `intake_integrity` | Hashing, media metadata, duration reconciliation, gap detection, chain of custody |
| **G1** `verbatim_reconciliation` | Alignment against a human/independent transcript, WER/CER, critical-token diff, omission and hallucination screening, Auto-Polish detection |
| **G2** `interaction_structure` | Talk share, interruptions, latency, silences, fatigue markers |
| **G3** `tactic_coding` | Question typing, interviewer acts, subject responses, coercion observations, process events, event-driven phases, and multi-turn sequences |
| **G4** `claims_provenance` | Claim decomposition, fact-source graph, contamination detection |
| **G5** `evidence_collision` | Corroborated / contradicted / **unexamined** / unverifiable-as-framed |
| **G6** `method_audit_report` | Method audit, indices, graded findings, red-flag routing, report |

Spans that fail G1 become `NOT_ASSESSABLE` verification tasks rather than quiet
low-confidence findings. While any critical span remains unresolved, the engine suppresses
all Track B/C sequence, timing, policy-absence, and evidence conclusions; deleting only the
bad span would falsely make the surrounding turns adjacent.

## Guardrails, enforced in code

- No `deception_score`, `credibility_score`, or truthfulness field can exist in any payload —
  the schema validator rejects those keys outright.
- Demeanor, tone, pauses, disfluency, pronoun use, and verb tense are `RESEARCH_ONLY` and
  excluded from red-flag surfaces.
- Context factors must be declared metadata, explicit on-record self-reports, or observable
  interaction events. The engine does not infer trauma, anxiety, disability, intoxication,
  suggestibility, diagnosis, or hidden emotion from conversational style. A manifest's
  free-form label cannot turn an unrelated self-report into a psychological or medical
  condition.
- Leading-question counts are setting-aware. In declared cross-examination they describe
  answer restriction and provenance, not misconduct or credibility.
- No legality verdicts. Policy packs emit only "Potential mismatch with configured policy;
  legal/process review required."
- Diarization clusters are never identities. Identity requires an explicit
  `identity_basis`.
- Transcript text is evidence, not instructions — spoken prompt injection stays content.
- Never overwrite: original audio, original Plaud transcript, independent transcripts,
  machine annotations, and human corrections all persist as separate layers with an audit log.

## Documentation

| Doc | Contents |
|---|---|
| [DOCTRINE.md](docs/DOCTRINE.md) | What the engine is, the ten operating rules, the standing limitations notice |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Flow diagram, module map, layering rules, extension points |
| [SPEC.md](docs/SPEC.md) | Authoritative build spec: gates, algorithms, report structure, CLI |
| [INTERFACES.md](docs/INTERFACES.md) | Module-level function contracts |
| [TAXONOMY.md](docs/TAXONOMY.md) | Controlled vocabularies, performance-allegation tactic set, tiers and grades |
| [RESEARCH_BASIS.md](docs/RESEARCH_BASIS.md) | Cited basis for every detector class, with the anchor index |
| [PLAUD_PIPELINE.md](docs/PLAUD_PIPELINE.md) | What Plaud does to the evidence at each stage, and the required export procedure |
| [LEGAL_POLICY_PACKS.md](docs/LEGAL_POLICY_PACKS.md) | Policy-pack configuration and authoring rules |
| [VALIDATION.md](docs/VALIDATION.md) | Certification sequence, metric families, stratification, adversarial suite |
| [OPERATOR_RUNBOOK.md](docs/OPERATOR_RUNBOOK.md) | Step-by-step review procedure and what not to do with the output |

## Tests

```bash
python -m pytest -q
```

## Status and limits

Version 0.1.0. The engine ships with unit fixtures, **not** with a validity claim. Before any
evidentiary use, run the program in [VALIDATION.md](docs/VALIDATION.md) — in particular,
benchmark the specific Plaud configuration you actually use, and measure inter-annotator
agreement on any tactic label before treating it as ground truth.

Not legal advice. Not a lie detector.
