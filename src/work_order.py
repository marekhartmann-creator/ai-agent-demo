"""
Work Order: tamper-evident, fail-closed authorization for agent-executed work.

A Work Order describes what an executing agent is allowed to touch (files,
operations) before any work happens. authorize_work_order() is a tri-state
gate:

  DENIED                          -- structural contradiction, never proceeds
  REVIEW_REQUIRED                 -- a precondition is unmet, needs a human/
                                      upstream check before it can proceed
  AUTHORIZED_FOR_ISOLATED_EXECUTION -- every precondition confirmed

Nothing defaults to "allowed". Any missing or contradictory input denies or
demands review -- it never silently proceeds. assert_within_scope() is the
runtime enforcement of the same contract: even an authorized worker cannot
touch a file outside its declared scope without raising.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

AUTHORIZATION_STATES = ("DENIED", "REVIEW_REQUIRED", "AUTHORIZED_FOR_ISOLATED_EXECUTION")


@dataclass(frozen=True, slots=True)
class WorkOrder:
    work_order_id: str
    objective: str
    scope: str
    allowed_files: tuple[str, ...]
    forbidden_files: tuple[str, ...]
    allowed_operations: tuple[str, ...]
    forbidden_operations: tuple[str, ...]
    stop_conditions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class WorkOrderScopeError(Exception):
    """Raised when an executor attempts an operation outside its Work Order's scope."""


@dataclass(frozen=True, slots=True)
class WorkOrderAuthorization:
    status: str
    reasons: tuple[str, ...]

    @property
    def authorized(self) -> bool:
        return self.status == "AUTHORIZED_FOR_ISOLATED_EXECUTION"

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status, "reasons": list(self.reasons)}


def authorize_work_order(
    work_order: WorkOrder,
    *,
    evidence_sufficient: bool,
    baseline_confirmed: bool,
    scope_explicitly_allowed: bool,
) -> WorkOrderAuthorization:
    """Fail-closed authorization gate.

    Structural problems (no allowed_files, operations that are both allowed
    and forbidden) -> DENIED, unconditionally.
    Missing preconditions that could still become true after review
    -> REVIEW_REQUIRED.
    Only when every precondition holds -> AUTHORIZED_FOR_ISOLATED_EXECUTION.
    """
    structural_reasons: list[str] = []
    if not work_order.allowed_files:
        structural_reasons.append("allowed_files is empty - nothing explicitly permitted")

    conflicting = set(work_order.allowed_operations) & set(work_order.forbidden_operations)
    if conflicting:
        structural_reasons.append(f"operations both allowed and forbidden: {sorted(conflicting)}")

    if structural_reasons:
        return WorkOrderAuthorization(status="DENIED", reasons=tuple(structural_reasons))

    review_reasons: list[str] = []
    if not evidence_sufficient:
        review_reasons.append("evidence_sufficient=False")
    if not baseline_confirmed:
        review_reasons.append("baseline_confirmed=False")
    if not scope_explicitly_allowed:
        review_reasons.append("scope_explicitly_allowed=False")

    if review_reasons:
        return WorkOrderAuthorization(status="REVIEW_REQUIRED", reasons=tuple(review_reasons))

    return WorkOrderAuthorization(status="AUTHORIZED_FOR_ISOLATED_EXECUTION", reasons=())


def _normalize(path: str) -> str:
    return path.replace("\\", "/")


def _path_within(path: str, allowed: str) -> bool:
    allowed = allowed.rstrip("/")
    return path == allowed or path.startswith(allowed + "/")


def assert_within_scope(work_order: WorkOrder, file_path: str) -> None:
    normalized = _normalize(file_path)

    for forbidden in work_order.forbidden_files:
        if _path_within(normalized, _normalize(forbidden)):
            raise WorkOrderScopeError(
                f"{file_path} is forbidden by work order {work_order.work_order_id}"
            )

    if work_order.allowed_files and not any(
        _path_within(normalized, _normalize(allowed)) for allowed in work_order.allowed_files
    ):
        raise WorkOrderScopeError(
            f"{file_path} is outside allowed_files for work order {work_order.work_order_id}"
        )
