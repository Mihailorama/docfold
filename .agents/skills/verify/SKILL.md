---
name: verify
description: Check a change in docfold (document-to-structured-data library, CLI and MCP server) end to end before calling it done - lint, type-check and test the changed files, run the CLI or API on generated sample documents, try to break it with scanned, huge, encrypted and malformed input, report what ran. Use after any code change in this repo, before opening or merging a PR, and when asked to verify, check or test a change.
---

# Verify a change in docfold

Done means: every step below ran on this change and the report lists its output. A step that cannot run is
reported with its error (last 30 lines), never skipped silently. No paid engine or model calls and no private
client documents (КС scans and the like) while verifying: generated samples only.
Standard: shipitfold `standards/verify/README.md` (Plane SDLC-86).

`S` below is any scratch directory outside the repo. The repo keeps no binary fixtures, so step 2 generates them.

## 1. Build

The devserver CPU is shared: changed files only, `nice -n 10`. CI runs the full suite on 3.10 to 3.12.

```bash
nice -n 10 .venv/bin/ruff check <changed .py files>
nice -n 10 .venv/bin/mypy <changed files under src/>
nice -n 10 .venv/bin/python -m pytest -q <tests of the changed modules>   # e.g. tests/test_split.py, tests/engines/test_<engine>.py
```

The venv has no pip. A missing optional engine dependency is a test skip, not a pass: say which engine was skipped.

## 2. Make sample documents

```bash
.venv/bin/python -I .agents/skills/verify/make_samples.py $S/in
```

This writes `text.pdf` (4 titled pages: Invoice 1-2, Act 3, UPD 4, with non-ASCII text), `scan.pdf` (the same
pages as images, no text layer), `encrypted.pdf`, `empty.pdf`, `corrupt.pdf`, `fake.pdf` (ZIP bytes), `big.pdf`
(400 pages), `odd.txt` (Arabic, Hebrew, CJK, emoji) and `cp1251.txt`.

## 3. Use it like a user

| Area | Do | Correct result |
|---|---|---|
| CLI convert | `docfold convert $S/in/text.pdf -e pymupdf -f markdown` (then `json`, `html`, `text`) | markdown/text: the 4 page texts with `Ünïcödé café` intact. json: `{"pages": [{"page": 1, "text": ...}, ...]}`. html: `<div class='page' data-page='1'>` per page |
| Auto engine | `docfold convert $S/in/text.pdf` and `docfold convert $S/in/scan.pdf` | text without `-e`. The scan gets OCR text (liteparse) that includes `Invoice No. 1` |
| Engine list | `docfold engines` and `docfold doctor` | a changed engine is listed with the right formats and its `YES` or `no` status matches its installed deps |
| Changed engine | `docfold convert $S/in/<supported sample> -e <engine> -f json` | non-empty output. If the engine needs a GPU, a model download or a paid key, report "not verified" with the reason |
| Split (`docfold.split`) | `nice -n 10 .venv/bin/python .agents/skills/verify/split_check.py $S/in` | `text.pdf` gives `method: heuristic` with Invoice 1-2, Act 3, UPD 4. Max loop lag stays well under 0.5 s. Repeat, 5 concurrent runs and the run after a cancel all print `True` |
| MCP server | `nice -n 10 .venv/bin/python -m pytest -q tests/test_mcp_server.py` | passes. Without the `mcp` extra (`docfold doctor` says `mcp extra: NOT installed`) most tests skip: report it as not verified, CI installs the extra |
| Python API | `asyncio.run(EngineRouter([PyMuPDFEngine()]).process("$S/in/text.pdf"))` as in README, with the changed engine in the list | `engine_name pymupdf`, `format markdown`, `pages 4`, content starts with `Invoice No. 1` |

A script that calls `split_document` must use `if __name__ == "__main__":`. Since 0.11.1 preparation runs in a
spawned process, and without the guard it fails with `BrokenProcessPool` (DOCFOLD-35).

## 4. Try to break it

- Scanned PDF (`scan.pdf`): a text-layer engine (`-e pymupdf`) returns empty page texts, which is expected. The
  auto engine must OCR it. Split must abstain with `no_text`, not mislabel.
- Huge file (`big.pdf`, 400 pages): convert finishes. Split returns `too_long` (limit `MAX_SPLIT_PAGES`).
- Encrypted, empty, corrupt PDF: convert exits 1 and names each engine's error. Split returns one untyped
  document (`single` or `fallback`). `empty.pdf` and `fake.pdf` raise `ValueError` naming the detected type.
- Odd encodings (`odd.txt`, `cp1251.txt`): `.txt` has no engine today, so convert exits 1 with `No available
  engine supports '.txt'`. A change that adds text input must keep the CP1251 text readable.
- A failing parser backend: `split_check.py` feeds a classifier that raises, and the result must be
  `method: fallback` with the error text. For an engine, run it with its dependency or key absent: it must show
  `no` in `docfold engines` and the router must fall through to the next engine.
- Missing file and unknown engine (`-e nosuch`): exit 1 with a clear message.
- The same document twice and concurrently: identical output.
- Cancel halfway (the split script does this), then retry: the next run succeeds.

## 5. Report

```
Verified: <step> - <command> -> <key output line>
Not verified: <step> - <why>
Broken: <what failed, how to reproduce>
```

Put the report in the PR description. A defect you find goes to Plane DOCFOLD (Backlog, assigned to Mike) and
the report links it.
