from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RuntimeSettings
from app.services import rag_embeddings, rag_parser
from app.services.rag_db import EMBEDDING_DIM, RagDatabase, detect_has_table
from app.services.rag_embeddings import (
    DEFAULT_DIMS,
    DEFAULT_MAX_RPD,
    DEFAULT_MAX_TPM,
    _TokenBucketLimiter,
    compute_query_hash,
    embed_documents,
    embed_pending_chunks,
    embed_query,
    normalize_query_for_cache,
)
from app.services.rag_parser import (
    clean_markdown_page,
    parse_pdf_to_chunks_v2,
    split_markdown_table,
)
from scripts import ingest_filmtec_rag


def _fake_vec(seed: float = 0.1, dims: int = EMBEDDING_DIM) -> list[float]:
    vec = [0.0] * dims
    vec[0] = 1.0
    vec[1] = seed
    return vec


def _make_pdf_bytes(pages: list[str], *, draw_table_rows: list[list[str]] | None = None) -> bytes:
    doc = pymupdf.open()
    for idx, text in enumerate(pages):
        page = doc.new_page()
        y = 60.0
        for line in text.splitlines():
            page.insert_text((50, y), line, fontsize=10)
            y += 14.0
        if idx == 0 and draw_table_rows:
            x0, top = 50.0, y + 10.0
            col_widths = [140.0, 120.0, 120.0]
            row_h = 20.0
            total_w = sum(col_widths)
            total_h = row_h * len(draw_table_rows)
            # Draw explicit grid lines so pymupdf4llm extracts a Markdown table
            for r_i, row in enumerate(draw_table_rows):
                ry = top + r_i * row_h
                page.draw_line((x0, ry), (x0 + total_w, ry))
                cx = x0
                for c_i, cell in enumerate(row):
                    page.insert_text((cx + 4, ry + 14), cell, fontsize=9)
                    cx += col_widths[c_i]
            page.draw_line((x0, top + total_h), (x0 + total_w, top + total_h))
            cx = x0
            page.draw_line((cx, top), (cx, top + total_h))
            for w in col_widths:
                cx += w
                page.draw_line((cx, top), (cx, top + total_h))
    data = doc.tobytes()
    doc.close()
    return data


def test_split_markdown_table_repeats_header_and_separator() -> None:
    header = "| Element | Active Area (ft2) | Flow (gpd) | Max Pressure (bar) |"
    separator = "| --- | --- | --- | --- |"
    rows = [
        f"| BW30-MODEL-{i:02d} | {380 + i} | {9500 + i * 50} | {41 + (i % 3)} |"
        for i in range(1, 25)
    ]
    table_lines = [header, separator, *rows]

    pieces = split_markdown_table(table_lines, max_chars=300)
    assert len(pieces) >= 4

    collected_data_rows: list[str] = []
    for piece in pieces:
        lines = piece.splitlines()
        assert lines[0] == header
        assert lines[1] == separator
        assert len(lines) >= 3
        assert detect_has_table(piece) is True
        collected_data_rows.extend(lines[2:])

    assert collected_data_rows == rows


def test_clean_markdown_page_strips_dupont_boilerplate() -> None:
    raw = (
        "# **Operating Limits**\n\n"
        "| Parameter | Limit |\n"
        "| --- | --- |\n"
        "| Max Pressure | 600 psi (41 bar) |\n\n"
        "Page 21 of 211\n"
        "**Form No. 45-D01504-en, Rev. 17** October 2024\n"
        "FilmTec™ Reverse Osmosis Membranes\n"
        "Technical Manual\n"
        "**Have a question? Contact us at:** **<u>dupont.com/water/contact-us</u>**\n"
        "All information set forth herein is for informational purposes only.\n"
        "NO WARRANTIES ARE GIVEN; ALL IMPLIED WARRANTIES ARE EXCLUDED.\n"
    )
    cleaned = clean_markdown_page(raw)
    assert "Max Pressure" in cleaned
    assert "600 psi (41 bar)" in cleaned
    assert "Page 21 of 211" not in cleaned
    assert "Form No. 45-D01504-en" not in cleaned
    assert "Have a question?" not in cleaned
    assert "NO WARRANTIES" not in cleaned


