from __future__ import annotations

import asyncio
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit, require_roles
from app.config import ASSETS_MEDIA_DIR, RAW_DATA_DIR, UPLOADS_DIR, load_settings
from app.constants import CATEGORY_NAME_MAP
from app.database import get_db
from app.models import AuditLog, Project, ProjectBomItem, User
from app.schemas import (
    AuditLogOut,
    CoPilotRequest,
    CoPilotResponse,
    CoPilotSuggestionsResponse,
    ProjectBomItemCreate,
    ProjectBomItemOut,
    ProjectBomItemUpdate,
    ProjectCreate,
    ProjectBriefParseRequest,
    ProjectBriefParseResponse,
    ProjectListOut,
    ProjectOut,
    ProjectUpdate,
)
from app.services.calculator import calculate_project_summary, compute_line_total
from app.services.consistency_checker import run_consistency_audit
from app.services.copilot import (
    execute_copilot_instruction_with_crawl,
    generate_copilot_suggestions,
)
from app.services.decision_engine import (
    evaluate_process_rules,
    generate_recommended_bom,
    generate_recommended_bom_hybrid,
    sync_bom_with_active_modules,
)
from app.services.extractor_llm import (
    LAB_NUMERIC_KEYS,
    extract_lab_certificate,
    generate_technical_narrative,
    parse_project_brief,
    parse_projection_file,
)


router = APIRouter(prefix="/api/projects", tags=["Projects"])

_ALLOWED_UPLOAD_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".xlsm"}


def _validate_upload_bytes(filename: str, data: bytes) -> str:
    settings = load_settings()
    max_bytes = int(settings.max_upload_size_mb or 15) * 1024 * 1024
    if len(data) == 0 or len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Ukuran file '{filename}' tidak valid (harus > 0 dan <= {settings.max_upload_size_mb} MB).",
        )
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Ekstensi file '{ext}' tidak diizinkan. Gunakan: PDF, PNG, JPG, atau XLSX.",
        )
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Magic bytes file bukan PDF yang valid.")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="Magic bytes file bukan PNG yang valid.")
    if ext in (".jpg", ".jpeg") and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="Magic bytes file bukan JPEG yang valid.")
    if ext in (".xlsx", ".xlsm") and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail="Magic bytes file bukan XLSX yang valid.")
    return ext


def _serialize_project(p: Project) -> ProjectOut:
    summary = calculate_project_summary(p)
    bom_out = []
    for b in p.bom_items:
        item_dict = ProjectBomItemOut.model_validate(b).model_dump()
        item_dict["line_total"] = compute_line_total(b)
        bom_out.append(ProjectBomItemOut(**item_dict))
    consistency = run_consistency_audit(p)
    return ProjectOut(
        id=p.id,
        proposal_no=p.proposal_no,
        client_name=p.client_name,
        attn_name=p.attn_name,
        project_date=p.project_date,
        system_type=p.system_type,
        capacity_m3_day=p.capacity_m3_day,
        raw_tds_ppm=p.raw_tds_ppm,
        lab_params_json=p.lab_params_json,
        projection_params_json=p.projection_params_json,
        field_notes_json=p.field_notes_json,
        active_modules_json=p.active_modules_json,
        pricing_mode=p.pricing_mode,
        markup_material=p.markup_material,
        markup_labor=p.markup_labor,
        include_ppn=p.include_ppn,
        summary_json=summary,
        narrative_json=p.narrative_json,
        status=p.status,
        valid_until=p.valid_until,
        approved_by=p.approved_by,
        approved_at=p.approved_at,
        risk_tier=summary.get("risk_tier", p.risk_tier or "MEDIUM"),
        data_verified_by_engineer=bool(getattr(p, "data_verified_by_engineer", False)),
        is_reference=p.is_reference,
        created_at=p.created_at,
        updated_at=p.updated_at,
        bom_items=bom_out,
        consistency_report=consistency,
    )


def _invalidate_approval_if_needed(project: Project) -> None:
    if project.status == "APPROVED":
        project.status = "DRAFT"
        project.approved_by = None
        project.approved_at = None


