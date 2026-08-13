"""Timing and turn-taking analysis for the G2 interaction-structure gate.

The interruption and strategic-silence measurements implement the taxonomy bases
``strategic-silence`` and the specification's documented timing thresholds.
"""

from __future__ import annotations

import re
from datetime import datetime
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from p2c.config import EngineConfig
from p2c.models import (
    EvidenceTier,
    GateCheck,
    GateResult,
    GateStatus,
    Metric,
    Session,
    SpeakerRole,
    Utterance,
)
from p2c.util import normalize_text

_INTERVIEWER_ROLES = {SpeakerRole.INTERVIEWER, SpeakerRole.SECOND_INTERVIEWER}
_TERMINAL = re.compile(r"[.?!…]['\")\]]?\s*$")


def _role_name(role: SpeakerRole) -> str:
    return role.value


def _is_interviewer(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) in _INTERVIEWER_ROLES


def _is_subject(session: Session, utterance: Utterance) -> bool:
    return session.role_of(utterance.speaker_cluster) is SpeakerRole.SUBJECT


def _late_hour(session: Session, cfg: EngineConfig) -> tuple[bool | None, str]:
    """Assess local recording start hour when complete timezone metadata is available."""
    if not session.recorded_start_utc or not session.display_timezone:
        return None, "Local start metadata unavailable."
    try:
        started = datetime.fromisoformat(session.recorded_start_utc.replace("Z", "+00:00"))
        local_hour = started.astimezone(ZoneInfo(session.display_timezone)).hour
    except (ValueError, TypeError, KeyError):
        return None, "Local start metadata could not be parsed."
    start = int(cfg.settings["late_hour_local_start"])
    end = int(cfg.settings["late_hour_local_end"])
    is_late = local_hour >= start or local_hour < end if start > end else start <= local_hour < end
    return is_late, f"Local recording start hour: {local_hour:02d}."


