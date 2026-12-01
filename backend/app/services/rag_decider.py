"""Perplexity PPLX Decider router and PII-safe project anomaly context builder for FilmTec™ RAG v2."""
from __future__ import annotations

import logging
import sys
from typing import Any

import httpx

from app import config as _app_config

logger = logging.getLogger(__name__)

OPENROUTER_DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
DECIDER_TIMEOUT_SECONDS = 3.0
DOC_FILTER_CONFIDENCE_THRESHOLD = 0.65

DECIDER_QUESTIONS: dict[str, Any] = {
    "expand_id_to_en": {
        "type": "noul",
        "instructions": "Is the query in Indonesian or mixed terminology requiring ID->EN Reverse Osmosis synonym expansion?",
    },
    "needs_project_context": {
        "type": "noul",
        "instructions": "Does the query depend on active RO project water lab limits or system parameters?",
    },
    "doc_filter": {
        "type": "choice",
        "instructions": "Which FilmTec document best matches this query?",
        "criteria": {
            "all": "General RO pretreatment, hydraulics, scaling, CIP, corrosion, or multi-document query",
            "45-D01504-en": "DuPont FilmTec Technical Manual: dechlorination, SMBS, SDI, turbidity, antiscalant, CIP, SS904L/254SMO",
            "45-D03742-en": "BW30 PRO-400 Product Data Sheet: dimensions, coupler 313198, o-ring 151705, flow, salt rejection, operating limits",
        },
    },
}

_DEFAULT_LOAD_SETTINGS = _app_config.load_settings
load_settings = _DEFAULT_LOAD_SETTINGS


def _get_settings() -> _app_config.RuntimeSettings:
    if load_settings is not _DEFAULT_LOAD_SETTINGS:
        return load_settings()
    rk = sys.modules.get("app.services.rag_knowledge")
    if rk is not None and getattr(rk, "load_settings", _DEFAULT_LOAD_SETTINGS) is not _DEFAULT_LOAD_SETTINGS:
        return rk.load_settings()
    return _app_config.load_settings()


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_project_anomaly_context(project_context: dict[str, Any] | None) -> tuple[str, str]:
    """Extract PII-free RO water lab anomalies and search keywords from project_context.

    Strictly uses an allowlist of technical engineering fields so client PII
    (``client_name``, ``attn_name``, ``client_address``, ``contact_phone``,
    ``contact_email``, etc.) never enters search queries or external LLM prompts.
    """
    if not project_context or not isinstance(project_context, dict):
        return "", ""

    lab = project_context.get("lab_params_json") or project_context.get("lab_params") or {}
    if not isinstance(lab, dict):
        lab = {}
    proj = project_context.get("projection_params_json") or project_context.get("projection_params") or {}
    if not isinstance(proj, dict):
        proj = {}

    has_technical_fields = any(
        project_context.get(k) is not None
        for k in ("system_type", "capacity_m3_day", "raw_tds_ppm")
    ) or bool(lab) or bool(proj)
    if not has_technical_fields:
        return "", ""

    sys_type = str(project_context.get("system_type") or proj.get("system_type") or "BWRO").strip().upper()
    capacity = _to_float(project_context.get("capacity_m3_day"))
    raw_tds = _to_float(project_context.get("raw_tds_ppm"))
    if raw_tds is None:
        raw_tds = _to_float(lab.get("tds_ppm"))
    if raw_tds is None:
        raw_tds = _to_float(proj.get("feed_tds_ppm"))

    membrane_model = str(
        proj.get("membrane_model") or ("SW30HR" if sys_type == "SWRO" else "BW30 PRO-400")
    ).strip()

    search_tokens: list[str] = []
    seen_tokens: set[str] = set()
    anomaly_notes: list[str] = []

    def _add_terms(*words: str) -> None:
        for w in words:
            lw = w.lower()
            if lw not in seen_tokens:
                seen_tokens.add(lw)
                search_tokens.append(w)

    chlorine = _to_float(lab.get("chlorine_ppm"))
    if chlorine is not None and chlorine > 0:
        _add_terms("dechlorination", "free", "chlorine", "SMBS", "0.1", "ppm")
        anomaly_notes.append(
            f"Klorin bebas={chlorine:g} ppm (>0; batas FilmTec <0.1 ppm, wajib deklorinasi SMBS/karbon)"
        )

    turbidity = _to_float(lab.get("turbidity_ntu"))
    if turbidity is not None and turbidity > 1.0:
        _add_terms("turbidity", "NTU", "media", "filtration", "pretreatment")
        anomaly_notes.append(f"Turbidity tinggi={turbidity:g} NTU (>1.0 NTU)")

    sdi = _to_float(lab.get("sdi"))
    if sdi is not None and sdi > 3.0:
        _add_terms("SDI", "silt", "density", "index", "5", "pretreatment")
        anomaly_notes.append(f"SDI tinggi={sdi:g} (>3.0; batas manual SDI15 <5)")

    hardness = _to_float(lab.get("hardness_ppm"))
    if hardness is not None and hardness >= 100:
        _add_terms("hardness", "calcium", "carbonate", "scaling", "softener", "antiscalant", "LSI")
        anomaly_notes.append(f"Hardness tinggi={hardness:g} ppm CaCO3 (>=100 ppm; risiko kerak)")

    silica = _to_float(lab.get("silica_ppm"))
    if silica is not None and silica >= 25:
        _add_terms("silica", "SiO2", "silicate", "scaling", "polymerization")
        anomaly_notes.append(f"Silika tinggi={silica:g} ppm (>=25 ppm; risiko scaling silika)")

    if raw_tds is not None and raw_tds >= 3000:
        _add_terms("high", "TDS", "corrosion", "brackish", "seawater")
        anomaly_notes.append(f"TDS baku tinggi={raw_tds:g} ppm (>=3000 ppm)")

    chloride = _to_float(lab.get("chloride_ppm"))
    if chloride is not None and chloride >= 250:
        _add_terms("chloride", "corrosion", "stainless", "steel", "316L", "904L", "254SMO")
        anomaly_notes.append(
            f"Klorida tinggi={chloride:g} ppm (>=250 ppm; seleksi material tahan korosi 316L/904L/254SMO)"
        )

    header_parts = [f"Tipe={sys_type}"]
    if capacity is not None:
        header_parts.append(f"Kapasitas={capacity:g} m3/day")
    if raw_tds is not None:
        header_parts.append(f"TDS Baku={raw_tds:g} ppm")
    header_parts.append(f"Membran={membrane_model}")

    summary = ", ".join(header_parts)
    if anomaly_notes:
        summary += f" | Anomali Lab Air: {'; '.join(anomaly_notes)}"
    else:
        summary += " | Anomali Lab Air: tidak ada parameter di atas ambang batas"

    return " ".join(search_tokens), summary


