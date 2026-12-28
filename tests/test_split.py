"""docfold.split: one PDF holding several documents -> one page range per document."""

import hashlib
import json
import types

import pytest

pymupdf = pytest.importorskip("pymupdf")

from docfold import split as ds  # noqa: E402

TYPES = [
    "КС-2 (акт о приемке выполненных работ)",
    "КС-3 (справка о стоимости выполненных работ и затрат)",
]
KS2, KS3 = TYPES


def _pdf(path, pages):
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            # Helvetica has no Cyrillic glyphs; a built-in CJK font does.
            page.insert_text((72, 72), text, fontname="china-s")
    doc.save(path)
    return str(path)


def _answer(entries):
    content = json.dumps({"pages": entries}, ensure_ascii=False)
    message = types.SimpleNamespace(content=content)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])


def test_cut_pages_keeps_range_and_is_deterministic(tmp_path):
    src = _pdf(tmp_path / "a.pdf", [f"page {i}" for i in range(1, 7)])
    hashes = []
    for name in ("b.pdf", "c.pdf"):
        dst = tmp_path / name
        dst.write_bytes(open(src, "rb").read())
        assert ds.cut_pages(str(dst), "2-4") == 3
        hashes.append(hashlib.sha256(dst.read_bytes()).hexdigest())
        with pymupdf.open(dst) as doc:
            assert [p.get_text().strip() for p in doc] == ["page 2", "page 3", "page 4"]
    assert hashes[0] == hashes[1]
    with pytest.raises(ValueError):
        ds.cut_pages(str(tmp_path / "b.pdf"), "40-41")


def test_titles_split_documents_and_running_headers_do_not():
    # Labels as a free vision model returned them for a 26-page КС-2/КС-3 merge (noisy "new").
    labels = {
        1: {"title": "АКТ О ПРИЕМКЕ ВЫПОЛНЕННЫХ РАБОТ за Июнь 2021 г.", "new": True, "type": KS2},
        2: {"title": "Раздел 2. Система отопления", "new": False, "type": "other"},
        3: {"title": "ГРАНД-Смета 2020", "new": True, "type": "other"},
        4: {"title": "ГРАНД-Смета 2020", "new": True, "type": "other"},
        5: {"title": "Унифицированная форма № КС-2", "printed_page": 1, "new": True, "type": KS2},
        6: {"title": "ГРАНД-Смета 2020", "printed_page": 2, "new": True, "type": "other"},
        7: {"title": "СПРАВКА СТОИМОСТИ ВЫПОЛНЕННЫХ РАБОТ И ЗАТРАТ", "new": True, "type": KS3},
        8: {"title": "Спецификация № 1", "new": True, "type": "other"},
        9: {"title": "", "new": False, "type": "other"},
        10: {"title": "СПРАВКА СТОИМОСТИ ВЫПОЛНЕННЫХ РАБОТ И ЗАТРАТ", "new": False,
             "type": "other"},
    }
    docs = ds.group_pages(labels, 10, TYPES)
    assert [(d.type, d.pages) for d in docs] == [
        (KS2, "1-4"), (KS2, "5-6"), (KS3, "7-7"), ("other", "8-9"), (KS3, "10-10"),
    ]


def test_short_type_names_match_whole_words_only():
    labels = {
        1: {"title": "Счет на оплату № 5"},
        2: {"title": "УПД № 7"},
        3: {"title": "Контакты"},
        4: {"title": "Акт № 3"},
    }
    docs = ds.group_pages(labels, 4, ["Счет на оплату", "УПД", "Акт"])
    assert [(d.type, d.pages) for d in docs] == [
        ("Счет на оплату", "1-1"), ("УПД", "2-3"), ("Акт", "4-4"),
    ]


def test_title_naming_two_types_keeps_the_model_type():
    names = ["УПД (универсальный передаточный документ)", "Счет-фактура"]
    labels = {
        1: {"title": "УПД Счет-фактура № 179", "type": names[0], "new": True},
        2: {"title": "Счет-фактура № 5", "type": names[1], "new": True},
    }
    assert [d.type for d in ds.group_pages(labels, 2, names)] == names


