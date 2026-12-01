from __future__ import annotations

import asyncio
import math
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RuntimeSettings
from app.services import rag_knowledge, rag_reranker
from app.services.rag_db import EMBEDDING_DIM, RagDatabase


def _basis_vec(
    axis: int, secondary_axis: int | None = None, secondary_weight: float = 0.0
) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    vec[axis] = 1.0
    if secondary_axis is not None:
        vec[secondary_axis] = secondary_weight
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def _make_store(
    tmp_path: Path, name: str = "hybrid.db"
) -> tuple[rag_knowledge._KnowledgeStore, RagDatabase]:
    db = RagDatabase(tmp_path / name)
    store = rag_knowledge._KnowledgeStore(db=db, seed_builtin=False)
    return store, db


def test_sparse_fts5_and_bilingual_synonym_expansion(tmp_path: Path) -> None:
    store, db = _make_store(tmp_path, "sparse.db")
    db.upsert_document(
        {
            "doc_id": "45-D01504-en",
            "form_no": "45-D01504-en",
            "title": "FilmTec Technical Manual",
            "revision": "Rev. 17",
            "source_type": "builtin",
            "total_pages": 184,
            "membrane_models": ["BW30"],
            "part_numbers": [],
        },
        [
            {
                "id": "dechlor-1",
                "page_num": 62,
                "chapter": "2 Pretreatment",
                "section": "2.6.3 Dechlorination",
                "content": (
                    "Free chlorine tolerance is < 0.1 ppm. "
                    "Sodium metabisulfite (SMBS) is widely used for dechlorination "
                    "prior to polyamide RO membrane elements."
                ),
            },
            {
                "id": "scaling-1",
                "page_num": 75,
                "chapter": "3 System Design",
                "section": "3.4 Scaling Control",
                "content": (
                    "Calcium carbonate scaling control requires antiscalant dosing "
                    "or cation softener pretreatment to maintain negative LSI."
                ),
            },
        ],
    )

    hits = store.search_sparse("batas klorin bebas SMBS deklorinasi", limit=5)
    assert len(hits) >= 1
    assert hits[0]["external_id"] == "dechlor-1"
    assert hits[0]["bm25_rank"] == 1
    assert hits[0]["bm25_score"] > 0

    # Verify doc_id filter
    assert store.search_sparse("batas klorin bebas SMBS", limit=5, doc_id="missing-doc") == []


def test_dense_vec_and_rrf_k60_fusion(tmp_path: Path) -> None:
    store, db = _make_store(tmp_path, "rrf.db")
    res = db.upsert_document(
        {
            "doc_id": "doc-rrf",
            "form_no": "DOC-RRF-01",
            "title": "RRF Test Manual",
            "source_type": "custom",
            "membrane_models": [],
            "part_numbers": [],
        },
        [
            {
                "id": "chunk-both",
                "page_num": 1,
                "section": "Mineral Precipitation",
                "content": "Silica polymerization occurs at high concentrate recovery.",
            },
            {
                "id": "chunk-sparse-top",
                "page_num": 2,
                "section": "Silica Control",
                "content": "Silica silica silica scaling control and silica solubility limits.",
            },
            {
                "id": "chunk-dense-only",
                "page_num": 3,
                "section": "Pure Semantic",
                "content": "Dissolved polymer precipitation behavior at elevated pH.",
            },
        ],
    )
    c_both, _c_sparse_top, c_dense_only = res["pending_chunk_ids"]
    # Index vectors for chunk-dense-only (rank 1) and chunk-both (rank 2);
    # leave chunk-sparse-top unembedded to verify cross-branch RRF fusion cleanly.
    db.upsert_chunk_embeddings(
        [
            (c_dense_only, _basis_vec(0)),
            (c_both, _basis_vec(0, 1, 0.25)),
        ]
    )

    store._embed_query_fn = lambda q, db=None: _basis_vec(0)

    dense_hits = store.search_dense("silica", limit=3)
    assert [h["external_id"] for h in dense_hits] == ["chunk-dense-only", "chunk-both"]

    sparse_hits = store.search_sparse("silica", limit=3)
    assert [h["external_id"] for h in sparse_hits] == ["chunk-sparse-top", "chunk-both"]

    fused = store.hybrid_search("silica", top_k=3, rrf_k=60, w_bm25=1.0, w_vec=1.0)
    assert len(fused) == 3
    # chunk-both appears at rank #2 in BOTH sparse and dense -> 2/62 beats 1/61
    assert fused[0]["id"] == "chunk-both"

    by_id = {h["id"]: h for h in fused}
    assert by_id["chunk-both"]["score"] == pytest.approx(1.0 / 62 + 1.0 / 62, abs=1e-5)
    assert by_id["chunk-sparse-top"]["score"] == pytest.approx(1.0 / 61, abs=1e-5)
    assert by_id["chunk-dense-only"]["score"] == pytest.approx(1.0 / 61, abs=1e-5)
    assert set(by_id["chunk-both"].keys()) >= {
        "id",
        "doc_id",
        "doc_title",
        "form_no",
        "revision",
        "page_num",
        "chapter",
        "section",
        "score",
        "excerpt",
        "content",
        "has_table",
        "membrane_models",
        "part_numbers",
    }


