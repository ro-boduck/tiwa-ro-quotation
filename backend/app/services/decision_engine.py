from __future__ import annotations

import math
from typing import Any

from sqlalchemy.orm import Session

from app.constants import (
    CATEGORY_NAME_MAP,
    DEFAULT_ACTIVE_MODULES,
    resolve_fallback_feed_flow,
    resolve_operating_hours,
)
from app.models import MasterItem, Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.extractor_llm import call_gemini_decision_sync


def determine_wetted_material(
    raw_tds_ppm: float,
    is_coastal_corrosive: bool = False,
    chloride_ppm: float | None = None,
    temperature_c: float | None = None,
    system_type: str = "BWRO",
) -> str:
    """Select wetted material based on salinity, Chloride (Cl-), temperature, coastal air, and SWRO class."""
    tds = float(raw_tds_ppm or 0.0)
    cl = float(chloride_ppm) if chloride_ppm is not None else 0.0
    temp = float(temperature_c) if temperature_c is not None else 25.0
    if (
        (system_type or "").upper() == "SWRO"
        or tds >= 10000.0
        or cl >= 2000.0
        or (cl >= 500.0 and temp >= 35.0)
    ):
        return "Duplex 2205"
    if tds >= 3000.0 or bool(is_coastal_corrosive) or cl >= 250.0:
        return "SS316"
    return "SS304"


def _infer_membrane_diameter_label(membrane_model: str) -> str:
    """Infer housing diameter label ('4 inch', '2.5 inch', or '8 inch') from membrane model."""
    m = (membrane_model or "").lower()
    if any(tok in m for tok in ("4040", "4021", "4\"", "4 inch", "4-inch")):
        return "4 inch"
    if any(tok in m for tok in ("2521", "2540", "2.5\"", "2.5 inch", "2.5-inch")):
        return "2.5 inch"
    return "8 inch"


def _estimate_media_liters(feed_flow_m3h: float) -> tuple[str, int]:
    """Quick engineering table matching TiWA FRP catalog capacities."""
    table = [
        (0.7, "FRP 735", 15),
        (1.5, "FRP 1054", 50),
        (2.4, "FRP 1465", 100),
        (3.0, "FRP 1665", 125),
        (4.0, "FRP 1865", 150),
        (5.0, "FRP 2162", 200),
        (8.0, "FRP 2472", 250),
        (12.0, "FRP 3072", 450),
        (16.0, "FRP 3672", 600),
        (22.0, "FRP 4272", 850),
        (27.0, "FRP 4872", 1000),
        (34.0, "FRP 6386", 2000),
    ]
    for max_q, frp_name, liters in table:
        if feed_flow_m3h <= max_q:
            return frp_name, liters
    return "FRP 7296", 2200


def _calculate_hydraulic_filter_sizing(feed_flow_m3h: float, frp_label: str, media_liters: int) -> dict[str, Any]:
    """Compute hydraulic filtration velocity (v = Q / A in m/h) and EBCT (minutes)."""
    import re
    m = re.search(r"FRP\s+(\d{3,4})", frp_label)
    dia_in = int(m.group(1)[:-2]) if m else 24
    dia_m = dia_in * 0.0254
    area_m2 = math.pi * ((dia_m / 2.0) ** 2)
    velocity_m_h = round(feed_flow_m3h / max(area_m2, 0.01), 2)
    ebct_min = round((media_liters / 1000.0) / max(feed_flow_m3h, 0.1) * 60.0, 1)
    return {
        "vessel": frp_label,
        "diameter_inch": dia_in,
        "cross_section_m2": round(area_m2, 3),
        "filtration_velocity_m_h": velocity_m_h,
        "ebct_min": ebct_min,
        "velocity_within_limit": velocity_m_h <= 15.0,
    }