async def test_llm_text_pages_go_in_one_call_scans_one_image_per_call(tmp_path):
    src = _pdf(tmp_path / "k.pdf", [
        "Унифицированная форма № КС-2 АКТ О ПРИЕМКЕ ВЫПОЛНЕННЫХ РАБОТ № 5",
        "продолжение таблицы работ строки 10-20 итого по акту за отчетный период",
        "",  # a scanned page: no text layer
    ])
    calls = []

    async def fake_completion(**kwargs):
        parts = kwargs["messages"][1]["content"][1:]
        calls.append(([p["type"] for p in parts], kwargs["model"], kwargs.get("api_key")))
        if parts[-1]["type"] == "image_url":
            return _answer([{"page": 3, "title": "Справка о стоимости выполненных работ и затрат",
                             "new": True}])
        return _answer([
            {"page": 1, "title": "АКТ О ПРИЕМКЕ ВЫПОЛНЕННЫХ РАБОТ № 5", "new": True,
             "type": "other"},
            {"page": 2, "title": "", "new": False, "type": "other"},
        ])

    llm = ds.LLMPageClassifier(models=[{"model": "vendor/vl", "api_key": "k"}],
                               acompletion=fake_completion)
    result = await ds.split_document(src, TYPES, [llm])
    assert result.method == "llm" and result.pages == 3
    assert [(d.type, d.pages) for d in result.documents] == [(KS2, "1-2"), (KS3, "3-3")]
    assert sorted(c[0] for c in calls) == [["text", "image_url"], ["text", "text"]]
    assert {(c[1], c[2]) for c in calls} == {("vendor/vl", "k")}
    assert result.to_dict()["documents"][0] == {"type": KS2, "start": 1, "end": 2, "pages": "1-2"}


async def test_llm_fallback_chain_moves_to_the_next_model(tmp_path):
    src = _pdf(tmp_path / "k.pdf", ["", ""])  # two scanned pages
    used = []

    async def fake_completion(**kwargs):
        used.append(kwargs["model"])
        if kwargs["model"] == "first/vl":
            raise RuntimeError("provider down")
        page = int(kwargs["messages"][1]["content"][1]["text"].split()[2])
        return _answer([{"page": page, "title": f"Акт № {page}", "new": True}])

    llm = ds.LLMPageClassifier(
        models=["text/only-model", "first/vl", "second/vl"],
        vision=lambda m: m != "text/only-model",
        acompletion=fake_completion,
    )
    result = await ds.split_document(src, ["Акт"], [llm])
    assert result.method == "llm"
    assert [d.pages for d in result.documents] == ["1-1", "2-2"]
    assert "text/only-model" not in used  # a scan never goes to a text-only model
    assert used.count("first/vl") == 2 and used.count("second/vl") == 2


async def test_rate_limited_model_is_retried_before_falling_back(tmp_path):
    src = _pdf(tmp_path / "k.pdf", ["", ""])
    attempts = []

    async def flaky(**kwargs):
        attempts.append(kwargs["model"])
        if len(attempts) == 1:
            raise RuntimeError("429 Too Many Requests")
        page = int(kwargs["messages"][1]["content"][1]["text"].split()[2])
        return _answer([{"page": page, "title": f"Акт № {page}", "new": True}])

    llm = ds.LLMPageClassifier(models=["a/vl", "b/vl"], acompletion=flaky, rate_limit_wait=0,
                               concurrency=1)
    result = await ds.split_document(src, ["Акт"], [llm])
    assert result.method == "llm" and attempts.count("b/vl") == 0


