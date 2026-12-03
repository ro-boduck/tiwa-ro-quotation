from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RuntimeSettings
from app.services import rag_decider, rag_guardrails, rag_knowledge


class _FakeResponse:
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
        ) -> _FakeResponse:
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


def test_pplx_decider_happy_path_and_doc_filter_thresholds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    mock_answers: dict[str, Any] = {
        "expand_id_to_en": {"noul": 0.12},
        "needs_project_context": {"noul": 0.87},
        "doc_filter": {"choice": "45-D03742-en", "confidence": 0.88},
    }

    def _handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeResponse:
        return _FakeResponse(200, {"answers": mock_answers})

    monkeypatch.setattr(
        rag_decider,
        "load_settings",
        lambda: RuntimeSettings(
            openrouter_api_key="sk-or-test-key",
            rag_decider_model="perplexity/pplx-decider-v1.3:free",
        ),
    )
    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_handler, calls))

    res = asyncio.run(
        rag_decider.decide_rag_strategy(
            "BW30 PRO-400 coupler 313198 operating limits",
            project_context={"system_type": "BWRO", "raw_tds_ppm": 2000},
            explicit_doc_id=None,
        )
    )
    assert len(calls) == 1
    assert calls[0]["url"] == "https://openrouter.ai/api/alpha/decisions"
    assert calls[0]["timeout"] == 3.0
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-or-test-key"
    assert calls[0]["json"]["model"] == "perplexity/pplx-decider-v1.3:free"
    assert set(calls[0]["json"]["questions"].keys()) == {
        "expand_id_to_en",
        "needs_project_context",
        "doc_filter",
    }

    assert res["decider_mode"] == "PPLX_DECIDER"
    assert res["expand_id_to_en"] is False
    assert res["needs_project_context"] is True
    assert res["doc_filter"] == "45-D03742-en"
    assert res["doc_filter_confidence"] == pytest.approx(0.88)

    # Low confidence (< 0.65) must NOT apply doc_filter
    mock_answers["doc_filter"] = {"choice": "45-D03742-en", "confidence": 0.64}
    res_low_conf = asyncio.run(rag_decider.decide_rag_strategy("BW30 limits"))
    assert res_low_conf["doc_filter"] is None

    # Choice "all" must NOT apply doc_filter even with high confidence
    mock_answers["doc_filter"] = {"choice": "all", "confidence": 0.99}
    res_all = asyncio.run(rag_decider.decide_rag_strategy("general RO question"))
    assert res_all["doc_filter"] is None

    # Caller-provided explicit_doc_id must prevent decider doc_filter override
    mock_answers["doc_filter"] = {"choice": "45-D03742-en", "confidence": 0.95}
    res_explicit = asyncio.run(
        rag_decider.decide_rag_strategy("query", explicit_doc_id="45-D01504-en")
    )
    assert res_explicit["doc_filter"] is None