def evaluate_process_rules(
    lab_params: dict[str, Any],
    projection_params: dict[str, Any],
    field_notes: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic Engineering Rule Engine (P0/P1 Hardened) + Filter Media & Hydraulic Sizing."""
    modules = dict(DEFAULT_ACTIVE_MODULES)
    reasons: list[str] = []
    engineering_warnings: list[str] = []

    turbidity = lab_params.get("turbidity_ntu")
    chlorine = lab_params.get("chlorine_ppm")
    chloride = lab_params.get("chloride_ppm")
    silica = lab_params.get("silica_ppm")
    temp_c = lab_params.get("temperature_c")
    hardness = lab_params.get("hardness_ppm")
    iron = lab_params.get("iron_ppm")
    manganese = lab_params.get("manganese_ppm")
    h2s = lab_params.get("h2s_ppm")
    coliform = lab_params.get("coliform_cfu")
    toc = lab_params.get("toc_ppm")
    sdi = lab_params.get("sdi")
    color_tcu = lab_params.get("color_tcu")
    source_water = str(lab_params.get("source_water_type") or "").upper()
    system_type = str(projection_params.get("system_type") or "BWRO").upper()
    lsi = float(projection_params.get("lsi") or 0.0)
    recovery_pct = float(projection_params.get("recovery_pct") or 50.0)
    feed_flow = float(projection_params.get("feed_flow_m3h") or 8.0)
    raw_tds = float(lab_params.get("tds_ppm") or projection_params.get("feed_tds_ppm") or 2000.0)
    is_coastal = bool(field_notes.get("is_coastal_corrosive", False))
    include_dist = bool(field_notes.get("include_distribution_system", False))
    bdl_set = set(lab_params.get("below_detection_params") or [])
    effective_iron = 0.0 if "iron_ppm" in bdl_set else iron
    effective_mn = 0.0 if "manganese_ppm" in bdl_set else manganese

    if (turbidity is not None and float(turbidity) > 10.0) or source_water == "SURFACE":
        modules["coagulant_dosing"] = True
        modules["sand_filter"] = True
        reasons.append(f"Turbidity {turbidity or '>10'} NTU / Air Permukaan -> Coagulant PAC Dosing + Silica Sand Filter diaktifkan.")
    elif source_water == "PDAM" and turbidity is not None and float(turbidity) < 0.5 and (sdi is not None and float(sdi) < 2.0):
        modules["sand_filter"] = False
        reasons.append("Air baku PDAM sangat jernih (Turbidity < 0.5 NTU & SDI < 2.0) -> Silica Sand Filter opsional.")
    else:
        modules["sand_filter"] = True
        reasons.append("Silica Sand Filter diaktifkan sebagai proteksi mekanis standar RO terhadap partikel tersuspensi.")

    if (sdi is not None and float(sdi) > 4.0):
        modules["uf_system"] = True
        reasons.append(f"SDI {sdi} (> 4.0 batas aman membran RO) -> Ultrafiltration (UF) Pre-Treatment diaktifkan.")

    if h2s is not None and float(h2s) > 0.05:
        modules["h2s_aeration"] = True
        reasons.append(f"H2S {h2s} ppm (> 0.05 ppm) -> Aerasi / Degasser Tray H2S diaktifkan.")

    if (effective_iron is not None and float(effective_iron) > 0.1) or (effective_mn is not None and float(effective_mn) > 0.05):
        modules["oxidant_dosing"] = True
        modules["manganese_filter"] = True
        reasons.append(
            f"Fe={effective_iron or 0} ppm / Mn={effective_mn or 0} ppm (di atas ambang fouling RO) -> Oxidant Dosing + Manganese Greensand / Ferrolite diaktifkan."
        )
    else:
        modules["oxidant_dosing"] = False
        modules["manganese_filter"] = False

    if (chlorine is not None and float(chlorine) > 0.1) or (toc is not None and float(toc) > 1.0) or (color_tcu is not None and float(color_tcu) > 5.0):
        modules["carbon_filter"] = True
        reasons.append("Klorin (>0.1 ppm) / Organik / Warna terdeteksi -> Activated Carbon Filter (Haycarb) diaktifkan sebelum Softener/RO.")
    else:
        modules["carbon_filter"] = True
        reasons.append("Activated Carbon Filter aktif sebagai proteksi standar membran terhadap klorin/organik.")

    if chlorine is not None and float(chlorine) > 0.1:
        modules["sbs_dechlorination"] = True
        reasons.append(f"Free Chlorine {chlorine} ppm (> 0.1 ppm) -> SBS (Sodium Bisulfite) Dechlorination Dosing ditambahkan.")

    if hardness is not None and float(hardness) >= 150.0:
        modules["softener_filter"] = True
        reasons.append(
            f"Hardness {hardness} ppm CaCO3 (>= 150 ppm / berkapur tinggi) -> Water Softener FRP (setelah Carbon Filter) diaktifkan."
        )
    else:
        modules["softener_filter"] = False

    if (hardness is not None and float(hardness) > 30.0) or lsi > -0.5 or raw_tds >= 300.0:
        modules["antiscalant_dosing"] = True
        reasons.append("Hardness/LSI/TDS memerlukan proteksi scaling -> Antiscalant Dosing diaktifkan.")
    else:
        modules["antiscalant_dosing"] = False

    # Coliform default: Chlorine + UV (Ozone off by default unless requested manually)
    if coliform is not None and float(coliform) > 0.0:
        modules["chlorine_dosing_pre"] = True
        modules["uv_sterilizer"] = True
        modules["ozone_generator"] = False
        reasons.append(f"Coliform {coliform} CFU/100ml (> 0) -> Pre-Chlorine & UV Sterilizer diaktifkan (Ozone opsional manual).")

    # Deduplikasi peran oksidator hulu (Oxidant vs Pre-Chlorine)
    if modules.get("oxidant_dosing") and modules.get("chlorine_dosing_pre"):
        modules["oxidant_dosing"] = False
        reasons.append("Oxidant Dosing digabungkan ke Pre-Chlorine Dosing (1 unit NaOCl hulu untuk oksidasi & desinfeksi).")
    # Pastikan proteksi deklorinasi aktif bila ada oksidator/klorin hulu
    if modules.get("chlorine_dosing_pre") or modules.get("oxidant_dosing"):
        if not modules.get("carbon_filter") and not modules.get("sbs_dechlorination"):
            modules["carbon_filter"] = True
            reasons.append("Activated Carbon Filter dikunci aktif sebagai proteksi deklorinasi hulu membran RO.")
    if modules.get("carbon_filter") and modules.get("sbs_dechlorination"):
        eff_prod_flow = float(
            projection_params.get("product_flow_m3h")
            or (
                float(projection_params["feed_flow_m3h"]) * (recovery_pct / 100.0)
                if projection_params.get("feed_flow_m3h")
                else 0.0
            )
        )
        cap_cmd = eff_prod_flow * 20.0
        if cap_cmd < 50.0:
            modules["sbs_dechlorination"] = False
            reasons.append("SBS Dechlorination dinonaktifkan karena Activated Carbon Filter sudah menangani deklorinasi.")

    if include_dist:
        modules["distribution_pump"] = True
        modules["uv_sterilizer"] = True
        modules["post_chlorine_dosing"] = True
        modules["pressure_tank"] = True
        reasons.append("Sistem Distribusi aktif -> Pompa Jockey SS316, UV Sterilizer, Post-Chlorine, & Pressure Tank diaktifkan.")

    modules["product_tank"] = bool(field_notes.get("product_tank_included", True))
    wetted_material = determine_wetted_material(raw_tds, is_coastal, chloride, temp_c, system_type)
    if wetted_material == "Duplex 2205":
        reasons.append(f"SWRO / High-Chloride (TDS={raw_tds:.0f} ppm, Cl={chloride or 0} ppm, Temp={temp_c or 25} C) -> Material basah dikunci ke Duplex 2205.")
    elif wetted_material == "SS316":
        reasons.append(f"TDS {raw_tds:.0f} ppm / Cl={chloride or 0} ppm / Area Pesisir -> Material basah pompa & valve dikunci ke SS316.")
    else:
        reasons.append(f"TDS {raw_tds:.0f} ppm (< 3000) & Klorida aman -> Pompa utama SS304 (Permeate PPR PN16 kecuali diminta SS316).")

    # Hydraulic sizing & Silica scaling warnings
    frp_label, media_liters = _estimate_media_liters(feed_flow)
    hydraulic_sizing = _calculate_hydraulic_filter_sizing(feed_flow, frp_label, media_liters)
    if not hydraulic_sizing["velocity_within_limit"]:
        engineering_warnings.append(
            f"Kecepatan filtrasi {hydraulic_sizing['filtration_velocity_m_h']} m/h pada {frp_label} melebihi batas 15 m/h -> pertimbangkan vessel paralel / lebih besar."
        )

    cf = 1.0 / max(1.0 - min(recovery_pct, 90.0) / 100.0, 0.05)
    silica_conc = round(float(silica) * cf, 1) if silica is not None else None
    if silica_conc is not None and silica_conc > 120.0:
        engineering_warnings.append(
            f"Konsentrasi Silika pada konsentrat mencapai {silica_conc} mg/L (> 120 mg/L batas saturasi amorf) -> turunkan recovery atau pakai antiscalant silika khusus."
        )

    critical_keys = ("tds_ppm", "ph", "hardness_ppm", "iron_ppm", "manganese_ppm", "chloride_ppm", "silica_ppm", "sdi", "temperature_c")
    missing_critical_params = [k for k in critical_keys if lab_params.get(k) is None]
    if missing_critical_params:
        engineering_warnings.append(
            f"Data lab kritis belum terisi ({len(missing_critical_params)} parameter): {', '.join(missing_critical_params)}."
        )

    recommended_filter_media: list[dict[str, Any]] = []
    if modules.get("sand_filter"):
        recommended_filter_media.append({
            "module_key": "sand_filter",
            "stage_name": "Multimedia Silica Sand Filter",
            "vessel_spec": f"{frp_label} ({media_liters}L media, v={hydraulic_sizing['filtration_velocity_m_h']} m/h)",
            "valve_type": "S.M Filter (3-Way Auto Valve)",
            "media_name": "Silica Sand + Gravel KDK @40kg/bag",
            "estimated_qty": max(2, math.ceil(media_liters / 40.0)),
            "unit": "bag",
            "trigger_reason": f"Turbidity {turbidity} NTU (> 1.0 NTU)",
        })
    if modules.get("manganese_filter"):
        recommended_filter_media.append({
            "module_key": "manganese_filter",
            "stage_name": "Iron & Manganese Removal Filter",
            "vessel_spec": f"{frp_label} ({media_liters}L media, v={hydraulic_sizing['filtration_velocity_m_h']} m/h)",
            "valve_type": "S.M Filter (3-Way Auto Valve)",
            "media_name": "Manganese Greensand / Ferrolite @25kg/bag",
            "estimated_qty": max(2, math.ceil(media_liters / 25.0)),
            "unit": "bag",
            "trigger_reason": f"Fe={iron or 0} ppm / Mn={manganese or 0} ppm (> 0.05 ppm)",
        })
    if modules.get("carbon_filter"):
        recommended_filter_media.append({
            "module_key": "carbon_filter",
            "stage_name": "Activated Carbon Filter (Sebelum Softener/RO)",
            "vessel_spec": f"{frp_label} ({media_liters}L media, EBCT={hydraulic_sizing['ebct_min']} min)",
            "valve_type": "S.M Filter (3-Way Auto Valve)",
            "media_name": "Activated Carbon Haycarb @25kg/bag",
            "estimated_qty": max(3, math.ceil(media_liters / 50.0)),
            "unit": "bag",
            "trigger_reason": "Proteksi klorin, bau & zat organik sebelum Resin/RO",
        })
    if modules.get("softener_filter"):
        recommended_filter_media.append({
            "module_key": "softener_filter",
            "stage_name": "Water Softener (Ion Exchange)",
            "vessel_spec": f"{frp_label} ({media_liters}L media)",
            "valve_type": "S.M Softener (5-Cycle + Brine Tank)",
            "media_name": "Resin Kation Softener (Purolite C100E) @25L/bag",
            "estimated_qty": max(2, math.ceil(media_liters / 25.0)),
            "unit": "bag",
            "trigger_reason": f"Hardness / Kapur {hardness} ppm CaCO3 (>= 150 ppm)",
        })

    # Hybrid Verification with Gemini Decision 1 (only informational, never overrides hard safety rules)
    decision_input = (
        f"Feed Water Lab & Context: TDS={raw_tds} ppm, Chloride={chloride} ppm, Silica={silica} ppm, "
        f"Temp={temp_c} C, SDI={sdi}, Turbidity={turbidity} NTU, Chlorine={chlorine} ppm, "
        f"Hardness={hardness} ppm CaCO3, Fe={iron} ppm, Mn={manganese} ppm, H2S={h2s} ppm, Coliform={coliform} CFU, LSI={lsi}."
    )
    decision_questions = {
        "wetted_material": {
            "type": "choice",
            "instructions": "Select wetted parts material based on salinity/chloride/temperature.",
            "criteria": {
                "SS304": "TDS < 3000 ppm, Chloride < 250 ppm, non-coastal",
                "SS316": "TDS 3000-10000 ppm or Chloride >= 250 ppm or coastal",
                "Duplex 2205": "SWRO / TDS >= 10000 ppm or Chloride >= 2000 ppm",
            },
        },
        "sand_filter": {"type": "noul", "instructions": "Should Silica Sand Filter be activated because Turbidity > 10 NTU or surface water?"},
        "softener_filter": {"type": "noul", "instructions": "Should Cation Resin Water Softener FRP be activated because Hardness >= 150 ppm CaCO3?"},
        "manganese_filter": {"type": "noul", "instructions": "Should Manganese filter + oxidant be activated because Fe > 0.1 ppm or Mn > 0.05 ppm?"},
    }
    from app.config import load_settings
    decision_scores = None
    if bool(getattr(load_settings(), "enable_llm_decision_audit", False)):
        decision_scores = call_gemini_decision_sync(decision_input, decision_questions)

    try:
        from app.services.rag_knowledge import retrieve_project_engineering_refs

        rag_references = retrieve_project_engineering_refs(
            lab_params, projection_params, modules, top_k=4
        )
    except Exception:
        rag_references = []

    return {
        "active_modules": modules,
        "wetted_material": wetted_material,
        "reasons": reasons,
        "recommended_filter_media": recommended_filter_media,
        "hydraulic_sizing": hydraulic_sizing,
        "engineering_warnings": engineering_warnings,
        "missing_critical_params": missing_critical_params,
        "design_basis": {
            "wetted_material": wetted_material,
            "filtration_velocity_m_h": hydraulic_sizing["filtration_velocity_m_h"],
            "ebct_min": hydraulic_sizing["ebct_min"],
            "silica_concentrate_ppm": silica_conc,
            "recovery_pct": recovery_pct,
        },
        "decision_model_used": "gemini-decision-1" if decision_scores else "deterministic-only",
        "decision_model_scores": decision_scores or {},
        "rag_references": rag_references,
    }


def _select_frp_vessel(db: Session, feed_flow_m3h: float, variant: str = "FILTER") -> MasterItem | None:
    prefix_pref = "FRP-SMS-" if variant == "SOFTENER" else "FRP-SMF-"
    suffix_pref = "-SMS" if variant == "SOFTENER" else "-SMF"
    frp_items = (
        db.query(MasterItem)
        .filter(MasterItem.category_code == "11_FRP_MEDIA", MasterItem.standard_name.ilike("FRP %"))
        .all()
    )
    preferred = [
        i for i in frp_items
        if i.sku_code.startswith(prefix_pref) or i.sku_code.endswith(suffix_pref)
    ]
    pool = preferred if preferred else frp_items
    if 0.6 <= feed_flow_m3h <= 1.5:
        frp_1054 = next((i for i in pool if "1054" in (i.standard_name or "")), None)
        if frp_1054:
            return frp_1054
    candidates: list[tuple[float, MasterItem]] = []
    for item in pool:
        specs = item.specs_json or {}
        fmax = specs.get("flow_m3h_max")
        fmin = specs.get("flow_m3h_min")
        if fmax is not None and float(fmax) >= feed_flow_m3h:
            candidates.append((float(fmax), item))
        elif fmin is not None and float(fmin) >= feed_flow_m3h:
            candidates.append((float(fmin), item))
    if candidates:
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]
    return pool[-1] if pool else None


def _select_pump(db: Session, pump_role: str, flow_m3h: float, head_m: float, material: str) -> tuple[str, float, float, str]:
    """Select Feed or HPP pump matching Q >= flow_m3h, H >= head_m, realistic efficiency, and material."""
    mat_factor = 1.85 if material == "Duplex 2205" else (1.35 if material == "SS316" else 1.0)
    eff = 0.48 if flow_m3h <= 2.5 else (0.62 if flow_m3h <= 8.0 else 0.75)
    shaft_kw = round((flow_m3h * (head_m / 10.2)) / (36.0 * eff), 2)

    if pump_role == "FEED":
        if flow_m3h <= 1.2:
            base_name = f"Feed Pump CNP CHLF 2-50 (2 m3/h @ 40m, 0.75kW, {material})"
            base_cost = 4650000.0
            kw = 0.75
        elif flow_m3h <= 2.5:
            base_name = f"Feed Pump CNP CHLF 2-50 (2 m3/h @ 40m, 0.75kW, {material})"
            base_cost = 4650000.0
            kw = 0.75
        elif flow_m3h <= 5.5:
            base_name = f"Feed Pump CNP CHLF 4-50 (4 m3/h @ 40m, 1.1kW, {material})"
            base_cost = 6800000.0
            kw = 1.1
        else:
            base_name = f"CHLF 12-50 Cap. 10 m3/h head 43m 2.4 kw {material}"
            base_cost = 13975000.0
            kw = 2.4
        base_cost = round(base_cost * mat_factor, 2)
        basis_note = f"Q={flow_m3h:.2f} m3/h @ H={head_m:.0f}m (Shaft {shaft_kw:.2f}kW -> Motor {kw:.2f}kW, {material})"
        return base_name, base_cost, kw, basis_note

    # High-Pressure Pump (hydraulic kW + safety factor)
    if flow_m3h <= 1.2 and head_m <= 125 and shaft_kw * 1.15 <= 1.1:
        base_name = f"HPP Pump CNP CDMF 1-17 (1 m3/h @ 120m, 1.1kW, {material})"
        base_cost = 7600000.0 * mat_factor
        kw = 1.1
    elif flow_m3h <= 2.5 and head_m <= 105 and shaft_kw * 1.15 <= 1.5:
        base_name = f"HPP Pump CNP CDLF 2-13 (2 m3/h @ 95m, 1.1kW, {material})"
        base_cost = 7800000.0 * mat_factor
        kw = 1.1
    elif flow_m3h <= 5.5 and head_m <= 125 and shaft_kw * 1.15 <= 3.0:
        base_name = f"HPP Pump CNP CDMF 5-14 (5 m3/h @ 120m, 3.0kW, {material})"
        base_cost = 14500000.0 * mat_factor
        kw = 3.0
    elif head_m <= 130 and shaft_kw * 1.15 <= 5.5:
        base_name = f"CDMF 10-13 10m3/hour @ 116 meter head 5.5kW {material}"
        base_cost = 20925000.0 * mat_factor
        kw = 5.5
    elif head_m <= 200 and shaft_kw * 1.15 <= 11.0:
        base_name = f"CDMF 15-14 Cap. 8 m3/hour @ 180 meter head 11 kW {material}"
        base_cost = 28350000.0 * mat_factor
        kw = 11.0
    else:
        kw = max(15.0, round(shaft_kw * 1.2, 1))
        base_name = f"SWRO High-Pressure Plunger / Multistage Pump {flow_m3h:.1f}m3/h @ {head_m:.0f}m {kw:.1f}kW {material}"
        base_cost = 65000000.0 * mat_factor
    basis_note = f"Q={flow_m3h:.2f} m3/h @ H={head_m:.1f}m (Shaft {shaft_kw:.2f}kW -> Motor {kw:.1f}kW, {material})"
    return base_name, round(base_cost, 2), kw, basis_note


def find_similar_reference_projects(db: Session, capacity_m3_day: float, raw_tds_ppm: float, limit: int = 3) -> list[Project]:
    """Similarity matching across historical projects by capacity & TDS."""
    refs = db.query(Project).filter(Project.is_reference == True).all()  # noqa: E712
    scored: list[tuple[float, Project]] = []
    for p in refs:
        cap_diff = abs(float(p.capacity_m3_day) - float(capacity_m3_day)) / max(float(p.capacity_m3_day), 1.0)
        tds_diff = abs(float(p.raw_tds_ppm) - float(raw_tds_ppm)) / max(float(p.raw_tds_ppm), 500.0)
        scored.append((cap_diff * 0.7 + tds_diff * 0.3, p))
    scored.sort(key=lambda x: x[0])
    return [x[1] for x in scored[:limit]]


def generate_recommended_bom_deterministic(
    db: Session,
    project: Project,
    *,
    force_reevaluate_modules: bool = False,
) -> list[ProjectBomItem]:
    """Build 16-category BoM combining Rule Engine, Hydraulic Sizing, Catalog Lookup & Safety Instruments."""
    lab = project.lab_params_json or {}
    proj = dict(project.projection_params_json or {})
    proj["system_type"] = project.system_type
    field = project.field_notes_json or {}
    op_hours_rule = float(resolve_operating_hours(field, proj) or 20.0)
    if not proj.get("product_flow_m3h") and float(project.capacity_m3_day or 0.0) > 0:
        proj["product_flow_m3h"] = round(float(project.capacity_m3_day) / max(op_hours_rule, 1.0), 3)

    rule_eval = evaluate_process_rules(lab, proj, field)
    if force_reevaluate_modules or not project.active_modules_json:
        modules = dict(rule_eval["active_modules"])
    else:
        modules = dict(project.active_modules_json)
    project.active_modules_json = modules
    wetted_mat = rule_eval["wetted_material"]

    feed_flow = resolve_fallback_feed_flow(project.capacity_m3_day, proj, field)
    default_bar = 55.0 if project.system_type == "SWRO" else (16.0 if project.raw_tds_ppm >= 3000 else 12.0)
    feed_press_bar = float(proj.get("feed_pressure_bar") or default_bar)
    hpp_head_m = round(feed_press_bar * 10.2, 1)
    feed_head_m = 40.0

    membrane_qty = int(proj.get("membrane_qty") or max(1, math.ceil(feed_flow / 2.0)))
    pv_qty = int(proj.get("pv_qty") or 1)
    els_per_pv = int(proj.get("elements_per_pv") or max(1, math.ceil(membrane_qty / max(pv_qty, 1))))
    membrane_model = str(proj.get("membrane_model") or ("SW30HRLE-400" if project.system_type == "SWRO" else "BW30 PRO-400"))
    pressure_psi = 1000 if (project.raw_tds_ppm >= 10000 or project.system_type == "SWRO") else (
        450 if (feed_press_bar > 20.0 or project.raw_tds_ppm >= 3000) else 300
    )

    scale_factor = min(max(project.capacity_m3_day / 96.0, 0.25), 2.5)
    rows: list[ProjectBomItem] = []
    sort_idx = 1

    def add_row(
        section: str,
        cat_code: str,
        subgroup: str,
        name: str,
        qty: float,
        unit: str,
        unit_cost: float,
        shipping_cost: float = 0.0,
        power_kw: float = 0.0,
        specs_note: str = "",
        master_item: MasterItem | None = None,
        formula_note: str = "",
    ) -> None:
        nonlocal sort_idx
        rows.append(
            ProjectBomItem(
                project_id=project.id,
                item_id=master_item.id if master_item else None,
                section_type=section,
                category_code=cat_code,
                category_name=CATEGORY_NAME_MAP[cat_code],
                subgroup=subgroup,
                sort_order=sort_idx,
                item_name=name,
                specs_note=specs_note,
                qty=qty,
                unit=unit,
                unit_cost=unit_cost,
                shipping_cost=shipping_cost,
                power_kw=power_kw,
                formula_note=formula_note,
                price_status="CATALOG" if unit_cost > 0 else "NEEDS_MANUAL_QUOTE",
                source_url=master_item.source_url if master_item else None,
                is_active=True,
            )
        )
        sort_idx += 1

    def find_sku(
        *,
        sku_prefix: str | None = None,
        cat_code: str | None = None,
        name_likes: tuple[str, ...] = (),
        exclude_likes: tuple[str, ...] = (),
    ) -> MasterItem | None:
        q = db.query(MasterItem)
        if cat_code:
            q = q.filter(MasterItem.category_code == cat_code)
        if sku_prefix:
            q = q.filter(MasterItem.sku_code.ilike(f"{sku_prefix}%"))
        for pat in name_likes:
            q = q.filter(MasterItem.standard_name.ilike(pat))
        for ex in exclude_likes:
            q = q.filter(~MasterItem.standard_name.ilike(ex))
        return q.order_by(MasterItem.id).first()

    def add_catalog_or_fallback(
        section: str,
        cat_code: str,
        subgroup: str,
        *,
        sku_prefix: str | None = None,
        cat_lookup: str | None = None,
        name_likes: tuple[str, ...] = (),
        exclude_likes: tuple[str, ...] = (),
        fallback_name: str,
        qty: float,
        unit: str,
        fallback_cost: float,
        shipping_cost: float = 0.0,
        power_kw: float = 0.0,
        specs_note: str = "",
        formula_note: str = "",
        force_name: str | None = None,
    ) -> None:
        m = find_sku(
            sku_prefix=sku_prefix,
            cat_code=cat_lookup or cat_code,
            name_likes=name_likes,
            exclude_likes=exclude_likes,
        )
        name = force_name or (m.standard_name if m else fallback_name)
        cost = float(m.unit_cost) if (m and m.unit_cost and m.unit_cost > 0) else float(fallback_cost)
        add_row(section, cat_code, subgroup, name, qty, unit, cost, shipping_cost=shipping_cost, power_kw=power_kw, specs_note=specs_note, master_item=m, formula_note=formula_note)

    if feed_flow <= 2.4:
        pvc_dn, pvc_in, perm_dn, perm_in, hpp_dn, hpp_in, qty_mult = "DN35", '1 1/4"', "DN25", '3/4"', "DN32", '1"', 1
    elif feed_flow <= 8.5:
        pvc_dn, pvc_in, perm_dn, perm_in, hpp_dn, hpp_in, qty_mult = "DN40", '1 1/2"', "DN32", '1"', "DN40", '1 1/4"', 2
    else:
        pvc_dn, pvc_in, perm_dn, perm_in, hpp_dn, hpp_in, qty_mult = "DN50", '2"', "DN40", '1 1/4"', "DN50", '1 1/2"', 3
    pvc_in_clean = pvc_in.replace('"', "")
    hpp_in_clean = hpp_in.replace('"', "")

    # 1. SKID
    add_catalog_or_fallback("RO_MAIN", "01_SKID", "skid", sku_prefix="TIWA-", name_likes=("%Hollow SS%",), fallback_name="Hollow SS 50 x 50 (Tebal 1.2)", qty=max(2, round(5 * scale_factor)), unit="pcs", fallback_cost=714000.0, specs_note="Rangka utama skid SS304")
    add_catalog_or_fallback("RO_MAIN", "01_SKID", "skid", sku_prefix="TIWA-", name_likes=("%Siku SS%",), fallback_name="Siku SS 50 x 50 x 5mm", qty=max(1, math.ceil(1.5 * scale_factor)), unit="pcs", fallback_cost=1215000.0)
    if project.capacity_m3_day >= 20.0:
        add_catalog_or_fallback("RO_MAIN", "01_SKID", "skid", sku_prefix="TIWA-", name_likes=("%UNP 80%",), fallback_name="UNP 80", qty=max(1, round(scale_factor)), unit="pcs", fallback_cost=450000.0)
    add_catalog_or_fallback("RO_MAIN", "01_SKID", "skid", sku_prefix="TIWA-", name_likes=("%Material Kerja%", "%Finishing%"), fallback_name="Material Kerja, Kawat Las Argon & Finishing Skid", qty=1, unit="lot", fallback_cost=round(1200000.0 * min(max(scale_factor, 0.5), 1.5), -4))

    # 2. PIPA PVC
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-PIPE-STD-AW", name_likes=(f"%{pvc_dn}%", "%4M%"), fallback_name=f"Pipa PVC Rucika Standard AW {pvc_dn} ({pvc_in}) x 4M", qty=3 * qty_mult, unit="pcs", fallback_cost=89500.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-PVC-AW-ELBOW", name_likes=(f"%{pvc_dn}%",), fallback_name=f"Fitting PVC Rucika Elbow (AW) {pvc_dn} ({pvc_in})", qty=5 * qty_mult, unit="pcs", fallback_cost=15000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-PVC-AW-TEE", name_likes=(f"%{pvc_dn}%",), fallback_name=f"Fitting PVC Rucika Tee (AW) {pvc_dn} ({pvc_in})", qty=3 * qty_mult, unit="pcs", fallback_cost=22000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="TIWA-", name_likes=("%Watermur pvc%", f"%{pvc_in_clean}%"), fallback_name=f"Watermur PVC AW {pvc_in}", qty=4 * qty_mult, unit="pcs", fallback_cost=65000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-PVC-AW-VALVE_SOCKET", name_likes=(f"%{pvc_in_clean}%",), fallback_name=f"Fitting PVC Rucika Valve Socket / SDL (AW) {pvc_in}", qty=2 * qty_mult, unit="pcs", fallback_cost=12000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="TIWA-", name_likes=("%Reducer pvc%", f"%{pvc_in_clean}%"), fallback_name=f'Reducer PVC AW {pvc_in} x 1" (Transisi Port)', qty=2 * qty_mult, unit="pcs", fallback_cost=18000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="TIWA-", name_likes=("%Ball valve pvc%", f"%{pvc_in_clean}%"), fallback_name=f"Ball Valve PVC {pvc_in}", qty=max(2, qty_mult + 1), unit="pcs", fallback_cost=95000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="TIWA-", name_likes=("%Air Release Valve%",), fallback_name='Air Release Valve Vacuum Breakers 1 inch', qty=max(2, qty_mult * 2), unit="pcs", fallback_cost=200000.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-RUGLUE", name_likes=("%400%",), fallback_name="RUGlue Lem Pipa & Fitting uPVC Kaleng 400 g", qty=qty_mult, unit="pcs", fallback_cost=61100.0)
    add_catalog_or_fallback("RO_MAIN", "02_PIPA_PVC", "pvc", sku_prefix="RCK-RUTAPE", name_likes=('%1"%',), fallback_name='RUTape PTFE Thread Seal Tape 1"', qty=2 * qty_mult, unit="pcs", fallback_cost=11200.0)

    # 3. PERMEATE PIPING
    notes_lower = str(field.get("notes") or "").lower()
    perm_pref = str(field.get("permeate_material") or "").upper()
    use_ss316_permeate = (
        wetted_mat in ("SS316", "Duplex 2205")
        or perm_pref == "SS316"
        or bool(field.get("require_ss316_permeate"))
        or "ss316" in notes_lower
        or "ss 316" in notes_lower
        or (project.capacity_m3_day >= 50.0 and perm_pref != "PPR")
    )
    if use_ss316_permeate:
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="TIWA-", name_likes=("%Pipa SS316%",), fallback_name=f"Pipa SS316 {perm_in} Sch. 20 (Jalur Permeate)", qty=max(1, qty_mult), unit="pcs", fallback_cost=2200000.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="TIWA-", name_likes=("%Watermur SS316%",), fallback_name=f"Watermur SS316 {perm_in} #150 (Permeate)", qty=3 * qty_mult, unit="pcs", fallback_cost=127000.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="TIWA-", name_likes=("%Tee SS%",), fallback_name=f"Tee Drat Dalam SS316 {perm_in} #150 (Permeate)", qty=2 * qty_mult, unit="pcs", fallback_cost=120000.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="TIWA-", name_likes=("%Elbow Drat Dalam SS316%",), fallback_name=f"Elbow Drat Dalam SS316 {perm_in} (Permeate)", qty=4 * qty_mult, unit="pcs", fallback_cost=80000.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="TIWA-", name_likes=("%Double Nipple SS316%",), fallback_name=f"Double Nipple SS316 {perm_in} (Permeate)", qty=4 * qty_mult, unit="pcs", fallback_cost=80000.0)
        add_row("RO_MAIN", "03_PERMEATE_SS316", "permeate", f"Ball Valve SS316 {perm_in} #1000 (Jalur Permeate)", max(2, qty_mult), "pcs", 195000.0)
    else:
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="RCK-PPR-PN16", cat_lookup="05_MATERIAL_PPR_HPP", name_likes=(f"%{perm_dn}%",), exclude_likes=("%SS316%",), fallback_name=f"Pipa PPR Rucika Kelen Green PN16 {perm_dn} ({perm_in}) x 4M (Permeate)", force_name=f"Pipa PPR Rucika Kelen Green PN16 {perm_dn} ({perm_in}) x 4M (Permeate)", qty=2 * qty_mult, unit="pcs", fallback_cost=150300.0, specs_note="Standar PPR PN16 (klien tidak request SS316)")
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="RCK-PPR-ELBOW_FEMALE", cat_lookup="05_MATERIAL_PPR_HPP", name_likes=(f"%{perm_dn}%",), exclude_likes=("%SS316%",), fallback_name=f"Fitting PPR Rucika Elbow Female 90° {perm_dn} (Permeate)", force_name=f"Fitting PPR Rucika Elbow Female 90° {perm_dn} (Permeate)", qty=4 * qty_mult, unit="pcs", fallback_cost=48600.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="RCK-PPR-REDUCED_TEE", cat_lookup="05_MATERIAL_PPR_HPP", name_likes=(f"%{perm_dn}%",), exclude_likes=("%SS316%",), fallback_name=f"Fitting PPR Rucika Tee {perm_dn} (Permeate)", force_name=f"Fitting PPR Rucika Tee {perm_dn} (Permeate)", qty=2 * qty_mult, unit="pcs", fallback_cost=13200.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="RCK-PPR-MALE_UNION", cat_lookup="05_MATERIAL_PPR_HPP", name_likes=(f"%{perm_dn}%",), exclude_likes=("%SS316%",), fallback_name=f"Fitting PPR Rucika Male Union / Watermur {perm_dn} (Permeate)", force_name=f"Fitting PPR Rucika Male Union / Watermur {perm_dn} (Permeate)", qty=2 * qty_mult, unit="pcs", fallback_cost=203800.0)
        add_catalog_or_fallback("RO_MAIN", "03_PERMEATE_SS316", "permeate", sku_prefix="RCK-PPR-ELBOW_MALE", cat_lookup="05_MATERIAL_PPR_HPP", name_likes=(f"%{perm_dn}%",), exclude_likes=("%SS316%",), fallback_name=f"Fitting PPR Rucika Elbow Male Thread {perm_dn} (Permeate)", force_name=f"Fitting PPR Rucika Elbow Male Thread {perm_dn} (Permeate)", qty=2 * qty_mult, unit="pcs", fallback_cost=58700.0)
        add_row("RO_MAIN", "03_PERMEATE_SS316", "permeate", f"Ball Valve PPR {perm_in} (Jalur Permeate)", 2, "pcs", 145000.0, specs_note="Standar PPR PN16")

    # 5. MATERIAL PPR HPP
    if wetted_mat == "Duplex 2205" or project.system_type == "SWRO":
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Pipa High-Pressure Duplex / SS316 Sch.80 {hpp_in}", max(2, qty_mult), "pcs", 4500000.0, specs_note="High-pressure SWRO line")
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Elbow 90° High-Pressure SS316 / Duplex {hpp_in}", 4 * qty_mult, "pcs", 285000.0)
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Tee & Reducer High-Pressure SS316 / Duplex {hpp_in}", 2 * qty_mult, "pcs", 350000.0)
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", "Coupling Victaulic & Grooving High-Pressure RO", max(2, pv_qty * 2), "pcs", 950000.0)
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Check Valve Spring {wetted_mat} {hpp_in} #1000", max(1, qty_mult - 1), "pcs", 950000.0)
    else:
        ppr_excludes = ("%1/2%", "%1/4%", "%3/4%", "% x %") if hpp_in == '1"' else ("% x %",)
        add_catalog_or_fallback("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", sku_prefix="RCK-PPR-PN20", name_likes=(f"%{hpp_dn}%",), fallback_name=f"Pipa PP-R Rucika Kelen Green PN20 {hpp_dn} ({hpp_in}) x 4M (HPP)", qty=2 * qty_mult, unit="pcs", fallback_cost=262400.0)
        add_catalog_or_fallback("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", sku_prefix="TIWA-", name_likes=("%SDL Watermur PPR%", f"%{hpp_in}%"), exclude_likes=ppr_excludes, fallback_name=f"SDL Watermur PPR {hpp_in} (Male Union HPP)", qty=2 * qty_mult, unit="pcs", fallback_cost=270000.0)
        add_catalog_or_fallback("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", sku_prefix="TIWA-", name_likes=("%SDD Watermur PPR%", f"%{hpp_in}%"), exclude_likes=ppr_excludes, fallback_name=f"SDD Watermur PPR {hpp_in} (Female Union HPP)", qty=2 * qty_mult, unit="pcs", fallback_cost=215100.0)
        add_catalog_or_fallback("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", sku_prefix="TIWA-", name_likes=("%Elbow PPR%", f"%{hpp_in}%"), exclude_likes=ppr_excludes, fallback_name=f"Elbow PPR PN20 {hpp_in}", qty=4 * qty_mult, unit="pcs", fallback_cost=28800.0)
        add_catalog_or_fallback("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", sku_prefix="TIWA-", name_likes=("%Tee PPR%", f"%{hpp_in}%"), exclude_likes=ppr_excludes, fallback_name=f"Tee PPR PN20 {hpp_in}", qty=2 * qty_mult, unit="pcs", fallback_cost=51500.0)
        add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Check Valve Spring {wetted_mat} {hpp_in} (Tusen Klep HPP)", 1, "pcs", 490000.0 if wetted_mat != "SS304" else 350000.0)

    # 6. PRODUCT TANK
    if modules.get("product_tank", True):
        tank_qty = int(field.get("product_tank_qty") or max(1, math.ceil(project.capacity_m3_day / 20.0)))
        tank_item = db.query(MasterItem).filter(MasterItem.standard_name.ilike("%Penguin TD 2000%")).first()
        add_row("RO_MAIN", "06_PRODUCT_TANK", "product_tank", tank_item.standard_name if tank_item else "Tangki Penguin TD 2000 (2000 L)", tank_qty, "pcs", tank_item.unit_cost if tank_item else 6000000.0, master_item=tank_item)
        add_row("RO_MAIN", "06_PRODUCT_TANK", "product_tank", "Floating Switch Custom As SS316", min(3, tank_qty), "pcs", 1800000.0)

    # 8. CARTRIDGE FILTER & OPTIONAL UF SYSTEM
    if modules.get("uf_system"):
        add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "uf", f"Ultrafiltration (UF) Hollow Fiber Module {feed_flow:.1f} m3/h (SDI Reduction)", 1, "set", round(24000000 * scale_factor, -4), specs_note="Diaktifkan otomatis karena SDI > 4.0")
        add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "uf", "Rack, Valve Backwash & Pipa Koneksi UF Pre-Treatment", 1, "lot", round(4000000 * scale_factor, -4))
    if modules.get("cartridge_filter", True):
        if feed_flow >= 5:
            add_catalog_or_fallback("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", sku_prefix="TIWA-", name_likes=("%Cartridge Filter UPVC%",), fallback_name="Cartridge Filter UPVC - M Cartridge 9 x 40 Kapasitas 18 m3/h", qty=2, unit="set", fallback_cost=6900000.0)
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", 'Cartridge Filter Spun PP 40" (5 Micron)', 18, "pcs", 27000.0)
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", 'Cartridge Filter Spun PP 40" (1 Micron)', 18, "pcs", 27000.0)
        else:
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", 'Housing Cartridge Big Blue Transparan 20" (Inlet/Outlet 1")', 2, "pcs", 550000.0)
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", 'Cartridge Filter Spun PP Big Blue 20" (5 Micron)', 4, "pcs", 65000.0)
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", 'Cartridge Filter Spun PP Big Blue 20" (1 Micron)', 4, "pcs", 65000.0)

    # 9. MEMBRANE & HOUSING + SUB-ASSEMBLY EXPANSION
    dia_label = _infer_membrane_diameter_label(membrane_model)
    size_token = "4040" if "4040" in membrane_model else ("4021" if "4021" in membrane_model else ("2521" if "2521" in membrane_model else ("2540" if "2540" in membrane_model else membrane_model.split()[0])))
    mem_brand = str(proj.get("membrane_brand") or "DuPont FilmTec")
    mem_q = (
        db.query(MasterItem)
        .filter(
            MasterItem.category_code == "09_MEMBRANE_HOUSING",
            MasterItem.standard_name.ilike("%Membrane%"),
            ~MasterItem.standard_name.ilike("%Housing%"),
            ~MasterItem.standard_name.ilike("%Spare Part%"),
        )
    )
    brand_tok = "FilmTec" if "filmtec" in mem_brand.lower() or "dupont" in mem_brand.lower() else mem_brand.split()[0]
    series_tok = "SW30" if "sw30" in membrane_model.lower() else ("BW30" if "bw30" in membrane_model.lower() else size_token)
    mem_item = (
        mem_q.filter(MasterItem.standard_name.ilike(f"%{membrane_model}%")).first()
        or mem_q.filter(MasterItem.standard_name.ilike(f"%{brand_tok}%"), MasterItem.standard_name.ilike(f"%{series_tok}%"), MasterItem.standard_name.ilike(f"%{size_token}%")).first()
        or mem_q.filter(MasterItem.standard_name.ilike(f"%{brand_tok}%"), MasterItem.standard_name.ilike(f"%{size_token}%")).first()
        or mem_q.filter(MasterItem.standard_name.ilike(f"%{size_token}%")).first()
    )
    mem_cost = mem_item.unit_cost if mem_item and mem_item.unit_cost > 0 else (3500000.0 if dia_label == "4 inch" else (2500000.0 if dia_label == "2.5 inch" else 8600000.0))
    add_row("RO_MAIN", "09_MEMBRANE_HOUSING", "membrane_housing", f"Membrane {mem_brand} {membrane_model}", membrane_qty, "pcs", mem_cost, shipping_cost=50000.0, master_item=mem_item)

    hsg_base = db.query(MasterItem).filter(MasterItem.category_code == "09_MEMBRANE_HOUSING", MasterItem.standard_name.ilike(f"%{dia_label}%"), ~MasterItem.standard_name.ilike("%Spare Part%"))
    hsg_item = hsg_base.filter(MasterItem.standard_name.ilike(f"%{els_per_pv} Element%"), MasterItem.standard_name.ilike(f"%{pressure_psi} Psi%")).first() or hsg_base.filter(MasterItem.standard_name.ilike(f"%{els_per_pv} Element%")).first() or hsg_base.first()
    if hsg_item:
        hsg_cost, hsg_name = hsg_item.unit_cost, hsg_item.standard_name
    else:
        if dia_label == "4 inch":
            hsg_cost = 4550000.0 if pressure_psi >= 1000 else (775000.0 if els_per_pv <= 1 else (1200000.0 if els_per_pv == 2 else 1500000.0))
        elif dia_label == "2.5 inch":
            hsg_cost = 3300000.0
        else:
            hsg_cost = 12500000.0 if pressure_psi >= 1000 else (6000000.0 if els_per_pv <= 2 else 9500000.0)
        hsg_name = f"Housing Membrane {dia_label} {els_per_pv} Element ({pressure_psi} Psi)"
    add_row("RO_MAIN", "09_MEMBRANE_HOUSING", "membrane_housing", hsg_name, pv_qty, "unit", hsg_cost, shipping_cost=200000.0, master_item=hsg_item)
    add_row("RO_MAIN", "09_MEMBRANE_HOUSING", "membrane_housing", "Packing Peti Kayu & Ongkir Membrane/Housing", 2, "lot", 250000.0, specs_note="Sub-Assembly Logistics")

    # 10. POMPA & MOTOR
    feed_name, feed_cost, feed_kw, feed_basis = _select_pump(db, "FEED", feed_flow, feed_head_m, wetted_mat)
    add_row("RO_MAIN", "10_POMPA_MOTOR", "pump", feed_name, 1, "unit", feed_cost, shipping_cost=200000.0, power_kw=feed_kw, formula_note=feed_basis, specs_note=f"Material {wetted_mat}, Head {feed_head_m:.0f}m")
    hpp_name, hpp_cost, hpp_kw, hpp_basis = _select_pump(db, "HPP", feed_flow, hpp_head_m, wetted_mat)
    add_row("RO_MAIN", "10_POMPA_MOTOR", "pump", hpp_name, 1, "unit", hpp_cost, shipping_cost=150000.0, power_kw=hpp_kw, formula_note=hpp_basis, specs_note=f"Material {wetted_mat}, Target {feed_press_bar:.1f} bar ({hpp_head_m:.1f}m)")

    # 7. PANEL & KABEL (Itemized)
    raw_power = str(field.get("power_supply") or "3ph_380v_1ph_220v")
    power_supply_map = {
        "3ph_380v_1ph_220v": "3-Phase 380V + 1-Phase 220V",
        "3ph_380v": "3-Phase 380V",
        "1ph_220v": "1-Phase 220V",
    }
    power_supply_lbl = power_supply_map.get(raw_power, raw_power)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", f"Box Panel Steel IP55 Powder Coated + Mounting Plate ({power_supply_lbl})", 1, "pcs", 4500000.0 if project.capacity_m3_day >= 50 else 2200000.0)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", "PLC Siemens LOGO! 24RC + Modul Ekspansi I/O + Power Supply 24VDC", 1, "pcs", 4200000.0)
    vfd_kw_tok = f"{hpp_kw:g} kW"
    vfd_item = find_sku(sku_prefix="CNP26-07-A", cat_code="07_KABEL_PANEL", name_likes=(f"%{vfd_kw_tok}%",)) or find_sku(sku_prefix="CNP26-07-A2", cat_code="07_KABEL_PANEL")
    vfd_cost = float(vfd_item.unit_cost) if (vfd_item and vfd_item.unit_cost < 50000000) else (12500000.0 if hpp_kw >= 5.5 else 6229000.0)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", f"Variable Speed Drive (VFD) / Inverter HPP {vfd_kw_tok} ({vfd_item.standard_name if vfd_item else 'Schneider / CNP'})", 1, "pcs", vfd_cost, master_item=vfd_item)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", "Komponen Proteksi Panel Schneider (MCB, Kontaktor, Thermal Overload, Relay Kontrol)", 1, "lot", 8500000.0 if project.capacity_m3_day >= 50 else 2800000.0)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", "Kabel Power NYYHY, Kabel Kontrol NYAF, Selector Switch & Pilot Lamp", 1, "lot", 5500000.0 if project.capacity_m3_day >= 50 else 1500000.0)

    # 11. FRP TANK & MEDIA
    def _find_media_sku(ilike_pat: str) -> MasterItem | None:
        return db.query(MasterItem).filter(MasterItem.category_code == "11_FRP_MEDIA", MasterItem.standard_name.ilike(ilike_pat)).first()

    if modules.get("h2s_aeration"):
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", "Tray Aerator / Degasser Tower H2S (FRP / PVC)", 1, "unit", round(8500000 * scale_factor, -4), specs_note="Diaktifkan karena H2S > 0.05 ppm")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", "Ring Blower Aerasi + Pipa & Diffuser Udara", 1, "set", round(4000000 * scale_factor, -4), power_kw=0.37)

    frp_flt = _select_frp_vessel(db, feed_flow, variant="FILTER")
    media_liters = float((frp_flt.specs_json or {}).get("media_liters") or 200) if frp_flt else 200.0
    is_small_frp = feed_flow <= 2.4
    if modules.get("sand_filter"):
        vlv_flt = _find_media_sku("%F67C%" if is_small_frp else "%RUNXIN F77BS%")
        sand_sku = _find_media_sku("%Silica Sand%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Silica Sand Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_flt.standard_name if vlv_flt else ("Automatic Filter Valve Runxin F67C" if is_small_frp else "RUNXIN F77BS / Automatic Filter Valve"), 1, "unit", vlv_flt.unit_cost if vlv_flt else (1369370.0 if is_small_frp else 4700000.0), master_item=vlv_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", sand_sku.standard_name if sand_sku else "Silica Sand @40kg/bag KDK", max(2, math.ceil(media_liters / 40.0)), "bag", sand_sku.unit_cost if sand_sku else 150000.0, master_item=sand_sku)
    if modules.get("manganese_filter"):
        vlv_flt = _find_media_sku("%F67C%" if is_small_frp else "%RUNXIN F77BS%")
        mn_sku = _find_media_sku("%Manganese Greensand%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Manganese / Ferrolite Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_flt.standard_name if vlv_flt else ("Automatic Filter Valve Runxin F67C" if is_small_frp else "RUNXIN F77BS / Automatic Filter Valve"), 1, "unit", vlv_flt.unit_cost if vlv_flt else (1369370.0 if is_small_frp else 4700000.0), master_item=vlv_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", mn_sku.standard_name if mn_sku else "Manganese Greensand / Ferrolite @25kg/bag", max(1 if is_small_frp else 2, math.ceil(media_liters / 25.0)), "bag", mn_sku.unit_cost if mn_sku else 475000.0, master_item=mn_sku)
    if modules.get("carbon_filter", True):
        vlv_carb = _find_media_sku("%F67C%" if is_small_frp else "%F77B1%")
        carb_sku = _find_media_sku("%Haycarb%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Activated Carbon Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_carb.standard_name if vlv_carb else ("Automatic Carbon Filter Valve Runxin F67C" if is_small_frp else "RUNXIN Automatic Carbon Filter Valve (F77B1)"), 1, "unit", vlv_carb.unit_cost if vlv_carb else (1369370.0 if is_small_frp else 10200000.0), master_item=vlv_carb)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", carb_sku.standard_name if carb_sku else "Activated carbon filter Haycarb @25kg / bag", max(1 if media_liters <= 60 else 3, math.ceil(media_liters / 50.0)), "bag", carb_sku.unit_cost if carb_sku else 980000.0, master_item=carb_sku)
    if modules.get("softener_filter"):
        frp_sft = _select_frp_vessel(db, feed_flow, variant="SOFTENER")
        sft_liters = float((frp_sft.specs_json or {}).get("media_liters") or media_liters) if frp_sft else media_liters
        vlv_sft = _find_media_sku("%Softener Valve%")
        resin_sku = _find_media_sku("%Resin Kation Softener%")
        brine_sku = _find_media_sku("%Brine Tank%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_sft.standard_name if frp_sft else 'FRP 3072 S.M Softener'} (Water Softener Unit)", 1, "unit", frp_sft.unit_cost if frp_sft else 7475000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_sft)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_sft.standard_name if vlv_sft else "RUNXIN Automatic Softener Valve (F63P3 / F79B)", 1, "unit", vlv_sft.unit_cost if vlv_sft else 5200000.0, master_item=vlv_sft)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", resin_sku.standard_name if resin_sku else "Resin Kation Softener (Purolite C100E / Lewatit) @25L/bag", max(2, math.ceil(sft_liters / 25.0)), "bag", resin_sku.unit_cost if resin_sku else 1150000.0, master_item=resin_sku)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", brine_sku.standard_name if brine_sku else "Brine Tank PE 100L + Garam Industri Regenerasi Resin", 1, "set", brine_sku.unit_cost if brine_sku else 1650000.0, master_item=brine_sku)

    # 12. CHEMICAL DOSING (Itemized: Pump + Tangki + Chemical + Tubing/Valve)
    def add_dosing_stream(section: str, label: str, pump_name: str, pump_cost: float, tank_vol_l: int, tank_cost: float, chem_name: str, chem_qty: float, chem_unit: str, chem_cost: float) -> None:
        add_row(section, "12_CHEMICAL_DOSING", "dosing", pump_name, 1, "unit", pump_cost, power_kw=0.02, specs_note=f"Dosing {label}")
        add_row(section, "12_CHEMICAL_DOSING", "dosing", f"Tangki Chemical PE {tank_vol_l} L ({label})", 1, "pcs", tank_cost)
        add_row(section, "12_CHEMICAL_DOSING", "dosing", chem_name, chem_qty, chem_unit, chem_cost)
        add_row(section, "12_CHEMICAL_DOSING", "dosing", f"Selang PE, Foot Valve & Injection Valve Dosing ({label})", 1, "lot", 450000.0)

    small_dose = project.capacity_m3_day <= 20.0
    dose_tank_vol = 100 if small_dose else 250
    dose_tank_cost = 550000.0 if small_dose else 850000.0
    if modules.get("coagulant_dosing"):
        add_dosing_stream("RO_MAIN", "Coagulant PAC", "Dosing Pump ProMinent CNPb 0705 @ 5.2 lph (PAC)", 3800000.0 if small_dose else 8500000.0, dose_tank_vol, dose_tank_cost, "Coagulant PAC (Poly Aluminium Chloride) @25kg/bag", max(1, qty_mult), "bag", 450000.0)
    if modules.get("oxidant_dosing"):
        add_dosing_stream("RO_MAIN", "Oxidant", "Dosing Pump ProMinent CNPb 0705 @ 5.2 lph (Oxidant)", 3800000.0 if small_dose else 8500000.0, dose_tank_vol, dose_tank_cost, "Chemical Oxidant (KMnO4 / NaOCl Industrial Grade)", max(1, qty_mult), "pcs", 650000.0)
    if modules.get("sbs_dechlorination"):
        add_dosing_stream("RO_MAIN", "SBS Dechlorination", "Dosing Pump ProMinent CNPb 0705 @ 5.2 lph (SBS)", 3800000.0 if small_dose else 8500000.0, dose_tank_vol, dose_tank_cost, "Sodium Bisulfite (SBS) Food Grade @25kg/bag", max(1, qty_mult), "bag", 525000.0)
    if modules.get("antiscalant_dosing"):
        add_dosing_stream("RO_MAIN", "Antiscalant RO", "Dosing Pump ProMinent CNPb 0705 PVT200A01001EN @ 5.2 lph (Antiscalant)", 3800000.0 if small_dose else 10800000.0, dose_tank_vol, dose_tank_cost, "Antiscalant RO Food Grade (Kemasan 30 kg/pail)", 1 if small_dose else 2, "pail", 1115550.0)
    if modules.get("chlorine_dosing_pre"):
        add_dosing_stream("RO_MAIN", "Pre-Chlorine", "Dosing Pump ProMinent CNPb 0705 @ 5.2 lph (Pre-Chlorine)", 3800000.0 if small_dose else 10500000.0, dose_tank_vol, dose_tank_cost, "Chlorine / Sodium Hypochlorite (NaOCl 12%) @30kg/jerigen", max(1, qty_mult), "pcs", 450000.0)

    # 13. CIP SYSTEM
    if modules.get("cip_system"):
        add_catalog_or_fallback("RO_MAIN", "13_CIP_SYSTEM", "cip", sku_prefix="TIWA-", name_likes=("%CIP Tank 250%",), fallback_name="CIP Tank 250 L (Profil PE)", qty=1, unit="pcs", fallback_cost=850000.0)
        mat_mult = 1.35 if wetted_mat in ("SS316", "Duplex 2205") else 1.0
        shared_feed_cip = feed_flow <= 1.5 and not bool(field.get("dedicated_cip_pump", False))
        if shared_feed_cip:
            add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Manifold Ball Valve Isolasi CIP (Shared Feed Pump, {pvc_in})", 3, "pcs", 95000.0, specs_note="CIP memanfaatkan Feed Pump eksisting (kapasitas <= 1.5 m3/h)")
        elif dia_label in ("4 inch", "2.5 inch") or feed_flow <= 2.5:
            add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Pompa CIP CNP CHLF 4-30 Cap. 4 m3/h ({wetted_mat})", 1, "unit", round(7102000.0 * mat_mult, 2), power_kw=0.55)
        else:
            add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Pompa CIP CHLF 12-50 Cap. 10 m3/h ({wetted_mat})", 1, "unit", round(13975000.0 * mat_mult, 2), power_kw=2.4)
        add_catalog_or_fallback("RO_MAIN", "13_CIP_SYSTEM", "cip", sku_prefix="RCK-PIPE-STD-AW", cat_lookup="02_PIPA_PVC", name_likes=(f"%{pvc_dn}%", "%4M%"), fallback_name=f"Pipa PVC AW {pvc_in} x 4M (Jalur CIP)", qty=2, unit="pcs", fallback_cost=78000.0, force_name=f"Pipa PVC Rucika AW {pvc_dn} ({pvc_in}) x 4M (Jalur CIP)")
        add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Elbow & Tee PVC AW {pvc_in} (Jalur CIP)", 8, "pcs", 15000.0)
        add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Watermur & Ball Valve PVC AW {pvc_in} (Jalur CIP)", 6, "pcs", 75000.0)

    def _add_uv_package(section: str, suffix: str = "") -> None:
        permeate_m3h = round(float(project.capacity_m3_day or 0.0) / max(op_hours_rule, 1.0), 2)
        if permeate_m3h <= 1.5:
            add_row(section, "14_UV_STERILIZER", "uv", f"UV Sterilizer 6-12 GPM (1.5 - 2.7 m3/h) SS304{suffix}", 1, "pcs", 4500000.0, power_kw=0.04, specs_note=f"Sizing proporsional permeate {permeate_m3h:.2f} m3/h")
        elif permeate_m3h <= 4.0:
            add_row(section, "14_UV_STERILIZER", "uv", f"UV Sterilizer 18-24 GPM (4.0 - 5.4 m3/h) SS304{suffix}", 1, "pcs", 9500000.0, power_kw=0.08, specs_note=f"Sizing proporsional permeate {permeate_m3h:.2f} m3/h")
        else:
            add_catalog_or_fallback(section, "14_UV_STERILIZER", "uv", sku_prefix="TIWA-", name_likes=("%VP 950%",), fallback_name=f"UV Viqua/Pro VP 950 Kapasitas 34 GPM{suffix}", qty=1, unit="pcs", fallback_cost=20500000.0, power_kw=0.12)
            add_catalog_or_fallback(section, "14_UV_STERILIZER", "uv", sku_prefix="TIWA-", name_likes=("%Stabilizer Matsuyama%",), fallback_name=f"Stabilizer Matsuyama 1000 Watt 1 KVA Stavolt{suffix}", qty=1, unit="pcs", fallback_cost=800000.0)
            add_row(section, "14_UV_STERILIZER", "uv", f"Ongkir UV & Material Koneksi Instalasi{suffix}", 1, "lot", 1000000.0)

    # 14. UV STERILIZER (bertingkat sesuai kapasitas permeate)
    if modules.get("uv_sterilizer") and not field.get("include_distribution_system"):
        _add_uv_package("RO_MAIN")

    # 15. INSTRUMENT & VALVE
    add_catalog_or_fallback("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", sku_prefix="TIWA-", name_likes=("%Danfoss KP5%",), fallback_name="Pressure Switch 0-25 bar (Danfoss KP5)", qty=1, unit="pcs", fallback_cost=750000.0)
    add_catalog_or_fallback("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", sku_prefix="TIWA-", name_likes=("%KP1%",), fallback_name="Pressure Switch 0-10 bar (Danfoss KP1)", qty=1, unit="pcs", fallback_cost=550000.0)
    mot_pref = "VLV-MOT304" if wetted_mat == "SS304" else "VLV-MOT316"
    mot_size_pat = "%G1 %" if feed_flow <= 5.5 else "%G1-1/2%"
    mot_vlv = find_sku(sku_prefix=mot_pref, cat_code="15_INSTRUMENT_VALVE", name_likes=(mot_size_pat,))
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", mot_vlv.standard_name if mot_vlv else f"Motorized Ball Valve {wetted_mat} Q911F-16P ({hpp_in})", 2, "pcs", float(mot_vlv.unit_cost) if mot_vlv else (1800000.0 if wetted_mat == "SS304" else 1950000.0), master_item=mot_vlv)
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", f"Pressure Relief Valve (PRV) / Safety Valve {wetted_mat}", 1, "pcs", 1850000.0 if wetted_mat == "SS304" else 2650000.0)
    nv_mat = "SS316 / Duplex 2205" if (wetted_mat == "Duplex 2205" or project.system_type == "SWRO") else "SS316"
    nv_cost = 1950000.0 if project.system_type == "SWRO" else 850000.0
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", f"Needle Valve / Concentrate Control Valve {nv_mat} {hpp_in}", 1, "pcs", nv_cost, specs_note="Wajib untuk throttling tekanan & recovery RO")
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", "In-line TDS Monitor (Permeate & Raw Water)", 1, "unit", 1450000.0)
    add_catalog_or_fallback("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", sku_prefix="TIWA-", name_likes=("%Pressure gauge 0-25%",), fallback_name="Pressure Gauge 0-25 bar SS316 Liquid Filled (HPP)", qty=1, unit="pcs", fallback_cost=215000.0)
    active_frp_count = sum(1 for k in ("sand_filter", "manganese_filter", "carbon_filter", "softener_filter") if modules.get(k))
    pg_lp_qty = max(4, 2 + active_frp_count)
    add_catalog_or_fallback("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", sku_prefix="TIWA-", name_likes=("%Pressure gauge 0-10%",), fallback_name="Pressure Gauge 0-10 bar SS316 Liquid Filled (Pre-Treatment)", qty=pg_lp_qty, unit="pcs", fallback_cost=215000.0)
    add_catalog_or_fallback("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", sku_prefix="TIWA-", name_likes=("%Flow Meter LZS%",), fallback_name="Flow Meter LZS Panel (Permeate)", qty=1, unit="pcs", fallback_cost=350000.0, force_name="Flow Meter LZS (Permeate)")
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", "Flow Meter LZS (Concentrate / Reject)", 1, "pcs", 350000.0)

    # 16. CAT, BIAYA LAIN, OZONE, TENAGA KERJA
    skid_material = str(field.get("skid_material") or "SS304").upper()
    if skid_material == "CARBON_STEEL":
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "cat_jotun", sku_prefix="TIWA-", name_likes=("%Jotamastic 80%",), fallback_name="Cat Jotamastic 80 (Primer) (Packing 4.6 L/set)", qty=1, unit="set", fallback_cost=487600.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "cat_jotun", sku_prefix="TIWA-", name_likes=("%Thinner 17%",), fallback_name="Thinner 17 (Packing 5 L)", qty=1, unit="pcs", fallback_cost=237500.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "cat_jotun", sku_prefix="TIWA-", name_likes=("%Hardtop XP%",), fallback_name="Cat Top Coat - Hardtop XP RAL 9006 (Packing 4.05 L/set)", qty=1, unit="set", fallback_cost=700650.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "cat_jotun", sku_prefix="TIWA-", name_likes=("%Thinner 10%",), fallback_name="Thinner 10 (Packing 5 L)", qty=1, unit="pcs", fallback_cost=300000.0)
    add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "biaya_lain", sku_prefix="TIWA-", name_likes=("%Asuransi Pengiriman%",), fallback_name="Asuransi Pengiriman (Perkiraan)", qty=1, unit="lot", fallback_cost=1000000.0)
    add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "biaya_lain", sku_prefix="TIWA-", name_likes=("%Transportasi%",), fallback_name="Transportasi Unit & Handling", qty=1, unit="lot", fallback_cost=1000000.0)
    if modules.get("ozone_generator"):
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", sku_prefix="TIWA-", name_likes=("%Ozone Generator%",), fallback_name="Ozone Generator 10g/h", qty=1, unit="pcs", fallback_cost=6000000.0, power_kw=0.15)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", sku_prefix="TIWA-", name_likes=("%Electrical Ozone%",), fallback_name="Electrical Ozone - Kabel NYYHY 3x2.5mm, Junction Box, Kontaktor, MCB", qty=1, unit="pcs", fallback_cost=3000000.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", sku_prefix="TIWA-", name_likes=("%Venturi%",), fallback_name='Venturi Injector 1" (SS316)', qty=1, unit="pcs", fallback_cost=6000000.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", sku_prefix="TIWA-", name_likes=("%Selang Supply Ozone%",), fallback_name="Selang Supply Ozone - Selang Teflon 8mm x 10mm / PTFE Tubing", qty=1, unit="pcs", fallback_cost=2000000.0)
        add_catalog_or_fallback("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", sku_prefix="TIWA-", name_likes=("%Material Instalasi Ozone%",), fallback_name="Material Instalasi Ozone - SS316", qty=1, unit="pcs", fallback_cost=6500000.0)

    ws_days = int(field.get("workshop_days") or max(10, round(18 * scale_factor)))
    field_days = int(field.get("field_days") or max(10, round(24 * scale_factor)))
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "labor_workshop", f"Pekerjaan di workshop {ws_days} hari x 3 orang", ws_days, "hari", 600000.0, formula_note="Standar TiWA: Rp 200rb x 3 teknisi/hari")
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "labor_field", f"Installasi di lapangan {field_days} hari x 5 orang", field_days, "hari", 1250000.0, formula_note="Standar TiWA: Rp 250rb x 5 teknisi/hari")

    # OPTIONAL DISTRIBUTION SYSTEM
    if field.get("include_distribution_system"):
        add_catalog_or_fallback("DISTRIBUTION", "01_SKID", "skid", sku_prefix="TIWA-", name_likes=("%Support Pompa Distribusi%",), fallback_name="Support Pompa Distribusi Stainless Steel", qty=1, unit="pcs", fallback_cost=3500000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Pressure Tank 200 L Global Pressure Tanks C2B-200LV", 1, "pcs", 14500000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", 'Instalasi Header & Konektor Pressure Tank 1" ke 1 1/4"', 1, "lot", 4000000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", 'Pipa SS316 Distribusi 2" Sch. 20', max(2, round(3 * scale_factor)), "pcs", 4500000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Tee, Elbow & Reducer Drat Dalam SS316 Distribusi", max(10, round(25 * scale_factor)), "pcs", 160000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Watermur & Double Nipple Drat Dalam SS316 Distribusi", max(12, round(30 * scale_factor)), "pcs", 140000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", 'Ball Valve SS316 2" #1000 (Jalur Distribusi)', max(2, round(6 * scale_factor)), "pcs", 380000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", 'Check Valve Spring SS316 2" #1000 (Tusen Klep Distribusi)', 2, "pcs", 490000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Pressure Switch Danfoss KP1 (Kontrol Pompa Distribusi)", 1, "pcs", 750000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Pressure Gauge 0-10 Bar SS316 WIKA (Distribusi)", 1, "pcs", 950000.0)

        vfd_dist_qty = 2 if project.capacity_m3_day >= 50 else 1
        add_row("DISTRIBUTION", "07_KABEL_PANEL", "panel", "Box Panel Distribusi & Kontaktor Running Bergantian", 1, "pcs", 12000000.0 if project.capacity_m3_day >= 50 else 6500000.0)
        add_row("DISTRIBUTION", "07_KABEL_PANEL", "panel", "Inverter / VFD Pompa Distribusi 2.2 kW", vfd_dist_qty, "pcs", 6618000.0)
        add_row("DISTRIBUTION", "07_KABEL_PANEL", "panel", "Kabel Power, Kabel Sensor Level & Aksesoris Panel Distribusi", 1, "lot", 9500000.0 if project.capacity_m3_day >= 50 else 4500000.0)
        add_row("DISTRIBUTION", "10_POMPA_MOTOR", "pump", "Distribution Pump CHLF 8-50 8m3/h @ 45m 2.2kW SS316 (Jockey)", 2, "unit", 15592500.0, shipping_cost=150000.0, power_kw=2.2)
        if modules.get("post_chlorine_dosing"):
            add_dosing_stream("DISTRIBUTION", "Post-Chlorine Distribusi", "Dosing Pump ProMinent Chlorine (Jalur Distribusi)", 10500000.0, 250, 850000.0, "Chlorine / NaOCl Food Grade @30kg/jerigen (Distribusi)", 2, "pcs", 450000.0)
        if modules.get("uv_sterilizer"):
            _add_uv_package("DISTRIBUTION", " (Distribusi)")
        add_row("DISTRIBUTION", "16_CAT_OZONE_LAIN_LABOR", "labor_workshop", "Pekerjaan di workshop Distribusi 7 hari x 3 orang", 7, "hari", 600000.0, formula_note="Standar TiWA: Rp 200rb x 3 teknisi/hari")
        add_row("DISTRIBUTION", "16_CAT_OZONE_LAIN_LABOR", "labor_field", "Installasi di lapangan Distribusi 14 hari x 4 orang", 14, "hari", 1000000.0, formula_note="Standar TiWA: Rp 250rb x 4 teknisi/hari")

    for r in rows:
        db.add(r)
    db.flush()
    summary = calculate_project_summary(project, rows)
    summary["engineering_warnings"] = rule_eval["engineering_warnings"]
    summary["missing_critical_params"] = rule_eval["missing_critical_params"]
    summary["hydraulic_sizing"] = rule_eval["hydraulic_sizing"]
    summary["wetted_material"] = wetted_mat
    summary["design_basis"] = {**(rule_eval.get("design_basis") or {}), "planner_mode": "DETERMINISTIC"}
    project.summary_json = summary
    project.risk_tier = summary.get("risk_tier", "MEDIUM")
    return rows


def generate_recommended_bom(
    db: Session,
    project: Project,
    *,
    force_reevaluate_modules: bool = False,
) -> list[ProjectBomItem]:
    """Synchronous entry point (used by tests & deterministic fallback)."""
    return generate_recommended_bom_deterministic(
        db,
        project,
        force_reevaluate_modules=force_reevaluate_modules,
    )


async def generate_recommended_bom_hybrid(
    db: Session,
    project: Project,
    *,
    force_reevaluate_modules: bool = False,
) -> list[ProjectBomItem]:
    """Hybrid entry point: Decision Model + LLM Planner with safe deterministic fallback."""
    from app.services.bom_planner_llm import run_hybrid_bom_planner

    lab = project.lab_params_json or {}
    proj = dict(project.projection_params_json or {})
    proj["system_type"] = project.system_type
    field = project.field_notes_json or {}
    rule_eval = evaluate_process_rules(lab, proj, field)

    hybrid_res = await run_hybrid_bom_planner(
        db,
        project,
        rule_eval=rule_eval,
        force_reevaluate_modules=force_reevaluate_modules,
    )
    if hybrid_res is None:
        return generate_recommended_bom_deterministic(
            db,
            project,
            force_reevaluate_modules=force_reevaluate_modules,
        )

    rows, meta = hybrid_res
    project.active_modules_json = meta["final_modules"]
    for row in rows:
        db.add(row)
    db.flush()
    db.refresh(project)

    summary = calculate_project_summary(project, rows)
    summary["design_basis"] = {
        **(rule_eval.get("design_basis") or {}),
        "planner_mode": meta["planner_mode"],
        "self_correction_attempts": meta["self_correction_attempts"],
        "engineering_summary": meta["engineering_summary"],
        "decision_model_scores": meta["decision_model_scores"],
    }
    project.summary_json = summary
    project.risk_tier = summary.get("risk_tier", "MEDIUM")
    return rows


_MODULE_TO_BOM_MATCHERS: dict[str, tuple[str, tuple[str, ...]]] = {
    "sand_filter": ("11_FRP_MEDIA", ("silica", "sand")),
    "manganese_filter": ("11_FRP_MEDIA", ("manganese", "ferrolite")),
    "carbon_filter": ("11_FRP_MEDIA", ("carbon", "haycarb")),
    "softener_filter": ("11_FRP_MEDIA", ("softener", "resin", "brine")),
    "h2s_aeration": ("11_FRP_MEDIA", ("aerator", "degasser", "aerasi")),
    "coagulant_dosing": ("12_CHEMICAL_DOSING", ("coagulant", "pac")),
    "oxidant_dosing": ("12_CHEMICAL_DOSING", ("oxidant", "kmno4")),
    "sbs_dechlorination": ("12_CHEMICAL_DOSING", ("sbs", "bisulfite")),
    "antiscalant_dosing": ("12_CHEMICAL_DOSING", ("antiscalant",)),
    "chlorine_dosing_pre": ("12_CHEMICAL_DOSING", ("pre-chlorine", "hypochlorite", "naocl")),
    "cip_system": ("13_CIP_SYSTEM", ()),
    "uv_sterilizer": ("14_UV_STERILIZER", ()),
    "ozone_generator": ("16_CAT_OZONE_LAIN_LABOR", ("ozone", "venturi")),
    "product_tank": ("06_PRODUCT_TANK", ()),
    "uf_system": ("08_HOUSING_CARTRIDGE", ("ultrafiltration", "uf ")),
}


_MODULE_DEFAULT_INSERT: dict[str, tuple[str, str, str, float, str, float]] = {
    "manganese_filter": ("11_FRP_MEDIA", "frp_media", "Manganese Greensand / Ferrolite + FRP Tank (Auto Valve)", 1.0, "set", 6500000.0),
    "softener_filter": ("11_FRP_MEDIA", "frp_media", "Water Softener Cation Resin + Brine Tank + FRP", 1.0, "set", 7500000.0),
    "h2s_aeration": ("11_FRP_MEDIA", "frp_media", "Aerator / Degasser Tray H2S", 1.0, "unit", 4500000.0),
    "coagulant_dosing": ("12_CHEMICAL_DOSING", "dosing", "Coagulant PAC Dosing Pump + Tangki 100L", 1.0, "set", 4200000.0),
    "oxidant_dosing": ("12_CHEMICAL_DOSING", "dosing", "Oxidant Dosing Pump + Tangki 100L", 1.0, "set", 4200000.0),
    "sbs_dechlorination": ("12_CHEMICAL_DOSING", "dosing", "SBS Dechlorination Dosing Pump + Tangki 100L", 1.0, "set", 4200000.0),
    "antiscalant_dosing": ("12_CHEMICAL_DOSING", "dosing", "Antiscalant Dosing Pump + Tangki 100L", 1.0, "set", 4200000.0),
    "chlorine_dosing_pre": ("12_CHEMICAL_DOSING", "dosing", "Pre-Chlorine NaOCl Dosing Pump + Tangki 100L", 1.0, "set", 4200000.0),
    "cip_system": ("13_CIP_SYSTEM", "cip", "CIP Tank 250 L + Manifold Isolasi CIP", 1.0, "set", 2500000.0),
    "uv_sterilizer": ("14_UV_STERILIZER", "uv", "UV Sterilizer SS304", 1.0, "unit", 4500000.0),
    "ozone_generator": ("16_CAT_OZONE_LAIN_LABOR", "ozone", "Ozone Generator + Venturi Injector", 1.0, "set", 12500000.0),
    "product_tank": ("06_PRODUCT_TANK", "product_tank", "Tangki Produk PE + Level Switch", 1.0, "unit", 3500000.0),
    "uf_system": ("08_HOUSING_CARTRIDGE", "uf", "Ultrafiltration (UF) Module Set", 1.0, "set", 9500000.0),
}


def sync_bom_with_active_modules(
    db: Session,
    project: Project,
    old_modules: dict[str, Any],
    new_modules: dict[str, Any],
) -> None:
    """Sync ProjectBomItem.is_active whenever PFD module toggles change."""
    next_order = max((b.sort_order for b in project.bom_items), default=0) + 1
    for mod_key, (cat_code, keywords) in _MODULE_TO_BOM_MATCHERS.items():
        old_val = bool(old_modules.get(mod_key, False))
        new_val = bool(new_modules.get(mod_key, False))
        if old_val == new_val:
            continue
        matched = [
            it for it in project.bom_items
            if it.section_type == "RO_MAIN"
            and it.category_code == cat_code
            and (not keywords or any(kw in (it.item_name or "").lower() for kw in keywords))
        ]
        if matched:
            for it in matched:
                it.is_active = new_val
        elif new_val and mod_key in _MODULE_DEFAULT_INSERT:
            c_code, c_sub, d_name, d_qty, d_unit, d_cost = _MODULE_DEFAULT_INSERT[mod_key]
            new_row = ProjectBomItem(
                project_id=project.id,
                section_type="RO_MAIN",
                category_code=c_code,
                category_name=CATEGORY_NAME_MAP.get(c_code, c_code),
                subgroup=c_sub,
                sort_order=next_order,
                item_name=d_name,
                qty=d_qty,
                unit=d_unit,
                unit_cost=d_cost,
                shipping_cost=0.0,
                price_status="ESTIMATE",
                is_active=True,
                specs_note="Ditambahkan otomatis dari toggle PFD (verifikasi harga/spesifikasi)",
            )
            next_order += 1
            db.add(new_row)
    db.flush()
