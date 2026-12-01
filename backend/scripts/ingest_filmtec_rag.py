"""Ingest DuPont FilmTec™ RO Technical Manual & BW30 PRO-400 PDS into RAG v2 SQLite DB.

Usage:
    py -3.11 scripts/ingest_filmtec_rag.py
    py -3.11 scripts/ingest_filmtec_rag.py --skip-embed
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import RAG_DB_PATH
from app.services.rag_db import RagDatabase
from app.services.rag_embeddings import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_MAX_RPD,
    DEFAULT_MAX_TPM,
    embed_pending_chunks,
)
from app.services.rag_parser import parse_pdf_to_chunks_v2

OUTPUT_INDEX_PATH = BACKEND_DIR / "assets" / "knowledge" / "filmtec_rag_index.json"

DEFAULT_SOURCES: list[dict[str, Any]] = [
    {
        "path": Path(r"C:\Users\Maliqy IT\Downloads\RO-NF-FilmTec-Manual-45-D01504-en (5).pdf"),
        "doc_id": "45-D01504-en",
        "doc_title": "FilmTec™ Reverse Osmosis Membranes Technical Manual (Form No. 45-D01504-en, Rev. 17)",
        "form_no": "45-D01504-en",
        "revision": "Rev. 17 (Oct 2024)",
        "skip_pages": {1, 2, 3, 4, 5, 6, 7, 8, 9},  # Cover & multi-page Table of Contents
    },
    {
        "path": Path(r"C:\Users\Maliqy IT\Downloads\RO-FilmTec-BW30-PRO-400-PDS-45-D03742-en (2).pdf"),
        "doc_id": "45-D03742-en",
        "doc_title": "FilmTec™ BW30 PRO-400 Element Product Data Sheet (Form No. 45-D03742-en, Rev. 4)",
        "form_no": "45-D03742-en",
        "revision": "Rev. 4 (Nov 2024)",
        "skip_pages": set(),
    },
]


def _write_json_index(
    index_path: Path,
    documents_meta: list[dict[str, Any]],
    all_chunks: list[dict[str, Any]],
) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "documents": documents_meta,
        "chunks": all_chunks,
    }
    index_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    size_kb = index_path.stat().st_size / 1024.0
    print(f"Saved RAG JSON index to {index_path} ({len(all_chunks)} chunks, {size_kb:.1f} KB)")


def run_ingestion(
    *,
    db_path: Path = RAG_DB_PATH,
    index_path: Path = OUTPUT_INDEX_PATH,
    sources: list[dict[str, Any]] | None = None,
    skip_embed: bool = False,
    write_json: bool = False,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_tpm: int = DEFAULT_MAX_TPM,
    max_rpd: int = DEFAULT_MAX_RPD,
) -> dict[str, Any]:
    """Ingest builtin FilmTec PDFs (or fallback JSON index) into RagDatabase."""
    db = RagDatabase(db_path)
    target_sources = DEFAULT_SOURCES if sources is None else sources

    ingested_from_pdf = 0
    seeded_from_json = 0
    total_chunks = 0
    reused_embeddings = 0
    documents_meta: list[dict[str, Any]] = []
    all_chunks: list[dict[str, Any]] = []

    for src in target_sources:
        pdf_path = Path(src["path"])
        if not pdf_path.exists():
            print(f"[WARN] Source PDF not found: {pdf_path}", file=sys.stderr)
            continue

        doc_meta, chunks = parse_pdf_to_chunks_v2(
            pdf_path,
            doc_id=src["doc_id"],
            doc_title=src["doc_title"],
            form_no=src["form_no"],
            revision=src["revision"],
            source_type="builtin",
            skip_pages=src.get("skip_pages"),
            filename=pdf_path.name,
        )
        upsert_res = db.upsert_document(doc_meta, chunks)
        ingested_from_pdf += 1
        total_chunks += len(chunks)
        reused_embeddings += int(upsert_res.get("reused_embeddings", 0))

        documents_meta.append(
            {
                "doc_id": doc_meta["doc_id"],
                "doc_title": doc_meta["doc_title"],
                "form_no": doc_meta["form_no"],
                "revision": doc_meta["revision"],
                "total_pages": doc_meta["total_pages"],
                "chunk_count": len(chunks),
            }
        )
        all_chunks.extend(chunks)

        print(
            f"Indexed {doc_meta['doc_title']}: {doc_meta['total_pages']} pages -> "
            f"{len(chunks)} chunks (reused={upsert_res['reused_embeddings']}, "
            f"pending={len(upsert_res['pending_chunk_ids'])})"
        )

    if ingested_from_pdf == 0:
        seeded_from_json = db.seed_from_builtin_json_if_empty(index_path)
        print(
            f"[INFO] Source PDFs missing; seeded {seeded_from_json} builtin document(s) "
            f"from {index_path}"
        )
    elif write_json:
        _write_json_index(index_path, documents_meta, all_chunks)

    embed_summary = {"pending": 0, "embedded": 0, "skipped": 0}
    if skip_embed:
        print("[INFO] --skip-embed enabled; skipping vector embeddings (FTS5-only build).")
    else:
        embed_summary = embed_pending_chunks(
            db,
            batch_size=batch_size,
            max_tpm=max_tpm,
            max_rpd=max_rpd,
        )
        print(
            f"Embeddings complete: pending={embed_summary['pending']}, "
            f"embedded={embed_summary['embedded']}, skipped={embed_summary['skipped']}"
        )

    return {
        "db_path": str(db_path),
        "ingested_from_pdf": ingested_from_pdf,
        "seeded_from_json": seeded_from_json,
        "total_chunks": total_chunks,
        "reused_embeddings": reused_embeddings,
        "embed_summary": embed_summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ingest DuPont FilmTec™ manuals & PDS into RAG v2 SQLite FTS5 + vector DB."
    )
    parser.add_argument(
        "--skip-embed",
        action="store_true",
        help="Skip embedding API calls and build FTS5 index only.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=RAG_DB_PATH,
        help="Path to SQLite RAG database (default: app.config.RAG_DB_PATH).",
    )
    parser.add_argument(
        "--index-path",
        type=Path,
        default=OUTPUT_INDEX_PATH,
        help="Path to fallback builtin JSON index.",
    )
    parser.add_argument(
        "--write-json",
        action="store_true",
        help="Also export parsed chunks back to --index-path when source PDFs exist.",
    )
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--max-tpm", type=int, default=DEFAULT_MAX_TPM)
    parser.add_argument("--max-rpd", type=int, default=DEFAULT_MAX_RPD)

    args = parser.parse_args(argv)
    run_ingestion(
        db_path=args.db_path,
        index_path=args.index_path,
        skip_embed=args.skip_embed,
        write_json=args.write_json,
        batch_size=args.batch_size,
        max_tpm=args.max_tpm,
        max_rpd=args.max_rpd,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
