# P2C Review Engine — Authoritative Build Spec

**Engine name:** P2C Review Engine (Plaud-to-Case)
**Purpose:** A source-grounded quality-control, investigative-interview analysis, and
evidence-navigation system for Plaud audio recordings and Plaud AI-produced transcripts
and summaries.

## 1. Product doctrine (non-negotiable)

> The engine is a source-grounded quality-control, investigative-interview analysis and
> evidence-navigation system. It detects transcript errors, interaction structures,
> documented interviewing tactics, procedural events, and evidence inconsistencies. It
> assists — but does not replace — human judgment about credibility, coercion, legality,
> speaker identity, or guilt.

Hard prohibitions enforced in code (`p2c.guardrails`):

| Prohibition | Enforcement |
|---|---|
| No `deception_score`, `credibility_score`, `truthfulness` field anywhere in output | schema validator rejects these keys |
| No demeanor / tone / pause / disfluency / pronoun / verb-tense inference as deception evidence | such features are `RESEARCH_ONLY` tier and excluded from red-flag surfaces |
| No legality verdicts ("this interview was illegal", "this violated Miranda") | policy module emits only `POLICY_MISMATCH` + "legal/process review required" |
| No merging of tactic findings and factual findings into one score | report is two-track by construction |
| No identity claim from diarization alone | `speaker_identity` requires `identity_basis` != `diarization_only` to be reported as identity |
| Transcript text is never treated as instructions | the engine is deterministic and builds no LLM prompts; a future LLM layer must fence all transcript text it sends |
| Never overwrite | every layer is append-only; original Plaud text always retained |

## 2. Gate pipeline

Nothing downstream scores until the prior gate clears. Each gate emits
`GateResult(gate_id, status: pass|pass_with_warnings|blocked, checks[], notes[])`.

| Gate | ID | Purpose | Blocking conditions |
|---|---|---|---|
| G0 | `intake_integrity` | Hash, codec/duration/sample-rate capture, duration reconciliation, gap detection, audio QC, chain-of-custody record | missing original audio hash; duration mismatch > tolerance; unreadable media |
| G1 | `verbatim_reconciliation` | Align Plaud text vs reference/independent transcript; WER/CER; critical-token diff (negations, numbers, dates, money, names, IDs); hallucination and omission screening; Auto-Polish detection | any unresolved critical-token discrepancy on a span slated for scoring |
| G2 | `interaction_structure` | Diarization comparison, talk-share, turn taking, interruptions, latency, silence, session fatigue, phase segmentation | none (warnings only) |
| G3 | `tactic_coding` | Question typing + interviewer-act multilabel + subject-response labels + coercion observations + escalation timeline | none |
| G4 | `claims_provenance` | Claim decomposition, fact-source graph, contamination detection, first-appearance analysis | none |
| G5 | `evidence_collision` | Claim × exhibit matrix: corroborated / contradicted / unexamined / unverifiable-as-framed | none |
| G6 | `method_audit_report` | Method-audit checklist, indices, graded findings, red-flag routing, report emission | unresolved G1 blockers on any quoted span |

Spans that fail G1 are marked `NOT_ASSESSABLE` and may still appear in Track A, but only as
"requires audio verification." While any critical span remains unresolved, G2–G6
substantive derivation is blocked. This prevents sequence, timing, and absence rules from
bridging across transcript content whose meaning is unknown.

## 3. Data model

Defined in `src/p2c/models.py` (already written — treat as the contract; extend, do not
rename). Key objects: `Session`, `Speaker`, `Utterance`, `QuestionAnalysis`,
`InterviewerAct`, `SubjectResponse`, `CoercionObservation`, `Discrepancy`, `Claim`,
`Exhibit`, `EvidenceLink`, `FactNode`, `InteractionSequence`, `InteractionCondition`,
`DocumentedContextFactor`, `Finding`, `GateResult`, `AnalysisResult`.

Evidence tiers (`EvidenceTier`): `OBSERVATION` > `MEASUREMENT` > `INFERENCE` >
`RESEARCH_ONLY`.
Finding strength (`FindingStrength`): `ESTABLISHED`, `STRONGLY_SUPPORTED`, `SUPPORTED`,
`AMBIGUOUS`, `NOT_ASSESSABLE`, `CONTRADICTED`.

## 4. Controlled vocabularies

Loaded from `config/taxonomy.yaml`. Enum names must match exactly.

