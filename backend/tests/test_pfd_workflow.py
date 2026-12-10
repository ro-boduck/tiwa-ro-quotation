"""Tests for the PFD workflow: spec extraction, layout, drawio/SVG/PNG and quality gate."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from app.constants import CATEGORY_NAME_MAP, DEFAULT_ACTIVE_MODULES
from app.models import Project, ProjectBomItem
from app.services.pfd_composer import (
    _build_nodes,
    compose_pfd_drawio,
    compose_pfd_svg,
    compute_pfd_layout,
    extract_pfd_spec,
    generate_pfd_drawio,
    render_pfd_png,
    validate_pfd_artifacts,
)


@pytest.fixture(autouse=True)
def _disable_live_llm_in_unit_tests(monkeypatch, request):
    if request.node.name == "test_two_stage_llm_pfd_config_and_six_invariants":
        return
    from app.services import pfd_schema

    monkeypatch.setattr(pfd_schema, "_has_configured_llm", lambda: False)


# ---------------------------------------------------------------------------
# Fixtures / builders
# ---------------------------------------------------------------------------

def _bom(
    project: Project,
    category_code: str,
    item_name: str,
    qty: float = 1.0,
    power_kw: float = 0.0,
    section_type: str = "RO_MAIN",
    specs_note: str = "",
    is_active: bool = True,
) -> ProjectBomItem:
    item = ProjectBomItem(
        section_type=section_type,
        category_code=category_code,
        category_name=CATEGORY_NAME_MAP.get(category_code, category_code),
        subgroup="",
        sort_order=len(project.bom_items) + 1,
        item_name=item_name,
        specs_note=specs_note,
        qty=qty,
        unit="pcs",
        unit_cost=100000.0,
        shipping_cost=0.0,
        power_kw=power_kw,
        formula_note="",
        price_status="CATALOG",
        source_url=None,
        is_active=is_active,
    )
    project.bom_items.append(item)
    return item


def _rich_finns_like() -> Project:
    p = Project(
        id=101,
        proposal_no="BWRO 103/IX/2026",
        client_name="FINNS BEACH CLUB VIP AREA",
        attn_name="BAPAK SUJANA",
        project_date="29 SEPTEMBER 2026",
        system_type="BWRO",
        capacity_m3_day=96.0,
        raw_tds_ppm=2000.0,
        lab_params_json={"tds_ppm": 486.0, "hardness_ppm": 85.0},
        projection_params_json={
            "feed_flow_m3h": 8.0,
            "product_flow_m3h": 4.0,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 12.0,
            "membrane_model": "BW30 PRO-400",
            "membrane_qty": 4,
            "pv_qty": 2,
            "elements_per_pv": 2,
        },
        field_notes_json={
            "power_supply": "3ph_380v",
            "raw_tank_included": False,
            "product_tank_included": True,
            "product_tank_capacity_l": 2000,
            "product_tank_qty": 5,
            "include_distribution_system": True,
            "location": "Finns Beach Club - Badung, Bali",
        },
        active_modules_json={
            **DEFAULT_ACTIVE_MODULES,
            "sand_filter": False,
            "carbon_filter": True,
            "antiscalant_dosing": True,
            "cip_system": True,
            "ozone_generator": True,
            "distribution_pump": True,
            "uv_sterilizer": True,
            "post_chlorine_dosing": True,
        },
    )
    _bom(p, "01_SKID", "Hollow SS 50 x 50 (tebal 1,2)", qty=5)
    _bom(p, "01_SKID", "Material kerja & finishing @ 1 lot", qty=1)
    _bom(p, "07_KABEL_PANEL", "PANEL RO : Kontroller, Circuit Breaker, VFD, Relay Kontrol, Indikator", qty=1)
    _bom(p, "08_HOUSING_CARTRIDGE", "Cartridge Filter UPVC - M Cartridge 9 x 40 Kapasitas : 18 m3/jam", qty=2)
    _bom(p, "08_HOUSING_CARTRIDGE", 'Cartridge 40"', qty=36)
    _bom(p, "09_MEMBRANE_HOUSING", 'Membrane Filmtec 8" BW30-400', qty=4)
    _bom(p, "09_MEMBRANE_HOUSING", "Housing Membrane BWRO 8 inch 2 Element : 802-2 Pureline 300 psi", qty=2)
    _bom(p, "10_POMPA_MOTOR", "CHLF 12-50 Cap. 10 m3/h head 43m 2.4 kw ss304 ALTERNATIF", qty=1, power_kw=2.4)
    _bom(p, "10_POMPA_MOTOR", "CDMF 10-13 10m3/hour @ 116 meter head 5.5kW, IN/OUT [G1 1/2 -- G1 1/2] ss304", qty=1, power_kw=5.5)
    _bom(p, "10_POMPA_MOTOR", "CHLF 8-50 8m3/hour @ 45 meter head 2.2kW ss316", qty=2, power_kw=2.2, section_type="DISTRIBUTION")
    _bom(p, "11_FRP_MEDIA", 'FRP 3072 Cap.7-12 m3/hour Nanotec : T&B Opening Size 4", incl Strainer + Manual valve Filter', qty=1)
    _bom(p, "11_FRP_MEDIA", "RUNXIN Automatic Carbon Filter (F77B1)", qty=1)
    _bom(p, "11_FRP_MEDIA", "Activated carbon filter Haycarb @25kg / bag", qty=9)
    _bom(p, "12_CHEMICAL_DOSING", "1 Set Dosing Pump Termasuk Tangki Chemical & ANTI SCALANT (PROMINENT)", qty=1, power_kw=0.02)
    _bom(p, "13_CIP_SYSTEM", "CIP Tank 250 L (profil)", qty=1)
    _bom(p, "14_UV_STERILIZER", "UV Viqua VP 950", qty=1, section_type="DISTRIBUTION")
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-10 bar", qty=8)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-25 bar", qty=1)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure switch 0-10bar (KP1)", qty=1)
    _bom(p, "15_INSTRUMENT_VALVE", "Flow Meter LZS 40 (1-10m3/h)", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", 'Needle Valve ss316 1"', qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "Motorize ball valve ss304 : Q911F-16P G1-1/2", qty=2)
    _bom(p, "06_PRODUCT_TANK", "Tangki Penguin TD 2000 (2000 L)", qty=5)
    return p


def _minimal_ara_guling_like() -> Project:
    p = Project(
        id=102,
        proposal_no="BWRO 088/X/2026",
        client_name="Villa Mr. Edi - Areguling, Kuta, Lombok Tengah",
        attn_name="Mr. Edi",
        project_date="2026",
        system_type="BWRO",
        capacity_m3_day=24.0,
        raw_tds_ppm=477.0,
        lab_params_json={"tds_ppm": 477.0},
        projection_params_json={
            "feed_flow_m3h": 1.0,
            "product_flow_m3h": 0.5,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 10.0,
            "membrane_model": 'LG 4" BW 4040R',
            "membrane_qty": 2,
            "pv_qty": 1,
            "elements_per_pv": 2,
        },
        field_notes_json={
            "power_supply": "1ph_220v",
            "raw_tank_included": False,
            "product_tank_included": True,
            "product_tank_capacity_l": 2000,
            "product_tank_qty": 1,
            "include_distribution_system": False,
        },
        active_modules_json={
            **DEFAULT_ACTIVE_MODULES,
            "sand_filter": True,
            "carbon_filter": True,
            "sbs_dechlorination": True,
            "chlorine_dosing_pre": True,
            "antiscalant_dosing": True,
            "cip_system": False,
            "uv_sterilizer": False,
            "ozone_generator": False,
            "post_chlorine_dosing": False,
        },
    )
    _bom(p, "11_FRP_MEDIA", 'FRP 1054 Cap. 1,9 - 2,4 m3/jam (Opening 2,5", 150 Psi)', qty=1)
    _bom(p, "11_FRP_MEDIA", 'FRP 1054 Cap. 1,9 - 2,4 m3/jam (Opening 2,5", 150 Psi)', qty=1)
    _bom(p, "11_FRP_MEDIA", "RUNXIN Automatic Sand Filter (F67C)", qty=1)
    _bom(p, "11_FRP_MEDIA", "Silica sand filter media @25kg / bag", qty=2)
    _bom(p, "11_FRP_MEDIA", "Activated carbon filter Haycarb @25kg / bag", qty=1)
    _bom(p, "08_HOUSING_CARTRIDGE", 'Housing Cartridge Clear 20" + Spun PP 5u & 1u', qty=4)
    _bom(p, "08_HOUSING_CARTRIDGE", 'Cartridge 20"', qty=4)
    _bom(p, "09_MEMBRANE_HOUSING", 'Membrane LG 4" BW 4040R', qty=2)
    _bom(p, "09_MEMBRANE_HOUSING", "Housing Membrane 4040-1 Pureline 300 psi", qty=2)
    _bom(p, "10_POMPA_MOTOR", "Feed Pump CNP CHLF 2-60 (2 m3/h @ 43m, 0.75kW, SS304)", qty=1, power_kw=0.75)
    _bom(p, "10_POMPA_MOTOR", "HPP Pump CNP CDMF 1-17 (1 m3/h @ 95m, 1.1kW, SS304)", qty=1, power_kw=1.1)
    _bom(p, "12_CHEMICAL_DOSING", "1 Set Dosing Pump Tangki Chemical & NaOCl", qty=1)
    _bom(p, "12_CHEMICAL_DOSING", "1 Set Dosing Pump Tangki Chemical & SMBS", qty=1)
    _bom(p, "12_CHEMICAL_DOSING", "1 Set Dosing Pump Tangki Chemical & ANTI SCALANT", qty=1)
    _bom(p, "06_PRODUCT_TANK", "Tangki Penguin TD 2000 (2000 L)", qty=1)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-10 bar", qty=6)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-25 bar", qty=1)
    _bom(p, "15_INSTRUMENT_VALVE", "Air Release Valve 1 inch", qty=3)
    _bom(p, "15_INSTRUMENT_VALVE", "Flow Meter LZS 40 (1-10m3/h)", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", 'Needle Valve ss316 1"', qty=1)
    _bom(p, "15_INSTRUMENT_VALVE", "Motorize ball valve ss304 : Q911F-16P G1/2", qty=1)
    return p


def _maximal_multi_frp() -> Project:
    p = Project(
        id=103,
        proposal_no="BWRO 999/MAX/2026",
        client_name="PT MAXIMAL WATER PARK",
        attn_name="ENGINEERING TEAM",
        project_date="2026",
        system_type="SWRO",
        capacity_m3_day=192.0,
        raw_tds_ppm=5000.0,
        lab_params_json={"tds_ppm": 5000.0, "iron_ppm": 0.2},
        projection_params_json={
            "feed_flow_m3h": 8.0,
            "product_flow_m3h": 4.0,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 16.5,
            "membrane_model": "BW400R",
            "membrane_qty": 6,
            "pv_qty": 3,
            "elements_per_pv": 2,
        },
        field_notes_json={
            "power_supply": "3ph_380v",
            "raw_tank_included": True,
            "product_tank_included": True,
            "product_tank_capacity_l": 5000,
            "product_tank_qty": 2,
            "include_distribution_system": True,
        },
        active_modules_json={key: True for key in DEFAULT_ACTIVE_MODULES},
    )
    for _ in range(6):
        _bom(p, "11_FRP_MEDIA", 'FRP 3072 Cap.7-12 m3/hour Nanotec : T&B Opening Size 4"', qty=1)
    _bom(p, "11_FRP_MEDIA", "RUNXIN Automatic Filter (F77B1)", qty=1)
    _bom(p, "11_FRP_MEDIA", "Silica sand filter media @25kg / bag", qty=4)
    _bom(p, "11_FRP_MEDIA", "Manganese greensand media @25kg / bag", qty=2)
    _bom(p, "11_FRP_MEDIA", "Activated carbon filter Haycarb @25kg / bag", qty=4)
    _bom(p, "11_FRP_MEDIA", "Resin kation softener @25kg / bag", qty=3)
    _bom(p, "08_HOUSING_CARTRIDGE", 'Housing Cartridge Big Blue 20"', qty=3)
    _bom(p, "08_HOUSING_CARTRIDGE", 'Cartridge 20" 5u', qty=6)
    _bom(p, "09_MEMBRANE_HOUSING", 'Membrane Filmtec 8" BW30-400', qty=6)
    _bom(p, "09_MEMBRANE_HOUSING", "Housing Membrane 8 inch 2 Element 802-2 Pureline", qty=3)
    _bom(p, "10_POMPA_MOTOR", "CHLF 12-50 Cap. 10 m3/h head 43m 2.4 kw ss304", qty=1, power_kw=2.4)
    _bom(p, "10_POMPA_MOTOR", "CDMF 10-13 10m3/hour @ 116 meter head 5.5kW ss316", qty=1, power_kw=5.5)
    _bom(p, "10_POMPA_MOTOR", "CHLF 8-50 8m3/hour @ 45 meter head 2.2kW ss316", qty=2, power_kw=2.2, section_type="DISTRIBUTION")
    _bom(p, "12_CHEMICAL_DOSING", "Dosing Pump PAC Coagulant + Tangki", qty=1)
    _bom(p, "12_CHEMICAL_DOSING", "Dosing Pump NaOCl Chlorine + Tangki", qty=1)
    _bom(p, "12_CHEMICAL_DOSING", "Dosing Pump SMBS + Tangki", qty=1)
    _bom(p, "12_CHEMICAL_DOSING", "Dosing Pump ANTI SCALANT + Tangki", qty=1)
    _bom(p, "13_CIP_SYSTEM", "CIP Tank 250 L (profil)", qty=1)
    _bom(p, "14_UV_STERILIZER", "UV Viqua VP 950", qty=1, section_type="DISTRIBUTION")
    _bom(p, "06_PRODUCT_TANK", "Tangki Penguin TD 5000 (5000 L)", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-10 bar", qty=12)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure gauge 0-25 bar", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "Pressure switch 0-10bar (KP1)", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "Flow Meter LZS 40 (1-10m3/h)", qty=3)
    _bom(p, "15_INSTRUMENT_VALVE", "Air Release Valve 1 inch", qty=6)
    _bom(p, "15_INSTRUMENT_VALVE", 'Needle Valve ss316 1"', qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "Motorize ball valve ss304 : Q911F-16P G1-1/2", qty=2)
    _bom(p, "15_INSTRUMENT_VALVE", "In-line TDS Monitor & Analyzer", qty=1)
    return p


def _sparse_no_frp() -> Project:
    return Project(
        id=104,
        proposal_no="BWRO 000/SPARSE/2026",
        client_name="PT SPARSE",
        attn_name="ENG",
        project_date="2026",
        system_type="BWRO",
        capacity_m3_day=48.0,
        raw_tds_ppm=1000.0,
        lab_params_json={},
        projection_params_json={"feed_flow_m3h": 2.0, "product_flow_m3h": 1.0, "feed_pressure_bar": 10.0},
        field_notes_json={"raw_tank_included": False, "product_tank_included": False},
        active_modules_json={key: False for key in DEFAULT_ACTIVE_MODULES},
    )


# ---------------------------------------------------------------------------
# Spec extraction
# ---------------------------------------------------------------------------

def test_extract_spec_rich_finns_like():
    p = _rich_finns_like()
    spec = extract_pfd_spec(p)

    assert spec["project"]["title"] == "BIOWATER\u2122 4.8 M\u00b3/HOUR BWRO (2000 PPM)"
    assert spec["project"]["company"] == "PT. TIRTAMAKMUR WISESA ABADI"
    assert "tiwa.co.id" in spec["project"]["website"]
    assert spec["project"]["proposal_no"] == "BWRO 103/IX/2026"

    assert spec["raw_tank"]["included"] is False
    assert "EXISTING" in spec["raw_tank"]["label"]
    assert "By Client" in spec["raw_tank"]["note"]

    assert spec["feed_pump"]["model"] == "CHLF 12-50"
    assert "m\u00b3/h" in spec["feed_pump"]["spec"]
    assert spec["feed_pump"]["power"].startswith("2.4 kW")

    assert spec["hpp"]["model"] == "CDMF 10-13"
    assert spec["hpp"]["power"] == "5.5 kW"

    assert spec["cip_tank"]["included"] is True
    assert spec["cip_tank"]["capacity_l"] == 250

    # Only Activated Carbon active -> 1 FRP, ordered before softener/UF/RO
    frps = spec["pretreatment_frp"]
    assert [u["name"] for u in frps] == ["ACTIVATED CARBON"]
    assert frps[0]["vessel"] == "FRP 3072"
    assert frps[0]["valve"] == "Runxin F77B1"
    assert "Haycarb" in (frps[0]["media"] or "")

    # Antiscalant after carbon (before cartridge / RO)
    anti = next(c for c in spec["chemical_dosing"] if c["chemical"] == "Antiscalant")
    assert anti["injection_point"] == "after_carbon_filter"

    assert spec["cartridge_filter"]["qty"] == 2
    assert "Cartridge" in spec["cartridge_filter"]["housing"] or "Housing" in spec["cartridge_filter"]["housing"]

    ro = spec["ro_module"]
    assert ro["vessel_qty"] == 2
    assert "BW30-400" in (ro["membrane_model"] or "")
    assert ro["elements_per_pv"] == 2

    assert spec["product_tank"]["included"] is True
    assert spec["product_tank"]["capacity_l"] == 2000
    assert spec["product_tank"]["qty"] == 5
    assert spec["product_tank"]["brand"] == "Penguin Total Drain"

    instr = spec["instrumentation"]
    assert instr["pg_low_qty"] == 8
    assert instr["pg_high_qty"] == 1
    assert instr["flow_meter_qty"] == 2
    assert instr["tds_monitor"] is False
    assert instr["arv_qty"] == 0

    assert spec["distribution"]["included"] is True
    assert spec["post_treatment"]["uv_sterilizer"] is True

    # 2.4 (feed) + 5.5 (HPP) + 2 x 2.2 (distribution)
    assert spec["summary"]["total_pump_kw"] == "12.3 kW"
    assert spec["summary"]["skid"] == "Material Stainless Steel 304"


def test_extract_spec_minimal_ara_guling_like():
    p = _minimal_ara_guling_like()
    spec = extract_pfd_spec(p)

    assert spec["project"]["title"] == "BIOWATER\u2122 1.2 M\u00b3/HOUR BWRO (477 PPM)"
    assert spec["raw_tank"]["included"] is False
    assert spec["product_tank"]["included"] is True
    assert spec["instrumentation"]["tds_monitor"] is False

    frps = spec["pretreatment_frp"]
    assert len(frps) == 2
    assert [u["name"] for u in frps] == ["SAND FILTER", "ACTIVATED CARBON"]
    assert all(u["vessel"] == "FRP 1054" for u in frps)
    assert all(u["valve"] == "Runxin F67C" for u in frps)

    dosing = {c["chemical"]: c["injection_point"] for c in spec["chemical_dosing"]}
    assert dosing["Sodium Hypochlorite (NaOCl)"] == "before_sand_filter"
    assert dosing["SMBS"] == "after_carbon_filter"
    assert dosing["Antiscalant"] == "after_carbon_filter"

    assert spec["cartridge_filter"]["qty"] == 4
    assert spec["hpp"]["model"] == "CDMF 1-17"
    assert "4040" in (spec["ro_module"]["membrane_model"] or "")
    assert spec["ro_module"]["vessel_qty"] == 2
    assert spec["cip_tank"]["included"] is False
    assert spec["instrumentation"]["pg_low_qty"] == 6
    assert spec["instrumentation"]["pg_high_qty"] == 1
    assert spec["instrumentation"]["arv_qty"] == 3


def test_inactive_and_zero_qty_bom_rows_are_omitted():
    p = _minimal_ara_guling_like()
    tds_item = _bom(p, "15_INSTRUMENT_VALVE", "In-line TDS Monitor", qty=1)
    tds_item.is_active = False
    zero_uv = _bom(p, "14_UV_STERILIZER", "UV Sterilizer 10 gpm", qty=0)
    assert zero_uv.qty == 0

    spec = extract_pfd_spec(p)
    assert spec["instrumentation"]["tds_monitor"] is False
    assert spec["post_treatment"]["uv_sterilizer"] is False

    tds_item.is_active = True
    spec2 = extract_pfd_spec(p)
    assert spec2["instrumentation"]["tds_monitor"] is True


def test_build_nodes_legacy_topology_still_backward_compatible():
    p = _rich_finns_like()
    nodes = _build_nodes(p)
    ids = [n["id"] for n in nodes]
    assert "raw_tank" in ids
    assert "feed_pump" in ids
    assert "membrane" in ids
    assert all({"id", "label", "sub", "row", "col", "color"} <= set(n) for n in nodes)

    # Carbon / SBS always upstream of softener & RO
    p2 = _minimal_ara_guling_like()
    p2.active_modules_json = {**p2.active_modules_json, "softener_filter": True}
    by_id = {n["id"]: n for n in _build_nodes(p2)}
    assert by_id["carbon_filter"]["col"] < by_id["softener_filter"]["col"]
    assert by_id["softener_filter"]["col"] < by_id["membrane"]["col"]


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def test_layout_standard_canvas_and_zones():
    spec = extract_pfd_spec(_minimal_ara_guling_like())
    layout = compute_pfd_layout(spec)
    assert layout["width"] == 1840
    assert layout["height"] == 1000

    # Every vertex carries the audited bbox contract
    for v in layout["vertices"]:
        assert {"id", "x", "y", "w", "h", "is_container"} <= set(v)
    for e in layout["edges"]:
        assert len(e["points"]) >= 2
        assert e["kind"] in {
            "low_pressure", "high_pressure", "chemical", "permeate",
            "reject", "backwash", "auto_flush", "cip", "control",
        }

    # Zones are ordered top to bottom
    zones = layout["zones"]
    assert zones["zone1_header"][1] <= zones["zone2_equipment"][0]
    assert zones["zone2_equipment"][1] <= zones["zone3_process"][0]
    assert zones["zone3_process"][1] <= zones["zone4_lower"][0]
    assert zones["zone4_lower"][1] <= zones["zone5_legend"][0]


def test_chemical_dosing_tank_horizontal_spacing_ge_28px():
    spec = extract_pfd_spec(_minimal_ara_guling_like())
    layout = compute_pfd_layout(spec)
    tanks = sorted((v for v in layout["vertices"] if v["kind"] == "dosing_tank"), key=lambda v: v["x"])
    assert len(tanks) == 3
    for left, right in zip(tanks, tanks[1:]):
        assert right["x"] - (left["x"] + left["w"]) >= 28 - 1e-6


def test_spacing_budgets_enforced():
    spec = extract_pfd_spec(_minimal_ara_guling_like())
    layout = compute_pfd_layout(spec)
    segs = layout["meta"]["segments"]
    assert segs["seg_raw_feed"] >= 72       # 1 valve
    assert segs["seg_feed_pre"] >= 150      # PG + 1 dosing + ARV
    assert segs["seg_frp_1_2"] >= 72
    assert segs["seg_post_cart"] >= 220     # PG + 2 dosing + ARV
    assert segs["seg_cart_hpp"] >= 115      # PG above, PS below
    assert segs["seg_hpp_ro"] >= 90         # PG high + CV


def test_zero_crossing_ro_piping():
    spec = extract_pfd_spec(_minimal_ara_guling_like())
    layout = compute_pfd_layout(spec)
    meta = layout["meta"]

    assert meta["ro_reject_y"] < meta["ro_feed_y"] < meta["ro_permeate_y"]
    assert meta["ro_reject_y"] == 234
    assert meta["ro_feed_y"] == 272
    assert meta["ro_permeate_y"] == 308
    assert meta["mv_center_y"] <= meta["nv_center_y"] - 64

    feed_edge = next(e for e in layout["edges"] if e["id"] == "pipe_hpp_ro")
    assert feed_edge["points"][-1] == pytest.approx((meta["ro_module_x"] + 20.0, meta["ro_feed_y"]))

    perm_edge = next(e for e in layout["edges"] if e["id"] == "pipe_permeate")
    assert perm_edge["points"][0][1] == pytest.approx(meta["ro_permeate_y"])
    assert perm_edge["points"][-1][1] > perm_edge["points"][0][1]

    reject_edge = next(e for e in layout["edges"] if e["id"] == "pipe_hpp_ro")
    assert reject_edge["kind"] == "high_pressure"


# ---------------------------------------------------------------------------
# draw.io / SVG / PNG
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("factory", [_rich_finns_like, _minimal_ara_guling_like, _maximal_multi_frp, _sparse_no_frp])
def test_drawio_zero_overlap_and_legend_match(factory):
    p = factory()
    spec = extract_pfd_spec(p)
    xml = compose_pfd_drawio(p)
    res = validate_pfd_artifacts(xml, spec)
    assert res["ok"] is True, res["errors"]
    assert res["overlaps"] == []
    assert res["vertices_checked"] > 20
    assert res["legend_counts"]["Chemical Dosing"] == len(spec["chemical_dosing"])
    assert res["legend_counts"]["RO Vessel"] == spec["ro_module"]["vessel_qty"]


def test_drawio_structure_contract(tmp_path: Path):
    p = _minimal_ara_guling_like()
    xml = compose_pfd_drawio(p)
    root = ET.fromstring(xml)

    model = root.find("./diagram/mxGraphModel")
    assert model is not None
    assert model.get("grid") == "1"
    assert model.get("gridSize") == "10"
    assert model.get("dx") == "1840"
    assert model.get("dy") == "1000"

    cells = list(root.iter("mxCell"))
    ids = [c.get("id") for c in cells]
    assert "0" in ids and "1" in ids
    assert len(ids) == len(set(ids))

    edges = [c for c in cells if c.get("edge") == "1"]
    assert edges
    for edge in edges:
        style = edge.get("style") or ""
        assert "edgeStyle=none" in style
        assert "rounded=0" in style
        geom = edge.find("mxGeometry")
        assert geom is not None
        kinds = {(child.tag, child.get("as")) for child in geom}
        assert ("mxPoint", "sourcePoint") in kinds
        assert ("mxPoint", "targetPoint") in kinds
        assert ("Array", "points") in kinds

    vertices = [c for c in cells if c.get("vertex") == "1"]
    for vertex in vertices:
        style = vertex.get("style") or ""
        assert "html=1" in style
        assert "whiteSpace=wrap" in style
        assert "verticalAlign=middle" in style
        assert "align=center" in style

    out = generate_pfd_drawio(p, out_path=tmp_path / "pfd.drawio")
    assert out.exists() and out.suffix == ".drawio"
    assert out.read_text(encoding="utf-8").startswith("<mxfile")


def test_svg_and_png_rendering(tmp_path: Path):
    p = _minimal_ara_guling_like()
    svg = compose_pfd_svg(p)
    assert svg.startswith("<svg")
    assert svg.rstrip().endswith("</svg>")
    assert 'width="1840"' in svg
    assert 'height="1000"' in svg
    # Inline vector arrowheads (no <marker> which PyMuPDF ignores)
    assert "<polygon" in svg
    assert "<marker" not in svg

    png_path = render_pfd_png(p, out_path=tmp_path / "pfd.png")
    assert png_path.exists()
    assert png_path.stat().st_size > 5000

    from PIL import Image

    with Image.open(png_path) as im:
        assert im.format == "PNG"
        assert im.size == (2760, 1500)


def test_svg_dashed_paths_are_expanded_explicit_segments():
    p = _minimal_ara_guling_like()
    svg = compose_pfd_svg(p)
    # Chemical dosing + backwash + dashed RO border must not rely on stroke-dasharray
    assert "stroke-dasharray" not in svg
    # Dashed segments are many short <line> elements
    assert svg.count("<line") > 50


def test_all_pipe_streams_present_in_maximal_layout():
    layout = compute_pfd_layout(extract_pfd_spec(_maximal_multi_frp()))
    kinds = {e["kind"] for e in layout["edges"]}
    assert {
        "low_pressure",
        "high_pressure",
        "chemical",
        "permeate",
        "reject",
        "backwash",
        "auto_flush",
        "cip",
        "control",
    } <= kinds


def test_distribution_layout_adapts_canvas():
    spec = extract_pfd_spec(_rich_finns_like())
    layout = compute_pfd_layout(spec)
    assert layout["height"] == 1120
    assert any(v["kind"] == "distribution" for v in layout["vertices"])
    assert layout["zones"]["zone5_legend"][0] == 902


def test_layout_adapts_width_for_many_frp_units():
    spec = extract_pfd_spec(_maximal_multi_frp())
    layout = compute_pfd_layout(spec)
    assert len([v for v in layout["vertices"] if v["kind"] == "frp"]) == 6
    assert layout["width"] > 1840
    assert layout["height"] == 1120
    # reject / drain column always stays inside the canvas
    drain = next(v for v in layout["vertices"] if v["id"] == "drain_box")
    assert drain["x"] + drain["w"] <= layout["width"] - 20


def test_sparse_project_omits_inactive_components(tmp_path: Path):
    p = _sparse_no_frp()
    spec = extract_pfd_spec(p)
    assert spec["pretreatment_frp"] == []
    assert spec["chemical_dosing"] == []
    assert spec["product_tank"]["included"] is False
    assert spec["cip_tank"]["included"] is False
    assert spec["instrumentation"]["tds_monitor"] is False
    assert spec["instrumentation"]["arv_qty"] == 0

    layout = compute_pfd_layout(spec)
    assert layout["width"] == 1840
    assert layout["height"] == 1000
    assert not any(v["kind"] == "frp" for v in layout["vertices"])
    assert not any(v["kind"] == "dosing_tank" for v in layout["vertices"])

    res = validate_pfd_artifacts(compose_pfd_drawio(p), spec)
    assert res["ok"] is True, res["errors"]

    png = render_pfd_png(p, out_path=tmp_path / "sparse.png")
    assert png.exists() and png.stat().st_size > 5000


def test_two_stage_llm_pfd_config_and_six_invariants(tmp_path: Path, monkeypatch):
    import re
    from app.config import RuntimeSettings
    from app.services import extractor_llm, pfd_composer, pfd_schema

    p = _minimal_ara_guling_like()
    p.id = 777
    spec = extract_pfd_spec(p)

    # Stage 1 LLM returns structured PFDConfig JSON (with duplicate project_name == client_name to test validator)
    stage1_payload = {
        "meta": {
            "system_title": "BIOWATER™ 1 M³/HOUR BWRO (477 PPM)",
            "project_name": "RESORT BALI BARU",
            "client_name": "RESORT BALI BARU",
            "doc_code": "BWRO 088/X/2026",
        },
        "raw_tank": {"label": "EXISTING Raw Water Tank", "included": False, "note": "(By Client)"},
        "product_tank": {"label": "RO Product Tank", "capacity_l": 2000, "included": True},
        "feed_pump": {"tag": "FP-1", "model": "CNP CHLF 2-60", "flow_m3h": 2.0, "head_m": 43.0, "power_kw": 0.75},
        "hpp_pump": {"tag": "HPP-1", "model": "CNP CDMF 1-17", "flow_m3h": 1.0, "head_m": 95.0, "power_kw": 1.1},
        "filters": [
            {"tag": "F-1", "name": "SAND FILTER", "vessel_model": "FRP 1054", "valve_model": "Runxin F67C"},
            {"tag": "F-2", "name": "ACTIVATED CARBON", "vessel_model": "FRP 1054", "valve_model": "Runxin F67C"},
        ],
        "dosing_units": [
            {"tag": "DP-1", "chemical_name": "Sodium Hypochlorite (NaOCl)", "inject_before": "first_filter"},
            {"tag": "DP-2", "chemical_name": "SMBS", "inject_before": "cartridge_filter"},
        ],
        "cartridge": {"housing_qty": 4, "size_inch": 20, "brand": "Nanotec"},
        "ro_module": {"vessel_qty": 2, "elements_per_vessel": 1, "membrane_model": 'LG 4" BW 4040R', "vessel_model": "Pureline 4040-1"},
    }

    calls: list[str] = []

    async def _mock_call_llm_json(prompt: str, **_kwargs):
        calls.append(prompt)
        return stage1_payload

    pfd_schema._STAGE1_CACHE.clear()
    monkeypatch.setattr(pfd_schema, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(
        pfd_schema,
        "load_settings",
        lambda: RuntimeSettings(llm_provider="openrouter", openrouter_api_key="sk-or-test"),
    )
    monkeypatch.setattr(extractor_llm, "call_llm_json", _mock_call_llm_json)

    resolved = pfd_composer.resolve_pfd_layout(p, spec, lang="id", use_llm=True)
    assert resolved["meta"]["generator_mode"] == "2STAGE_LLM_CONFIG_DETERMINISTIC_LAYOUT"
    assert len(calls) == 1

    # Subtitle deduplication: RESORT BALI BARU should NOT appear twice
    sub = next(v for v in resolved["vertices"] if v["id"] == "header_subtitle")["value"]
    assert sub.count("RESORT BALI BARU") == 1

    # Subsequent calls hit Stage 1 cache without extra LLM calls and pass all 6 invariants
    xml = compose_pfd_drawio(p)
    svg = compose_pfd_svg(p)
    assert len(calls) == 1
    assert "<mxfile" in xml
    assert "<svg" in svg
    assert "..." not in svg and "\u2026" not in svg
    assert not re.search(r"#[0-9A-Fa-f]{6}|\b\d+(?:\.\d+)?\s*px\b", next(v for v in resolved["vertices"] if v["id"] == "legend_col1_body")["value"])
    qa = validate_pfd_artifacts(xml, spec)
    assert qa["ok"] is True, qa["errors"]
