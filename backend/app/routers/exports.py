from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import load_settings
from app.auth import get_current_user, log_audit
from app.database import get_db
from app.models import Project, User
from app.services.calculator import calculate_project_summary
from app.services.consistency_checker import run_consistency_audit
from app.services.excel_exporter import generate_hpp_excel
from app.services.pfd_composer import compose_pfd_svg, generate_pfd_drawio, render_pfd_png
from app.services.proposal_generator import generate_proposal_docx, generate_proposal_pdf


router = APIRouter(prefix="/api/projects/{project_id}/export", tags=["Exports"])


def _get_project_or_404(project_id: int, db: Session) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


def _enforce_export_gates(
    p: Project,
    *,
    strict_commercial: bool,
    allow_draft: bool = False,
) -> None:
    summary = calculate_project_summary(p)
    audit = run_consistency_audit(p)

    if strict_commercial:
        if summary["unpriced_active_items_count"] > 0:
            names = ", ".join(x["item_name"] for x in summary["unpriced_active_items"][:3])
            raise HTTPException(
                status_code=422,
                detail=(
                    f"ZERO_PRICE_GUARDRAIL: Ekspor Penawaran Final dikunci karena masih ada "
                    f"{summary['unpriced_active_items_count']} komponen aktif berstatus NEEDS_MANUAL_QUOTE / Rp 0 ({names})."
                ),
            )
        settings = load_settings()
        if (
            settings.require_director_approval
            and summary["grand_total_incl_ppn"] >= settings.approval_threshold_idr
            and p.status != "APPROVED"
        ):
            raise HTTPException(
                status_code=403,
                detail="APPROVAL_REQUIRED: Nilai penawaran melebihi ambang batas persetujuan Direktur.",
            )

    if not allow_draft and not getattr(p, "is_reference", False) and audit["critical_count"] > 0:
        crit_codes = ", ".join(c["code"] for c in audit["checks"] if c["severity"] == "CRITICAL")
        raise HTTPException(
            status_code=422,
            detail=f"CONSISTENCY_GATE_BLOCKED: Ekspor ditolak karena {audit['critical_count']} error CRITICAL ({crit_codes}).",
        )


@router.get("/pfd.svg")
def export_pfd_svg(
    project_id: int,
    embed_images: bool = True,
    lang: str = "id",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    p = _get_project_or_404(project_id, db)
    svg = compose_pfd_svg(p, embed_images=embed_images, lang=lang)
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/pfd.drawio")
def export_pfd_drawio(
    project_id: int,
    lang: str = "id",
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    drawio_path = generate_pfd_drawio(p, lang=lang)
    return FileResponse(path=drawio_path, filename=f"PFD_{p.id}.drawio", media_type="application/xml")


@router.get("/pfd.png")
def export_pfd_png(
    project_id: int,
    lang: str = "id",
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    png_path = render_pfd_png(p, lang=lang)
    return FileResponse(path=png_path, filename=f"PFD_{p.id}.png", media_type="image/png")


@router.get("/hpp.xlsx")
def export_hpp_excel(
    project_id: int,
    allow_draft: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    _enforce_export_gates(p, strict_commercial=False, allow_draft=allow_draft)
    xlsx_path = generate_hpp_excel(p)
    log_audit(db, user=user, action="EXPORT_HPP_EXCEL", project_id=p.id, detail={"file": xlsx_path.name})
    db.commit()
    return FileResponse(
        path=xlsx_path,
        filename=xlsx_path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/proposal.docx")
def export_proposal_docx(
    project_id: int,
    lang: str | None = None,
    include_rab: bool | None = None,
    allow_draft: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    _enforce_export_gates(p, strict_commercial=True, allow_draft=allow_draft)
    docx_path = generate_proposal_docx(p, lang=lang, include_rab=include_rab)
    log_audit(db, user=user, action="EXPORT_PROPOSAL_DOCX", project_id=p.id, detail={"file": docx_path.name, "status": p.status})
    db.commit()
    return FileResponse(
        path=docx_path,
        filename=docx_path.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/proposal.pdf")
def export_proposal_pdf(
    project_id: int,
    lang: str | None = None,
    include_rab: bool | None = None,
    allow_draft: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    _enforce_export_gates(p, strict_commercial=True, allow_draft=allow_draft)
    pdf_path = generate_proposal_pdf(p, lang=lang, include_rab=include_rab)
    log_audit(db, user=user, action="EXPORT_PROPOSAL_PDF", project_id=p.id, detail={"file": pdf_path.name, "status": p.status})
    db.commit()
    return FileResponse(path=pdf_path, filename=pdf_path.name, media_type="application/pdf")