def _deterministic_fallback(
    project_context: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "expand_id_to_en": True,
        "needs_project_context": bool(project_context),
        "doc_filter": None,
        "doc_filter_choice": "all",
        "doc_filter_confidence": 0.0,
        "decider_mode": "DETERMINISTIC_FALLBACK",
        "raw_answers": {},
    }


async def decide_rag_strategy(
    query: str,
    *,
    project_context: dict[str, Any] | None = None,
    explicit_doc_id: str | None = None,
) -> dict[str, Any]:
    """Route a FilmTec™ RAG query using OpenRouter pplx-decider with deterministic fallback."""
    clean_query = (query or "").strip()
    fallback = _deterministic_fallback(project_context)
    if not clean_query:
        return fallback

    settings = _get_settings()
    api_key = (getattr(settings, "openrouter_api_key", "") or "").strip()
    if not api_key:
        return fallback

    model = (
        getattr(settings, "rag_decider_model", "") or "perplexity/pplx-decider-v1.3:free"
    ).strip()

    _, proj_summary = build_project_anomaly_context(project_context)
    state_text = f"Query: {clean_query}"
    if proj_summary:
        state_text += f"\nProject Technical Context: {proj_summary}"

    payload = {
        "model": model,
        "state": state_text,
        "questions": DECIDER_QUESTIONS,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=DECIDER_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                OPENROUTER_DECISIONS_URL,
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("RAG decider fallback triggered (%s)", type(exc).__name__)
        return fallback

    answers = data.get("answers") if isinstance(data, dict) else None
    if not isinstance(answers, dict) or not answers:
        return fallback

    try:
        expand_obj = answers.get("expand_id_to_en")
        if isinstance(expand_obj, dict) and expand_obj.get("noul") is not None:
            expand_id_to_en = float(expand_obj["noul"]) >= 0.5
        else:
            expand_id_to_en = True

        ctx_obj = answers.get("needs_project_context")
        if isinstance(ctx_obj, dict) and ctx_obj.get("noul") is not None:
            needs_project_context = float(ctx_obj["noul"]) >= 0.5
        else:
            needs_project_context = bool(project_context)

        doc_obj = answers.get("doc_filter")
        choice = ""
        confidence = 0.0
        if isinstance(doc_obj, dict):
            raw_choice = doc_obj.get("choice")
            choice = str(raw_choice).strip() if raw_choice is not None else ""
            raw_conf = doc_obj.get("confidence")
            confidence = float(raw_conf) if raw_conf is not None else 0.0
    except (TypeError, ValueError):
        return fallback

    has_explicit_doc = bool(explicit_doc_id is not None and str(explicit_doc_id).strip())
    doc_filter: str | None = None
    if (
        not has_explicit_doc
        and choice
        and choice.lower() != "all"
        and confidence >= DOC_FILTER_CONFIDENCE_THRESHOLD
    ):
        doc_filter = choice

    return {
        "expand_id_to_en": expand_id_to_en,
        "needs_project_context": needs_project_context,
        "doc_filter": doc_filter,
        "doc_filter_choice": choice or "all",
        "doc_filter_confidence": round(confidence, 4),
        "decider_mode": "PPLX_DECIDER",
        "raw_answers": answers,
    }
