"""Argparse command-line interface for append-only P2C cases."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from p2c.config import load_config
from p2c.guardrails import validate_payload
from p2c.models import AnalysisResult
from p2c.pipeline import (
    analyze_session,
    ingest_case,
    load_case,
    preserve_case_artifact,
    record_case_audit,
    verify_case,
)
from p2c.report import render_json, render_markdown
from p2c.serialization import dump_analysis, load_analysis


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="p2c")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest")
    ingest.add_argument("--audio")
    ingest.add_argument("--transcript", required=True)
    ingest.add_argument("--plaud-json")
    ingest.add_argument("--summary")
    ingest.add_argument("--out", required=True)

    analyze = commands.add_parser("analyze")
    analyze.add_argument("--case", required=True)
    analyze.add_argument("--evidence")
    analyze.add_argument("--policy")
    analyze.add_argument("--reference")
    analyze.add_argument("--asr", default="none", choices=["none", "whisper"])

    report = commands.add_parser("report")
    report.add_argument("--case", required=True)
    report.add_argument("--analysis")
    report.add_argument("--format", choices=["md", "json"], default="md")
    report.add_argument("--out")

    verify = commands.add_parser("verify")
    verify.add_argument("--case", required=True)

    taxonomy = commands.add_parser("taxonomy")
    taxonomy.add_argument("--list", action="store_true")
    return parser


def _analysis_paths(case: str | Path) -> list[Path]:
    root = Path(case).expanduser().resolve() / "layers" / "20_auto"
    if (root / "annotations.json").is_file():
        raise ValueError(
            f"Pre-manifest case layout is unsupported: {root / 'annotations.json'}"
        )
    return sorted(root.glob("*/annotations.json"))


def _latest_analysis(case: str | Path) -> Path:
    paths = _analysis_paths(case)
    if not paths:
        raise FileNotFoundError("No JSON analysis run found; run `p2c analyze` first")
    return paths[-1]


def _write_analysis_run(case: str | Path, result: AnalysisResult) -> Path:
    payload = dump_analysis(result)
    encoded = payload.encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    run_directory = (
        Path(case).expanduser().resolve()
        / "layers"
        / "20_auto"
        / f"{timestamp}_{digest[:12]}"
    )
    run_directory.mkdir(parents=True, exist_ok=False)
    analysis_path = run_directory / "annotations.json"
    analysis_path.write_bytes(encoded)
    run_manifest = {
        "version": 1,
        "created_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "analysis_path": "annotations.json",
        "sha256": digest,
        "byte_size": len(encoded),
    }
    with (run_directory / "manifest.json").open("x", encoding="utf-8") as handle:
        json.dump(run_manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    record_case_audit(
        case,
        "analysis",
        f"created {analysis_path.relative_to(Path(case).expanduser().resolve()).as_posix()} sha256={digest}",
    )
    return analysis_path


def _verify_analysis_run(path: Path) -> None:
    manifest_path = path.parent / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Analysis run manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("version") != 1:
        raise ValueError(f"Invalid analysis run manifest: {manifest_path}")
    encoded = path.read_bytes()
    if len(encoded) != manifest.get("byte_size"):
        raise ValueError(f"Analysis byte-size mismatch: {path}")
    if hashlib.sha256(encoded).hexdigest() != manifest.get("sha256"):
        raise ValueError(f"Analysis hash mismatch: {path}")
    validate_payload(load_analysis(path))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "ingest":
        root = ingest_case(
            out=args.out,
            transcript=args.transcript,
            audio=args.audio,
            plaud_json=args.plaud_json,
            summary=args.summary,
        )
        print(root)
        return 0
    if args.command == "analyze":
        verify_case(args.case)
        reference = (
            preserve_case_artifact(
                args.case,
                args.reference,
                layer="10_reference",
                kind="reference_transcript",
            )
            if args.reference
            else None
        )
        evidence = (
            preserve_case_artifact(
                args.case,
                args.evidence,
                layer="10_reference",
                kind="evidence_registry",
            )
            if args.evidence
            else None
        )
        cfg = load_config(policy_pack=args.policy)
        session, exhibits, _ = load_case(
            args.case, reference=reference, evidence=evidence
        )
        result = analyze_session(session, cfg, exhibits=exhibits, asr_backend=args.asr)
        print(_write_analysis_run(args.case, result))
        return 0
    if args.command == "report":
        verify_case(args.case)
        analysis_path = (
            Path(args.analysis).expanduser().resolve()
            if args.analysis
            else _latest_analysis(args.case)
        )
        _verify_analysis_run(analysis_path)
        result = load_analysis(analysis_path)
        body = render_markdown(result) if args.format == "md" else render_json(result)
        output = (
            Path(args.out).expanduser().resolve()
            if args.out
            else Path(args.case).expanduser().resolve()
            / "reports"
            / f"report_{datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')}.{args.format}"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            handle.write(body)
        record_case_audit(args.case, "report", f"created {output}")
        print(output)
        return 0
    if args.command == "verify":
        sources = verify_case(args.case)
        analyses = _analysis_paths(args.case)
        for path in analyses:
            _verify_analysis_run(path)
        print(
            f"Verified {len(sources)} source artifact(s) and {len(analyses)} analysis run(s)."
        )
        return 0
    if args.command == "taxonomy":
        cfg = load_config()
        if args.list:
            for section in (
                "question_types",
                "interviewer_acts",
                "subject_responses",
                "coercion_observations",
                "process_events",
                "interaction_conditions",
            ):
                print(section + ": " + ", ".join(cfg.taxonomy.get(section, {}).keys()))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