def _sync_summary(db: Session, project: Project) -> None:
    db.flush()
    db.refresh(project)
    project.summary_json = calculate_project_summary(project)
    project.risk_tier = project.summary_json.get("risk_tier", "MEDIUM")
    db.commit()
    db.refresh(project)


@router.get("", response_model=list[ProjectListOut])
def list_projects(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Project]:
    return db.query(Project).order_by(Project.updated_at.desc(), Project.id.desc()).all()


async def _process_projection_upload(upload: UploadFile) -> dict[str, Any]:
    raw_name = Path(upload.filename or "projection.pdf").name
    raw_bytes = await upload.read()
    ext = _validate_upload_bytes(raw_name, raw_bytes)
    safe_name = f"proj_{uuid.uuid4().hex[:12]}{ext}"
    dst = UPLOADS_DIR / safe_name
    dst.write_bytes(raw_bytes)
    parsed = await asyncio.to_thread(parse_projection_file, dst)
    parsed["projection_file_path"] = f"/uploads/{safe_name}"
    parsed["uploaded_filename"] = raw_name
    matched = int(parsed.get("matched_fields_count") or 0)
    return {
        "uploaded_filename": raw_name,
        "file_size": len(raw_bytes),
        "projection_file_path": f"/uploads/{safe_name}",
        "matched_fields_count": matched,
        "status": "uploaded" if matched > 0 else "error",
        "error": (
            None
            if matched > 0
            else "Tidak ditemukan parameter DuPont WAVE (.pdf / .xlsx) di file ini."
        ),
        "params": parsed,
    }


async def _process_lab_upload(upload: UploadFile) -> dict[str, Any]:
    raw_name = Path(upload.filename or "lab_result.pdf").name
    raw_bytes = await upload.read()
    ext = _validate_upload_bytes(raw_name, raw_bytes)
    safe_name = f"lab_{uuid.uuid4().hex[:12]}{ext}"
    dst = UPLOADS_DIR / safe_name
    dst.write_bytes(raw_bytes)
    parsed_lab = await extract_lab_certificate(dst)
    parsed_lab["lab_image_path"] = f"/uploads/{safe_name}"
    parsed_lab["uploaded_filename"] = raw_name
    matched = int(parsed_lab.get("matched_fields_count") or 0)
    return {
        "uploaded_filename": raw_name,
        "file_size": len(raw_bytes),
        "lab_image_path": f"/uploads/{safe_name}",
        "matched_fields_count": matched,
        "status": "uploaded" if matched > 0 else "error",
        "error": (
            None
            if matched > 0
            else "Tidak ada parameter kualitas air yang terbaca; isi manual di bawah."
        ),
        "params": parsed_lab,
    }


