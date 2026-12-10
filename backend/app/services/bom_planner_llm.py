"""Hybrid Decision Model + LLM Reasoning BoM Planner with QA Self-Correction."""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import load_settings
from app.constants import (
    CATEGORY_NAME_MAP,
    DEFAULT_ACTIVE_MODULES,
    resolve_fallback_feed_flow,
    resolve_operating_hours,
)
from app.models import MasterItem, Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.consistency_checker import run_consistency_audit
from app.services.extractor_llm import call_gemini_decision_sync, call_llm_json

logger = logging.getLogger(__name__)


class PlannedBomLine(BaseModel):
    section_type: Literal["RO_MAIN", "DISTRIBUTION"] = "RO_MAIN"
    category_code: str = Field(..., description="Kode kategori 01_SKID s.d. 16_CAT_OZONE_LAIN_LABOR")
    sku_code: str | None = Field(None, description="SKU persis dari katalog, atau null bila item custom")
    custom_item_name: str | None = Field(None, description="Nama barang jika sku_code null")
    qty: float = Field(..., gt=0)
    unit: str = "pcs"
    reason: str = Field("", description="Alasan teknis singkat")


class BomPlanOutput(BaseModel):
    final_modules: dict[str, bool] = Field(default_factory=dict)
    engineering_summary: str = ""
    items: list[PlannedBomLine] = Field(default_factory=list)


_PLANNER_SYSTEM_PROMPT = """Anda adalah Senior Water Treatment Process Engineer PT TiWA (BWRO/SWRO).
Tugas Anda: merancang daftar komponen BoM (Bill of Materials) yang akurat, ekonomis, dan layak dirakit secara fisik berdasarkan:
1) Data Lab & WAVE Projection,
2) Batas Fisika Wajib (feed_flow_m3h, wetted_material, ukuran DN pipa PVC & PPR HPP),
3) Rekomendasi awal dari Decision Model (gemini-decision-1),
4) Daftar SKU Katalog Nyata yang tersedia di database.

ATURAN TEKNIS WAJIB:
1. HANYA pilih sku_code yang tertulis persis di daftar katalog. Jika barang belum ada di katalog, isi sku_code: null dan tuliskan custom_item_name secara spesifik.
2. JANGAN PERNAH menuliskan harga atau estimasi Rupiah dalam JSON. Harga akan ditarik otomatis dari database oleh sistem.
3. UKURAN PIPA & FITTING HARUS SERAGAM: Jika pipa utama PVC memakai DN35 (1 1/4"), seluruh elbow, tee, watermur, ball valve PVC wajib 1 1/4". Jika pipa PPR HPP memakai 1" (DN32), seluruh fitting PPR HPP wajib 1" (JANGAN pilih 1 1/2").
4. SIZING PROPORSIONAL: Sesuaikan kapasitas UV Sterilizer, FRP, cartridge filter (20" Big Blue vs 40"), pompa Feed & HPP, dan VFD dengan feed_flow_m3h dan permeate_m3h. Jangan memasang UV 34 GPM untuk unit kecil <= 1.5 m3/jam.
5. HINDARI REDUNDANSI: Jika chlorine_dosing_pre aktif, pilih SALAH SATU antara carbon_filter atau sbs_dechlorination (kecuali sistem >= 50 CMD), jangan aktifkan keduanya sekaligus.
6. SKID & CAT: Jika skid menggunakan Stainless Steel (Hollow SS / SS304), JANGAN masukkan Cat Jotun / Thinner.
7. WAJIB INSTRUMEN KESELAMATAN di 15_INSTRUMENT_VALVE: Needle Valve / Concentrate Control Valve, Pressure Relief Valve (PRV), Pressure Switch KP5 (0-25 bar) & KP1 (0-10 bar), 2x Motorized Ball Valve (minimal G1 / 1", JANGAN G1/2"), TDS Monitor, Flow Meter Permeate & Reject, Pressure Gauge 0-25 bar (min 1), Pressure Gauge 0-10 bar (min 4).
8. WAJIB TENAGA KERJA di 16_CAT_OZONE_LAIN_LABOR: pekerjaan workshop (min 10 hari) dan instalasi lapangan (min 10 hari), serta asuransi & transportasi.
9. HORMATI KUNCI MODUL USER: Jika `locked_modules_by_user` diberikan, DILARANG menyalakan modul yang bernilai false atau memasukkan item kategori modul tersebut (misal jika uv_sterilizer: false, dilarang memasukkan item 14_UV_STERILIZER).

Kembalikan HANYA JSON valid dengan key: final_modules, engineering_summary, items[]."""


