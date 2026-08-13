"""Argparse command-line interface for append-only P2C cases."""
from __future__ import annotations
import argparse, pickle, shutil
from datetime import datetime, timezone
from pathlib import Path
from p2c.config import load_config
from p2c.guardrails import validate_payload
from p2c.pipeline import analyze_session, ingest_case, load_case
from p2c.report import render_json, render_markdown

def _parser():
    parser = argparse.ArgumentParser(prog="p2c"); commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("ingest"); p.add_argument("--audio"); p.add_argument("--transcript", required=True); p.add_argument("--plaud-json"); p.add_argument("--summary"); p.add_argument("--out", required=True)
    p = commands.add_parser("analyze"); p.add_argument("--case", required=True); p.add_argument("--evidence"); p.add_argument("--policy"); p.add_argument("--reference"); p.add_argument("--asr", default="none", choices=["none", "whisper"])
    p = commands.add_parser("report"); p.add_argument("--case", required=True); p.add_argument("--format", choices=["md", "json"], default="md"); p.add_argument("--out")
    p = commands.add_parser("verify"); p.add_argument("--case", required=True)
    p = commands.add_parser("taxonomy"); p.add_argument("--list", action="store_true")
    return parser

def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "ingest": ingest_case(out=args.out, transcript=args.transcript, audio=args.audio, plaud_json=args.plaud_json, summary=args.summary); return 0
    if args.command == "analyze":
        cfg = load_config(policy_pack=args.policy); session, exhibits, _ = load_case(args.case, reference=args.reference, evidence=args.evidence); result = analyze_session(session, cfg, exhibits=exhibits, asr_backend=args.asr)
        auto = Path(args.case) / "layers" / "20_auto"; auto.mkdir(parents=True, exist_ok=True); (auto / "annotations.json").write_text(render_json(result), encoding="utf-8")
        with (auto / "analysis.pkl").open("wb") as handle: pickle.dump(result, handle)
        return 0
    if args.command == "report":
        auto = Path(args.case) / "layers" / "20_auto" / "analysis.pkl"
        with auto.open("rb") as handle: result = pickle.load(handle)
        body = render_markdown(result) if args.format == "md" else render_json(result)
        output = Path(args.out) if args.out else Path(args.case) / "reports" / f"report_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.{args.format}"
        output.parent.mkdir(parents=True, exist_ok=True); output.write_text(body, encoding="utf-8"); print(output); return 0
    if args.command == "verify":
        with (Path(args.case) / "layers" / "20_auto" / "analysis.pkl").open("rb") as handle: validate_payload(pickle.load(handle))
        return 0
    if args.command == "taxonomy":
        cfg = load_config()
        if args.list:
            for section in ("question_types", "interviewer_acts", "subject_responses", "coercion_observations", "process_events"): print(section + ": " + ", ".join(cfg.taxonomy.get(section, {}).keys()))
        return 0
    return 2
if __name__ == "__main__": raise SystemExit(main())