async def test_heuristic_splits_a_text_pdf_without_a_model(tmp_path):
    src = _pdf(tmp_path / "k.pdf", [
        "ООО Ромашка БИК 044525104 Счет на оплату № 134 от 01 октября 2025 г. Поставщик",
        "Акт сдачи-приемки оказанных услуг № 2 от 30 декабря 2025 г. Заказчик и Исполнитель",
        "УПД Счет-фактура № 179 от 30.12.2025 Продавец ООО Ромашка Адрес Ростов",
        "Всего к оплате 228 800,00 Руководитель организации Подпись Основания передачи",
        "Форма по ОКУД 0322005 Унифицированная форма акт за июнь 2021 года объект",
    ])
    names = ["Счет на оплату", "Акт (акт выполненных работ)", "УПД", "Счет-фактура", "КС-2"]
    result = await ds.split_document(src, names, [ds.TextPageClassifier()])
    assert result.method == "heuristic"
    assert [(d.type, d.pages) for d in result.documents] == [
        ("Счет на оплату", "1-1"), ("Акт (акт выполненных работ)", "2-2"),
        ("УПД", "3-4"), ("КС-2", "5-5"),
    ]


async def test_heuristic_abstains_on_scans_and_the_chain_falls_through(tmp_path):
    src = _pdf(tmp_path / "k.pdf", ["Акт № 1 от 01.01.2026 оказанных услуг по договору", ""])

    async def fake_completion(**kwargs):
        page = int(kwargs["messages"][1]["content"][1]["text"].split()[2])
        return _answer([{"page": page, "title": f"Акт № {page}", "new": True}])

    chain = [ds.TextPageClassifier(), ds.LLMPageClassifier(models=["a/vl"],
                                                           acompletion=fake_completion)]
    result = await ds.split_document(src, ["Акт"], chain)
    assert result.method == "llm"
    assert [d.pages for d in result.documents] == ["1-1", "2-2"]


async def test_single_page_no_types_and_failures_read_the_file_whole(tmp_path):
    one = _pdf(tmp_path / "one.pdf", ["only page"])
    two = _pdf(tmp_path / "two.pdf", ["", ""])

    async def broken(**kwargs):
        raise RuntimeError("provider down")

    vl = [ds.LLMPageClassifier(models=["a/vl"], acompletion=broken)]
    one_failed = await ds.split_document(one, TYPES, vl)
    assert one_failed.method == "fallback" and one_failed.documents[0].type is None
    assert (await ds.split_document(two, [], vl)).method == "single"
    assert (await ds.split_document(str(tmp_path / "missing.pdf"), TYPES, vl)).method == "single"
    failed = await ds.split_document(two, TYPES, vl)
    assert failed.method == "fallback" and "provider down" in (failed.error or "")
    assert failed.to_dict()["documents"] == [{"type": None, "start": 1, "end": 2, "pages": "1-2"}]
    text_only = [ds.LLMPageClassifier(models=["t/only"], vision=lambda m: False,
                                      acompletion=broken)]
    assert (await ds.split_document(two, TYPES, text_only)).method == "no_vision"
    assert (await ds.split_document(two, TYPES, vl, max_pages=1)).method == "too_long"


async def test_a_single_page_is_typed_or_left_untyped(tmp_path):
    # A one-page file is classified too, so a caller can skip it for tables of other types.
    ks3 = _pdf(tmp_path / "ks3.pdf", ["x"])
    letter = _pdf(tmp_path / "letter.pdf", ["y"])

    def answer(title):
        async def completion(**kwargs):
            return _answer([{"page": 1, "title": title, "new": True}])
        return [ds.LLMPageClassifier(models=["a/vl"], acompletion=completion)]

    title = "СПРАВКА О СТОИМОСТИ ВЫПОЛНЕННЫХ РАБОТ КС-3"
    typed = await ds.split_document(ks3, TYPES, answer(title))
    assert typed.method == "llm"
    assert [(d.type, d.pages) for d in typed.documents] == [(KS3, "1-1")]
    other = await ds.split_document(letter, TYPES, answer("Письмо"))
    assert other.method == "llm"
    assert [(d.type, d.pages) for d in other.documents] == [(None, "1-1")]