def _merge_lab_params(valid_lab_items: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not valid_lab_items:
        return None
    merged: dict[str, Any] = {}
    merged_quotes: dict[str, Any] = {}
    extra_by_key: dict[str, dict[str, Any]] = {}
    paths: list[str] = []
    filenames: list[str] = []
    for item in valid_lab_items:
        p = item.get("params") or {}
        if item.get("lab_image_path"):
            paths.append(str(item["lab_image_path"]))
        if item.get("uploaded_filename"):
            filenames.append(str(item["uploaded_filename"]))
        for k in LAB_NUMERIC_KEYS:
            if p.get(k) is not None:
                merged[k] = p[k]
        for meta_k in ("source_water_type", "sample_source_name", "lab_name", "extractor_mode"):
            if p.get(meta_k):
                merged[meta_k] = p[meta_k]
        if isinstance(p.get("extra_parameters"), list):
            for ep in p["extra_parameters"]:
                if not isinstance(ep, dict):
                    continue
                label = str(ep.get("label") or ep.get("name") or ep.get("key") or "").strip()
                val = ep.get("value")
                if not label or val is None or str(val).strip() == "":
                    continue
                key = str(ep.get("key") or label).strip().lower()
                extra_by_key[key] = {
                    "key": key,
                    "label": label,
                    "value": val,
                    "unit": str(ep.get("unit") or "-").strip() or "-",
                    "limit": ep.get("limit"),
                    "status": ep.get("status"),
                }
        if isinstance(p.get("source_quotes"), dict):
            merged_quotes.update(p["source_quotes"])
    merged_extra = list(extra_by_key.values())
    if merged_extra:
        merged["extra_parameters"] = merged_extra
    merged["source_quotes"] = merged_quotes
    merged["lab_image_path"] = paths[0] if paths else None
    merged["lab_image_paths"] = paths
    merged["uploaded_filenames"] = filenames
    merged["uploaded_filename"] = (
        filenames[0] if len(filenames) == 1 else ", ".join(filenames)
    )
    merged["matched_fields_count"] = (
        sum(1 for k in LAB_NUMERIC_KEYS if merged.get(k) is not None)
        + len(merged_extra)
    )
    return merged


async def _run_upload_safely(
    processor: Any,
    upload: UploadFile,
    *,
    path_key: str,
    err_prefix: str,
    single: bool,
) -> dict[str, Any]:
    fname = Path(upload.filename or "upload.pdf").name
    try:
        return await processor(upload)
    except HTTPException as exc:
        if single:
            raise
        return {
            "uploaded_filename": fname,
            "file_size": 0,
            path_key: None,
            "matched_fields_count": 0,
            "status": "error",
            "error": str(exc.detail),
            "params": None,
        }
    except Exception as exc:
        if single:
            raise HTTPException(status_code=400, detail=f"{err_prefix} ({fname}): {exc}") from exc
        return {
            "uploaded_filename": fname,
            "file_size": 0,
            path_key: None,
            "matched_fields_count": 0,
            "status": "error",
            "error": f"{err_prefix}: {exc}",
            "params": None,
        }


@router.post("/extract-documents")
async def extract_documents(
    projection_file: list[UploadFile] | None = File(None),
    projection_files: list[UploadFile] | None = File(None),
    lab_file: list[UploadFile] | None = File(None),
    lab_files: list[UploadFile] | None = File(None),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Extract one or multiple WAVE Projection (PDF/XLSX) and Lab Water Certificates (PDF/IMG) concurrently."""
    raw_proj = [f for f in (*(projection_file or ()), *(projection_files or ())) if f and f.filename]
    raw_lab = [f for f in (*(lab_file or ()), *(lab_files or ())) if f and f.filename]

    result: dict[str, Any] = {
        "projection_params": None,
        "lab_params": None,
        "projection_files": [],
        "lab_files": [],
    }

    proj_coros = [
        _run_upload_safely(
            _process_projection_upload,
            f,
            path_key="projection_file_path",
            err_prefix="Gagal membaca dokumen WAVE",
            single=len(raw_proj) == 1,
        )
        for f in raw_proj
    ]
    lab_coros = [
        _run_upload_safely(
            _process_lab_upload,
            f,
            path_key="lab_image_path",
            err_prefix="Gagal membaca dokumen Uji Lab",
            single=len(raw_lab) == 1,
        )
        for f in raw_lab
    ]
    proj_results, lab_results = await asyncio.gather(
        asyncio.gather(*proj_coros),
        asyncio.gather(*lab_coros),
    )

    result["projection_files"] = list(proj_results)
    result["lab_files"] = list(lab_results)

    valid_proj = [r for r in proj_results if r.get("status") == "uploaded" and r.get("params")]
    if valid_proj:
        primary_proj = dict(valid_proj[-1]["params"])
        primary_proj["projection_file_paths"] = [
            str(r["projection_file_path"]) for r in valid_proj if r.get("projection_file_path")
        ]
        primary_proj["uploaded_filenames"] = [
            str(r["uploaded_filename"]) for r in valid_proj if r.get("uploaded_filename")
        ]
        result["projection_params"] = primary_proj
    elif len(proj_results) == 1 and proj_results[0].get("params") is not None:
        result["projection_params"] = proj_results[0]["params"]

    valid_lab = [r for r in lab_results if r.get("status") == "uploaded" and r.get("params")]
    if valid_lab:
        result["lab_params"] = _merge_lab_params(valid_lab)
    elif len(lab_results) == 1 and lab_results[0].get("params") is not None:
        result["lab_params"] = lab_results[0]["params"]

    return result


@router.get("/sample-wave/{sample_key}")
def extract_sample_wave(sample_key: str, _user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Quick 1-click extraction from staged TiWA WAVE PDF samples."""
    if sample_key == "parewa":
        p = RAW_DATA_DIR / "SUMMARY Export Projection Parewa Catering BWRO 6 CMD 2000 ppm.pdf"
    else:
        p = RAW_DATA_DIR / "SUMMARY export Projection Finns Beach Club VIP Area BWRO 96 CMD 2000 ppm.pdf"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Sample WAVE PDF not found")
    parsed = parse_projection_file(p)
    parsed["uploaded_filename"] = p.name
    return parsed


@router.get("/sample-lab")
async def extract_sample_lab(_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Quick 1-click extraction from staged TiWA lab certificate image."""
    sample_path = ASSETS_MEDIA_DIR / "sample_lab_finns.png"
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample lab certificate not found")
    parsed = await extract_lab_certificate(sample_path)
    parsed["lab_image_path"] = "/media/sample_lab_finns.png"
    parsed["uploaded_filename"] = sample_path.name
    return parsed


@router.post("/evaluate-rules")
def preview_decision_rules(payload: dict[str, Any], _user: User = Depends(get_current_user)) -> dict[str, Any]:
    return evaluate_process_rules(
        payload.get("lab_params", {}),
        payload.get("projection_params", {}),
        payload.get("field_notes", {}),
    )


@router.post("/parse-brief", response_model=ProjectBriefParseResponse)
async def parse_project_brief_endpoint(
    payload: ProjectBriefParseRequest,
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await parse_project_brief(payload.notes)


@router.post("", response_model=ProjectOut)
async def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    proj_with_type = dict(payload.projection_params_json or {})
    proj_with_type["system_type"] = payload.system_type
    rule_eval = evaluate_process_rules(
        payload.lab_params_json, proj_with_type, payload.field_notes_json
    )
    modules = payload.active_modules_json or rule_eval["active_modules"]
    narr = await generate_technical_narrative(
        {
            "raw_tds_ppm": payload.raw_tds_ppm,
            "capacity_m3_day": payload.capacity_m3_day,
            "wetted_material": rule_eval["wetted_material"],
            "active_modules": modules,
            "is_coastal_corrosive": bool((payload.field_notes_json or {}).get("is_coastal_corrosive", False)),
            "field_notes": str((payload.field_notes_json or {}).get("notes") or "")[:2000],
        }
    )

    settings = load_settings()
    valid_until = datetime.now(timezone.utc) + timedelta(days=int(settings.quote_validity_days or 30))
    project = Project(
        proposal_no=payload.proposal_no,
        client_name=payload.client_name,
        attn_name=payload.attn_name,
        project_date=payload.project_date or datetime.now().strftime("%d %B %Y").upper(),
        system_type=payload.system_type,
        capacity_m3_day=payload.capacity_m3_day,
        raw_tds_ppm=payload.raw_tds_ppm,
        lab_params_json=payload.lab_params_json,
        projection_params_json=payload.projection_params_json,
        field_notes_json=payload.field_notes_json,
        active_modules_json=modules,
        pricing_mode=payload.pricing_mode,
        markup_material=payload.markup_material,
        markup_labor=payload.markup_labor,
        include_ppn=payload.include_ppn,
        narrative_json=narr,
        status="DRAFT",
        valid_until=valid_until,
        data_verified_by_engineer=bool(payload.data_verified_by_engineer),
        is_reference=False,
    )
    db.add(project)
    db.flush()

    if payload.auto_generate_bom:
        await generate_recommended_bom_hybrid(db, project)
    else:
        project.summary_json = calculate_project_summary(project, [])
        project.risk_tier = project.summary_json.get("risk_tier", "MEDIUM")

    log_audit(
        db,
        user=user,
        action="CREATE_PROJECT",
        project_id=project.id,
        detail={"proposal_no": project.proposal_no, "system_type": project.system_type, "capacity_m3_day": project.capacity_m3_day},
    )
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return _serialize_project(p)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("status") == "APPROVED" and user.role not in ("DIRECTOR", "ADMIN", "DEVELOPER"):
        raise HTTPException(status_code=403, detail="Approval proyek hanya melalui endpoint /approve oleh DIRECTOR/ADMIN/DEVELOPER.")
    old_modules = dict(p.active_modules_json or {})
    if any(k not in ("status", "attn_name") for k in updates):
        _invalidate_approval_if_needed(p)
    if ("lab_params_json" in updates or "projection_params_json" in updates) and "data_verified_by_engineer" not in updates:
        p.data_verified_by_engineer = False
    for k, v in updates.items():
        setattr(p, k, v)
    if "active_modules_json" in updates and isinstance(updates["active_modules_json"], dict):
        sync_bom_with_active_modules(db, p, old_modules, updates["active_modules_json"])
    log_audit(db, user=user, action="UPDATE_PROJECT", project_id=p.id, detail={"fields": list(updates.keys())})
    _sync_summary(db, p)
    return _serialize_project(p)


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if user.role == "ENGINEER":
        creator_log = (
            db.query(AuditLog)
            .filter(AuditLog.project_id == p.id, AuditLog.action == "CREATE_PROJECT")
            .order_by(AuditLog.id.asc())
            .first()
        )
        if creator_log and creator_log.actor_username != user.username:
            raise HTTPException(status_code=403, detail="ENGINEER hanya dapat menghapus proyek yang dibuat sendiri.")
    log_audit(db, user=user, action="DELETE_PROJECT", project_id=None, detail={"deleted_id": p.id, "proposal_no": p.proposal_no})
    db.delete(p)
    db.commit()
    return {"status": "deleted"}


@router.post("/{project_id}/regenerate-bom", response_model=ProjectOut)
async def regenerate_bom(
    project_id: int,
    reevaluate_modules: bool = False,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    _invalidate_approval_if_needed(p)
    db.query(ProjectBomItem).filter(ProjectBomItem.project_id == p.id).delete()
    db.flush()
    await generate_recommended_bom_hybrid(db, p, force_reevaluate_modules=reevaluate_modules)
    log_audit(db, user=user, action="REGENERATE_BOM", project_id=p.id, detail={"reevaluate_modules": reevaluate_modules})
    db.commit()
    db.refresh(p)
    return _serialize_project(p)


@router.post("/{project_id}/bom", response_model=ProjectOut)
def add_bom_item(
    project_id: int,
    payload: ProjectBomItemCreate,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    max_order = max((b.sort_order for b in p.bom_items), default=0)
    data = payload.model_dump()
    if not data.get("category_name"):
        data["category_name"] = CATEGORY_NAME_MAP.get(payload.category_code, payload.category_code)
    if data["is_active"] and data["qty"] > 0 and data["unit_cost"] <= 0:
        data["price_status"] = "NEEDS_MANUAL_QUOTE"
    _invalidate_approval_if_needed(p)
    b = ProjectBomItem(project_id=p.id, sort_order=max_order + 1, **data)
    db.add(b)
    log_audit(db, user=user, action="ADD_BOM_ITEM", project_id=p.id, detail={"item_name": b.item_name, "unit_cost": b.unit_cost})
    _sync_summary(db, p)
    return _serialize_project(p)


@router.patch("/{project_id}/bom/{bom_id}", response_model=ProjectOut)
def update_bom_item(
    project_id: int,
    bom_id: int,
    payload: ProjectBomItemUpdate,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    b = db.query(ProjectBomItem).filter(ProjectBomItem.id == bom_id, ProjectBomItem.project_id == project_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="BoM item not found")
    _invalidate_approval_if_needed(p)
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(b, k, v)
    if "unit_cost" in updates and float(b.unit_cost) > 0 and b.price_status == "NEEDS_MANUAL_QUOTE":
        b.price_status = "CATALOG"
    elif "unit_cost" in updates and float(b.unit_cost) <= 0 and b.is_active and b.qty > 0:
        b.price_status = "NEEDS_MANUAL_QUOTE"
    log_audit(db, user=user, action="UPDATE_BOM_ITEM", project_id=p.id, detail={"bom_id": bom_id, "fields": list(updates.keys())})
    _sync_summary(db, p)
    return _serialize_project(p)


@router.delete("/{project_id}/bom/{bom_id}", response_model=ProjectOut)
def delete_bom_item(
    project_id: int,
    bom_id: int,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    b = db.query(ProjectBomItem).filter(ProjectBomItem.id == bom_id, ProjectBomItem.project_id == project_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="BoM item not found")
    _invalidate_approval_if_needed(p)
    log_audit(db, user=user, action="DELETE_BOM_ITEM", project_id=p.id, detail={"bom_id": bom_id, "item_name": b.item_name})
    db.delete(b)
    _sync_summary(db, p)
    return _serialize_project(p)


@router.get("/{project_id}/copilot/suggestions", response_model=CoPilotSuggestionsResponse)
async def get_copilot_suggestions(
    project_id: int,
    refresh_ai: bool = False,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> CoPilotSuggestionsResponse:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    items, src = await generate_copilot_suggestions(db, p, refresh_ai=refresh_ai)
    return CoPilotSuggestionsResponse(suggestions=items, source=src)


@router.post("/{project_id}/copilot", response_model=CoPilotResponse)
async def run_copilot(
    project_id: int,
    payload: CoPilotRequest,
    user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> CoPilotResponse:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    cp_res = await execute_copilot_instruction_with_crawl(
        db,
        p,
        payload.instruction,
        dry_run=payload.dry_run,
        crawl_plan_id=payload.crawl_plan_id,
        allow_webscrape=payload.allow_webscrape,
    )
    if not payload.dry_run and cp_res.actions:
        _invalidate_approval_if_needed(p)
        log_audit(
            db,
            user=user,
            action="COPILOT_MUTATE",
            project_id=p.id,
            detail={"instruction": payload.instruction[:180], "actions": cp_res.actions},
        )
        db.commit()
    return CoPilotResponse(
        reply=cp_res.reply,
        actions_applied=cp_res.actions,
        diff_items=cp_res.diff_items,
        requires_confirmation=bool(payload.dry_run and cp_res.diff_items),
        crawl_plan_id=cp_res.crawl_plan_id,
        crawl_steps=cp_res.crawl_steps,
        web_candidates=cp_res.web_candidates,
        subtotal_before=cp_res.subtotal_before,
        subtotal_after=cp_res.subtotal_after,
        reasoning=cp_res.reasoning,
        project=_serialize_project(p),
    )


@router.post("/{project_id}/approve", response_model=ProjectOut)
def approve_project(
    project_id: int,
    director: User = Depends(require_roles("DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ProjectOut:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    summary = calculate_project_summary(p)
    if summary["unpriced_active_items_count"] > 0:
        raise HTTPException(
            status_code=422,
            detail=f"Tidak dapat approve proyek: masih ada {summary['unpriced_active_items_count']} item aktif bernilai Rp 0.",
        )
    if float(summary.get("subtotal_excl_ppn", 0) or 0) <= 0 or float(summary.get("grand_total_incl_ppn", 0) or 0) <= 0:
        raise HTTPException(
            status_code=422,
            detail="Tidak dapat approve proyek dengan nilai total <= Rp 0 (periksa markup dan harga item).",
        )
    if summary.get("is_expired"):
        raise HTTPException(
            status_code=422,
            detail="Tidak dapat approve penawaran yang sudah melewati tanggal berlaku (expired).",
        )
    audit_report = run_consistency_audit(p)
    if audit_report["critical_count"] > 0:
        first_msg = next((c["message"] for c in audit_report["checks"] if c["severity"] == "CRITICAL"), "Masalah konsistensi kritis")
        raise HTTPException(
            status_code=422,
            detail=f"Approve ditolak oleh Consistency Checker: {first_msg}",
        )
    p.status = "APPROVED"
    p.approved_by = director.username
    p.approved_at = datetime.now(timezone.utc)
    p.risk_tier = summary.get("risk_tier", "MEDIUM")
    p.summary_json = summary
    log_audit(
        db,
        user=director,
        action="APPROVE_PROJECT",
        project_id=p.id,
        detail={"risk_tier": p.risk_tier, "subtotal_excl_ppn": summary["subtotal_excl_ppn"]},
    )
    db.commit()
    db.refresh(p)
    return _serialize_project(p)


@router.get("/{project_id}/consistency")
def get_project_consistency(
    project_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return run_consistency_audit(p)


@router.get("/{project_id}/audit-logs", response_model=list[AuditLogOut])
def get_project_audit_logs(
    project_id: int,
    _user: User = Depends(require_roles("ENGINEER", "DIRECTOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    return (
        db.query(AuditLog)
        .filter(AuditLog.project_id == project_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(100)
        .all()
    )
