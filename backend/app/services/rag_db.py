"""SQLite + FTS5 + sqlite-vec persistent storage layer for DuPont FilmTec™ RAG v2."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import struct
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import sqlite_vec

from app.config import RAG_DB_PATH

EMBEDDING_DIM = 768

_UNSET = object()

_MEMBRANE_MODEL_RE = re.compile(
    r"\b(?:"
    r"BW30(?:\s+PRO-\d+|(?:HR|HRLE|LE|FR|XFR)?(?:-\d{2,4}(?:-[A-Z]{2,4})?)?)"
    r"|SW30(?:(?:HR|HRLE|XFR|XHR|XLE|ULE)?(?:-\d{2,4}(?:-[A-Z]{2,4})?)?)"
    r"|NF(?:90|270)(?:-\d{2,4}(?:-[A-Z]{2,4})?)?"
    r"|TW30(?:HP)?(?:-\d{2,4}(?:-[A-Z]{2,4})?)?"
    r"|XLE(?:-\d{2,4}(?:-[A-Z]{2,4})?)?"
    r"|HSRO(?:-\d{2,4}(?:-[A-Z]{2,4})?)?"
    r"|LE-\d{2,4}(?:-[A-Z]{2,4})?"
    r"|(?:FORTILIFE|SEAMAXX|CR100|ECO)(?:-[A-Z0-9-]+)?"
    r")\b"
)

_PART_NUMBER_RE = re.compile(
    r"\b(?:Part\s*(?:No\.?|Number|#)\s*:?\s*|P/N\s*:?\s*)"
    r"((?=[A-Z0-9-]*\d)[A-Z0-9-]{4,16})\b",
    re.IGNORECASE,
)

_ORING_SPEC_RE = re.compile(r"\b(\d-\d{3})\s+EPR\s+O-?rings?\b", re.IGNORECASE)
_PIPE_TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")
_MULTI_COL_ROW_RE = re.compile(r"\S+\s{2,}\S+\s{2,}\S+")


def compute_content_hash(content: str) -> str:
    """Return deterministic SHA-256 hex digest for normalized chunk text."""
    normalized = content.strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_membrane_models(text: str) -> list[str]:
    """Extract sorted unique FilmTec membrane element model identifiers from text."""
    found = {re.sub(r"\s+", " ", m.group(0)).strip() for m in _MEMBRANE_MODEL_RE.finditer(text)}
    return sorted(found)


def extract_part_numbers(text: str) -> list[str]:
    """Extract sorted unique spare/component part numbers from text."""
    found: set[str] = set()
    for m in _PART_NUMBER_RE.finditer(text):
        found.add(m.group(1).strip())
    for m in _ORING_SPEC_RE.finditer(text):
        found.add(m.group(1).strip())
    return sorted(found)


def detect_has_table(content: str) -> bool:
    """Heuristically detect whether chunk text contains tabular specifications."""
    if not content:
        return False
    lines = [ln for ln in content.splitlines() if ln.strip()]
    pipe_rows = sum(1 for ln in lines if _PIPE_TABLE_ROW_RE.match(ln))
    if pipe_rows >= 2:
        return True
    tab_rows = sum(1 for ln in lines if "\t" in ln)
    if tab_rows >= 2:
        return True
    multi_col_rows = sum(
        1 for ln in lines if _MULTI_COL_ROW_RE.search(ln) and any(ch.isdigit() for ch in ln)
    )
    return multi_col_rows >= 3


def _serialize_json_list(value: Any) -> str:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return json.dumps([str(x) for x in parsed], ensure_ascii=False)
        except Exception:
            pass
        return "[]"
    if isinstance(value, (list, tuple, set)):
        return json.dumps([str(x) for x in value], ensure_ascii=False)
    return "[]"


def _parse_json_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if not raw or not isinstance(raw, str):
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except Exception:
        pass
    return []


def _pack_embedding(vector: list[float]) -> bytes:
    if len(vector) != EMBEDDING_DIM:
        raise ValueError(f"Expected {EMBEDDING_DIM}-dim embedding, got {len(vector)}")
    return sqlite_vec.serialize_float32([float(x) for x in vector])


def _unpack_embedding(blob: bytes | memoryview) -> list[float]:
    raw = bytes(blob)
    count = len(raw) // 4
    return list(struct.unpack(f"<{count}f", raw))


def _utc_date_str(usage_date: str | None = None) -> str:
    if usage_date:
        return usage_date
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _fallback_fts_query(raw_query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.\-]*", raw_query)
    cleaned: list[str] = []
    for tok in tokens:
        t = tok.strip("._-")
        if not t:
            continue
        escaped = t.replace('"', '""')
        cleaned.append(f'"{escaped}"')
    return " OR ".join(cleaned)


class RagDatabase:
    """Thread-safe SQLite + FTS5 + sqlite-vec persistence layer for RAG v2."""

    def __init__(self, db_path: Path = RAG_DB_PATH) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.enable_load_extension(True)
        try:
            sqlite_vec.load(conn)
        finally:
            conn.enable_load_extension(False)
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    @contextmanager
    def _connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        if write:
            with self._lock:
                conn = self._connect()
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
        else:
            conn = self._connect()
            try:
                yield conn
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._connection(write=True) as conn:
            conn.executescript(
                f"""
                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    form_no TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_type TEXT NOT NULL CHECK(source_type IN ('builtin', 'custom')),
                    total_pages INTEGER DEFAULT 0,
                    membrane_models TEXT DEFAULT '[]',
                    part_numbers TEXT DEFAULT '[]',
                    sha256 TEXT NOT NULL,
                    revision TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
                    external_id TEXT DEFAULT '',
                    form_no TEXT NOT NULL,
                    chapter TEXT DEFAULT '',
                    section TEXT DEFAULT '',
                    page_num INTEGER NOT NULL,
                    has_table INTEGER DEFAULT 0,
                    content_hash TEXT NOT NULL,
                    content TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_content_hash ON chunks(content_hash);

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    form_no,
                    chapter,
                    section,
                    content,
                    content='chunks',
                    content_rowid='chunk_id',
                    tokenize="porter unicode61 tokenchars '-_.'"
                );

                CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                    INSERT INTO chunks_fts(rowid, form_no, chapter, section, content)
                    VALUES (new.chunk_id, new.form_no, new.chapter, new.section, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, form_no, chapter, section, content)
                    VALUES ('delete', old.chunk_id, old.form_no, old.chapter, old.section, old.content);
                END;

                CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, form_no, chapter, section, content)
                    VALUES ('delete', old.chunk_id, old.form_no, old.chapter, old.section, old.content);
                    INSERT INTO chunks_fts(rowid, form_no, chapter, section, content)
                    VALUES (new.chunk_id, new.form_no, new.chapter, new.section, new.content);
                END;

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_vec USING vec0(
                    chunk_id INTEGER PRIMARY KEY,
                    embedding FLOAT[{EMBEDDING_DIM}] distance_metric=cosine
                );

                CREATE TABLE IF NOT EXISTS query_embed_cache (
                    query_hash TEXT PRIMARY KEY,
                    normalized_query TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    hit_count INTEGER DEFAULT 1,
                    last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_query_embed_cache_last_used
                    ON query_embed_cache(last_used_at ASC);

                CREATE TABLE IF NOT EXISTS embed_quota_usage (
                    usage_date TEXT PRIMARY KEY,
                    requests_used INTEGER DEFAULT 0,
                    tokens_used INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    job_id TEXT PRIMARY KEY,
                    doc_id TEXT,
                    filename TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued', 'parsing', 'embedding', 'ready', 'failed')),
                    total_chunks INTEGER DEFAULT 0,
                    embedded_chunks INTEGER DEFAULT 0,
                    error_message TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(documents)").fetchall()
            }
            if "revision" not in cols:
                conn.execute("ALTER TABLE documents ADD COLUMN revision TEXT DEFAULT ''")

    def upsert_document(
        self, doc_meta: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Upsert a document and its chunks while reusing unchanged chunk embeddings."""
        doc_id = str(doc_meta["doc_id"])
        form_no = str(doc_meta.get("form_no") or doc_id)
        title = str(doc_meta.get("title") or doc_meta.get("doc_title") or doc_id)
        source_type = str(doc_meta.get("source_type") or "custom")
        total_pages = int(doc_meta.get("total_pages") or 0)
        revision = str(doc_meta.get("revision") or "")
        membrane_models = _serialize_json_list(doc_meta.get("membrane_models", []))
        part_numbers = _serialize_json_list(doc_meta.get("part_numbers", []))
        sha256 = str(
            doc_meta.get("sha256")
            or hashlib.sha256(
                "\n".join(str(c.get("content", "")) for c in chunks).encode("utf-8")
            ).hexdigest()
        )

        with self._connection(write=True) as conn:
            existing_rows = conn.execute(
                """
                SELECT c.content_hash, v.embedding
                FROM chunks c
                JOIN chunks_vec v ON v.chunk_id = c.chunk_id
                WHERE c.doc_id = ?
                """,
                (doc_id,),
            ).fetchall()
            cached_by_hash: dict[str, bytes] = {
                str(r["content_hash"]): bytes(r["embedding"]) for r in existing_rows
            }

            conn.execute(
                "DELETE FROM chunks_vec WHERE chunk_id IN (SELECT chunk_id FROM chunks WHERE doc_id = ?)",
                (doc_id,),
            )
            conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))

            conn.execute(
                """
                INSERT INTO documents (
                    doc_id, form_no, title, source_type, total_pages,
                    membrane_models, part_numbers, sha256, revision
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    form_no = excluded.form_no,
                    title = excluded.title,
                    source_type = excluded.source_type,
                    total_pages = excluded.total_pages,
                    membrane_models = excluded.membrane_models,
                    part_numbers = excluded.part_numbers,
                    sha256 = excluded.sha256,
                    revision = excluded.revision
                """,
                (
                    doc_id,
                    form_no,
                    title,
                    source_type,
                    total_pages,
                    membrane_models,
                    part_numbers,
                    sha256,
                    revision,
                ),
            )

            reused_embeddings = 0
            pending_chunk_ids: list[int] = []

            for idx, chunk in enumerate(chunks, start=1):
                content = str(chunk.get("content", ""))
                c_hash = str(chunk.get("content_hash") or compute_content_hash(content))
                external_id = str(chunk.get("external_id") or chunk.get("id") or f"{doc_id}-c{idx}")
                c_form_no = str(chunk.get("form_no") or form_no)
                chapter = str(chunk.get("chapter") or "")
                section = str(chunk.get("section") or "")
                page_num = int(chunk.get("page_num") or 0)
                has_table = 1 if chunk.get("has_table") else 0

                cur = conn.execute(
                    """
                    INSERT INTO chunks (
                        doc_id, external_id, form_no, chapter, section,
                        page_num, has_table, content_hash, content
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id,
                        external_id,
                        c_form_no,
                        chapter,
                        section,
                        page_num,
                        has_table,
                        c_hash,
                        content,
                    ),
                )
                chunk_id = int(cur.lastrowid)
                if c_hash in cached_by_hash:
                    conn.execute(
                        "INSERT INTO chunks_vec(chunk_id, embedding) VALUES (?, ?)",
                        (chunk_id, cached_by_hash[c_hash]),
                    )
                    reused_embeddings += 1
                else:
                    pending_chunk_ids.append(chunk_id)

        return {
            "doc_id": doc_id,
            "total_chunks": len(chunks),
            "reused_embeddings": reused_embeddings,
            "pending_chunk_ids": pending_chunk_ids,
        }

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document and cascade cleanup to chunks, chunks_fts, and chunks_vec."""
        with self._connection(write=True) as conn:
            conn.execute(
                "DELETE FROM chunks_vec WHERE chunk_id IN (SELECT chunk_id FROM chunks WHERE doc_id = ?)",
                (doc_id,),
            )
            cur = conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
            return cur.rowcount > 0

    def _row_to_doc_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "doc_id": row["doc_id"],
            "doc_title": row["title"],
            "title": row["title"],
            "form_no": row["form_no"],
            "revision": row["revision"] or "",
            "source_type": row["source_type"],
            "total_pages": int(row["total_pages"] or 0),
            "chunk_count": int(row["chunk_count"] or 0),
            "membrane_models": _parse_json_list(row["membrane_models"]),
            "part_numbers": _parse_json_list(row["part_numbers"]),
            "sha256": row["sha256"],
            "created_at": row["created_at"],
        }

    def list_documents(self) -> list[dict[str, Any]]:
        """List all indexed documents with chunk counts and extracted metadata."""
        with self._connection(write=False) as conn:
            rows = conn.execute(
                """
                SELECT
                    d.doc_id, d.form_no, d.title, d.revision, d.source_type,
                    d.total_pages, d.membrane_models, d.part_numbers,
                    d.sha256, d.created_at,
                    COUNT(c.chunk_id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id
                GROUP BY d.doc_id
                ORDER BY
                    CASE WHEN d.source_type = 'builtin' THEN 0 ELSE 1 END,
                    d.created_at ASC,
                    d.doc_id ASC
                """
            ).fetchall()
            return [self._row_to_doc_dict(r) for r in rows]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        """Return metadata for a single document by doc_id."""
        with self._connection(write=False) as conn:
            row = conn.execute(
                """
                SELECT
                    d.doc_id, d.form_no, d.title, d.revision, d.source_type,
                    d.total_pages, d.membrane_models, d.part_numbers,
                    d.sha256, d.created_at,
                    COUNT(c.chunk_id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id
                WHERE d.doc_id = ?
                GROUP BY d.doc_id
                """,
                (doc_id,),
            ).fetchone()
            return self._row_to_doc_dict(row) if row else None

    def get_unembedded_chunks(
        self, doc_id: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Return chunks lacking a vector entry in chunks_vec."""
        sql = """
            SELECT
                c.chunk_id, c.doc_id, c.external_id, c.form_no, c.chapter,
                c.section, c.page_num, c.has_table, c.content_hash, c.content
            FROM chunks c
            LEFT JOIN chunks_vec v ON v.chunk_id = c.chunk_id
            WHERE v.chunk_id IS NULL
        """
        params: list[Any] = []
        if doc_id is not None:
            sql += " AND c.doc_id = ?"
            params.append(doc_id)
        sql += " ORDER BY c.chunk_id ASC LIMIT ?"
        params.append(max(1, int(limit)))

        with self._connection(write=False) as conn:
            rows = conn.execute(sql, params).fetchall()
            return [
                {
                    "chunk_id": int(r["chunk_id"]),
                    "doc_id": r["doc_id"],
                    "external_id": r["external_id"],
                    "form_no": r["form_no"],
                    "chapter": r["chapter"],
                    "section": r["section"],
                    "page_num": int(r["page_num"]),
                    "has_table": bool(r["has_table"]),
                    "content_hash": r["content_hash"],
                    "content": r["content"],
                }
                for r in rows
            ]

    def upsert_chunk_embeddings(self, items: list[tuple[int, list[float]]]) -> int:
        """Insert or replace vector embeddings for existing chunk_ids in chunks_vec."""
        if not items:
            return 0
        packed_items = [(int(cid), _pack_embedding(vec)) for cid, vec in items]
        with self._connection(write=True) as conn:
            for chunk_id, packed in packed_items:
                conn.execute("DELETE FROM chunks_vec WHERE chunk_id = ?", (chunk_id,))
                conn.execute(
                    "INSERT INTO chunks_vec(chunk_id, embedding) VALUES (?, ?)",
                    (chunk_id, packed),
                )
        return len(packed_items)

    def search_fts(
        self, fts_query: str, *, limit: int = 20, doc_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Run BM25 full-text search across chunks_fts."""
        cleaned_query = (fts_query or "").strip()
        if not cleaned_query:
            return []

        base_sql = """
            SELECT
                c.chunk_id, c.external_id, c.doc_id, d.title AS doc_title,
                c.form_no, d.revision, c.page_num, c.chapter, c.section,
                c.has_table, c.content, d.membrane_models, d.part_numbers,
                bm25(chunks_fts, 2.0, 1.2, 1.5, 1.0) AS raw_bm25
            FROM chunks_fts
            JOIN chunks c ON c.chunk_id = chunks_fts.rowid
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE chunks_fts MATCH ?
        """
        if doc_id is not None:
            base_sql += " AND c.doc_id = ?"
        base_sql += " ORDER BY raw_bm25 ASC, c.chunk_id ASC LIMIT ?"

        lim = max(1, int(limit))
        with self._connection(write=False) as conn:
            try:
                params: tuple[Any, ...] = (
                    (cleaned_query, doc_id, lim)
                    if doc_id is not None
                    else (cleaned_query, lim)
                )
                rows = conn.execute(base_sql, params).fetchall()
            except sqlite3.OperationalError:
                fallback_q = _fallback_fts_query(cleaned_query)
                if not fallback_q:
                    return []
                params = (
                    (fallback_q, doc_id, lim)
                    if doc_id is not None
                    else (fallback_q, lim)
                )
                rows = conn.execute(base_sql, params).fetchall()

            results: list[dict[str, Any]] = []
            for rank, r in enumerate(rows, start=1):
                results.append(
                    {
                        "chunk_id": int(r["chunk_id"]),
                        "external_id": r["external_id"],
                        "doc_id": r["doc_id"],
                        "doc_title": r["doc_title"],
                        "form_no": r["form_no"],
                        "revision": r["revision"] or "",
                        "page_num": int(r["page_num"]),
                        "chapter": r["chapter"],
                        "section": r["section"],
                        "has_table": bool(r["has_table"]),
                        "content": r["content"],
                        "membrane_models": _parse_json_list(r["membrane_models"]),
                        "part_numbers": _parse_json_list(r["part_numbers"]),
                        "bm25_rank": rank,
                        "bm25_score": round(-float(r["raw_bm25"]), 6),
                    }
                )
            return results

    def search_vec(
        self, query_embedding: list[float], *, limit: int = 20, doc_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Run cosine KNN vector search against chunks_vec."""
        packed = _pack_embedding(query_embedding)
        lim = max(1, int(limit))
        fetch_k = max(lim * 4, 40) if doc_id is not None else lim

        with self._connection(write=False) as conn:
            rows = conn.execute(
                """
                SELECT
                    v.chunk_id, v.distance,
                    c.external_id, c.doc_id, d.title AS doc_title,
                    c.form_no, d.revision, c.page_num, c.chapter, c.section,
                    c.has_table, c.content, d.membrane_models, d.part_numbers
                FROM chunks_vec v
                JOIN chunks c ON c.chunk_id = v.chunk_id
                JOIN documents d ON d.doc_id = c.doc_id
                WHERE v.embedding MATCH ? AND k = ?
                ORDER BY v.distance
                """,
                (packed, fetch_k),
            ).fetchall()

            if doc_id is not None:
                rows = [r for r in rows if r["doc_id"] == doc_id]

            results: list[dict[str, Any]] = []
            for rank, r in enumerate(rows[:lim], start=1):
                distance = float(r["distance"])
                results.append(
                    {
                        "chunk_id": int(r["chunk_id"]),
                        "external_id": r["external_id"],
                        "doc_id": r["doc_id"],
                        "doc_title": r["doc_title"],
                        "form_no": r["form_no"],
                        "revision": r["revision"] or "",
                        "page_num": int(r["page_num"]),
                        "chapter": r["chapter"],
                        "section": r["section"],
                        "has_table": bool(r["has_table"]),
                        "content": r["content"],
                        "membrane_models": _parse_json_list(r["membrane_models"]),
                        "part_numbers": _parse_json_list(r["part_numbers"]),
                        "vec_rank": rank,
                        "distance": distance,
                        "vec_score": round(1.0 - distance, 6),
                    }
                )
            return results

    def _next_lru_timestamp(self, conn: sqlite3.Connection) -> str:
        now = datetime.now(timezone.utc)
        now_str = now.strftime("%Y-%m-%d %H:%M:%S.%f")
        row = conn.execute("SELECT MAX(last_used_at) AS max_ts FROM query_embed_cache").fetchone()
        max_ts = str(row["max_ts"]) if row and row["max_ts"] else ""
        if max_ts and now_str <= max_ts:
            try:
                fmt = "%Y-%m-%d %H:%M:%S.%f" if "." in max_ts else "%Y-%m-%d %H:%M:%S"
                parsed = datetime.strptime(max_ts, fmt).replace(tzinfo=timezone.utc)
                return (parsed + timedelta(microseconds=1)).strftime("%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                pass
        return now_str

    def get_cached_query_embedding(self, query_hash: str) -> list[float] | None:
        """Fetch cached query embedding and bump hit_count/last_used_at for LRU."""
        with self._connection(write=True) as conn:
            row = conn.execute(
                "SELECT embedding FROM query_embed_cache WHERE query_hash = ?",
                (query_hash,),
            ).fetchone()
            if not row:
                return None
            next_ts = self._next_lru_timestamp(conn)
            conn.execute(
                """
                UPDATE query_embed_cache
                SET hit_count = hit_count + 1, last_used_at = ?
                WHERE query_hash = ?
                """,
                (next_ts, query_hash),
            )
            return _unpack_embedding(row["embedding"])

    def save_cached_query_embedding(
        self,
        query_hash: str,
        normalized_query: str,
        embedding: list[float],
        max_entries: int = 5000,
    ) -> None:
        """Save query embedding to cache and LRU-evict oldest entries beyond max_entries."""
        packed = _pack_embedding(embedding)
        with self._connection(write=True) as conn:
            next_ts = self._next_lru_timestamp(conn)
            conn.execute(
                """
                INSERT INTO query_embed_cache (
                    query_hash, normalized_query, embedding, hit_count, last_used_at
                )
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(query_hash) DO UPDATE SET
                    normalized_query = excluded.normalized_query,
                    embedding = excluded.embedding,
                    hit_count = query_embed_cache.hit_count + 1,
                    last_used_at = excluded.last_used_at
                """,
                (query_hash, normalized_query, packed, next_ts),
            )
            if max_entries <= 0:
                conn.execute("DELETE FROM query_embed_cache")
            else:
                conn.execute(
                    """
                    DELETE FROM query_embed_cache
                    WHERE query_hash IN (
                        SELECT query_hash
                        FROM query_embed_cache
                        ORDER BY last_used_at DESC
                        LIMIT -1 OFFSET ?
                    )
                    """,
                    (int(max_entries),),
                )

    def get_today_quota_usage(self, usage_date: str | None = None) -> dict[str, Any]:
        """Return embedding API quota counters for the given UTC date (default today)."""
        target_date = _utc_date_str(usage_date)
        with self._connection(write=False) as conn:
            row = conn.execute(
                "SELECT usage_date, requests_used, tokens_used FROM embed_quota_usage WHERE usage_date = ?",
                (target_date,),
            ).fetchone()
            if not row:
                return {"usage_date": target_date, "requests_used": 0, "tokens_used": 0}
            return {
                "usage_date": row["usage_date"],
                "requests_used": int(row["requests_used"]),
                "tokens_used": int(row["tokens_used"]),
            }

    def increment_embed_quota(
        self, tokens: int, requests: int = 1, usage_date: str | None = None
    ) -> dict[str, Any]:
        """Atomically increment daily embedding request and token counters."""
        target_date = _utc_date_str(usage_date)
        inc_tokens = max(0, int(tokens))
        inc_requests = max(0, int(requests))
        with self._connection(write=True) as conn:
            conn.execute(
                """
                INSERT INTO embed_quota_usage (usage_date, requests_used, tokens_used)
                VALUES (?, ?, ?)
                ON CONFLICT(usage_date) DO UPDATE SET
                    requests_used = embed_quota_usage.requests_used + excluded.requests_used,
                    tokens_used = embed_quota_usage.tokens_used + excluded.tokens_used
                """,
                (target_date, inc_requests, inc_tokens),
            )
            row = conn.execute(
                "SELECT usage_date, requests_used, tokens_used FROM embed_quota_usage WHERE usage_date = ?",
                (target_date,),
            ).fetchone()
            return {
                "usage_date": row["usage_date"],
                "requests_used": int(row["requests_used"]),
                "tokens_used": int(row["tokens_used"]),
            }

    def create_ingestion_job(
        self,
        filename: str,
        *,
        job_id: str | None = None,
        doc_id: str | None = None,
        status: str = "queued",
        total_chunks: int = 0,
        embedded_chunks: int = 0,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        """Create a background ingestion tracking record."""
        jid = job_id or f"job-{uuid.uuid4().hex[:12]}"
        with self._connection(write=True) as conn:
            conn.execute(
                """
                INSERT INTO ingestion_jobs (
                    job_id, doc_id, filename, status, total_chunks,
                    embedded_chunks, error_message, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    jid,
                    doc_id,
                    filename,
                    status,
                    int(total_chunks),
                    int(embedded_chunks),
                    error_message,
                ),
            )
        job = self.get_ingestion_job(jid)
        assert job is not None
        return job

    def update_ingestion_job(
        self,
        job_id: str,
        status: str | None = None,
        *,
        doc_id: Any = _UNSET,
        total_chunks: int | None = None,
        embedded_chunks: int | None = None,
        error_message: Any = _UNSET,
    ) -> dict[str, Any] | None:
        """Update an ingestion job's status and progress fields."""
        assignments: list[str] = ["updated_at = CURRENT_TIMESTAMP"]
        params: list[Any] = []
        if status is not None:
            assignments.append("status = ?")
            params.append(status)
        if doc_id is not _UNSET:
            assignments.append("doc_id = ?")
            params.append(doc_id)
        if total_chunks is not None:
            assignments.append("total_chunks = ?")
            params.append(int(total_chunks))
        if embedded_chunks is not None:
            assignments.append("embedded_chunks = ?")
            params.append(int(embedded_chunks))
        if error_message is not _UNSET:
            assignments.append("error_message = ?")
            params.append(error_message)

        params.append(job_id)
        with self._connection(write=True) as conn:
            cur = conn.execute(
                f"UPDATE ingestion_jobs SET {', '.join(assignments)} WHERE job_id = ?",
                params,
            )
            if cur.rowcount == 0:
                return None
        return self.get_ingestion_job(job_id)

    def get_ingestion_job(self, job_id: str) -> dict[str, Any] | None:
        """Fetch an ingestion job record by job_id."""
        with self._connection(write=False) as conn:
            row = conn.execute(
                """
                SELECT job_id, doc_id, filename, status, total_chunks,
                       embedded_chunks, error_message, updated_at
                FROM ingestion_jobs
                WHERE job_id = ?
                """,
                (job_id,),
            ).fetchone()
            if not row:
                return None
            return {
                "job_id": row["job_id"],
                "doc_id": row["doc_id"],
                "filename": row["filename"],
                "status": row["status"],
                "total_chunks": int(row["total_chunks"] or 0),
                "embedded_chunks": int(row["embedded_chunks"] or 0),
                "error_message": row["error_message"],
                "updated_at": row["updated_at"],
            }

    def seed_from_builtin_json_if_empty(self, json_path: Path) -> int:
        """Seed builtin FilmTec documents from JSON index if no builtin docs exist yet."""
        target = Path(json_path)
        if not target.exists():
            return 0

        with self._lock:
            with self._connection(write=False) as conn:
                existing_builtin = conn.execute(
                    "SELECT COUNT(*) FROM documents WHERE source_type = 'builtin'"
                ).fetchone()[0]
                if int(existing_builtin) > 0:
                    return 0

            payload = json.loads(target.read_text(encoding="utf-8"))
            raw_docs: list[dict[str, Any]] = payload.get("documents", [])
            raw_chunks: list[dict[str, Any]] = payload.get("chunks", [])

            chunks_by_doc: dict[str, list[dict[str, Any]]] = {}
            for c in raw_chunks:
                did = str(c.get("doc_id") or "").strip()
                if did:
                    chunks_by_doc.setdefault(did, []).append(c)

            docs_by_id: dict[str, dict[str, Any]] = {}
            for d in raw_docs:
                did = str(d.get("doc_id") or "").strip()
                if did:
                    docs_by_id[did] = d
            for did, d_chunks in chunks_by_doc.items():
                if did not in docs_by_id:
                    first = d_chunks[0]
                    docs_by_id[did] = {
                        "doc_id": did,
                        "doc_title": first.get("doc_title", did),
                        "form_no": first.get("form_no", did),
                        "revision": first.get("revision", ""),
                        "total_pages": max(int(ch.get("page_num", 0)) for ch in d_chunks),
                    }

            seeded_count = 0
            for did, doc_info in docs_by_id.items():
                d_chunks = chunks_by_doc.get(did, [])
                combined_parts = [str(doc_info.get("doc_title") or doc_info.get("title") or "")]
                prepared_chunks: list[dict[str, Any]] = []
                for ch in d_chunks:
                    content = str(ch.get("content", ""))
                    combined_parts.append(content)
                    prepared_chunks.append(
                        {
                            "external_id": ch.get("id") or ch.get("external_id") or "",
                            "form_no": ch.get("form_no") or doc_info.get("form_no") or did,
                            "chapter": ch.get("chapter") or "",
                            "section": ch.get("section") or "",
                            "page_num": int(ch.get("page_num") or 0),
                            "has_table": 1 if detect_has_table(content) else 0,
                            "content_hash": compute_content_hash(content),
                            "content": content,
                        }
                    )

                combined_text = "\n".join(combined_parts)
                doc_sha256 = hashlib.sha256(combined_text.encode("utf-8")).hexdigest()
                doc_meta = {
                    "doc_id": did,
                    "form_no": doc_info.get("form_no") or did,
                    "title": doc_info.get("doc_title") or doc_info.get("title") or did,
                    "revision": doc_info.get("revision") or "",
                    "source_type": "builtin",
                    "total_pages": int(doc_info.get("total_pages") or 0),
                    "membrane_models": extract_membrane_models(combined_text),
                    "part_numbers": extract_part_numbers(combined_text),
                    "sha256": doc_sha256,
                }
                self.upsert_document(doc_meta, prepared_chunks)
                seeded_count += 1

            return seeded_count
