from __future__ import annotations

import math
from typing import Any

from sqlalchemy.orm import Session

from app.constants import CATEGORY_NAME_MAP, DEFAULT_ACTIVE_MODULES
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
    m = re.search(r"FRP\s+(\d{2})", frp_label)
    dia_in = int(m.group(1)) if m else 24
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

    if (turbidity is not None and float(turbidity) > 10.0) or source_water == "SURFACE":
        modules["coagulant_dosing"] = True
        modules["sand_filter"] = True
        reasons.append(f"Turbidity {turbidity or '>10'} NTU / Air Permukaan -> Coagulant PAC Dosing + Silica Sand Filter diaktifkan.")
    elif turbidity is None or float(turbidity) >= 0.5:
        modules["sand_filter"] = True
        if turbidity is not None and float(turbidity) > 1.0:
            reasons.append(f"Turbidity {turbidity} NTU (> 1 NTU) -> Silica Sand Filter diaktifkan.")
        else:
            reasons.append("Silica Sand Filter diaktifkan sebagai pre-treatment standar RO untuk proteksi partikel tersuspensi.")
    else:
        modules["sand_filter"] = False

    if (sdi is not None and float(sdi) > 4.0):
        modules["uf_system"] = True
        reasons.append(f"SDI {sdi} (> 4.0 batas aman membran RO) -> Ultrafiltration (UF) Pre-Treatment diaktifkan.")

    if h2s is not None and float(h2s) > 0.05:
        modules["h2s_aeration"] = True
        reasons.append(f"H2S {h2s} ppm (> 0.05 ppm) -> Aerasi / Degasser Tray H2S diaktifkan.")

    if (iron is not None and float(iron) > 0.05) or (manganese is not None and float(manganese) > 0.05):
        modules["oxidant_dosing"] = True
        modules["manganese_filter"] = True
        reasons.append(
            f"Fe={iron or 0} ppm / Mn={manganese or 0} ppm (> 0.05 ppm batas fouling membran RO) -> Oxidant Dosing + Manganese Greensand / Ferrolite diaktifkan."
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
        reasons.append(f"TDS {raw_tds:.0f} ppm (< 3000) & Klorida aman -> Pompa utama menggunakan SS304 (Permeate tetap SS316).")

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
        "sand_filter": {"type": "noul", "instructions": "Should Silica Sand Filter be activated because Turbidity > 1 NTU?"},
        "softener_filter": {"type": "noul", "instructions": "Should Cation Resin Water Softener FRP be activated because Hardness >= 150 ppm CaCO3?"},
        "manganese_filter": {"type": "noul", "instructions": "Should Manganese filter + oxidant be activated because Fe > 0.05 ppm or Mn > 0.05 ppm?"},
    }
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
    """Select Feed or HPP pump matching Q >= flow_m3h, H >= head_m, hydraulic shaft kW, and material."""
    mat_factor = 1.85 if material == "Duplex 2205" else (1.35 if material == "SS316" else 1.0)
    shaft_kw = round((flow_m3h * (head_m / 10.2)) / (36.0 * 0.78), 2)

    if pump_role == "FEED":
        if flow_m3h <= 2.5:
            base_name = f"Feed Pump CNP CHLF 2-40 (2 m3/h @ 32m, 0.55kW, {material})"
            base_cost = 4200000.0
            kw = 0.55
        elif flow_m3h <= 5.5:
            base_name = f"Feed Pump CNP CHLF 4-50 (4 m3/h @ 40m, 1.1kW, {material})"
            base_cost = 6800000.0
            kw = 1.1
        else:
            base_name = f"CHLF 12-50 Cap. 10 m3/h head 43m 2.4 kw {material}"
            base_cost = 13975000.0
            kw = 2.4
        base_cost = round(base_cost * mat_factor, 2)
        basis_note = f"Q={flow_m3h:.1f} m3/h @ H={head_m:.0f}m (Shaft {shaft_kw:.2f}kW -> Motor {kw:.2f}kW, {material})"
        return base_name, base_cost, kw, basis_note

    # High-Pressure Pump (hydraulic kW + safety factor)
    if flow_m3h <= 2.5 and head_m <= 105 and shaft_kw * 1.15 <= 1.1:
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
    basis_note = f"Q={flow_m3h:.1f} m3/h @ H={head_m:.1f}m (Shaft {shaft_kw:.2f}kW -> Motor {kw:.1f}kW, {material})"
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


