"""Gate orchestration and append-only case helpers (Basis: forensic-record-integrity)."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import hashlib, json, shutil
from typing import Mapping
from p2c import align, interaction, tactics
from p2c import __version__
from p2c.asr import get_backend
from p2c.claims import extract
from p2c.collision import match
from p2c.config import EngineConfig
from p2c.guardrails import validate_payload
from p2c.indices import compute
from p2c.ingest import load_evidence, load_summary, load_transcript
from p2c.integrity import run as integrity_run
from p2c.methodaudit import audit
from p2c.models import AnalysisResult, AuditEntry, SpeakerRole, Session
from p2c.policy import evaluate
from p2c.provenance import build
from p2c.questions import classify as classify_questions
from p2c.redflags import route
from p2c.responses import classify as classify_responses
from p2c.util import now_utc_iso

def analyze_session(session: Session, cfg: EngineConfig, *, exhibits=None, asr_backend: str = "none") -> AnalysisResult:
    """Execute G0–G6 deterministically; G1 blocks quoted spans but never aborts review."""
    session.engine_version = __version__
    result = AnalysisResult(session=session, exhibits=list(exhibits or []), config_snapshot=cfg.snapshot())
    def logged(action, detail): result.audit_log.append(AuditEntry(now_utc_iso(), "engine", action, detail=detail, engine_version=session.engine_version))
    g0 = integrity_run(session, cfg); result.gates.append(g0); logged("G0", g0.status.value)
    if asr_backend != "none" and session.audio.path:
        independent = get_backend(asr_backend).transcribe(session.audio.path)
        for current, candidate in zip(session.utterances, independent): current.independent_asr_text = candidate.independent_asr_text or candidate.plaud_text
    g1, discrepancies, g1metrics = align.reconcile(session, cfg); result.gates.append(g1); result.discrepancies = discrepancies; result.metrics.extend(g1metrics); logged("G1", g1.status.value)
    blocked_ids = {d.utterance_id for d in discrepancies if d.is_critical and d.review_status == "unreviewed"}
    for u in session.utterances:
        if u.utterance_id in blocked_ids: u.meta["not_assessable"] = "G1 unresolved critical discrepancy; audio verification required"
    g2, g2metrics, interaction_payload = interaction.analyze(session, cfg); result.gates.append(g2); result.metrics.extend(g2metrics); logged("G2", g2.status.value)
    result.questions = classify_questions(session, cfg)
    result.subject_responses = classify_responses(session, cfg, result.questions)
    g3, acts, coercion, process, escalation = tactics.analyze(session, cfg, result.questions, result.subject_responses, interaction_payload)
    result.gates.append(g3); result.interviewer_acts = acts; result.coercion_observations = coercion; result.process_events = process; result.escalation = escalation; logged("G3", g3.status.value)
    result.claims = extract(session, cfg, result.subject_responses)
    g4, result.facts = build(session, cfg, result.claims, result.questions, result.interviewer_acts, result.subject_responses); result.gates.append(g4); logged("G4", g4.status.value)
    g5, result.evidence_links = match(result.claims, result.exhibits, cfg); result.gates.append(g5); logged("G5", g5.status.value)
    # Private in-memory handoffs keep the public model contract append-only.
    session._p2c_evidence_links = result.evidence_links; session._p2c_acts = result.interviewer_acts
    result.metrics.extend(compute(session, cfg, result.questions, result.subject_responses, result.interviewer_acts, interaction_payload, result.claims, result.facts))
    result.policy_mismatches = evaluate(session, cfg, result.process_events, result.coercion_observations, result.escalation)
    result.method_audit = audit(session, cfg, result.questions, result.interviewer_acts, result.subject_responses, result.escalation, result.claims)
    result.findings = route(result, cfg)
    from p2c.models import GateResult
    g6 = GateResult(gate_id="method_audit_report"); result.gates.append(g6); logged("G6", g6.status.value)
    validate_payload(result)
    return result

def _copy_once(source: Path, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists(): shutil.copy2(source, target)
    return target

def ingest_case(*, out: str | Path, transcript: str | Path, audio: str | Path | None = None, plaud_json: str | Path | None = None, summary: str | Path | None = None) -> Path:
    """Create an append-only case directory, copying supplied originals without changes."""
    root = Path(out); (root / "layers" / "00_plaud").mkdir(parents=True, exist_ok=True); (root / "layers" / "10_reference").mkdir(parents=True, exist_ok=True); (root / "layers" / "20_auto").mkdir(parents=True, exist_ok=True); (root / "layers" / "30_human").mkdir(parents=True, exist_ok=True); (root / "reports").mkdir(parents=True, exist_ok=True)
    paths = {"transcript": str(_copy_once(Path(transcript), root / "layers" / "00_plaud" / Path(transcript).name))}
    for name, value in (("audio", audio), ("plaud_json", plaud_json), ("summary", summary)):
        if value: paths[name] = str(_copy_once(Path(value), root / "layers" / "00_plaud" / Path(value).name))
    manifest = root / "manifest.json"
    if not manifest.exists(): manifest.write_text(json.dumps({"version": 1, "sources": paths}, indent=2), encoding="utf-8")
    with (root / "audit.log").open("a", encoding="utf-8") as log: log.write(f"{now_utc_iso()} ingest originals copied\n")
    return root

def load_case(case: str | Path, *, reference: str | Path | None = None, evidence: str | Path | None = None, role_map: Mapping[str, SpeakerRole] | None = None) -> tuple[Session, list, Path | None]:
    """Load a case directory without modifying the preserved Plaud layer."""
    root = Path(case)
    manifest_path = root / "manifest.json"
    # The shipped demonstration directory intentionally predates the case wrapper.
    # Treat it as a read-only source directory; normal CLI-created cases use manifest.
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")); sources = manifest["sources"]
    else:
        transcript = next(iter(sorted(root.glob("plaud_transcript.*"))), None)
        if transcript is None:
            raise FileNotFoundError(f"No manifest or plaud_transcript.* found in {root}")
        sources = {"transcript": str(transcript)}
        summary = root / "plaud_summary.md"
        if summary.exists():
            sources["summary"] = str(summary)
        if evidence is None and (root / "evidence.yaml").exists():
            evidence = root / "evidence.yaml"
    utterances, speakers, provenance = load_transcript(sources["transcript"])
    ref_path = Path(reference) if reference else None
    if ref_path:
        ref, _, _ = load_transcript(ref_path)
        for left, right in zip(utterances, ref): left.reference_text = right.plaud_text
    mapping = dict(role_map or {})
    for speaker in speakers:
        if speaker.speaker_cluster in mapping: speaker.role = mapping[speaker.speaker_cluster]
        elif speaker.speaker_cluster.casefold() in {"interviewer", "speaker 1"}: speaker.role = SpeakerRole.INTERVIEWER
        elif speaker.speaker_cluster.casefold() in {"dana", "subject", "speaker 2"}: speaker.role = SpeakerRole.SUBJECT
    session = Session(utterances=utterances, speakers=speakers)
    session.plaud.transcript_path = sources["transcript"]; session.plaud.transcript_format = provenance.get("format"); session.plaud.speaker_labels_present = bool(provenance.get("speaker_labels_present")); session.plaud.timestamps_present = bool(provenance.get("timestamps_present"))
    session.plaud.transcript_sha256 = hashlib.sha256(Path(sources["transcript"]).read_bytes()).hexdigest()
    if sources.get("summary"): session.summary = load_summary(sources["summary"])
    if sources.get("audio"):
        from p2c.audio import probe
        session.audio = probe(sources["audio"])
    exhibits = []; evidence_path = Path(evidence) if evidence else None
    if evidence_path: exhibits, _ = load_evidence(evidence_path)
    return session, exhibits, evidence_path
