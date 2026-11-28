from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import load_settings
from app.auth import get_current_user, log_audit
from app.database import get_db
from app.models import Project, User
from app.services.calculator import calculate_project_summary
from app.services.excel_exporter import generate_hpp_excel
from app.services.pfd_composer import compose_pfd_svg, render_pfd_png
from app.services.proposal_generator import generate_proposal_docx, generate_proposal_pdf


router = APIRouter(prefix="/api/projects/{project_id}/export", tags=["Exports"])


def _get_project_or_404(project_id: int, db: Session) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


@router.get("/pfd.svg")
def export_pfd_svg(
    project_id: int,
    embed_images: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    p = _get_project_or_404(project_id, db)
    svg = compose_pfd_svg(p, embed_images=embed_images)
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/pfd.png")
def export_pfd_png(
    project_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    png_path = render_pfd_png(p)
    return FileResponse(path=png_path, filename=f"PFD_{p.id}.png", media_type="image/png")


@router.get("/hpp.xlsx")
def export_hpp_excel(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    docx_path = generate_proposal_docx(p)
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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    p = _get_project_or_404(project_id, db)
    summary = calculate_project_summary(p)

    # Zero-Price Guardrail (Section 6.3 Tier 4)
    if summary["unpriced_active_items_count"] > 0:
        names = ", ".join(x["item_name"] for x in summary["unpriced_active_items"][:3])
        raise HTTPException(
            status_code=422,
            detail=(
                f"ZERO_PRICE_GUARDRAIL: Ekspor PDF Penawaran Final dikunci karena masih ada "
                f"{summary['unpriced_active_items_count']} komponen aktif berstatus NEEDS_MANUAL_QUOTE / Rp 0 ({names})."
            ),
        )

    # Optional Director Approval Gate (Section 7)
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

    pdf_path = generate_proposal_pdf(p)
    log_audit(db, user=user, action="EXPORT_PROPOSAL_PDF", project_id=p.id, detail={"file": pdf_path.name, "status": p.status})
    db.commit()
    return FileResponse(path=pdf_path, filename=pdf_path.name, media_type="application/pdf")
