from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import load_settings
from app.constants import CATEGORY_BLOCKS, CATEGORY_ORDER_MAP, resolve_operating_hours
from app.models import Project, ProjectBomItem


def is_workshop_labor_item(item: ProjectBomItem) -> bool:
    name = (item.item_name or "").lower()
    sub = (item.subgroup or "").lower()
    if sub:
        return sub == "labor_workshop"
    return item.category_code == "16_CAT_OZONE_LAIN_LABOR" and "workshop" in name


def is_field_labor_item(item: ProjectBomItem) -> bool:
    name = (item.item_name or "").lower()
    sub = (item.subgroup or "").lower()
    if sub:
        return sub == "labor_field"
    return item.category_code == "16_CAT_OZONE_LAIN_LABOR" and (
        "di lapangan" in name or "tenaga kerja" in name
    )


def is_any_labor_item(item: ProjectBomItem) -> bool:
    return is_workshop_labor_item(item) or is_field_labor_item(item)


def compute_line_total(item: ProjectBomItem) -> float:
    if not item.is_active or item.qty <= 0:
        return 0.0
    return round(float(item.qty) * (float(item.unit_cost) + float(item.shipping_cost)), 2)


def calculate_project_summary(project: Project, items: list[ProjectBomItem] | None = None) -> dict[str, Any]:
    """Deterministic financial, category, power, and guardrail calculator. Never uses LLM."""
    bom_items = items if items is not None else list(project.bom_items)
    include_dist = bool((project.field_notes_json or {}).get("include_distribution_system", False))
    include_rab = bool((project.field_notes_json or {}).get("include_rab", False))

    category_subtotals_ro: dict[str, float] = {c["code"]: 0.0 for c in CATEGORY_BLOCKS}
    category_subtotals_dist: dict[str, float] = {c["code"]: 0.0 for c in CATEGORY_BLOCKS}
    subgroup_subtotals_ro: dict[str, float] = {}
    subgroup_subtotals_dist: dict[str, float] = {}

    ro_material_hpp = 0.0
    ro_labor_workshop = 0.0
    ro_labor_field = 0.0

    dist_material_hpp = 0.0
    dist_labor_workshop = 0.0
    dist_labor_field = 0.0

    dist_power_kw = 0.0
    unpriced_active_items: list[dict[str, Any]] = []
    stale_items_count = 0

    for item in bom_items:
        if not item.is_active:
            continue
        if item.section_type == "DISTRIBUTION" and not include_dist:
            continue

        line_total = compute_line_total(item)

        if item.qty > 0 and (item.unit_cost <= 0 or item.price_status == "NEEDS_MANUAL_QUOTE"):
            unpriced_active_items.append(
                {
                    "id": item.id,
                    "item_name": item.item_name,
                    "category_code": item.category_code,
                    "section_type": item.section_type,
                }
            )
        if item.qty > 0 and item.price_status == "STALE":
            stale_items_count += 1

        is_labor = is_any_labor_item(item)
        if item.section_type == "DISTRIBUTION":
            category_subtotals_dist[item.category_code] = round(
                category_subtotals_dist.get(item.category_code, 0.0) + line_total, 2
            )
            if item.subgroup:
                subgroup_subtotals_dist[item.subgroup] = round(
                    subgroup_subtotals_dist.get(item.subgroup, 0.0) + line_total, 2
                )
            if is_workshop_labor_item(item):
                dist_labor_workshop += line_total
            elif is_field_labor_item(item) or is_labor:
                dist_labor_field += line_total
            else:
                dist_material_hpp += line_total

            if item.qty > 0 and item.power_kw > 0:
                dist_power_kw += float(item.power_kw) * (
                    1.0 if item.category_code == "10_POMPA_MOTOR" and "jockey" in item.item_name.lower() else float(item.qty)
                )
        else:
            category_subtotals_ro[item.category_code] = round(
                category_subtotals_ro.get(item.category_code, 0.0) + line_total, 2
            )
            if item.subgroup:
                subgroup_subtotals_ro[item.subgroup] = round(
                    subgroup_subtotals_ro.get(item.subgroup, 0.0) + line_total, 2
                )
            if is_workshop_labor_item(item):
                ro_labor_workshop += line_total
            elif is_field_labor_item(item) or is_labor:
                ro_labor_field += line_total
            else:
                ro_material_hpp += line_total

    ro_material_hpp = round(ro_material_hpp, 2)
    ro_labor_workshop = round(ro_labor_workshop, 2)
    ro_labor_field = round(ro_labor_field, 2)
    ro_labor_total = round(ro_labor_workshop + ro_labor_field, 2)
    ro_total_hpp = round(ro_material_hpp + ro_labor_total, 2)

    dist_material_hpp = round(dist_material_hpp, 2)
    dist_labor_workshop = round(dist_labor_workshop, 2)
    dist_labor_field = round(dist_labor_field, 2)
    dist_labor_total = round(dist_labor_workshop + dist_labor_field, 2)
    dist_total_hpp = round(dist_material_hpp + dist_labor_total, 2)

    m_mat = float(project.markup_material) if project.markup_material is not None else 1.8
    m_lab = float(project.markup_labor) if project.markup_labor is not None else 2.0

    if project.pricing_mode == "SDD_STANDARD":
        ro_unit_selling_price = round((ro_material_hpp * m_mat) + (ro_labor_total * m_lab), 2)
        ro_installation_selling_price = 0.0
        dist_selling_price = round((dist_material_hpp * m_mat) + (dist_labor_total * m_lab), 2) if include_dist else 0.0
        dist_installation_selling_price = 0.0
    else:
        # TIWA_ACTUAL mode matching Rekap Harga Material Excel formula:
        # Fixed formula (no double-count): workshop labor once on equipment, field labor on installation
        ro_unit_selling_price = round((ro_material_hpp * m_mat) + ro_labor_workshop, 2)
        ro_installation_selling_price = round(ro_labor_field, 2)
        if include_dist:
            dist_selling_price = round((dist_material_hpp * m_mat) + dist_labor_workshop, 2)
            dist_installation_selling_price = round(dist_labor_field, 2)
        else:
            dist_selling_price = 0.0
            dist_installation_selling_price = 0.0

    ro_total_selling = round(ro_unit_selling_price + ro_installation_selling_price, 2)
    dist_total_selling = round(dist_selling_price + dist_installation_selling_price, 2)
    subtotal_excl_ppn = round(ro_total_selling + dist_total_selling, 2)
    ppn_rate = float(getattr(load_settings(), "ppn_rate", 0.11) or 0.11)
    ppn_11_amount = round(subtotal_excl_ppn * ppn_rate, 2) if project.include_ppn else 0.0
    grand_total_incl_ppn = round(subtotal_excl_ppn + ppn_11_amount, 2)

    total_hpp_all = round(ro_total_hpp + (dist_total_hpp if include_dist else 0.0), 2)
    gross_margin_idr = round(subtotal_excl_ppn - total_hpp_all, 2)
    gross_margin_pct = round((gross_margin_idr / subtotal_excl_ppn) * 100.0, 2) if subtotal_excl_ppn > 0 else 0.0

    # Primary RO power = Feed + HPP (excluding intermittent CIP pump, plus active dosing)
    ro_main_pump_kw = sum(
        float(i.power_kw) * float(i.qty)
        for i in bom_items
        if i.is_active
        and i.section_type == "RO_MAIN"
        and i.category_code == "10_POMPA_MOTOR"
        and i.qty > 0
        and i.power_kw > 0
    )
    ro_dosing_kw = sum(
        float(i.power_kw) * float(i.qty)
        for i in bom_items
        if i.is_active
        and i.section_type == "RO_MAIN"
        and i.category_code in ("12_CHEMICAL_DOSING", "14_UV_STERILIZER", "16_CAT_OZONE_LAIN_LABOR")
        and i.qty > 0
        and i.power_kw > 0
    )

    ro_total_kw = round(ro_main_pump_kw + ro_dosing_kw, 2)
    op_hours = resolve_operating_hours(project.projection_params_json, project.field_notes_json)
    permeate_m3h = max(float(project.capacity_m3_day or 0.0) / op_hours, 0.1)
    sec_kwh_m3 = round(ro_total_kw / permeate_m3h, 2)

    settings = load_settings()
    now_utc = datetime.now(timezone.utc)
    valid_until_dt = getattr(project, "valid_until", None)
    if valid_until_dt is None:
        base_dt = getattr(project, "created_at", None) or now_utc
        if base_dt.tzinfo is None:
            base_dt = base_dt.replace(tzinfo=timezone.utc)
        valid_until_dt = base_dt + timedelta(days=int(settings.quote_validity_days or 30))
    elif valid_until_dt.tzinfo is None:
        valid_until_dt = valid_until_dt.replace(tzinfo=timezone.utc)
    is_expired = now_utc > valid_until_dt

    estimate_items_count = sum(
        1
        for i in bom_items
        if i.is_active
        and i.qty > 0
        and not (i.section_type == "DISTRIBUTION" and not include_dist)
        and (i.price_status or "") == "ESTIMATE"
    )

    risk_reasons: list[str] = []
    if len(unpriced_active_items) > 0:
        risk_reasons.append(f"{len(unpriced_active_items)} item aktif belum memiliki harga")
    if gross_margin_pct < float(settings.min_gross_margin_pct):
        risk_reasons.append(
            f"Gross margin {gross_margin_pct:.1f}% di bawah batas minimum {settings.min_gross_margin_pct:.1f}%"
        )
    if subtotal_excl_ppn >= float(settings.approval_threshold_idr):
        risk_reasons.append(f"Nilai kontrak >= threshold approval Direksi (Rp {settings.approval_threshold_idr:,.0f})")
    if (project.system_type or "").upper() == "SWRO" or float(project.raw_tds_ppm or 0.0) > 10000:
        risk_reasons.append("Aplikasi high-salinity / SWRO")
    if not bool(getattr(project, "data_verified_by_engineer", False)):
        risk_reasons.append("Data lab & staging belum ditandai terverifikasi engineer")
    if estimate_items_count > 0:
        risk_reasons.append(f"{estimate_items_count} item masih berstatus ESTIMATE")
    if is_expired:
        risk_reasons.append("Masa berlaku penawaran sudah kedaluwarsa")

    if (
        len(unpriced_active_items) > 0
        or gross_margin_pct < 15.0
        or subtotal_excl_ppn >= float(settings.approval_threshold_idr)
        or is_expired
    ):
        risk_tier = "HIGH"
    elif risk_reasons:
        risk_tier = "MEDIUM"
    else:
        risk_tier = "LOW"

    result: dict[str, Any] = {
        "pricing_mode": project.pricing_mode,
        "include_distribution_system": include_dist,
        "include_rab": include_rab,
        "category_subtotals_ro": category_subtotals_ro,
        "category_subtotals_dist": category_subtotals_dist,
        "subgroup_subtotals_ro": subgroup_subtotals_ro,
        "subgroup_subtotals_dist": subgroup_subtotals_dist,
        "ro_material_hpp": ro_material_hpp,
        "ro_labor_workshop": ro_labor_workshop,
        "ro_labor_field": ro_labor_field,
        "ro_labor_total": ro_labor_total,
        "ro_total_hpp": ro_total_hpp,
        "ro_unit_selling_price": ro_unit_selling_price,
        "ro_installation_selling_price": ro_installation_selling_price,
        "ro_total_selling": ro_total_selling,
        "dist_material_hpp": dist_material_hpp,
        "dist_labor_workshop": dist_labor_workshop,
        "dist_labor_field": dist_labor_field,
        "dist_labor_total": dist_labor_total,
        "dist_total_hpp": dist_total_hpp,
        "dist_selling_price": dist_selling_price,
        "dist_installation_selling_price": dist_installation_selling_price,
        "dist_total_selling": dist_total_selling,
        "total_hpp_all": total_hpp_all,
        "subtotal_excl_ppn": subtotal_excl_ppn,
        "ppn_11_amount": ppn_11_amount,
        "grand_total_incl_ppn": grand_total_incl_ppn,
        "gross_margin_idr": gross_margin_idr,
        "gross_margin_pct": gross_margin_pct,
        "ro_main_pump_kw": round(ro_main_pump_kw, 2),
        "ro_power_kw": ro_total_kw,
        "dist_power_kw": round(dist_power_kw, 2),
        "total_power_kw": round(ro_total_kw + dist_power_kw, 2),
        "sec_kwh_m3": sec_kwh_m3,
        "unpriced_active_items_count": len(unpriced_active_items),
        "unpriced_active_items": unpriced_active_items,
        "stale_items_count": stale_items_count,
        "estimate_items_count": estimate_items_count,
        "valid_until": valid_until_dt.isoformat(),
        "is_expired": is_expired,
        "risk_tier": risk_tier,
        "risk_reasons": risk_reasons,
        "pdf_export_locked": len(unpriced_active_items) > 0,
        "category_order": [c["code"] for c in sorted(CATEGORY_BLOCKS, key=lambda x: CATEGORY_ORDER_MAP[x["code"]])],
    }
    prev_summary = project.summary_json if isinstance(getattr(project, "summary_json", None), dict) else {}
    for meta_key in (
        "design_basis",
        "engineering_warnings",
        "missing_critical_params",
        "hydraulic_sizing",
        "wetted_material",
        "bom_planner_summary",
    ):
        if meta_key in prev_summary and prev_summary[meta_key] is not None:
            result[meta_key] = prev_summary[meta_key]
    return result
