# P2C internal module interfaces (binding contract)

All modules import types from `p2c.models` and config from `p2c.config`. No module mutates
ingested Plaud text. Every returned annotation must set `rule_id`, `detector`,
`evidence_tier`, `verbatim_quote`, `start_ms`, `end_ms`, `utterance_id`.

```python
# p2c/config.py
@dataclass
class EngineConfig:
    taxonomy: dict[str, Any]
    settings: dict[str, Any]        # taxonomy["settings"]
    thresholds: dict[str, Any]      # taxonomy["thresholds"]
    indices: dict[str, Any]         # taxonomy["indices"]
    critical_tokens: dict[str, Any]
    red_flags: dict[str, Any]
    policy_pack: dict[str, Any] | None
    config_dir: Path
    def snapshot(self) -> dict[str, Any]: ...
    def rules(self, section: str, label: str) -> list[dict[str, Any]]: ...
    def compiled(self, section: str) -> dict[str, list[tuple[str, re.Pattern[str]]]]:
        """{label: [(rule_id, compiled_pattern), ...]} for pattern-bearing rules only."""

def load_config(config_dir: str | Path | None = None,
                policy_pack: str | None = None) -> EngineConfig: ...

# p2c/guardrails.py
PROHIBITED_KEYS: frozenset[str]          # deception_score, credibility_score, ...
DISCLAIMER: str                          # standing methodological limitations notice
class GuardrailViolation(Exception): ...
def validate_payload(payload: Any, path: str = "$") -> None       # raises GuardrailViolation
def neutralize_prompt_injection(text: str) -> str                 # returns fenced, escaped text
def assert_identity_reportable(speaker: Speaker) -> None

# p2c/ingest/__init__.py
def load_transcript(path: str | Path, fmt: str | None = None) -> tuple[list[Utterance], list[Speaker], dict[str, Any]]
    """Auto-detect srt|txt|json. Third element is a provenance dict:
       {"format":..., "speaker_labels_present":bool, "timestamps_present":bool,
        "line_count":int, "warnings":[str]}"""
def load_summary(path: str | Path) -> SummaryArtifact
def load_evidence(path: str | Path) -> tuple[list[Exhibit], list[str]]   # exhibits, declared_claim_texts

# p2c/audio.py
def probe(path: str | Path) -> AudioIntegrity     # ffprobe if available, else hash-only
def hash_file(path: str | Path) -> str

# p2c/integrity.py  (G0)
def run(session: Session, cfg: EngineConfig) -> GateResult

# p2c/asr.py
class IndependentASR(Protocol):
    name: str
    def transcribe(self, audio_path: str) -> list[Utterance]: ...
class NullASR: ...        # returns []
class WhisperCLIASR: ...  # shells out to `whisper` if installed; never required
def get_backend(name: str) -> IndependentASR

# p2c/align.py  (G1)
def reconcile(session: Session, cfg: EngineConfig) -> tuple[GateResult, list[Discrepancy], list[Metric]]
    """Compares plaud_text against reference_text and/or independent_asr_text per
    utterance. Emits Discrepancy per critical-token divergence, WER/CER metrics,
    Auto-Polish detection, omission/insertion screening. Blocking when a critical
    discrepancy exists on any utterance."""
def critical_tokens(text: str, cfg: EngineConfig) -> dict[str, list[str]]
def wer(reference: str, hypothesis: str) -> tuple[float, dict[str, int]]

# p2c/questions.py
def classify(session: Session, cfg: EngineConfig) -> list[QuestionAnalysis]
    """One QuestionAnalysis per interviewer utterance containing at least one question."""

# p2c/responses.py
def classify(session: Session, cfg: EngineConfig,
             questions: list[QuestionAnalysis]) -> list[SubjectResponse]

# p2c/interaction.py  (G2)
def analyze(session: Session, cfg: EngineConfig) -> tuple[GateResult, list[Metric], dict[str, Any]]
    """dict payload keys (used by tactics/indices/report):
       interruptions: [ {utterance_id, interrupted_utterance_id, start_ms, kind}, ... ]
       silences:      [ {after_utterance_id, duration_ms, start_ms}, ... ]
       latencies:     {subject_utterance_id: ms}
       turn_index:    {utterance_id: int}
       talk_share:    {role: float}
    """

# p2c/tactics.py  (G3)
def analyze(session, cfg, questions, responses, interaction) -> tuple[
    GateResult, list[InterviewerAct], list[CoercionObservation],
    list[ProcessEvent], EscalationTimeline]

# p2c/conversation.py  (G3 sequence layer)
def analyze(session, cfg, questions, responses, acts, coercion) -> tuple[
    list[InteractionSequence], list[InteractionCondition]]
    """Codes repair, formulation, challenge, answer-change, and memory-demand
    sequences. Conditions may come only from declared metadata, explicit self-report,
    or observable interaction events; no diagnosis or credibility inference."""

# p2c/claims.py  (G4)
def extract(session, cfg, responses) -> list[Claim]

# p2c/provenance.py  (G4)
def build(session, cfg, claims, questions, acts, responses) -> tuple[GateResult, list[FactNode]]

# p2c/collision.py  (G5)
def match(claims: list[Claim], exhibits: list[Exhibit], cfg: EngineConfig) -> tuple[GateResult, list[EvidenceLink]]

# p2c/indices.py
def compute(session, cfg, questions, responses, acts, interaction, claims, facts) -> list[Metric]

# p2c/methodaudit.py
def audit(session, cfg, questions, acts, responses, escalation, claims) -> dict[str, Any]
    """{"checklist": [{"id","question","answer","basis","quote","timestamp_ms"}], "summary": str}"""

# p2c/policy.py
def evaluate(session, cfg, process_events, coercion, escalation) -> list[PolicyMismatch]

# p2c/redflags.py
def route(result: AnalysisResult, cfg: EngineConfig) -> list[Finding]
    """Turns annotations + metrics into graded, prioritized Findings across tracks A/B/C."""

# p2c/pipeline.py
def analyze_session(session: Session, cfg: EngineConfig, *,
                    exhibits: list[Exhibit] | None = None,
                    asr_backend: str = "none") -> AnalysisResult
def ingest_case(*, out, transcript, audio=None, plaud_json=None, summary=None) -> Path
def verify_case(case: str | Path) -> dict[str, Path]
def preserve_case_artifact(case, source, *, layer: str, kind: str) -> Path

# p2c/serialization.py
def dump_analysis(result: AnalysisResult) -> str
def load_analysis(path: str | Path) -> AnalysisResult
    """Strict, versioned JSON only; unknown fields and invalid enum values are rejected."""

# p2c/report.py
def render_markdown(result: AnalysisResult) -> str
def render_json(result: AnalysisResult) -> str      # guardrail-validated before return
```

