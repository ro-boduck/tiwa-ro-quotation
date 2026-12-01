"""Quota-safe embedding client (Gemini Embedding 2 + OpenRouter fallback) for FilmTec™ RAG v2."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from collections import deque
from typing import Any, Callable

import httpx
from google import genai
from google.genai import types

from app import config as _app_config
from app.services.rag_db import EMBEDDING_DIM, RagDatabase

logger = logging.getLogger(__name__)

DEFAULT_MAX_TPM = 24000
DEFAULT_MAX_RPD = 900
DEFAULT_BATCH_SIZE = 25
DEFAULT_DIMS = 768
OPENROUTER_EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"

_DEFAULT_LOAD_SETTINGS = _app_config.load_settings
load_settings = _DEFAULT_LOAD_SETTINGS

_LIMITERS_LOCK = threading.Lock()
_LIMITERS: dict[int, "_TokenBucketLimiter"] = {}


def _get_settings() -> _app_config.RuntimeSettings:
    if load_settings is not _DEFAULT_LOAD_SETTINGS:
        return load_settings()
    return _app_config.load_settings()


def normalize_query_for_cache(text: str) -> str:
    """Normalize query text for deterministic embedding cache keys."""
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def compute_query_hash(text: str, dims: int = DEFAULT_DIMS) -> str:
    """Compute SHA-256 cache key over embedding dimensionality and normalized query."""
    normalized = normalize_query_for_cache(text)
    payload = f"{int(dims)}:{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def estimate_tokens(text: str) -> int:
    """Conservative character-to-token estimate (~4 chars/token, minimum 1)."""
    return max(1, len(text or "") // 4)


class _TokenBucketLimiter:
    """Thread-safe TPM limiter enforcing <= max_tpm tokens per 60-second rolling window."""

    def __init__(
        self,
        max_tpm: int = DEFAULT_MAX_TPM,
        *,
        window_seconds: float = 60.0,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_tpm = max(1, int(max_tpm))
        self.window_seconds = float(window_seconds)
        self._clock_fn = clock_fn
        self._lock = threading.Lock()
        self._events: deque[tuple[float, int]] = deque()
        self._virtual_now: float = 0.0

    def _entry_expiry(self, ts: float, tok: int) -> float:
        factor = max(1.0, float(tok) / float(self.max_tpm))
        return ts + self.window_seconds * factor

    def acquire(
        self,
        tokens: int,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> float:
        """Reserve token budget, sleeping via sleep_fn if rolling TPM would exceed max_tpm."""
        needed = max(1, int(tokens))
        with self._lock:
            now = max(float(self._clock_fn()), self._virtual_now)
            while self._events and self._entry_expiry(self._events[0][0], self._events[0][1]) <= now:
                self._events.popleft()

            used = sum(tok for _, tok in self._events)
            wait_s = 0.0
            if used > 0 and used + needed > self.max_tpm:
                target_now = now
                sim_used = used
                for ev_ts, ev_tok in self._events:
                    if sim_used + needed <= self.max_tpm:
                        break
                    target_now = max(target_now, self._entry_expiry(ev_ts, ev_tok))
                    sim_used -= ev_tok
                wait_s = max(0.0, target_now - now)
                if wait_s > 0.0:
                    sleep_fn(wait_s)
                    now = max(float(self._clock_fn()), target_now)
                    while self._events and self._entry_expiry(self._events[0][0], self._events[0][1]) <= now:
                        self._events.popleft()

            self._events.append((now, needed))
            self._virtual_now = now
            return wait_s


def _get_limiter(max_tpm: int) -> _TokenBucketLimiter:
    key = max(1, int(max_tpm))
    with _LIMITERS_LOCK:
        limiter = _LIMITERS.get(key)
        if limiter is None:
            limiter = _TokenBucketLimiter(max_tpm=key)
            _LIMITERS[key] = limiter
        return limiter


def _resolve_gemini_model(raw_model: str) -> str:
    cleaned = (raw_model or "gemini-embedding-2").strip()
    if cleaned.startswith("google/"):
        cleaned = cleaned.split("/", 1)[1]
    return cleaned or "gemini-embedding-2"


def _resolve_openrouter_model(raw_model: str) -> str:
    cleaned = (raw_model or "gemini-embedding-2").strip()
    if "/" in cleaned:
        return cleaned
    return f"google/{cleaned}"


def _embed_via_gemini(
    texts: list[str],
    *,
    api_key: str,
    model_name: str,
    task_type: str,
    dims: int,
) -> list[list[float]] | None:
    try:
        client = genai.Client(api_key=api_key)
        contents = [
            types.Content(parts=[types.Part(text=t if t else " ")])
            for t in texts
        ]
        response = client.models.embed_content(
            model=_resolve_gemini_model(model_name),
            contents=contents,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=int(dims),
            ),
        )
        raw_embeddings = getattr(response, "embeddings", None) or []
        if len(raw_embeddings) != len(texts):
            logger.warning(
                "Gemini embed_content count mismatch: expected=%d got=%d",
                len(texts),
                len(raw_embeddings),
            )
            return None

        vectors: list[list[float]] = []
        for item in raw_embeddings:
            vals = getattr(item, "values", None)
            if vals is None and isinstance(item, dict):
                vals = item.get("values")
            if not vals or len(vals) != dims:
                logger.warning("Gemini embedding dimensionality mismatch (expected %d)", dims)
                return None
            vectors.append([float(v) for v in vals])
        return vectors
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gemini embedding request failed: %s", type(exc).__name__)
        return None


def _embed_via_openrouter(
    texts: list[str],
    *,
    api_key: str,
    model_name: str,
    dims: int,
) -> list[list[float]] | None:
    try:
        payload = {
            "model": _resolve_openrouter_model(model_name),
            "input": [t if t else " " for t in texts],
            "dimensions": int(dims),
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(OPENROUTER_EMBEDDINGS_URL, json=payload, headers=headers)
            resp.raise_for_status()
            body = resp.json()

        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list) or len(data) != len(texts):
            logger.warning("OpenRouter embedding count mismatch")
            return None

        ordered = sorted(
            enumerate(data),
            key=lambda pair: int(pair[1].get("index", pair[0])) if isinstance(pair[1], dict) else pair[0],
        )
        vectors: list[list[float]] = []
        for _, item in ordered:
            emb = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(emb, list) or len(emb) != dims:
                logger.warning("OpenRouter embedding dimensionality mismatch (expected %d)", dims)
                return None
            vectors.append([float(v) for v in emb])
        return vectors
    except Exception as exc:  # noqa: BLE001
        logger.warning("OpenRouter embedding request failed: %s", type(exc).__name__)
        return None


def _call_provider_embeddings(
    texts: list[str],
    *,
    task_type: str,
    dims: int,
    gemini_key: str,
    openrouter_key: str,
    model_name: str,
) -> list[list[float]] | None:
    if gemini_key:
        vectors = _embed_via_gemini(
            texts,
            api_key=gemini_key,
            model_name=model_name,
            task_type=task_type,
            dims=dims,
        )
        if vectors is not None:
            return vectors

    if openrouter_key:
        return _embed_via_openrouter(
            texts,
            api_key=openrouter_key,
            model_name=model_name,
            dims=dims,
        )
    return None


def embed_query(
    text: str,
    *,
    dims: int = DEFAULT_DIMS,
    db: RagDatabase | None = None,
    max_tpm: int = DEFAULT_MAX_TPM,
    max_rpd: int = DEFAULT_MAX_RPD,
    sleep_fn: Callable[[float], None] = time.sleep,
    limiter: _TokenBucketLimiter | None = None,
) -> list[float] | None:
    """Embed a single search query with cache lookup, RPD cap, and TPM pacing."""
    if not text or not text.strip():
        return None

    norm_query = normalize_query_for_cache(text)
    q_hash = compute_query_hash(text, dims=dims)

    if db is not None:
        cached = db.get_cached_query_embedding(q_hash)
        if cached is not None:
            return cached

        usage = db.get_today_quota_usage()
        if int(usage.get("requests_used", 0)) >= max_rpd:
            logger.warning("Daily embedding RPD limit (%d) reached; skipping query embedding", max_rpd)
            return None

    settings = _get_settings()
    gemini_key = (settings.gemini_api_key or "").strip()
    openrouter_key = (settings.openrouter_api_key or "").strip()
    if not gemini_key and not openrouter_key:
        return None

    est_tokens = estimate_tokens(text)
    active_limiter = limiter if limiter is not None else _get_limiter(max_tpm)
    active_limiter.acquire(est_tokens, sleep_fn=sleep_fn)

    vectors = _call_provider_embeddings(
        [text],
        task_type="RETRIEVAL_QUERY",
        dims=dims,
        gemini_key=gemini_key,
        openrouter_key=openrouter_key,
        model_name=settings.rag_embed_model or "gemini-embedding-2",
    )
    if not vectors:
        return None

    vec = vectors[0]
    if db is not None:
        db.increment_embed_quota(tokens=est_tokens, requests=1)
        if len(vec) == EMBEDDING_DIM:
            db.save_cached_query_embedding(q_hash, norm_query, vec)
    return vec


def _iter_safe_batches(
    texts: list[str], *, batch_size: int, max_tpm: int
) -> list[tuple[int, list[str]]]:
    """Slice texts into batches bounded by both batch_size and max_tpm tokens."""
    eff_size = max(1, int(batch_size))
    batches: list[tuple[int, list[str]]] = []
    idx = 0
    total = len(texts)

    while idx < total:
        cur_batch: list[str] = []
        cur_tokens = 0
        start_idx = idx
        while idx < total and len(cur_batch) < eff_size:
            t = texts[idx]
            t_tok = estimate_tokens(t)
            if cur_batch and cur_tokens + t_tok > max_tpm:
                break
            cur_batch.append(t)
            cur_tokens += t_tok
            idx += 1
        batches.append((start_idx, cur_batch))
    return batches


def embed_documents(
    texts: list[str],
    *,
    dims: int = DEFAULT_DIMS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_tpm: int = DEFAULT_MAX_TPM,
    max_rpd: int = DEFAULT_MAX_RPD,
    db: RagDatabase | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    on_batch_done: Callable[[int, int], None] | None = None,
    limiter: _TokenBucketLimiter | None = None,
) -> list[list[float] | None]:
    """Batch-embed document chunks while strictly respecting TPM and RPD quotas."""
    if not texts:
        return []

    results: list[list[float] | None] = [None] * len(texts)
    settings = _get_settings()
    gemini_key = (settings.gemini_api_key or "").strip()
    openrouter_key = (settings.openrouter_api_key or "").strip()
    if not gemini_key and not openrouter_key:
        return results

    active_limiter = limiter if limiter is not None else _get_limiter(max_tpm)
    model_name = settings.rag_embed_model or "gemini-embedding-2"
    batches = _iter_safe_batches(texts, batch_size=batch_size, max_tpm=max_tpm)

    embedded_so_far = 0
    for start_idx, batch_texts in batches:
        if db is not None:
            usage = db.get_today_quota_usage()
            if int(usage.get("requests_used", 0)) >= max_rpd:
                logger.warning(
                    "Daily embedding RPD limit (%d) reached; stopping batch embedding cleanly",
                    max_rpd,
                )
                break

        batch_tokens = sum(estimate_tokens(t) for t in batch_texts)
        active_limiter.acquire(batch_tokens, sleep_fn=sleep_fn)

        vectors = _call_provider_embeddings(
            batch_texts,
            task_type="RETRIEVAL_DOCUMENT",
            dims=dims,
            gemini_key=gemini_key,
            openrouter_key=openrouter_key,
            model_name=model_name,
        )
        if not vectors or len(vectors) != len(batch_texts):
            break

        for offset, vec in enumerate(vectors):
            results[start_idx + offset] = vec

        if db is not None:
            db.increment_embed_quota(tokens=batch_tokens, requests=1)

        embedded_so_far += len(batch_texts)
        if on_batch_done is not None:
            on_batch_done(embedded_so_far, len(texts))

    return results


def embed_pending_chunks(
    db: RagDatabase,
    doc_id: str | None = None,
    *,
    job_id: str | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_tpm: int = DEFAULT_MAX_TPM,
    max_rpd: int = DEFAULT_MAX_RPD,
    sleep_fn: Callable[[float], None] = time.sleep,
    limiter: _TokenBucketLimiter | None = None,
) -> dict[str, int]:
    """Embed all unembedded chunks in RagDatabase and optionally track job progress."""
    pending = db.get_unembedded_chunks(doc_id=doc_id, limit=5000)
    total_pending = len(pending)

    job_total = total_pending
    already_embedded = 0
    if job_id is not None:
        existing_job = db.get_ingestion_job(job_id)
        if existing_job and int(existing_job.get("total_chunks", 0)) > total_pending:
            job_total = int(existing_job["total_chunks"])
            already_embedded = job_total - total_pending
        db.update_ingestion_job(
            job_id,
            "embedding",
            total_chunks=job_total,
            embedded_chunks=already_embedded,
        )

    if total_pending == 0:
        if job_id is not None:
            db.update_ingestion_job(
                job_id,
                "ready",
                total_chunks=job_total,
                embedded_chunks=job_total,
                error_message=None,
            )
        return {"pending": 0, "embedded": 0, "skipped": 0}

    def _on_batch_done(done_count: int, _total: int) -> None:
        if job_id is not None:
            db.update_ingestion_job(
                job_id,
                "embedding",
                total_chunks=job_total,
                embedded_chunks=already_embedded + done_count,
            )

    texts = [str(chunk["content"]) for chunk in pending]
    embed_kwargs: dict[str, Any] = {
        "dims": DEFAULT_DIMS,
        "batch_size": batch_size,
        "max_tpm": max_tpm,
        "max_rpd": max_rpd,
        "db": db,
        "sleep_fn": sleep_fn,
        "on_batch_done": _on_batch_done,
    }
    if limiter is not None:
        embed_kwargs["limiter"] = limiter

    vectors = embed_documents(texts, **embed_kwargs)
    valid_items = [
        (int(chunk["chunk_id"]), vec)
        for chunk, vec in zip(pending, vectors)
        if vec is not None
    ]
    embedded_count = db.upsert_chunk_embeddings(valid_items)
    skipped_count = total_pending - embedded_count

    if job_id is not None:
        err_msg = (
            None
            if skipped_count == 0
            else f"Partial embedding: {embedded_count}/{total_pending} chunks embedded (FTS5 ready)"
        )
        db.update_ingestion_job(
            job_id,
            "ready",
            total_chunks=job_total,
            embedded_chunks=already_embedded + embedded_count,
            error_message=err_msg,
        )

    return {
        "pending": total_pending,
        "embedded": embedded_count,
        "skipped": skipped_count,
    }