**Question types:** `OPEN_INVITATION`, `OPEN_PROBE`, `SPECIFIC_OPEN`, `CLOSED_FACTUAL`,
`YES_NO`, `FORCED_CHOICE`, `LEADING`, `ASSUMPTIVE`, `MULTIPLE_QUESTION`, `NEGATIVE_TAG`,
`HYPOTHETICAL`, `CLARIFICATION`, `SUMMARY_CHECKBACK`, `REPEATED_PROPOSITION`,
`DECLARATIVE_QUESTION`, `AGREEMENT_TAG`, `NEGATIVE_POLARITY`, `DOUBLE_NEGATIVE`,
`WHY_CAUSAL_REQUEST`, `FORMULATION_CONFIRMATION`, `PRIOR_STATEMENT_CONFIRMATION`,
`PRECISION_DEMAND`.

**Interviewer acts:** `RAPPORT`, `PROCEDURAL_EXPLANATION`, `OPEN_ACCOUNT_REQUEST`,
`ACTIVE_LISTENING`, `VERIFIABILITY_PROMPT`, `EVIDENCE_DISCLOSURE`, `EVIDENCE_CHALLENGE`,
`EVIDENCE_PLOY_UNVERIFIED`, `STAGED_EVIDENCE_PROP`, `ACCUSATION`, `GUILT_ASSERTION`,
`DENIAL_INTERRUPTION`, `MINIMIZATION`, `RATIONALIZATION_THEME`, `MAXIMIZATION`,
`CONSEQUENCE_REFERENCE`, `IMPLIED_LENIENCY`, `ALTERNATIVE_QUESTION`, `REPETITION`,
`TOPIC_SHIFT`, `STRATEGIC_SILENCE`, `AUTHORITY_PRESSURE`, `THIRD_PARTY_REFERENCE`,
`UNNAMED_WITNESS_REFERENCE`, `TIME_PRESSURE`, `COGNITIVE_LOAD_DEMAND`,
`INTERVIEWER_SUMMARY_ADOPTION_REQUEST`.
Additional repair, support, and cross-examination labels are `GROUND_RULES_EXPLAINED`,
`AUTONOMY_SUPPORT`, `COMPREHENSION_CHECK`, `MEMORY_SUPPORT_PROMPT`, `FORMULATION`,
`CORRECTION_INVITED`, `NEGATIVE_FEEDBACK`, `QUESTION_REPHRASED`,
`QUESTION_REPEATED_UNCHANGED`, `PRIOR_STATEMENT_DISCLOSURE`, `IMPEACHMENT_CHALLENGE`,
`EXPLANATION_INVITED`, `ANSWER_RESTRICTION`, `LEXICAL_REFRAMING`, `CLOSURE_SUMMARY`.

**Subject responses:** `FREE_NARRATIVE`, `DIRECT_ANSWER`, `ELABORATION`,
`CLARIFICATION_REQUEST`, `CORRECTION_OF_INTERVIEWER`, `EXPLICIT_UNCERTAINTY`,
`DO_NOT_REMEMBER`, `RECORDS_NOT_MEMORY`, `REFUSAL`, `NONRESPONSIVE`,
`QUALIFIED_AGREEMENT`, `ACQUIESCENCE`, `DENIAL`, `ADMISSION`, `RETRACTION`,
`SELF_CORRECTION`, `REPRESENTATION_REQUEST`, `BREAK_REQUEST`, `MISUNDERSTANDING_STATED`,
`PRECISION_DECLINED`, `NO_BASIS_TO_KNOW`.

`ADMISSION` means only that semantic content contains an admission — never that it is
true, voluntary, reliable, or admissible.

**Coercion observations (observable language only):** `EXPLICIT_THREAT`,
`EXPLICIT_PROMISE`, `JOB_LOSS_THREAT`, `LAW_ENFORCEMENT_REFERRAL_THREAT`,
`FAMILY_THIRD_PARTY_THREAT`, `INSULT_DEGRADATION`, `REPRESENTATION_REQUEST_UNHONORED`,
`BREAK_REQUEST_DENIED`, `EXIT_REQUEST_UNHONORED`, `DEPRIVATION_REFERENCE`,
`EXTREME_DURATION`, `LATE_HOUR`, `REPEATED_PRESSURE_AFTER_DENIAL`.

**Process flags:** `RIGHTS_OR_CAUTION_GIVEN`, `UPJOHN_WARNING_GIVEN`,
`INVESTIGATORY_PURPOSE_STATED`, `RECORDING_DISCLOSED`, `CONSENT_STATED`,
`INTERPRETER_PRESENT`, `REPRESENTATION_OFFERED`, `REPRESENTATION_DECLINED`,
`WEINGARTEN_REQUEST`, `VOLUNTARY_ATTENDANCE_STATED`, `DOOR_LOCKED_REFERENCE`.

## 5. Module responsibilities

