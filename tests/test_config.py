from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from p2c.config import load_config


def test_loads_taxonomy_and_compiles_patterns() -> None:
    cfg = load_config()
    assert cfg.settings["duration_reconciliation_tolerance_ms"] == 2000
    assert cfg.compiled("question_types")["OPEN_INVITATION"]
    assert cfg.snapshot()["taxonomy_version"] == 2


def test_loads_named_policy_pack() -> None:
    cfg = load_config(policy_pack="us_tn_employment")
    assert cfg.policy_pack is not None
    assert cfg.policy_pack["policy_pack"] == "us_tn_employment"
    snapshot = cfg.snapshot()
    assert "critical_tokens" not in snapshot and "red_flags" not in snapshot
    assert snapshot["policy_pack"]["requirement_ids"][0] == "TN-EMP-001"
    assert len(snapshot["config_file_sha256"]) == 2