def test_parse_pdf_to_chunks_v2_splits_large_tables_and_extracts_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Real PyMuPDF PDF with drawn grid table + metadata extraction
    pdf_bytes = _make_pdf_bytes(
        [
            "1.1 Membrane Comparison\n"
            "Compare SW30HRLE-400 and BW30-400-FR elements.\n"
            "Coupler Part No. 151705 with 3-912 EPR O-rings.\n"
            "Page 1 of 1\n"
            "Form No. 45-D99999-en, Rev. 1",
        ],
        draw_table_rows=[
            ["Element", "Max Pressure", "Flow"],
            ["SW30HRLE-400", "1200 psi (83 bar)", "7500 gpd"],
            ["BW30-400-FR", "600 psi (41 bar)", "10500 gpd"],
        ],
    )
    pdf_path = tmp_path / "custom_elements.pdf"
    pdf_path.write_bytes(pdf_bytes)

    doc_meta, chunks = parse_pdf_to_chunks_v2(
        pdf_path,
        doc_id="CUSTOM-01",
        doc_title="Custom Element Manual",
        form_no="CUSTOM-01",
        revision="Rev. 1",
        source_type="custom",
        filename="custom_elements.pdf",
    )
    assert doc_meta["doc_id"] == "CUSTOM-01"
    assert doc_meta["total_pages"] == 1
    assert len(doc_meta["sha256"]) == 64
    assert "SW30HRLE-400" in doc_meta["membrane_models"]
    assert "BW30-400-FR" in doc_meta["membrane_models"]
    assert "151705" in doc_meta["part_numbers"]
    assert "3-912" in doc_meta["part_numbers"]
    assert len(chunks) >= 1
    assert any(c["has_table"] for c in chunks)
    assert all("Page 1 of 1" not in c["content"] for c in chunks)

    # Verify RagDatabase integration works cleanly
    db = RagDatabase(tmp_path / "rag.db")
    upsert_res = db.upsert_document(doc_meta, chunks)
    assert upsert_res["total_chunks"] == len(chunks)

    # Verify large Markdown table from pymupdf4llm splits across chunks keeping header+sep
    big_rows = "\n".join(
        f"| BW30-ROW-{i:02d} | 400 ft2 (37 m2) | {10000 + i * 100} gpd | 600 psi (41 bar) |"
        for i in range(1, 35)
    )
    fake_md = (
        "## **1.2 Large Element Spec Table**\n\n"
        "| Element | Area | Permeate Flow | Max Pressure |\n"
        "| --- | --- | --- | --- |\n"
        f"{big_rows}\n\n"
        "Page 1 of 1\n"
    )
    monkeypatch.setattr(
        rag_parser.pymupdf4llm,
        "to_markdown",
        lambda *args, **kwargs: [{"metadata": {"page_number": 1}, "text": fake_md}],
    )
    _, split_chunks = parse_pdf_to_chunks_v2(
        pdf_bytes,
        doc_id="LARGE-TBL-01",
        doc_title="Large Table Doc",
        source_type="custom",
    )
    table_chunks = [c for c in split_chunks if c["has_table"]]
    assert len(table_chunks) >= 2
    for tc in table_chunks:
        lines = tc["content"].splitlines()
        assert lines[0] == "| Element | Area | Permeate Flow | Max Pressure |"
        assert lines[1] == "| --- | --- | --- | --- |"


def test_parse_pdf_to_chunks_v2_preserves_bw30_pds_canonical_sections() -> None:
    pds_bytes = _make_pdf_bytes(
        [
            "Product Data Sheet\nTypical Properties 99.6% rejection\nCoupler 313198 O-ring 151705",
            "Suggested Operating Conditions\n600 psi (41 bar)\nAll information set forth herein is for informational purposes only.",
        ],
        draw_table_rows=[
            ["Product", "Active Area", "Salt Rejection"],
            ["BW30 PRO-400", "400 (37)", "99.6%"],
        ],
    )
    doc_meta, chunks = parse_pdf_to_chunks_v2(
        pds_bytes,
        doc_id="45-D03742-en",
        doc_title="FilmTec™ BW30 PRO-400 Element Product Data Sheet",
        form_no="45-D03742-en",
        revision="Rev. 4 (Nov 2024)",
        source_type="builtin",
    )
    assert len(chunks) == 3
    assert [c["section"] for c in chunks] == [
        "Product Overview & Typical Properties",
        "Element Dimensions & Spare Parts",
        "Suggested Operating Conditions & Limiting Guidelines",
    ]
    joined = "\n".join(c["content"] for c in chunks)
    for token in ("313198", "151705", "99.6%", "41 bar", "600 psi", "Free Chlorine Tolerance"):
        assert token in joined
    assert "All information set forth herein" not in joined
    assert "313198" in doc_meta["part_numbers"]
    assert "151705" in doc_meta["part_numbers"]
    assert "BW30 PRO-400" in doc_meta["membrane_models"]


