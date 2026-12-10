"""DuPont FilmTec™ Retrieval-Augmented Generation (RAG) Knowledge Service.

Provides:
- SQLite FTS5 BM25 + sqlite-vec cosine KNN + Reciprocal Rank Fusion (RRF) +
  bilingual (ID/EN) RO domain synonym hybrid retrieval over DuPont FilmTec™
  Technical Manual (Form No. 45-D01504-en, Rev. 17) & BW30 PRO-400 PDS
  (Form No. 45-D03742-en, Rev. 4), plus custom uploaded PDFs.
- Dynamic metadata boost (1.35x) on membrane models, part numbers, and form numbers,
  plus optional local reranking via `rag_reranker.rerank_hits`.
- Grounded Q&A synthesis with Gemini/OpenAI (strictly citing Form No., Section, Page)
  and deterministic extractive engineering summary fallback when offline.
- Project-context citation helper for decision rules & proposal narratives.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pymupdf

from app.config import BASE_DIR, DATA_DIR, RAG_DB_PATH, load_settings
from app.services import rag_decider, rag_guardrails
from app.services.extractor_llm import (
    OPENROUTER_CHAT_COMPLETIONS_URL,
    call_llm_json,
    call_openrouter_json,
    parse_llm_json_content,
)
from app.services.rag_db import (
    RagDatabase,
    compute_content_hash,
    detect_has_table,
    extract_membrane_models,
    extract_part_numbers,
)
from app.services.rag_decider import build_project_anomaly_context, decide_rag_strategy
from app.services.rag_guardrails import verify_and_clean_citations
from app.services.rag_reranker import rerank_hits

logger = logging.getLogger(__name__)

OPENROUTER_SYNTHESIS_TIMEOUT_SECONDS = 90.0

_ORIG_DECIDE_RAG_STRATEGY = decide_rag_strategy
_ORIG_BUILD_PROJECT_ANOMALY_CONTEXT = build_project_anomaly_context
_ORIG_VERIFY_AND_CLEAN_CITATIONS = verify_and_clean_citations

_ID_TO_EN_HINTS: dict[str, tuple[str, ...]] = {
    "kapur": ("hardness", "calcium", "caco3"),
    "sadah": ("hardness", "calcium", "caco3"),
    "kesadahan": ("hardness", "calcium", "caco3"),
    "klorin": ("chlorine", "dechlorination", "smbs"),
    "karbon": ("carbon", "activated", "dechlorination"),
    "silika": ("silica", "sio2", "scaling"),
    "besi": ("iron", "ferric", "fouling"),
    "mangan": ("manganese", "greensand", "fouling"),
    "kerak": ("scaling", "scale", "antiscalant"),
    "cuci": ("cleaning", "cip"),
    "bakteri": ("biofouling", "bacteria"),
    "tekanan": ("pressure", "bar", "psi"),
    "suhu": ("temperature", "celsius"),
    "korosi": ("corrosion", "stainless", "904l"),
    "pipa": ("piping", "stainless"),
    "membran": ("membrane", "element"),
    "kopling": ("coupler", "interconnector", "313198"),
    "kekeruhan": ("turbidity", "ntu", "sdi"),
    "pasir": ("sand", "multimedia", "filtration"),
    "awet": ("preservative", "preservation", "storage"),
    "simpan": ("storage", "preservation"),
    "rejeksi": ("rejection", "salt"),
    "laut": ("seawater", "swro"),
    "payau": ("brackish", "bwro"),
    "batas": ("limit", "maximum", "operating"),
}

BUILTIN_INDEX_PATH = BASE_DIR / "assets" / "knowledge" / "filmtec_rag_index.json"
_DEFAULT_CUSTOM_INDEX_PATH = DATA_DIR / "rag_custom_chunks.json"
CUSTOM_INDEX_PATH = _DEFAULT_CUSTOM_INDEX_PATH

STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "should", "may", "into",
    "than", "then", "also", "more", "when", "where", "which", "their", "them",
    "yang", "dan", "untuk", "dengan", "dari", "pada", "adalah", "atau", "jika",
    "akan", "bisa", "dapat", "harus", "pada", "agar", "saat", "tidak", "berapa",
    "bagaimana", "apa", "kenapa", "mengapa", "dalam", "sebelum", "sesudah",
}

# Bilingual ID <-> EN Reverse Osmosis engineering synonym expansion
RO_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "kapur": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener", "lsi", "cation"),
    "sadah": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener"),
    "kesadahan": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener"),
    "hardness": ("calcium", "magnesium", "caco3", "scaling", "softener", "lsi"),
    "klorin": ("chlorine", "dechlorination", "smbs", "metabisulfite", "oxidation", "orp", "carbon"),
    "chlorine": ("dechlorination", "smbs", "metabisulfite", "oxidation", "orp", "0.1"),
    "smbs": ("metabisulfite", "bisulfite", "dechlorination", "chlorine", "na2s2o5"),
    "karbon": ("carbon", "activated", "gac", "dechlorination", "organics"),
    "silika": ("silica", "sio2", "silicate", "polymerization", "scaling"),
    "silica": ("sio2", "silicate", "scaling", "cleaning", "caustic"),
    "besi": ("iron", "ferric", "ferrous", "oxidation", "fouling", "greensand", "manganese"),
    "mangan": ("manganese", "greensand", "oxidation", "fouling"),
    "kerak": ("scaling", "scale", "antiscalant", "caco3", "sulfate", "lsi", "cleaning"),
    "scaling": ("scale", "caco3", "antiscalant", "lsi", "sio2", "sulfate"),
    "antiscalant": ("scale", "inhibitor", "polymer", "lsi", "caco3", "dosing"),
    "cuci": ("cleaning", "cip", "chemical", "hcl", "naoh", "edta", "flushing"),
    "cip": ("cleaning", "clean", "hcl", "naoh", "na4edta", "dss", "foulant", "acid", "alkaline"),
    "cleaning": ("cip", "hcl", "naoh", "citric", "edta", "foulant", "pressure", "drop"),
    "biofilm": ("biofouling", "biological", "bacteria", "biocide", "dbnpa", "slime"),
    "bakteri": ("biofouling", "biological", "bacteria", "microorganism", "biocide", "coliform"),
    "tekanan": ("pressure", "bar", "psi", "psig", "drop", "differential", "pump"),
    "pressure": ("bar", "psi", "psig", "drop", "differential", "maximum"),
    "suhu": ("temperature", "celsius", "fahrenheit", "viscosity", "flux", "permeate"),
    "korosi": ("corrosion", "stainless", "316l", "904l", "254smo", "chloride", "duplex"),
    "material": ("stainless", "steel", "316l", "904l", "254smo", "corrosion", "piping"),
    "pipa": ("piping", "stainless", "316l", "904l", "pvc", "frp", "pressure"),
    "membran": ("membrane", "element", "filmtec", "bw30", "sw30", "polyamide", "rejection"),
    "bw30": ("bw30", "pro-400", "400", "11000", "99.6", "41", "600", "313198", "151705"),
    "pro400": ("bw30", "pro-400", "400", "37", "42", "99.6", "313198"),
    "coupler": ("313198", "interconnector", "o-ring", "151705", "3-912", "epr"),
    "kopling": ("coupler", "313198", "interconnector", "o-ring", "151705"),
    "oring": ("151705", "3-912", "o-ring", "epr", "coupler", "seal"),
    "sdi": ("silt", "density", "index", "turbidity", "fouling", "colloidal", "pretreatment"),
    "kekeruhan": ("turbidity", "ntu", "sdi", "suspended", "sand", "multimedia", "filtration"),
    "pasir": ("sand", "multimedia", "filtration", "velocity", "turbidity", "sdi"),
    "flushing": ("flush", "start-up", "shutdown", "permeate", "preservative"),
    "awet": ("preservative", "preservation", "storage", "shutdown", "bisulfite", "sbs"),
    "simpan": ("storage", "preservation", "preservative", "shutdown", "bisulfite"),
    "recovery": ("recovery", "concentrate", "staging", "array", "brine", "permeate"),
    "rejeksi": ("rejection", "salt", "passage", "permeate", "tds", "conductivity"),
    "laut": ("seawater", "swro", "sw30", "35000", "high", "pressure", "corrosion"),
    "payau": ("brackish", "bwro", "bw30", "2000"),
    "batas": ("limit", "limiting", "maximum", "tolerance", "operating", "conditions"),
    "ph": ("ph", "acid", "alkaline", "caustic", "hydrochloric", "continuous", "cleaning"),
}

_SECTION_RE = re.compile(r"^(\d+(?:\.\d+){0,3})\s+([A-Z][^\n]{2,110})$")


def _build_fts_or_query(base_tokens: list[str], expanded_tokens: list[str]) -> str:
    """Construct a safe quoted SQLite FTS5 OR expression from query tokens."""
    seen: set[str] = set()
    clauses: list[str] = []
    for raw in (*base_tokens, *expanded_tokens):
        tok = raw.strip()
        if not tok or tok in seen:
            continue
        seen.add(tok)
        safe = tok.replace('"', "")
        if not safe:
            continue
        clauses.append(f'"{safe}"')
        if len(clauses) >= 48:
            break
    return " OR ".join(clauses)


class _KnowledgeStore:
    """SQLite FTS5 + sqlite-vec backed knowledge retrieval store."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        db: RagDatabase | None = None,
        seed_builtin: bool | None = None,
        embed_query_fn: Callable[..., list[float] | None] | None = None,
    ) -> None:
        self._db_path_override = Path(db_path) if db_path is not None else None
        self._db: RagDatabase | None = db
        self._active_db_path: Path | None = db.db_path if db is not None else None
        self._signature: tuple[Path, float, float] | None = None
        self._seed_builtin: bool = (
            (db_path is None and db is None)
            if seed_builtin is None
            else bool(seed_builtin)
        )
        self._embed_query_fn: Callable[..., list[float] | None] | None = embed_query_fn

    def _tokenize(self, text: str) -> list[str]:
        raw_tokens = re.findall(r"[a-z0-9][a-z0-9.\-_/]*", text.lower())
        tokens: list[str] = []
        for tok in raw_tokens:
            clean = tok.strip("._-/")
            if not clean or (len(clean) == 1 and not clean.isdigit()):
                continue
            if clean in STOPWORDS:
                continue
            tokens.append(clean)
            if clean == "pro-400":
                tokens.append("pro400")
            elif clean == "pro400":
                tokens.append("pro-400")
            if "." in clean or "-" in clean or "/" in clean:
                for sub in re.split(r"[.\-/]+", clean):
                    if not sub or sub in STOPWORDS:
                        continue
                    if any(ch.isalpha() for ch in sub) and (
                        len(sub) >= 3 or sub in RO_SYNONYM_MAP
                    ):
                        tokens.append(sub)
                    elif sub.isdigit() and len(sub) >= 3:
                        tokens.append(sub)
        return tokens

    def _resolve_db_path(self) -> Path:
        if self._db_path_override is not None:
            return self._db_path_override
        if self._db is not None and CUSTOM_INDEX_PATH == _DEFAULT_CUSTOM_INDEX_PATH:
            return self._db.db_path
        if CUSTOM_INDEX_PATH != _DEFAULT_CUSTOM_INDEX_PATH:
            return Path(CUSTOM_INDEX_PATH).with_suffix(".db")
        return Path(RAG_DB_PATH)

    def _current_signature(self, target_path: Path | None = None) -> tuple[Path, float, float]:
        db_path = target_path or self._resolve_db_path()
        b_mtime = BUILTIN_INDEX_PATH.stat().st_mtime if BUILTIN_INDEX_PATH.exists() else -1.0
        c_mtime = CUSTOM_INDEX_PATH.stat().st_mtime if CUSTOM_INDEX_PATH.exists() else -1.0
        return (db_path, b_mtime, c_mtime)

    def get_db(self) -> RagDatabase:
        """Return active RagDatabase instance, initializing and seeding builtin docs on load."""
        target_path = self._resolve_db_path()
        sig = self._current_signature(target_path)

        if self._db is not None and self._active_db_path == target_path and self._signature == sig:
            return self._db

        if self._db is not None and self._active_db_path == target_path and self._signature is None:
            if self._seed_builtin:
                self._db.seed_from_builtin_json_if_empty(BUILTIN_INDEX_PATH)
            self._signature = sig
            return self._db

        db = RagDatabase(target_path)
        if self._seed_builtin:
            db.seed_from_builtin_json_if_empty(BUILTIN_INDEX_PATH)
        self._db = db
        self._active_db_path = target_path
        self._signature = sig
        return db

    def ensure_loaded(self) -> RagDatabase:
        """Ensure the SQLite RAG database is initialized and seeded."""
        return self.get_db()

    @property
    def documents(self) -> list[dict[str, Any]]:
        """Return indexed document metadata rows from RagDatabase."""
        return self.get_db().list_documents()

    def expand_query(self, query: str) -> tuple[list[str], list[str]]:
        """Tokenize query and expand terms via bilingual RO_SYNONYM_MAP."""
        base_tokens = self._tokenize(query)
        expanded: list[str] = []
        seen = set(base_tokens)
        for tok in base_tokens:
            for syn in RO_SYNONYM_MAP.get(tok, ()):
                if syn not in seen:
                    seen.add(syn)
                    expanded.append(syn)
        return base_tokens, expanded

    def _resolve_embed_query_fn(self) -> Callable[..., list[float] | None] | None:
        if self._embed_query_fn is not None:
            return self._embed_query_fn
        try:
            from app.services.rag_embeddings import embed_query  # noqa: PLC0415

            return embed_query
        except Exception:
            return None

    def search_sparse(
        self,
        query: str,
        *,
        limit: int = 20,
        doc_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Run FTS5 BM25 search with bilingual synonym expansion and domain weighting."""
        db = self.get_db()
        if not query or not query.strip():
            return []

        base_tokens, expanded_tokens = self.expand_query(query)
        fts_query = _build_fts_or_query(base_tokens, expanded_tokens)
        if not fts_query:
            return []

        lim = max(1, int(limit))
        fetch_limit = max(lim * 3, 60)
        raw_hits = db.search_fts(fts_query, limit=fetch_limit, doc_id=doc_id)
        if not raw_hits:
            return []

        unique_base = list(dict.fromkeys(base_tokens))
        unique_exp = list(dict.fromkeys(expanded_tokens))
        q_low = query.lower()

        scored: list[tuple[float, float, int, dict[str, Any]]] = []
        for hit in raw_hits:
            raw_bm25 = float(hit.get("bm25_score") or 0.0)
            sec_low = f"{hit.get('chapter', '')} {hit.get('section', '')}".lower()
            haystack = f"{hit.get('form_no', '')} {sec_low} {hit.get('content', '')}".lower()
            hay_tokens = set(self._tokenize(haystack))
            sec_tokens = set(self._tokenize(sec_low))

            base_matched = sum(
                1
                for tok in unique_base
                if tok in hay_tokens or (len(tok) >= 3 and tok in haystack)
            )
            exp_matched = sum(
                1
                for tok in unique_exp
                if tok in hay_tokens or (len(tok) >= 3 and tok in haystack)
            )
            sec_matched = sum(
                1
                for tok in unique_base
                if len(tok) >= 3 and (tok in sec_tokens or tok in sec_low)
            )

            weighted = raw_bm25 * (
                1.0 + 0.16 * base_matched + 0.04 * exp_matched + 0.18 * sec_matched
            )
            if "bw30" in q_low and (
                "bw30" in sec_low
                or "bw30" in haystack
                or hit.get("doc_id") == "45-D03742-en"
            ):
                weighted *= 1.35
            if (
                "pro-400" in q_low
                or "pro 400" in q_low
                or "pro400" in q_low
            ) and ("pro-400" in haystack or hit.get("doc_id") == "45-D03742-en"):
                weighted *= 1.45
            if "313198" in q_low and "313198" in haystack:
                weighted *= 1.35

            scored.append((weighted, raw_bm25, -int(hit["chunk_id"]), hit))

        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        results: list[dict[str, Any]] = []
        for rank, (weighted, _, _, hit) in enumerate(scored[:lim], start=1):
            row = dict(hit)
            row["bm25_rank"] = rank
            row["bm25_score"] = round(weighted, 6)
            results.append(row)
        return results

    def search_dense(
        self,
        query: str,
        *,
        limit: int = 20,
        doc_id: str | None = None,
        query_embedding: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Run cosine KNN vector search via sqlite-vec, returning [] if embedding unavailable."""
        db = self.get_db()
        vec = query_embedding
        if vec is None:
            if not query or not query.strip():
                return []
            embed_fn = self._resolve_embed_query_fn()
            if embed_fn is None:
                return []
            try:
                vec = embed_fn(query, db=db)
            except TypeError:
                vec = embed_fn(query)
            except Exception:
                return []

        if not vec:
            return []
        return db.search_vec(vec, limit=max(1, int(limit)), doc_id=doc_id)

    def _matches_metadata(
        self, query: str, hit: dict[str, Any], query_tokens: set[str]
    ) -> bool:
        """Return True if query tokens match hit form_no, part_numbers, or membrane_models."""
        q_low = re.sub(r"\s+", " ", query.strip().lower())
        q_compact = re.sub(r"[\s\-_]+", "", q_low)

        form_no = str(hit.get("form_no") or "").strip().lower()
        if form_no and (
            form_no in query_tokens
            or bool(re.search(rf"(?<![a-z0-9]){re.escape(form_no)}(?![a-z0-9])", q_low))
        ):
            return True

        chunk_local = (
            f"{hit.get('chapter', '')} {hit.get('section', '')} {hit.get('content', '')}"
        ).lower()

        part_numbers = [
            str(p).strip() for p in (hit.get("part_numbers") or []) if str(p).strip()
        ]
        for pn in part_numbers:
            pn_low = pn.lower()
            matched_query = pn_low in query_tokens or bool(
                re.search(rf"(?<![a-z0-9]){re.escape(pn_low)}(?![a-z0-9])", q_low)
            )
            if matched_query and (len(part_numbers) <= 3 or pn_low in chunk_local):
                return True

        models = [
            str(m).strip()
            for m in (hit.get("membrane_models") or [])
            if str(m).strip() and len(str(m).strip()) >= 3
        ]
        for model in models:
            m_low = model.lower()
            m_compact = re.sub(r"[\s\-_]+", "", m_low)
            matched_query = (
                m_low in query_tokens
                or bool(re.search(rf"(?<![a-z0-9]){re.escape(m_low)}(?![a-z0-9])", q_low))
                or (len(m_compact) >= 5 and m_compact in q_compact)
            )
            if matched_query and (len(models) <= 4 or m_low in chunk_local):
                return True

        return False

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        doc_id: str | None = None,
        rrf_k: int = 60,
        w_bm25: float = 1.0,
        w_vec: float = 1.0,
        query_embedding: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Combine FTS5 BM25 + sqlite-vec KNN via RRF, metadata boost, and optional reranking."""
        if not query or not query.strip():
            return []

        limit_k = max(1, min(int(top_k), 50))
        sparse_hits = self.search_sparse(query, limit=20, doc_id=doc_id)
        dense_hits = self.search_dense(
            query, limit=20, doc_id=doc_id, query_embedding=query_embedding
        )
        if not sparse_hits and not dense_hits:
            return []

        merged: dict[int, dict[str, Any]] = {}
        bm25_ranks: dict[int, int] = {}
        vec_ranks: dict[int, int] = {}

        for hit in sparse_hits:
            cid = int(hit["chunk_id"])
            merged[cid] = hit
            bm25_ranks[cid] = int(hit["bm25_rank"])

        for hit in dense_hits:
            cid = int(hit["chunk_id"])
            if cid not in merged:
                merged[cid] = hit
            vec_ranks[cid] = int(hit["vec_rank"])

        q_tokens = set(self._tokenize(query))
        candidates: list[tuple[float, float, float, int, dict[str, Any]]] = []

        for cid, hit in merged.items():
            rrf_score = 0.0
            if cid in bm25_ranks:
                rrf_score += float(w_bm25) / (float(rrf_k) + bm25_ranks[cid])
            if cid in vec_ranks:
                rrf_score += float(w_vec) / (float(rrf_k) + vec_ranks[cid])

            if self._matches_metadata(query, hit, q_tokens):
                rrf_score *= 1.35

            content = str(hit.get("content") or "")
            excerpt = (
                content
                if len(content) <= 360
                else content[:357].rsplit(" ", 1)[0] + "..."
            )
            external_id = str(hit.get("external_id") or "").strip()
            item = {
                "id": external_id or f"{hit['doc_id']}-c{cid}",
                "doc_id": str(hit["doc_id"]),
                "doc_title": str(hit["doc_title"]),
                "form_no": str(hit.get("form_no") or hit["doc_id"]),
                "revision": str(hit.get("revision") or ""),
                "page_num": int(hit.get("page_num") or 0),
                "chapter": str(hit.get("chapter") or ""),
                "section": str(hit.get("section") or ""),
                "score": round(rrf_score, 6),
                "excerpt": excerpt,
                "content": content,
                "has_table": bool(hit.get("has_table", False)),
                "membrane_models": list(hit.get("membrane_models") or []),
                "part_numbers": list(hit.get("part_numbers") or []),
            }
            candidates.append(
                (
                    rrf_score,
                    float(hit.get("bm25_score") or 0.0),
                    float(hit.get("vec_score") or 0.0),
                    -cid,
                    item,
                )
            )

        candidates.sort(
            key=lambda entry: (entry[0], entry[1], entry[2], entry[3]),
            reverse=True,
        )
        top_candidates = [entry[4] for entry in candidates[: max(15, limit_k)]]
        return rerank_hits(query, top_candidates[: max(15, limit_k)], top_k=limit_k)

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        doc_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Backward-compatible entrypoint delegating to hybrid_search."""
        return self.hybrid_search(query, top_k=top_k, doc_id=doc_id)


_STORE = _KnowledgeStore()


def get_knowledge_stats() -> dict[str, Any]:
    """Return catalog metadata and daily embedding quota stats for indexed documents."""
    db = _STORE.get_db()
    docs = db.list_documents()
    total_chunks = sum(int(d.get("chunk_count") or 0) for d in docs)
    return {
        "total_documents": len(docs),
        "total_chunks": total_chunks,
        "documents": docs,
        "embed_quota_usage": db.get_today_quota_usage(),
    }


def search_knowledge(
    query: str,
    *,
    top_k: int = 5,
    doc_id: str | None = None,
) -> list[dict[str, Any]]:
    """Run hybrid BM25 + vector RRF + bilingual RO synonym search across indexed FilmTec™ docs."""
    return _STORE.hybrid_search(query, top_k=top_k, doc_id=doc_id)


def _build_project_query(project_context: dict[str, Any] | None) -> tuple[str, list[str]]:
    """Construct a technical search query and relevance reasons from RO project parameters."""
    if not project_context:
        return "", []
    lab = project_context.get("lab_params_json") or project_context.get("lab_params") or {}
    proj = project_context.get("projection_params_json") or project_context.get("projection_params") or {}
    sys_type = str(project_context.get("system_type") or proj.get("system_type") or "BWRO").upper()
    raw_tds = float(project_context.get("raw_tds_ppm") or lab.get("tds_ppm") or 0.0)
    membrane_model = str(proj.get("membrane_model") or ("SW30HR" if sys_type == "SWRO" else "BW30 PRO-400"))

    terms: list[str] = [membrane_model]
    reasons: list[str] = [f"Spesifikasi & batas operasi elemen {membrane_model}"]

    chlorine = lab.get("chlorine_ppm")
    if chlorine is not None and float(chlorine) > 0:
        terms.append("dechlorination free chlorine SMBS 0.1 ppm")
        reasons.append(f"Klorin bebas terdeteksi ({chlorine} ppm)")

    turbidity = lab.get("turbidity_ntu")
    sdi = lab.get("sdi")
    if (turbidity is not None and float(turbidity) > 1.0) or (sdi is not None and float(sdi) > 3.0):
        terms.append("SDI turbidity media filtration pretreatment 5")
        reasons.append("Kontrol kekeruhan & SDI pretreatment")

    hardness = lab.get("hardness_ppm")
    silica = lab.get("silica_ppm")
    lsi = proj.get("lsi")
    if (hardness is not None and float(hardness) >= 100) or (silica is not None and float(silica) >= 25) or (lsi is not None and float(lsi) > 0):
        terms.append("calcium carbonate silica scaling antiscalant softener LSI")
        reasons.append("Pencegahan kerak kalsium karbonat & silika")

    chloride = lab.get("chloride_ppm")
    if raw_tds >= 3000 or sys_type == "SWRO" or (chloride is not None and float(chloride) >= 250):
        terms.append("corrosion stainless steel 316L 904L 254SMO chloride 7000 ppm")
        reasons.append("Seleksi material tahan korosi klorida/TDS tinggi")

    return " ".join(terms), reasons


def retrieve_project_engineering_refs(
    lab_params: dict[str, Any] | None = None,
    projection_params: dict[str, Any] | None = None,
    active_modules: dict[str, Any] | None = None,
    *,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    """Retrieve contextual DuPont FilmTec™ engineering references for rule evaluation & narratives."""
    ctx = {
        "lab_params": lab_params or {},
        "projection_params": projection_params or {},
        "active_modules": active_modules or {},
        "system_type": (projection_params or {}).get("system_type", "BWRO"),
        "raw_tds_ppm": (lab_params or {}).get("tds_ppm") or (projection_params or {}).get("feed_tds_ppm") or 0,
    }
    auto_query, _ = _build_project_query(ctx)
    if not auto_query.strip():
        auto_query = "BW30 PRO-400 operating limits SDI free chlorine"
    hits = search_knowledge(auto_query, top_k=top_k)
    return [
        {
            "id": h["id"],
            "form_no": h["form_no"],
            "doc_title": h["doc_title"],
            "page_num": h["page_num"],
            "section": h["section"],
            "score": h["score"],
            "excerpt": h["excerpt"],
        }
        for h in hits
    ]


def _build_extractive_answer(
    query: str,
    sources: list[dict[str, Any]],
    project_context: dict[str, Any] | None = None,
) -> tuple[str, list[str]]:
    """Deterministic engineering answer grounded strictly in retrieved DuPont FilmTec™ chunks."""
    if not sources:
        return (
            "Tidak ditemukan rujukan yang cocok pada indeks manual FilmTec™ untuk kata kunci tersebut. "
            "Coba gunakan istilah teknis seperti `chlorine`, `SMBS`, `CIP`, `BW30 PRO-400`, `SDI`, `silica`, atau `904L`.",
            [],
        )

    lines: list[str] = []
    if project_context and project_context.get("proposal_no"):
        lines.append(
            f"### Ringkasan teknis proyek {project_context.get('proposal_no')} "
            f"({project_context.get('system_type', 'RO')} {project_context.get('capacity_m3_day', '')} m3/day)"
        )
    else:
        lines.append("### Ringkasan teknis manual DuPont FilmTec™")

    takeaways: list[str] = []
    for idx, src in enumerate(sources[:3], start=1):
        cleaned = re.sub(r"\s+", " ", src["content"]).strip()
        snippet = cleaned if len(cleaned) <= 320 else cleaned[:317].rsplit(" ", 1)[0] + "..."
        lines.append(f"- **{src['section']}** [{idx}]: {snippet}")
        takeaways.append(f"{src['section']} (Form {src['form_no']}, Hal. {src['page_num']}) [{idx}]")

    return "\n\n".join(lines), takeaways


def _expand_id_query_hints(query: str) -> str:
    """Append concise English RO synonyms for Indonesian technical terms."""
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    existing = set(tokens)
    hints: list[str] = []
    for tok in tokens:
        for syn in _ID_TO_EN_HINTS.get(tok, ()):
            if syn not in existing:
                existing.add(syn)
                hints.append(syn)
    return " ".join(hints[:8])


_parse_llm_json_content = parse_llm_json_content


async def _synthesize_via_openrouter(
    prompt: str,
    settings: Any,
    *,
    reasoning_effort: str | None = None,
) -> dict[str, Any] | None:
    """Synthesize RAG answer via OpenRouter with configurable thinking/reasoning effort."""
    api_key = (getattr(settings, "openrouter_api_key", "") or "").strip()
    if not api_key:
        return None

    model = (getattr(settings, "rag_main_model", "") or "deepseek/deepseek-v4.1-flash").strip()
    effort = (reasoning_effort or getattr(settings, "deepseek_reasoning_effort", "high") or "high").strip().lower()
    return await call_openrouter_json(
        prompt,
        model=model,
        api_key=api_key,
        reasoning_effort=effort,
        max_tokens=8192,
        timeout_seconds=OPENROUTER_SYNTHESIS_TIMEOUT_SECONDS,
    )


_ALLOWED_WIDGET_TYPES = {
    "spec_cards",
    "comparison_table",
    "checklist",
    "bar_chart",
    "calculator",
    "callout",
}


def _sanitize_ui_widgets(raw_widgets: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_widgets, list):
        return []
    cleaned: list[dict[str, Any]] = []
    for w in raw_widgets[:4]:
        if not isinstance(w, dict):
            continue
        wtype = str(w.get("type") or "").strip().lower()
        if wtype not in _ALLOWED_WIDGET_TYPES:
            continue
        cleaned.append(w)
    return cleaned


def _infer_fallback_widgets(
    query: str,
    answer_text: str,
    sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build deterministic Generative UI widgets when LLM omits ui_widgets or runs extractively."""
    q_low = f"{query} {answer_text}".lower()
    widgets: list[dict[str, Any]] = []

    if any(k in q_low for k in ("klorin", "chlorine", "smbs", "sbs", "deklorinasi", "bisulfite")):
        widgets.append(
            {
                "type": "spec_cards",
                "title": "Parameter Kritis Deklorinasi Membran RO",
                "items": [
                    {"label": "Batas Free Chlorine", "value": "< 0.1", "unit": "ppm", "status": "critical", "note": "Oksidasi poliamida jika terlampaui"},
                    {"label": "Rasio Stoikiometri SMBS", "value": "1.34", "unit": "mg/mg Cl₂", "status": "normal", "note": "Teoritis minimum"},
                    {"label": "Rasio Praktis Lapangan", "value": "3.0", "unit": "mg/mg Cl₂", "status": "warning", "note": "Faktor keamanan FilmTec™"},
                ],
            }
        )
        widgets.append(
            {
                "type": "calculator",
                "title": "Kalkulator Dosis SMBS (Sodium Metabisulfite)",
                "formula_type": "smbs_dosing",
                "formula_label": "SMBS (kg/hari) = Feed Flow (m³/jam) × Cl₂ (ppm) × Rasio × 24 / 1000",
                "defaults": {"feed_flow_m3h": 8, "chlorine_ppm": 0.5, "ratio": 3.0},
                "note": "Gunakan rasio 3.0 mg SMBS per 1 mg Free Chlorine sesuai panduan teknis FilmTec™.",
            }
        )
    elif any(k in q_low for k in ("cip", "cleaning", "fouling", "kerak", "silika", "sdi")):
        widgets.append(
            {
                "type": "checklist",
                "title": "Urutan Prosedur CIP Membran FilmTec™",
                "steps": [
                    {"title": "Flush awal dengan permeat", "detail": "Bilas tekanan rendah untuk membuang sisa konsentrat.", "badge": "Tahap 1"},
                    {"title": "Siapkan larutan kimia CIP", "detail": "Cek pH dan suhu sesuai batas elemen (maks. 45°C / sesuai pH).", "badge": "Tahap 2"},
                    {"title": "Sirkulasi tekanan rendah + soak", "detail": "Sirkulasi 30–60 menit, lalu rendam bila fouling berat.", "badge": "Tahap 3"},
                    {"title": "Bilas akhir & verifikasi ΔP / Rejection", "detail": "Pastikan konduktivitas & pH permeat kembali normal sebelum operasi.", "badge": "Tahap 4"},
                ],
            }
        )
        widgets.append(
            {
                "type": "calculator",
                "title": "Kalkulator Volume Tangki CIP",
                "formula_type": "cip_tank",
                "formula_label": "Volume CIP ≈ (Jumlah Vessel × Elemen/PV × Volume/Elemen) + Volume Pipa",
                "defaults": {"pv_qty": 2, "elements_per_pv": 4, "liters_per_element": 38},
                "note": "Estimasi awal ~35–40 L per elemen 8040 (atau ~10 L untuk 4040).",
            }
        )
    elif any(k in q_low for k in ("bw30", "sw30", "membran", "tekanan", "flux", "recovery")):
        widgets.append(
            {
                "type": "calculator",
                "title": "Kalkulator Flux & Recovery RO",
                "formula_type": "flux_lmh",
                "formula_label": "Flux (LMH) = (Permeate Flow m³/jam × 1000) / (Jumlah Elemen × Luas m²)",
                "defaults": {"product_flow_m3h": 4.0, "elements": 4, "area_m2": 37.2},
                "note": "BW30 PRO-400 memiliki luas aktif 37.2 m² (400 ft²). Target flux desain sumur bor umumnya 20–27 LMH.",
            }
        )
    elif sources:
        widgets.append(
            {
                "type": "bar_chart",
                "title": "Skor Relevansi Sumber Referensi",
                "unit": "%",
                "items": [
                    {
                        "label": f"[{i}] Form {s.get('form_no', '-')}",
                        "value": min(99, max(20, int(round(float(s.get("score") or 0.5) * 100)))),
                        "max": 100,
                        "note": str(s.get("section") or s.get("doc_title") or "")[:48],
                    }
                    for i, s in enumerate(sources[:4], start=1)
                ],
            }
        )

    return widgets[:2]


def _normalize_takeaways(raw_takeaways: Any) -> list[str]:
    if isinstance(raw_takeaways, list):
        return [str(x).strip() for x in raw_takeaways if str(x).strip()][:5]
    if isinstance(raw_takeaways, str) and raw_takeaways.strip():
        return [raw_takeaways.strip()]
    return []


async def answer_rag_question(
    query: str,
    *,
    project_context: dict[str, Any] | None = None,
    doc_id: str | None = None,
    top_k: int = 5,
    reasoning_effort: str | None = None,
    enable_generative_ui: bool = True,
) -> dict[str, Any]:
    """Answer an engineering question grounded strictly in retrieved FilmTec™ RAG chunks."""
    raw_query = query.strip()
    decide_fn = (
        decide_rag_strategy
        if decide_rag_strategy is not _ORIG_DECIDE_RAG_STRATEGY
        else rag_decider.decide_rag_strategy
    )
    anomaly_fn = (
        build_project_anomaly_context
        if build_project_anomaly_context is not _ORIG_BUILD_PROJECT_ANOMALY_CONTEXT
        else rag_decider.build_project_anomaly_context
    )
    guardrail_fn = (
        verify_and_clean_citations
        if verify_and_clean_citations is not _ORIG_VERIFY_AND_CLEAN_CITATIONS
        else rag_guardrails.verify_and_clean_citations
    )

    strategy = await decide_fn(
        raw_query,
        project_context=project_context,
        explicit_doc_id=doc_id,
    )
    extra_terms, proj_summary = anomaly_fn(project_context)

    explicit_doc = doc_id.strip() if isinstance(doc_id, str) and doc_id.strip() else None
    decider_doc = strategy.get("doc_filter") if isinstance(strategy, dict) else None
    effective_doc_id = explicit_doc or (str(decider_doc).strip() if decider_doc else None)
    used_decider_filter = explicit_doc is None and bool(effective_doc_id)

    extra_parts: list[str] = []
    if strategy.get("expand_id_to_en", True):
        id_hints = _expand_id_query_hints(raw_query)
        if id_hints:
            extra_parts.append(id_hints)

    if project_context and strategy.get("needs_project_context"):
        if extra_terms:
            extra_parts.append(extra_terms)
        else:
            proj_obj = (
                project_context.get("projection_params_json")
                or project_context.get("projection_params")
                or {}
            )
            if isinstance(proj_obj, dict):
                model_hint = str(proj_obj.get("membrane_model") or "").strip()
                if model_hint and model_hint.lower() not in raw_query.lower():
                    extra_parts.append(model_hint)

    existing_tokens = set(re.findall(r"[a-z0-9.\-]+", raw_query.lower()))
    deduped_extra: list[str] = []
    for part in extra_parts:
        for word in part.split():
            w_low = word.lower()
            if w_low not in existing_tokens:
                existing_tokens.add(w_low)
                deduped_extra.append(word)
    search_query = f"{raw_query} {' '.join(deduped_extra)}".strip() if deduped_extra else raw_query

    sources = search_knowledge(search_query, top_k=top_k, doc_id=effective_doc_id)
    if not sources and used_decider_filter:
        sources = search_knowledge(search_query, top_k=top_k, doc_id=None)
    if not sources and search_query != raw_query:
        fallback_doc = explicit_doc if explicit_doc is not None else None
        sources = search_knowledge(raw_query, top_k=top_k, doc_id=fallback_doc)
    if not sources and explicit_doc is None and effective_doc_id is not None and search_query != raw_query:
        sources = search_knowledge(raw_query, top_k=top_k, doc_id=None)

    settings = load_settings()
    resolved_effort = (
        reasoning_effort or getattr(settings, "deepseek_reasoning_effort", "high") or "high"
    ).strip().lower()
    answer_text = ""
    takeaways: list[str] = []
    ui_widgets: list[dict[str, Any]] = []
    mode = "EXTRACTIVE_RAG"

    if sources:
        context_blocks = [
            f"SOURCE [{idx}] | Form No.: {s['form_no']} | Section: {s['section']} | Page: {s['page_num']}:\n{s['content']}"
            for idx, s in enumerate(sources, start=1)
        ]
        proj_block = f"\n<project_context>\n{proj_summary}\n</project_context>\n" if proj_summary else ""
        gen_ui_instruction = (
            "5. GENERATIVE UI (`ui_widgets`, opsional 1–2 widget paling membantu): Susun visual interaktif berbasis angka eksak dari kutipan untuk memperjelas jawaban menggunakan salah satu skema berikut:\n"
            '   - `{"type":"spec_cards","title":"...","items":[{"label":"...","value":"...","unit":"...","status":"normal|warning|critical","note":"..."}]}`\n'
            '   - `{"type":"comparison_table","title":"...","columns":["..."],"rows":[["..."]]}`\n'
            '   - `{"type":"checklist","title":"...","steps":[{"title":"...","detail":"...","badge":"Tahap 1"}]}`\n'
            '   - `{"type":"bar_chart","title":"...","unit":"...","items":[{"label":"...","value":12.5,"max":50,"note":"..."}]}`\n'
            '   - `{"type":"calculator","title":"...","formula_type":"smbs_dosing|flux_lmh|recovery_pct|cip_tank","formula_label":"...","defaults":{...},"note":"..."}`\n'
            '   - `{"type":"callout","variant":"info|warning|danger","title":"...","body":"..."}`\n'
            if enable_generative_ui
            else ""
        )
        json_contract = (
            'Kembalikan hanya JSON valid: {"answer": "...", "key_takeaways": ["...", "..."], "ui_widgets": [...] }'
            if enable_generative_ui
            else 'Kembalikan hanya JSON valid: {"answer": "...", "key_takeaways": ["...", "..."]}'
        )
        prompt = (
            "Anda adalah Senior RO Process Engineer PT Tirtamakmur Wisesa Abadi (TiWA BIOWATER™). "
            "Jawab pertanyaan teknis pengguna DALAM BAHASA INDONESIA profesional secara akurat, terstruktur, dan mudah dipindai "
            "HANYA berdasarkan kutipan dokumen DuPont FilmTec™ di dalam <retrieved_manual_excerpts>.\n"
            "ATURAN FORMAT & SITASI IEEE:\n"
            "1. Susun `answer` dalam Markdown yang rapi: buka dengan 1 paragraf jawaban inti, lalu gunakan subjudul singkat (`###`), poin bullet (`-`), huruf tebal (`**...**`) untuk angka batas/dosis/part number, dan tabel Markdown jika membandingkan beberapa parameter.\n"
            f"2. Gunakan format sitasi inline **IEEE** bernomor `[1]`, `[2]`, dst. (rentang `[1]` sampai `[{len(sources)}]`) sesuai nomor `SOURCE [n]` untuk setiap angka batas, rumus, bahan kimia, atau part number. Jangan menulis daftar pustaka di akhir `answer` karena daftar referensi IEEE akan dirender terpisah.\n"
            "3. Dilarang keras mengarang angka spesifikasi di luar kutipan atau menulis nomor sitasi di luar rentang sumber.\n"
            "4. Jika informasi tidak lengkap dalam kutipan, nyatakan batasannya dengan jujur.\n"
            f"{gen_ui_instruction}"
            f"{proj_block}"
            f"<question>{raw_query}</question>\n"
            "<retrieved_manual_excerpts>\n"
            + "\n\n---\n\n".join(context_blocks)
            + "\n</retrieved_manual_excerpts>\n"
            f"{json_contract}"
        )

        llm_res: dict[str, Any] | None = None
        if (getattr(settings, "openrouter_api_key", "") or "").strip():
            llm_res = await _synthesize_via_openrouter(
                prompt, settings, reasoning_effort=resolved_effort
            )

        if (not isinstance(llm_res, dict) or not str(llm_res.get("answer") or "").strip()) and (
            settings.gemini_api_key or settings.openai_api_key
        ):
            llm_res = await call_llm_json(prompt, reasoning_effort=resolved_effort)

        if isinstance(llm_res, dict) and str(llm_res.get("answer") or "").strip():
            answer_text = str(llm_res["answer"]).strip()
            takeaways = _normalize_takeaways(llm_res.get("key_takeaways"))
            if enable_generative_ui:
                ui_widgets = _sanitize_ui_widgets(llm_res.get("ui_widgets"))
            cleaned_answer, cleaned_takeaways, _metrics = guardrail_fn(
                answer_text, sources, takeaways
            )
            answer_text = cleaned_answer.strip()
            takeaways = cleaned_takeaways
            if answer_text:
                mode = "LLM_RAG"

    if not answer_text:
        answer_text, takeaways = _build_extractive_answer(raw_query, sources, project_context)
        mode = "EXTRACTIVE_RAG"

    if enable_generative_ui and not ui_widgets and sources:
        ui_widgets = _infer_fallback_widgets(raw_query, answer_text, sources)

    stats = get_knowledge_stats()
    return {
        "query": raw_query,
        "mode": mode,
        "answer": answer_text,
        "key_takeaways": takeaways,
        "sources": sources,
        "total_indexed_chunks": int(stats["total_chunks"]),
        "ui_widgets": ui_widgets,
        "reasoning_effort_used": resolved_effort,
    }


def ingest_uploaded_pdf(
    filename: str,
    pdf_bytes: bytes,
    *,
    doc_title: str | None = None,
    form_no: str | None = None,
) -> dict[str, Any]:
    """Extract and index an additional technical PDF manual into persistent RagDatabase."""
    safe_name = Path(filename).name
    doc_id = (
        re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(safe_name).stem).strip("-").lower()
        or f"doc-{uuid.uuid4().hex[:8]}"
    )
    resolved_title = (doc_title or safe_name).strip()
    resolved_form = (form_no or doc_id).strip()

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        new_chunks: list[dict[str, Any]] = []
        seq = 0
        toc = doc.get_toc() or []
        toc_by_page: dict[int, list[tuple[int, str]]] = {}
        for level, title, pno in toc:
            toc_by_page.setdefault(pno, []).append((level, title.strip()))

        active_chapter = resolved_title
        active_section = resolved_title

        def _append_chunk(page_num: int, chapter: str, section: str, text_val: str) -> None:
            nonlocal seq
            seq += 1
            cleaned_text = text_val.strip()
            new_chunks.append(
                {
                    "id": f"{doc_id}-p{page_num}-{seq}",
                    "external_id": f"{doc_id}-p{page_num}-{seq}",
                    "doc_id": doc_id,
                    "doc_title": resolved_title,
                    "form_no": resolved_form,
                    "revision": "Custom Upload",
                    "page_num": page_num,
                    "chapter": chapter,
                    "section": section,
                    "has_table": 1 if detect_has_table(cleaned_text) else 0,
                    "content_hash": compute_content_hash(cleaned_text),
                    "content": cleaned_text,
                }
            )

        for pno in range(1, total_pages + 1):
            for level, title in toc_by_page.get(pno, []):
                if level == 1:
                    active_chapter = title
                    active_section = title
                else:
                    active_section = title

            raw = doc[pno - 1].get_text("text")
            lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
            cleaned = "\n".join(
                ln
                for ln in lines
                if ln and not re.match(r"^Page\s+\d+\s+of\s+\d+$", ln, re.I)
            )
            if len(cleaned) < 40:
                continue

            buf = ""
            for ln in cleaned.splitlines():
                m = _SECTION_RE.match(ln)
                if m and buf and len(buf) >= 240:
                    _append_chunk(pno, active_chapter, active_section, buf)
                    buf = ln
                    active_section = f"{m.group(1)} {m.group(2)}"
                elif len(buf) + len(ln) + 1 > 900 and buf:
                    _append_chunk(pno, active_chapter, active_section, buf)
                    buf = ln
                else:
                    buf = f"{buf}\n{ln}".strip() if buf else ln
            if buf.strip():
                _append_chunk(pno, active_chapter, active_section, buf)
    finally:
        doc.close()

    combined_text = "\n".join(
        [resolved_title, *[c["content"] for c in new_chunks]]
    )
    doc_meta = {
        "doc_id": doc_id,
        "form_no": resolved_form,
        "title": resolved_title,
        "revision": "Custom Upload",
        "source_type": "custom",
        "total_pages": total_pages,
        "membrane_models": extract_membrane_models(combined_text),
        "part_numbers": extract_part_numbers(combined_text),
        "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
    }

    db = _STORE.get_db()
    db.upsert_document(doc_meta, new_chunks)

    return {
        "doc_id": doc_id,
        "doc_title": resolved_title,
        "form_no": resolved_form,
        "revision": "Custom Upload",
        "total_pages": total_pages,
        "chunk_count": len(new_chunks),
    }
