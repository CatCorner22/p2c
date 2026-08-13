# Research basis

Every detector rule in `config/taxonomy.yaml` carries a `basis:` key that points at an
anchor in this file. Detector docstrings cite the same anchor. This file is the reason the
engine behaves conservatively: the strongest science here is about **what was said and how
the interview was conducted**, not about whether anyone lied.

Nothing in this file is legal advice.

---

## no-demeanor-inference

The engine never treats demeanor, tone, hesitation, pauses, disfluency, pronoun choice, or
verb tense as evidence of deception.

* DePaulo and colleagues synthesized 1,338 estimates of 158 cues to deception and found
  many behaviors showed no discernible or only weak links to deceit
  ([Cues to deception, Psychological Bulletin 2003](https://pubmed.ncbi.nlm.nih.gov/12555795/)).
* Bond and DePaulo synthesized 206 documents and 24,483 judges: average accuracy 54%,
  correctly classifying only 47% of lies
  ([Accuracy of deception judgments, PSPR 2006](https://pubmed.ncbi.nlm.nih.gov/16859438/)).
* Training meta-analysis: professional lie catchers (55.51%) did not significantly differ
  from lay persons (54.22%)
  ([Hauch et al., Communication Research](https://journals.sagepub.com/doi/full/10.1177/0093650214534974)).
* Nonverbal cues to deceit are described in the review literature as "faint and unreliable"
  ([Oxford Academic, Nonverbal Detection of Deception](https://academic.oup.com/book/2678/chapter/143106012)).

Engine consequence: latency, hedging, speech-rate, and pause features exist only at
`RESEARCH_ONLY` tier and are excluded from red-flag surfaces.

## statement-evidence-consistency

The load-bearing method is comparing statements against independently authenticated
evidence, not reading the speaker.

* Police trainees trained in strategic use of evidence reached 85.4% deception-detection
  accuracy versus 56.1% untrained, by creating and using the statement–evidence
  consistency cue
  ([Hartwig et al., Law and Human Behavior 2006](https://link.springer.com/article/10.1007/s10979-006-9053-9)).

## sue-disclosure-timing

Evidence-disclosure timing is a codeable variable, not a stylistic preference.

* Late-disclosure observers reached 61.7% accuracy versus 42.9% for early disclosure
  ([Granhag & Hartwig, strategic disclosure of evidence](https://pubmed.ncbi.nlm.nih.gov/16133950/)).

Engine consequence: `EVIDENCE_DISCLOSURE` timing is recorded relative to the first
free-narrative request and to the first accusatorial act.

## information-gathering-vs-accusatorial

The normative benchmark is information gathering.

* 2024 Campbell systematic review update: accusatorial conditions yielded more false
  confessions than direct questioning (OR 3.03) or information gathering (OR 4.41), both
  significant; information gathering produced more true confessions than direct
  questioning (OR 2.57); accusatorial evidence ploys versus information gathering produced
  more false confessions (OR 4.47); minimization produced more false confessions than
  information gathering
  ([Catlin et al., Campbell Systematic Reviews 2024](https://pubmed.ncbi.nlm.nih.gov/39391273/)).
* Earlier meta-analysis reached the same direction
  ([Meissner et al., J Exp Criminol 2014](https://link.springer.com/article/10.1007/s11292-014-9207-6)).

## escalation-ladder

Fraud and workplace investigative interviewing is trained as a staged escalation from
neutral fact-finding to admission-seeking. The engine records **where** on that ladder the
interview sat at each moment, and whether the preconditions the methodology itself states
(free account obtained, other investigative steps exhausted, evidence in hand) were met
before escalation. `PREMATURE_ESCALATION` is an observation about sequence, not a legal
conclusion.

## hig-rapport

* The FBI-administered High-Value Detainee Interrogation Group's public best-practices
  report emphasizes planning, rapport, autonomy, empathy, active listening, free narrative
  and open questions, and deliberate evidence deployment
  ([HIG Interrogation Best Practices, 2016](https://www.fbi.gov/file-repository/reports-and-publications/hig-report-august-2016.pdf)).

## peace-free-recall

Free-recall-first interviewing (the PEACE tradition in England and Wales) is the reference
structure for `OPEN_ACCOUNT_REQUEST` and for the method-audit question "was an
uncontaminated account obtained before any challenge?"

## ted-probes / question-quality-taxonomy / checkback

Question form is objectively codeable and is the highest-value moderate-tier signal the
engine produces. Open invitations and open probes are scored positively; leading,
assumptive, forced-choice, and stacked questions are scored as contamination and
attribution risks. Summary check-backs are scored on whether correction was explicitly
invited.

## leading-contamination / presupposition / repeated-suggestion / contamination-adoption

Suggestive questioning, repeated propositions after denial, and interviewer-supplied
language later adopted by the subject are memory-contamination and false-confession
mechanisms. The engine therefore records, for every consequential fact, **who said it
first** (see `fact-provenance`), and flags adoption of interviewer wording at high
similarity.

## fact-provenance

An externally true fact can still be interview-contaminated. The engine answers two
separate questions: is the fact supported, and where did the subject first state it in the
record. `INTERVIEWER_ORIGINATED` means the interviewer introduced the proposition first and
the subject later reproduced it — it says nothing about whether the fact is true.

## verifiability-approach

* Meta-analysis: truth tellers reported significantly more verifiable details (g = 0.42);
  unverifiable details did not discriminate
  ([Palena et al., verifiability approach meta-analysis](https://pure.port.ac.uk/ws/portalfiles/portal/23375868/The_Verifiability_Approach_A_Meta_Analysis.pdf)).
* Informing interviewees that statements would be checked increased verifiable detail from
  truth tellers and improved discrimination, making the method unusually
  countermeasure-resistant
  ([Nahari, Vrij & Fisher, verifiability approach and countermeasures](https://scispace.com/papers/exploiting-liars-verbal-strategies-by-examining-the-2mq0wm2igv)).

Engine consequence: `verifiability_density` is reported as a **prompt for verification**,
never as an indicator of lying, and the engine separately reports whether verification was
actually attempted.

## statement-analysis-unsupported

SCAN-style statement analysis and similar cue-list methods are not used by the engine, and
their use by an interviewer is recorded as a method-audit observation.

* SCAN could not correctly classify true and fabricated statements; its application in
  current form is discouraged
  ([Bogaard et al.](https://groups.psych.northwestern.edu/rosenfeld/documents/Bogaard_Manuscript-SCAN.pdf)).
* Two-study evaluation found lack of validity plus little inter-rater agreement on
  criteria ([SCAN as an investigative tool](https://www.tandfonline.com/doi/full/10.1080/15614263.2015.1008479)).
* A 2026 replication again found SCAN ineffective, with low inter-rater reliability and
  liar classification near chance
  ([Journal of Police and Criminal Psychology](https://link.springer.com/article/10.1007/s11896-026-09834-1)).

## asr-error-modes

The Plaud transcript is a derived, contestable artifact.

* Roughly 1% of Whisper-class transcriptions in one study contained entirely hallucinated
  phrases, and 38% of those hallucinations included explicit harms; hallucinations were
  disproportionately associated with longer non-vocal durations — the acoustic signature of
  an interview where silence is used deliberately
  ([Careless Whisper, ACM FAccT 2024](https://facctconference.org/static/papers24/facct24-111.pdf);
  [Cornell Chronicle summary](https://news.cornell.edu/stories/2024/06/ai-speech-text-can-hallucinate-violent-language)).

Engine consequence: G1 screens pause-dense spans for insertion candidates and requires
audio verification of every quoted consequential line.

## asr-subgroup-disparity

* Five commercial ASR systems showed average WER 0.35 for Black speakers versus 0.19 for
  White speakers on matched interview audio
  ([Koenecke et al., PNAS 2020](https://pubmed.ncbi.nlm.nih.gov/32205437/)).

Engine consequence: accuracy metrics must be stratified by speaker and condition where
governed metadata exists; aggregate WER alone is never reported as sufficient.

## polish-normalization

Plaud's Auto Polish removes filler words and smooths phrasing at generation time, and the
summary layer does not back-propagate later transcript edits. A polished transcript has
already destroyed the hedging, disfluency, and detail-granularity substrate that verbal
analysis methods measure. The engine detects probable polishing and downgrades affected
spans to `NOT_ASSESSABLE` for any analysis depending on those features
(see `Plaud-Software-Fundamentals-Guide` in `docs/PLAUD_PIPELINE.md`).

## diarization-not-identification

Speaker labels are acoustic clusters, not identities. Plaud's auto speaker labeling learns
from prior manual labels and propagates them, which means a label can be both convenient
and wrong. Identity is a separate adjudicated field with an explicit basis, and the engine
refuses to report identity whose basis is `diarization_only` or `plaud_auto_label`.
Misattribution of a single "yes" can reverse an exchange.

## admission-semantics

An `ADMISSION` label means only that the semantic content contains an admission. It does
not mean the admission is true, voluntary, reliable, or admissible. Confessions are not
ground truth; the false-confession literature above is the reason this distinction is
enforced in the data model rather than left to prose.

## post-confrontation-window

Confrontational, competitive interviewer behavior has been found to depress subject
cooperation for a period after it occurs, which is why an admission appearing shortly after
a confrontational burst is flagged as sitting inside a contamination window rather than
treated as a clean disclosure. The default window is 15 minutes and is configurable; the
engine reports the flag as sequence information, not as proof of unreliability.

## minimization / maximization / implied-leniency / consequence-framing

Accusatorial techniques work by manipulating the perceived consequences of confessing.
Minimization specifically produced more false confessions than information gathering in the
2024 review. The engine codes these as observations with exact spans and never infers that
their presence means the resulting statement is false — only that diagnosticity is reduced
and human review is required.

## evidence-ploy / staged-evidence / unnamed-witness

Accusatorial evidence ploys produced more false confessions than both direct questioning
and information gathering in the 2024 review. The engine links every interviewer evidence
assertion to the exhibit registry with status `verified`, `partly_verified`, `withheld`,
`hypothetical`, or `unsupported`. An assertion with no matching exhibit is recorded as
`EVIDENCE_PLOY_UNVERIFIED` — a statement about the record, not about the interviewer's
intent.

## denial-handling / acquiescence / self-correction

Interrupting denials, and bare agreement to leading or assumptive questions with no
elaboration, are recorded structurally. Acquiescence is an interaction observation, not a
credibility judgment.

## nonrecall-protocol

"I don't remember" is classified by memorability, elapsed time, centrality, and whether
records rather than memory were the normal retrieval mechanism for that task. An employee
who processed hundreds of near-identical transactions has no episodic memory of any single
one. Coding non-recall as evasion in that setting is a category error, and the engine
records `RECORDS_NOT_MEMORY` separately from `DO_NOT_REMEMBER`.

## explicit-uncertainty

Only explicitly stated uncertainty is recorded. Inferred uncertainty is not a feature.

## cognitive-load

Cognitive-load techniques (reverse-order recall, speed demands) have experimental support
for detection but impose burdens that fall unevenly on anxious, fatigued, non-native,
neurodivergent, hard-of-hearing, or medicated speakers. The engine therefore codes them as
interviewer acts and pressure components, and never as a detection method it performs
itself.

## strategic-silence / rapid-topic-change / authority-pressure / third-party-pressure / time-pressure

Measured and quoted as observable interaction features. Silence duration is measured;
meaning is not inferred. Topic churn lowers the interpretability of apparent
contradictions, so the engine compares answers only within matched topics.

## coercion-observations

Threats, promises, insults, deprivation references, unhonored representation or exit
requests, extreme duration, and late-hour questioning are recorded as **observable
language and timing events**, always with a verbatim quote and timestamp, always
`requires_human_review = True`, and never as a conclusion about voluntariness or legality.

## process-events / process-transparency

Rights or caution advisements, Upjohn-style warnings, investigatory-purpose statements,
recording disclosure, consent statements, interpreter presence, representation offers, and
voluntary-attendance statements are recorded as present, absent, or uncertain. Whether
their absence matters is a configured policy question (see `docs/LEGAL_POLICY_PACKS.md`),
not an engine verdict.

## forensic-record-integrity

Originals are preserved, hashed, and never overwritten; every layer (Plaud output,
independent transcript, machine annotations, human corrections) is retained with model and
rule versions and an audit trail of who changed what and when. Authentication of a
recording and of speaker identity are treated as separate evidentiary questions from
transcript accuracy.

## alternative-question / question-stacking

Forced-choice and stacked questions are recorded with the alternatives supplied and with
lowered answer-attribution confidence, because it becomes ambiguous which proposition an
answer addressed.

## conversation-repair

Conversation analysis treats repair as a sequential phenomenon: a trouble source, a
repair initiation, the repair attempt, and evidence of resolution or continued trouble.
P2C therefore retains the preceding and following turns and distinguishes a rephrased
question from one repeated substantially unchanged. It does not infer why trouble arose.
Basis: [Schegloff, Jefferson & Sacks on repair](https://www.troyspier.com/assets/files/bibliographies/discourse/schegloff_jefferson_sacks_preference_self_correction.pdf).

## interviewer-formulation

An interviewer formulation selects and retells material from a prior account, then makes
confirmation relevant. The next response may accept, reject, correct, or transform the
formulation. P2C records the source turns and lexical additions; lexical difference is not
treated as proof that the meaning changed. Basis:
[Diepeveen on suspect responses to police formulations](https://www.sciencedirect.com/science/article/pii/S0378216623002874) and
[Haworth on the discursive construction of interview evidence](https://academic.oup.com/applij/article/38/2/194/2951621).

## cross-examination-question-design

Leading questions are ordinarily permitted on cross-examination under Federal Rule of
Evidence 611, so their presence is not an impropriety finding. Negative, double-negative,
compound, declarative, agreement-tag, prior-statement, and answer-restriction forms are
recorded because they affect answer mapping and proposition provenance. Adult experimental
results are mixed and do not justify individual credibility conclusions. Basis:
[Federal Rule of Evidence 611](https://www.law.cornell.edu/rules/fre/rule_611) and
[Wade & Spearing 2023](https://www.tandfonline.com/doi/pdf/10.1080/09658211.2022.2129066).

## memory-demand

Requests for exact detail, records-versus-memory statements, cognitive-load demands, and
retrieval support are separated. Cognitive Interview research supports non-leading
retrieval routes as a recall aid, not a lie-detection method; demands for precision are not
measurements of memory capacity or accuracy. Basis:
[Memon, Meissner & Fraser 2010](https://pure.royalholloway.ac.uk/en/publications/the-cognitive-interview-a-meta-analytic-review-and-study-space-an/).

## explicit-context-only

Language access, interpreter use, pain, medication, sleep loss, fatigue, or an emotional
state may be relevant when documented or explicitly stated. P2C does not infer disability,
trauma, anxiety, intoxication, suggestibility, or diagnosis from conversational style.
Population research supports recording context and accommodations, not profiling an
individual. Basis: [Frenda et al. 2016](https://pubmed.ncbi.nlm.nih.gov/26858426/) and
[Hale et al. on interpreter intervention](https://www.tandfonline.com/doi/full/10.1080/15614263.2013.809929).

## autonomy-support

Ground rules, permission not to guess, permission to correct, breaks, and comprehension
checks are observable support behaviors. Their presence does not establish understanding,
voluntariness, or practical effect, and must be considered alongside later conduct. Basis:
[Méndez Principles](https://www.american.edu/wcl/impact/initiatives-programs/center/publications/documents/upload/mendez-principles.pdf).

## context-aware-phases

Conversation phases are triggered by observable events such as ground rules, free-account
requests, evidence disclosure, challenge, procedural pause, and explicit closure. Elapsed
percentage is not a phase detector; in particular, the last ten percent is not presumed to
be closure. This design follows event- and process-based interviewing guidance in the
[Méndez Principles](https://www.american.edu/wcl/impact/initiatives-programs/center/publications/documents/upload/mendez-principles.pdf).

---

## Anchor index

Config `basis:` values map to the sections above as follows.

| `basis:` value | Section |
|---|---|
| `no-demeanor-inference` | no-demeanor-inference |
| `statement-evidence-consistency` | statement-evidence-consistency |
| `sue-disclosure-timing` | sue-disclosure-timing |
| `accusatorial-loading` | information-gathering-vs-accusatorial |
| `escalation-ladder` | escalation-ladder |
| `hig-rapport` | hig-rapport |
| `peace-free-recall` | peace-free-recall |
| `ted-probes`, `question-quality-taxonomy`, `checkback` | ted-probes / question-quality-taxonomy / checkback |
| `leading-contamination`, `presupposition`, `repeated-suggestion`, `contamination-adoption` | leading-contamination / presupposition / repeated-suggestion / contamination-adoption |
| `fact-provenance` | fact-provenance |
| `verifiability-approach` | verifiability-approach |
| `statement-analysis-unsupported` | statement-analysis-unsupported |
| `asr-error-modes` | asr-error-modes |
| `asr-subgroup-disparity` | asr-subgroup-disparity |
| `polish-normalization` | polish-normalization |
| `diarization-not-identification` | diarization-not-identification |
| `admission-semantics` | admission-semantics |
| `post-confrontation-window` | post-confrontation-window |
| `minimization`, `maximization`, `implied-leniency`, `consequence-framing` | minimization / maximization / implied-leniency / consequence-framing |
| `evidence-ploy`, `staged-evidence`, `unnamed-witness` | evidence-ploy / staged-evidence / unnamed-witness |
| `denial-handling`, `acquiescence`, `self-correction` | denial-handling / acquiescence / self-correction |
| `nonrecall-protocol` | nonrecall-protocol |
| `explicit-uncertainty` | explicit-uncertainty |
| `cognitive-load` | cognitive-load |
| `strategic-silence`, `rapid-topic-change`, `authority-pressure`, `third-party-pressure`, `time-pressure` | strategic-silence / rapid-topic-change / authority-pressure / third-party-pressure / time-pressure |
| `coercion-observations` | coercion-observations |
| `process-events`, `process-transparency` | process-events / process-transparency |
| `forensic-record-integrity` | forensic-record-integrity |
| `alternative-question`, `question-stacking` | alternative-question / question-stacking |
| `conversation-repair` | conversation-repair |
| `interviewer-formulation` | interviewer-formulation |
| `cross-examination-question-design` | cross-examination-question-design |
| `memory-demand` | memory-demand |
| `explicit-context-only` | explicit-context-only |
| `autonomy-support` | autonomy-support |
| `context-aware-phases` | context-aware-phases |