def test_pplx_decider_fallbacks_missing_key_429_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    # 1. Missing API key -> deterministic fallback with zero HTTP calls
    monkeypatch.setattr(
        rag_decider,
        "load_settings",
        lambda: RuntimeSettings(openrouter_api_key=""),
    )
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_mock_async_client(
            lambda *_args: _FakeResponse(200, {}),
            calls,
        ),
    )

    fb_no_key = asyncio.run(
        rag_decider.decide_rag_strategy(
            "batas klorin", project_context={"system_type": "BWRO"}
        )
    )
    assert calls == []
    assert fb_no_key["decider_mode"] == "DETERMINISTIC_FALLBACK"
    assert fb_no_key["expand_id_to_en"] is True
    assert fb_no_key["needs_project_context"] is True
    assert fb_no_key["doc_filter"] is None

    fb_no_ctx = asyncio.run(rag_decider.decide_rag_strategy("batas klorin"))
    assert fb_no_ctx["needs_project_context"] is False

    # 2. HTTP 429 rate limit -> deterministic fallback
    monkeypatch.setattr(
        rag_decider,
        "load_settings",
        lambda: RuntimeSettings(openrouter_api_key="sk-or-test-key"),
    )
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_mock_async_client(
            lambda *_args: _FakeResponse(429, {"error": "rate_limited"}),
            calls,
        ),
    )
    fb_429 = asyncio.run(
        rag_decider.decide_rag_strategy(
            "batas klorin", project_context={"system_type": "BWRO"}
        )
    )
    assert len(calls) == 1
    assert fb_429["decider_mode"] == "DETERMINISTIC_FALLBACK"
    assert fb_429["expand_id_to_en"] is True
    assert fb_429["needs_project_context"] is True
    assert fb_429["doc_filter"] is None

    # 3. Timeout exception -> deterministic fallback
    def _timeout_handler(*_args: Any) -> _FakeResponse:
        raise httpx.ReadTimeout("decider timed out")

    monkeypatch.setattr(
        httpx, "AsyncClient", _make_mock_async_client(_timeout_handler, calls)
    )
    fb_timeout = asyncio.run(rag_decider.decide_rag_strategy("batas klorin"))
    assert fb_timeout["decider_mode"] == "DETERMINISTIC_FALLBACK"
    assert fb_timeout["expand_id_to_en"] is True
    assert fb_timeout["needs_project_context"] is False
    assert fb_timeout["doc_filter"] is None


def test_build_project_anomaly_context_extracts_lab_anomalies_without_pii() -> None:
    project_ctx = {
        "proposal_no": "TIWA-2026-099",
        "client_name": "PT Rahasia Client Sejahtera",
        "attn_name": "Ibu Sari Rahasia",
        "client_address": "Jl. Rahasia No. 88 Jakarta",
        "contact_phone": "081299998888",
        "contact_email": "sari@rahasiaclient.co.id",
        "system_type": "BWRO",
        "capacity_m3_day": 120,
        "raw_tds_ppm": 3500,
        "lab_params_json": {
            "chlorine_ppm": 0.35,
            "turbidity_ntu": 2.4,
            "sdi": 4.2,
            "hardness_ppm": 180,
            "silica_ppm": 35,
            "chloride_ppm": 420,
        },
        "projection_params_json": {"membrane_model": "BW30 PRO-400"},
    }

    extra_terms, prompt_summary = rag_decider.build_project_anomaly_context(project_ctx)
    terms_low = extra_terms.lower()
    for expected in (
        "dechlorination",
        "smbs",
        "turbidity",
        "sdi",
        "hardness",
        "silica",
        "tds",
        "chloride",
        "904l",
    ):
        assert expected in terms_low

    for pii_val in (
        "PT Rahasia Client Sejahtera",
        "Ibu Sari Rahasia",
        "Jl. Rahasia No. 88 Jakarta",
        "081299998888",
        "sari@rahasiaclient.co.id",
        "TIWA-2026-099",
    ):
        assert pii_val not in extra_terms
        assert pii_val not in prompt_summary

    assert "BW30 PRO-400" in prompt_summary
    assert "0.35" in prompt_summary
    assert "180" in prompt_summary

    # Clean water parameters below thresholds should yield empty extra_search_terms
    clean_terms, clean_summary = rag_decider.build_project_anomaly_context(
        {
            "system_type": "BWRO",
            "raw_tds_ppm": 1200,
            "lab_params_json": {
                "chlorine_ppm": 0.0,
                "turbidity_ntu": 0.4,
                "sdi": 2.0,
                "hardness_ppm": 50,
                "silica_ppm": 10,
                "chloride_ppm": 100,
            },
        }
    )
    assert clean_terms == ""
    assert "tidak ada parameter di atas ambang batas" in clean_summary


