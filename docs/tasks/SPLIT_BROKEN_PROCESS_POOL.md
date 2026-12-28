---
purpose: "Keep PDF splitting usable when a spawned worker cannot start"
status: "IN_PROGRESS"
created: "2026-12-28"
---

# Recover from PDF worker startup failures

[DOCFOLD-35](https://tasks.aiagentlbs.com/sg/browse/DOCFOLD-35/)

## Problem

Since 0.11.1, a spawned worker can re-import an unguarded script and try to
start another worker during startup. The caller gets `BrokenProcessPool`
before it knows the PDF page count. The same script worked in 0.11.0.
The same exception can mean a native PDF read crashed the worker. Replaying
that read in a thread could crash the caller.

## Proposed Solution

Probe each new single-worker pool with `os.getpid` before submitting a PDF.
Keep the startup wait off the event loop. If the probe fails with
`BrokenProcessPool`, shut down the pool, warn once through the module logger
and use serialized `asyncio.to_thread` reads for the rest of the process.

After a successful probe, a broken pool during metadata or page preparation
fails the request without replay. Retire that pool so a later request can
start and probe a fresh one. This preserves the isolation in
[PR #52](NONBLOCKING_SPLIT_PREPARATION.md).

## Affected Files

- `src/docfold/split.py` handles recovery for metadata and page preparation.
- `tests/test_split.py` covers an unguarded script and a failed worker.
- `README.md` shows how to guard the entry point.

## Test Plan

### Unit / Functional Tests

- Check that a worker crash propagates without replay and the next request succeeds.
- Check that a crash while preparing pages stops the classifier chain.
- Keep the existing event-loop, cold import and classifier contract checks.

### Integration / E2E Tests

- Run two splits from an unguarded script against a generated PDF.
  Check the document ranges and a single warning.
- Run the guarded split check with generated samples, including cancellation.

### Test Commands

```bash
nice -n 10 env PYTHONPATH=src python -m pytest -q tests/test_split.py
nice -n 10 env PYTHONPATH=src python .agents/skills/verify/split_check.py "$S/in"
```

## Edge Cases

Concurrent requests must share one probe. Preserve ordinary setup,
dependency and PDF errors. Keep model calls on the caller's event loop.

## Out of Scope

Public API changes, new dependencies and changes to custom classifiers.
