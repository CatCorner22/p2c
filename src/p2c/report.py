"""Markdown and JSON report rendering (Basis: process-transparency)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from p2c.guardrails import DISCLAIMER, validate_payload
from p2c.models import (
    ConversationSetting,
    EvidenceTier,
    InterviewerActLabel,
    Metric,
    RedFlagPriority,
)
from p2c.util import fmt_ts


def _quote(finding, *, limit: int | None = None) -> str:
    if not finding.verbatim_quote:
        return "not recorded"
    if finding.timestamp_ms is None and finding.verbatim_quote.startswith(
        (
            "Absence observation —",
            "Requires reviewer attestation —",
        )
    ):
        return finding.verbatim_quote
    text = finding.verbatim_quote
    if limit is not None and len(text) > limit:
        text = text[: max(0, limit - 1)].rstrip() + "…"
    marker = "[verified]" if finding.audio_verified else "[UNVERIFIED]"
    return f"{fmt_ts(finding.timestamp_ms)} {marker} {text}"


def _esc(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _display(value: object, *, precision: int = 3) -> str:
    if value is None or value == "":
        return "not available"
    if isinstance(value, float):
        return f"{value:.{precision}f}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _sources() -> list[str]:
    path = Path(__file__).resolve().parents[2] / "docs" / "RESEARCH_BASIS.md"
    if not path.exists():
        return []
    return list(
        dict.fromkeys(re.findall(r"https?://[^)\s]+", path.read_text(encoding="utf-8")))
    )


def _metric_map(result) -> dict[str, Metric]:
    return {metric.name: metric for metric in result.metrics}


def _is_transcript_only(result) -> bool:
    gate = result.gate("intake_integrity")
    return bool(
        gate and any(check.check_id == "transcript_only_mode" for check in gate.checks)
    )


def _substantive_analysis_blocked(result) -> bool:
    """Return whether G1 imposed the hard barrier on substantive analysis."""
    gate = result.gate("interaction_structure")
    return bool(
        gate
        and gate.blocked
        and any(
            check.check_id == "g1_hard_barrier" and not check.passed
            for check in gate.checks
        )
    )


def _render_blocked_track_b(lines: list[str], result) -> None:
    message = (
        "NOT_ASSESSABLE - unresolved critical transcript discrepancies require audio "
        "verification. This section was not computed, and no absence inference is permitted."
    )
    lines += [
        "## Track B - Interview Conduct & Process",
        "",
        (
            f"Declared conversation setting: `{result.session.conversation_setting.value}`. "
            "The engine does not infer the setting from question form."
        ),
        "",
        f"> **{message}**",
    ]
    for heading in (
        "### Escalation timeline",
        "### Question-type profile",
        "### Interviewer-act frequency",
        "### Subject-response coding",
        "### Multi-turn interaction sequences",
        "### Interaction conditions relevant to interpretation",
        "### Interaction metrics",
        "### Indices",
        "### Research-only measures (non-diagnostic)",
        "### Track B findings",
    ):
        lines += ["", heading, message]


def _render_blocked_track_c(lines: list[str]) -> None:
    message = (
        "NOT_ASSESSABLE - unresolved critical transcript discrepancies require audio "
        "verification. This section was not computed, and no absence inference is permitted."
    )
    lines += ["## Track C - Claims & Evidence", "", f"> **{message}**"]
    for heading in (
        "### Claim decomposition",
        "### Collision matrix",
        "#### Unexamined evidence callout",
        "### Fact provenance",
        "### Track C findings",
    ):
        lines += ["", heading, message]


def _render_track_b(lines: list[str], result) -> None:
    """Render conduct/process tables independently of the graded findings."""
    if _substantive_analysis_blocked(result):
        _render_blocked_track_b(lines, result)
        return
    metrics = _metric_map(result)
    lines += [
        "## Track B — Interview Conduct & Process",
        "",
        (
            f"Declared conversation setting: `{result.session.conversation_setting.value}`. "
            "The engine does not infer the setting from question form."
        ),
        "",
        "### Escalation timeline",
        "| Phase | Start | End | Basis |",
        "|---|---:|---:|---|",
    ]
    for span in result.escalation.phases:
        lines.append(
            f"| {span.phase.value} | {fmt_ts(span.start_ms)} | {fmt_ts(span.end_ms)} | {_esc(span.basis)} |"
        )
    if not result.escalation.phases:
        lines.append(
            "| not available | not available | not available | No coded interviewer acts. |"
        )
    lines += [
        "",
        "| First accusatorial | First open-account request | First evidence disclosure | Premature escalation |",
        "|---|---|---|---|",
        (
            f"| {_display(fmt_ts(result.escalation.first_accusatorial_ms) if result.escalation.first_accusatorial_ms is not None else None)}"
            f" | {_display(fmt_ts(result.escalation.first_open_account_request_ms) if result.escalation.first_open_account_request_ms is not None else None)}"
            f" | {_display(fmt_ts(result.escalation.first_evidence_disclosure_ms) if result.escalation.first_evidence_disclosure_ms is not None else None)}"
            f" | {_display(result.escalation.premature_escalation)} |"
        ),
        "",
        "### Question-type profile",
        "| Type | Count | Share of interviewer question turns |",
        "|---|---:|---:|",
    ]
    question_total = len(result.questions)
    counts: dict[str, int] = {}
    for question in result.questions:
        for label in question.question_types:
            counts[label.value] = counts.get(label.value, 0) + 1
    if counts:
        for label in sorted(counts):
            lines.append(
                f"| {label} | {counts[label]} | {counts[label] / question_total:.3f} |"
            )
    else:
        lines.append("| not available | 0 | 0.000 |")

    act_counts: dict[str, int] = {}
    for act in result.interviewer_acts:
        for label in act.labels:
            act_counts[label.value] = act_counts.get(label.value, 0) + 1
    lines += ["", "### Interviewer-act frequency", "| Act | Count |", "|---|---:|"]
    if act_counts:
        for label in sorted(act_counts):
            lines.append(f"| {label} | {act_counts[label]} |")
    else:
        lines.append("| not available | 0 |")

    response_counts: dict[str, int] = {}
    for response in result.subject_responses:
        for label in response.labels:
            response_counts[label.value] = response_counts.get(label.value, 0) + 1
    lines += [
        "",
        "### Subject-response coding",
        "| Response label | Count |",
        "|---|---:|",
    ]
    if response_counts:
        for label in sorted(response_counts):
            lines.append(f"| {label} | {response_counts[label]} |")
    else:
        lines.append("| not available | 0 |")

    lines += [
        "",
        "### Multi-turn interaction sequences",
        (
            "These rows describe observable turn structure. They do not assess credibility, "
            "truthfulness, diagnosis, or hidden emotion."
        ),
        "",
        "| Kind | Time | Outcome | Utterances | Added lexical material | Observable basis | Alternatives |",
        "|---|---|---|---|---|---|---|",
    ]
    if result.interaction_sequences:
        for sequence in result.interaction_sequences:
            lines.append(
                f"| {sequence.kind.value} | {fmt_ts(sequence.start_ms)}–{fmt_ts(sequence.end_ms)} | "
                f"{sequence.outcome.value} | {_esc(', '.join(sequence.utterance_ids))} | "
                f"{_esc(', '.join(sequence.added_language) or 'none detected')} | "
                f"{_esc(sequence.observable_basis)} | "
                f"{_esc('; '.join(sequence.alternative_explanations))} |"
            )
    else:
        lines.append(
            "| none coded | not available | not available | not available | "
            "not available | No qualifying sequence was detected. | not available |"
        )

    lines += [
        "",
        "### Interaction conditions relevant to interpretation",
        (
            "Only declared metadata, explicit on-record self-reports, and observable interaction "
            "events appear here. These are context for human review, not psychological findings."
        ),
        "",
        "| Category | Label | Source | Time | Quote | What the record supports | What it does not support | Alternatives |",
        "|---|---|---|---|---|---|---|---|",
    ]
    if result.interaction_conditions:
        for condition in result.interaction_conditions:
            lines.append(
                f"| {condition.category.value} | {_esc(condition.label)} | "
                f"{condition.source.value} | {fmt_ts(condition.start_ms)} | "
                f"{_esc(condition.verbatim_quote or 'not recorded')} | "
                f"{_esc(condition.can_conclude)} | {_esc(condition.cannot_conclude)} | "
                f"{_esc('; '.join(condition.alternative_explanations))} |"
            )
    else:
        lines.append(
            "| none coded | none coded | not available | not available | not available | "
            "No qualifying condition was supplied or observed. | No absence inference is "
            "permitted. | not available |"
        )

    if result.session.conversation_setting is ConversationSetting.CROSS_EXAMINATION:
        restricted = sum(
            InterviewerActLabel.ANSWER_RESTRICTION in act.labels
            for act in result.interviewer_acts
        )
        challenges = sum(
            bool(
                {
                    InterviewerActLabel.EVIDENCE_CHALLENGE,
                    InterviewerActLabel.IMPEACHMENT_CHALLENGE,
                }
                & set(act.labels)
            )
            for act in result.interviewer_acts
        )
        lines += [
            "",
            "### Cross-examination context",
            (
                "Leading, declarative, agreement-seeking, and controlled questions can be "
                "procedurally ordinary in cross-examination. Counts describe answer format and "
                "provenance pressure; they are not misconduct or credibility scores."
            ),
            "",
            "| Observable | Count |",
            "|---|---:|",
            f"| Challenge turns | {challenges} |",
            f"| Explicit answer-restriction turns | {restricted} |",
            f"| Leading question turns | {counts.get('LEADING', 0)} |",
            f"| Declarative question turns | {counts.get('DECLARATIVE_QUESTION', 0)} |",
            f"| Agreement-tag turns | {counts.get('AGREEMENT_TAG', 0)} |",
            f"| Prior-statement confirmation turns | {counts.get('PRIOR_STATEMENT_CONFIRMATION', 0)} |",
        ]

    interruptions = metrics.get("interviewer_interruptions")
    denial_interruptions = sum(
        InterviewerActLabel.DENIAL_INTERRUPTION in act.labels
        for act in result.interviewer_acts
    )
    subject_turns = max(1, len(result.subject_responses))
    interruption_count = int(interruptions.value or 0) if interruptions else 0
    lines += [
        "",
        "### Interaction metrics",
        "| Metric | Value |",
        "|---|---:|",
        f"| Interviewer talk share | {_display(getattr(metrics.get('interviewer_talk_share'), 'value', None))} |",
        f"| Subject talk share | {_display(getattr(metrics.get('subject_talk_share'), 'value', None))} |",
        f"| Interruption rate | {interruption_count / subject_turns:.3f} |",
        f"| Denial-interruption count | {denial_interruptions} |",
        f"| Longest uninterrupted subject turn | {_display(getattr(metrics.get('longest_uninterrupted_subject_turn_ms'), 'value', None))} ms |",
        f"| Median uninterrupted subject turn | {_display(getattr(metrics.get('median_subject_turn_ms'), 'value', None))} ms |",
        f"| Interviewer question rate/min | {_display(getattr(metrics.get('interviewer_question_rate_per_minute'), 'value', None))} |",
        f"| Strategic silence count | {_display(getattr(metrics.get('strategic_silence_count'), 'value', None))} |",
        f"| Session duration | {_display(getattr(metrics.get('session_duration_ms'), 'value', None))} ms |",
        "",
        "### Indices",
    ]
    for name, short_name in (
        ("information_gathering_index", "IGI"),
        ("interaction_pressure_index", "IPI"),
    ):
        metric = metrics.get(name)
        lines += [
            f"#### {short_name}",
            f"Value: {_display(getattr(metric, 'value', None))}",
            "",
            "| Component | Raw value |",
            "|---|---:|",
        ]
        if metric and metric.components:
            for component, value in metric.components.items():
                lines.append(f"| {component} | {_display(value)} |")
        else:
            lines.append("| not available | not available |")
        caveat = getattr(metric, "caveat", "") if metric else ""
        lines += ["", f"Caveat: {caveat}", ""]

    research_metrics = [
        metric
        for metric in result.metrics
        if metric.evidence_tier is EvidenceTier.RESEARCH_ONLY
    ]
    lines += [
        "### Research-only measures (non-diagnostic)",
        "These latency measures are not indicators of deception and are excluded from graded finding routing.",
        "",
        "| Measure | Value | Unit | Caveat |",
        "|---|---:|---|---|",
    ]
    if research_metrics:
        for metric in research_metrics:
            lines.append(
                f"| {_esc(metric.name)} | {_display(metric.value)} | {_esc(metric.unit)} | {_esc(metric.caveat or 'Research-only; non-diagnostic.')} |"
            )
    else:
        lines.append(
            "| no research-only measures available | not available | not available | not available |"
        )

    lines += ["", "### Track B findings"]
    track_findings = [finding for finding in result.findings if finding.track == "B"]
    if not track_findings:
        lines.append("No graded Track B findings.")
    for finding in track_findings:
        lines += [
            f"#### {finding.title}",
            _quote(finding),
            finding.summary,
            f"Alternative interpretation: {finding.alternative_interpretation or 'not recorded'}",
            "",
        ]


def _render_track_c(lines: list[str], result) -> None:
    """Render factual claims, every collision row, and provenance before Track C findings."""
    if _substantive_analysis_blocked(result):
        _render_blocked_track_c(lines)
        return
    lines += [
        "## Track C — Claims & Evidence",
        "",
        "### Claim decomposition",
        "| Claim ID | Timestamp | Verbatim claim text | Verifiability ratio | Verification attempted |",
        "|---|---|---|---:|---|",
    ]
    if result.claims:
        for claim in result.claims:
            lines.append(
                f"| {_esc(claim.claim_id)} | {fmt_ts(claim.start_ms)} | {_esc(claim.text)} | "
                f"{_display(claim.verifiability_ratio)} | {_display(claim.verification_attempted)} |"
            )
    else:
        lines.append(
            "| not available | not available | No claims decomposed. | not available | no |"
        )

    lines += [
        "",
        "### Collision matrix",
        "| Claim ID | Exhibit ID | Outcome | Basis |",
        "|---|---|---|---|",
    ]
    if result.evidence_links:
        for link in result.evidence_links:
            lines.append(
                f"| {_esc(link.claim_id)} | {_esc(link.exhibit_id or 'No matched exhibit')} | "
                f"{link.outcome.value} | {_esc(link.basis)} |"
            )
    else:
        lines.append(
            "| not available | not available | not available | No evidence links generated. |"
        )
    unexamined = [
        link for link in result.evidence_links if link.outcome.value == "UNEXAMINED"
    ]
    lines += ["", "#### Unexamined evidence callout"]
    if unexamined:
        for link in unexamined:
            lines.append(
                f"- Claim `{link.claim_id}` — exhibit `{link.exhibit_id or 'No matched exhibit'}`: {link.basis}"
            )
    else:
        lines.append("No unexamined evidence links were generated.")

    lines += [
        "",
        "### Fact provenance",
        "| Fact statement | First appearance role/form/timestamp | Subject first statement timestamp | Wording similarity | Interviewer-originated | Assessment |",
        "|---|---|---|---:|---|---|",
    ]
    if result.facts:
        for fact in result.facts:
            role = result.session.role_of(fact.first_appearance_cluster or "").value
            first = f"{role} / {fact.first_appearance_form or 'not available'} / {fmt_ts(fact.first_appearance_ms)}"
            subject = (
                fmt_ts(fact.subject_first_statement_ms)
                if fact.subject_first_statement_ms is not None
                else "not available"
            )
            lines.append(
                f"| {_esc(fact.statement)} | {_esc(first)} | {subject} | "
                f"{_display(fact.wording_similarity_to_interviewer)} | {_display(fact.interviewer_originated)} | {_esc(fact.assessment)} |"
            )
    else:
        lines.append(
            "| not available | not available | not available | not available | no | No fact nodes generated. |"
        )

    lines += ["", "### Track C findings"]
    track_findings = [finding for finding in result.findings if finding.track == "C"]
    if not track_findings:
        lines.append("No graded Track C findings.")
    for finding in track_findings:
        lines += [f"#### {finding.title}", _quote(finding), finding.summary, ""]


def _render_config_snapshot(lines: list[str], snapshot: dict) -> None:
    """Print only auditable configuration essentials, never full taxonomy/policy payloads."""
    policy = snapshot.get("policy_pack") or {}
    compact_rows = [
        ("Taxonomy version", snapshot.get("taxonomy_version", "unknown")),
        ("Settings", json.dumps(snapshot.get("settings", {}), sort_keys=True)),
        ("Thresholds", json.dumps(snapshot.get("thresholds", {}), sort_keys=True)),
        (
            "Index weights + caveats",
            json.dumps(snapshot.get("indices", {}), sort_keys=True),
        ),
        (
            "Policy pack",
            json.dumps(policy, sort_keys=True) if policy else "none selected",
        ),
        ("Config directory", snapshot.get("config_dir", "not recorded")),
    ]
    lines += [
        "### Configuration snapshot",
        "| Configuration item | Value |",
        "|---|---|",
    ]
    for label, value in compact_rows:
        lines.append(f"| {label} | {_esc(value)} |")
    lines += [
        "",
        "#### Loaded configuration file SHA-256",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    hashes = snapshot.get("config_file_sha256", {})
    if hashes:
        for path, digest in hashes.items():
            lines.append(f"| {_esc(path)} | `{_esc(digest)}` |")
    else:
        lines.append("| not recorded | not recorded |")


def render_markdown(result) -> str:
    """Render specified independent tracks, audit material, and source URLs."""
    validate_payload(result)
    lines = [
        "# P2C Review Report",
        "",
        f"Session: `{result.session.session_id}`",
        "",
        "## Integrity block",
        f"Audio SHA-256: `{result.session.audio.sha256 or 'not recorded'}`",
        f"Transcript duration: {result.session.transcript_duration_ms} ms",
    ]
    if _is_transcript_only(result):
        lines += [
            "",
            "> **Transcript-only review — no audio verification possible.** No original audio was provided; every quoted line remains UNVERIFIED.",
        ]
    lines += ["", "## Gate status", "| Gate | Status | Notes |", "|---|---|---|"]
    for gate in result.gates:
        details = "; ".join(
            [*gate.notes, *(check.detail for check in gate.checks if not check.passed)]
        )
        lines.append(
            f"| {_esc(gate.gate_id)} | {_esc(gate.status.value)} | {_esc(details or 'none')} |"
        )
    lines += [
        "",
        "## DISCLAIMER",
        DISCLAIMER,
        "",
        "## Track A — Transcript & Evidence Integrity",
    ]
    track_a = [finding for finding in result.findings if finding.track == "A"]
    if not track_a:
        lines.append("No graded Track A findings.")
    for finding in track_a:
        lines += [f"### {finding.title}", _quote(finding), finding.summary, ""]
    _render_track_b(lines, result)
    lines += [""]
    _render_track_c(lines, result)

    priority_order = {
        RedFlagPriority.CRITICAL_FACTUAL_INTEGRITY: 0,
        RedFlagPriority.CRITICAL_PROCESS: 1,
        RedFlagPriority.HIGH_INVESTIGATIVE: 2,
        RedFlagPriority.MODERATE_INTERACTIONAL: 3,
        RedFlagPriority.RESEARCH_ONLY: 4,
    }
    ordered_findings = sorted(
        result.findings,
        key=lambda finding: (
            priority_order[finding.priority],
            finding.timestamp_ms is None,
            finding.timestamp_ms or 0,
            finding.title,
        ),
    )
    lines += [
        "",
        "## Graded findings",
        "| Track | Finding | Priority | Strength | Tier | Quote | Alternative interpretation | Verification required |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for finding in ordered_findings:
        lines.append(
            f"| {finding.track} | {_esc(finding.title)} | {finding.priority.value} | {finding.strength.value} | "
            f"{finding.evidence_tier.value} | {_esc(_quote(finding, limit=160))} | "
            f"{_esc(finding.alternative_interpretation or 'not recorded')} | {_esc(finding.verification_required)} |"
        )
    lines += [
        "",
        "## Method-audit checklist",
        "| ID | Question | Answer | Basis | Quote |",
        "|---|---|---|---|---|",
    ]
    for row in result.method_audit.get("checklist", []):
        lines.append(
            f"| {_esc(row['id'])} | {_esc(row['question'])} | {_esc(row['answer'])} | "
            f"{_esc(row['basis'])} | {_esc(row.get('quote') or 'not recorded')} |"
        )
    lines += ["", "## Appendices", "### Audit log"]
    for entry in result.audit_log:
        lines.append(f"- {entry.timestamp_utc}: {entry.action} — {entry.detail}")
    lines += [
        "",
        "### Rule and engine versions",
        f"Engine: `{result.session.engine_version}`; taxonomy: `{result.config_snapshot.get('taxonomy_version', 'unknown')}`",
        "",
    ]
    _render_config_snapshot(lines, result.config_snapshot)
    lines += ["", "### Sources"]
    lines.extend(f"- {url}" for url in _sources())
    return "\n".join(lines) + "\n"


def render_json(result) -> str:
    """Return guardrail-validated machine payload."""
    validate_payload(result)
    payload = asdict(result)
    validate_payload(payload)
    return json.dumps(
        payload,
        indent=2,
        default=lambda value: value.value if hasattr(value, "value") else str(value),
    )