def _extract_kw_from_item(master: MasterItem) -> float:
    specs = master.specs_json or {}
    if isinstance(specs.get("power_kw"), (int, float)):
        return float(specs["power_kw"])
    m = re.search(r"(\d+(?:\.\d+)?)\s*kW", master.standard_name or "", re.I)
    return float(m.group(1)) if m else 0.0


def build_catalog_digest(db: Session, max_per_category: int = 25) -> tuple[str, dict[str, MasterItem]]:
    """Build compact category-grouped catalog text for LLM and lookup dict by sku_code."""
    all_items = (
        db.query(MasterItem)
        .order_by(MasterItem.category_code.asc(), MasterItem.standard_name.asc())
        .all()
    )
    sku_map: dict[str, MasterItem] = {}
    by_cat: dict[str, list[MasterItem]] = {}
    for item in all_items:
        sku_map[item.sku_code] = item
        by_cat.setdefault(item.category_code, []).append(item)

    lines: list[str] = []
    for cat_code in sorted(by_cat.keys()):
        lines.append(f"[{cat_code}]")
        for m in by_cat[cat_code][:max_per_category]:
            kw = _extract_kw_from_item(m)
            kw_tok = f" | kw={kw:g}" if kw > 0 else ""
            lines.append(f"- {m.sku_code}: {m.standard_name} | unit={m.unit}{kw_tok}")
    return "\n".join(lines), sku_map


def _run_decision_model_screening(
    lab: dict[str, Any],
    proj: dict[str, Any],
    field: dict[str, Any],
    rule_eval: dict[str, Any],
) -> dict[str, Any]:
    """Combine deterministic rule prior with gemini-decision-1 module screening."""
    bdl_set = set(lab.get("below_detection_params") or [])
    eff_fe = 0.0 if "iron_ppm" in bdl_set else lab.get("iron_ppm")
    eff_mn = 0.0 if "manganese_ppm" in bdl_set else lab.get("manganese_ppm")

    decision_input = (
        f"Raw TDS={lab.get('tds_ppm') or proj.get('feed_tds_ppm') or 2000} ppm, "
        f"Turbidity={lab.get('turbidity_ntu')} NTU, SDI={lab.get('sdi')}, "
        f"Fe={eff_fe} ppm, Mn={eff_mn} ppm, Hardness={lab.get('hardness_ppm')} ppm, "
        f"H2S={lab.get('h2s_ppm')} ppm, Coliform={lab.get('coliform_cfu')} CFU/100ml, "
        f"FreeChlorine={lab.get('chlorine_ppm')} ppm, Source={lab.get('source_water_type')}, "
        f"Coastal={bool(field.get('is_coastal_corrosive', False))}, "
        f"Notes={str(field.get('notes') or '')[:300]}"
    )
    questions = {
        "sand_filter": {"type": "noul", "instructions": "Activate Silica Sand Filter?"},
        "manganese_filter": {"type": "noul", "instructions": "Activate Manganese Greensand Filter (Fe > 0.1 or Mn > 0.05)?"},
        "carbon_filter": {"type": "noul", "instructions": "Activate Activated Carbon Filter for chlorine/organic removal?"},
        "softener_filter": {"type": "noul", "instructions": "Activate Cation Resin Softener (Hardness >= 150 ppm)?"},
        "h2s_aeration": {"type": "noul", "instructions": "Activate H2S Aeration/Degasser (H2S > 0.05 ppm)?"},
        "coagulant_dosing": {"type": "noul", "instructions": "Activate PAC Coagulant Dosing (Turbidity > 10 or SURFACE)?"},
        "chlorine_dosing_pre": {"type": "noul", "instructions": "Activate Pre-Chlorine Dosing (Coliform > 0)?"},
        "sbs_dechlorination": {"type": "noul", "instructions": "Activate SBS Dechlorination (only if chlorine present and no carbon filter)?"},
        "antiscalant_dosing": {"type": "noul", "instructions": "Activate Antiscalant Dosing for RO membrane protection?"},
        "uf_system": {"type": "noul", "instructions": "Activate Ultrafiltration (SDI > 4.0)?"},
        "uv_sterilizer": {"type": "noul", "instructions": "Activate UV Sterilizer for microbial control?"},
        "cip_system": {"type": "noul", "instructions": "Activate CIP Cleaning-In-Place system?"},
    }
    scores = call_gemini_decision_sync(decision_input, questions)
    return {
        "rule_prior_modules": rule_eval.get("active_modules", {}),
        "decision_model_scores": scores,
        "wetted_material": rule_eval.get("wetted_material", "SS304"),
        "rule_reasons": rule_eval.get("reasons", []),
    }


