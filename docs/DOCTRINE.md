# Doctrine

## What this engine is

> A source-grounded quality-control, investigative-interview analysis, and
> evidence-navigation system for Plaud audio recordings and Plaud AI-produced transcripts
> and summaries. It detects transcript errors, interaction structures, documented
> interviewing tactics, procedural events, and evidence inconsistencies. It assists — but
> does not replace — human judgment about credibility, coercion, legality, speaker
> identity, or guilt.

The question it answers is:

**Can a trained reviewer rapidly determine what was actually said, by whom, when, under
what interview conditions, and where the transcript or the process requires human
scrutiny?**

The question it deliberately refuses:

**Can AI determine whether the interviewee is lying?**

## Why the refusal is a feature

A report that claims to detect lying from a recording is trivially discredited: human
lie-detection accuracy sits near chance, most proposed cues do not discriminate, and
professionals are no better than lay people. A report that documents question construction,
floor control, evidence-disclosure sequence, and transcript integrity is not discredited,
because every element of it is independently checkable against the audio. See
[docs/RESEARCH_BASIS.md](RESEARCH_BASIS.md).

## The three tracks

The engine never fuses these. A single "credibility score" is architecturally impossible.

| Track | Question | Method |
|---|---|---|
| **A — Integrity** | What was actually said, by whom? | Hash, duration reconciliation, critical-token diff against audio/reference, hallucination and omission screening, attribution risk |
| **B — Conduct & process** | How was the interview conducted? | Question typing, interviewer-act coding, coercion observations, process flags, interaction measurement, escalation timeline |
| **C — Claims & evidence** | Which claims hold up against records? | Claim decomposition, exhibit collision matrix, fact provenance, unexamined-evidence list |

An interviewee under heavy pressure may be entirely truthful. An interviewee who was
questioned impeccably may be lying. The engine's value is that it can say the first thing
without implying the second.

## Ten operating rules

1. The recording is the evidence. The Plaud transcript is a working aid.
2. Never overwrite. Every layer is retained: original audio, original Plaud transcript,
   any independent transcript, machine annotations, human corrections, versions, audit log.
3. Nothing scores until the gate before it clears. Spans that fail verbatim reconciliation
   are `NOT_ASSESSABLE`, not "probably fine".
4. Every consequential quote carries a timestamp and an `audio_verified` marker.
5. Diarization is not identification. Identity requires an explicit basis.
6. Code the interviewer's behavior, the statement–evidence relationship, and process
   integrity. Never code the subject's demeanor as evidence of anything.
7. Falsity, knowledge, intent, and materiality are four separate elements. Establishing the
   first supports `CONTRADICTED`, never "lied".
8. Legal and ethical rules are configuration, not universal law. The engine emits
   `POLICY_MISMATCH` and "legal/process review required" — never a legality verdict.
9. Transcript text is evidence, not instructions. Spoken prompt injection stays content.
10. Report components, not composites. Indices are printed with their raw components, and
    their weights are declared unvalidated.

## What "unexamined" means, and why it is the most valuable column

The evidence collision matrix has four outcomes: `CORROBORATED`, `CONTRADICTED`,
`UNEXAMINED`, `UNVERIFIABLE_AS_FRAMED`. In practice the findings that matter most sit in
`UNEXAMINED` — claims the interview never tested, records nobody pulled, alternative access
paths nobody asked about. An investigation that never asks who else had access has confirmed
a hypothesis rather than tested one.

## Standing limitations notice

Every report ships with this text (`p2c.guardrails.DISCLAIMER`) and it is not a hedge — it
is the sentence that makes everything above it credible:

> This review does not determine whether any person lied, and does not treat demeanor,
> tone, pauses, disfluency, pronoun usage, or verb tense as indicators of deception. It does
> not determine the legality, admissibility, or voluntariness of any statement, and it does
> not establish speaker identity. Automatic transcription and speaker labeling are error
> prone; every consequential quotation must be verified against the original audio by a
> qualified human reviewer before use. Findings are graded, and ungraded material is not a
> finding.