@pytest.mark.parametrize(
    ("head", "kind"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\0" * 32, "PNG"),
        (b"\xff\xd8\xff\xe0" + b"\0" * 32, "JPEG"),
        (b"PK\x03\x04" + b"\0" * 32, "ZIP"),
        (b"plain text, no header", "unknown"),
        (b"", "empty"),
    ],
)
async def test_non_pdf_input_is_rejected_before_pymupdf_opens_it(tmp_path, monkeypatch, head, kind):
    # Named .pdf on purpose: detection is by magic bytes, not by extension.
    path = tmp_path / "upload.pdf"
    path.write_bytes(head)

    def must_not_open(*args, **kwargs):
        raise AssertionError("pymupdf.open called on a non-PDF")

    monkeypatch.setattr(pymupdf, "open", must_not_open)
    with pytest.raises(ValueError, match=f"not a PDF.*{kind}"):
        ds.cut_pages(str(path), "1")
    with pytest.raises(ValueError, match=f"not a PDF.*{kind}"):
        await ds.split_document(str(path), TYPES, [])
    assert path.read_bytes() == head


async def test_pdf_header_after_leading_bytes_is_still_a_pdf(tmp_path):
    src = _pdf(tmp_path / "a.pdf", ["one", "two"])
    for pad in (b"\r\n", b"\0" * 1023):  # readers allow the header to start in the first 1 KiB
        padded = tmp_path / "padded.bin"
        padded.write_bytes(pad + open(src, "rb").read())
        assert ds.cut_pages(str(padded), "1") == 1


async def test_text_starting_with_bm_is_not_called_a_bmp(tmp_path):
    path = tmp_path / "notes.pdf"
    path.write_bytes(b"BMW invoice, plain text")
    with pytest.raises(ValueError, match="not a PDF.*unknown"):
        ds.cut_pages(str(path), "1")


def _slow_pdf_text():
    """The same deterministic expensive preparation in the parent and spawned child."""
    import time

    original = ds._page_text

    def slow(page):
        time.sleep(0.15)
        return original(page)

    ds._page_text = slow


async def test_seven_page_preparation_does_not_block_loop_or_move_model_calls(
    tmp_path, monkeypatch,
):
    import asyncio
    import contextlib
    import multiprocessing
    import os
    import time
    from concurrent.futures import ProcessPoolExecutor

    src = _pdf(tmp_path / "seven.pdf", [""] * 7)
    original = ds._page_text

    def slow(page):
        time.sleep(0.15)
        return original(page)

    monkeypatch.setattr(ds, "_page_text", slow)
    pool = ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn"), initializer=_slow_pdf_text,
    )
    monkeypatch.setattr(ds, "_pdf_executor", lambda: pool, raising=False)
    parent = os.getpid()
    calls = []
    lags = []

    async def completion(**kwargs):
        assert os.getpid() == parent
        assert kwargs["model"] == "test/vision" and kwargs["temperature"] == 0
        page = int(kwargs["messages"][1]["content"][1]["text"].split()[2])
        calls.append(page)
        await asyncio.sleep(0)
        return _answer([{"page": page, "title": f"Invoice {page}", "type": "Invoice", "new": True}])

    async def timer():
        while True:
            started = time.monotonic()
            await asyncio.sleep(0.01)
            lags.append(time.monotonic() - started - 0.01)

    clock = asyncio.create_task(timer())
    await asyncio.sleep(0)
    try:
        result = await ds.split_document(
            src, ["Invoice"], [ds.LLMPageClassifier(["test/vision"], acompletion=completion)],
        )
        await asyncio.sleep(0.02)
    finally:
        clock.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await clock
        pool.shutdown()
    assert lags and max(lags) < 0.5, f"event loop blocked for {max(lags):.3f}s"
    assert result.pages == 7 and result.method == "llm"
    assert sorted(calls) == list(range(1, 8))
    assert [d.pages for d in result.documents] == [f"{n}-{n}" for n in range(1, 8)]


async def test_custom_classifier_still_receives_a_native_document(tmp_path):
    class Custom:
        name = "custom"

        async def label(self, doc, types):
            assert isinstance(doc, pymupdf.Document)
            return {1: {"page": 1, "title": "Invoice", "type": types[0], "new": True}}

    src = _pdf(tmp_path / "custom.pdf", ["Invoice No. 1"])
    result = await ds.split_document(src, ["Invoice"], [Custom()])
    assert result.method == "custom" and result.documents[0].type == "Invoice"


