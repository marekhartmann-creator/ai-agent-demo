"""
Guarded, isolated execution of an external agent/tool process.

Demonstrates two things that matter for running an untrusted or long-running
subprocess safely on Windows:

1. Explicit validation before spawning anything -- unknown actions, missing
   paths, or a non-positive timeout raise before a process is ever created.
2. A timeout doesn't just kill the parent process handle -- on Windows,
   `process.kill()` alone can leave child processes (and their children)
   orphaned and running. `taskkill /T /F` kills the whole process tree.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    action: str
    working_directory: str
    timeout_seconds: float = 900.0


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    action: str
    command: tuple[str, ...]
    stdout: str
    stderr: str
    exit_code: int

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


class GuardedRunner:
    SUPPORTED_ACTIONS = ("snapshot", "inspect", "review")

    def __init__(self, executable: str | Path) -> None:
        self.executable = Path(executable).expanduser().resolve()

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self._validate(request)

        command = [str(self.executable), "-m", "agent_tool", request.action]
        working_directory = Path(request.working_directory).expanduser().resolve()

        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0

        process = subprocess.Popen(
            command,
            cwd=working_directory,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="strict",
            creationflags=creationflags,
        )

        try:
            stdout, stderr = process.communicate(timeout=request.timeout_seconds)
        except subprocess.TimeoutExpired:
            self._terminate_process_tree(process)
            try:
                process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            raise

        return ExecutionResult(
            action=request.action,
            command=tuple(command),
            stdout=stdout,
            stderr=stderr,
            exit_code=process.returncode,
        )

    @staticmethod
    def _terminate_process_tree(process: "subprocess.Popen[str]") -> None:
        if process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10,
            )
        else:
            process.terminate()

    def _validate(self, request: ExecutionRequest) -> None:
        if request.action not in self.SUPPORTED_ACTIONS:
            raise ValueError(
                f"Unsupported action: {request.action}. Supported: {', '.join(self.SUPPORTED_ACTIONS)}"
            )
        if not self.executable.is_file():
            raise FileNotFoundError(f"Executable not found: {self.executable}")
        if not Path(request.working_directory).expanduser().resolve().is_dir():
            raise FileNotFoundError(f"Working directory not found: {request.working_directory}")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
