from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RuntimeSettings
from app.services import rag_decider, rag_embeddings, rag_guardrails, rag_knowledge
from app.services.rag_db import EMBEDDING_DIM, RagDatabase
from app.services.rag_embeddings import (
    DEFAULT_MAX_RPD,
    DEFAULT_MAX_TPM,
    _TokenBucketLimiter,
    embed_documents,
    embed_pending_chunks,
    embed_query,
    estimate_tokens,
)

GOLDEN_DATASET_PATH = Path(__file__).resolve().parent / "golden_rag_dataset.json"


def _fake_vec(seed: float = 0.1, dims: int = EMBEDDING_DIM) -> list[float]:
    vec = [0.0] * dims
    vec[0] = 1.0
    vec[1] = seed
    return vec


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, Any]:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            req = httpx.Request("POST", "https://openrouter.ai/mock")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}", request=req, response=resp
            )


def _make_mock_async_client(
    handler: Any,
    recorded_calls: list[dict[str, Any]],
) -> type:
    class _MockAsyncClient:
        def __init__(self, *args: Any, timeout: float | None = None, **kwargs: Any) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> "_MockAsyncClient":
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        async def post(
            self,
            url: str,
            *,
            headers: dict[str, str] | None = None,
            json: dict[str, Any] | None = None,
            **kwargs: Any,
        ) -> _FakeHttpResponse:
            recorded_calls.append(
                {
                    "url": url,
                    "timeout": self.timeout,
                    "headers": dict(headers or {}),
                    "json": json or {},
                }
            )
            return handler(url, headers or {}, json or {}, self.timeout)

    return _MockAsyncClient


def _seed_isolated_store(
    tmp_path: Path, db_name: str = "eval.db"
) -> tuple[rag_knowledge._KnowledgeStore, RagDatabase]:
    db = RagDatabase(tmp_path / db_name)
    seeded = db.seed_from_builtin_json_if_empty(rag_knowledge.BUILTIN_INDEX_PATH)
    assert seeded >= 2
    store = rag_knowledge._KnowledgeStore(
        db=db,
        seed_builtin=False,
        embed_query_fn=lambda q, db=None: None,
    )
    return store, db