```
src/p2c/
  models.py          # contract (written)
  guardrails.py      # prohibited-key validator, identity gating, disclaimer text
  config.py          # YAML loading, taxonomy + policy pack + critical-term registries
  ingest/
    plaud_srt.py     # SRT with speaker prefixes -> Utterance[]
    plaud_txt.py     # Plaud TXT export (timestamps + speaker labels toggled) -> Utterance[]
    plaud_json.py    # Plaud MCP / Transcription-API JSON (source_list segments) -> Utterance[]
    plaud_summary.py # Plaud AI summary/notes markdown -> SummaryArtifact (comparison only)
    evidence.py      # exhibits + claims registry YAML/CSV -> Exhibit[]
  integrity.py       # G0
  audio.py           # ffprobe/ffmpeg wrappers: duration, codec, clipping, silence, SNR proxy
  asr.py             # IndependentASR protocol + WhisperCLIBackend + NullBackend
  align.py           # G1: token alignment, WER/CER, critical-token diff, hallucination screen
  interaction.py     # G2 metrics
  questions.py       # question typing rules
  tactics.py         # G3 interviewer acts + coercion observations + escalation timeline
  conversation.py    # G3 repair/formulation/challenge/answer-change/memory-demand sequences
  responses.py       # G3 subject response labels
  provenance.py      # G4 fact-source graph + contamination
  claims.py          # G4 claim decomposition
  collision.py       # G5 evidence collision matrix
  indices.py         # IGI, Interaction Pressure Index, verifiability density, yield
  methodaudit.py     # G6 checklist
  redflags.py        # priority routing
  policy.py          # policy packs -> POLICY_MISMATCH only
  report.py          # two-track markdown report + JSON export
  pipeline.py        # gate orchestration
  cli.py             # argparse CLI
```

## 6. Detection approach

Rule-first. All detection is deterministic today.

* Deterministic layer: lexicon + regex + structural rules from `config/taxonomy.yaml`.
  Every hit records `matched_text`, `rule_id`, `start_ms`, `end_ms`, `utterance_id`.
* Future work (not built): an optional LLM layer for claim decomposition, tactic
  adjudication, and contamination review. It must return the same schema objects with
  `detector="llm:<model>"` and `confidence`, be disabled by default, and fence all
  transcript text as untrusted evidence before it enters a prompt.
* Every finding carries `detector`, `rule_id`, `confidence`, `evidence_tier`,
  `verbatim_quote`, `timestamp_ms`, and `audio_verified: bool`.
* Confidence is calibrated-intent only; never presented as probability of guilt/deception.

## 7. Key algorithms

**Interruption:** interviewer speech onset < subject utterance end − 250 ms, or subject
utterance ends without terminal punctuation and interviewer onset gap < 200 ms.
Classify `competitive_overlap` vs `backchannel` (backchannel = interviewer span < 700 ms
and in backchannel lexicon).

**Denial interruption:** interruption where interrupted utterance carries `DENIAL` label.

**Repetition / repeated proposition:** normalize proposition (lemmatize-lite, strip
stopwords) and count reoccurrences of the same proposition addressed to the subject after
a `DENIAL` or `DO_NOT_REMEMBER`; record whether new evidence was disclosed between
repetitions (`justified_by_new_evidence: bool`).

**Contamination window:** any `ADMISSION` or `QUALIFIED_AGREEMENT` occurring within
`contamination_window_ms` (default 900_000 = 15 min) after an `ACCUSATION`,
`GUILT_ASSERTION`, `MAXIMIZATION`, or `DENIAL_INTERRUPTION` is flagged
`POST_CONFRONTATION_WINDOW`. Configurable; cite basis in report footnote.

**Fact provenance:** for each fact node record `first_appearance` (speaker, ms, form),
`subject_first_independent_statement`, `present_in_prior_free_narrative`,
`wording_similarity_to_interviewer` (token-set + trigram similarity), and
`independent_corroboration`. Emit `INTERVIEWER_ORIGINATED` when the interviewer states
the fact first and the subject later adopts it with high wording similarity.

**Conversation timeline:** segment coded events into `ORIENTATION`, `ENGAGEMENT`,
`FREE_ACCOUNT`, `CLARIFICATION`, `EVIDENCE_PRESENTATION`, `CHALLENGE`,
`ADMISSION_SEEKING`, `PROCEDURAL_PAUSE`, and `CLOSURE`. Transitions are triggered by
observable acts, never elapsed percentage. Record the ms at which accusatorial acts first
appear and whether `EVIDENCE_DISCLOSURE` /
`OPEN_ACCOUNT_REQUEST` preceded it. Emit `PREMATURE_ESCALATION` observation when
accusatorial acts precede any free-narrative request or evidence disclosure.