def test_answer_rag_question_deepseek_synthesis_guardrail_and_pii_exclusion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_custom = tmp_path / "custom_decider_ds.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    rag_knowledge._STORE._signature = None

    settings = RuntimeSettings(
        openrouter_api_key="sk-or-deepseek-test",
        gemini_api_key="",
        openai_api_key="",
        rag_main_model="deepseek/deepseek-v4.1-flash",
        rag_decider_model="perplexity/pplx-decider-v1.3:free",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: settings)

    # First retrieve real sources so our mocked DeepSeek answer can cite an exact retrieved (form_no, page_num)
    real_hits = rag_knowledge.search_knowledge(
        "free chlorine dechlorination SMBS 0.1 ppm", top_k=3, doc_id="45-D01504-en"
    )
    assert len(real_hits) >= 1
    valid_form = real_hits[0]["form_no"]
    valid_page = real_hits[0]["page_num"]
    valid_section = real_hits[0]["section"]

    calls: list[dict[str, Any]] = []

    def _handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeResponse:
        if url == "https://openrouter.ai/api/alpha/decisions":
            return _FakeResponse(
                200,
                {
                    "answers": {
                        "expand_id_to_en": {"noul": 0.91},
                        "needs_project_context": {"noul": 0.85},
                        "doc_filter": {"choice": "45-D01504-en", "confidence": 0.92},
                    }
                },
            )
        if url == "https://openrouter.ai/api/v1/chat/completions":
            llm_json = {
                "answer": (
                    f"Batas klorin bebas pada membran poliamida adalah < 0.1 ppm "
                    f"[Form {valid_form}, Sec. {valid_section}, Hal. {valid_page}]. "
                    "Nilai fiktif tidak boleh lolos [Form 99-FAKE, Sec. Bogus, Hal. 999]."
                ),
                "key_takeaways": [
                    f"Wajib deklorinasi SMBS sebelum RO [Form {valid_form}, Sec. {valid_section}, Hal. {valid_page}]",
                    "Takeaway palsu [Form 99-FAKE, Sec. Bogus, Hal. 999]",
                    "[Form 99-FAKE, Hal. 999]",
                ],
            }
            return _FakeResponse(
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": f"```json\n{json.dumps(llm_json)}\n```"
                            }
                        }
                    ]
                },
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_handler, calls))

    try:
        res = asyncio.run(
            rag_knowledge.answer_rag_question(
                "Berapa batas klorin bebas untuk proyek ini?",
                project_context={
                    "proposal_no": "TIWA-SECRET-01",
                    "client_name": "PT Klien Rahasia Banget",
                    "attn_name": "Bpk Rahasia",
                    "contact_email": "rahasia@client.id",
                    "system_type": "BWRO",
                    "capacity_m3_day": 96,
                    "raw_tds_ppm": 2500,
                    "lab_params_json": {"chlorine_ppm": 0.4, "hardness_ppm": 180},
                    "projection_params_json": {"membrane_model": "BW30 PRO-400"},
                },
                top_k=3,
            )
        )

        assert len(calls) == 2
        decider_call, synth_call = calls
        assert decider_call["url"] == "https://openrouter.ai/api/alpha/decisions"
        assert synth_call["url"] == "https://openrouter.ai/api/v1/chat/completions"
        assert synth_call["timeout"] == 90.0
        assert synth_call["json"]["model"] == "deepseek/deepseek-v4.1-flash"
        assert synth_call["json"]["reasoning"] == {"effort": "high", "exclude": True}
        assert synth_call["json"]["max_tokens"] == 8192
        assert synth_call["json"]["response_format"] == {"type": "json_object"}
        assert synth_call["json"]["temperature"] == 0.1

        # Verify zero client PII leaked into either decider state or synthesis prompt
        decider_state = decider_call["json"]["state"]
        synth_msgs = synth_call["json"]["messages"]
        assert synth_msgs[0]["role"] == "system"
        synth_prompt = synth_msgs[-1]["content"]
        for pii in ("PT Klien Rahasia Banget", "Bpk Rahasia", "rahasia@client.id", "TIWA-SECRET-01"):
            assert pii not in decider_state
            assert pii not in synth_prompt

        assert "Klorin bebas=0.4 ppm" in synth_prompt
        assert "Hardness tinggi=180 ppm" in synth_prompt

        assert res["mode"] == "LLM_RAG"
        assert f"[Form {valid_form}, Sec. {valid_section}, Hal. {valid_page}]" in res["answer"]
        assert "99-FAKE" not in res["answer"]
        assert "Nilai fiktif tidak boleh lolos." in res["answer"]
        assert len(res["key_takeaways"]) == 2
        assert all("99-FAKE" not in tk for tk in res["key_takeaways"])
        assert set(res.keys()) == {
            "query",
            "mode",
            "answer",
            "key_takeaways",
            "sources",
            "total_indexed_chunks",
        }
    finally:
        rag_knowledge._STORE._signature = None