def test_token_bucket_limiter_enforces_max_tpm_with_sleep_spy() -> None:
    now = 100.0
    sleeps: list[float] = []
    dispatched: list[tuple[float, int]] = []

    def fake_clock() -> float:
        return now

    def spy_sleep(seconds: float) -> None:
        nonlocal now
        sleeps.append(seconds)
        now += seconds

    limiter = _TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM, clock_fn=fake_clock)

    # 6 batches x 9,000 tokens = 54,000 tokens total (> 24,000 TPM)
    for _ in range(6):
        limiter.acquire(9000, sleep_fn=spy_sleep)
        dispatched.append((now, 9000))

    assert len(sleeps) >= 2
    assert sum(sleeps) >= 120.0

    # Verify in every 60-second window total tokens <= 24,000 TPM
    for start_t, _ in dispatched:
        window_tokens = sum(tok for ts, tok in dispatched if start_t <= ts < start_t + 60.0)
        assert window_tokens <= DEFAULT_MAX_TPM


def test_token_bucket_limiter_thread_safety() -> None:
    now = 0.0
    now_lock = threading.Lock()
    sleeps: list[float] = []

    def fake_clock() -> float:
        with now_lock:
            return now

    def spy_sleep(seconds: float) -> None:
        nonlocal now
        with now_lock:
            sleeps.append(seconds)
            now += seconds

    limiter = _TokenBucketLimiter(max_tpm=24000, clock_fn=fake_clock)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(3):
                limiter.acquire(8000, sleep_fn=spy_sleep)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    # 6 x 8,000 = 48,000 tokens requires at least 1 x 60s pacing sleep
    assert sum(sleeps) >= 60.0


def test_embed_documents_stops_cleanly_at_rpd_limit_and_uses_content_objects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = RagDatabase(tmp_path / "rag_rpd.db")
    db.increment_embed_quota(tokens=1000, requests=898)

    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="test-gemini-placeholder", openrouter_api_key=""),
    )

    recorded_calls: list[dict[str, Any]] = []

    class FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            recorded_calls.append({"model": model, "contents": contents, "config": config})
            assert isinstance(contents, list)
            # Must use google.genai.types.Content(parts=[Part(...)]) per text
            assert all(hasattr(c, "parts") and len(c.parts) == 1 for c in contents)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=_fake_vec(float(i))) for i in range(len(contents))]
            )

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            self.api_key = api_key
            self.models = FakeModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", FakeClient)

    texts = [f"FilmTec RO chunk {i} with BW30 PRO-400 pressure limit 41 bar." for i in range(75)]
    sleeps: list[float] = []
    progress: list[tuple[int, int]] = []
    limiter = _TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM)

    vectors = embed_documents(
        texts,
        dims=DEFAULT_DIMS,
        batch_size=25,
        max_tpm=DEFAULT_MAX_TPM,
        max_rpd=DEFAULT_MAX_RPD,
        db=db,
        sleep_fn=sleeps.append,
        on_batch_done=lambda done, total: progress.append((done, total)),
        limiter=limiter,
    )

    # 898 -> 899 (batch 1), 900 (batch 2), then stopped before batch 3!
    assert len(recorded_calls) == 2
    assert len(vectors) == 75
    assert all(v is not None and len(v) == DEFAULT_DIMS for v in vectors[:50])
    assert all(v is None for v in vectors[50:])
    assert progress == [(25, 75), (50, 75)]
    assert db.get_today_quota_usage()["requests_used"] == 900


def test_embed_documents_openrouter_fallback_when_gemini_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = RagDatabase(tmp_path / "rag_or.db")
    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="", openrouter_api_key="test-or-placeholder"),
    )

    seen_requests: list[dict[str, Any]] = []

    class FakeResponse:
        def __init__(self, count: int) -> None:
            self._count = count

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "data": [
                    {"index": i, "embedding": _fake_vec(float(i + 1))}
                    for i in range(self._count)
                ]
            }

    class FakeHttpxClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self) -> "FakeHttpxClient":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]) -> FakeResponse:
            seen_requests.append({"url": url, "json": json, "headers": headers})
            return FakeResponse(len(json["input"]))

    monkeypatch.setattr(rag_embeddings.httpx, "Client", FakeHttpxClient)

    res = embed_documents(
        ["Chunk A", "Chunk B"],
        db=db,
        batch_size=25,
        limiter=_TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM),
    )
    assert len(seen_requests) == 1
    assert seen_requests[0]["url"] == "https://openrouter.ai/api/v1/embeddings"
    assert seen_requests[0]["json"]["model"] == "google/gemini-embedding-2"
    assert seen_requests[0]["json"]["dimensions"] == DEFAULT_DIMS
    assert all(v is not None and len(v) == DEFAULT_DIMS for v in res)
    assert db.get_today_quota_usage()["requests_used"] == 1


