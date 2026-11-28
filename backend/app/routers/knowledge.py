"""Knowledge Base & DuPont FilmTec™ RAG API router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Project, User
from app.schemas import (
    RagDocumentMeta,
    RagQueryRequest,
    RagQueryResponse,
    RagSourceChunk,
    RagStatsResponse,
)
from app.auth import get_current_user, log_audit, require_roles
from app.services.rag_knowledge import (
    answer_rag_question,
    get_knowledge_stats,
    ingest_uploaded_pdf,
    search_knowledge,
)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge-rag"])


@router.get("/stats", response_model=RagStatsResponse)
def knowledge_stats(_user: User = Depends(get_current_user)) -> RagStatsResponse:
    stats = get_knowledge_stats()
    return RagStatsResponse(
        total_documents=stats["total_documents"],
        total_chunks=stats["total_chunks"],
        documents=[RagDocumentMeta(**d) for d in stats["documents"]],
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
    )
    return RagQueryResponse(
        query=result["query"],
        mode=result["mode"],
        answer=result["answer"],
        key_takeaways=result["key_takeaways"],
        sources=[RagSourceChunk(**s) for s in result["sources"]],
        total_indexed_chunks=result["total_indexed_chunks"],
    )


@router.post("/upload", response_model=RagDocumentMeta)
async def knowledge_upload_pdf(
    file: UploadFile = File(...),
    doc_title: str | None = Form(default=None),
    form_no: str | None = Form(default=None),
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> RagDocumentMeta:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=422, detail="Hanya file PDF yang didukung untuk basis pengetahuan RAG")
    raw = await file.read()
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran PDF maksimal 25 MB")
    try:
        meta = ingest_uploaded_pdf(
            file.filename,
            raw,
            doc_title=doc_title,
            form_no=form_no,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Gagal mem-parsing PDF RAG: {exc}") from exc

    log_audit(
        db,
        user=user,
        action="KNOWLEDGE_UPLOAD_PDF",
        detail={"doc_id": meta["doc_id"], "doc_title": meta["doc_title"], "chunk_count": meta["chunk_count"]},
    )
    db.commit()
    return RagDocumentMeta(**meta)