def test_answer_rag_question_extractive_fallback_and_unfiltered_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_custom = tmp_path / "custom_fallback.json"
    monkeypatch.setattr(rag_knowledge, "CUSTOM_INDEX_PATH", tmp_custom)
    monkeypatch.setattr(rag_knowledge._STORE, "_embed_query_fn", lambda q, db=None: None)
    rag_knowledge._STORE._signature = None

    settings = RuntimeSettings(
        openrouter_api_key="sk-or-test-key",
        gemini_api_key="",
        openai_api_key="",
        rag_enable_reranker=False,
    )
    monkeypatch.setattr(rag_knowledge, "load_settings", lambda: settings)

    calls: list[dict[str, Any]] = []

    def _failing_handler(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float | None,
    ) -> _FakeResponse:
        if url == "https://openrouter.ai/api/alpha/decisions":
            # Force decider to pick non-existent doc filter to test unfiltered retry!
            return _FakeResponse(
                200,
                {
                    "answers": {
                        "expand_id_to_en": {"noul": 0.9},
                        "needs_project_context": {"noul": 0.1},
                        "doc_filter": {"choice": "NON-EXISTENT-DOC", "confidence": 0.95},
                    }
                },
            )
        # Simulate DeepSeek HTTP 503 failure
        return _FakeResponse(503, {"error": "service unavailable"})

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_failing_handler, calls))

    try:
        res = asyncio.run(
            rag_knowledge.answer_rag_question(
                "BW30 PRO-400 coupler 313198 salt rejection",
                top_k=3,
            )
        )
        assert res["mode"] == "EXTRACTIVE_RAG"
        assert len(res["sources"]) >= 1
        assert any("313198" in s["content"] for s in res["sources"])
        assert "Ringkasan teknis" in res["answer"]

        # Verify fallback to call_llm_json when Gemini key is set and DeepSeek fails
        monkeypatch.setattr(
            rag_knowledge,
            "load_settings",
            lambda: RuntimeSettings(
                openrouter_api_key="sk-or-test-key",
                gemini_api_key="gem-test-key",
                openai_api_key="",
                rag_enable_reranker=False,
            ),
        )
        real_page = res["sources"][0]["page_num"]
        real_form = res["sources"][0]["form_no"]

        async def _fake_call_llm_json(prompt: str) -> dict[str, Any]:
            return {
                "answer": f"Coupler 313198 digunakan untuk interkoneksi [Form {real_form}, Page {real_page}].",
                "key_takeaways": [f"Part 313198 [Form {real_form}, Hal. {real_page}]"],
            }

        monkeypatch.setattr(rag_knowledge, "call_llm_json", _fake_call_llm_json)
        res_gem = asyncio.run(
            rag_knowledge.answer_rag_question(
                "BW30 PRO-400 coupler 313198",
                top_k=3,
            )
        )
        assert res_gem["mode"] == "LLM_RAG"
        assert "313198" in res_gem["answer"]
    finally:
        rag_knowledge._STORE._signature = None


