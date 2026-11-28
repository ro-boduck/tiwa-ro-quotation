from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app
from app.services import rag_knowledge
from app.services.decision_engine import evaluate_process_rules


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


def test_knowledge_api_endpoints_and_pdf_upload(tmp_path: Path, monkeypatch) -> None:
    # Isolate custom uploaded RAG chunks inside pytest tmp_path
    tmp_custom = tmp_path / "rag_custom_chunks.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    rag_knowledge._STORE._signature = None

    with TestClient(app) as client:
        # Unauthenticated check
        assert client.get("/api/knowledge/stats").status_code == 401

        login_res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # Stats & Search
        r_stats = client.get("/api/knowledge/stats", headers=headers)
        assert r_stats.status_code == 200
        assert r_stats.json()["total_chunks"] > 600

        r_search = client.get(
            "/api/knowledge/search",
            params={"q": "BW30 PRO-400 maximum operating pressure 41 bar", "top_k": 3},
            headers=headers,
        )
        assert r_search.status_code == 200
        assert len(r_search.json()) >= 1
        assert any(hit["form_no"] == "45-D03742-en" for hit in r_search.json())

        # Grounded Q&A query tied to seeded Finns project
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
            "Nominal Active Area 400 ft2, Permeate Flow 7,500 gpd, Maximum Pressure 1200 psi (83 bar), Stabilized Salt Rejection 99.8%.",
        )
        pdf_bytes = pdf_doc.tobytes()
        pdf_doc.close()

        r_up = client.post(
            "/api/knowledge/upload",
            data={"doc_title": "Synthetic SW30HRLE PDS", "form_no": "SYN-SW30-01"},
            files={"file": ("synthetic_sw30.pdf", pdf_bytes, "application/pdf")},
            headers=headers,
        )
        assert r_up.status_code == 200
        assert r_up.json()["chunk_count"] >= 1

        r_find_custom = client.get(
            "/api/knowledge/search",
            params={"q": "SYN-SW30-01 83 bar 99.8%", "top_k": 3},
            headers=headers,
        )
        assert r_find_custom.status_code == 200
        assert any("SYN-SW30-01" in h["form_no"] or "83 bar" in h["content"] for h in r_find_custom.json())

    # Reset store signature after test cleanup
    rag_knowledge._STORE._signature = None