def _hydrate_bom_items(
    project: Project,
    plan: BomPlanOutput,
    sku_map: dict[str, MasterItem],
    physics_ctx: dict[str, Any],
) -> list[ProjectBomItem]:
    """Hydrate LLM-selected SKUs with authoritative DB prices and build ProjectBomItem rows."""
    rows: list[ProjectBomItem] = []
    for idx, line in enumerate(plan.items, start=1):
        cat_code = line.category_code if line.category_code in CATEGORY_NAME_MAP else "16_CAT_OZONE_LAIN_LABOR"
        cat_name = CATEGORY_NAME_MAP.get(cat_code, cat_code)
        master = sku_map.get(line.sku_code) if line.sku_code else None

        if master is not None:
            item_name = master.standard_name
            unit_cost = float(master.unit_cost or 0.0)
            shipping_cost = float(master.default_shipping_cost or 0.0)
            unit = master.unit or line.unit
            power_kw = _extract_kw_from_item(master)
            source_url = master.source_url
            price_status = "CATALOG" if unit_cost > 0 else "NEEDS_MANUAL_QUOTE"
            item_id = master.id
        else:
            item_name = (line.custom_item_name or line.sku_code or "Custom Item (Verify Specs)").strip()
            unit_cost = 0.0
            shipping_cost = 0.0
            unit = line.unit or "pcs"
            power_kw = 0.0
            source_url = None
            price_status = "NEEDS_MANUAL_QUOTE"
            item_id = None

        rows.append(
            ProjectBomItem(
                project_id=project.id,
                item_id=item_id,
                section_type=line.section_type,
                category_code=cat_code,
                category_name=cat_name,
                subgroup=cat_code.lower(),
                sort_order=idx * 10,
                item_name=item_name,
                specs_note=(line.reason or f"Hybrid Planner ({physics_ctx['wetted_material']})")[:500],
                qty=float(line.qty),
                unit=unit,
                unit_cost=unit_cost,
                shipping_cost=shipping_cost,
                power_kw=power_kw,
                formula_note="Hybrid Decision + LLM Planner",
                price_status=price_status,
                source_url=source_url,
                is_active=True,
            )
        )
    return rows


