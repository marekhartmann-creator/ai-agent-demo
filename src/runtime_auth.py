"""
Runtime authorization via request header check.

Demonstrates a pattern used to prevent one agent runtime instance from
accidentally routing commands into a different runtime instance (e.g. two
local agent servers bound to different projects on the same machine).

Every mutating request must carry a header naming which runtime instance it
is addressed to. If it doesn't match, the request is rejected with a 409
and a diagnostic payload -- never silently accepted or silently dropped.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AuthorizationResult:
    allowed: bool
    status_code: int
    body: dict


def check_runtime_header(
    expected_runtime_id: str | None,
    received_headers: dict[str, str],
    request_path: str,
) -> AuthorizationResult:
    """Fail-closed header check.

    expected_runtime_id is None only for a server explicitly configured to
    skip runtime binding (e.g. a single-tenant deployment). Any other
    mismatch -- missing header, wrong value -- is rejected.
    """
    if expected_runtime_id is None:
        return AuthorizationResult(True, 200, {"ok": True})

    actual = received_headers.get("X-Runtime-Id")
    if actual == expected_runtime_id:
        return AuthorizationResult(True, 200, {"ok": True})

    return AuthorizationResult(
        allowed=False,
        status_code=409,
        body={
            "ok": False,
            "error": "RuntimeRoutingConflict",
            "message": f"Runtime {actual!r} is not authorized for {expected_runtime_id!r}.",
            "expected_runtime_id": expected_runtime_id,
            "actual_runtime_id": actual,
            "diagnostic_request_path": request_path,
        },
    )
