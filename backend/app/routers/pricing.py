from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit
from app.database import get_db
from app.models import MasterItem, Project, ProjectBomItem, User
from app.schemas import ApplyPriceCandidateRequest, MarketplaceSearchRequest, MarketplaceSearchResponse
from app.services.calculator import calculate_project_summary
from app.services.marketplace_search import search_marketplace_candidates


router = APIRouter(prefix="/api/pricing", tags=["Marketplace Pricing"])


@router.post("/search", response_model=MarketplaceSearchResponse)
async def search_marketplace(
    payload: MarketplaceSearchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarketplaceSearchResponse:
    return await search_marketplace_candidates(
        db=db,
        query=payload.query,
        material=payload.material,
        size=payload.size,
        relax_query=payload.relax_query,
    )


@router.post("/apply-candidate")
def apply_price_candidate(
    payload: ApplyPriceCandidateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.save_to_master_catalog and user.role not in ("ENGINEER", "ADMIN", "DIRECTOR", "DEVELOPER"):
        raise HTTPException(
            status_code=403,
            detail="Hanya role ENGINEER, DIRECTOR, ADMIN, atau DEVELOPER yang boleh menyimpan harga ke Master Catalog.",
        )
    bom_item = db.query(ProjectBomItem).filter(ProjectBomItem.id == payload.bom_item_id).first()
    if not bom_item:
        raise HTTPException(status_code=404, detail="BoM item not found")

    if payload.custom_name:
        bom_item.item_name = payload.custom_name
    bom_item.unit_cost = float(payload.unit_cost)
    bom_item.shipping_cost = float(payload.shipping_cost)
    bom_item.source_url = payload.source_url
    bom_item.price_status = payload.price_status

    # Layer 3: Self-Growing Catalog (opt-in only, role-gated)
    saved_master_id = bom_item.item_id
    if payload.save_to_master_catalog and payload.unit_cost > 0:
        if bom_item.item_id:
            m = db.query(MasterItem).filter(MasterItem.id == bom_item.item_id).first()
            if m:
                m.unit_cost = float(payload.unit_cost)
                m.default_shipping_cost = float(payload.shipping_cost)
                m.source_url = payload.source_url
                m.price_source = "TOKOPEDIA" if payload.price_status == "MARKETPLACE" else "MANUAL"
                m.price_updated_at = datetime.now(timezone.utc)
        else:
            sku = f"MKT-{bom_item.id}-{int(datetime.now().timestamp())}"
            m = MasterItem(
                sku_code=sku,
                category_code=bom_item.category_code,
                category_name=bom_item.category_name,
                section_type=bom_item.section_type,
                standard_name=bom_item.item_name,
                unit=bom_item.unit,
                unit_cost=float(payload.unit_cost),
                default_shipping_cost=float(payload.shipping_cost),
                price_source="TOKOPEDIA" if payload.price_status == "MARKETPLACE" else "MANUAL",
                source_url=payload.source_url,
                price_updated_at=datetime.now(timezone.utc),
            )
            db.add(m)
            db.flush()
            bom_item.item_id = m.id
            saved_master_id = m.id

    project = db.query(Project).filter(Project.id == bom_item.project_id).first()
    if project:
        db.flush()
        db.refresh(project)
        project.summary_json = calculate_project_summary(project)
        project.risk_tier = project.summary_json.get("risk_tier", "MEDIUM")
        log_audit(
            db,
            user=user,
            action="APPLY_PRICE_CANDIDATE",
            project_id=project.id,
            detail={
                "bom_item_id": bom_item.id,
                "unit_cost": bom_item.unit_cost,
                "price_status": bom_item.price_status,
                "save_to_master_catalog": payload.save_to_master_catalog,
            },
        )
    db.commit()

    return {
        "status": "applied",
        "bom_item_id": bom_item.id,
        "master_item_id": saved_master_id,
        "summary": project.summary_json if project else {},
    }