async def test_prepared_model_payload_matches_native_document_contract(tmp_path):
    src = _pdf(tmp_path / "mixed.pdf", [
        "Invoice No. 1 with a sufficiently long text layer for a batch", "",
    ])
    calls = []

    async def completion(**kwargs):
        calls.append(kwargs)
        page = int(kwargs["messages"][1]["content"][1]["text"].split()[2])
        return _answer([{"page": page, "title": f"Invoice {page}", "type": "Invoice", "new": True}])

    classifier = ds.LLMPageClassifier(["test/vision"], acompletion=completion)
    with pymupdf.open(src) as doc:
        await classifier.label(doc, ["Invoice"])
    native = calls[:]
    calls.clear()
    result = await ds.split_document(src, ["Invoice"], [classifier])
    assert calls == native
    assert result.pages == 2 and result.method == "llm"


def _abort_pdf_child():
    import os

    os._exit(17)


async def test_failed_preparation_child_is_not_replayed_and_next_request_recovers(
    tmp_path, monkeypatch,
):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool

    src = _pdf(tmp_path / "valid.pdf", ["one", "two"])
    previous = ds._PDF_POOL
    broken = ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn"),
        initializer=_abort_pdf_child,
    )
    monkeypatch.setattr(ds, "_PDF_POOL", broken)
    try:
        # Unknown page count must not turn a valid multi-page file into a one-page fallback.
        with pytest.raises(BrokenProcessPool):
            await ds.split_document(src, [], [])
        assert ds._PDF_POOL is None
        result = await ds.split_document(src, [], [])
        assert result.pages == 2 and result.method == "single"
    finally:
        if ds._PDF_POOL is not None and ds._PDF_POOL is not previous:
            ds._PDF_POOL.shutdown()
        broken.shutdown()
        ds._PDF_POOL = previous


def _crash_on_pdf_text():
    ds._page_text = lambda page: _abort_pdf_child()


async def test_worker_crash_after_metadata_stops_classification(tmp_path, monkeypatch):
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool

    def pool_with_crashing_reader(**kwargs):
        return ProcessPoolExecutor(initializer=_crash_on_pdf_text, **kwargs)

    src = _pdf(tmp_path / "valid.pdf", ["one", "two"])
    monkeypatch.setattr(ds, "_PDF_POOL", None)
    monkeypatch.setattr(ds, "ProcessPoolExecutor", pool_with_crashing_reader)
    with pytest.raises(BrokenProcessPool):
        await ds.split_document(src, ["Invoice"], [ds.TextPageClassifier()])
    assert ds._PDF_POOL is None


def _fail_pdf_text():
    def fail(page):
        raise ValueError("synthetic text extraction failed")

    ds._page_text = fail


async def test_text_preparation_failure_preserves_known_page_count(tmp_path, monkeypatch):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    src = _pdf(tmp_path / "valid.pdf", ["one", "two"])
    with ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn"), initializer=_fail_pdf_text,
    ) as pool:
        monkeypatch.setattr(ds, "_pdf_executor", lambda: pool)
        result = await ds.split_document(src, ["Invoice"], [ds.TextPageClassifier()])
    assert result.pages == 2 and result.method == "fallback"
    assert result.documents[0].pages == "1-2"
    assert result.error and "synthetic text extraction failed" in result.error


async def test_persistent_preparation_process_uses_the_callers_current_directory(
    tmp_path, monkeypatch,
):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _pdf(first / "same.pdf", ["one"])
    _pdf(second / "same.pdf", ["one", "two"])
    with ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn"),
    ) as pool:
        monkeypatch.setattr(ds, "_pdf_executor", lambda: pool)
        monkeypatch.chdir(first)
        assert (await ds.split_document("same.pdf", [], [])).pages == 1
        monkeypatch.chdir(second)
        assert (await ds.split_document("same.pdf", [], [])).pages == 2


