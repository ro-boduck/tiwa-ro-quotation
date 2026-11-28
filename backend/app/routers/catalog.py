from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import UPLOADS_DIR
from app.auth import get_current_user, log_audit, require_roles
from app.constants import CATEGORY_BLOCKS, CATEGORY_NAME_MAP
from app.database import get_db
from app.models import MasterItem, SubAssembly, User
from app.schemas import MasterItemCreate, MasterItemOut, MasterItemUpdate
from app.services.catalog_seeder import seed_all_tiwa_data
from app.services.marketplace_search import normalize_search_text


router = APIRouter(prefix="/api/catalog", tags=["Catalog"])


@router.get("/categories")
def list_categories() -> list[dict[str, Any]]:
    return CATEGORY_BLOCKS


@router.get("/items", response_model=list[MasterItemOut])
def list_master_items(
    q: str = Query("", description="Search keyword or synonym"),
    category_code: str | None = None,
    limit: int = 2000,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MasterItem]:
    query = db.query(MasterItem)
    if category_code:
        query = query.filter(MasterItem.category_code == category_code)
    items = query.order_by(MasterItem.category_code, MasterItem.standard_name).all()
    if q.strip():
        qn = normalize_search_text(q)
        tokens = set(qn.split())
        filtered: list[MasterItem] = []
        for it in items:
            hay = normalize_search_text(" ".join([it.standard_name, it.sku_code] + (it.aliases_json or [])))
            if qn in hay or (tokens and tokens.issubset(set(hay.split()))):
                filtered.append(it)
        return filtered[:limit]
    return items[:limit]


@router.post("/items", response_model=MasterItemOut)
def create_master_item(
    payload: MasterItemCreate,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> MasterItem:
    if db.query(MasterItem).filter(MasterItem.sku_code == payload.sku_code).first():
        raise HTTPException(status_code=400, detail="SKU code already exists")
    data = payload.model_dump()
    if not data.get("category_name"):
        data["category_name"] = CATEGORY_NAME_MAP.get(payload.category_code, payload.category_code)
    item = MasterItem(**data)
    db.add(item)
    log_audit(db, user=user, action="CREATE_CATALOG_ITEM", detail={"sku": payload.sku_code, "unit_cost": payload.unit_cost})
    db.commit()
    db.refresh(item)
    return item


@router.patch("/items/{item_id}", response_model=MasterItemOut)
def update_master_item(
    item_id: int,
    payload: MasterItemUpdate,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> MasterItem:
    item = db.query(MasterItem).filter(MasterItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Master item not found")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(item, k, v)
    log_audit(db, user=user, action="UPDATE_CATALOG_ITEM", detail={"item_id": item_id, "fields": list(updates.keys())})
    db.commit()
    db.refresh(item)
    return item


@router.delete("/items/{item_id}")
def delete_master_item(
    item_id: int,
    user: User = Depends(require_roles("DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    item = db.query(MasterItem).filter(MasterItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Master item not found")
    log_audit(db, user=user, action="DELETE_CATALOG_ITEM", detail={"sku": item.sku_code, "name": item.standard_name})
    db.delete(item)
    db.commit()
    return {"status": "deleted"}


@router.get("/sub-assemblies")
def list_sub_assemblies(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(SubAssembly).all()
    return [
        {
            "id": r.id,
            "parent_item_id": r.parent_item_id,
            "parent_name": r.parent_item.standard_name if r.parent_item else "",
            "child_item_id": r.child_item_id,
            "child_name": r.child_item.standard_name if r.child_item else "",
            "qty_multiplier": r.qty_multiplier,
            "notes": r.notes,
        }
        for r in rows
    ]


@router.post("/import-excel")
async def import_pricelist_excel(
    category_code: str = Query("09_MEMBRANE_HOUSING"),
    file: UploadFile = File(...),
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    import uuid
    from pathlib import Path
    raw_bytes = await file.read()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".xlsx", ".xlsm") or not raw_bytes.startswith(b"PK\x03\x04") or len(raw_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File import harus berupa XLSX valid <= 15 MB.")
    dst = UPLOADS_DIR / f"import_{uuid.uuid4().hex[:12]}{ext}"
    dst.write_bytes(raw_bytes)
    wb = openpyxl.load_workbook(dst, data_only=True, read_only=True)
    ws = wb.active
    imported = 0
    for r_idx, row in enumerate(ws.iter_rows(min_row=2, max_col=4, values_only=True), start=2):
        name = row[0] or (row[1] if len(row) > 1 else None)
        price = (row[2] if len(row) > 2 else None) or (row[1] if len(row) > 1 else None)
        if not name or not isinstance(price, (int, float)):
            continue
        name_s = str(name).strip()
        if len(name_s) < 3 or price <= 0:
            continue
        existing = db.query(MasterItem).filter(MasterItem.standard_name == name_s).first()
        if existing:
            existing.unit_cost = float(price)
            existing.price_source = "SUPPLIER_PRICELIST"
        else:
            db.add(
                MasterItem(
                    sku_code=f"IMP-{r_idx}-{abs(hash(name_s)) % 100000}",
                    category_code=category_code,
                    category_name=CATEGORY_NAME_MAP.get(category_code, category_code),
                    standard_name=name_s,
                    unit_cost=float(price),
                    price_source="SUPPLIER_PRICELIST",
                )
            )
        imported += 1
    wb.close()
    log_audit(db, user=user, action="IMPORT_PRICELIST_EXCEL", detail={"file": file.filename, "imported": imported})
    db.commit()
    return {"imported_or_updated": imported, "file": file.filename}


@router.post("/reseed-tiwa")
def reseed_tiwa(
    user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = seed_all_tiwa_data(db)
    log_audit(db, user=user, action="RESEED_TIWA", detail=res)
    db.commit()
    return res
