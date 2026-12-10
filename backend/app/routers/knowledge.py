"""Knowledge Base & DuPont FilmTec™ RAG API router."""
from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit, require_roles
from app.database import get_db
from app.models import Project, User
from app.schemas import (
    RagDeleteResponse,
    RagDocumentMeta,
    RagQueryRequest,
    RagQueryResponse,
    RagSourceChunk,
    RagStatsResponse,
    RagUploadJobResponse,
    RagUploadStatusResponse,
)
from app.services import rag_knowledge
from app.services.rag_db import RagDatabase
from app.services.rag_embeddings import embed_pending_chunks
from app.services.rag_knowledge import (
    answer_rag_question,
    get_knowledge_stats,
    search_knowledge,
)
from app.services.rag_parser import parse_pdf_to_chunks_v2

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/knowledge", tags=["knowledge-rag"])

_EMBED_RPD_LIMIT = 900
_SECRET_REDACT_RE = re.compile(r"(?:Bearer\s+\S+|AIza[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{8,})")


def _sanitize_error_message(exc: Exception) -> str:
    cleaned = _SECRET_REDACT_RE.sub("[REDACTED]", str(exc))
    return cleaned[:500] or type(exc).__name__


def _run_background_embed_job(db_path: Path, doc_id: str, job_id: str) -> None:
    """Embed pending chunks for an uploaded document without crashing request lifecycle."""
    bg_db: RagDatabase | None = None
    try:
        bg_db = RagDatabase(db_path)
        bg_db.update_ingestion_job(job_id, "embedding")
        res = embed_pending_chunks(bg_db, doc_id=doc_id, job_id=job_id)
        cur_job = bg_db.get_ingestion_job(job_id)
        if cur_job and cur_job.get("status") != "ready":
            embedded = int(cur_job.get("embedded_chunks") or 0)
            if isinstance(res, dict):
                embedded = max(embedded, int(res.get("embedded") or 0))
            bg_db.update_ingestion_job(job_id, "ready", embedded_chunks=embedded)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Background embedding failed for job %s: %s", job_id, type(exc).__name__)
        if bg_db is not None:
            try:
                bg_db.update_ingestion_job(
                    job_id,
                    "failed",
                    error_message=_sanitize_error_message(exc),
                )
            except Exception:  # noqa: BLE001
                logger.warning("Could not persist failed status for job %s", job_id)


@router.get("/stats", response_model=RagStatsResponse)
def knowledge_stats(_user: User = Depends(get_current_user)) -> RagStatsResponse:
    stats = get_knowledge_stats()
    used = int((stats.get("embed_quota_usage") or {}).get("requests_used") or 0)
    return RagStatsResponse(
        total_documents=stats["total_documents"],
        total_chunks=stats["total_chunks"],
        documents=[RagDocumentMeta(**d) for d in stats["documents"]],
        embed_quota_remaining_rpd=max(0, _EMBED_RPD_LIMIT - used),
        embed_quota_limit_rpd=_EMBED_RPD_LIMIT,
    )


@router.get("/search", response_model=list[RagSourceChunk])
def knowledge_search(
    q: str,
    top_k: int = 5,
    doc_id: str | None = None,
    _user: User = Depends(get_current_user),
) -> list[RagSourceChunk]:
    if not q.strip():
        raise HTTPException(status_code=422, detail="Parameter pencarian q tidak boleh kosong")
    hits = search_knowledge(q, top_k=top_k, doc_id=doc_id)
    return [RagSourceChunk(**h) for h in hits]