def test_unguarded_script_splits_pdf_twice_and_warns_once(tmp_path):
    import subprocess
    import sys

    src = _pdf(tmp_path / "merged.pdf", ["Invoice No. 1", "Act No. 2"])
    script = tmp_path / "unguarded.py"
    script.write_text(
        "import asyncio, sys\n"
        "from docfold.split import TextPageClassifier, split_document\n"
        "for _ in range(2):\n"
        "    result = asyncio.run(split_document(sys.argv[1], ['Invoice', 'Act'],\n"
        "                                        [TextPageClassifier(min_text_chars=1)]))\n"
        "    print(result.method, [(d.type, d.pages) for d in result.documents])\n"
    )
    run = subprocess.run(
        [sys.executable, str(script), src], capture_output=True, text=True, timeout=30,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines() == ["heuristic [('Invoice', '1-1'), ('Act', '2-2')]"] * 2
    assert run.stderr.count("PDF process pool") == 1


def test_first_split_imports_pdf_library_only_in_the_preparation_child(tmp_path):
    import os
    import subprocess
    import sys

    src = _pdf(tmp_path / "cold.pdf", ["one", "two"])
    script = tmp_path / "cold_split.py"
    script.write_text(
        "import asyncio, sys\n"
        "from docfold.split import split_document\n"
        "async def main():\n"
        "    assert 'pymupdf' not in sys.modules\n"
        "    result = await split_document(sys.argv[1], [], [])\n"
        "    assert result.pages == 2\n"
        "    assert 'pymupdf' not in sys.modules\n"
        "if __name__ == '__main__':\n"
        "    asyncio.run(main())\n"
    )
    subprocess.run(
        [sys.executable, str(script), src], env=os.environ.copy(), check=True, timeout=30,
    )


@pytest.mark.parametrize("error", [ModuleNotFoundError("missing PDF dependency"),
                                   RuntimeError("executor startup failed")])
async def test_preparation_environment_failure_never_invents_page_count(
    tmp_path, monkeypatch, error,
):
    src = _pdf(tmp_path / "valid.pdf", ["one", "two"])

    async def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr(ds, "_prepare_pdf", unavailable)
    with pytest.raises(type(error), match=str(error)):
        await ds.split_document(src, [], [])


async def test_unreadable_pdf_keeps_the_existing_whole_file_fallback(tmp_path):
    path = tmp_path / "damaged.pdf"
    path.write_bytes(b"%PDF-1.7\nthis is not a readable PDF")
    result = await ds.split_document(str(path), ["Invoice"], [])
    assert result.pages == 1 and result.method == "single"


@pytest.mark.parametrize("change", ["missing", "invalid"])
async def test_second_open_failure_keeps_known_range_and_reports_fallback(
    tmp_path, monkeypatch, change,
):
    from pathlib import Path

    src = _pdf(tmp_path / "changing.pdf", ["one", "two"])
    prepare = ds._prepare_pdf
    calls = []

    async def disappear_after_metadata(*args, **kwargs):
        doc = await prepare(*args, **kwargs)
        if kwargs.get("read_pages") is False:
            if change == "missing":
                Path(src).unlink()
            else:
                Path(src).write_bytes(b"%PDF-1.7\nnot readable")
        return doc

    async def completion(**kwargs):
        calls.append(kwargs)
        raise AssertionError("no model call after preparation failure")

    monkeypatch.setattr(ds, "_prepare_pdf", disappear_after_metadata)
    result = await ds.split_document(
        src, ["Invoice"], [ds.LLMPageClassifier(["test/vision"], acompletion=completion)],
    )
    assert result.pages == 2 and result.method == "fallback"
    assert result.documents[0].pages == "1-2" and result.error
    assert calls == []


def test_missing_prepared_image_raises_an_explicit_error():
    classifier = ds.LLMPageClassifier(["test/vision"])
    with pytest.raises(ValueError, match="Missing prepared page image"):
        classifier._page_part(ds._PreparedPage(""), 1, False)
