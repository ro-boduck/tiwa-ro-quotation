from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RuntimeSettings
from app.main import app
from app.services import (
    decision_engine,
    extractor_llm,
    rag_decider,
    rag_embeddings,
    rag_knowledge,
)
from app.services.decision_engine import evaluate_process_rules
from app.services.rag_db import EMBEDDING_DIM


class _FailGenaiClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("Live genai.Client calls are forbidden in pytest")


class _FailAsyncClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> "_FailAsyncClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def post(self, url: str, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"Live httpx.AsyncClient.post call forbidden in pytest: {url}")


async def _fail_call_llm_json(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("Live call_llm_json calls are forbidden in pytest")


@pytest.fixture(autouse=True)
def _block_live_external_rag_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent any live LLM or embedding API calls during knowledge tests."""
    offline_settings = RuntimeSettings(
        openrouter_api_key="",
        gemini_api_key="",
        openai_api_key="",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: offline_settings)
    monkeypatch.setattr(rag_decider, "load_settings", lambda: offline_settings)
    monkeypatch.setattr(rag_embeddings, "load_settings", lambda: offline_settings)
    monkeypatch.setattr(extractor_llm, "load_settings", lambda: offline_settings)
    monkeypatch.setattr(decision_engine, "call_gemini_decision_sync", lambda *_a, **_kw: None)
    monkeypatch.setattr(rag_knowledge, "call_llm_json", _fail_call_llm_json)
    monkeypatch.setattr(rag_embeddings.genai, "Client", _FailGenaiClient)
    monkeypatch.setattr(rag_embeddings, "_embed_via_openrouter", lambda *_a, **_kw: None)
    monkeypatch.setattr(httpx, "AsyncClient", _FailAsyncClient)


def test_builtin_filmtec_index_loaded_with_both_pdfs() -> None:
    stats = rag_knowledge.get_knowledge_stats()
    assert stats["total_documents"] >= 2
    assert stats["total_chunks"] > 600
    form_nos = {d["form_no"] for d in stats["documents"]}
    assert "45-D01504-en" in form_nos
    assert "45-D03742-en" in form_nos


def test_bilingual_ro_retrieval_accuracy() -> None:
    # 1. BW30 PRO-400 PDS specifics
    bw30_hits = rag_knowledge.search_knowledge(
        "BW30 PRO-400 active area coupler 313198 salt rejection", top_k=3
    )
    assert len(bw30_hits) > 0
    joined_bw30 = "\n".join(h["content"] for h in bw30_hits)
    assert "313198" in joined_bw30
    assert "99.6" in joined_bw30

    # 2. Indonesian query for free chlorine & SMBS dechlorination
    cl_hits = rag_knowledge.search_knowledge(
        "batas klorin bebas SMBS deklorinasi", top_k=5
    )
    assert len(cl_hits) > 0
    joined_cl = "\n".join(h["content"].lower() for h in cl_hits)
    assert "chlorine" in joined_cl
    assert ("smbs" in joined_cl or "metabisulfite" in joined_cl or "bisulfite" in joined_cl)

    # 3. Indonesian query for CIP cleaning / calcium carbonate scaling
    cip_hits = rag_knowledge.search_knowledge(
        "prosedur cuci CIP kerak kalsium karbonat biofouling", top_k=5
    )
    assert len(cip_hits) > 0
    joined_cip = "\n".join(h["content"].lower() for h in cip_hits)
    assert ("clean" in joined_cip or "hcl" in joined_cip or "naoh" in joined_cip)

    # 4. Decision engine includes contextual FilmTec citations
    eval_res = evaluate_process_rules(
        {"tds_ppm": 4500, "chlorine_ppm": 0.4, "hardness_ppm": 250, "turbidity_ntu": 3.0},
        {"system_type": "BWRO", "membrane_model": "BW30 PRO-400", "recovery_pct": 50},
        {},
    )
    assert len(eval_res.get("rag_references", [])) >= 2


def test_knowledge_api_endpoints_and_pdf_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Isolate custom uploaded RAG chunks inside pytest tmp_path
    tmp_custom = tmp_path / "rag_custom_chunks.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    rag_knowledge._STORE._signature = None

    # Mock Gemini embedding client cleanly for background ingestion job
    def _fake_vec(idx: int) -> list[float]:
        vec = [0.0] * EMBEDDING_DIM
        vec[0] = 1.0
        vec[1] = 0.01 * (idx + 1)
        return vec

    class _FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=_fake_vec(i))
                    for i in range(len(contents))
                ]
            )

    class _FakeGenaiClient:
        def __init__(self, *, api_key: str) -> None:
            self.api_key = api_key
            self.models = _FakeModels()

    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(
            gemini_api_key="test-gemini-placeholder",
            openrouter_api_key="",
            rag_enable_reranker=False,
        ),
    )
    monkeypatch.setattr(rag_embeddings.genai, "Client", _FakeGenaiClient)

    try:
        with TestClient(app) as client:
            # Unauthenticated check
            assert client.get("/api/knowledge/stats").status_code == 401

            login_res = client.post(
                "/api/auth/login",
                json={"username": "engineer", "password": "tiwa2026"},
            )
            assert login_res.status_code == 200
            headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

            # Stats & Quota fields
            r_stats = client.get("/api/knowledge/stats", headers=headers)
            assert r_stats.status_code == 200
            stats_body = r_stats.json()
            assert stats_body["total_chunks"] > 600
            assert "embed_quota_remaining_rpd" in stats_body
            assert "embed_quota_limit_rpd" in stats_body
            assert stats_body["embed_quota_limit_rpd"] == 900
            assert stats_body["embed_quota_remaining_rpd"] == 900
            baseline_docs = stats_body["total_documents"]
            baseline_chunks = stats_body["total_chunks"]

            # Search
            r_search = client.get(
                "/api/knowledge/search",
                params={"q": "BW30 PRO-400 maximum operating pressure 41 bar", "top_k": 3},
                headers=headers,
            )
            assert r_search.status_code == 200
            assert len(r_search.json()) >= 1
            assert any(hit["form_no"] == "45-D03742-en" for hit in r_search.json())

            # Grounded Q&A query tied to seeded Finns project (mocked offline extractive mode)
            projects = client.get("/api/projects", headers=headers).json()
            pid = projects[0]["id"]
            r_query = client.post(
                "/api/knowledge/query",
                json={
                    "query": "Berapa batas maksimum SDI dan klorin bebas membran BW30 PRO-400?",
                    "project_id": pid,
                    "top_k": 4,
                },
                headers=headers,
            )
            assert r_query.status_code == 200
            q_body = r_query.json()
            assert q_body["mode"] in ("LLM_RAG", "EXTRACTIVE_RAG")
            assert len(q_body["answer"]) > 40
            assert len(q_body["sources"]) >= 1

            # Upload minimal synthetic technical PDF into isolated tmp custom RAG store
            pdf_doc = pymupdf.open()
            page = pdf_doc.new_page()
            page.insert_text(
                (72, 72),
                "1.1 Custom SW30HRLE-400 Test Specification\n"
                "Nominal Active Area 400 ft2, Permeate Flow 7,500 gpd, "
                "Maximum Pressure 1200 psi (83 bar), Stabilized Salt Rejection 99.8%.",
            )
            pdf_bytes = pdf_doc.tobytes()
            pdf_doc.close()

            r_up = client.post(
                "/api/knowledge/upload",
                data={"doc_title": "Synthetic SW30HRLE PDS", "form_no": "SYN-SW30-01"},
                files={"file": ("synthetic_sw30.pdf", pdf_bytes, "application/pdf")},
                headers=headers,
            )
            assert r_up.status_code == 202
            up_body = r_up.json()
            assert up_body["job_id"]
            uploaded_doc_id = up_body["doc_id"]
            assert uploaded_doc_id
            assert up_body["chunk_count"] >= 1
            assert up_body["source_type"] == "custom"

            # Immediate FTS5 search hits uploaded document
            r_find_custom = client.get(
                "/api/knowledge/search",
                params={"q": "SYN-SW30-01 83 bar 99.8%", "top_k": 3},
                headers=headers,
            )
            assert r_find_custom.status_code == 200
            assert any(
                "SYN-SW30-01" in h["form_no"] or "83 bar" in h["content"]
                for h in r_find_custom.json()
            )

            # Job progress endpoint (completed by mocked background embedder) + 404 unknown job
            r_job = client.get(
                f"/api/knowledge/upload/{up_body['job_id']}",
                headers=headers,
            )
            assert r_job.status_code == 200
            job_body = r_job.json()
            assert job_body["job_id"] == up_body["job_id"]
            assert job_body["doc_id"] == uploaded_doc_id
            assert job_body["status"] == "ready"
            assert job_body["total_chunks"] == up_body["chunk_count"]
            assert job_body["embedded_chunks"] == up_body["chunk_count"]

            r_job_missing = client.get(
                "/api/knowledge/upload/unknown-job-id-404",
                headers=headers,
            )
            assert r_job_missing.status_code == 404

            # Builtin document delete protection (403)
            r_del_builtin = client.delete(
                "/api/knowledge/45-D03742-en",
                headers=headers,
            )
            assert r_del_builtin.status_code == 403

            # Delete custom uploaded document (200) & verify removed from stats + search
            r_del_custom = client.delete(
                f"/api/knowledge/{uploaded_doc_id}",
                headers=headers,
            )
            assert r_del_custom.status_code == 200
            del_body = r_del_custom.json()
            assert del_body["deleted"] is True
            assert del_body["doc_id"] == uploaded_doc_id

            r_stats_after = client.get("/api/knowledge/stats", headers=headers)
            assert r_stats_after.status_code == 200
            stats_after = r_stats_after.json()
            assert stats_after["total_documents"] == baseline_docs
            assert stats_after["total_chunks"] == baseline_chunks
            assert uploaded_doc_id not in {d["doc_id"] for d in stats_after["documents"]}

            r_search_after = client.get(
                "/api/knowledge/search",
                params={"q": "SYN-SW30-01 83 bar 99.8%", "top_k": 5},
                headers=headers,
            )
            assert r_search_after.status_code == 200
            assert not any(
                h["doc_id"] == uploaded_doc_id for h in r_search_after.json()
            )
    finally:
        # Reset store signature after test cleanup
        rag_knowledge._STORE._signature = None
