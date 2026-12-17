from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
ASSETS_MEDIA_DIR = BASE_DIR / "assets" / "media"
RUNTIME_SETTINGS_PATH = DATA_DIR / "runtime_settings.json"
RAG_DB_PATH = DATA_DIR / "rag_knowledge.db"
SECRET_KEY_PATH = DATA_DIR / ".secret.key"
AUTH_SECRET_PATH = DATA_DIR / ".auth.key"

SECRET_FIELDS = ("gemini_api_key", "openai_api_key", "serper_api_key", "openrouter_api_key")
ENC_PREFIX = "enc::"

for d in (DATA_DIR, RAW_DATA_DIR, UPLOADS_DIR, EXPORTS_DIR, ASSETS_MEDIA_DIR):
    d.mkdir(parents=True, exist_ok=True)


def _get_fernet() -> Fernet:
    env_key = os.getenv("TIWA_MASTER_KEY", "").strip()
    if env_key:
        return Fernet(env_key.encode("utf-8"))
    if os.getenv("TIWA_ENV", "").strip().lower() == "production":
        raise RuntimeError("TIWA_MASTER_KEY wajib disetel pada mode production.")
    if SECRET_KEY_PATH.exists():
        key = SECRET_KEY_PATH.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        SECRET_KEY_PATH.write_bytes(key)
        try:
            os.chmod(SECRET_KEY_PATH, 0o600)
        except OSError:
            pass
    return Fernet(key)


def get_auth_secret() -> str:
    env_s = os.getenv("TIWA_AUTH_SECRET", "").strip()
    if env_s:
        return env_s
    if os.getenv("TIWA_ENV", "").strip().lower() == "production":
        raise RuntimeError("TIWA_AUTH_SECRET wajib disetel pada mode production.")
    if AUTH_SECRET_PATH.exists():
        return AUTH_SECRET_PATH.read_text(encoding="utf-8").strip()
    secret = Fernet.generate_key().decode("utf-8")
    AUTH_SECRET_PATH.write_text(secret, encoding="utf-8")
    try:
        os.chmod(AUTH_SECRET_PATH, 0o600)
    except OSError:
        pass
    return secret


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    if plaintext.startswith(ENC_PREFIX):
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{ENC_PREFIX}{token}"


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(ENC_PREFIX):
        return value
    token = value[len(ENC_PREFIX) :].encode("utf-8")
    try:
        return _get_fernet().decrypt(token).decode("utf-8")
    except InvalidToken:
        return ""


class RuntimeSettings(BaseModel):
    database_url: str = os.getenv(
        "TIWA_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'tiwa_ro.db').as_posix()}"
    )
    llm_provider: str = os.getenv("LLM_PROVIDER", "openrouter")  # "openrouter" | "gemini" | "openai"
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gemini_decision_model: str = os.getenv("GEMINI_DECISION_MODEL", "gemini-decision-1")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    serper_api_key: str = os.getenv("SERPER_API_KEY", "")
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    rag_main_model: str = os.getenv("RAG_MAIN_MODEL", "deepseek/deepseek-v4.1-flash")
    quotation_llm_model: str = os.getenv("QUOTATION_LLM_MODEL", "deepseek/deepseek-v4.1-flash")
    deepseek_reasoning_effort: str = os.getenv("DEEPSEEK_REASONING_EFFORT", "high")
    rag_decider_model: str = os.getenv("RAG_DECIDER_MODEL", "perplexity/pplx-decider-v1.3:free")
    rag_embed_model: str = os.getenv("RAG_EMBED_MODEL", "gemini-embedding-2")
    rag_enable_reranker: bool = os.getenv("RAG_ENABLE_RERANKER", "false").lower() == "true"
    default_markup_material: float = 1.8
    default_markup_labor: float = 2.0
    ppn_rate: float = 0.11
    approval_threshold_idr: float = 1_500_000_000.0
    require_director_approval: bool = True
    quote_validity_days: int = 30
    min_gross_margin_pct: float = 25.0
    price_max_age_days: int = 60
    max_upload_size_mb: int = 15
    allow_external_llm_client_pii: bool = False
    camoufox_enabled: bool = os.getenv("CAMOUFOX_ENABLED", "true").lower() == "true"
    camoufox_max_steps: int = int(os.getenv("CAMOUFOX_MAX_STEPS", "6"))
    camoufox_timeout_seconds: int = int(os.getenv("CAMOUFOX_TIMEOUT_SECONDS", "75"))
    camoufox_headless: bool = os.getenv("CAMOUFOX_HEADLESS", "true").lower() == "true"
    camoufox_block_images: bool = os.getenv("CAMOUFOX_BLOCK_IMAGES", "true").lower() == "true"
    bom_planner_mode: str = os.getenv("BOM_PLANNER_MODE", "hybrid")  # "hybrid" | "deterministic"
    enable_llm_decision_audit: bool = os.getenv("ENABLE_LLM_DECISION_AUDIT", "true").lower() == "true"
    bom_planner_max_retries: int = int(os.getenv("BOM_PLANNER_MAX_RETRIES", "1"))


def load_settings() -> RuntimeSettings:
    defaults = RuntimeSettings()
    if RUNTIME_SETTINGS_PATH.exists():
        try:
            raw: dict[str, Any] = json.loads(RUNTIME_SETTINGS_PATH.read_text(encoding="utf-8"))
            migrated_plaintext = False
            merged = {**defaults.model_dump()}
            for k, v in raw.items():
                if v is None:
                    continue
                if k in SECRET_FIELDS and isinstance(v, str):
                    if v and not v.startswith(ENC_PREFIX):
                        migrated_plaintext = True
                    merged[k] = decrypt_secret(v)
                else:
                    merged[k] = v
            settings = RuntimeSettings(**merged)
            if migrated_plaintext:
                save_settings({})
            return settings
        except Exception:
            return defaults
    return defaults


def save_settings(new_data: dict[str, Any]) -> RuntimeSettings:
    current = load_settings().model_dump()
    for key, val in new_data.items():
        if key in current and val is not None:
            if key in SECRET_FIELDS and isinstance(val, str):
                current[key] = decrypt_secret(val)
            else:
                current[key] = val
    settings = RuntimeSettings(**current)

    stored = settings.model_dump()
    for sf in SECRET_FIELDS:
        stored[sf] = encrypt_secret(stored.get(sf, ""))
    RUNTIME_SETTINGS_PATH.write_text(json.dumps(stored, indent=2), encoding="utf-8")
    return settings
