import pytest

from src.work_order import (
    WorkOrder,
    WorkOrderScopeError,
    assert_within_scope,
    authorize_work_order,
)


def _work_order(**overrides):
    defaults = dict(
        work_order_id="wo-1",
        objective="Fix flaky test",
        scope="tests/",
        allowed_files=("tests/test_foo.py",),
        forbidden_files=("src/secrets.py",),
        allowed_operations=("edit",),
        forbidden_operations=("delete",),
        stop_conditions=("test still fails after 3 attempts",),
    )
    defaults.update(overrides)
    return WorkOrder(**defaults)


def test_denied_when_no_allowed_files():
    wo = _work_order(allowed_files=())
    result = authorize_work_order(
        wo, evidence_sufficient=True, baseline_confirmed=True, scope_explicitly_allowed=True
    )
    assert result.status == "DENIED"


def test_denied_when_operation_both_allowed_and_forbidden():
    wo = _work_order(allowed_operations=("delete",), forbidden_operations=("delete",))
    result = authorize_work_order(
        wo, evidence_sufficient=True, baseline_confirmed=True, scope_explicitly_allowed=True
    )
    assert result.status == "DENIED"


def test_review_required_when_precondition_missing():
    wo = _work_order()
    result = authorize_work_order(
        wo, evidence_sufficient=False, baseline_confirmed=True, scope_explicitly_allowed=True
    )
    assert result.status == "REVIEW_REQUIRED"
    assert "evidence_sufficient=False" in result.reasons


def test_authorized_when_all_preconditions_hold():
    wo = _work_order()
    result = authorize_work_order(
        wo, evidence_sufficient=True, baseline_confirmed=True, scope_explicitly_allowed=True
    )
    assert result.status == "AUTHORIZED_FOR_ISOLATED_EXECUTION"
    assert result.authorized


def test_scope_check_blocks_forbidden_file():
    wo = _work_order()
    with pytest.raises(WorkOrderScopeError):
        assert_within_scope(wo, "src/secrets.py")


def test_scope_check_blocks_file_outside_allowed():
    wo = _work_order()
    with pytest.raises(WorkOrderScopeError):
        assert_within_scope(wo, "tests/test_other.py")


def test_scope_check_allows_declared_file():
    wo = _work_order()
    assert_within_scope(wo, "tests/test_foo.py")  # should not raise
