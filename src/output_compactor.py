"""
Output compaction: turn a full command result (stdout/stderr/exit_code)
into a small, budget-bounded report for an LLM caller, instead of pasting
the whole raw output into its context window.

The full output is always saved to disk first (an "artifact") -- the
compact report only references it by path. That way nothing is lost, it's
just not spent on context tokens unless something needs it.

Three confidence tiers on the extracted "primary_error":
  high   - a recognized, strong pattern matched (pytest FAILED line,
           unhandled Python traceback, clean success)
  medium - something error-shaped was found, but not via a strong pattern
  low    - couldn't reliably tell -- the report says so explicitly
           (needs_more_context=True) instead of guessing confidence it
           doesn't have
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_BUDGET: dict[str, int] = {
    "maximum_total_characters": 6000,
    "maximum_error_lines": 30,
}

ARTIFACT_ROOT = Path(__file__).resolve().parent.parent / "artifacts"

_PYTEST_FAILED_LINE = re.compile(r"^FAILED (\S+)(?:\s+-\s+(.*))?$", re.MULTILINE)
_PYTHON_TRACEBACK_HEADER = re.compile(r"^Traceback \(most recent call last\):", re.MULTILINE)
_PYTHON_EXCEPTION_LINE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning)): ?(.*)$", re.MULTILINE
)


@dataclass
class CompactReport:
    status: str
    exit_code: int
    primary_error: str | None
    evidence: list[str]
    confidence: str
    needs_more_context: bool
    raw_output_path: str
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "primary_error": self.primary_error,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "needs_more_context": self.needs_more_context,
            "raw_output_path": self.raw_output_path,
            "truncated": self.truncated,
        }


def _save_artifact(command: str, stdout: str, stderr: str, exit_code: int) -> Path:
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha256(command.encode("utf-8")).hexdigest()[:8]
    run_dir = ARTIFACT_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "command.txt").write_text(command, encoding="utf-8")
    (run_dir / "stdout.txt").write_text(stdout, encoding="utf-8")
    (run_dir / "stderr.txt").write_text(stderr, encoding="utf-8")
    (run_dir / "exit_code.txt").write_text(str(exit_code), encoding="utf-8")
    return run_dir / "stdout.txt"


def _extract_pytest(stdout: str) -> tuple[str | None, list[str], str]:
    failed_matches = _PYTEST_FAILED_LINE.findall(stdout)
    if failed_matches:
        first_test, first_reason = failed_matches[0]
        primary = f"FAILED {first_test}" + (f" - {first_reason}" if first_reason else "")
        evidence = [f"FAILED {t}" + (f" - {r}" if r else "") for t, r in failed_matches]
        return primary, evidence, "high"
    return None, [], "low"


def _extract_python_traceback(text: str) -> tuple[str | None, list[str], str]:
    if not _PYTHON_TRACEBACK_HEADER.search(text):
        return None, [], "low"
    exc_matches = _PYTHON_EXCEPTION_LINE.findall(text)
    if exc_matches:
        exc_type, exc_msg = exc_matches[-1]
        primary = f"{exc_type}: {exc_msg}" if exc_msg else exc_type
        return primary, [f"{t}: {m}" if m else t for t, m in exc_matches], "high"
    return "Traceback present but exception line not matched", [], "medium"


def _enforce_char_budget(evidence: list[str], max_chars: int) -> tuple[list[str], bool]:
    out: list[str] = []
    total = 0
    for line in evidence:
        if total + len(line) > max_chars:
            return out, True
        out.append(line)
        total += len(line)
    return out, False


def compact_output(
    command: str,
    stdout: str,
    stderr: str,
    exit_code: int,
    budget: dict[str, int] | None = None,
) -> CompactReport:
    budget = budget or DEFAULT_BUDGET
    raw_path = _save_artifact(command, stdout, stderr, exit_code)

    if exit_code == 0:
        primary, evidence, confidence = None, [], "high"
    else:
        primary, evidence, confidence = _extract_pytest(stdout)
        if primary is None:
            primary, evidence, confidence = _extract_python_traceback(stdout + "\n" + stderr)

    evidence, truncated = _enforce_char_budget(evidence, budget["maximum_total_characters"])

    return CompactReport(
        status="success" if exit_code == 0 else "failure",
        exit_code=exit_code,
        primary_error=primary,
        evidence=evidence,
        confidence=confidence,
        needs_more_context=(exit_code != 0 and confidence == "low"),
        raw_output_path=str(raw_path),
        truncated=truncated,
    )