def test_dynamic_metadata_boost_1_35x(tmp_path: Path) -> None:
    store, db = _make_store(tmp_path, "meta_part.db")
    r_a = db.upsert_document(
        {
            "doc_id": "doc-no-meta",
            "form_no": "GEN-01",
            "title": "Generic Manual",
            "source_type": "custom",
            "membrane_models": [],
            "part_numbers": [],
        },
        [
            {
                "id": "no-meta-chunk",
                "page_num": 1,
                "section": "Interconnector",
                "content": "Interconnector element hardware overview.",
            }
        ],
    )
    r_b = db.upsert_document(
        {
            "doc_id": "doc-with-part",
            "form_no": "45-D03742-en",
            "title": "BW30 PRO-400 PDS",
            "source_type": "custom",
            "membrane_models": ["BW30 PRO-400"],
            "part_numbers": ["313198"],
        },
        [
            {
                "id": "meta-chunk",
                "page_num": 1,
                "section": "Element Dimensions",
                "content": "Interconnector element hardware overview.",
            }
        ],
    )
    # Give no-meta-chunk a BETTER dense rank (rank 1 -> 1/61) than meta-chunk (rank 2 -> 1/62).
    # The 1.35x metadata boost must promote meta-chunk to rank #1 with exact score (1/62)*1.35.
    db.upsert_chunk_embeddings(
        [
            (r_a["pending_chunk_ids"][0], _basis_vec(0)),
            (r_b["pending_chunk_ids"][0], _basis_vec(0, 1, 0.25)),
        ]
    )

    # 1. Part number ("313198") boost
    hits_part = store.hybrid_search("313198", top_k=2, query_embedding=_basis_vec(0))
    assert [h["id"] for h in hits_part] == ["meta-chunk", "no-meta-chunk"]
    assert hits_part[0]["score"] == pytest.approx((1.0 / 62) * 1.35, abs=1e-5)
    assert hits_part[1]["score"] == pytest.approx(1.0 / 61, abs=1e-5)

    # 2. Membrane model ("BW30 PRO-400") boost
    hits_model = store.hybrid_search(
        "BW30 PRO-400", top_k=2, query_embedding=_basis_vec(0)
    )
    assert [h["id"] for h in hits_model] == ["meta-chunk", "no-meta-chunk"]
    assert hits_model[0]["score"] == pytest.approx((1.0 / 62) * 1.35, abs=1e-5)

    # 3. Form number ("45-D03742-en") boost (matches both FTS form_no and metadata boost)
    hits_form = store.hybrid_search(
        "45-D03742-en", top_k=2, query_embedding=_basis_vec(0)
    )
    assert [h["id"] for h in hits_form] == ["meta-chunk", "no-meta-chunk"]
    assert hits_form[0]["score"] == pytest.approx((1.0 / 61 + 1.0 / 62) * 1.35, abs=1e-5)


def test_graceful_bm25_fallback_when_embed_query_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, db = _make_store(tmp_path, "fallback.db")
    db.upsert_document(
        {
            "doc_id": "doc-fb",
            "form_no": "FB-01",
            "title": "Fallback Manual",
            "source_type": "custom",
            "membrane_models": [],
            "part_numbers": [],
        },
        [
            {
                "id": "fb-1",
                "page_num": 5,
                "section": "Corrosion Material",
                "content": "Use 904L or 254SMO stainless steel piping for seawater chloride > 7000 ppm.",
            }
        ],
    )

    # Provide fake app.services.rag_embeddings module whose embed_query returns None
    fake_mod = types.ModuleType("app.services.rag_embeddings")
    fake_mod.embed_query = lambda query, db=None: None  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.services.rag_embeddings", fake_mod)

    assert store.search_dense("904L seawater corrosion") == []
    hits = store.hybrid_search("904L seawater corrosion", top_k=3, rrf_k=60, w_bm25=1.0, w_vec=1.0)
    assert len(hits) == 1
    assert hits[0]["id"] == "fb-1"
    assert hits[0]["score"] == pytest.approx(1.0 / 61, abs=1e-5)


