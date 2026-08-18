import json
from datetime import datetime, timedelta, timezone

from src.governance_gate import authorize_command


def _evidence_file(tmp_path, **overrides):
    data = {
        "baseline_passed": True,
        "target_verified": True,
        "tests_passed": True,
        "expires_at_utc": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    data.update(overrides)
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_unclassified_command_is_blocked():
    decision = authorize_command("Get-ChildItem", evidence_path=None)  # type: ignore[arg-type]
    assert not decision.allowed
    assert decision.mode == "UNCLASSIFIED"


def test_read_only_command_is_allowed():
    command = "# AGENT-MODE: READ_ONLY\nGet-ChildItem"
    decision = authorize_command(command, evidence_path=None)  # type: ignore[arg-type]
    assert decision.allowed


def test_read_only_command_with_mutation_is_blocked():
    command = "# AGENT-MODE: READ_ONLY\nRemove-Item foo.txt"
    decision = authorize_command(command, evidence_path=None)  # type: ignore[arg-type]
    assert not decision.allowed


def test_mutation_without_evidence_file_is_blocked(tmp_path):
    command = "# AGENT-MODE: MUTATION\nRemove-Item foo.txt"
    decision = authorize_command(command, evidence_path=tmp_path / "missing.json")
    assert not decision.allowed
    assert "Evidence file not found" in decision.reason


def test_mutation_with_expired_evidence_is_blocked(tmp_path):
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    evidence_path = _evidence_file(tmp_path, expires_at_utc=past)
    command = "# AGENT-MODE: MUTATION\nRemove-Item foo.txt"
    decision = authorize_command(command, evidence_path=evidence_path)
    assert not decision.allowed
    assert "unexpired_evidence" in decision.reason


def test_mutation_with_valid_evidence_is_allowed(tmp_path):
    evidence_path = _evidence_file(tmp_path)
    command = "# AGENT-MODE: MUTATION\nRemove-Item foo.txt"
    decision = authorize_command(command, evidence_path=evidence_path)
    assert decision.allowed
