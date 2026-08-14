"""Gate orchestration and append-only case helpers (Basis: forensic-record-integrity)."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from p2c import __version__, align, conversation, interaction, tactics
from p2c.asr import get_backend
from p2c.claims import extract
from p2c.collision import match
from p2c.config import EngineConfig
from p2c.guardrails import assert_identity_reportable, validate_payload
from p2c.indices import compute
from p2c.ingest import load_evidence, load_summary, load_transcript
from p2c.integrity import run as integrity_run
from p2c.methodaudit import audit
from p2c.models import (
    AnalysisResult,
    AuditEntry,
    ContextSource,
    ConversationSetting,
    DocumentedContextFactor,
    GateCheck,
    GateResult,
    IdentityBasis,
    Session,
    Speaker,
    SpeakerRole,
)
from p2c.policy import evaluate
from p2c.provenance import build
from p2c.questions import classify as classify_questions
from p2c.redflags import route
from p2c.responses import classify as classify_responses
from p2c.util import now_utc_iso

CASE_MANIFEST_VERSION = 2


class ManifestIntegrityError(RuntimeError):
    """Raised when a case manifest or preserved artifact fails integrity checks."""


def _attach_comparison_layer(
    utterances: list[Any],
    comparison: list[Any],
    *,
    attribute: str,
    layer_name: str,
) -> None:
    """Attach only unambiguous one-to-one timestamp-aligned comparison segments.

    Ordinal ``zip`` silently shifts every later comparison after a split, merge, or
    omitted segment.  That failure mode is unacceptable for critical-token review, so
    ambiguous segmentation is rejected instead of guessed.
    """
    if not comparison:
        raise ManifestIntegrityError(f"{layer_name} contains no usable transcript segments")

    def overlaps(left: Any, right: Any) -> bool:
        if left.start_ms == left.end_ms == right.start_ms == right.end_ms:
            return True
        return min(left.end_ms, right.end_ms) > max(left.start_ms, right.start_ms)

    candidates_by_source = {
        source.utterance_id: [candidate for candidate in comparison if overlaps(source, candidate)]
        for source in utterances
    }
    candidates_by_comparison = {
        candidate.utterance_id: [source for source in utterances if overlaps(source, candidate)]
        for candidate in comparison
    }
    if (
        len(utterances) != len(comparison)
        or any(len(candidates) != 1 for candidates in candidates_by_source.values())
        or any(len(candidates) != 1 for candidates in candidates_by_comparison.values())
    ):
        raise ManifestIntegrityError(
            f"{layer_name} segmentation does not align one-to-one by timestamp with the "
            "preserved transcript; resegment or human-align it before critical-token comparison"
        )

    for source in utterances:
        candidate = candidates_by_source[source.utterance_id][0]
        value = (
            candidate.independent_asr_text or candidate.plaud_text
            if attribute == "independent_asr_text"
            else candidate.plaud_text
        )
        if not value:
            raise ManifestIntegrityError(
                f"{layer_name} segment {candidate.utterance_id!r} contains no comparison text"
            )
        setattr(source, attribute, value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _case_root(case: str | Path) -> Path:
    return Path(case).expanduser().resolve()


def _inside_case(root: Path, candidate: Path) -> Path:
    resolved = candidate.expanduser().resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ManifestIntegrityError(
            f"Case artifact resolves outside the case directory: {resolved}"
        ) from exc
    return resolved


def _artifact_record(root: Path, path: Path) -> dict[str, Any]:
    source = _inside_case(root, path)
    return {
        "path": source.relative_to(root).as_posix(),
        "sha256": _sha256(source),
        "byte_size": source.stat().st_size,
    }


def _read_manifest(root: Path) -> dict[str, Any]:
    manifest_path = root / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestIntegrityError(
            f"Unable to read case manifest {manifest_path}: {exc}"
        ) from exc
    if not isinstance(manifest, dict):
        raise ManifestIntegrityError("Case manifest must contain a JSON object")
    if manifest.get("version") != CASE_MANIFEST_VERSION:
        raise ManifestIntegrityError(
            f"Unsupported or unhashed case manifest version {manifest.get('version')!r}; "
            f"re-ingest with manifest version {CASE_MANIFEST_VERSION}"
        )
    if not isinstance(manifest.get("sources"), dict) or not manifest["sources"]:
        raise ManifestIntegrityError(
            "Case manifest must declare at least one source artifact"
        )
    return manifest


def _verified_sources(root: Path, manifest: dict[str, Any]) -> dict[str, Path]:
    verified: dict[str, Path] = {}
    for name, raw_record in manifest["sources"].items():
        if not isinstance(raw_record, dict):
            raise ManifestIntegrityError(f"Source record {name!r} must be an object")
        if set(raw_record) != {"path", "sha256", "byte_size"}:
            raise ManifestIntegrityError(
                f"Source record {name!r} has unknown or missing fields"
            )
        relative = raw_record.get("path")
        expected_hash = raw_record.get("sha256")
        expected_size = raw_record.get("byte_size")
        if (
            not isinstance(relative, str)
            or not isinstance(expected_hash, str)
            or not isinstance(expected_size, int)
        ):
            raise ManifestIntegrityError(
                f"Source record {name!r} has invalid field types"
            )
        source = _inside_case(root, root / relative)
        if not source.is_file():
            raise ManifestIntegrityError(f"Preserved source is missing: {source}")
        actual_size = source.stat().st_size
        actual_hash = _sha256(source)
        if actual_size != expected_size or actual_hash != expected_hash:
            raise ManifestIntegrityError(
                f"Preserved source failed integrity verification: {name!r} ({source})"
            )
        verified[str(name)] = source
    if "transcript" not in verified:
        raise ManifestIntegrityError(
            "Case manifest does not contain a transcript source"
        )
    return verified


def _verify_artifact_indexes(root: Path) -> None:
    """Verify every content-addressed artifact declared by a layer index."""
    layers = _inside_case(root, root / "layers")
    if not layers.exists():
        return
    if not layers.is_dir():
        raise ManifestIntegrityError(f"Case layers path is not a directory: {layers}")

    expected_fields = {
        "kind",
        "path",
        "sha256",
        "byte_size",
        "recorded_at_utc",
    }
    indexed_paths: set[Path] = set()
    for candidate in sorted(layers.rglob("artifacts.jsonl")):
        index = _inside_case(root, candidate)
        if not index.is_file():
            raise ManifestIntegrityError(f"Artifact index is not a file: {index}")
        try:
            lines = index.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise ManifestIntegrityError(
                f"Unable to read artifact index {index}: {exc}"
            ) from exc
        for line_number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ManifestIntegrityError(
                    f"Invalid JSON in artifact index {index} line {line_number}"
                ) from exc
            if not isinstance(record, dict) or set(record) != expected_fields:
                raise ManifestIntegrityError(
                    f"Invalid artifact record in {index} line {line_number}"
                )
            relative = record.get("path")
            expected_hash = record.get("sha256")
            expected_size = record.get("byte_size")
            if (
                not isinstance(record.get("kind"), str)
                or not record["kind"].strip()
                or not isinstance(relative, str)
                or not relative.strip()
                or not isinstance(expected_hash, str)
                or len(expected_hash) != 64
                or any(character not in "0123456789abcdefABCDEF" for character in expected_hash)
                or isinstance(expected_size, bool)
                or not isinstance(expected_size, int)
                or expected_size < 0
                or not isinstance(record.get("recorded_at_utc"), str)
                or not record["recorded_at_utc"].strip()
            ):
                raise ManifestIntegrityError(
                    f"Artifact record has invalid fields in {index} line {line_number}"
                )
            artifact = _inside_case(root, root / relative)
            if artifact.parent != index.parent:
                raise ManifestIntegrityError(
                    f"Artifact index entry resolves outside its layer: {artifact}"
                )
            if artifact in indexed_paths:
                raise ManifestIntegrityError(
                    f"Artifact is indexed more than once: {artifact}"
                )
            indexed_paths.add(artifact)
            if not artifact.is_file():
                raise ManifestIntegrityError(f"Preserved artifact is missing: {artifact}")
            if (
                artifact.stat().st_size != expected_size
                or _sha256(artifact) != expected_hash.casefold()
            ):
                raise ManifestIntegrityError(
                    f"Preserved artifact failed integrity verification: {artifact}"
                )


def verify_case(case: str | Path) -> dict[str, Path]:
    """Recompute hashes for manifest sources and every indexed layer artifact."""
    root = _case_root(case)
    verified = _verified_sources(root, _read_manifest(root))
    _verify_artifact_indexes(root)
    return verified


def _append_audit(root: Path, action: str, detail: str) -> None:
    record = {
        "timestamp_utc": now_utc_iso(),
        "actor": "engine",
        "action": action,
        "detail": detail,
        "engine_version": __version__,
    }
    with (root / "audit.log").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def record_case_audit(case: str | Path, action: str, detail: str) -> None:
    """Append a structured event to a case audit log."""
    _append_audit(_case_root(case), action, detail)


def _copy_once(source: Path, target: Path) -> Path:
    source = source.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Source artifact not found: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if not target.is_file() or _sha256(target) != _sha256(source):
            raise ManifestIntegrityError(
                f"Refusing to overwrite preserved artifact: {target}"
            )
        return target
    shutil.copy2(source, target)
    return target


def preserve_case_artifact(
    case: str | Path,
    source: str | Path,
    *,
    layer: str,
    kind: str,
) -> Path:
    """Copy a reference/evidence input into an immutable, content-addressed case layer."""
    root = _case_root(case)
    original = Path(source).expanduser().resolve()
    if not original.is_file():
        raise FileNotFoundError(f"Case input not found: {original}")
    digest = _sha256(original)
    layers = _inside_case(root, root / "layers")
    target = _inside_case(
        layers,
        layers / layer / f"{original.stem}_{digest[:12]}{original.suffix}",
    )
    _verify_artifact_indexes(root)
    _copy_once(original, target)
    record = {
        "kind": kind,
        **_artifact_record(root, target),
        "recorded_at_utc": now_utc_iso(),
    }
    index = target.parent / "artifacts.jsonl"
    existing_paths: set[str] = set()
    if index.exists():
        for line in index.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                existing_paths.add(item["path"])
    if record["path"] not in existing_paths:
        with index.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        _append_audit(
            root, "preserve_artifact", f"{kind}: {record['path']} sha256={digest}"
        )
    return target


def analyze_session(
    session: Session,
    cfg: EngineConfig,
    *,
    exhibits: Any = None,
    asr_backend: str = "none",
) -> AnalysisResult:
    """Execute G0-G6 deterministically; G1 blocks quoted spans but never aborts review."""
    session.engine_version = __version__
    result = AnalysisResult(
        session=session, exhibits=list(exhibits or []), config_snapshot=cfg.snapshot()
    )

    def logged(action: str, detail: str) -> None:
        result.audit_log.append(
            AuditEntry(
                now_utc_iso(),
                "engine",
                action,
                detail=detail,
                engine_version=session.engine_version,
            )
        )

    g0 = integrity_run(session, cfg)
    result.gates.append(g0)
    logged("G0", g0.status.value)
    if asr_backend != "none" and session.audio.path:
        independent = get_backend(asr_backend).transcribe(session.audio.path)
        _attach_comparison_layer(
            session.utterances,
            independent,
            attribute="independent_asr_text",
            layer_name="Independent ASR transcript",
        )
    g1, discrepancies, g1metrics = align.reconcile(session, cfg)
    result.gates.append(g1)
    result.discrepancies = discrepancies
    result.metrics.extend(g1metrics)
    logged("G1", g1.status.value)
    blocked_ids = {
        discrepancy.utterance_id
        for discrepancy in discrepancies
        if discrepancy.is_critical and discrepancy.review_status == "unreviewed"
    }
    for utterance in session.utterances:
        if utterance.utterance_id in blocked_ids:
            utterance.meta["not_assessable"] = (
                "G1 unresolved critical discrepancy; audio verification required"
            )
    if blocked_ids:
        session.notes.append(
            f"Suppressed substantive Track B/Track C analysis because {len(blocked_ids)} "
            "utterance span(s) have unresolved critical G1 discrepancies. Removing only "
            "those spans would create false adjacency across unknown content."
        )
        detail = (
            "Not assessable while unresolved critical transcript spans remain; audio "
            "verification is required before sequence, timing, absence, policy, or "
            "evidence conclusions are derived."
        )
        for gate_id in (
            "interaction_structure",
            "tactic_coding",
            "claims_provenance",
            "evidence_collision",
        ):
            gate = GateResult(gate_id=gate_id)
            gate.add(GateCheck("g1_hard_barrier", False, detail, True))
            result.gates.append(gate)
            logged(gate_id, gate.status.value)
        result.method_audit = {
            "checklist": [],
            "summary": detail,
        }
        result.findings = route(result, cfg)
        g6 = GateResult(gate_id="method_audit_report")
        g6.add(GateCheck("substantive_output_integrity", False, detail, True))
        result.gates.append(g6)
        logged("G6", g6.status.value)
        validate_payload(result)
        return result
    analysis_session = session
    g2, g2metrics, interaction_payload = interaction.analyze(session, cfg)
    result.gates.append(g2)
    result.metrics.extend(g2metrics)
    logged("G2", g2.status.value)
    result.questions = classify_questions(analysis_session, cfg)
    result.subject_responses = classify_responses(
        analysis_session, cfg, result.questions
    )
    g3, acts, coercion, process, escalation = tactics.analyze(
        analysis_session,
        cfg,
        result.questions,
        result.subject_responses,
        interaction_payload,
    )
    result.gates.append(g3)
    result.interviewer_acts = acts
    result.coercion_observations = coercion
    result.process_events = process
    result.escalation = escalation
    result.interaction_sequences, result.interaction_conditions = conversation.analyze(
        analysis_session,
        cfg,
        result.questions,
        result.subject_responses,
        result.interviewer_acts,
        result.coercion_observations,
    )
    logged("G3", g3.status.value)
    result.claims = extract(analysis_session, cfg, result.subject_responses)
    g4, result.facts = build(
        analysis_session,
        cfg,
        result.claims,
        result.questions,
        result.interviewer_acts,
        result.subject_responses,
    )
    result.gates.append(g4)
    logged("G4", g4.status.value)
    g5, result.evidence_links = match(result.claims, result.exhibits, cfg)
    result.gates.append(g5)
    logged("G5", g5.status.value)
    handoff_session: Any = session
    handoff_session._p2c_evidence_links = result.evidence_links
    handoff_session._p2c_acts = result.interviewer_acts
    result.metrics.extend(
        compute(
            session,
            cfg,
            result.questions,
            result.subject_responses,
            result.interviewer_acts,
            interaction_payload,
            result.claims,
            result.facts,
        )
    )
    result.policy_mismatches = evaluate(
        session,
        cfg,
        result.process_events,
        result.coercion_observations,
        result.escalation,
    )
    result.method_audit = audit(
        session,
        cfg,
        result.questions,
        result.interviewer_acts,
        result.subject_responses,
        result.escalation,
        result.claims,
    )
    result.findings = route(result, cfg)
    g6 = GateResult(gate_id="method_audit_report")
    g6.add(
        GateCheck(
            "substantive_output_integrity",
            not blocked_ids,
            (
                "No unresolved G1-blocked spans feed substantive output."
                if not blocked_ids
                else f"{len(blocked_ids)} unresolved G1-blocked span(s) were excluded; "
                "audio verification is required before complete substantive reporting."
            ),
            True,
        )
    )
    result.gates.append(g6)
    logged("G6", g6.status.value)
    validate_payload(result)
    return result


def ingest_case(
    *,
    out: str | Path,
    transcript: str | Path,
    audio: str | Path | None = None,
    plaud_json: str | Path | None = None,
    summary: str | Path | None = None,
) -> Path:
    """Create a hashed case directory without overwriting a preserved artifact."""
    root = _case_root(out)
    supplied = {
        name: Path(value).expanduser().resolve()
        for name, value in (
            ("transcript", transcript),
            ("audio", audio),
            ("plaud_json", plaud_json),
            ("summary", summary),
        )
        if value is not None
    }
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        verified = verify_case(root)
        if set(verified) != set(supplied):
            raise ManifestIntegrityError(
                "Existing case source set differs from the requested ingest; create a new case directory"
            )
        for name, source in supplied.items():
            if not source.is_file() or _sha256(source) != _sha256(verified[name]):
                raise ManifestIntegrityError(
                    f"Requested source {name!r} differs from the preserved case artifact"
                )
        _append_audit(
            root,
            "verify_ingest",
            f"Verified {len(verified)} preserved source artifact(s)",
        )
        return root

    for relative in (
        "layers/00_plaud",
        "layers/10_reference",
        "layers/20_auto",
        "layers/30_human",
        "reports",
    ):
        (root / relative).mkdir(parents=True, exist_ok=True)
    preserved: dict[str, Path] = {}
    for name, source in supplied.items():
        preserved[name] = _copy_once(source, root / "layers" / "00_plaud" / source.name)
    manifest = {
        "version": CASE_MANIFEST_VERSION,
        "created_at_utc": now_utc_iso(),
        "sources": {
            name: _artifact_record(root, path) for name, path in preserved.items()
        },
        "speakers": [],
        "conversation": {"setting": "unknown", "documented_context": []},
    }
    with manifest_path.open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    _append_audit(
        root, "ingest", f"Preserved and hashed {len(preserved)} source artifact(s)"
    )
    return root


def _speaker_records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    raw = manifest.get("speakers", [])
    if isinstance(raw, dict):
        records: list[dict[str, Any]] = []
        for cluster, value in raw.items():
            if not isinstance(value, dict):
                raise ManifestIntegrityError(
                    f"Speaker record {cluster!r} must be an object"
                )
            records.append({"speaker_cluster": str(cluster), **value})
        return records
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        raise ManifestIntegrityError(
            "Manifest speakers must be an array or object mapping"
        )
    return list(raw)


def _apply_speaker_metadata(speakers: list[Speaker], manifest: dict[str, Any]) -> None:
    by_cluster = {speaker.speaker_cluster: speaker for speaker in speakers}
    for record in _speaker_records(manifest):
        cluster = record.get("speaker_cluster")
        if not isinstance(cluster, str) or cluster not in by_cluster:
            raise ManifestIntegrityError(
                f"Manifest speaker does not match a transcript cluster: {cluster!r}"
            )
        speaker = by_cluster[cluster]
        try:
            if "role" in record:
                speaker.role = SpeakerRole(str(record["role"]))
            if "identity_basis" in record:
                speaker.identity_basis = IdentityBasis(str(record["identity_basis"]))
        except ValueError as exc:
            raise ManifestIntegrityError(
                f"Invalid speaker enum value for {cluster!r}: {exc}"
            ) from exc
        if "display_label" in record:
            speaker.display_label = (
                str(record["display_label"])
                if record["display_label"] is not None
                else None
            )
        if "speaker_identity" in record:
            speaker.speaker_identity = (
                str(record["speaker_identity"])
                if record["speaker_identity"] is not None
                else None
            )
        if "is_interpreter" in record:
            if not isinstance(record["is_interpreter"], bool):
                raise ManifestIntegrityError(
                    f"is_interpreter must be boolean for {cluster!r}"
                )
            speaker.is_interpreter = record["is_interpreter"]
        if "languages" in record:
            if not isinstance(record["languages"], list):
                raise ManifestIntegrityError(
                    f"languages must be an array for {cluster!r}"
                )
            speaker.languages = [str(value) for value in record["languages"]]
        assert_identity_reportable(speaker)


def _apply_conversation_metadata(session: Session, manifest: dict[str, Any]) -> None:
    """Apply declared setting and documented factors without inferring either."""
    raw = manifest.get("conversation", {})
    if raw is None:
        return
    allowed_conversation_fields = {
        "setting",
        "jurisdiction",
        "interview_type",
        "custody_context",
        "documented_context",
    }
    if not isinstance(raw, dict) or not set(raw).issubset(
        allowed_conversation_fields
    ):
        raise ManifestIntegrityError(
            "Manifest conversation contains unknown fields"
        )
    try:
        session.conversation_setting = ConversationSetting(
            str(raw.get("setting", "unknown"))
        )
    except ValueError as exc:
        raise ManifestIntegrityError(f"Invalid conversation setting: {exc}") from exc
    for field_name in ("jurisdiction", "interview_type", "custody_context"):
        value = raw.get(field_name)
        if value is not None and not isinstance(value, str):
            raise ManifestIntegrityError(
                f"Manifest conversation {field_name} must be a string or null"
            )
        setattr(session, field_name, value.strip() or None if value is not None else None)
    factors = raw.get("documented_context", [])
    if not isinstance(factors, list) or not all(
        isinstance(item, dict) for item in factors
    ):
        raise ManifestIntegrityError(
            "conversation.documented_context must be an array of objects"
        )
    allowed = {
        "factor_id",
        "kind",
        "source",
        "description",
        "utterance_id",
        "start_ms",
        "verbatim_quote",
        "notes",
    }
    utterance_by_id = {
        utterance.utterance_id: utterance for utterance in session.utterances
    }
    for record in factors:
        if not set(record).issubset(allowed):
            raise ManifestIntegrityError("Documented context factor has unknown fields")
        if not isinstance(record.get("kind"), str) or not isinstance(
            record.get("description"), str
        ):
            raise ManifestIntegrityError(
                "Documented context factors require string kind and description"
            )
        try:
            source = ContextSource(str(record.get("source", "documented_metadata")))
        except ValueError as exc:
            raise ManifestIntegrityError(f"Invalid context source: {exc}") from exc
        if source is ContextSource.OBSERVED_ON_RECORD:
            raise ManifestIntegrityError(
                "observed_on_record is engine-generated and cannot be declared in metadata"
            )
        utterance_id = record.get("utterance_id")
        if utterance_id is not None and utterance_id not in utterance_by_id:
            raise ManifestIntegrityError(
                f"Documented context references unknown utterance: {utterance_id!r}"
            )
        if source is ContextSource.SELF_REPORTED_ON_RECORD and utterance_id is None:
            raise ManifestIntegrityError(
                "self_reported_on_record context requires an utterance_id"
            )
        start_ms = record.get("start_ms")
        if start_ms is not None and (
            isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0
        ):
            raise ManifestIntegrityError(
                "Documented context start_ms must be a non-negative integer"
            )
        verbatim_quote = record.get("verbatim_quote", "")
        if "verbatim_quote" in record and not isinstance(verbatim_quote, str):
            raise ManifestIntegrityError(
                "Documented context verbatim_quote must be a string"
            )
        if source is ContextSource.SELF_REPORTED_ON_RECORD:
            linked_utterance = utterance_by_id[str(utterance_id)]
            if start_ms is not None and start_ms != linked_utterance.start_ms:
                raise ManifestIntegrityError(
                    "self_reported_on_record start_ms must match its linked utterance"
                )
            start_ms = linked_utterance.start_ms
            if verbatim_quote:
                if verbatim_quote not in linked_utterance.text:
                    raise ManifestIntegrityError(
                        "self_reported_on_record verbatim_quote must be contained in "
                        "its linked utterance"
                    )
            else:
                verbatim_quote = linked_utterance.text
            if not conversation.is_direct_self_report(
                linked_utterance.text, verbatim_quote
            ) or not conversation.is_direct_self_report(
                linked_utterance.text, linked_utterance.text
            ):
                raise ManifestIntegrityError(
                    "self_reported_on_record context cannot be grounded solely in "
                    "quoted or attributed third-party speech"
                )
        notes = record.get("notes", [])
        if not isinstance(notes, list):
            raise ManifestIntegrityError("Documented context notes must be an array")
        kwargs: dict[str, Any] = {
            "kind": record["kind"],
            "source": source,
            "description": record["description"],
            "utterance_id": str(utterance_id) if utterance_id is not None else None,
            "start_ms": start_ms,
            "verbatim_quote": str(verbatim_quote),
            "notes": [str(note) for note in notes],
        }
        if "factor_id" in record:
            kwargs["factor_id"] = str(record["factor_id"])
        session.documented_context.append(DocumentedContextFactor(**kwargs))


def load_case(
    case: str | Path,
    *,
    reference: str | Path | None = None,
    evidence: str | Path | None = None,
    role_map: Mapping[str, SpeakerRole] | None = None,
) -> tuple[Session, list[Any], Path | None]:
    """Load a case after verifying its source manifest and applying speaker metadata."""
    root = _case_root(case)
    manifest_path = root / "manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = _read_manifest(root)
        verified = _verified_sources(root, manifest)
        _verify_artifact_indexes(root)
        sources = {
            name: str(path) for name, path in verified.items()
        }
    else:
        transcript = next(iter(sorted(root.glob("plaud_transcript.*"))), None)
        if transcript is None:
            raise FileNotFoundError(
                f"No manifest or plaud_transcript.* found in {root}"
            )
        sources = {"transcript": str(transcript)}
        local_summary = root / "plaud_summary.md"
        if local_summary.exists():
            sources["summary"] = str(local_summary)
        if evidence is None and (root / "evidence.yaml").exists():
            evidence = root / "evidence.yaml"

    utterances, speakers, provenance = load_transcript(sources["transcript"])
    if manifest:
        _apply_speaker_metadata(speakers, manifest)
    reference_path = Path(reference).expanduser().resolve() if reference else None
    if reference_path:
        reference_utterances, _, _ = load_transcript(reference_path)
        _attach_comparison_layer(
            utterances,
            reference_utterances,
            attribute="reference_text",
            layer_name="Reference transcript",
        )
    mapping = dict(role_map or {})
    semantic_defaults = {
        "interviewer": SpeakerRole.INTERVIEWER,
        "subject": SpeakerRole.SUBJECT,
        "second interviewer": SpeakerRole.SECOND_INTERVIEWER,
    }
    for speaker in speakers:
        if speaker.speaker_cluster in mapping:
            speaker.role = mapping[speaker.speaker_cluster]
        elif speaker.role is SpeakerRole.UNKNOWN:
            speaker.role = semantic_defaults.get(
                speaker.speaker_cluster.casefold(), SpeakerRole.UNKNOWN
            )
        assert_identity_reportable(speaker)

    session = Session(case_ref=root.name, utterances=utterances, speakers=speakers)
    if manifest:
        _apply_conversation_metadata(session, manifest)
    session.plaud.transcript_path = sources["transcript"]
    session.plaud.transcript_format = provenance.get("format")
    session.plaud.speaker_labels_present = bool(
        provenance.get("speaker_labels_present")
    )
    session.plaud.timestamps_present = bool(provenance.get("timestamps_present"))
    session.plaud.transcript_sha256 = _sha256(Path(sources["transcript"]))
    if sources.get("summary"):
        session.summary = load_summary(sources["summary"])
        session.plaud.summary_path = sources["summary"]
        session.plaud.summary_sha256 = session.summary.sha256
    if sources.get("audio"):
        from p2c.audio import probe

        session.audio = probe(sources["audio"])
    exhibits: list[Any] = []
    evidence_path = Path(evidence).expanduser().resolve() if evidence else None
    if evidence_path:
        exhibits, _ = load_evidence(evidence_path)
    return session, exhibits, evidence_path
