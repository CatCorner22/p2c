# The Plaud pipeline, and what each stage does to the evidence

This engine treats Plaud as one evidence-producing component. Understanding exactly what
Plaud does to audio before you ever see text is the difference between a defensible review
and a confident mistake. Source: the ingested Plaud software fundamentals guide plus Plaud's
own support documentation.

## Stage map

```
device capture ──► sync ──► ASR (language setting) ──► diarization ──► Auto Polish
                                                                          │
                                              raw transcript ◄────────────┘
                                                     │
                                     summary / mind map / infographic
                                                     │
                                              export (TXT/SRT/DOCX/PDF)
```

## What matters for review, stage by stage

| Stage | Behavior | Review consequence |
|---|---|---|
| Capture | Note / Note Pro / NotePin differ in microphone capability; NotePin's mic is weaker. Desktop app captures system audio | Record `device_model`; treat far-field and mixed-channel capture as a stratification variable, not a footnote |
| Language selection | Auto-detect can force-fit the wrong linguistic frame, producing misaligned text, hallucinatory phrasing, or repeated blocks | Record `transcription_language_setting`; repeated-block artifacts are an integrity finding, not speech |
| ASR | Optimized for real-world acoustics but not forensic conditions | Every consequential line needs audio verification (see `asr-error-modes`) |
| Diarization | Auto speaker labeling learns from your prior manual labels and propagates them; naming is irreversible to the numeric default; renaming does not update an already-generated summary | A propagated label can be confidently wrong. Identity requires a separate basis |
| Auto Polish | Removes filler words and smooths phrasing on generation, without consuming minutes; the raw unpolished transcript remains accessible | **Get the raw transcript.** Polished text has already removed the hedging and disfluency substrate |
| Custom vocabulary | Case-sensitive, no phonetic mapping, 500-word cap, applies only to new transcriptions | Historical files need re-transcription to benefit; note this when terminology matters |
| Re-transcribe | Destructive: replaces transcript, overwrites the summary, deletes notes, consumes minutes | Never re-transcribe the working copy. Preserve the original export first |
| Summary | Generated from the transcript at generation time; later transcript edits do **not** back-propagate | A summary may quote a since-corrected error. Treat summaries as comparison artifacts only |
| Merge | Concatenates files; merged files cannot be un-merged | Record `merged_file`; a merged timeline is not a single continuous recording |
| Export | TXT / SRT / DOCX / PDF for transcript, with timestamp and speaker-label toggles; MP3 web / WAV in app | Export **SRT plus WAV**: SRT for timestamp anchoring, WAV to avoid an extra lossy generation |

## Required export procedure for review work

1. Export the **original audio** — WAV from the app where available, not the web MP3.
2. Export the **raw (unpolished) transcript**, with timestamps **and** speaker labels on.
3. Export as **SRT** for timestamp anchoring; add TXT or DOCX only for annotation.
4. Export the **AI summary separately** and label it a comparison artifact.
5. Capture metadata by hand: device model, app version, firmware, language setting, whether
   the file was re-transcribed or merged, and whether Auto Polish was on.
6. Hash all of it before analysis, and never edit the originals.

`p2c ingest` records items 1–5 into the case manifest and hashes everything in item 6.

## Storage and privilege caution

Plaud holds ISO 27001 / 27701, SOC 2, HIPAA, and GDPR postures, and its MCP web connector
processes data in transit without post-request storage. None of that resolves whether
counsel-directed, Upjohn-warned interview audio should sit in a consumer cloud account.
That is a privilege and legal-hold question for counsel, and the engine surfaces it as a
manual attestation requirement in the policy pack rather than deciding it.

## Questions to put to the vendor before relying on Plaud output evidentially

Exact ASR and diarization pipeline; whether models vary by language, plan, region, or date;
whether transcripts can change retroactively; word- or segment-level confidence
availability; speaker-label semantics; overlapping-speech handling; timestamp resolution;
preprocessing and noise suppression; original audio format and any transcoding; export
completeness; transcript revision history; audit logs; retention and deletion semantics;
model-update notices; data residency; subprocessors; enterprise legal-hold and export
capability; independent accuracy benchmarks.
