# Operator runbook

For the person actually reviewing a recording. Follow the order. The order is the control.

## 0. Before you touch anything

- Do **not** re-transcribe, merge, edit, or rename the Plaud file you intend to review.
  Re-transcription is destructive: it replaces the transcript, overwrites the summary, and
  deletes notes.
- Export first, analyze second. See [PLAUD_PIPELINE.md](PLAUD_PIPELINE.md) for the required
  export procedure (original WAV, raw unpolished transcript, SRT with timestamps and speaker
  labels, summary separately).
- Record the metadata you cannot recover later: device model, app and firmware version,
  language setting, whether Auto Polish was on, whether the file was re-transcribed or
  merged.

## 1. Intake

```bash
p2c ingest \
  --audio  ./originals/interview.wav \
  --transcript ./originals/interview.srt \
  --summary ./originals/interview_summary.md \
  --out ./case_dana_0818/
```

The case directory is append-only:

```
case_dana_0818/
  manifest.json
  layers/00_plaud/      original Plaud export, hashed, never edited
  layers/10_reference/  human verbatim transcript, when produced
  layers/20_auto/       immutable timestamped/content-addressed machine-analysis runs
  layers/30_human/      reviewer corrections and adjudications
  audit.log
  reports/
```

Check the G0 block: hash present, duration reconciled, gaps listed. A duration mismatch is
an integrity issue, not a rounding artifact — resolve it before continuing.

`p2c verify` recomputes hashes for preserved files and their `artifacts.jsonl` indexes, but
those sidecar indexes are not independently signed or anchored outside the case directory.
A person able to rewrite both an artifact and its index can therefore defeat that local
check. For adversarial chain-of-custody needs, retain the manifest/index digest in a signed
or access-controlled external audit system.

## 2. Assign roles and identities

Edit `manifest.json` speakers. Two separate fields, deliberately:

* `speaker_cluster` — what the diarizer produced. Never a person.
* `speaker_identity` + `identity_basis` — who it is and how you know.

Example:

```json
"speakers": [
  {"speaker_cluster": "Speaker 1", "role": "interviewer"},
  {
    "speaker_cluster": "Speaker 2",
    "role": "subject",
    "speaker_identity": "Name confirmed by reviewer",
    "identity_basis": "manual_confirmed_against_audio"
  }
]
```

There is no name-based role inference. If the manifest does not assign a role and the
literal cluster label is not `Interviewer`, `Subject`, or `Second Interviewer`, that
speaker remains `unknown` and is excluded from conduct metrics.

The engine will refuse to print an identity whose basis is `diarization_only` or
`plaud_auto_label`. To report an identity, listen to the audio and set
`manual_confirmed_against_audio`, or point at an on-record self-identification.

### Declare the conversation setting and context

In the same manifest, set `conversation.setting` explicitly. Use `unknown` when the record
does not establish whether the exchange was an investigative interview, workplace
interview, deposition, direct examination, cross-examination, or ordinary conversation.
Do not choose a setting merely because the questions are leading.

Add `conversation.documented_context` only for sourced facts such as interpreter use,
language access, documented sleep loss, stated pain, or another factor relevant to human
interpretation. Use `source: documented_metadata`, or use `self_reported_on_record` with a
valid `utterance_id`. Do not enter inferred anxiety, trauma, disability, intoxication,
suggestibility, diagnosis, or hidden emotion.

## 3. Verbatim reconciliation — the gate that actually protects you

This is where most real errors are caught. Produce a human verbatim transcript for every span
you intend to quote, preserving fillers, hedges, false starts, self-corrections, and timed
silences. Then:

```bash
p2c analyze --case ./case_dana_0818/ --reference ./originals/verbatim.srt \
            --evidence ./originals/evidence.yaml --policy us_tn_employment
```

The reference transcript and evidence registry are copied into `layers/10_reference/`
with content-addressed filenames before analysis.

Prioritize these for word-for-word checking, in this order:

1. **Negations.** A dropped "not", "never", or "didn't" inverts the meaning of the sentence.
   This is the cheapest, highest-yield check in the entire process.
2. Numbers, money, dates, times, identifiers.
3. Names.
4. Short answers — "yes", "okay", "I guess" — and who they are attributed to.
5. Any interviewer summary the subject allegedly accepted.
6. Any span with dense pauses, where transcription hallucination risk is highest.

If G1 blocks, it is doing its job. Resolve or mark each critical discrepancy; unresolved
spans come out as `NOT_ASSESSABLE`, and Track B/C analysis remains suppressed until the
critical transcript discrepancies are resolved against the audio.

## 4. Read the report in track order, not in interest order

Track A first (what was said), then Track C (what the records show), then Track B (how it was
conducted). Reading B first is how people talk themselves into conclusions.

## 5. Verify every quote you intend to use

Click through to the audio. Mark `audio_verified`. The report prints an unverified marker on
anything you have not confirmed, and that marker is the difference between a document that
survives adversarial review and one that does not.

## 6. What to do with each red-flag class

| Class | Action |
|---|---|
| `CRITICAL_FACTUAL_INTEGRITY` | Stop. Verify against audio before any summary, quotation, or onward use |
| `CRITICAL_PROCESS` | Escalate to counsel or the process owner with the timestamp and quote. Do not characterize it yourself |
| `HIGH_INVESTIGATIVE` | Pull the context window either side and check the fact-provenance entry for who said it first |
| `MODERATE_INTERACTIONAL` | Pattern reporting only. Do not convert a rate into an allegation |
| `RESEARCH_ONLY` | Leave it alone. It is displayed for completeness and proves nothing |

## 7. Things you must not do with this output

- Do not state or imply that anyone lied. The engine cannot support it and neither can the
  literature.
- Do not treat an `ADMISSION` label as a reliable admission, particularly inside a
  post-confrontation window.
- Do not treat a high Interaction Pressure Index as coercion. Report the components.
- Do not treat the Plaud AI summary as evidence of what was said. It is a comparison artifact,
  and it does not update when the transcript is corrected.
- Do not present an index without its components and its unvalidated-weights caveat.

## 8. Comparing the record against later documents

One of the highest-value uses of a recording is comparing what was actually said against how
it was later characterized in a disciplinary letter, a summary, or a management memo. Track
the reframing explicitly: if the subject said "mistake" and the letter says "fraud", or the
subject said "if the log says that" and the summary says "admitted", that gap is a finding
and the audio is what establishes it.

## 9. Chain of custody

Every action appends to `audit.log` with actor, action, target, timestamp, and engine
version. Do not edit originals, do not delete layers, and keep hashes with the file set. If
the review may be read by anyone adverse, treat the case directory as the deliverable and the
report as a view of it.
