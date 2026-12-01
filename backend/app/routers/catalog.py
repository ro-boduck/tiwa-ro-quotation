from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import uuid

import openpyxl
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import UPLOADS_DIR
from app.auth import get_current_user, log_audit, require_roles
from app.constants import CATEGORY_BLOCKS, CATEGORY_NAME_MAP
from app.database import get_db
from app.models import MasterItem, SubAssembly, User
from app.schemas import (
    CatalogImportConfirmRequest,
    CatalogImportConfirmResponse,
    CatalogImportPreviewResponse,
    MasterItemCreate,
    MasterItemOut,
    MasterItemUpdate,
)
from app.services.catalog_importer import VALID_CATEGORY_CODES, preview_catalog_document
from app.services.catalog_normalizer import normalize_catalog_database, normalize_catalog_item_name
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


@router.post("/import/preview", response_model=CatalogImportPreviewResponse)
async def preview_catalog_import(
    file: UploadFile = File(...),
    default_category_code: str = Form(""),
    ocr_mode: str = Form("auto"),
    _user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    filename = file.filename or "katalog"
    ext = Path(filename).suffix.lower()
    if ext not in (".pdf", ".xlsx", ".xlsm", ".docx"):
        raise HTTPException(
            status_code=400,
            detail="Format file harus berupa PDF (.pdf), Excel (.xlsx/.xlsm), atau Word (.docx).",
        )
    if len(raw_bytes) == 0 or len(raw_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Ukuran file maksimal 20 MB.")
    if ext == ".pdf" and not raw_bytes.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File PDF tidak valid.")
    if ext in (".xlsx", ".xlsm", ".docx") and not raw_bytes.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail="File dokumen Office tidak valid.")

    clean_default_cat = default_category_code.strip() or None
    if clean_default_cat and clean_default_cat not in VALID_CATEGORY_CODES:
        clean_default_cat = None
    clean_ocr_mode = "force_ocr" if ocr_mode == "force_ocr" else "auto"

    tmp_path = UPLOADS_DIR / f"cat_preview_{uuid.uuid4().hex[:12]}{ext}"
    tmp_path.write_bytes(raw_bytes)
    try:
        return await preview_catalog_document(
            tmp_path,
            filename,
            db,
            default_category_code=clean_default_cat,
            ocr_mode=clean_ocr_mode,
        )
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


@router.post("/import/confirm", response_model=CatalogImportConfirmResponse)
def confirm_catalog_import(
    payload: CatalogImportConfirmRequest,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not payload.items:
        raise HTTPException(status_code=400, detail="Pilih minimal 1 item untuk dimasukkan ke database.")

    existing_all = db.query(MasterItem).all()
    by_id: dict[int, MasterItem] = {it.id: it for it in existing_all}
    by_sku: dict[str, MasterItem] = {it.sku_code.strip().upper(): it for it in existing_all}
    by_norm_name: dict[str, MasterItem] = {
        normalize_search_text(it.standard_name): it
        for it in existing_all
        if normalize_search_text(it.standard_name)
    }

    created_count = 0
    updated_count = 0
    skipped_count = 0
    committed_rows: list[MasterItem] = []
    now_ts = datetime.now(timezone.utc)

    for idx, row in enumerate(payload.items, start=1):
        name = normalize_catalog_item_name(row.standard_name)
        if len(name) < 2:
            skipped_count += 1
            continue
        cat_code = row.category_code if row.category_code in VALID_CATEGORY_CODES else "09_MEMBRANE_HOUSING"
        cat_name = CATEGORY_NAME_MAP.get(cat_code, cat_code)
        unit = (row.unit or "pcs").strip()[:32] or "pcs"
        unit_cost = max(0.0, float(row.unit_cost or 0.0))
        ship_cost = max(0.0, float(row.default_shipping_cost or 0.0))
        sku_clean = row.sku_code.strip().upper()[:120]
        if not sku_clean:
            sku_clean = f"IMP-{cat_code.split('_')[0]}-{idx:03d}"

        norm_name = normalize_search_text(name)
        target: MasterItem | None = None
        if row.matched_item_id and row.matched_item_id in by_id:
            target = by_id[row.matched_item_id]
        elif sku_clean in by_sku:
            target = by_sku[sku_clean]
        elif norm_name and norm_name in by_norm_name:
            target = by_norm_name[norm_name]

        if target is not None:
            if payload.conflict_mode == "skip_existing":
                skipped_count += 1
                continue
            target.standard_name = name[:400]
            target.category_code = cat_code
            target.category_name = cat_name
            target.unit = unit
            target.unit_cost = unit_cost
            target.default_shipping_cost = ship_cost
            target.price_source = payload.price_source
            target.price_updated_at = now_ts
            merged_aliases = list(dict.fromkeys([*(target.aliases_json or []), *(row.aliases_json or [])]))
            target.aliases_json = merged_aliases[:15]
            updated_count += 1
            committed_rows.append(target)
            continue

        # Ensure unique SKU before insert
        candidate_sku = sku_clean
        suffix = 2
        while candidate_sku in by_sku:
            candidate_sku = f"{sku_clean[:112]}-{suffix}"
            suffix += 1

        new_item = MasterItem(
            sku_code=candidate_sku,
            category_code=cat_code,
            category_name=cat_name,
            standard_name=name[:400],
            unit=unit,
            unit_cost=unit_cost,
            default_shipping_cost=ship_cost,
            aliases_json=list(dict.fromkeys(a.strip() for a in (row.aliases_json or []) if a.strip()))[:15],
            price_source=payload.price_source,
            price_updated_at=now_ts,
        )
        db.add(new_item)
        by_sku[candidate_sku] = new_item
        if norm_name:
            by_norm_name[norm_name] = new_item
        created_count += 1
        committed_rows.append(new_item)

    log_audit(
        db,
        user=user,
        action="CONFIRM_CATALOG_IMPORT",
        detail={
            "file": payload.file_name,
            "created": created_count,
            "updated": updated_count,
            "skipped": skipped_count,
            "conflict_mode": payload.conflict_mode,
            "ocr_used": payload.ocr_used,
        },
    )
    db.commit()
    for obj in committed_rows:
        db.refresh(obj)

    return {
        "created_count": created_count,
        "updated_count": updated_count,
        "skipped_count": skipped_count,
        "total_committed": len(committed_rows),
        "file_name": payload.file_name,
        "items": committed_rows,
    }


@router.post("/normalize-names")
def normalize_catalog_names_endpoint(
    dry_run: bool = Query(False),
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = normalize_catalog_database(db, dry_run=dry_run)
    if not dry_run:
        log_audit(
            db,
            user=user,
            action="NORMALIZE_CATALOG_NAMES",
            detail={"total_scanned": res["total_scanned"], "changed_count": res["changed_count"]},
        )
        db.commit()
    return res


@router.post("/reseed-tiwa")
def reseed_tiwa(
    user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = seed_all_tiwa_data(db)
    log_audit(db, user=user, action="RESEED_TIWA", detail=res)
    db.commit()
    return res