def test_embed_query_cache_hit_zero_rpd_and_offline_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = RagDatabase(tmp_path / "rag_q.db")

    assert normalize_query_for_cache("  BW30   PRO-400  Coupler ") == "bw30 pro-400 coupler"
    assert compute_query_hash("  BW30   PRO-400 ") == compute_query_hash("bw30 pro-400")

    # 1. Offline / missing API keys returns None and costs 0 RPD
    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="", openrouter_api_key=""),
    )
    assert embed_query("BW30 PRO-400", db=db) is None
    assert db.get_today_quota_usage()["requests_used"] == 0

    # 2. First query hits API (1 RPD), equivalent normalized query hits cache (0 extra RPD)
    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="test-gemini-placeholder", openrouter_api_key=""),
    )
    api_call_count = 0

    class FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            nonlocal api_call_count
            api_call_count += 1
            return SimpleNamespace(embeddings=[SimpleNamespace(values=_fake_vec(0.42))])

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", FakeClient)
    limiter = _TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM)

    vec1 = embed_query("  BW30   PRO-400  ", db=db, limiter=limiter)
    assert vec1 is not None and len(vec1) == DEFAULT_DIMS
    assert api_call_count == 1
    assert db.get_today_quota_usage()["requests_used"] == 1

    vec2 = embed_query("bw30 pro-400", db=db, limiter=limiter)
    assert vec2 == pytest.approx(vec1, abs=1e-6)
    assert api_call_count == 1  # Cache hit skipped API call
    assert db.get_today_quota_usage()["requests_used"] == 1  # 0 extra RPD

    # 3. Cache miss when RPD is already exhausted returns None without calling API
    db.increment_embed_quota(tokens=10, requests=899)
    assert db.get_today_quota_usage()["requests_used"] == 900
    assert embed_query("brand new uncached query", db=db, limiter=limiter) is None
    assert api_call_count == 1


def test_embed_pending_chunks_and_cli_skip_embed_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "ingest.db"
    db = RagDatabase(db_path)

    upsert_res = db.upsert_document(
        {"doc_id": "test-doc", "form_no": "T-01", "title": "Test Doc", "source_type": "custom"},
        [
            {"id": "t1", "page_num": 1, "content": "Free chlorine tolerance < 0.1 ppm."},
            {"id": "t2", "page_num": 1, "content": "Maximum operating pressure 600 psi (41 bar)."},
            {"id": "t3", "page_num": 2, "content": "Coupler part number 313198 and O-ring 151705."},
        ],
    )
    assert len(upsert_res["pending_chunk_ids"]) == 3
    job = db.create_ingestion_job("test.pdf", job_id="job-101", doc_id="test-doc", total_chunks=3)

    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="test-gemini-placeholder", openrouter_api_key=""),
    )

    class FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=_fake_vec(float(i))) for i in range(len(contents))]
            )

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", FakeClient)

    summary = embed_pending_chunks(
        db,
        doc_id="test-doc",
        job_id=job["job_id"],
        batch_size=2,
        limiter=_TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM),
    )
    assert summary == {"pending": 3, "embedded": 3, "skipped": 0}
    assert db.get_unembedded_chunks(doc_id="test-doc") == []
    updated_job = db.get_ingestion_job("job-101")
    assert updated_job is not None
    assert updated_job["status"] == "ready"
    assert updated_job["embedded_chunks"] == 3

    # Verify CLI fallback seeding from JSON when source PDFs are missing + --skip-embed
    ci_db_path = tmp_path / "ci_rag.db"
    fallback_json = tmp_path / "fallback_index.json"
    fallback_json.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "documents": [
                    {
                        "doc_id": "45-D03742-en",
                        "doc_title": "BW30 PRO-400 PDS",
                        "form_no": "45-D03742-en",
                        "revision": "Rev. 4",
                        "total_pages": 2,
                    }
                ],
                "chunks": [
                    {
                        "id": "45-D03742-en-p1-1",
                        "doc_id": "45-D03742-en",
                        "form_no": "45-D03742-en",
                        "page_num": 1,
                        "chapter": "Overview",
                        "section": "Typical Properties",
                        "content": "BW30 PRO-400 salt rejection 99.6%, coupler Part No. 313198 with 3-912 O-rings.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        ingest_filmtec_rag,
        "DEFAULT_SOURCES",
        [
            {
                "path": tmp_path / "missing_manual.pdf",
                "doc_id": "45-D01504-en",
                "doc_title": "Missing",
                "form_no": "45-D01504-en",
                "revision": "Rev. 17",
                "skip_pages": set(),
            }
        ],
    )
    rc = ingest_filmtec_rag.main(
        ["--skip-embed", "--db-path", str(ci_db_path), "--index-path", str(fallback_json)]
    )
    assert rc == 0
    ci_db = RagDatabase(ci_db_path)
    docs = ci_db.list_documents()
    assert len(docs) == 1
    assert docs[0]["doc_id"] == "45-D03742-en"
    assert len(ci_db.search_fts('"313198"')) == 1
