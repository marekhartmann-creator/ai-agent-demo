# AI Agent Runtime — Safety Pattern Demo

A small, self-contained demonstration of five safety and reliability patterns
extracted from a larger multi-agent orchestration runtime I built to let
several AI coding agents (Claude, GPT, etc.) collaborate on the same
codebase without stepping on each other or on production systems.

This is not the production codebase — it's a simplified, standalone version
of five specific mechanisms, written to be readable end-to-end rather than
to reflect every internal detail of the real system. Each module is
independent, fully tested, and runnable on its own.

## Why these five

Letting an LLM-driven agent execute real commands against a real filesystem
raises a specific class of problem: the agent can be wrong, the orchestration
layer can be wrong, or a race between two agent sessions can put the system
in a state nobody explicitly authorized. Each module here is a different
answer to "how do we fail closed instead of failing open" when that happens.

### `src/runtime_auth.py` — runtime header check

When more than one instance of an agent runtime can be running locally (e.g.
bound to different projects), a stray or misdirected request must never be
silently accepted by the wrong instance. Every request carries a header
naming which runtime it's addressed to; a mismatch is rejected with a 409
and a diagnostic payload showing exactly what was expected vs. received.

### `src/work_order.py` — tamper-evident, fail-closed authorization

Before an agent touches any files, a `WorkOrder` declares exactly what it's
allowed to do: which files, which operations, what evidence must exist
first. `authorize_work_order()` is a tri-state gate —
`DENIED` / `REVIEW_REQUIRED` / `AUTHORIZED_FOR_ISOLATED_EXECUTION` — where a
structural contradiction (e.g. an operation that's both allowed and
forbidden) is denied outright, and any unmet precondition blocks execution
rather than defaulting to permissive. `assert_within_scope()` enforces the
same contract at runtime, so even an authorized worker can't drift outside
its declared file scope mid-task.

### `src/governance_gate.py` — evidence-based mutation gate

Commands must declare intent up front (`READ_ONLY` vs `MUTATION`) via a
leading marker, and a `READ_ONLY` command that actually contains a mutating
operation is rejected — declared intent has to match real behavior, not just
be trusted. A `MUTATION` command is only allowed once an evidence file on
disk proves every required precondition was independently confirmed *and*
hasn't expired. Stale evidence blocks execution exactly as hard as missing
evidence — there's no implicit "it was fine last time" carry-over.

### `src/guarded_execution.py` — guarded, isolated subprocess execution

Wraps an external agent/tool invocation with upfront validation (unknown
action, missing path, non-positive timeout — all raise before any process
is spawned) and correct cleanup on timeout. On Windows, killing just the
parent process handle can leave an orphaned child process tree running;
this uses `taskkill /T /F` against the whole process tree instead of a bare
`process.kill()`.

### `src/output_compactor.py` — output compaction

Turns a full command result (stdout/stderr/exit code) into a small,
budget-bounded report instead of pasting raw output into an LLM's context.
The full output is always saved to disk first as an artifact; the compact
report only references it by path. Extracted findings carry an explicit
confidence tier — `high` for a strong recognized pattern (e.g. a pytest
`FAILED` line, an unhandled Python traceback), `low` when nothing reliable
was found, in which case the report says `needs_more_context: true` instead
of fabricating a confidence level it doesn't have.

## Running the tests

```
pip install pytest
pytest tests/ -v
```

25 tests, all passing, no external dependencies beyond `pytest`.

## Structure

```
ai-agent-demo/
  src/
    runtime_auth.py
    work_order.py
    governance_gate.py
    guarded_execution.py
    output_compactor.py
  tests/
    test_runtime_auth.py
    test_work_order.py
    test_governance_gate.py
    test_guarded_execution.py
    test_output_compactor.py
```
