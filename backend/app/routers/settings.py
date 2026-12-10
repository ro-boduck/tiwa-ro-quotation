from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import log_audit, require_roles
from app.config import load_settings, save_settings
from app.database import get_db
from app.models import User
from app.schemas import SettingsUpdate


router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _mask(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * len(secret)
    return secret[:4] + "*" * (len(secret) - 8) + secret[-4:]


@router.get("")
def get_settings(_dev: User = Depends(require_roles("DEVELOPER"))) -> dict[str, Any]:
    s = load_settings()
    return {
        "llm_provider": s.llm_provider,
        "gemini_model": s.gemini_model,
        "gemini_decision_model": s.gemini_decision_model,
        "openai_model": s.openai_model,
        "rag_main_model": s.rag_main_model,
        "quotation_llm_model": s.quotation_llm_model,
        "deepseek_reasoning_effort": s.deepseek_reasoning_effort,
        "rag_decider_model": s.rag_decider_model,
        "rag_embed_model": s.rag_embed_model,
        "rag_enable_reranker": s.rag_enable_reranker,
        "has_gemini_api_key": bool(s.gemini_api_key),
        "has_openai_api_key": bool(s.openai_api_key),
        "has_serper_api_key": bool(s.serper_api_key),
        "has_openrouter_api_key": bool(s.openrouter_api_key),
        "gemini_api_key_masked": _mask(s.gemini_api_key),
        "openai_api_key_masked": _mask(s.openai_api_key),
        "serper_api_key_masked": _mask(s.serper_api_key),
        "openrouter_api_key_masked": _mask(s.openrouter_api_key),
        "default_markup_material": s.default_markup_material,
        "default_markup_labor": s.default_markup_labor,
        "ppn_rate": s.ppn_rate,
        "approval_threshold_idr": s.approval_threshold_idr,
        "require_director_approval": s.require_director_approval,
        "quote_validity_days": s.quote_validity_days,
        "min_gross_margin_pct": s.min_gross_margin_pct,
        "price_max_age_days": s.price_max_age_days,
        "allow_external_llm_client_pii": s.allow_external_llm_client_pii,
        "camoufox_enabled": s.camoufox_enabled,
        "camoufox_max_steps": s.camoufox_max_steps,
        "camoufox_timeout_seconds": s.camoufox_timeout_seconds,
        "camoufox_headless": s.camoufox_headless,
        "camoufox_block_images": s.camoufox_block_images,
        "bom_planner_mode": s.bom_planner_mode,
        "enable_llm_decision_audit": s.enable_llm_decision_audit,
    }


@router.put("")
def update_settings(
    payload: SettingsUpdate,
    dev: User = Depends(require_roles("DEVELOPER")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    # Ignore empty string overwrites on keys if user did not change masked input
    for key_field in ("gemini_api_key", "openai_api_key", "serper_api_key", "openrouter_api_key"):
        if key_field in updates and updates[key_field] == "__KEEP__":
            del updates[key_field]
    save_settings(updates)
    redacted_keys = [k for k in updates.keys()]
    log_audit(db, user=dev, action="UPDATE_SETTINGS", detail={"updated_fields": redacted_keys})
    db.commit()
    return get_settings(dev)
