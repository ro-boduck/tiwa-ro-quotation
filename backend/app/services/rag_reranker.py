"""Optional local reranker for DuPont FilmTec™ RAG v2 retrieval results.

Supports:
- Fast no-op passthrough when disabled (default via `rag_enable_reranker=False`).
- Optional local ONNX cross-encoder inference when `RAG_RERANKER_ONNX_PATH`
  points to an existing local `.onnx` model (never performs network calls).
- Deterministic exact-token coverage + RRF score re-scoring fallback when no
  usable local ONNX model is available.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Any

from app.config import load_settings

_RERANK_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "should", "may", "into",
    "than", "then", "also", "more", "when", "where", "which", "their", "them",
    "yang", "dan", "untuk", "dengan", "dari", "pada", "adalah", "atau", "jika",
    "akan", "bisa", "dapat", "harus", "agar", "saat", "tidak", "berapa",
    "bagaimana", "apa", "kenapa", "mengapa", "dalam", "sebelum", "sesudah",
}

_ONNX_CACHE: dict[tuple[str, float], tuple[Any, Any]] = {}


def _extract_tokens(text: str) -> list[str]:
    """Extract normalized unique query/passage tokens while preserving codes."""
    raw = re.findall(r"[a-z0-9][a-z0-9.\-_/]*", text.lower())
    seen: set[str] = set()
    tokens: list[str] = []
    for tok in raw:
        clean = tok.strip("._-/")
        if not clean or (len(clean) == 1 and not clean.isdigit()):
            continue
        if clean in _RERANK_STOPWORDS:
            continue
        if clean not in seen:
            seen.add(clean)
            tokens.append(clean)
    return tokens


class _WordPieceTokenizer:
    """Minimal local WordPiece tokenizer backed by a standard BERT `vocab.txt`."""

    def __init__(self, vocab_path: Path) -> None:
        vocab: dict[str, int] = {}
        for idx, line in enumerate(vocab_path.read_text(encoding="utf-8").splitlines()):
            token = line.rstrip("\r\n")
            if token:
                vocab[token] = idx
        self.vocab = vocab
        self.cls_id = vocab.get("[CLS]", 101)
        self.sep_id = vocab.get("[SEP]", 102)
        self.pad_id = vocab.get("[PAD]", 0)
        self.unk_id = vocab.get("[UNK]", 100)

    def _wordpiece(self, word: str) -> list[int]:
        if word in self.vocab:
            return [self.vocab[word]]
        sub_ids: list[int] = []
        start = 0
        while start < len(word):
            end = len(word)
            matched: int | None = None
            while start < end:
                piece = word[start:end] if start == 0 else f"##{word[start:end]}"
                if piece in self.vocab:
                    matched = self.vocab[piece]
                    break
                end -= 1
            if matched is None:
                return [self.unk_id]
            sub_ids.append(matched)
            start = end
        return sub_ids

    def encode_pair(
        self, query: str, passage: str, max_length: int = 256
    ) -> tuple[list[int], list[int], list[int]]:
        q_words = re.findall(r"\w+|[^\w\s]", query.lower())
        p_words = re.findall(r"\w+|[^\w\s]", passage.lower())
        q_ids = [tid for w in q_words for tid in self._wordpiece(w)]
        p_ids = [tid for w in p_words for tid in self._wordpiece(w)]

        # Reserve 3 special tokens: [CLS] q [SEP] p [SEP]
        budget = max(8, max_length - 3)
        q_limit = min(len(q_ids), max(4, budget // 3))
        q_ids = q_ids[:q_limit]
        p_ids = p_ids[: max(0, budget - len(q_ids))]

        input_ids = [self.cls_id, *q_ids, self.sep_id, *p_ids, self.sep_id]
        token_type_ids = [0] * (len(q_ids) + 2) + [1] * (len(p_ids) + 1)
        attention_mask = [1] * len(input_ids)
        return input_ids, attention_mask, token_type_ids


def _load_onnx_bundle(model_path: Path) -> tuple[Any, Any] | None:
    """Load and cache local ONNX session and local tokenizer without network calls."""
    mtime = model_path.stat().st_mtime
    cache_key = (str(model_path.resolve()), mtime)
    if cache_key in _ONNX_CACHE:
        return _ONNX_CACHE[cache_key]

    try:
        import onnxruntime as ort  # noqa: PLC0415
    except Exception:
        return None

    tokenizer: Any = None
    tok_json = model_path.parent / "tokenizer.json"
    vocab_txt = model_path.parent / "vocab.txt"

    if tok_json.is_file():
        try:
            from tokenizers import Tokenizer  # type: ignore[import-not-found]  # noqa: PLC0415

            tokenizer = Tokenizer.from_file(str(tok_json))
        except Exception:
            tokenizer = None

    if tokenizer is None and vocab_txt.is_file():
        try:
            tokenizer = _WordPieceTokenizer(vocab_txt)
        except Exception:
            tokenizer = None

    if tokenizer is None:
        return None

    try:
        session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    except Exception:
        return None

    _ONNX_CACHE[cache_key] = (session, tokenizer)
    return session, tokenizer


def _score_with_onnx(
    query: str, hits: list[dict[str, Any]], model_path: Path
) -> list[float] | None:
    """Run local ONNX cross-encoder scoring, returning None on any fallback condition."""
    bundle = _load_onnx_bundle(model_path)
    if bundle is None:
        return None
    session, tokenizer = bundle

    try:
        import numpy as np  # noqa: PLC0415

        passages = [
            " ".join(
                str(part)
                for part in (
                    h.get("form_no", ""),
                    h.get("section", ""),
                    h.get("content", ""),
                )
                if part
            ).strip()
            for h in hits
        ]

        encoded_ids: list[list[int]] = []
        encoded_mask: list[list[int]] = []
        encoded_types: list[list[int]] = []

        if isinstance(tokenizer, _WordPieceTokenizer):
            for p in passages:
                ids, mask, t_ids = tokenizer.encode_pair(query, p, max_length=256)
                encoded_ids.append(ids)
                encoded_mask.append(mask)
                encoded_types.append(t_ids)
            pad_id = tokenizer.pad_id
        else:
            tokenizer.enable_truncation(max_length=256)
            for p in passages:
                enc = tokenizer.encode(query, p)
                encoded_ids.append(list(enc.ids))
                encoded_mask.append(list(enc.attention_mask))
                encoded_types.append(list(enc.type_ids))
            pad_id = 0

        max_len = max((len(seq) for seq in encoded_ids), default=0)
        if max_len == 0:
            return None

        batch_ids = np.full((len(hits), max_len), pad_id, dtype=np.int64)
        batch_mask = np.zeros((len(hits), max_len), dtype=np.int64)
        batch_types = np.zeros((len(hits), max_len), dtype=np.int64)
        for i, (ids, mask, t_ids) in enumerate(
            zip(encoded_ids, encoded_mask, encoded_types)
        ):
            n = len(ids)
            batch_ids[i, :n] = ids
            batch_mask[i, :n] = mask
            batch_types[i, :n] = t_ids

        input_names = {inp.name for inp in session.get_inputs()}
        feed: dict[str, Any] = {}
        if "input_ids" in input_names:
            feed["input_ids"] = batch_ids
        if "attention_mask" in input_names:
            feed["attention_mask"] = batch_mask
        if "token_type_ids" in input_names:
            feed["token_type_ids"] = batch_types
        if not feed:
            return None

        outputs = session.run(None, feed)
        if not outputs:
            return None
        logits = np.asarray(outputs[0], dtype=np.float64)
        if logits.ndim == 2 and logits.shape[1] == 2:
            exp_vals = np.exp(logits - np.max(logits, axis=1, keepdims=True))
            probs = exp_vals[:, 1] / np.sum(exp_vals, axis=1)
            return [float(x) for x in probs]
        flat = logits.reshape(len(hits), -1)[:, 0]
        return [float(1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, v))))) for v in flat]
    except Exception:
        return None


def _token_present(tok: str, token_set: set[str], text: str) -> bool:
    """Return True if token matches as an exact token or bounded identifier in text."""
    if tok in token_set:
        return True
    if len(tok) >= 3:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", text))
    return False


def _rerank_deterministic(
    query: str, hits: list[dict[str, Any]], top_k: int
) -> list[dict[str, Any]]:
    """Deterministic exact-token coverage + RRF score re-scoring fallback."""
    q_tokens = _extract_tokens(query)
    normalized_query = re.sub(r"\s+", " ", query.strip().lower())
    max_base = max((float(h.get("score") or 0.0) for h in hits), default=0.0)

    scored: list[tuple[float, float, int, dict[str, Any]]] = []
    for idx, hit in enumerate(hits):
        base_score = float(hit.get("score") or 0.0)
        norm_rrf = (base_score / max_base) if max_base > 0.0 else 0.0

        header_text = " ".join(
            str(x)
            for x in (
                hit.get("form_no", ""),
                hit.get("chapter", ""),
                hit.get("section", ""),
                " ".join(str(m) for m in (hit.get("membrane_models") or [])),
                " ".join(str(p) for p in (hit.get("part_numbers") or [])),
            )
            if x
        ).lower()
        body_text = str(hit.get("content") or "").lower()
        haystack = f"{header_text} {body_text}".strip()
        haystack_tokens = set(_extract_tokens(haystack))
        header_tokens = set(_extract_tokens(header_text))

        if q_tokens:
            matched_body = sum(
                1 for tok in q_tokens if _token_present(tok, haystack_tokens, haystack)
            )
            matched_header = sum(
                1 for tok in q_tokens if _token_present(tok, header_tokens, header_text)
            )
            coverage = matched_body / len(q_tokens)
            header_coverage = matched_header / len(q_tokens)
        else:
            coverage = 0.0
            header_coverage = 0.0

        phrase_bonus = (
            0.08
            if len(q_tokens) >= 2 and normalized_query and normalized_query in haystack
            else 0.0
        )
        combined = (0.55 * norm_rrf) + (0.35 * coverage) + (0.10 * header_coverage) + phrase_bonus

        updated = dict(hit)
        updated["score"] = round(combined, 6)
        scored.append((combined, base_score, -idx, updated))

    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[3] for item in scored[:top_k]]


def rerank_hits(
    query: str,
    hits: list[dict[str, Any]],
    *,
    top_k: int = 5,
    enabled: bool | None = None,
) -> list[dict[str, Any]]:
    """Optionally rerank retrieved candidate hits using local ONNX or deterministic scoring."""
    if not hits or top_k <= 0:
        return []

    limit = int(top_k)
    is_enabled = (
        bool(load_settings().rag_enable_reranker) if enabled is None else bool(enabled)
    )
    if not is_enabled:
        return [dict(h) for h in hits[:limit]]

    onnx_path_str = os.getenv("RAG_RERANKER_ONNX_PATH", "").strip()
    if onnx_path_str:
        onnx_path = Path(onnx_path_str)
        if onnx_path.is_file():
            onnx_scores = _score_with_onnx(query, hits, onnx_path)
            if onnx_scores is not None and len(onnx_scores) == len(hits):
                ranked: list[tuple[float, float, int, dict[str, Any]]] = []
                for idx, (hit, cross_score) in enumerate(zip(hits, onnx_scores)):
                    base_score = float(hit.get("score") or 0.0)
                    blended = (0.75 * float(cross_score)) + (0.25 * base_score)
                    updated = dict(hit)
                    updated["score"] = round(blended, 6)
                    ranked.append((blended, base_score, -idx, updated))
                ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
                return [item[3] for item in ranked[:limit]]

    return _rerank_deterministic(query, hits, limit)