def generate_recommended_bom(db: Session, project: Project) -> list[ProjectBomItem]:
    """Build 16-category BoM combining Rule Engine, Hydraulic Sizing, Catalog Lookup & Safety Instruments."""
    lab = project.lab_params_json or {}
    proj = dict(project.projection_params_json or {})
    proj["system_type"] = project.system_type
    field = project.field_notes_json or {}

    rule_eval = evaluate_process_rules(lab, proj, field)
    modules = project.active_modules_json or rule_eval["active_modules"]
    project.active_modules_json = modules
    wetted_mat = rule_eval["wetted_material"]

    feed_flow = float(proj.get("feed_flow_m3h") or max(project.capacity_m3_day / 12.0, 1.0))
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

    # 1. SKID
    add_row("RO_MAIN", "01_SKID", "skid", f"Skid Frame SS304 Hollow 50x50 + Siku + UNP (Scale {project.capacity_m3_day:.0f} CMD)", 1, "lot", round(9500000 * scale_factor, -4), specs_note="Baseline struktur sesuai kapasitas")

    # 2. PIPA PVC
    add_row("RO_MAIN", "02_PIPA_PVC", "pvc", f"Paket Pipa, Fitting & Valve PVC AW Pre-Treatment (Flow {feed_flow:.1f} m3/h)", 1, "lot", round(14000000 * scale_factor, -4))

    # 3. PERMEATE PIPING (PPR default for low-TDS compact RO unless SS316 required/requested)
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
        add_row("RO_MAIN", "03_PERMEATE_SS316", "permeate", "Paket Pipa, Watermur, Tee, Valve & Bubut Jalur Permeate SS316", 1, "lot", round(45000000 * scale_factor, -4))
    else:
        add_row("RO_MAIN", "03_PERMEATE_SS316", "permeate", "Paket Pipa, Fitting & Valve PPR PN16 Jalur Permeate", 1, "lot", round(8000000 * scale_factor, -4), specs_note="Standar PPR (klien tidak request SS316)")

    # 5. MATERIAL PPR HPP
    add_row("RO_MAIN", "05_MATERIAL_PPR_HPP", "ppr_hpp", f"Paket Pipa High-Pressure ({'Super Duplex / SS316 Sch80' if wetted_mat == 'Duplex 2205' else 'PPR PN20 / SS316'}) & Check Valve", 1, "lot", round((28000000 if wetted_mat == "Duplex 2205" else 16000000) * scale_factor, -4))

    # 6. PRODUCT TANK
    if modules.get("product_tank", True):
        tank_qty = int(field.get("product_tank_qty") or max(1, math.ceil(project.capacity_m3_day / 20.0)))
        tank_item = db.query(MasterItem).filter(MasterItem.standard_name.ilike("%Penguin TD 2000%")).first()
        add_row("RO_MAIN", "06_PRODUCT_TANK", "product_tank", tank_item.standard_name if tank_item else "Tangki Penguin TD 2000 (2000 L)", tank_qty, "pcs", tank_item.unit_cost if tank_item else 6000000.0, master_item=tank_item)
        add_row("RO_MAIN", "06_PRODUCT_TANK", "product_tank", "Floating Switch Custom As SS316", min(3, tank_qty), "pcs", 1800000.0)

    # 7. PANEL & KABEL
    panel_cost = 40000000.0 if project.capacity_m3_day >= 50 else (22000000.0 if project.capacity_m3_day >= 20 else 10500000.0)
    add_row("RO_MAIN", "07_KABEL_PANEL", "panel", f"PANEL RO: PLC Siemens LOGO!, Schneider Parts, VFD & Sensor ({field.get('power_supply', '3ph_380v')})", 1, "set", panel_cost)

    # 8. CARTRIDGE FILTER & OPTIONAL UF SYSTEM
    if modules.get("uf_system"):
        add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "uf", f"Ultrafiltration (UF) Hollow Fiber Skid {feed_flow:.1f} m3/h (SDI Reduction)", 1, "set", round(28000000 * scale_factor, -4), power_kw=0.0, specs_note="Diaktifkan otomatis karena SDI > 4.0")
    if modules.get("cartridge_filter", True):
        if feed_flow >= 5:
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", "Cartridge Filter UPVC - M Cartridge 9 x 40 Kapasitas 18 m3/h", 2, "set", 6900000.0)
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", "Cartridge Filter Spun PP 40\" (5 Micron & 1 Micron)", 36, "pcs", 27000.0)
        else:
            add_row("RO_MAIN", "08_HOUSING_CARTRIDGE", "cartridge", "Housing Cartridge Big Blue 20\" + Spun PP 5u & 1u", 2, "set", 1350000.0)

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
        or mem_q.filter(
            MasterItem.standard_name.ilike(f"%{brand_tok}%"),
            MasterItem.standard_name.ilike(f"%{series_tok}%"),
            MasterItem.standard_name.ilike(f"%{size_token}%"),
        ).first()
        or mem_q.filter(
            MasterItem.standard_name.ilike(f"%{brand_tok}%"),
            MasterItem.standard_name.ilike(f"%{size_token}%"),
        ).first()
        or mem_q.filter(MasterItem.standard_name.ilike(f"%{size_token}%")).first()
    )
    mem_cost = mem_item.unit_cost if mem_item and mem_item.unit_cost > 0 else (3500000.0 if dia_label == "4 inch" else (2500000.0 if dia_label == "2.5 inch" else 8600000.0))
    add_row("RO_MAIN", "09_MEMBRANE_HOUSING", "membrane_housing", f"Membrane {mem_brand} {membrane_model}", membrane_qty, "pcs", mem_cost, shipping_cost=50000.0, master_item=mem_item)

    hsg_base = (
        db.query(MasterItem)
        .filter(
            MasterItem.category_code == "09_MEMBRANE_HOUSING",
            MasterItem.standard_name.ilike(f"%{dia_label}%"),
            ~MasterItem.standard_name.ilike("%Spare Part%"),
        )
    )
    hsg_item = (
        hsg_base.filter(
            MasterItem.standard_name.ilike(f"%{els_per_pv} Element%"),
            MasterItem.standard_name.ilike(f"%{pressure_psi} Psi%"),
        ).first()
        or hsg_base.filter(MasterItem.standard_name.ilike(f"%{els_per_pv} Element%")).first()
        or hsg_base.first()
    )
    if hsg_item:
        hsg_cost = hsg_item.unit_cost
        hsg_name = hsg_item.standard_name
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

    # 10. POMPA & MOTOR (Feed & HPP separated cleanly)
    feed_name, feed_cost, feed_kw, feed_basis = _select_pump(db, "FEED", feed_flow, feed_head_m, wetted_mat)
    add_row("RO_MAIN", "10_POMPA_MOTOR", "pump", feed_name, 1, "unit", feed_cost, shipping_cost=200000.0, power_kw=feed_kw, formula_note=feed_basis, specs_note=f"Material {wetted_mat}, Head {feed_head_m:.0f}m")

    hpp_name, hpp_cost, hpp_kw, hpp_basis = _select_pump(db, "HPP", feed_flow, hpp_head_m, wetted_mat)
    add_row("RO_MAIN", "10_POMPA_MOTOR", "pump", hpp_name, 1, "unit", hpp_cost, shipping_cost=150000.0, power_kw=hpp_kw, formula_note=hpp_basis, specs_note=f"Material {wetted_mat}, Target {feed_press_bar:.1f} bar ({hpp_head_m:.1f}m)")

    # 11. FRP TANK & MEDIA (Pretreatment Filter Vessel + Media + Control Valve + H2S Aeration)
    def _find_media_sku(ilike_pat: str) -> MasterItem | None:
        return (
            db.query(MasterItem)
            .filter(MasterItem.category_code == "11_FRP_MEDIA", MasterItem.standard_name.ilike(ilike_pat))
            .first()
        )

    if modules.get("h2s_aeration"):
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", "Paket Tray Aerator / Degasser H2S + Blower Aerasi", 1, "set", round(12500000 * scale_factor, -4), power_kw=0.37, specs_note="Diaktifkan karena H2S > 0.05 ppm")

    frp_flt = _select_frp_vessel(db, feed_flow, variant="FILTER")
    media_liters = float((frp_flt.specs_json or {}).get("media_liters") or 200) if frp_flt else 200.0
    is_small_frp = feed_flow <= 2.4
    if modules.get("sand_filter"):
        vlv_flt = _find_media_sku("%F67C%" if is_small_frp else "%RUNXIN F77BS%")
        sand_sku = _find_media_sku("%Silica Sand%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Silica Sand Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_flt.standard_name if vlv_flt else ("Automatic Filter Valve Runxin F67C" if is_small_frp else "RUNXIN F77BS / Automatic Filter Valve"), 1, "unit", vlv_flt.unit_cost if vlv_flt else (1369370.0 if is_small_frp else 4700000.0), master_item=vlv_flt)
        sand_bags = max(2, math.ceil(media_liters / 40.0))
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", sand_sku.standard_name if sand_sku else "Silica Sand @40kg/bag KDK", sand_bags, "bag", sand_sku.unit_cost if sand_sku else 150000.0, master_item=sand_sku)
    if modules.get("manganese_filter"):
        vlv_flt = _find_media_sku("%F67C%" if is_small_frp else "%RUNXIN F77BS%")
        mn_sku = _find_media_sku("%Manganese Greensand%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Manganese / Ferrolite Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_flt.standard_name if vlv_flt else ("Automatic Filter Valve Runxin F67C" if is_small_frp else "RUNXIN F77BS / Automatic Filter Valve"), 1, "unit", vlv_flt.unit_cost if vlv_flt else (1369370.0 if is_small_frp else 4700000.0), master_item=vlv_flt)
        mn_bags = max(1 if is_small_frp else 2, math.ceil(media_liters / 25.0))
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", mn_sku.standard_name if mn_sku else "Manganese Greensand / Ferrolite @25kg/bag", mn_bags, "bag", mn_sku.unit_cost if mn_sku else 475000.0, master_item=mn_sku)
    if modules.get("carbon_filter", True):
        vlv_carb = _find_media_sku("%F67C%" if is_small_frp else "%F77B1%")
        carb_sku = _find_media_sku("%Haycarb%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_flt.standard_name if frp_flt else 'FRP 1054'} (Activated Carbon Filter)", 1, "unit", frp_flt.unit_cost if frp_flt else 1140000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_flt)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_carb.standard_name if vlv_carb else ("Automatic Carbon Filter Valve Runxin F67C" if is_small_frp else "RUNXIN Automatic Carbon Filter Valve (F77B1)"), 1, "unit", vlv_carb.unit_cost if vlv_carb else (1369370.0 if is_small_frp else 10200000.0), master_item=vlv_carb)
        carbon_bags = max(1 if media_liters <= 60 else 3, math.ceil(media_liters / 50.0))
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", carb_sku.standard_name if carb_sku else "Activated carbon filter Haycarb @25kg / bag", carbon_bags, "bag", carb_sku.unit_cost if carb_sku else 980000.0, master_item=carb_sku)
    if modules.get("softener_filter"):
        frp_sft = _select_frp_vessel(db, feed_flow, variant="SOFTENER")
        sft_liters = float((frp_sft.specs_json or {}).get("media_liters") or media_liters) if frp_sft else media_liters
        vlv_sft = _find_media_sku("%Softener Valve%")
        resin_sku = _find_media_sku("%Resin Kation Softener%")
        brine_sku = _find_media_sku("%Brine Tank%")
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", f"{frp_sft.standard_name if frp_sft else 'FRP 3072 S.M Softener'} (Water Softener Unit)", 1, "unit", frp_sft.unit_cost if frp_sft else 7475000.0, shipping_cost=150000.0 if is_small_frp else 500000.0, master_item=frp_sft)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", vlv_sft.standard_name if vlv_sft else "RUNXIN Automatic Softener Valve (F63P3 / F79B)", 1, "unit", vlv_sft.unit_cost if vlv_sft else 5200000.0, master_item=vlv_sft)
        resin_bags = max(2, math.ceil(sft_liters / 25.0))
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", resin_sku.standard_name if resin_sku else "Resin Kation Softener (Purolite C100E / Lewatit) @25L/bag", resin_bags, "bag", resin_sku.unit_cost if resin_sku else 1150000.0, master_item=resin_sku)
        add_row("RO_MAIN", "11_FRP_MEDIA", "frp_media", brine_sku.standard_name if brine_sku else "Brine Tank PE 100L + Garam Industri Regenerasi Resin", 1, "set", brine_sku.unit_cost if brine_sku else 1650000.0, master_item=brine_sku)

    # 12. CHEMICAL DOSING
    if modules.get("coagulant_dosing"):
        add_row("RO_MAIN", "12_CHEMICAL_DOSING", "dosing", "1 Set Dosing Pump Coagulant PAC + Tangki PE 250L", 1, "set", 13500000.0, power_kw=0.02)
    if modules.get("oxidant_dosing"):
        add_row("RO_MAIN", "12_CHEMICAL_DOSING", "dosing", "1 Set Dosing Pump Oxidant (KMnO4 / NaOCl) + Tangki 250L", 1, "set", 13500000.0, power_kw=0.02)
    if modules.get("sbs_dechlorination"):
        add_row("RO_MAIN", "12_CHEMICAL_DOSING", "dosing", "1 Set Dosing Pump SBS Dechlorination (Sodium Bisulfite) + Tangki 250L", 1, "set", 13500000.0, power_kw=0.02)
    if modules.get("antiscalant_dosing"):
        antiscalant_cost = 5200000.0 if project.capacity_m3_day <= 20.0 else 14000000.0
        add_row("RO_MAIN", "12_CHEMICAL_DOSING", "dosing", "1 Set Dosing Pump Prominent + Tangki Chemical & Antiscalant", 1, "set", antiscalant_cost, power_kw=0.02)
    if modules.get("chlorine_dosing_pre"):
        add_row("RO_MAIN", "12_CHEMICAL_DOSING", "dosing", "1 Set Pre-Chlorine Dosing Pump Prominent + Tangki 250L", 1, "set", 14000000.0, power_kw=0.02)

    # 13. CIP SYSTEM
    if modules.get("cip_system"):
        add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", "CIP Tank 250 L (Profil PE)", 1, "pcs", 850000.0)
        mat_mult = 1.35 if wetted_mat in ("SS316", "Duplex 2205") else 1.0
        if dia_label in ("4 inch", "2.5 inch") or feed_flow <= 2.5:
            cip_cost = round(7102000.0 * mat_mult, 2)
            add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Pompa CIP CNP CHLF 4-30 Cap. 4 m3/h ({wetted_mat})", 1, "unit", cip_cost, power_kw=0.55)
        else:
            cip_cost = round(13975000.0 * mat_mult, 2)
            add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", f"Pompa CIP CHLF 12-50 Cap. 10 m3/h ({wetted_mat})", 1, "unit", cip_cost, power_kw=2.4)
        add_row("RO_MAIN", "13_CIP_SYSTEM", "cip", "Material Instalasi CIP - PVC", 1, "lot", 2000000.0)

    # 15. INSTRUMENT & VALVE (Explicit PRV Safety Valve + TDS Monitor)
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", f"Pressure Switch Danfoss KP5 & KP1 + Motorized Ball Valve {wetted_mat}", 1, "lot", 5600000.0 if wetted_mat == "SS304" else 6500000.0)
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "instrument_valve", f"Pressure Relief Valve (PRV) / Safety Valve {wetted_mat}", 1, "pcs", 1850000.0 if wetted_mat == "SS304" else 2650000.0)
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", "In-line TDS Monitor (Permeate & Raw Water)", 1, "unit", 1450000.0)
    add_row("RO_MAIN", "15_INSTRUMENT_VALVE", "pressure_gauge_flow", "Pressure Gauge SS316 Liquid Filled & Flow Meter LZS (Permeate & Concentrate)", 1, "lot", 1750000.0)

    # 16. CAT, BIAYA LAIN, OZONE, TENAGA KERJA
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "cat_jotun", "Cat Jotun Marine Grade (Jotamastic 80 + Hardtop XP + Thinner)", 1, "lot", 1816050.0)
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "biaya_lain", "Asuransi Pengiriman & Transportasi Unit", 1, "lot", 2000000.0)
    if modules.get("ozone_generator"):
        add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "ozone", "Ozone Generator 10g/h + Venturi SS316 + PTFE Tubing + Instalasi", 1, "set", 23500000.0, power_kw=0.15)
    if modules.get("uv_sterilizer") and not field.get("include_distribution_system"):
        add_row("RO_MAIN", "14_UV_STERILIZER", "uv", "UV Sterilizer Viqua VP 950 (34 gpm) + Stabilizer Matsuyama 1kW", 1, "set", 21300000.0, shipping_cost=1000000.0, power_kw=0.12)

    ws_days = max(5, round(16 * scale_factor))
    field_days = max(5, round(28 * scale_factor))
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "labor_workshop", f"Pekerjaan di workshop {ws_days} hari x 3 orang", ws_days, "hari", 600000.0, formula_note="Standar TiWA: Rp 200rb x 3 teknisi/hari")
    add_row("RO_MAIN", "16_CAT_OZONE_LAIN_LABOR", "labor_field", f"Installasi di lapangan {field_days} hari x 5 orang", field_days, "hari", 1250000.0, formula_note="Standar TiWA: Rp 250rb x 5 teknisi/hari")

    # OPTIONAL DISTRIBUTION SYSTEM
    if field.get("include_distribution_system"):
        add_row("DISTRIBUTION", "01_SKID", "skid", "Support Pompa Distribusi Stainless Steel", 1, "lot", 3500000.0)
        add_row("DISTRIBUTION", "04_INSTALASI_DISTRIBUSI", "distribusi_pipa", "Paket Pipa, Fitting, Valve SS316 & Pressure Tank 200L Global", 1, "lot", round(65000000 * scale_factor, -4))
        add_row("DISTRIBUTION", "07_KABEL_PANEL", "panel", "Panel Pompa Distribusi Jockey Running Bergantian + 2 VFD", 1, "set", 35000000.0 if project.capacity_m3_day >= 50 else 18000000.0)
        add_row("DISTRIBUTION", "10_POMPA_MOTOR", "pump", "Distribution Pump CHLF 8-50 8m3/h @ 45m 2.2kW SS316 (Jockey)", 2, "unit", 15592500.0, shipping_cost=150000.0, power_kw=2.2)
        if modules.get("post_chlorine_dosing"):
            add_row("DISTRIBUTION", "12_CHEMICAL_DOSING", "dosing", "1 Set Dosing Pump Chlorine + Tangki 250L (Prominent)", 1, "set", 14000000.0, power_kw=0.02)
        if modules.get("uv_sterilizer"):
            add_row("DISTRIBUTION", "14_UV_STERILIZER", "uv", "UV Sterilizer Viqua VP 950 (34 gpm) + Stabilizer Matsuyama 1kW", 1, "set", 21300000.0, shipping_cost=1000000.0, power_kw=0.12)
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
    summary["design_basis"] = rule_eval["design_basis"]
    project.summary_json = summary
    project.risk_tier = summary.get("risk_tier", "MEDIUM")
    return rows