def test_resilience_gemini_embedding_exhausted_falls_back_to_bm25(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario (a): Gemini Embedding 2 RPD exhaustion/failure gracefully falls back to FTS5 BM25."""
    db = RagDatabase(tmp_path / "resilience_embed.db")
    db.seed_from_builtin_json_if_empty(rag_knowledge.BUILTIN_INDEX_PATH)
    db.increment_embed_quota(tokens=50_000, requests=DEFAULT_MAX_RPD)

    api_calls: list[str] = []

    class _SpyGenaiClient:
        def __init__(self, *, api_key: str) -> None:
            api_calls.append(api_key)
            raise AssertionError("Gemini SDK must not be called once RPD reaches 900")

    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="test-gemini-placeholder", openrouter_api_key=""),
    )
    monkeypatch.setattr(rag_embeddings.genai, "Client", _SpyGenaiClient)
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: RuntimeSettings(rag_enable_reranker=False))

    # 1. Exhausted RPD causes embed_query to return None cleanly with 0 API calls
    assert embed_query("BW30 PRO-400 coupler 313198", db=db) is None
    assert api_calls == []

    store = rag_knowledge._KnowledgeStore(
        db=db,
        seed_builtin=False,
        embed_query_fn=lambda q, db=None: embed_query(q, db=db),
    )
    assert store.search_dense("BW30 PRO-400 coupler 313198") == []

    # 2. Hybrid search must still return accurate FTS5 BM25 results
    hits = store.hybrid_search("BW30 PRO-400 coupler 313198", top_k=5)
    assert len(hits) >= 1
    assert any(
        h["form_no"] == "45-D03742-en" and "313198" in h["content"]
        for h in hits
    )

    # 3. Also verify provider exception (simulated 429) falls back to BM25 cleanly
    db_err = RagDatabase(tmp_path / "resilience_embed_err.db")
    db_err.seed_from_builtin_json_if_empty(rag_knowledge.BUILTIN_INDEX_PATH)

    class _FailingModels:
        def embed_content(self, **kwargs: Any) -> Any:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    class _FailingGenaiClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = _FailingModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", _FailingGenaiClient)
    store_err = rag_knowledge._KnowledgeStore(
        db=db_err,
        seed_builtin=False,
        embed_query_fn=lambda q, db=None: embed_query(q, db=db),
    )
    err_hits = store_err.hybrid_search("batas klorin bebas SMBS", top_k=5)
    assert len(err_hits) >= 1
    assert any(h["form_no"] == "45-D01504-en" for h in err_hits)


def test_resilience_pplx_decider_429_and_timeout_deterministic_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario (b): pplx-decider 429/timeout falls back to RO_SYNONYM_MAP + project anomaly injection."""
    tmp_custom = tmp_path / "resilience_decider.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    rag_knowledge._STORE._signature = None

    settings = RuntimeSettings(
        openrouter_api_key="sk-or-test-placeholder",
        gemini_api_key="",
        openai_api_key="",
        rag_decider_model="perplexity/pplx-decider-v1.3:free",
        rag_main_model="deepseek/deepseek-v4.1-flash",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_decider, "load_settings", lambda: settings)
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: settings)

    # Pre-fetch a valid FilmTec citation from the real index for mocked synthesis
    pre_hits = rag_knowledge.search_knowledge("free chlorine dechlorination SMBS", top_k=3)
    assert len(pre_hits) >= 1
    valid_form = pre_hits[0]["form_no"]
    valid_sec = pre_hits[0]["section"]
    valid_page = pre_hits[0]["page_num"]

    calls: list[dict[str, Any]] = []
    mode_flag = {"decider_error": "429"}

    def _handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeHttpResponse:
        if url == rag_decider.OPENROUTER_DECISIONS_URL:
            if mode_flag["decider_error"] == "429":
                return _FakeHttpResponse(429, {"error": "rate_limited"})
            raise httpx.ReadTimeout("decider timed out")
        if url == rag_knowledge.OPENROUTER_CHAT_COMPLETIONS_URL:
            llm_json = {
                "answer": (
                    "Batas klorin bebas membran poliamida adalah < 0.1 ppm dan memerlukan "
                    f"deklorinasi SMBS [Form {valid_form}, Sec. {valid_sec}, Hal. {valid_page}]."
                ),
                "key_takeaways": [
                    f"Klorin bebas < 0.1 ppm [Form {valid_form}, Sec. {valid_sec}, Hal. {valid_page}]"
                ],
            }
            return _FakeHttpResponse(
                200,
                {"choices": [{"message": {"content": json.dumps(llm_json)}}]},
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_handler, calls))

    project_ctx = {
        "proposal_no": "TIWA-EVAL-99",
        "client_name": "PT Rahasia Eval Nusantara",
        "attn_name": "Ibu Rahasia",
        "contact_email": "secret@eval.co.id",
        "system_type": "BWRO",
        "capacity_m3_day": 150,
        "raw_tds_ppm": 3500,
        "lab_params_json": {
            "chlorine_ppm": 0.4,
            "hardness_ppm": 220,
            "chloride_ppm": 420,
        },
        "projection_params_json": {"membrane_model": "BW30 PRO-400"},
    }

    try:
        # 1. Direct decider fallback on HTTP 429 & ReadTimeout
        fb_429 = asyncio.run(
            rag_decider.decide_rag_strategy(
                "batas klorin bebas kerak kapur", project_context=project_ctx
            )
        )
        assert fb_429["decider_mode"] == "DETERMINISTIC_FALLBACK"
        assert fb_429["expand_id_to_en"] is True
        assert fb_429["needs_project_context"] is True
        assert fb_429["doc_filter"] is None

        mode_flag["decider_error"] = "timeout"
        fb_timeout = asyncio.run(
            rag_decider.decide_rag_strategy(
                "batas klorin bebas kerak kapur", project_context=project_ctx
            )
        )
        assert fb_timeout["decider_mode"] == "DETERMINISTIC_FALLBACK"
        assert fb_timeout["expand_id_to_en"] is True
        assert fb_timeout["needs_project_context"] is True

        # 2. Full answer_rag_question flow under decider 429 -> RO_SYNONYM_MAP + project anomalies succeed
        mode_flag["decider_error"] = "429"
        calls.clear()
        res = asyncio.run(
            rag_knowledge.answer_rag_question(
                "batas klorin bebas kerak kapur",
                project_context=project_ctx,
                top_k=5,
            )
        )
        assert len(calls) == 2
        assert res["mode"] == "LLM_RAG"
        assert len(res["sources"]) >= 1
        joined_sources = "\n".join(s["content"].lower() for s in res["sources"])
        assert "chlorine" in joined_sources or "smbs" in joined_sources

        # Verify project anomaly context reached synthesis prompt without client PII
        synth_msgs = calls[1]["json"]["messages"]
        assert synth_msgs[0]["role"] == "system"
        synth_prompt = synth_msgs[-1]["content"]
        assert "Klorin bebas=0.4 ppm" in synth_prompt
        assert "Hardness tinggi=220 ppm" in synth_prompt
        for pii in ("PT Rahasia Eval Nusantara", "Ibu Rahasia", "secret@eval.co.id", "TIWA-EVAL-99"):
            assert pii not in synth_prompt
            assert pii not in calls[0]["json"]["state"]
    finally:
        rag_knowledge._STORE._signature = None


