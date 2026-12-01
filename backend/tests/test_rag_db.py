from __future__ import annotations

import json
import math
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config
from app.services.rag_db import (
    EMBEDDING_DIM,
    RagDatabase,
    compute_content_hash,
    detect_has_table,
    extract_membrane_models,
    extract_part_numbers,
)


def _basis_vec(index: int, secondary_index: int | None = None, secondary_weight: float = 0.0) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    vec[index] = 1.0
    if secondary_index is not None:
        vec[secondary_index] = secondary_weight
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def test_config_rag_fields_and_secret_encryption() -> None:
    assert config.RAG_DB_PATH == config.DATA_DIR / "rag_knowledge.db"
    assert "openrouter_api_key" in config.SECRET_FIELDS

    defaults = config.RuntimeSettings()
    assert hasattr(defaults, "openrouter_api_key")
    assert defaults.rag_main_model
    assert defaults.rag_decider_model
    assert defaults.rag_embed_model
    assert isinstance(defaults.rag_enable_reranker, bool)

    encrypted = config.encrypt_secret("dummy-test-token")
    assert encrypted.startswith(config.ENC_PREFIX)
    assert config.decrypt_secret(encrypted) == "dummy-test-token"


def test_document_crud_and_fts5_triggers(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag.db")

    # Verify PRAGMAs on connection
    with db._connection(write=False) as conn:
        assert str(conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower() == "wal"
        assert int(conn.execute("PRAGMA busy_timeout;").fetchone()[0]) == 5000
        assert int(conn.execute("PRAGMA foreign_keys;").fetchone()[0]) == 1

    upsert_res = db.upsert_document(
        {
            "doc_id": "45-D03742-en",
            "form_no": "45-D03742-en",
            "title": "FilmTec BW30 PRO-400 PDS",
            "revision": "Rev. 4",
            "source_type": "builtin",
            "total_pages": 2,
            "membrane_models": ["BW30 PRO-400"],
            "part_numbers": ["313198", "151705"],
        },
        [
            {
                "id": "p1-1",
                "page_num": 1,
                "chapter": "Product Overview",
                "section": "1.1 Typical Properties",
                "has_table": True,
                "content": "BW30 PRO-400 coupler Part No. 313198 stabilized salt rejection 99.6% at 225 psi.",
            },
            {
                "id": "p2-1",
                "page_num": 2,
                "chapter": "Operating Limits",
                "section": "2.1 Chlorine Tolerance",
                "has_table": False,
                "content": "Free chlorine tolerance < 0.1 ppm. Dechlorinate with SMBS before membrane elements.",
            },
        ],
    )
    assert upsert_res["doc_id"] == "45-D03742-en"
    assert upsert_res["total_chunks"] == 2
    assert upsert_res["reused_embeddings"] == 0
    assert len(upsert_res["pending_chunk_ids"]) == 2

    docs = db.list_documents()
    assert len(docs) == 1
    assert docs[0]["doc_id"] == "45-D03742-en"
    assert docs[0]["doc_title"] == "FilmTec BW30 PRO-400 PDS"
    assert docs[0]["revision"] == "Rev. 4"
    assert docs[0]["chunk_count"] == 2
    assert docs[0]["membrane_models"] == ["BW30 PRO-400"]
    assert docs[0]["part_numbers"] == ["313198", "151705"]

    # FTS5 query matching hyphenated form_no / model / decimal
    hits = db.search_fts('"PRO-400" OR "313198"')
    assert len(hits) == 1
    assert hits[0]["external_id"] == "p1-1"
    assert hits[0]["bm25_rank"] == 1
    assert hits[0]["bm25_score"] > 0

    hits_form = db.search_fts('"45-D03742-en"')
    assert len(hits_form) == 2

    # Raw query with punctuation falls back cleanly instead of throwing OperationalError
    hits_raw = db.search_fts("BW30 PRO-400 99.6%?")
    assert len(hits_raw) >= 1

    # Verify UPDATE trigger (chunks_au) syncs FTS5 automatically
    target_cid = upsert_res["pending_chunk_ids"][0]
    with db._connection(write=True) as conn:
        conn.execute(
            "UPDATE chunks SET content = ? WHERE chunk_id = ?",
            ("Updated SW30HRLE-400 element maximum pressure 83 bar.", target_cid),
        )
    assert db.search_fts('"313198"') == []
    updated_hits = db.search_fts('"SW30HRLE-400"')
    assert len(updated_hits) == 1
    assert updated_hits[0]["chunk_id"] == target_cid

    # Attach vector embedding then verify delete_document cleans chunks, chunks_fts, and chunks_vec
    db.upsert_chunk_embeddings([(target_cid, _basis_vec(0))])
    assert len(db.search_vec(_basis_vec(0), limit=5)) == 1

    assert db.delete_document("45-D03742-en") is True
    assert db.delete_document("45-D03742-en") is False
    assert db.list_documents() == []
    assert db.search_fts('"SW30HRLE-400"') == []
    assert db.search_vec(_basis_vec(0), limit=5) == []


def test_vec_upsert_and_cosine_knn_search(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_vec.db")

    res1 = db.upsert_document(
        {"doc_id": "doc-a", "form_no": "F-A", "title": "Manual A", "source_type": "builtin"},
        [
            {"id": "a1", "page_num": 1, "content": "Chunk A1 closest to axis 0"},
            {"id": "a2", "page_num": 2, "content": "Chunk A2 orthogonal on axis 1"},
        ],
    )
    res2 = db.upsert_document(
        {"doc_id": "doc-b", "form_no": "F-B", "title": "Manual B", "source_type": "custom"},
        [
            {"id": "b1", "page_num": 1, "content": "Chunk B1 near axis 0"},
            {"id": "b2", "page_num": 2, "content": "Chunk B2 near axis 2"},
        ],
    )

    assert len(db.get_unembedded_chunks()) == 4
    assert len(db.get_unembedded_chunks(doc_id="doc-b", limit=10)) == 2

    a1, a2 = res1["pending_chunk_ids"]
    b1, b2 = res2["pending_chunk_ids"]

    count = db.upsert_chunk_embeddings(
        [
            (a1, _basis_vec(0, 1, 0.3)),
            (a2, _basis_vec(1)),
            (b1, _basis_vec(0)),
            (b2, _basis_vec(2)),
        ]
    )
    assert count == 4
    assert db.get_unembedded_chunks() == []

    # Re-upserting an existing chunk_id's embedding works cleanly (DELETE + INSERT)
    assert db.upsert_chunk_embeddings([(a1, _basis_vec(0, 1, 0.2))]) == 1

    query_vec = _basis_vec(0)
    top_all = db.search_vec(query_vec, limit=3)
    assert [r["external_id"] for r in top_all[:2]] == ["b1", "a1"]
    assert top_all[0]["vec_rank"] == 1
    assert top_all[0]["distance"] < top_all[1]["distance"]
    assert top_all[0]["vec_score"] > top_all[1]["vec_score"]

    # doc_id filtering returns hits exclusively for doc-a
    top_doc_a = db.search_vec(query_vec, limit=2, doc_id="doc-a")
    assert len(top_doc_a) == 2
    assert all(r["doc_id"] == "doc-a" for r in top_doc_a)
    assert top_doc_a[0]["external_id"] == "a1"

    with pytest.raises(ValueError):
        db.upsert_chunk_embeddings([(a1, [1.0, 2.0])])


def test_reupsert_reuses_unchanged_chunk_embeddings(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_reuse.db")

    first = db.upsert_document(
        {"doc_id": "manual-1", "form_no": "45-D01504-en", "title": "Tech Manual", "source_type": "builtin"},
        [
            {"id": "c1", "page_num": 10, "content": "Unchanged chlorine limit 0.1 ppm content."},
            {"id": "c2", "page_num": 11, "content": "Original silica limit text."},
        ],
    )
    c1_id, c2_id = first["pending_chunk_ids"]
    db.upsert_chunk_embeddings([(c1_id, _basis_vec(5)), (c2_id, _basis_vec(6))])

    second = db.upsert_document(
        {"doc_id": "manual-1", "form_no": "45-D01504-en", "title": "Tech Manual Rev 18", "source_type": "builtin"},
        [
            {"id": "c1", "page_num": 10, "content": "Unchanged chlorine limit 0.1 ppm content."},
            {"id": "c2", "page_num": 11, "content": "Modified silica scaling control text."},
            {"id": "c3", "page_num": 12, "content": "Brand new CIP cleaning chunk."},
        ],
    )
    assert second["total_chunks"] == 3
    assert second["reused_embeddings"] == 1
    assert len(second["pending_chunk_ids"]) == 2

    # Unchanged chunk is already indexed in chunks_vec with its original embedding
    vec_hits = db.search_vec(_basis_vec(5), limit=2)
    assert len(vec_hits) == 1
    assert vec_hits[0]["external_id"] == "c1"

    # Only modified + new chunks are pending embedding
    unembedded = db.get_unembedded_chunks(doc_id="manual-1")
    assert {u["external_id"] for u in unembedded} == {"c2", "c3"}


def test_query_embed_cache_hit_miss_and_lru_eviction(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_cache.db")

    assert db.get_cached_query_embedding("missing") is None

    db.save_cached_query_embedding("h1", "query one", _basis_vec(1), max_entries=3)
    db.save_cached_query_embedding("h2", "query two", _basis_vec(2), max_entries=3)
    db.save_cached_query_embedding("h3", "query three", _basis_vec(3), max_entries=3)

    # Touch h1 so h2 becomes the least-recently-used entry
    hit_h1 = db.get_cached_query_embedding("h1")
    assert hit_h1 is not None
    assert len(hit_h1) == EMBEDDING_DIM
    assert math.isclose(hit_h1[1], 1.0, abs_tol=1e-6)

    with db._connection(write=False) as conn:
        hit_count = conn.execute(
            "SELECT hit_count FROM query_embed_cache WHERE query_hash = 'h1'"
        ).fetchone()[0]
        assert int(hit_count) == 2

    # Inserting h4 with max_entries=3 must evict h2 while preserving h1, h3, h4
    db.save_cached_query_embedding("h4", "query four", _basis_vec(4), max_entries=3)

    assert db.get_cached_query_embedding("h2") is None
    assert db.get_cached_query_embedding("h1") is not None
    assert db.get_cached_query_embedding("h3") is not None
    assert db.get_cached_query_embedding("h4") is not None


def test_embed_quota_atomic_increments(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_quota.db")

    empty = db.get_today_quota_usage("2025-01-15")
    assert empty == {"usage_date": "2025-01-15", "requests_used": 0, "tokens_used": 0}

    q1 = db.increment_embed_quota(tokens=1500, requests=1, usage_date="2025-01-15")
    assert q1 == {"usage_date": "2025-01-15", "requests_used": 1, "tokens_used": 1500}

    q2 = db.increment_embed_quota(tokens=500, requests=2, usage_date="2025-01-15")
    assert q2 == {"usage_date": "2025-01-15", "requests_used": 3, "tokens_used": 2000}

    # Separate default UTC day counter remains independent
    today_usage = db.get_today_quota_usage()
    assert "usage_date" in today_usage
    assert today_usage["usage_date"] != "2025-01-15"
    assert today_usage["requests_used"] == 0


def test_ingestion_jobs_lifecycle(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_jobs.db")

    assert db.get_ingestion_job("nonexistent") is None

    job = db.create_ingestion_job("sw30_manual.pdf", job_id="job-1", doc_id="sw30-manual")
    assert job["status"] == "queued"
    assert job["total_chunks"] == 0
    assert job["embedded_chunks"] == 0

    job = db.update_ingestion_job("job-1", "parsing")
    assert job is not None and job["status"] == "parsing"

    job = db.update_ingestion_job("job-1", "embedding", total_chunks=25, embedded_chunks=10)
    assert job is not None
    assert job["status"] == "embedding"
    assert job["total_chunks"] == 25
    assert job["embedded_chunks"] == 10

    job = db.update_ingestion_job("job-1", "ready", embedded_chunks=25)
    assert job is not None and job["status"] == "ready"
    assert job["embedded_chunks"] == 25

    failed = db.create_ingestion_job("broken.pdf", job_id="job-2")
    assert failed["status"] == "queued"
    failed = db.update_ingestion_job("job-2", "failed", error_message="Corrupt PDF stream")
    assert failed is not None
    assert failed["status"] == "failed"
    assert failed["error_message"] == "Corrupt PDF stream"


def test_seed_from_builtin_json_if_empty(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_seed.db")

    missing = tmp_path / "does_not_exist.json"
    assert db.seed_from_builtin_json_if_empty(missing) == 0

    fixture_path = tmp_path / "filmtec_fixture.json"
    fixture_payload = {
        "schema_version": 1,
        "documents": [
            {
                "doc_id": "45-D03742-en",
                "doc_title": "FilmTec BW30 PRO-400 PDS",
                "form_no": "45-D03742-en",
                "revision": "Rev. 4",
                "total_pages": 2,
                "chunk_count": 1,
            }
        ],
        "chunks": [
            {
                "id": "45-D03742-en-p1-1",
                "doc_id": "45-D03742-en",
                "doc_title": "FilmTec BW30 PRO-400 PDS",
                "form_no": "45-D03742-en",
                "revision": "Rev. 4",
                "page_num": 1,
                "chapter": "Specs",
                "section": "Typical Properties",
                "content": (
                    "| Parameter | Value |\n"
                    "| Active Area | 400 ft2 |\n"
                    "Element BW30 PRO-400, Coupler Part Number 313198, Two 3-912 EPR O-rings."
                ),
            }
        ],
    }
    fixture_path.write_text(json.dumps(fixture_payload), encoding="utf-8")

    seeded = db.seed_from_builtin_json_if_empty(fixture_path)
    assert seeded == 1
    # Idempotent: does not re-seed when builtin documents already exist
    assert db.seed_from_builtin_json_if_empty(fixture_path) == 0

    docs = db.list_documents()
    assert len(docs) == 1
    assert docs[0]["source_type"] == "builtin"
    assert "BW30 PRO-400" in docs[0]["membrane_models"]
    assert "313198" in docs[0]["part_numbers"]
    assert "3-912" in docs[0]["part_numbers"]
    assert len(docs[0]["sha256"]) == 64

    fts_hits = db.search_fts('"313198"')
    assert len(fts_hits) == 1
    assert fts_hits[0]["has_table"] is True

    # Verify standalone metadata helpers
    assert detect_has_table("| A | B |\n| 1 | 2 |") is True
    assert extract_membrane_models("Compare SW30HRLE-400 and BW30-400-FR") == [
        "BW30-400-FR",
        "SW30HRLE-400",
    ]
    assert extract_part_numbers("Part No. 151705") == ["151705"]
    assert len(compute_content_hash("hello")) == 64


def test_wal_concurrent_two_thread_read_write(tmp_path: Path) -> None:
    db = RagDatabase(tmp_path / "rag_wal.db")
    seed_res = db.upsert_document(
        {"doc_id": "seed-doc", "form_no": "S-01", "title": "Seed", "source_type": "builtin"},
        [{"id": "s1", "page_num": 1, "content": "Initial RO baseline chunk for concurrent WAL test."}],
    )
    db.upsert_chunk_embeddings([(seed_res["pending_chunk_ids"][0], _basis_vec(0))])

    errors: list[tuple[str, BaseException]] = []

    def writer_worker() -> None:
        try:
            for i in range(25):
                doc_id = f"concurrent-doc-{i}"
                res = db.upsert_document(
                    {
                        "doc_id": doc_id,
                        "form_no": f"C-{i:02d}",
                        "title": f"Concurrent Doc {i}",
                        "source_type": "custom",
                    },
                    [{"id": f"c-{i}", "page_num": 1, "content": f"Concurrent RO chunk {i} with SMBS."}],
                )
                db.upsert_chunk_embeddings([(res["pending_chunk_ids"][0], _basis_vec(i % 10))])
                db.increment_embed_quota(tokens=100, requests=1, usage_date="2026-12-01")
                db.save_cached_query_embedding(f"q-{i}", f"query {i}", _basis_vec(i % 10), max_entries=10)
        except BaseException as exc:  # noqa: BLE001
            errors.append(("writer", exc))

    def reader_worker() -> None:
        try:
            for _ in range(40):
                docs = db.list_documents()
                assert len(docs) >= 1
                db.search_fts("baseline OR SMBS", limit=5)
                db.search_vec(_basis_vec(0), limit=5)
                db.get_today_quota_usage("2026-12-01")
        except BaseException as exc:  # noqa: BLE001
            errors.append(("reader", exc))

    t_write = threading.Thread(target=writer_worker)
    t_read = threading.Thread(target=reader_worker)
    t_write.start()
    t_read.start()
    t_write.join()
    t_read.join()

    assert errors == []
    assert len(db.list_documents()) == 26
    assert db.get_today_quota_usage("2026-12-01") == {
        "usage_date": "2026-12-01",
        "requests_used": 25,
        "tokens_used": 2500,
    }