def test_verify_and_clean_citations_guardrail() -> None:
    sources = [
        {
            "form_no": "45-D01504-en",
            "doc_id": "45-D01504-en",
            "page_num": 26,
            "section": "2.6.3 Dechlorination",
            "content": "Free chlorine tolerance < 0.1 ppm.",
        },
        {
            "form_no": "45-D03742-en",
            "doc_id": "45-D03742-en",
            "page_num": 1,
            "section": "Product Specifications",
            "content": "BW30 PRO-400 coupler 313198.",
        },
    ]

    # 1. All valid citations (canonical + Page/p. variants + case-insensitive form_no)
    valid_text = (
        "Batas klorin bebas < 0.1 ppm [Form 45-D01504-en, Sec. 2.6.3 Dechlorination, Hal. 26]. "
        "Gunakan coupler 313198 [form 45-d03742-en, Page 1] dan seal [Form 45-D03742-en, p. 1]."
    )
    cleaned_ok, tk_ok, metrics_ok = rag_guardrails.verify_and_clean_citations(
        valid_text,
        sources,
        takeaways=["Klorin < 0.1 ppm [Form 45-D01504-en, Hal. 26]"],
    )
    assert cleaned_ok == valid_text
    assert tk_ok == ["Klorin < 0.1 ppm [Form 45-D01504-en, Hal. 26]"]
    assert metrics_ok == {
        "total_citations": 4,
        "verified_citations": 4,
        "removed_citations": 0,
        "faithfulness": 1.0,
    }

    # 2. Mixed valid and hallucinated citations (fake form, wrong page, cross-document page mismatch, missing page)
    mixed_text = (
        "Batas klorin < 0.1 ppm [Form 45-D01504-en, Sec. 2.6.3 Dechlorination, Hal. 26]. "
        "Klaim palsu satu [Form 99-FAKE, Sec. X, Hal. 12], "
        "klaim tanpa halaman [Form 99-FAKE, Sec. Unknown], "
        "klaim halaman salah [Form 45-D01504-en, Sec. X, Hal. 999], "
        "dan silang dokumen [Form 45-D03742-en, Sec. Y, Hal. 26]."
    )
    cleaned_mix, tk_mix, metrics_mix = rag_guardrails.verify_and_clean_citations(
        mixed_text,
        sources,
        takeaways=[
            "Valid point [Form 45-D01504-en, Sec. 2.6.3, Hal. 26]",
            "Fake point [Form 99-FAKE, Hal. 5]",
            "[Form 45-D01504-en, Sec. X, Hal. 999]",
        ],
    )
    assert "[Form 45-D01504-en, Sec. 2.6.3 Dechlorination, Hal. 26]" in cleaned_mix
    assert "99-FAKE" not in cleaned_mix
    assert "Hal. 999" not in cleaned_mix
    assert "45-D03742-en, Sec. Y, Hal. 26" not in cleaned_mix
    assert " ," not in cleaned_mix
    assert " ." not in cleaned_mix
    assert cleaned_mix == (
        "Batas klorin < 0.1 ppm [Form 45-D01504-en, Sec. 2.6.3 Dechlorination, Hal. 26]. "
        "Klaim palsu satu, klaim tanpa halaman, klaim halaman salah, dan silang dokumen."
    )
    assert tk_mix == [
        "Valid point [Form 45-D01504-en, Sec. 2.6.3, Hal. 26]",
        "Fake point",
    ]
    assert metrics_mix["total_citations"] == 8
    assert metrics_mix["verified_citations"] == 2
    assert metrics_mix["removed_citations"] == 6
    assert metrics_mix["faithfulness"] == pytest.approx(2 / 8, abs=1e-4)

    # 3. IEEE numeric citations [1], [1, 2] keep valid indices (1..len(sources)) and strip out-of-range [99]
    ieee_text = "Klorin bebas < 0.1 ppm [1], coupler 313198 [1, 2], dan angka palsu [99] atau [2, 88]."
    cleaned_ieee, tk_ieee, metrics_ieee = rag_guardrails.verify_and_clean_citations(
        ieee_text,
        sources,
        takeaways=["Valid IEEE [1]", "Invalid IEEE [99]"],
    )
    assert cleaned_ieee == "Klorin bebas < 0.1 ppm [1], coupler 313198 [1, 2], dan angka palsu atau [2]."
    assert tk_ieee == ["Valid IEEE [1]", "Invalid IEEE"]
    assert metrics_ieee["total_citations"] == 8
    assert metrics_ieee["verified_citations"] == 5
    assert metrics_ieee["removed_citations"] == 3
    assert metrics_ieee["faithfulness"] == pytest.approx(5 / 8, abs=1e-4)
