"""Configuration loading and regular-expression compilation for P2C."""

from __future__ import annotations

import hashlib
import re
import sysconfig
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class EngineConfig:
    """Immutable-by-convention view of taxonomy rules (Basis: process-transparency)."""

    taxonomy: dict[str, Any]
    settings: dict[str, Any]
    thresholds: dict[str, Any]
    indices: dict[str, Any]
    critical_tokens: dict[str, Any]
    red_flags: dict[str, Any]
    policy_pack: dict[str, Any] | None
    config_dir: Path
    config_files: list[Path] = field(default_factory=list)
    _compiled_cache: dict[str, dict[str, list[tuple[str, re.Pattern[str]]]]] = field(
        default_factory=dict, init=False, repr=False
    )

    def snapshot(self) -> dict[str, Any]:
        """Return a serializable configuration record used by audit/report layers."""

        def file_hash(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest()

        index_snapshot = {
            name: {
                "weights": dict(definition.get("weights", {})),
                "caveat": str(definition.get("caveat", "")),
            }
            for name, definition in self.indices.items()
            if isinstance(definition, dict)
        }
        policy = self.policy_pack or {}
        policy_snapshot = (
            None
            if not policy
            else {
                "id": policy.get("policy_pack"),
                "label": policy.get("label"),
                "jurisdiction": policy.get("jurisdiction"),
                "requirement_ids": [
                    item.get("id")
                    for item in policy.get("requirements", [])
                    if isinstance(item, dict) and item.get("id")
                ],
            }
        )
        return {
            "taxonomy_version": self.taxonomy.get("version"),
            "settings": dict(self.settings),
            "thresholds": dict(self.thresholds),
            "indices": index_snapshot,
            "policy_pack": policy_snapshot,
            "config_dir": str(self.config_dir),
            "config_file_sha256": {
                str(path): file_hash(path)
                for path in self.config_files
                if path.is_file()
            },
        }

    def rules(self, section: str, label: str) -> list[dict[str, Any]]:
        """Return copied rule dictionaries for a controlled-vocabulary label."""
        value = self.taxonomy.get(section, {})
        if not isinstance(value, dict):
            return []
        rules = value.get(label, [])
        return [dict(rule) for rule in rules if isinstance(rule, dict)]

    def compiled(self, section: str) -> dict[str, list[tuple[str, re.Pattern[str]]]]:
        """Compile all pattern-bearing rules under a taxonomy section."""
        if section in self._compiled_cache:
            return self._compiled_cache[section]
        result: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
        section_value = self.taxonomy.get(section, {})
        if isinstance(section_value, dict):
            for label, rules in section_value.items():
                patterns: list[tuple[str, re.Pattern[str]]] = []
                if isinstance(rules, list):
                    for rule in rules:
                        if not isinstance(rule, dict) or not isinstance(
                            rule.get("pattern"), str
                        ):
                            continue
                        try:
                            patterns.append(
                                (
                                    str(rule.get("id", label)),
                                    re.compile(rule["pattern"], re.IGNORECASE),
                                )
                            )
                        except re.error as exc:
                            raise ValueError(
                                f"Invalid pattern in {section}.{label}: {exc}"
                            ) from exc
                result[str(label)] = patterns
        self._compiled_cache[section] = result
        return result


def _default_config_dir() -> Path:
    source_tree = Path(__file__).resolve().parents[2] / "config"
    if (source_tree / "taxonomy.yaml").is_file():
        return source_tree
    installed = Path(sysconfig.get_path("data")) / "share" / "p2c" / "config"
    return installed


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
    if not isinstance(loaded, dict):
        raise TypeError(f"Expected a mapping in {path}")
    return loaded


def load_config(
    config_dir: str | Path | None = None, policy_pack: str | None = None
) -> EngineConfig:
    """Load taxonomy plus an optional named policy pack without network access."""
    base = (
        Path(config_dir).expanduser().resolve()
        if config_dir is not None
        else _default_config_dir()
    )
    taxonomy_path = base / "taxonomy.yaml"
    if not taxonomy_path.is_file():
        raise FileNotFoundError(f"Taxonomy configuration not found: {taxonomy_path}")
    taxonomy = _read_yaml(taxonomy_path)
    selected: dict[str, Any] | None = None
    config_files = [taxonomy_path]
    if policy_pack:
        candidate = Path(policy_pack)
        policy_path = (
            candidate
            if candidate.suffix in {".yaml", ".yml"}
            else base / "policy_packs" / f"{policy_pack}.yaml"
        )
        if not policy_path.is_absolute():
            policy_path = base / policy_path
        if not policy_path.is_file():
            raise FileNotFoundError(f"Policy pack not found: {policy_path}")
        selected = _read_yaml(policy_path)
        config_files.append(policy_path)
    return EngineConfig(
        taxonomy=taxonomy,
        settings=dict(taxonomy.get("settings", {})),
        thresholds=dict(taxonomy.get("thresholds", {})),
        indices=dict(taxonomy.get("indices", {})),
        critical_tokens=dict(taxonomy.get("critical_tokens", {})),
        red_flags=dict(taxonomy.get("red_flags", {})),
        policy_pack=selected,
        config_dir=base,
        config_files=config_files,
    )