def test_resilience_deepseek_offline_falls_back_to_extractive_rag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scenario (c): DeepSeek V4.1 Flash offline/503 (Gemini/OpenAI absent) degrades to EXTRACTIVE_RAG."""
    tmp_custom = tmp_path / "resilience_deepseek.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    rag_knowledge._STORE._signature = None

    settings = RuntimeSettings(
        openrouter_api_key="sk-or-test-placeholder",
        gemini_api_key="",
        openai_api_key="",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_decider, "load_settings", lambda: settings)
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: settings)

    calls: list[dict[str, Any]] = []

    def _offline_handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeHttpResponse:
        if url == rag_decider.OPENROUTER_DECISIONS_URL:
            return _FakeHttpResponse(
                200,
                {
                    "answers": {
                        "expand_id_to_en": {"noul": 0.9},
                        "needs_project_context": {"noul": 0.1},
                        "doc_filter": {"choice": "all", "confidence": 0.9},
                    }
                },
            )
        raise httpx.ConnectError("OpenRouter DeepSeek unreachable")

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_offline_handler, calls))

    try:
        res = asyncio.run(
            rag_knowledge.answer_rag_question(
                "BW30 PRO-400 coupler 313198 salt rejection 99.6%",
                top_k=5,
            )
        )
        assert res["mode"] == "EXTRACTIVE_RAG"
        assert len(res["sources"]) >= 1
        assert "Ringkasan teknis" in res["answer"]
        assert len(res["key_takeaways"]) >= 1
        assert any("313198" in s["content"] for s in res["sources"])

        # Extractive answer and takeaways must be 100% faithfully cited against sources
        cleaned_ans, cleaned_tk, metrics = rag_guardrails.verify_and_clean_citations(
            res["answer"], res["sources"], res["key_takeaways"]
        )
        assert cleaned_ans
        assert len(cleaned_tk) == len(res["key_takeaways"])
        assert metrics["total_citations"] >= 1
        assert metrics["removed_citations"] == 0
        assert metrics["faithfulness"] == 1.0
    finally:
        rag_knowledge._STORE._signature = None


def test_golden_rag_dataset_recall_at_5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Evaluate golden_rag_dataset.json against deterministic BM25+synonym floor (Recall@5 >= 0.85)."""
    monkeypatch.setattr(
        rag_knowledge,
        "load_settings",
        lambda: RuntimeSettings(rag_enable_reranker=False),
    )
    dataset: list[dict[str, Any]] = json.loads(
        GOLDEN_DATASET_PATH.read_text(encoding="utf-8")
    )
    assert len(dataset) >= 15

    forms_covered = {item["expected_form_no"] for item in dataset}
    assert {"45-D01504-en", "45-D03742-en"} <= forms_covered

    store, _db = _seed_isolated_store(tmp_path, "golden_eval.db")

    passed = 0
    misses: list[str] = []

    for item in dataset:
        assert {"id", "query", "expected_form_no", "expected_keywords"} <= set(item.keys())
        hits = store.hybrid_search(
            item["query"],
            top_k=5,
            doc_id=item.get("doc_id"),
        )
        expected_form = item["expected_form_no"]
        expected_kws = [str(kw).lower() for kw in item["expected_keywords"]]

        matched = any(
            h["form_no"] == expected_form
            and all(
                kw in f"{h.get('section', '')} {h.get('content', '')}".lower()
                for kw in expected_kws
            )
            for h in hits
        )
        if matched:
            passed += 1
        else:
            hit_summary = [
                f"{h['form_no']}:p.{h['page_num']}:{h['section']}" for h in hits
            ]
            misses.append(f"{item['id']} -> {hit_summary}")

    recall_at_5 = passed / len(dataset)
    print(f"\n[RAG v2 Eval] Golden Dataset Recall@5: {passed}/{len(dataset)} = {recall_at_5:.4f}")
    assert recall_at_5 >= 0.85, f"Recall@5={recall_at_5:.4f} < 0.85; misses={misses}"


