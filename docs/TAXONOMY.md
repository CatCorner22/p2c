# Taxonomy reference

This is a **detection** taxonomy. Nothing in it endorses any tactic, and no single label is
a finding of misconduct. What matters analytically is sequence, frequency, and cumulative
effect — which is why every label carries a timestamp and a verbatim quote.

Controlled vocabularies live in `config/taxonomy.yaml` and are mirrored as enums in
`src/p2c/models.py`. Adding a label requires editing both, plus a `basis:` anchor in
[RESEARCH_BASIS.md](RESEARCH_BASIS.md).

## Question types

| Label | Meaning | Treatment |
|---|---|---|
| `OPEN_INVITATION` | Invites an uninterrupted account | Positive information-gathering indicator |
| `OPEN_PROBE` | Tell / explain / describe more about something already raised | Positive when it injects no facts |
| `SPECIFIC_OPEN` | Who / what / where / when / how / why | Generally useful after free narrative |
| `CLOSED_FACTUAL` | Seeks a bounded fact | Necessary in moderation |
| `YES_NO` | Confirms a proposition | Tracked separately |
| `FORCED_CHOICE` | Supplies the answer options | Flagged when options were not volunteered |
| `LEADING` | Embeds the expected answer | Contamination risk |
| `ASSUMPTIVE` | Presupposes a disputed fact | Higher contamination risk |
| `MULTIPLE_QUESTION` | Several questions before an answer | Lowers answer-attribution confidence |
| `NEGATIVE_TAG` | "…didn't you?", "…right?" | Contamination risk |
| `HYPOTHETICAL` | Counterfactual framing | Answers are not accounts of events |
| `CLARIFICATION` | Resolves ambiguity without adding facts | Generally beneficial |
| `SUMMARY_CHECKBACK` | Restates the account for confirmation | Scored on whether correction was invited |
| `REPEATED_PROPOSITION` | Same proposition re-put to the subject | Counted; checked for intervening new evidence |

## Interviewer acts

Multilabel — one utterance can be a leading question, a challenge, and a minimization at
once.

*Information-gathering side:* `RAPPORT`, `PROCEDURAL_EXPLANATION`, `OPEN_ACCOUNT_REQUEST`,
`ACTIVE_LISTENING`, `VERIFIABILITY_PROMPT`, `EVIDENCE_DISCLOSURE`, `EVIDENCE_CHALLENGE`.

*Accusatorial side:* `ACCUSATION`, `GUILT_ASSERTION`, `DENIAL_INTERRUPTION`, `MINIMIZATION`,
`RATIONALIZATION_THEME`, `MAXIMIZATION`, `CONSEQUENCE_REFERENCE`, `IMPLIED_LENIENCY`,
`ALTERNATIVE_QUESTION`, `REPETITION`.

*Evidence handling:* `EVIDENCE_PLOY_UNVERIFIED` (assertion with no matching exhibit),
`STAGED_EVIDENCE_PROP` (folder/file theatre), `UNNAMED_WITNESS_REFERENCE`.

*Pressure environment:* `AUTHORITY_PRESSURE`, `THIRD_PARTY_REFERENCE`, `TIME_PRESSURE`,
`COGNITIVE_LOAD_DEMAND`, `STRATEGIC_SILENCE`, `TOPIC_SHIFT`,
`INTERVIEWER_SUMMARY_ADOPTION_REQUEST`.

## Subject responses

`FREE_NARRATIVE`, `DIRECT_ANSWER`, `ELABORATION`, `CLARIFICATION_REQUEST`,
`CORRECTION_OF_INTERVIEWER`, `EXPLICIT_UNCERTAINTY`, `DO_NOT_REMEMBER`,
`RECORDS_NOT_MEMORY`, `REFUSAL`, `NONRESPONSIVE`, `QUALIFIED_AGREEMENT`, `ACQUIESCENCE`,
`DENIAL`, `ADMISSION`, `RETRACTION`, `SELF_CORRECTION`, `REPRESENTATION_REQUEST`,
`BREAK_REQUEST`.

Two labels carry special discipline:

* `ADMISSION` means the semantic content contains an admission. Nothing more.
* `RECORDS_NOT_MEMORY` exists so that "I'd have to check the system" is never scored as
  evasion when records, not memory, were the normal retrieval mechanism for that task.

## Coercion observations

Observable language and timing only: `EXPLICIT_THREAT`, `EXPLICIT_PROMISE`,
`JOB_LOSS_THREAT`, `LAW_ENFORCEMENT_REFERRAL_THREAT`, `FAMILY_THIRD_PARTY_THREAT`,
`INSULT_DEGRADATION`, `REPRESENTATION_REQUEST_UNHONORED`, `BREAK_REQUEST_DENIED`,
`EXIT_REQUEST_UNHONORED`, `DEPRIVATION_REFERENCE`, `EXTREME_DURATION`, `LATE_HOUR`,
`REPEATED_PRESSURE_AFTER_DENIAL`.

Each one always carries a quote, a timestamp, and `requires_human_review = True`. None of
them is a conclusion about voluntariness or legality.

## Process flags

`RIGHTS_OR_CAUTION_GIVEN`, `UPJOHN_WARNING_GIVEN`, `INVESTIGATORY_PURPOSE_STATED`,
`RECORDING_DISCLOSED`, `CONSENT_STATED`, `INTERPRETER_PRESENT`, `REPRESENTATION_OFFERED`,
`REPRESENTATION_DECLINED`, `WEINGARTEN_REQUEST`, `VOLUNTARY_ATTENDANCE_STATED`,
`DOOR_LOCKED_REFERENCE`.

Recorded as present, absent, or uncertain. Whether absence matters is a policy-pack
question.

## Performance-allegation tactic set

Workplace performance cases have their own recurring moves. These are coded as
interviewer-act combinations plus method-audit questions rather than separate enum values:

| Pattern | What it looks like | Audit question |
|---|---|---|
| Standard-of-care ratchet | Retroactively applying a standard never trained or documented | Was the standard in writing and acknowledged before the conduct? |
| Volume-to-intent leap | Treating the count of errors as proof of intent | Is the error rate abnormal against a measured baseline? |
| Retrospective competence trap | Judging a decision by information available only afterward | What was knowable at the time? |
| Training disclaimer | Asserting training occurred without records | Is there a signed training record? |
| Definition ambiguity | Using "reconcile", "verify", "post" without ever defining them | Were key terms defined on the record? |
| Control-gap displacement | Attributing to the employee a failure created by absent segregation of duties | Who else had access, and was that ever asked? |

The last row is usually the strongest defensive observation available, because a single
person receiving, posting, adjusting, depositing, and reconciling produces a transaction
pattern equally consistent with theft and with an unsupervised employee performing an
unsupportable job.

## Evidence tiers and finding strength

| Tier | Meaning |
|---|---|
| `OBSERVATION` | Words or events present in the record |
| `MEASUREMENT` | Computed from timing or audio |
| `INFERENCE` | Analyst or model interpretation |
| `RESEARCH_ONLY` | Weak-basis features; never a red flag |

| Strength | Meaning |
|---|---|
| `ESTABLISHED` | Verified against audio and, where factual, against authenticated evidence |
| `STRONGLY_SUPPORTED` | Multiple independent supports, no contrary indication |
| `SUPPORTED` | One clear support |
| `AMBIGUOUS` | Consistent with more than one reading |
| `NOT_ASSESSABLE` | Blocked by integrity, polishing, or missing audio |
| `CONTRADICTED` | Conflicts with authenticated evidence |