async def run_hybrid_bom_planner(
    db: Session,
    project: Project,
    *,
    rule_eval: dict[str, Any],
    force_reevaluate_modules: bool = False,
) -> tuple[list[ProjectBomItem], dict[str, Any]] | None:
    """Execute 4-stage Hybrid Decision Model + LLM Planner with 1x QA self-correction.
    Returns (rows, metadata) on success, or None if LLM unavailable/failed (caller falls back to deterministic).
    """
    settings = load_settings()
    if getattr(settings, "bom_planner_mode", "hybrid") != "hybrid":
        return None

    lab = project.lab_params_json or {}
    proj = dict(project.projection_params_json or {})
    field = project.field_notes_json or {}
    op_hours = resolve_operating_hours(proj, field)
    feed_flow = resolve_fallback_feed_flow(project.capacity_m3_day, proj, field)
    permeate_m3h = round(float(project.capacity_m3_day or 0.0) / op_hours, 2)

    if feed_flow <= 2.4:
        pvc_dn, hpp_dn = "DN35 (1 1/4\")", "DN32 (1\")"
    elif feed_flow <= 5.5:
        pvc_dn, hpp_dn = "DN40 (1 1/2\")", "DN40 (1 1/4\")"
    else:
        pvc_dn, hpp_dn = "DN50 (2\")", "DN50 (1 1/2\")"

    physics_ctx = {
        "system_type": (project.system_type or "BWRO").upper(),
        "capacity_m3_day": float(project.capacity_m3_day or 0.0),
        "operating_hours_per_day": op_hours,
        "permeate_m3h": permeate_m3h,
        "feed_flow_m3h": feed_flow,
        "feed_pressure_bar": float(proj.get("feed_pressure_bar") or (55.0 if project.system_type == "SWRO" else 12.0)),
        "raw_tds_ppm": float(project.raw_tds_ppm or 2000.0),
        "wetted_material": rule_eval["wetted_material"],
        "target_pvc_pipe": pvc_dn,
        "target_hpp_pipe": hpp_dn,
        "skid_material": str(field.get("skid_material") or "SS304"),
        "power_supply": str(field.get("power_supply") or "3ph_380v_1ph_220v"),
    }

    screening = _run_decision_model_screening(lab, proj, field, rule_eval)
    if not force_reevaluate_modules and project.active_modules_json:
        screening["locked_modules_by_user"] = project.active_modules_json

    catalog_digest, sku_map = build_catalog_digest(db)
    base_prompt = (
        f"PROYEK:\n{json.dumps(physics_ctx, ensure_ascii=False, indent=2)}\n\n"
        f"LAB PARAMS:\n{json.dumps(lab, ensure_ascii=False)}\n\n"
        f"PROJECTION PARAMS:\n{json.dumps(proj, ensure_ascii=False)}\n\n"
        f"DECISION MODEL & RULE SCREENING:\n{json.dumps(screening, ensure_ascii=False, indent=2)}\n\n"
        f"KATALOG RESMI (Pilih sku_code persis dari daftar ini):\n{catalog_digest}"
    )

    raw_plan = await call_llm_json(
        base_prompt,
        reasoning_effort="high",
        system_prompt=_PLANNER_SYSTEM_PROMPT,
    )
    if not isinstance(raw_plan, dict) or not raw_plan.get("items"):
        logger.info("Hybrid LLM planner returned empty; falling back to deterministic engine.")
        return None

    try:
        plan = BomPlanOutput.model_validate(raw_plan)
    except Exception as exc:
        logger.warning("Invalid BomPlanOutput schema (%s); falling back to deterministic.", exc)
        return None

    locked_mods = project.active_modules_json if (not force_reevaluate_modules and project.active_modules_json) else {}

    def _hydrate_respecting_locks(bom_plan: BomPlanOutput) -> list[ProjectBomItem]:
        rows = _hydrate_bom_items(project, bom_plan, sku_map, physics_ctx)
        if locked_mods.get("uv_sterilizer") is False:
            rows = [r for r in rows if r.category_code != "14_UV_STERILIZER"]
        return rows

    candidate_rows = _hydrate_respecting_locks(plan)
    audit = run_consistency_audit(project, candidate_rows)

    max_retries = int(getattr(settings, "bom_planner_max_retries", 1))
    attempt = 0
    while audit["critical_count"] > 0 and attempt < max_retries:
        attempt += 1
        critical_msgs = [c for c in audit["checks"] if c["severity"] == "CRITICAL"]
        fix_prompt = (
            f"Rancangan BoM Anda sebelumnya memiliki error CRITICAL dari Consistency Checker:\n"
            f"{json.dumps(critical_msgs, ensure_ascii=False, indent=2)}\n\n"
            f"Rancangan sebelumnya:\n{plan.model_dump_json(indent=2)}\n\n"
            f"Perbaiki HANYA item yang bermasalah dan kembalikan JSON BomPlanOutput lengkap yang valid."
        )
        fixed_raw = await call_llm_json(
            fix_prompt,
            reasoning_effort="high",
            system_prompt=_PLANNER_SYSTEM_PROMPT,
        )
        if not isinstance(fixed_raw, dict) or not fixed_raw.get("items"):
            break
        try:
            plan = BomPlanOutput.model_validate(fixed_raw)
            candidate_rows = _hydrate_respecting_locks(plan)
            audit = run_consistency_audit(project, candidate_rows)
        except Exception as exc:
            logger.warning("Self-correction schema invalid (%s)", exc)
            break

    if audit["critical_count"] > 0:
        logger.warning(
            "Hybrid LLM planner still has %d critical issues after self-correction; falling back to deterministic.",
            audit["critical_count"],
        )
        return None

    merged_modules = {**DEFAULT_ACTIVE_MODULES, **(project.active_modules_json or {}), **plan.final_modules}
    if not force_reevaluate_modules and project.active_modules_json:
        merged_modules = dict(project.active_modules_json)

    return candidate_rows, {
        "planner_mode": "HYBRID_DECISION_LLM",
        "self_correction_attempts": attempt,
        "engineering_summary": plan.engineering_summary,
        "decision_model_scores": screening.get("decision_model_scores"),
        "final_modules": merged_modules,
    }