def analyze(session: Session, cfg: EngineConfig) -> tuple[GateResult, list[Metric], dict[str, Any]]:
    """Compute G2 interaction metrics and handoff payload.

    Counts and rates are ``MEASUREMENT`` tier.  The latency statistics intentionally
    remain ``RESEARCH_ONLY`` under the specification's constrained-metric rule.
    """
    utterances = sorted(session.utterances, key=lambda item: (item.start_ms, item.end_ms))
    duration_ms = max(session.transcript_duration_ms, session.audio.duration_ms or 0)
    turn_index = {utterance.utterance_id: index for index, utterance in enumerate(utterances)}
    role_durations: dict[str, int] = {}
    for utterance in utterances:
        role = _role_name(session.role_of(utterance.speaker_cluster))
        role_durations[role] = role_durations.get(role, 0) + utterance.duration_ms
    talk_share = {
        role: (duration / duration_ms if duration_ms else 0.0)
        for role, duration in role_durations.items()
    }

    interruptions: list[dict[str, Any]] = []
    for interviewer in utterances:
        if not _is_interviewer(session, interviewer):
            continue
        eligible = [
            subject for subject in utterances
            if _is_subject(session, subject) and subject.start_ms <= interviewer.start_ms
            and subject.end_ms >= interviewer.start_ms - int(cfg.settings["interruption_gap_ms"])
        ]
        if not eligible:
            continue
        subject = max(eligible, key=lambda item: (item.end_ms, item.start_ms))
        overlap = interviewer.start_ms < subject.end_ms - int(cfg.settings["interruption_lead_ms"])
        clipped_gap = (
            not _TERMINAL.search(subject.text)
            and interviewer.start_ms - subject.end_ms < int(cfg.settings["interruption_gap_ms"])
        )
        if not (overlap or clipped_gap):
            continue
        normalized = re.sub(r"[^\w\s']", "", normalize_text(interviewer.text)).strip()
        is_backchannel = (
            interviewer.duration_ms < int(cfg.settings["backchannel_max_ms"])
            and normalized in {
                re.sub(r"[^\w\s']", "", normalize_text(token)).strip()
                for token in cfg.taxonomy["backchannel_tokens"]
            }
        )
        interruptions.append(
            {
                "utterance_id": interviewer.utterance_id,
                "interrupted_utterance_id": subject.utterance_id,
                "start_ms": interviewer.start_ms,
                "kind": "backchannel" if is_backchannel else "competitive_overlap",
            }
        )

    silences: list[dict[str, Any]] = []
    for index, utterance in enumerate(utterances):
        if not _is_subject(session, utterance):
            continue
        next_interviewer = next(
            (candidate for candidate in utterances[index + 1:] if _is_interviewer(session, candidate)),
            None,
        )
        if not next_interviewer:
            continue
        gap = next_interviewer.start_ms - utterance.end_ms
        if gap >= int(cfg.settings["strategic_silence_min_ms"]):
            silences.append(
                {
                    "after_utterance_id": utterance.utterance_id,
                    "duration_ms": gap,
                    "start_ms": utterance.end_ms,
                }
            )

    latencies: dict[str, int] = {}
    for index, utterance in enumerate(utterances):
        if not _is_subject(session, utterance):
            continue
        previous_interviewer = next(
            (candidate for candidate in reversed(utterances[:index]) if _is_interviewer(session, candidate)),
            None,
        )
        if previous_interviewer:
            latencies[utterance.utterance_id] = max(0, utterance.start_ms - previous_interviewer.end_ms)

    subject_durations = [utterance.duration_ms for utterance in utterances if _is_subject(session, utterance)]
    interviewer_questions = sum(
        1 for utterance in utterances if _is_interviewer(session, utterance) and "?" in utterance.text
    )
    minutes = duration_ms / 60_000 if duration_ms else 0.0
    late_hour, late_hour_note = _late_hour(session, cfg)
    unknown_present = any(speaker.role is SpeakerRole.UNKNOWN for speaker in session.speakers) or any(
        session.role_of(utterance.speaker_cluster) is SpeakerRole.UNKNOWN for utterance in utterances
    )
    no_subject = not subject_durations
    metrics = [
        Metric("session_duration_ms", duration_ms, "ms", EvidenceTier.MEASUREMENT,
               basis="interaction-structure timing"),
        Metric("interviewer_interruptions", len(interruptions), "count", EvidenceTier.MEASUREMENT,
               components={"competitive_overlap": float(sum(i["kind"] == "competitive_overlap" for i in interruptions)),
                           "backchannel": float(sum(i["kind"] == "backchannel" for i in interruptions))},
               basis="spec-section-7 interruption"),
        Metric("interviewer_talk_share", sum(
            share for role, share in talk_share.items()
            if role in {SpeakerRole.INTERVIEWER.value, SpeakerRole.SECOND_INTERVIEWER.value}
        ), "share", EvidenceTier.MEASUREMENT, basis="interaction-structure timing"),
        Metric("subject_talk_share", talk_share.get(SpeakerRole.SUBJECT.value, 0.0), "share",
               EvidenceTier.MEASUREMENT, basis="interaction-structure timing"),
        Metric("longest_uninterrupted_subject_turn_ms", max(subject_durations, default=0), "ms",
               EvidenceTier.MEASUREMENT, basis="interaction-structure timing"),
        Metric("median_subject_turn_ms", int(median(subject_durations)) if subject_durations else 0, "ms",
               EvidenceTier.MEASUREMENT, basis="interaction-structure timing"),
        Metric("interviewer_question_rate_per_minute", interviewer_questions / minutes if minutes else 0.0,
               "questions/min", EvidenceTier.MEASUREMENT, basis="question-quality-taxonomy"),
        Metric("strategic_silence_count", len(silences), "count", EvidenceTier.MEASUREMENT,
               basis="strategic-silence"),
        Metric("response_latency_median_ms", int(median(latencies.values())) if latencies else None, "ms",
               EvidenceTier.RESEARCH_ONLY, basis="constrained non-deception metrics",
               caveat="Latency is research-only and excluded from red-flag surfaces."),
        Metric("extreme_duration", int(duration_ms > int(cfg.settings["extreme_duration_ms"])), "boolean",
               EvidenceTier.MEASUREMENT, basis="coercion-observations"),
        Metric("late_hour_start", None if late_hour is None else int(late_hour), "boolean",
               EvidenceTier.MEASUREMENT, basis="coercion-observations", caveat=late_hour_note),
    ]
    gate = GateResult(gate_id="interaction_structure")
    gate.add(GateCheck("known_speaker_roles", not unknown_present,
                       "Unknown speaker roles are excluded from conduct metrics.", blocking=False))
    gate.add(GateCheck("subject_present", not no_subject,
                       "No SUBJECT role is available for subject-interaction metrics.", blocking=False))
    payload: dict[str, Any] = {
        "interruptions": interruptions,
        "silences": silences,
        "latencies": latencies,
        "turn_index": turn_index,
        "talk_share": talk_share,
        "session_duration_ms": duration_ms,
        "fatigue": {
            "elapsed_ms": duration_ms,
            "extreme_duration": duration_ms > int(cfg.settings["extreme_duration_ms"]),
            "late_hour": late_hour,
            "late_hour_note": late_hour_note,
        },
    }
    return gate, metrics, payload
