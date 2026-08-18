"""
Governance gate: commands must declare intent and mutating commands must
carry fresh, complete evidence before they're allowed to run.

Every command is classified READ_ONLY or MUTATION via a leading marker
comment. READ_ONLY commands are rejected if they contain a mutating
operation (declared intent must match actual behavior). MUTATION commands
are rejected unless an evidence file on disk proves every required
precondition was independently confirmed AND has not expired -- a stale or
incomplete evidence file blocks execution just as hard as a missing one.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_MARKER = re.compile(r"^\s*#\s*AGENT-MODE:\s*(READ_ONLY|MUTATION)\s*$", re.I)
_MUTATION_PATTERNS = tuple(re.compile(p, re.I | re.M) for p in (
    r"\b(Set|Add|Clear)-Content\b", r"\bOut-File\b", r"\b(New|Remove|Copy|Move|Rename)-Item\b",
    r"\bgit\s+(add|commit|checkout|switch|reset|merge|rebase|tag|clean|restore)\b",
    r"\b(write_text|write_bytes|unlink|mkdir|rmdir|rename|replace)\s*\(",
))
_REQUIRED_EVIDENCE_FIELDS = (
    "baseline_passed",
    "target_verified",
    "tests_passed",
)


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    mode: str
    reason: str

    @property
    def message(self) -> str:
        return "ALLOW_EXECUTION" if self.allowed else f"BLOCKED: {self.reason}. No files were modified."


def authorize_command(command: str, evidence_path: Path) -> GateDecision:
    mode = None
    for line in command.splitlines()[:12]:
        match = _MARKER.match(line)
        if match:
            mode = match.group(1).upper()
            break

    if mode is None:
        return GateDecision(False, "UNCLASSIFIED", "Missing AGENT-MODE declaration")

    mutating = any(pattern.search(command) for pattern in _MUTATION_PATTERNS)
    if mode == "READ_ONLY":
        if mutating:
            return GateDecision(False, mode, "READ_ONLY command contains a mutating operation")
        return GateDecision(True, mode, "Read-only command accepted")

    if not evidence_path.is_file():
        return GateDecision(False, mode, f"Evidence file not found: {evidence_path}")

    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        return GateDecision(False, mode, f"Invalid evidence: {type(exc).__name__}: {exc}")

    missing = [name for name in _REQUIRED_EVIDENCE_FIELDS if evidence.get(name) is not True]
    expires = evidence.get("expires_at_utc")
    try:
        expiration = datetime.fromisoformat(str(expires).replace("Z", "+00:00"))
        if expiration.tzinfo is None:
            expiration = expiration.replace(tzinfo=timezone.utc)
        if expiration <= datetime.now(timezone.utc):
            missing.append("unexpired_evidence")
    except ValueError:
        missing.append("valid_expires_at_utc")

    if missing:
        return GateDecision(False, mode, "Missing or expired evidence: " + ", ".join(missing))
    return GateDecision(True, mode, "Mutation evidence accepted")
