---
purpose: "Keep built-in PDF splitting preparation off asyncio event loops"
status: "IN_PROGRESS"
priority: "P1"
created: "2026-12-24"
---

# Process-isolated PDF split preparation

Tracking: https://tasks.aiagentlbs.com/sg/browse/AIDE-402/.
No existing Docfold issue covers this event-loop regression (the original split
feature and input-validation issues cover different behavior).

Built-in splitting currently opens and scans PDFs and renders/JPEG-encodes pages
synchronously inside async functions. Concurrent requests can block their host's
health handler even though model calls are asynchronous.

Use a lazy, bounded process executor with one preparation child per Python host
process, using spawn on every platform. Children open their own PDF by filename
and return plain page data. Keep model calls, prompts, fallback/rate limits and
classification decisions in the caller's original event loop. No new dependency
or public configuration. Preserve native-document callbacks for custom classifiers.

Affected: src/docfold/split.py, tests/test_split.py, package version/changelog.
The synchronous cut_pages API is outside this async preparation change.

Tests first: a generated seven-page PDF with deliberately slow text preparation,
a concurrent 10 ms timer (maximum loop lag under 0.5 s), real spawned preparation
and a fake completion in the parent process. Assert identical page grouping and
model arguments, plus the custom native-document callback contract. Existing
split tests cover non-PDF/missing input, page limits, heuristics and fallbacks.
Run focused local tests under nice; unchanged full engine/type/lint and platform
matrices run in CI. No document binaries or private incident evidence in Git.

Edge cases: no types, oversized/empty/corrupt/missing PDF, no-vision models,
heuristic abstention, cancellation, child failure and subsequent pool recovery.
No paid model calls or production load run in this library test/release.


Validation: the timer regression failed before implementation (1.475 s).
The first isolated version exposed a cold parent-side PyMuPDF import; a fresh
Python subprocess regression now ensures the built-in path never imports it in
the caller. Further RED checks reproduced wrong page counts after text failure
and wrong relative-path resolution in a persistent child. All 31 focused tests
passed after the fixes, including propagation of dependency/executor setup errors
instead of inventing an unknown page count. External downstream-fixture evidence
stays in the owning task, outside this public repository. These library checks do
not constitute a web-service load acceptance.


Metadata preparation and each built-in classifier open the file independently in
the child. In particular, a heuristic-to-LLM chain re-opens it. This is accepted
for now to preserve the classifier contract without sharing native PDF handles;
optimize it only if measured preparation I/O warrants that extra lifecycle.
The missing-image guard uses an explicit exception and also runs under Python -O.