## Conventions

* Timestamps are integer milliseconds from session start. Format for display:
  `[HH:MM:SS.mmm]` via `p2c.util.fmt_ts`.
* `p2c/util.py` holds shared helpers: `fmt_ts`, `normalize_text`, `content_words`,
  `token_set_similarity`, `trigram_similarity`, `sentences`, `now_utc_iso`.
* Roles: an utterance is an interviewer turn when
  `session.role_of(cluster) in {INTERVIEWER, SECOND_INTERVIEWER}`; a subject turn when
  role is `SUBJECT`. Unknown roles are analyzed for integrity only and excluded from
  conduct metrics, with a warning in the G2 gate.
* `Session.conversation_setting` is manifest-declared and defaults to `unknown`; question
  form must never be used to infer it. `Session.documented_context` contains typed
  `DocumentedContextFactor` records with an explicit `ContextSource`.
* `InteractionSequence` retains all involved utterance ids, outcome, lexical additions,
  observable basis, and alternative explanations. `InteractionCondition` always states
  both what can and what cannot be concluded.
* Gate ids: `intake_integrity`, `verbatim_reconciliation`, `interaction_structure`,
  `tactic_coding`, `claims_provenance`, `evidence_collision`, `method_audit_report`.
* No module prints to stdout except `cli.py`.