def test_citation_faithfulness_guardrail_eval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulate valid & hallucinated DeepSeek citations -> cleaned output achieves faithfulness == 1.00."""
    monkeypatch.setattr(
        rag_knowledge,
        "load_settings",
        lambda: RuntimeSettings(rag_enable_reranker=False),
    )
    store, _db = _seed_isolated_store(tmp_path, "faithfulness_eval.db")

    queries = [
        "free chlorine dechlorination SMBS 0.1 ppm",
        "BW30 PRO-400 coupler 313198 o-ring 151705",
        "calcium carbonate hydrochloric acid cleaning CIP pH 1",
    ]

    for query in queries:
        top5 = store.hybrid_search(query, top_k=5)
        assert len(top5) >= 2
        s0, s1 = top5[0], top5[1]

        # 1. Pure valid citations from Top-5 sources
        valid_answer = (
            f"Spesifikasi teknis [Form {s0['form_no']}, Sec. {s0['section']}, Hal. {s0['page_num']}] "
            f"dikonfirmasi pula pada [Form {s1['form_no']}, Page {s1['page_num']}]."
        )
        valid_takeaways = [
            f"Rujukan utama [Form {s0['form_no']}, Hal. {s0['page_num']}]"
        ]
        c_ok, tk_ok, m_ok = rag_guardrails.verify_and_clean_citations(
            valid_answer, top5, valid_takeaways
        )
        assert c_ok == valid_answer
        assert tk_ok == valid_takeaways
        assert m_ok["removed_citations"] == 0
        assert m_ok["faithfulness"] == 1.0

        # 2. Hallucinated citations injected alongside valid Top-5 citations
        polluted_answer = (
            f"Nilai valid terverifikasi [Form {s0['form_no']}, Sec. {s0['section']}, Hal. {s0['page_num']}]. "
            "Klaim halu nomor form [Form 99-HALLUCINATED, Sec. Fake, Hal. 12] "
            f"dan klaim halu halaman [Form {s0['form_no']}, Sec. Bogus, Hal. 999]."
        )
        polluted_takeaways = [
            f"Takeaway valid [Form {s1['form_no']}, Hal. {s1['page_num']}]",
            "Takeaway halu [Form 88-BOGUS, Hal. 404]",
            "[Form 77-ONLY-CITE, Hal. 1]",
        ]
        cleaned_answer, cleaned_takeaways, raw_metrics = rag_guardrails.verify_and_clean_citations(
            polluted_answer, top5, polluted_takeaways
        )
        assert raw_metrics["removed_citations"] == 4
        assert raw_metrics["faithfulness"] < 1.0
        assert "99-HALLUCINATED" not in cleaned_answer
        assert "Hal. 999" not in cleaned_answer
        assert "88-BOGUS" not in " ".join(cleaned_takeaways)
        assert len(cleaned_takeaways) == 2

        # Re-evaluating the cleaned output must yield 1.00 faithfulness with 0 unverified citations
        _, _, post_metrics = rag_guardrails.verify_and_clean_citations(
            cleaned_answer, top5, cleaned_takeaways
        )
        assert post_metrics["total_citations"] == 2
        assert post_metrics["verified_citations"] == 2
        assert post_metrics["removed_citations"] == 0
        assert post_metrics["faithfulness"] == 1.0

    # 3. End-to-end answer_rag_question simulation with mocked DeepSeek JSON hallucinations
    tmp_custom = tmp_path / "faithfulness_e2e.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    rag_knowledge._STORE._signature = None

    e2e_settings = RuntimeSettings(
        openrouter_api_key="sk-or-test-placeholder",
        gemini_api_key="",
        openai_api_key="",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_decider, "load_settings", lambda: e2e_settings)
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: e2e_settings)

    bw_hits = rag_knowledge.search_knowledge("BW30 PRO-400 coupler 313198", top_k=5)
    assert len(bw_hits) >= 1
    bw0 = bw_hits[0]
    calls: list[dict[str, Any]] = []

    def _e2e_handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeHttpResponse:
        if url == rag_decider.OPENROUTER_DECISIONS_URL:
            return _FakeHttpResponse(
                200,
                {
                    "answers": {
                        "expand_id_to_en": {"noul": 0.2},
                        "needs_project_context": {"noul": 0.1},
                        "doc_filter": {"choice": "45-D03742-en", "confidence": 0.9},
                    }
                },
            )
        llm_json = {
            "answer": (
                f"BW30 PRO-400 memakai coupler 313198 [Form {bw0['form_no']}, Sec. {bw0['section']}, Hal. {bw0['page_num']}]. "
                "Data fiktif [Form 99-FAKE-PDS, Sec. Phantom, Hal. 777]."
            ),
            "key_takeaways": [
                f"Coupler 313198 [Form {bw0['form_no']}, Hal. {bw0['page_num']}]",
                "Fiktif [Form 99-FAKE-PDS, Hal. 777]",
            ],
        }
        return _FakeHttpResponse(
            200,
            {"choices": [{"message": {"content": json.dumps(llm_json)}}]},
        )

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_e2e_handler, calls))

    try:
        qa_res = asyncio.run(
            rag_knowledge.answer_rag_question("BW30 PRO-400 coupler 313198", top_k=5)
        )
        assert qa_res["mode"] == "LLM_RAG"
        assert "99-FAKE-PDS" not in qa_res["answer"]
        assert all("99-FAKE-PDS" not in tk for tk in qa_res["key_takeaways"])
        _, _, final_metrics = rag_guardrails.verify_and_clean_citations(
            qa_res["answer"], qa_res["sources"], qa_res["key_takeaways"]
        )
        assert final_metrics["removed_citations"] == 0
        assert final_metrics["faithfulness"] == 1.0
    finally:
        rag_knowledge._STORE._signature = None


def test_quota_stress_tpm_pacing_and_rpd_hard_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Quota stress check: TPM pacing stays <= 24,000 TPM and stops cleanly at 900 RPD."""
    monkeypatch.setattr(
        rag_embeddings,
        "load_settings",
        lambda: RuntimeSettings(gemini_api_key="test-gemini-placeholder", openrouter_api_key=""),
    )

    # Part 1: TPM Stress Test (~60,000 tokens across 6 batches -> must pace <= 24,000 TPM)
    now = 1000.0
    sleeps: list[float] = []
    dispatched: list[tuple[float, int]] = []

    def fake_clock() -> float:
        return now

    def spy_sleep(seconds: float) -> None:
        nonlocal now
        sleeps.append(seconds)
        now += seconds

    class _TpmStressModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            batch_tokens = sum(
                estimate_tokens(c.parts[0].text) for c in contents
            )
            dispatched.append((now, batch_tokens))
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=_fake_vec(float(i + 1) * 0.001))
                    for i in range(len(contents))
                ]
            )

    class _TpmStressClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = _TpmStressModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", _TpmStressClient)

    db_tpm = RagDatabase(tmp_path / "quota_tpm_stress.db")
    limiter_tpm = _TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM, clock_fn=fake_clock)
    # 60 chunks x 4,000 chars = 60,000 estimated tokens; batch_size=10 -> 6 batches x 10,000 tokens
    large_texts = [("FilmTec RO membrane specification chunk. " * 100)[:4000] for _ in range(60)]
    vectors = embed_documents(
        large_texts,
        batch_size=10,
        max_tpm=DEFAULT_MAX_TPM,
        max_rpd=DEFAULT_MAX_RPD,
        db=db_tpm,
        sleep_fn=spy_sleep,
        limiter=limiter_tpm,
    )

    assert len(vectors) == 60
    assert all(v is not None and len(v) == EMBEDDING_DIM for v in vectors)
    assert len(dispatched) == 6
    assert len(sleeps) >= 2
    assert sum(sleeps) >= 120.0

    # Rolling 60-second window invariant: never exceed 24,000 TPM
    for win_start, _ in dispatched:
        window_tokens = sum(
            tok for ts, tok in dispatched if win_start <= ts < win_start + 60.0
        )
        assert window_tokens <= DEFAULT_MAX_TPM

    # Part 2: RPD Hard-Stop Stress Test at 900 RPD
    db_rpd = RagDatabase(tmp_path / "quota_rpd_stress.db")
    db_rpd.increment_embed_quota(tokens=200_000, requests=895)

    rpd_calls = 0

    class _RpdStressModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            nonlocal rpd_calls
            rpd_calls += 1
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=_fake_vec(float(i + 1) * 0.002))
                    for i in range(len(contents))
                ]
            )

    class _RpdStressClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = _RpdStressModels()

    monkeypatch.setattr(rag_embeddings.genai, "Client", _RpdStressClient)

    limiter_rpd = _TokenBucketLimiter(max_tpm=DEFAULT_MAX_TPM, clock_fn=fake_clock)
    stress_texts = [f"BW30 PRO-400 stress chunk #{i} with 41 bar pressure limit." for i in range(250)]
    rpd_vectors = embed_documents(
        stress_texts,
        batch_size=25,
        max_tpm=DEFAULT_MAX_TPM,
        max_rpd=DEFAULT_MAX_RPD,
        db=db_rpd,
        sleep_fn=spy_sleep,
        limiter=limiter_rpd,
    )

    assert rpd_calls == 5  # 895 + 5 = 900 RPD hard stop
    assert db_rpd.get_today_quota_usage()["requests_used"] == 900
    assert all(v is not None for v in rpd_vectors[:125])
    assert all(v is None for v in rpd_vectors[125:])

    # Further embed_query & embed_pending_chunks calls must make 0 API calls at 900 RPD
    assert embed_query("uncached stress query", db=db_rpd, limiter=limiter_rpd) is None
    assert rpd_calls == 5

    db_rpd.upsert_document(
        {"doc_id": "stress-doc", "form_no": "STRESS-01", "title": "Stress Doc", "source_type": "custom"},
        [{"id": "s1", "page_num": 1, "content": "Emergency shutdown preservation SMBS."}],
    )
    job = db_rpd.create_ingestion_job("stress.pdf", doc_id="stress-doc", total_chunks=1)
    pending_summary = embed_pending_chunks(
        db_rpd, doc_id="stress-doc", job_id=job["job_id"], limiter=limiter_rpd
    )
    assert pending_summary == {"pending": 1, "embedded": 0, "skipped": 1}
    assert rpd_calls == 5
    final_job = db_rpd.get_ingestion_job(job["job_id"])
    assert final_job is not None
    assert final_job["status"] == "ready"
    assert db_rpd.get_today_quota_usage()["requests_used"] == 900
