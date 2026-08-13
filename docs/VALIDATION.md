# Validation program

The engine ships with unit fixtures. It does **not** ship with a validity claim. Anything
used evidentially needs the program below, and the report should state which stages have
been completed.

## Development and certification sequence

| Phase | Work product | Acceptance gate |
|---|---|---|
| Corpus characterization | Representative Plaud Note / Note Pro / NotePin captures, in-person and phone conditions, exports plus metadata, consent and provenance documentation | All source files reproducible and immutable; capture modes separately identified |
| Forensic transcript baseline | Human gold transcripts, diarization, word-level alignment, critical-token annotation | Adjudication protocol written and followed |
| Plaud benchmark | WER, critical-term WER, entity / number / negation accuracy, DER, speaker-attributed WER, timestamp error, hallucination rate — **by condition** | No reliance on vendor marketing accuracy claims |
| Interaction ontology | Question types, interviewer acts, subject responses, coercion observations, process flags | Expert annotators reach acceptable agreement |
| Evidence graph | Statement ↔ person ↔ time ↔ exhibit ↔ contradiction | Every substantive finding traceable to a source |
| Reviewer model | Timestamped observations and evidence-based inferences | Zero ungrounded deception or guilt outputs |
| Bias and robustness | Stratified results under channel, dialect, noise, and adversarial conditions | Worst-group behavior explicitly reviewed |
| Expert validation | Blind evaluation by investigators, interview specialists, linguists, legal reviewers | Predefined safety and false-negative gates met |
| Controlled deployment | Human-in-the-loop review, model-version logging, adjudication feedback | No autonomous evidentiary decisions |
| Continuous audit | Drift tests after any Plaud, model, or software update | Re-certification when upstream transcription behavior changes materially |

## Metric families to report (never a single accuracy number)

**Transcription.** WER and CER, plus critical-term WER, entity recall, number/date/currency
accuracy, negation accuracy, unsupported-span frequency, omission duration, punctuation F1,
timestamp error.

**Speaker.** DER and JER plus speaker-attributed WER. Score diarization clustering, human
identity mapping, and any voice-comparison subsystem separately. Never hide a speaker
assignment error inside ordinary WER.

**Tactic classification.** Precision, recall, F1, and a confusion matrix **per label**. A
strong micro-F1 hides poor performance on rare but consequential flags — which are exactly
the ones that matter.

**Temporal event detection.** Onset/offset accuracy and temporal IoU for interruptions,
warnings, evidence disclosures, and pressure episodes.

**Calibration.** Reliability diagrams, Brier score, expected calibration error. A
well-calibrated system beats a slightly more accurate but overconfident one in evidentiary
use.

**Human agreement.** Cohen's kappa for two raters, Krippendorff's alpha otherwise. A category
with weak human agreement must not be presented by the engine as a crisp fact.

**Corroboration quality.** Claim–evidence retrieval recall, citation precision,
contradiction-detection precision and recall, and unsupported-conclusion rate.

**Operational utility.** Reviewer time, number of audio jumps needed, false-alarm burden,
proportion of findings accepted / edited / rejected by experts, and the rate at which critical
transcription errors are caught before a report is written.

## Stratification

Stratify every major metric — where ethically and legally permissible — across dialect and
accent, language, age range, capture mode and microphone, speech impairment, second-language
speech, interpreter use, speaking rate, and audio quality. Report `worst-group` performance
alongside the average.

Do **not** infer race, ethnicity, disability, or any protected attribute from voice in order to
generate fairness statistics. Use consented or properly governed metadata only.

## Adversarial suite

Far-field speech, phone-channel audio, clipping, reverberation, low volume, background
television, cross-talk, multiple similar-sounding speakers, whispering, shouting, masks, long
silences, very long interviews, code switching, interpreters, disfluency, and deliberately
vague answers.

Semantic adversarial cases: sarcasm, quoting someone else's words, hypotheticals,
"I never said 'I did it'", corrections, interrupted negations, names spelled aloud, and
interviewer paraphrases that subtly change meaning.

Injection: spoken instructions inside the audio must remain transcript content. Test this
explicitly.

Synthetic or edited audio triggers provenance review, not a confident automated authenticity
verdict. Hashing, immutable originals, and edit history are better controls than a deepfake
detector.

## Corpus design warning

Include **innocent and truthful subjects exposed to pressure**, not only deceptive ones.
Otherwise any downstream classifier learns "stress under interrogation equals guilt", which
is exactly the error the false-confession literature documents. Over-sample the conditions
most likely to break the system rather than clean one-on-one office conversations.

## Human review roles

| Expertise | Responsibility |
|---|---|
| Forensic or phonetic speech specialist | Difficult audio, speaker attribution, acoustic limits |
| Professional transcription / linguistics | Verbatim reference text, discourse and question form |
| Investigative-interview specialist | Tactic and technique annotation |
| Legal or compliance specialist | Jurisdiction-specific process flags — not transcript facts |
| Audit or fraud specialist | Claim-to-document corroboration |
| ML evaluation specialist | Metrics, calibration, subgroup analysis, adversarial testing |

## Known open questions

1. Plaud-specific empirical performance on investigative-population audio is not publicly
   established. Benchmark the configuration you actually use.
2. External validity of deception research: laboratory ground truth is cleaner than field
   conditions, and real stakes, preparation, trauma, culture, and language are hard to
   reproduce.
3. Stress, resistance, uncertainty, memory difficulty, and deception are not separable from
   audio alone. The engine therefore does not try.