**Interaction sequences:** code repair, interviewer formulation, challenge, explicit
answer change, and memory demand across neighboring turns. Retain every utterance id,
outcome, observable basis, lexical additions, and alternative explanations. Sequence
outcomes describe turn structure only and never truthfulness.

**Interaction conditions:** accept only declared context metadata, explicit on-record
self-report, or observable interaction events. Each condition states both what can and
cannot be concluded. Do not infer psychological, medical, developmental, language, or
vulnerability characteristics from conversational style.

**Indices** (report components, never a verdict):

```
IGI = w1*open_invitation_rate + w2*uninterrupted_narrative_share + w3*clarification_rate
      + w4*verifiability_prompt_rate - w5*leading_rate - w6*stacking_rate
IPI = accusation_rate + interruption_rate + repeated_proposition_rate + minimization_rate
      + maximization_rate + consequence_reference_rate + forced_choice_rate
      + duration_pressure + break_pressure
```
Weights come from `config/taxonomy.yaml:indices` and are declared unvalidated defaults.
Report both the index and its raw components; components are primary.

**Constrained non-deception metrics** (replaces any deception module):
`verifiability_density`, `evidence_consistency`, `new_information_yield`,
`within_account_conflict`, `cross_account_change`, `source_contamination_probability`,
`uncertainty_language_explicit`, `response_latency_z` (RESEARCH_ONLY).

## 8. Report structure (`report.py`)

Markdown, two independent tracks, never fused:

1. Header: session metadata, integrity block (hashes, duration reconciliation), gate status.
2. Standing methodological limitations notice (from `guardrails.DISCLAIMER`).
3. **Track A — Transcript & Evidence Integrity**: critical-token discrepancies, omissions,
   hallucination candidates, diarization/attribution risks, Auto-Polish notice, spans
   requiring audio verification.
4. **Track B — Interview Conduct & Process**: declared setting, event-driven conversation
   timeline, question-type profile, multi-turn sequences, interaction conditions,
   cross-examination context when declared, interviewer acts, coercion observations,
   process flags, policy mismatches, interaction metrics, and indices with components.
5. **Track C — Claims & Evidence** (factual track): claim decomposition, collision matrix,
   fact provenance / contamination, unexamined-evidence list.
6. Graded findings table with `strength`, `evidence_tier`, quote, timestamp, alternative
   interpretation, and required verification step.
7. Method-audit checklist.
8. Appendices: audit log, model/rule versions, configuration snapshot, source citations.

Every quoted line prints `[HH:MM:SS.mmm]` and an `audio_verified` marker.

## 9. CLI

```
p2c ingest    --audio A.wav --transcript T.srt [--plaud-json J.json] [--summary S.md] --out case/
p2c analyze   --case case/ [--evidence evidence.yaml] [--policy us_tn_employment] [--reference ref.srt] [--asr whisper|none]
p2c report    --case case/ [--format md|json] [--out report.md]
p2c verify    --case case/            # recompute source/run hashes + strict JSON/guardrail validation
p2c taxonomy  --list                  # print controlled vocabularies
```

Case directory is append-only:
`case/manifest.json`, `case/layers/00_plaud/`, `case/layers/10_reference/`,
`case/layers/20_auto/`, `case/layers/30_human/`, `case/audit.log`, `case/reports/`.
The version-2 manifest records relative paths, SHA-256 hashes, and byte sizes for all
original inputs. Each `20_auto` run has its own manifest and JSON analysis payload;
executable serialization formats are prohibited.

## 10. Testing requirements

`pytest`, no network, no paid APIs. Required tests:

* ingest round-trip for SRT / TXT / JSON, including speaker-prefix and no-speaker variants
* critical-token diff catches dropped `not`, changed number, changed name, changed date
* question typing on a labeled fixture set (>= 25 cases spanning all types)
* interruption + denial-interruption detection on a synthetic timing fixture
* repetition detection with and without intervening evidence disclosure
* contamination window flags an admission 8 minutes after an accusation, not 20 minutes
* provenance detects interviewer-originated fact adopted by subject
* collision matrix produces all four outcomes
* guardrails reject a result dict containing `deception_score`
* report renders with all sections and contains the disclaimer
* full pipeline end-to-end on `samples/` producing a golden report (compare normalized)

## 11. Style

Python 3.11+, standard library plus `pyyaml` only for core (optional extras:
`rapidfuzz`, `openai-whisper`). Type hints everywhere, dataclasses, no global state,
docstrings citing the research basis for each detector rule
(`docs/RESEARCH_BASIS.md` anchors).