def test_reranker_disabled_passthrough_and_enabled_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample_hits: list[dict[str, Any]] = [
        {
            "id": "hit-1",
            "doc_id": "d1",
            "doc_title": "Manual",
            "form_no": "45-D01504-en",
            "page_num": 10,
            "chapter": "General",
            "section": "Overview",
            "score": 0.032,
            "content": "General overview of reverse osmosis membranes in industrial plants.",
        },
        {
            "id": "hit-2",
            "doc_id": "d2",
            "doc_title": "BW30 PRO-400 PDS",
            "form_no": "45-D03742-en",
            "page_num": 1,
            "chapter": "Spare Parts",
            "section": "BW30 PRO-400 Coupler 313198",
            "score": 0.029,
            "content": "BW30 PRO-400 coupler part number 313198 with 3-912 EPR O-rings.",
        },
    ]

    # Disabled passthrough preserves exact RRF order and scores
    disabled = rag_reranker.rerank_hits(
        "BW30 PRO-400 coupler 313198", sample_hits, top_k=2, enabled=False
    )
    assert [h["id"] for h in disabled] == ["hit-1", "hit-2"]
    assert disabled[0]["score"] == 0.032

    # Enabled with missing ONNX path falls back deterministically via exact-token coverage
    monkeypatch.setenv("RAG_RERANKER_ONNX_PATH", str(tmp_path / "missing_reranker.onnx"))
    reranked = rag_reranker.rerank_hits(
        "BW30 PRO-400 coupler 313198", sample_hits, top_k=2, enabled=True
    )
    assert [h["id"] for h in reranked] == ["hit-2", "hit-1"]
    assert reranked[0]["score"] > reranked[1]["score"]

    # Enabled with invalid/dummy ONNX file & no tokenizer still falls back gracefully (no network calls)
    dummy_onnx = tmp_path / "dummy.onnx"
    dummy_onnx.write_bytes(b"not-an-onnx-model")
    monkeypatch.setenv("RAG_RERANKER_ONNX_PATH", str(dummy_onnx))
    reranked_dummy = rag_reranker.rerank_hits(
        "BW30 PRO-400 coupler 313198", sample_hits, top_k=1, enabled=True
    )
    assert [h["id"] for h in reranked_dummy] == ["hit-2"]


def test_reranker_local_onnx_session_mock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_dir = tmp_path / "onnx_reranker"
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "model.onnx"
    model_path.write_bytes(b"mock-onnx")
    (model_dir / "vocab.txt").write_text(
        "[PAD]\n[UNK]\n[CLS]\n[SEP]\nbw30\ncoupler\n313198\noverview\n",
        encoding="utf-8",
    )

    class _FakeInput:
        def __init__(self, name: str) -> None:
            self.name = name

    class _FakeSession:
        def __init__(self, path: str, providers: list[str] | None = None) -> None:
            self.path = path
            self.providers = providers

        def get_inputs(self) -> list[_FakeInput]:
            return [_FakeInput("input_ids"), _FakeInput("attention_mask"), _FakeInput("token_type_ids")]

        def run(self, _outputs: Any, feed: dict[str, Any]) -> list[np.ndarray]:
            batch_n = feed["input_ids"].shape[0]
            assert batch_n == 2
            # Score second hit dramatically higher than first hit
            return [np.array([[-3.0], [4.0]], dtype=np.float32)]

    import onnxruntime as ort  # noqa: PLC0415

    rag_reranker._ONNX_CACHE.clear()
    monkeypatch.setattr(ort, "InferenceSession", _FakeSession)
    monkeypatch.setenv("RAG_RERANKER_ONNX_PATH", str(model_path))

    sample_hits = [
        {"id": "hit-1", "form_no": "A", "section": "General", "content": "overview", "score": 0.03},
        {"id": "hit-2", "form_no": "B", "section": "BW30", "content": "coupler 313198", "score": 0.02},
    ]
    reranked = rag_reranker.rerank_hits("bw30 coupler 313198", sample_hits, top_k=2, enabled=True)
    assert [h["id"] for h in reranked] == ["hit-2", "hit-1"]
    assert reranked[0]["score"] > reranked[1]["score"]
    rag_reranker._ONNX_CACHE.clear()


def test_knowledge_stats_refs_and_offline_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_custom = tmp_path / "isolated_custom.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    monkeypatch.setattr(
        rag_knowledge,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="", openai_api_key="", rag_enable_reranker=False),
    )
    rag_knowledge._STORE._signature = None

    try:
        stats = rag_knowledge.get_knowledge_stats()
        assert stats["total_documents"] >= 2
        assert stats["total_chunks"] > 600
        assert "embed_quota_usage" in stats
        assert set(stats["embed_quota_usage"].keys()) >= {
            "usage_date",
            "requests_used",
            "tokens_used",
        }
        assert (tmp_path / "isolated_custom.db").exists()

        refs = rag_knowledge.retrieve_project_engineering_refs(
            lab_params={"tds_ppm": 2000, "chlorine_ppm": 0.3, "hardness_ppm": 180},
            projection_params={"system_type": "BWRO", "membrane_model": "BW30 PRO-400"},
            top_k=3,
        )
        assert len(refs) == 3
        assert all({"id", "form_no", "doc_title", "page_num", "section", "score", "excerpt"} <= set(r) for r in refs)

        qa = asyncio.run(
            rag_knowledge.answer_rag_question(
                "Berapa batas klorin bebas membran BW30 PRO-400?", top_k=3
            )
        )
        assert qa["mode"] == "EXTRACTIVE_RAG"
        assert qa["total_indexed_chunks"] == stats["total_chunks"]
        assert len(qa["sources"]) == 3
    finally:
        monkeypatch.undo()
        rag_knowledge._STORE._signature = None
