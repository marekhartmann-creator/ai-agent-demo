import sys

import pytest

from src.guarded_execution import ExecutionRequest, GuardedRunner


def test_unsupported_action_raises(tmp_path):
    runner = GuardedRunner(executable=sys.executable)
    request = ExecutionRequest(action="delete-everything", working_directory=str(tmp_path))
    with pytest.raises(ValueError, match="Unsupported action"):
        runner.execute(request)


def test_missing_working_directory_raises(tmp_path):
    runner = GuardedRunner(executable=sys.executable)
    request = ExecutionRequest(action="snapshot", working_directory=str(tmp_path / "nope"))
    with pytest.raises(FileNotFoundError):
        runner.execute(request)


def test_nonpositive_timeout_raises(tmp_path):
    runner = GuardedRunner(executable=sys.executable)
    request = ExecutionRequest(action="snapshot", working_directory=str(tmp_path), timeout_seconds=0)
    with pytest.raises(ValueError, match="timeout_seconds"):
        runner.execute(request)


def test_missing_executable_raises(tmp_path):
    runner = GuardedRunner(executable=tmp_path / "no-such-python.exe")
    request = ExecutionRequest(action="snapshot", working_directory=str(tmp_path))
    with pytest.raises(FileNotFoundError):
        runner.execute(request)
