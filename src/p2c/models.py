"""Core data contract for the P2C Review Engine.

Every object here is append-only by convention: analysis layers add new records rather
than mutating ingested Plaud output. Field names are part of the public contract and are
validated by :mod:`p2c.guardrails`.

Design rules encoded here (see docs/SPEC.md section 1):

* There is no deception, credibility, or truthfulness field. There never will be.
* Diarization clusters (``speaker_cluster``) are kept separate from adjudicated identity
  (``speaker_identity`` + ``identity_basis``).
* Everything reportable carries a verbatim quote, a millisecond timestamp, an evidence
  tier, and a detector provenance string.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from typing import Any


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class EvidenceTier(str, enum.Enum):
    """How directly a datum is observable.

    OBSERVATION   -- present in the record as words or events (e.g. "you will be fired").
    MEASUREMENT   -- computed from timing/audio (e.g. interruption rate, WER).
    INFERENCE     -- analyst/model interpretation of observations.
    RESEARCH_ONLY -- weak-basis features (latency, hedging, pitch). Never a red flag.
    """

    OBSERVATION = "OBSERVATION"
    MEASUREMENT = "MEASUREMENT"
    INFERENCE = "INFERENCE"
    RESEARCH_ONLY = "RESEARCH_ONLY"


class FindingStrength(str, enum.Enum):
    ESTABLISHED = "ESTABLISHED"
    STRONGLY_SUPPORTED = "STRONGLY_SUPPORTED"
    SUPPORTED = "SUPPORTED"
    AMBIGUOUS = "AMBIGUOUS"
    NOT_ASSESSABLE = "NOT_ASSESSABLE"
    CONTRADICTED = "CONTRADICTED"


class GateStatus(str, enum.Enum):
    PASS = "pass"
    PASS_WITH_WARNINGS = "pass_with_warnings"
    BLOCKED = "blocked"


class IdentityBasis(str, enum.Enum):
    DIARIZATION_ONLY = "diarization_only"
    PLAUD_AUTO_LABEL = "plaud_auto_label"
    MANUAL_ASSERTED = "manual_asserted"
    MANUAL_CONFIRMED_AGAINST_AUDIO = "manual_confirmed_against_audio"
    SELF_IDENTIFIED_ON_RECORD = "self_identified_on_record"


class SpeakerRole(str, enum.Enum):
    INTERVIEWER = "interviewer"
    SUBJECT = "subject"
    SECOND_INTERVIEWER = "second_interviewer"
    REPRESENTATIVE = "representative"
    INTERPRETER = "interpreter"
    WITNESS = "witness"
    UNKNOWN = "unknown"


class ConversationSetting(str, enum.Enum):
    """Interaction setting supplied by the case manifest, never inferred from wording."""

    UNKNOWN = "unknown"
    INVESTIGATIVE_INTERVIEW = "investigative_interview"
    WORKPLACE_INTERVIEW = "workplace_interview"
    DEPOSITION = "deposition"
    DIRECT_EXAMINATION = "direct_examination"
    CROSS_EXAMINATION = "cross_examination"
    ORDINARY_CONVERSATION = "ordinary_conversation"


class ContextSource(str, enum.Enum):
    """Permitted source for a contextual factor."""

    DOCUMENTED_METADATA = "documented_metadata"
    SELF_REPORTED_ON_RECORD = "self_reported_on_record"
    OBSERVED_ON_RECORD = "observed_on_record"


class QuestionType(str, enum.Enum):
    OPEN_INVITATION = "OPEN_INVITATION"
    OPEN_PROBE = "OPEN_PROBE"
    SPECIFIC_OPEN = "SPECIFIC_OPEN"
    CLOSED_FACTUAL = "CLOSED_FACTUAL"
    YES_NO = "YES_NO"
    FORCED_CHOICE = "FORCED_CHOICE"
    LEADING = "LEADING"
    ASSUMPTIVE = "ASSUMPTIVE"
    MULTIPLE_QUESTION = "MULTIPLE_QUESTION"
    NEGATIVE_TAG = "NEGATIVE_TAG"
    HYPOTHETICAL = "HYPOTHETICAL"
    CLARIFICATION = "CLARIFICATION"
    SUMMARY_CHECKBACK = "SUMMARY_CHECKBACK"
    REPEATED_PROPOSITION = "REPEATED_PROPOSITION"
    DECLARATIVE_QUESTION = "DECLARATIVE_QUESTION"
    AGREEMENT_TAG = "AGREEMENT_TAG"
    NEGATIVE_POLARITY = "NEGATIVE_POLARITY"
    DOUBLE_NEGATIVE = "DOUBLE_NEGATIVE"
    WHY_CAUSAL_REQUEST = "WHY_CAUSAL_REQUEST"
    FORMULATION_CONFIRMATION = "FORMULATION_CONFIRMATION"
    PRIOR_STATEMENT_CONFIRMATION = "PRIOR_STATEMENT_CONFIRMATION"
    PRECISION_DEMAND = "PRECISION_DEMAND"


class InterviewerActLabel(str, enum.Enum):
    RAPPORT = "RAPPORT"
    PROCEDURAL_EXPLANATION = "PROCEDURAL_EXPLANATION"
    OPEN_ACCOUNT_REQUEST = "OPEN_ACCOUNT_REQUEST"
    ACTIVE_LISTENING = "ACTIVE_LISTENING"
    VERIFIABILITY_PROMPT = "VERIFIABILITY_PROMPT"
    EVIDENCE_DISCLOSURE = "EVIDENCE_DISCLOSURE"
    EVIDENCE_CHALLENGE = "EVIDENCE_CHALLENGE"
    EVIDENCE_PLOY_UNVERIFIED = "EVIDENCE_PLOY_UNVERIFIED"
    STAGED_EVIDENCE_PROP = "STAGED_EVIDENCE_PROP"
    ACCUSATION = "ACCUSATION"
    GUILT_ASSERTION = "GUILT_ASSERTION"
    DENIAL_INTERRUPTION = "DENIAL_INTERRUPTION"
    MINIMIZATION = "MINIMIZATION"
    RATIONALIZATION_THEME = "RATIONALIZATION_THEME"
    MAXIMIZATION = "MAXIMIZATION"
    CONSEQUENCE_REFERENCE = "CONSEQUENCE_REFERENCE"
    IMPLIED_LENIENCY = "IMPLIED_LENIENCY"
    ALTERNATIVE_QUESTION = "ALTERNATIVE_QUESTION"
    REPETITION = "REPETITION"
    TOPIC_SHIFT = "TOPIC_SHIFT"
    STRATEGIC_SILENCE = "STRATEGIC_SILENCE"
    AUTHORITY_PRESSURE = "AUTHORITY_PRESSURE"
    THIRD_PARTY_REFERENCE = "THIRD_PARTY_REFERENCE"
    UNNAMED_WITNESS_REFERENCE = "UNNAMED_WITNESS_REFERENCE"
    TIME_PRESSURE = "TIME_PRESSURE"
    COGNITIVE_LOAD_DEMAND = "COGNITIVE_LOAD_DEMAND"
    INTERVIEWER_SUMMARY_ADOPTION_REQUEST = "INTERVIEWER_SUMMARY_ADOPTION_REQUEST"
    GROUND_RULES_EXPLAINED = "GROUND_RULES_EXPLAINED"
    AUTONOMY_SUPPORT = "AUTONOMY_SUPPORT"
    COMPREHENSION_CHECK = "COMPREHENSION_CHECK"
    MEMORY_SUPPORT_PROMPT = "MEMORY_SUPPORT_PROMPT"
    FORMULATION = "FORMULATION"
    CORRECTION_INVITED = "CORRECTION_INVITED"
    NEGATIVE_FEEDBACK = "NEGATIVE_FEEDBACK"
    QUESTION_REPHRASED = "QUESTION_REPHRASED"
    QUESTION_REPEATED_UNCHANGED = "QUESTION_REPEATED_UNCHANGED"
    PRIOR_STATEMENT_DISCLOSURE = "PRIOR_STATEMENT_DISCLOSURE"
    IMPEACHMENT_CHALLENGE = "IMPEACHMENT_CHALLENGE"
    EXPLANATION_INVITED = "EXPLANATION_INVITED"
    ANSWER_RESTRICTION = "ANSWER_RESTRICTION"
    LEXICAL_REFRAMING = "LEXICAL_REFRAMING"
    CLOSURE_SUMMARY = "CLOSURE_SUMMARY"


class SubjectResponseLabel(str, enum.Enum):
    FREE_NARRATIVE = "FREE_NARRATIVE"
    DIRECT_ANSWER = "DIRECT_ANSWER"
    ELABORATION = "ELABORATION"
    CLARIFICATION_REQUEST = "CLARIFICATION_REQUEST"
    CORRECTION_OF_INTERVIEWER = "CORRECTION_OF_INTERVIEWER"
    EXPLICIT_UNCERTAINTY = "EXPLICIT_UNCERTAINTY"
    DO_NOT_REMEMBER = "DO_NOT_REMEMBER"
    RECORDS_NOT_MEMORY = "RECORDS_NOT_MEMORY"
    REFUSAL = "REFUSAL"
    NONRESPONSIVE = "NONRESPONSIVE"
    QUALIFIED_AGREEMENT = "QUALIFIED_AGREEMENT"
    ACQUIESCENCE = "ACQUIESCENCE"
    DENIAL = "DENIAL"
    ADMISSION = "ADMISSION"
    RETRACTION = "RETRACTION"
    SELF_CORRECTION = "SELF_CORRECTION"
    REPRESENTATION_REQUEST = "REPRESENTATION_REQUEST"
    BREAK_REQUEST = "BREAK_REQUEST"
    MISUNDERSTANDING_STATED = "MISUNDERSTANDING_STATED"
    PRECISION_DECLINED = "PRECISION_DECLINED"
    NO_BASIS_TO_KNOW = "NO_BASIS_TO_KNOW"


class CoercionObservationLabel(str, enum.Enum):
    EXPLICIT_THREAT = "EXPLICIT_THREAT"
    EXPLICIT_PROMISE = "EXPLICIT_PROMISE"
    JOB_LOSS_THREAT = "JOB_LOSS_THREAT"
    LAW_ENFORCEMENT_REFERRAL_THREAT = "LAW_ENFORCEMENT_REFERRAL_THREAT"
    FAMILY_THIRD_PARTY_THREAT = "FAMILY_THIRD_PARTY_THREAT"
    INSULT_DEGRADATION = "INSULT_DEGRADATION"
    REPRESENTATION_REQUEST_UNHONORED = "REPRESENTATION_REQUEST_UNHONORED"
    BREAK_REQUEST_DENIED = "BREAK_REQUEST_DENIED"
    EXIT_REQUEST_UNHONORED = "EXIT_REQUEST_UNHONORED"
    DEPRIVATION_REFERENCE = "DEPRIVATION_REFERENCE"
    EXTREME_DURATION = "EXTREME_DURATION"
    LATE_HOUR = "LATE_HOUR"
    REPEATED_PRESSURE_AFTER_DENIAL = "REPEATED_PRESSURE_AFTER_DENIAL"


class ProcessFlagLabel(str, enum.Enum):
    RIGHTS_OR_CAUTION_GIVEN = "RIGHTS_OR_CAUTION_GIVEN"
    UPJOHN_WARNING_GIVEN = "UPJOHN_WARNING_GIVEN"
    INVESTIGATORY_PURPOSE_STATED = "INVESTIGATORY_PURPOSE_STATED"
    RECORDING_DISCLOSED = "RECORDING_DISCLOSED"
    CONSENT_STATED = "CONSENT_STATED"
    INTERPRETER_PRESENT = "INTERPRETER_PRESENT"
    REPRESENTATION_OFFERED = "REPRESENTATION_OFFERED"
    REPRESENTATION_DECLINED = "REPRESENTATION_DECLINED"
    WEINGARTEN_REQUEST = "WEINGARTEN_REQUEST"
    VOLUNTARY_ATTENDANCE_STATED = "VOLUNTARY_ATTENDANCE_STATED"
    DOOR_LOCKED_REFERENCE = "DOOR_LOCKED_REFERENCE"


class InterviewPhase(str, enum.Enum):
    # Legacy values remain loadable for compatibility with saved analysis runs.
    INTRODUCTORY = "INTRODUCTORY"
    INFORMATIONAL = "INFORMATIONAL"
    ASSESSMENT = "ASSESSMENT"
    ADMISSION_SEEKING = "ADMISSION_SEEKING"
    CLOSURE = "CLOSURE"
    ORIENTATION = "ORIENTATION"
    ENGAGEMENT = "ENGAGEMENT"
    FREE_ACCOUNT = "FREE_ACCOUNT"
    CLARIFICATION = "CLARIFICATION"
    EVIDENCE_PRESENTATION = "EVIDENCE_PRESENTATION"
    CHALLENGE = "CHALLENGE"
    PROCEDURAL_PAUSE = "PROCEDURAL_PAUSE"


class InteractionSequenceKind(str, enum.Enum):
    REPAIR = "REPAIR"
    FORMULATION = "FORMULATION"
    CHALLENGE = "CHALLENGE"
    ANSWER_CHANGE = "ANSWER_CHANGE"
    MEMORY_DEMAND = "MEMORY_DEMAND"


class InteractionSequenceOutcome(str, enum.Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    TRANSFORMED = "TRANSFORMED"
    RESPONDED = "RESPONDED"
    NO_RESPONSE = "NO_RESPONSE"
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    CHANGED = "CHANGED"


class InteractionConditionCategory(str, enum.Enum):
    COMPREHENSION_LANGUAGE = "COMPREHENSION_LANGUAGE"
    MEMORY = "MEMORY"
    SOCIAL_PRESSURE = "SOCIAL_PRESSURE"
    PHYSICAL_CONTEXT = "PHYSICAL_CONTEXT"
    SELF_REPORTED_CONTEXT = "SELF_REPORTED_CONTEXT"
    AUTONOMY_SUPPORT = "AUTONOMY_SUPPORT"
    RESPONSE_SHIFT = "RESPONSE_SHIFT"
    OTHER = "OTHER"


class DiscrepancyKind(str, enum.Enum):
    NEGATION = "NEGATION"
    NUMBER = "NUMBER"
    MONEY = "MONEY"
    DATE_TIME = "DATE_TIME"
    NAME_ENTITY = "NAME_ENTITY"
    IDENTIFIER = "IDENTIFIER"
    MODAL_CERTAINTY = "MODAL_CERTAINTY"
    OMISSION = "OMISSION"
    INSERTION_HALLUCINATION_CANDIDATE = "INSERTION_HALLUCINATION_CANDIDATE"
    SPEAKER_ATTRIBUTION = "SPEAKER_ATTRIBUTION"
    POLISH_NORMALIZATION = "POLISH_NORMALIZATION"
    OTHER_SUBSTITUTION = "OTHER_SUBSTITUTION"


class CollisionOutcome(str, enum.Enum):
    CORROBORATED = "CORROBORATED"
    CONTRADICTED = "CONTRADICTED"
    UNEXAMINED = "UNEXAMINED"
    UNVERIFIABLE_AS_FRAMED = "UNVERIFIABLE_AS_FRAMED"


class RedFlagPriority(str, enum.Enum):
    CRITICAL_FACTUAL_INTEGRITY = "CRITICAL_FACTUAL_INTEGRITY"
    CRITICAL_PROCESS = "CRITICAL_PROCESS"
    HIGH_INVESTIGATIVE = "HIGH_INVESTIGATIVE"
    MODERATE_INTERACTIONAL = "MODERATE_INTERACTIONAL"
    RESEARCH_ONLY = "RESEARCH_ONLY"


# ---------------------------------------------------------------------------
# Source / session objects
# ---------------------------------------------------------------------------


@dataclass
class AudioIntegrity:
    """G0 output for the original recording."""

    path: str | None = None
    sha256: str | None = None
    byte_size: int | None = None
    container: str | None = None
    codec: str | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    duration_ms: int | None = None
    transcoded_copy: bool = False
    clipping_pct: float | None = None
    silence_pct: float | None = None
    snr_proxy_db: float | None = None
    dropout_intervals_ms: list[tuple[int, int]] = field(default_factory=list)
    probe_backend: str = "none"
    notes: list[str] = field(default_factory=list)


@dataclass
class PlaudArtifacts:
    """Provenance of every Plaud-produced derivative supplied to the engine."""

    transcript_path: str | None = None
    transcript_sha256: str | None = None
    transcript_format: str | None = None  # srt | txt | json | docx
    auto_polish_suspected: bool = False
    auto_polish_basis: list[str] = field(default_factory=list)
    speaker_labels_present: bool = False
    timestamps_present: bool = False
    summary_path: str | None = None
    summary_sha256: str | None = None
    summary_template: str | None = None
    app_version: str | None = None
    firmware_version: str | None = None
    device_model: str | None = None
    transcription_language_setting: str | None = None
    retranscribed: bool | None = None
    merged_file: bool | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class Speaker:
    speaker_cluster: str
    role: SpeakerRole = SpeakerRole.UNKNOWN
    display_label: str | None = None
    speaker_identity: str | None = None
    identity_basis: IdentityBasis = IdentityBasis.DIARIZATION_ONLY
    diarization_confidence: float | None = None
    is_interpreter: bool = False
    languages: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def identity_is_reportable(self) -> bool:
        """Identity may only be asserted when its basis is stronger than clustering."""
        return self.speaker_identity is not None and self.identity_basis not in (
            IdentityBasis.DIARIZATION_ONLY,
            IdentityBasis.PLAUD_AUTO_LABEL,
        )


@dataclass
class Utterance:
    utterance_id: str
    start_ms: int
    end_ms: int
    speaker_cluster: str
    plaud_text: str
    reference_text: str | None = None
    independent_asr_text: str | None = None
    text_layer_used: str = "plaud"  # plaud | reference | independent_asr
    overlap: bool = False
    word_confidences: list[float] = field(default_factory=list)
    audio_quality_flags: list[str] = field(default_factory=list)
    audio_verified: bool = False
    source_line_ref: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)

    @property
    def text(self) -> str:
        """The best available text layer, preferring human-adjudicated reference text."""
        if self.text_layer_used == "reference" and self.reference_text:
            return self.reference_text
        if self.text_layer_used == "independent_asr" and self.independent_asr_text:
            return self.independent_asr_text
        return self.reference_text or self.plaud_text


@dataclass
class SummaryArtifact:
    """A Plaud AI summary/notes export. Comparison artifact only, never evidence."""

    path: str | None = None
    sha256: str | None = None
    text: str = ""
    template_name: str | None = None
    generated_before_transcript_edits: bool | None = None


@dataclass
class DocumentedContextFactor:
    """Context supplied as metadata or stated explicitly in the record.

    The engine does not infer hidden psychological or medical states. ``description``
    records only what the source says; ``notes`` may document collection limitations.
    """

    factor_id: str = field(default_factory=lambda: _new_id("ctx"))
    kind: str = "other"
    source: ContextSource = ContextSource.DOCUMENTED_METADATA
    description: str = ""
    utterance_id: str | None = None
    start_ms: int | None = None
    verbatim_quote: str = ""
    notes: list[str] = field(default_factory=list)


@dataclass
class Session:
    session_id: str = field(default_factory=lambda: _new_id("sess"))
    case_ref: str | None = None
    recorded_start_utc: str | None = None
    display_timezone: str | None = None
    jurisdiction: str | None = None
    interview_type: str | None = None  # subject | witness | audit | HR | deposition
    custody_context: str | None = None
    conversation_setting: ConversationSetting = ConversationSetting.UNKNOWN
    documented_context: list[DocumentedContextFactor] = field(default_factory=list)
    consent_basis: str | None = None
    audio: AudioIntegrity = field(default_factory=AudioIntegrity)
    plaud: PlaudArtifacts = field(default_factory=PlaudArtifacts)
    speakers: list[Speaker] = field(default_factory=list)
    utterances: list[Utterance] = field(default_factory=list)
    summary: SummaryArtifact | None = None
    recording_gaps_ms: list[tuple[int, int]] = field(default_factory=list)
    engine_version: str = "0.0.0"
    notes: list[str] = field(default_factory=list)

    def speaker(self, cluster: str) -> Speaker | None:
        for spk in self.speakers:
            if spk.speaker_cluster == cluster:
                return spk
        return None

    def role_of(self, cluster: str) -> SpeakerRole:
        spk = self.speaker(cluster)
        return spk.role if spk else SpeakerRole.UNKNOWN

    def utterance(self, utterance_id: str) -> Utterance | None:
        for utt in self.utterances:
            if utt.utterance_id == utterance_id:
                return utt
        return None

    @property
    def transcript_duration_ms(self) -> int:
        return max((u.end_ms for u in self.utterances), default=0)


# ---------------------------------------------------------------------------
# Annotation objects
# ---------------------------------------------------------------------------


@dataclass
class Annotation:
    """Common provenance carried by every machine- or human-produced label."""

    annotation_id: str = field(default_factory=lambda: _new_id("ann"))
    utterance_id: str = ""
    start_ms: int = 0
    end_ms: int = 0
    verbatim_quote: str = ""
    matched_text: str | None = None
    rule_id: str | None = None
    detector: str = "rule"
    confidence: float = 1.0
    evidence_tier: EvidenceTier = EvidenceTier.OBSERVATION
    audio_verified: bool = False
    review_status: str = "unreviewed"  # unreviewed | accepted | edited | rejected
    notes: list[str] = field(default_factory=list)


@dataclass
class QuestionAnalysis(Annotation):
    question_types: list[QuestionType] = field(default_factory=list)
    embedded_question_count: int = 1
    proposition_introduced: str | None = None
    alternatives_supplied: list[str] = field(default_factory=list)
    correction_explicitly_invited: bool = False


@dataclass
class InterviewerAct(Annotation):
    labels: list[InterviewerActLabel] = field(default_factory=list)
    phase: InterviewPhase | None = None
    evidence_refs: list[str] = field(default_factory=list)
    evidence_status: str | None = (
        None  # verified|partly_verified|withheld|hypothetical|unsupported
    )
    justified_by_new_evidence: bool | None = None
    repetition_index: int | None = None
    silence_after_ms: int | None = None


@dataclass
class SubjectResponse(Annotation):
    labels: list[SubjectResponseLabel] = field(default_factory=list)
    responds_to_utterance_id: str | None = None
    answer_attribution_confidence: float = 1.0
    response_latency_ms: int | None = None
    within_contamination_window: bool = False
    contamination_window_trigger_ids: list[str] = field(default_factory=list)


@dataclass
class CoercionObservation(Annotation):
    labels: list[CoercionObservationLabel] = field(default_factory=list)
    quoted_span: str = ""
    requires_human_review: bool = True


@dataclass
class ProcessEvent(Annotation):
    flags: list[ProcessFlagLabel] = field(default_factory=list)


@dataclass
class Discrepancy(Annotation):
    kind: DiscrepancyKind = DiscrepancyKind.OTHER_SUBSTITUTION
    plaud_span: str = ""
    reference_span: str = ""
    is_critical: bool = False
    inverts_meaning: bool = False
    layer_compared: str = "plaud_vs_reference"


# ---------------------------------------------------------------------------
# Claims, evidence, provenance
# ---------------------------------------------------------------------------


@dataclass
class Exhibit:
    exhibit_id: str
    description: str
    kind: str = (
        "document"  # document | log | transaction | communication | witness | video
    )
    authenticated: bool = False
    source: str | None = None
    content_summary: str | None = None
    keywords: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Claim:
    claim_id: str = field(default_factory=lambda: _new_id("claim"))
    text: str = ""
    atomic_propositions: list[str] = field(default_factory=list)
    asserted_by_cluster: str | None = None
    source_utterance_ids: list[str] = field(default_factory=list)
    start_ms: int = 0
    required_evidence: list[str] = field(default_factory=list)
    verifiable_details: list[str] = field(default_factory=list)
    unverifiable_details: list[str] = field(default_factory=list)
    verification_attempted: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def verifiability_ratio(self) -> float | None:
        total = len(self.verifiable_details) + len(self.unverifiable_details)
        if total == 0:
            return None
        return len(self.verifiable_details) / total


@dataclass
class EvidenceLink:
    claim_id: str
    exhibit_id: str | None
    outcome: CollisionOutcome
    basis: str = ""
    confidence: float = 0.5
    evidence_tier: EvidenceTier = EvidenceTier.INFERENCE
    notes: list[str] = field(default_factory=list)


@dataclass
class FactNode:
    fact_id: str = field(default_factory=lambda: _new_id("fact"))
    statement: str = ""
    first_appearance_cluster: str | None = None
    first_appearance_ms: int | None = None
    first_appearance_utterance_id: str | None = None
    first_appearance_form: str | None = (
        None  # leading_question | disclosure | free_narrative | ...
    )
    subject_first_statement_ms: int | None = None
    subject_first_statement_utterance_id: str | None = None
    present_in_prior_free_narrative: bool = False
    wording_similarity_to_interviewer: float | None = None
    interviewer_originated: bool = False
    independent_corroboration: list[str] = field(default_factory=list)
    assessment: str = ""
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Metrics, findings, gates
# ---------------------------------------------------------------------------


@dataclass
class Metric:
    name: str
    value: float | int | None
    unit: str = ""
    evidence_tier: EvidenceTier = EvidenceTier.MEASUREMENT
    components: dict[str, float] = field(default_factory=dict)
    basis: str = ""
    caveat: str = ""


@dataclass
class PhaseSpan:
    phase: InterviewPhase
    start_ms: int
    end_ms: int
    basis: str = ""


@dataclass
class EscalationTimeline:
    phases: list[PhaseSpan] = field(default_factory=list)
    first_accusatorial_ms: int | None = None
    first_open_account_request_ms: int | None = None
    first_evidence_disclosure_ms: int | None = None
    premature_escalation: bool = False
    basis: str = ""


@dataclass
class InteractionSequence:
    """A multi-turn observable interaction, with no credibility conclusion."""

    sequence_id: str = field(default_factory=lambda: _new_id("seq"))
    kind: InteractionSequenceKind = InteractionSequenceKind.REPAIR
    outcome: InteractionSequenceOutcome = InteractionSequenceOutcome.RESPONDED
    start_ms: int = 0
    end_ms: int = 0
    utterance_ids: list[str] = field(default_factory=list)
    trigger_utterance_id: str | None = None
    response_utterance_id: str | None = None
    proposition: str = ""
    source_utterance_ids: list[str] = field(default_factory=list)
    added_language: list[str] = field(default_factory=list)
    observable_basis: str = ""
    alternative_explanations: list[str] = field(default_factory=list)
    evidence_tier: EvidenceTier = EvidenceTier.OBSERVATION
    confidence: float = 1.0


@dataclass
class InteractionCondition:
    """A condition relevant to interpreting the exchange, not a diagnosis."""

    condition_id: str = field(default_factory=lambda: _new_id("cond"))
    category: InteractionConditionCategory = (
        InteractionConditionCategory.COMPREHENSION_LANGUAGE
    )
    label: str = ""
    start_ms: int = 0
    end_ms: int = 0
    utterance_ids: list[str] = field(default_factory=list)
    verbatim_quote: str = ""
    observable_basis: str = ""
    can_conclude: str = ""
    cannot_conclude: str = ""
    alternative_explanations: list[str] = field(default_factory=list)
    source: ContextSource = ContextSource.SELF_REPORTED_ON_RECORD
    evidence_tier: EvidenceTier = EvidenceTier.OBSERVATION
    confidence: float = 1.0


@dataclass
class PolicyMismatch:
    policy_pack: str
    requirement_id: str
    requirement_text: str
    observed: str
    message: str = (
        "Potential mismatch with configured policy; legal/process review required."
    )
    evidence_tier: EvidenceTier = EvidenceTier.OBSERVATION


@dataclass
class Finding:
    finding_id: str = field(default_factory=lambda: _new_id("find"))
    track: str = "B"  # A=integrity, B=conduct/process, C=claims/evidence
    title: str = ""
    strength: FindingStrength = FindingStrength.AMBIGUOUS
    evidence_tier: EvidenceTier = EvidenceTier.OBSERVATION
    priority: RedFlagPriority = RedFlagPriority.MODERATE_INTERACTIONAL
    summary: str = ""
    verbatim_quote: str = ""
    timestamp_ms: int | None = None
    utterance_ids: list[str] = field(default_factory=list)
    claim_ids: list[str] = field(default_factory=list)
    fact_ids: list[str] = field(default_factory=list)
    annotation_ids: list[str] = field(default_factory=list)
    alternative_interpretation: str = ""
    verification_required: str = ""
    audio_verified: bool = False
    detector: str = "rule"
    rule_id: str | None = None
    research_basis: list[str] = field(default_factory=list)


@dataclass
class GateCheck:
    check_id: str
    passed: bool
    detail: str = ""
    blocking: bool = False


@dataclass
class GateResult:
    gate_id: str
    status: GateStatus = GateStatus.PASS
    checks: list[GateCheck] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return self.status is GateStatus.BLOCKED

    def add(self, check: GateCheck) -> None:
        self.checks.append(check)
        if not check.passed and check.blocking:
            self.status = GateStatus.BLOCKED
        elif not check.passed and self.status is GateStatus.PASS:
            self.status = GateStatus.PASS_WITH_WARNINGS


@dataclass
class AuditEntry:
    timestamp_utc: str
    actor: str
    action: str
    target: str = ""
    detail: str = ""
    engine_version: str = ""


@dataclass
class AnalysisResult:
    session: Session
    gates: list[GateResult] = field(default_factory=list)
    discrepancies: list[Discrepancy] = field(default_factory=list)
    questions: list[QuestionAnalysis] = field(default_factory=list)
    interviewer_acts: list[InterviewerAct] = field(default_factory=list)
    subject_responses: list[SubjectResponse] = field(default_factory=list)
    coercion_observations: list[CoercionObservation] = field(default_factory=list)
    process_events: list[ProcessEvent] = field(default_factory=list)
    escalation: EscalationTimeline = field(default_factory=EscalationTimeline)
    interaction_sequences: list[InteractionSequence] = field(default_factory=list)
    interaction_conditions: list[InteractionCondition] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    exhibits: list[Exhibit] = field(default_factory=list)
    evidence_links: list[EvidenceLink] = field(default_factory=list)
    facts: list[FactNode] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    policy_mismatches: list[PolicyMismatch] = field(default_factory=list)
    method_audit: dict[str, Any] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    audit_log: list[AuditEntry] = field(default_factory=list)
    config_snapshot: dict[str, Any] = field(default_factory=dict)

    def gate(self, gate_id: str) -> GateResult | None:
        for gate in self.gates:
            if gate.gate_id == gate_id:
                return gate
        return None

    def metric(self, name: str) -> Metric | None:
        for metric in self.metrics:
            if metric.name == name:
                return metric
        return None

    @property
    def blocked_gates(self) -> list[GateResult]:
        return [g for g in self.gates if g.blocked]