@router.post("/query", response_model=RagQueryResponse)
async def knowledge_query(
    payload: RagQueryRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RagQueryResponse:
    if not payload.query.strip():
        raise HTTPException(status_code=422, detail="Pertanyaan tidak boleh kosong")

    project_ctx = None
    if payload.project_id is not None:
        p = db.query(Project).filter(Project.id == payload.project_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Project not found")
        project_ctx = {
            "proposal_no": p.proposal_no,
            "system_type": p.system_type,
            "capacity_m3_day": p.capacity_m3_day,
            "raw_tds_ppm": p.raw_tds_ppm,
            "lab_params_json": p.lab_params_json,
            "projection_params_json": p.projection_params_json,
            "active_modules_json": p.active_modules_json,
        }

    result = await answer_rag_question(
        payload.query,
        project_context=project_ctx,
        doc_id=payload.doc_id,
        top_k=payload.top_k,
        reasoning_effort=payload.reasoning_effort,
        enable_generative_ui=payload.enable_generative_ui,
    )
    return RagQueryResponse(
        query=result["query"],
        mode=result["mode"],
        answer=result["answer"],
        key_takeaways=result["key_takeaways"],
        sources=[RagSourceChunk(**s) for s in result["sources"]],
        total_indexed_chunks=result["total_indexed_chunks"],
        ui_widgets=result.get("ui_widgets") or [],
        reasoning_effort_used=result.get("reasoning_effort_used"),
    )


@router.post("/upload", status_code=202, response_model=RagUploadJobResponse)
async def knowledge_upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    doc_title: str | None = Form(default=None),
    form_no: str | None = Form(default=None),
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> RagUploadJobResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=422,
            detail="Hanya file PDF yang didukung untuk basis pengetahuan RAG",
        )
    raw = await file.read()
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran PDF maksimal 25 MB")

    safe_name = Path(file.filename).name
    doc_id = (
        re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(safe_name).stem).strip("-").lower()
        or f"doc-{uuid.uuid4().hex[:8]}"
    )

    rag_db = rag_knowledge._STORE.get_db()
    existing_doc = rag_db.get_document(doc_id)
    if existing_doc and existing_doc.get("source_type") == "builtin":
        doc_id = f"{doc_id}-custom"

    resolved_title = (doc_title or "").strip() or safe_name
    resolved_form = (form_no or "").strip() or doc_id

    try:
        doc_meta, chunks = parse_pdf_to_chunks_v2(
            raw,
            doc_id=doc_id,
            doc_title=resolved_title,
            form_no=resolved_form,
            revision="Custom Upload",
            source_type="custom",
            filename=safe_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Gagal mem-parsing PDF RAG: {exc}") from exc

    upsert_res = rag_db.upsert_document(doc_meta, chunks)
    rag_knowledge._STORE._signature = None

    pending_ids = upsert_res.get("pending_chunk_ids") or []
    job = rag_db.create_ingestion_job(
        filename=safe_name,
        doc_id=doc_id,
        status="queued" if pending_ids else "ready",
        total_chunks=len(chunks),
        embedded_chunks=int(upsert_res.get("reused_embeddings") or 0),
    )

    if pending_ids:
        background_tasks.add_task(
            _run_background_embed_job,
            rag_db.db_path,
            doc_id,
            job["job_id"],
        )

    log_audit(
        db,
        user=user,
        action="KNOWLEDGE_UPLOAD_PDF",
        detail={
            "job_id": job["job_id"],
            "doc_id": doc_id,
            "doc_title": resolved_title,
            "chunk_count": len(chunks),
            "status": job["status"],
        },
    )
    db.commit()
    return RagUploadJobResponse(
        job_id=job["job_id"],
        status=job["status"],
        doc_id=doc_id,
        doc_title=resolved_title,
        form_no=resolved_form,
        revision="Custom Upload",
        total_pages=int(doc_meta.get("total_pages") or 0),
        chunk_count=len(chunks),
        source_type="custom",
    )


@router.get("/upload/{job_id}", response_model=RagUploadStatusResponse)
def knowledge_upload_status(
    job_id: str,
    _user: User = Depends(get_current_user),
) -> RagUploadStatusResponse:
    rag_db = rag_knowledge._STORE.get_db()
    job = rag_db.get_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job unggah RAG tidak ditemukan")
    return RagUploadStatusResponse(**job)


@router.delete("/{doc_id}", response_model=RagDeleteResponse)
def knowledge_delete_document(
    doc_id: str,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> RagDeleteResponse:
    rag_db = rag_knowledge._STORE.get_db()
    doc = rag_db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Dokumen RAG tidak ditemukan")
    if doc.get("source_type") == "builtin":
        raise HTTPException(status_code=403, detail="Dokumen bawaan tidak dapat dihapus")

    deleted = rag_db.delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Dokumen RAG tidak ditemukan")

    rag_knowledge._STORE._signature = None
    log_audit(
        db,
        user=user,
        action="KNOWLEDGE_DELETE_PDF",
        detail={"doc_id": doc_id, "doc_title": doc.get("doc_title", doc_id)},
    )
    db.commit()
    return RagDeleteResponse(deleted=True, doc_id=doc_id)
