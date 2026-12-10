from __future__ import annotations

import math
import re
from typing import Any

from app.config import load_settings
from app.models import Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.decision_engine import determine_wetted_material


def run_consistency_audit(
    project: Project,
    items: list[ProjectBomItem] | None = None,
) -> dict[str, Any]:
    """Deterministic cross-document consistency audit across Lab, Projection, BoM, PFD & Commercial rules."""
    bom_items = [i for i in (items if items is not None else list(project.bom_items)) if i.is_active and i.qty > 0]
    ro_items = [i for i in bom_items if i.section_type == "RO_MAIN"]
    lab = project.lab_params_json or {}
    proj = project.projection_params_json or {}
    field = project.field_notes_json or {}
    mods = project.active_modules_json or {}
    summary = calculate_project_summary(project, bom_items)
    settings = load_settings()

    checks: list[dict[str, str]] = []

    def add_check(code: str, category: str, severity: str, message: str, field_name: str = "") -> None:
        checks.append(
            {
                "code": code,
                "category": category,
                "severity": severity,
                "message": message,
                "field": field_name,
            }
        )

    # 1. TDS & Material alignment
    lab_tds = lab.get("tds_ppm")
    if lab_tds is not None and float(project.raw_tds_ppm or 0) > 0:
        diff_ratio = abs(float(lab_tds) - float(project.raw_tds_ppm)) / max(float(project.raw_tds_ppm), 1.0)
        if diff_ratio > 0.15:
            add_check(
                "TDS_MISMATCH",
                "Engineering",
                "CRITICAL",
                f"TDS Lab ({lab_tds} ppm) berbeda >15% dari Desain TDS Proyek ({project.raw_tds_ppm} ppm).",
                "raw_tds_ppm",
            )
        else:
            add_check("TDS_SYNC", "Engineering", "PASS", "TDS Lab dan Desain Proyek konsisten.", "raw_tds_ppm")

    required_mat = determine_wetted_material(
        project.raw_tds_ppm,
        bool(field.get("is_coastal_corrosive", False)),
        lab.get("chloride_ppm"),
        lab.get("temperature_c"),
        project.system_type,
    )
    pump_items = [i for i in ro_items if i.category_code == "10_POMPA_MOTOR"]
    if not pump_items:
        add_check("MISSING_PUMPS", "Engineering", "CRITICAL", "Tidak ada pompa aktif (Feed / HPP) pada BoM.", "10_POMPA_MOTOR")
    else:
        pump_text = " ".join((p.item_name + " " + p.specs_note) for p in pump_items)
        if required_mat != "SS304" and required_mat not in pump_text:
            add_check(
                "MATERIAL_DOWNGRADE",
                "Engineering",
                "CRITICAL",
                f"Spesifikasi kimia/salinitas mewajibkan material basah {required_mat}, namun pompa aktif BoM belum mencerminkan {required_mat}.",
                "10_POMPA_MOTOR",
            )
        else:
            add_check("MATERIAL_OK", "Engineering", "PASS", f"Material pompa sesuai standar korosi ({required_mat}).", "10_POMPA_MOTOR")

        # Verify HPP pressure vs head consistency
        feed_bar = float(proj.get("feed_pressure_bar") or 0)
        if feed_bar > 0 and len(pump_items) >= 2:
            req_hpp_head = feed_bar * 10.2
            hpp_item = next((p for p in pump_items if any(k in p.item_name.lower() for k in ("hpp", "cdmf", "cdlf", "plunger"))), None)
            actual_head = None
            if hpp_item:
                m_h = re.search(r"(?:@|head)\s*([\d.]+)\s*m", hpp_item.item_name, re.I)
                if m_h:
                    actual_head = float(m_h.group(1))
            if actual_head is not None and actual_head < req_hpp_head * 0.90:
                add_check(
                    "HPP_HEAD_UNDERSIZED",
                    "Engineering",
                    "CRITICAL",
                    f"Head aktual HPP ({actual_head:.1f}m) < 90% kebutuhan sistem ({req_hpp_head:.1f}m untuk {feed_bar:.1f} bar).",
                    "10_POMPA_MOTOR",
                )
            else:
                add_check("PUMP_POWER_SYNC", "Engineering", "PASS", f"Total daya pompa RO {summary['ro_main_pump_kw']:.2f} kW (SEC {summary.get('sec_kwh_m3', 0):.2f} kWh/m3).", "10_POMPA_MOTOR")

    # 2. Membrane & Pressure Vessel synchronization
    mem_items = [i for i in ro_items if i.category_code == "09_MEMBRANE_HOUSING" and "membrane" in i.item_name.lower() and "housing" not in i.item_name.lower() and "packing" not in i.item_name.lower() and "ongkir" not in i.item_name.lower()]
    pv_items = [i for i in ro_items if i.category_code == "09_MEMBRANE_HOUSING" and ("housing" in i.item_name.lower() or "vessel" in i.item_name.lower()) and "packing" not in i.item_name.lower() and "ongkir" not in i.item_name.lower()]
    proj_mem_qty = proj.get("membrane_qty")
    if proj_mem_qty is not None and mem_items:
        bom_mem_qty = sum(i.qty for i in mem_items)
        if not math.isclose(bom_mem_qty, float(proj_mem_qty), abs_tol=0.1):
            add_check(
                "MEMBRANE_QTY_MISMATCH",
                "Engineering",
                "CRITICAL",
                f"Qty membran BoM ({bom_mem_qty:g}) tidak sama dengan Projection WAVE ({proj_mem_qty}).",
                "09_MEMBRANE_HOUSING",
            )
        else:
            add_check("MEMBRANE_QTY_SYNC", "Engineering", "PASS", f"Qty membran BoM & Projection sinkron ({bom_mem_qty:g} pcs).", "09_MEMBRANE_HOUSING")
    proj_pv_qty = proj.get("pv_qty")
    if proj_pv_qty is not None and pv_items:
        bom_pv_qty = sum(i.qty for i in pv_items)
        if not math.isclose(bom_pv_qty, float(proj_pv_qty), abs_tol=0.1):
            add_check(
                "PV_QTY_MISMATCH",
                "Engineering",
                "CRITICAL",
                f"Qty Pressure Vessel BoM ({bom_pv_qty:g}) tidak sama dengan Projection ({proj_pv_qty}).",
                "09_MEMBRANE_HOUSING",
            )

    # 3. Product Tank Synchronization
    if mods.get("product_tank", True):
        tank_items = [i for i in ro_items if i.category_code == "06_PRODUCT_TANK" and "tangki" in i.item_name.lower()]
        expected_tanks = field.get("product_tank_qty")
        if expected_tanks is not None and tank_items:
            actual_tanks = sum(i.qty for i in tank_items)
            if not math.isclose(actual_tanks, float(expected_tanks), abs_tol=0.1):
                add_check(
                    "PRODUCT_TANK_MISMATCH",
                    "Engineering",
                    "WARNING",
                    f"Qty Product Tank di BoM ({actual_tanks:g}) berbeda dengan catatan lapangan ({expected_tanks}).",
                    "06_PRODUCT_TANK",
                )

    # 4. Mandatory Instruments & Relief Valve
    inst_text = " ".join(i.item_name.lower() for i in ro_items if i.category_code == "15_INSTRUMENT_VALVE")
    if "tds" not in inst_text:
        add_check("MISSING_TDS_MONITOR", "Safety", "CRITICAL", "In-line TDS Monitor belum ada pada kategori 15_INSTRUMENT_VALVE.", "15_INSTRUMENT_VALVE")
    if "relief" not in inst_text and "prv" not in inst_text and "safety valve" not in inst_text:
        add_check("MISSING_PRV", "Safety", "CRITICAL", "Pressure Relief Valve (PRV) / Safety Valve belum ada pada kategori 15_INSTRUMENT_VALVE.", "15_INSTRUMENT_VALVE")
    if "tds" in inst_text and ("relief" in inst_text or "prv" in inst_text or "safety valve" in inst_text):
        add_check("SAFETY_INSTRUMENTS_OK", "Safety", "PASS", "TDS Monitor dan Pressure Relief Valve tersedia.", "15_INSTRUMENT_VALVE")

    # 4B. Needle Valve, Motorized Valve sizing, & Pressure Gauge count
    if "needle valve" not in inst_text and "concentrate control valve" not in inst_text:
        add_check("MISSING_NEEDLE_VALVE", "Safety", "CRITICAL", "Needle Valve / Concentrate Control Valve belum ada pada kategori 15_INSTRUMENT_VALVE.", "15_INSTRUMENT_VALVE")

    mv_items = [i for i in ro_items if i.category_code == "15_INSTRUMENT_VALVE" and "motorized" in i.item_name.lower()]
    for mv in mv_items:
        if any(tok in mv.item_name.lower() for tok in ("g1/2", '1/2"', "dn15")):
            add_check("UNDERSIZED_MOTORIZED_VALVE", "Engineering", "CRITICAL", f"Motorized Valve terlalu kecil ({mv.item_name}); minimal 3/4 inch untuk jalur flushing RO.", "15_INSTRUMENT_VALVE")

    pg_total_qty = sum(float(i.qty) for i in ro_items if i.category_code == "15_INSTRUMENT_VALVE" and "pressure gauge" in i.item_name.lower())
    if pg_total_qty < 4:
        add_check("INSUFFICIENT_PRESSURE_GAUGE", "Engineering", "WARNING", f"Jumlah total Pressure Gauge hanya {pg_total_qty:g} unit (minimal 4 unit untuk memantau delta-P pre-treatment & HPP).", "15_INSTRUMENT_VALVE")

    # 4C. Pipe vs Fitting DN Compatibility (PVC & PPR HPP)
    def _extract_inch_size(name: str) -> str | None:
        m_sz = re.search(r'(\d+\s+\d/\d|\d/\d|\d+)\s*(?:"|inch|in\b)', name, re.I)
        return m_sz.group(1).strip() if m_sz else None

    for cat_code_chk, label_chk in (("02_PIPA_PVC", "PVC"), ("05_MATERIAL_PPR_HPP", "PPR HPP")):
        cat_rows = [i for i in ro_items if i.category_code == cat_code_chk]
        pipe_row = next((i for i in cat_rows if "pipa" in i.item_name.lower()), None)
        pipe_sz = _extract_inch_size(pipe_row.item_name) if pipe_row else None
        if pipe_sz:
            for fit in cat_rows:
                lname = fit.item_name.lower()
                if fit is pipe_row or any(skip in lname for skip in ("reducer", "lem", "ruglue", "rutape", "tape", "air release")):
                    continue
                fit_sz = _extract_inch_size(fit.item_name)
                if fit_sz and fit_sz != pipe_sz:
                    add_check(
                        "PIPE_FITTING_DN_MISMATCH",
                        "Engineering",
                        "CRITICAL",
                        f"Ukuran fitting {label_chk} ({fit.item_name}) tidak cocok dengan pipa utama ({pipe_sz}\").",
                        cat_code_chk,
                    )
                    break

    # 4D. Stainless Skid + Cat Jotun Conflict
    skid_text = " ".join(i.item_name.lower() for i in ro_items if i.category_code == "01_SKID")
    has_ss_skid = ("hollow ss" in skid_text or "ss304" in skid_text or "ss316" in skid_text) and "carbon steel" not in skid_text
    paint_items = [i for i in ro_items if i.category_code == "16_CAT_OZONE_LAIN_LABOR" and any(k in i.item_name.lower() for k in ("jotamastic", "hardtop", "thinner", "cat "))]
    if has_ss_skid and paint_items:
        add_check("SS_SKID_PAINT_CONFLICT", "Engineering", "WARNING", "Rangka skid menggunakan Stainless Steel, namun BoM masih memasukkan Cat Jotun / Thinner.", "16_CAT_OZONE_LAIN_LABOR")

    # 4E. Duplicate Oxidant + Pre-Chlorine Dosing
    dosing_text = " ".join(i.item_name.lower() for i in ro_items if i.category_code == "12_CHEMICAL_DOSING")
    if "oxidant" in dosing_text and "pre-chlorine" in dosing_text:
        add_check("DUPLICATE_OXIDANT_DOSING", "Engineering", "WARNING", "Terdapat duplikasi unit dosing Oxidant dan Pre-Chlorine secara bersamaan.", "12_CHEMICAL_DOSING")

    # 5. Pre-treatment media alignment
    media_text = " ".join(i.item_name.lower() for i in ro_items if i.category_code == "11_FRP_MEDIA")
    for mod_key, kw_label in (("sand_filter", "silica"), ("manganese_filter", "manganese"), ("carbon_filter", "carbon"), ("softener_filter", "resin")):
        if mods.get(mod_key) and kw_label not in media_text:
            add_check(f"MISSING_MEDIA_{mod_key.upper()}", "Engineering", "WARNING", f"Modul {mod_key} aktif di PFD, namun media ({kw_label}) tidak ditemukan di BoM.", "11_FRP_MEDIA")

    # 6. Commercial, Validity & Verification Gates
    if summary["unpriced_active_items_count"] > 0:
        add_check("UNPRICED_ITEMS", "Commercial", "CRITICAL", f"{summary['unpriced_active_items_count']} item aktif belum memiliki harga.", "bom_items")
    if summary.get("is_expired"):
        add_check("QUOTE_EXPIRED", "Commercial", "CRITICAL", "Masa berlaku penawaran sudah kedaluwarsa (perlu perpanjangan validitas).", "valid_until")
    if summary["gross_margin_pct"] < float(settings.min_gross_margin_pct):
        add_check(
            "LOW_MARGIN",
            "Commercial",
            "WARNING",
            f"Gross margin {summary['gross_margin_pct']:.1f}% di bawah target minimal {settings.min_gross_margin_pct:.1f}%.",
            "gross_margin_pct",
        )
    if not bool(getattr(project, "data_verified_by_engineer", False)):
        add_check(
            "UNVERIFIED_LAB_DATA",
            "Governance",
            "WARNING",
            "Data hasil ekstraksi lab / projection belum ditandai terverifikasi oleh Engineer.",
            "data_verified_by_engineer",
        )

    critical_count = sum(1 for c in checks if c["severity"] == "CRITICAL")
    warning_count = sum(1 for c in checks if c["severity"] == "WARNING")
    passed_count = sum(1 for c in checks if c["severity"] == "PASS")
    overall = "FAIL" if critical_count > 0 else ("WARN" if warning_count > 0 else "PASS")

    return {
        "overall_status": overall,
        "critical_count": critical_count,
        "warning_count": warning_count,
        "passed_count": passed_count,
        "checks": checks,
    }
