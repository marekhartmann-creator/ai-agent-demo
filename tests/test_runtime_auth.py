from src.runtime_auth import check_runtime_header


def test_matching_header_is_allowed():
    result = check_runtime_header("agent-a", {"X-Runtime-Id": "agent-a"}, "/execute")
    assert result.allowed
    assert result.status_code == 200


def test_missing_header_is_rejected():
    result = check_runtime_header("agent-a", {}, "/execute")
    assert not result.allowed
    assert result.status_code == 409
    assert result.body["actual_runtime_id"] is None


def test_wrong_header_is_rejected_with_diagnostics():
    result = check_runtime_header("agent-a", {"X-Runtime-Id": "agent-b"}, "/execute")
    assert not result.allowed
    assert result.body["expected_runtime_id"] == "agent-a"
    assert result.body["actual_runtime_id"] == "agent-b"


def test_no_expected_id_skips_check():
    result = check_runtime_header(None, {}, "/execute")
    assert result.allowed
