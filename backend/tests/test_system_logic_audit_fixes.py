from __future__ import annotations

from pathlib import Path
import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Project
from app.services.consistency_checker import run_consistency_audit
from app.services.decision_engine import (
    _calculate_hydraulic_filter_sizing,
    evaluate_process_rules,
    generate_recommended_bom,
    sync_bom_with_active_modules,
)
from app.services.excel_exporter import generate_hpp_excel
from app.services.extractor_llm import _clean_float
from app.services.proposal_generator import _extract_spec_cards


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_clean_float_decimal_commas():
    assert _clean_float("0,04") == pytest.approx(0.04)
    assert _clean_float("1,2") == pytest.approx(1.2)
    assert _clean_float("1.250,50") == pytest.approx(1250.5)
    assert _clean_float("2,000") == pytest.approx(2000.0)
    assert _clean_float("0.100") == pytest.approx(0.1)


def test_lab_below_detection_limit_and_oxidant_dedup():
    lab = {
        "tds_ppm": 2000.0,
        "turbidity_ntu": 0.04,
        "iron_ppm": 0.0,
        "manganese_ppm": 0.0,
        "coliform_cfu": 10.0,
        "below_detection_params": ["iron_ppm"],
        "source_water_type": "BOREHOLE",
    }
    res = evaluate_process_rules(lab, {"feed_flow_m3h": 0.6, "system_type": "BWRO"}, {})
    mods = res["active_modules"]
    assert mods["sand_filter"] is True
    assert mods["manganese_filter"] is False
    assert mods["chlorine_dosing_pre"] is True
    assert mods["oxidant_dosing"] is False


def test_frp_3digit_hydraulic_velocity():
    sizing = _calculate_hydraulic_filter_sizing(0.5, "FRP 735", 15)
    assert sizing["diameter_inch"] == 7
    assert sizing["cross_section_m2"] == pytest.approx(0.025, abs=0.002)


def test_bom_dn_consistency_and_safety_small_bwro(db_session):
    p = Project(
        proposal_no="TEST-BWRO-72",
        client_name="Villa Test",
        system_type="BWRO",
        capacity_m3_day=7.2,
        raw_tds_ppm=2000.0,
        lab_params_json={"tds_ppm": 2000.0, "turbidity_ntu": 0.04, "iron_ppm": 0.0, "below_detection_params": ["iron_ppm"], "coliform_cfu": 5.0},
        projection_params_json={"feed_flow_m3h": 0.6, "feed_pressure_bar": 10.0, "membrane_qty": 2, "pv_qty": 1, "elements_per_pv": 2, "membrane_model": "BW30-4040"},
        field_notes_json={"skid_material": "SS304"},
        include_ppn=True,
    )
    db_session.add(p)
    db_session.flush()
    items = generate_recommended_bom(db_session, p)
    names = [i.item_name.lower() for i in items if i.is_active]

    assert any("needle valve" in n for n in names)
    assert not any("jotamastic" in n or "hardtop" in n or "thinner" in n for n in names)
    assert not any("g1/2" in n for n in names if "motorized" in n)

    pg_qty = sum(i.qty for i in items if i.category_code == "15_INSTRUMENT_VALVE" and "pressure gauge" in i.item_name.lower())
    assert pg_qty >= 5

    audit = run_consistency_audit(p, items)
    assert audit["critical_count"] == 0, f"Unexpected critical errors: {audit['checks']}"


def test_swro_duplex_proposal_card(db_session):
    p = Project(
        proposal_no="TEST-SWRO-50",
        client_name="Resort SWRO",
        system_type="SWRO",
        capacity_m3_day=50.0,
        raw_tds_ppm=35000.0,
        lab_params_json={"tds_ppm": 35000.0, "chloride_ppm": 19000.0},
        projection_params_json={"feed_flow_m3h": 6.0, "feed_pressure_bar": 55.0, "membrane_qty": 6, "pv_qty": 1, "elements_per_pv": 6, "membrane_model": "SW30HRLE-400"},
        field_notes_json={"power_supply": "3ph_380v"},
    )
    db_session.add(p)
    db_session.flush()
    generate_recommended_bom(db_session, p)
    db_session.refresh(p)
    cards = _extract_spec_cards(p, p.summary_json or {})
    hpp_card = next(c for c in cards if c["title"] == "RO High Pressure Pump")
    specs_dict = dict(hpp_card["specs"])
    assert specs_dict["Material of Construction"] == "Duplex 2205"


def test_cartridge_card_matches_bom_30cmd(db_session):
    p = Project(
        proposal_no="TEST-BWRO-30",
        client_name="Hotel 30CMD",
        system_type="BWRO",
        capacity_m3_day=30.0,
        raw_tds_ppm=1500.0,
        lab_params_json={"tds_ppm": 1500.0},
        projection_params_json={"feed_flow_m3h": 2.5, "feed_pressure_bar": 11.0, "membrane_qty": 4, "pv_qty": 2, "elements_per_pv": 2, "membrane_model": "BW30-4040"},
        field_notes_json={},
    )
    db_session.add(p)
    db_session.flush()
    generate_recommended_bom(db_session, p)
    db_session.refresh(p)
    cards = _extract_spec_cards(p, p.summary_json or {})
    cart_card = next(c for c in cards if c["title"] == "CARTRIDGE FILTER")
    assert '20" Big Blue' in dict(cart_card["specs"])["Cartridge Size"]


def test_pfd_toggle_syncs_bom(db_session):
    p = Project(
        proposal_no="TEST-TOGGLE",
        client_name="Toggle Client",
        system_type="BWRO",
        capacity_m3_day=10.0,
        raw_tds_ppm=1200.0,
        lab_params_json={"tds_ppm": 1200.0, "coliform_cfu": 5.0},
        projection_params_json={"feed_flow_m3h": 1.0, "feed_pressure_bar": 10.0},
        field_notes_json={},
    )
    db_session.add(p)
    db_session.flush()
    generate_recommended_bom(db_session, p)
    db_session.refresh(p)

    old_mods = dict(p.active_modules_json)
    assert old_mods.get("uv_sterilizer") is True
    new_mods = {**old_mods, "uv_sterilizer": False}
    p.active_modules_json = new_mods
    sync_bom_with_active_modules(db_session, p, old_mods, new_mods)

    uv_active = [i for i in p.bom_items if i.category_code == "14_UV_STERILIZER" and i.is_active]
    assert len(uv_active) == 0


def test_excel_product_tank_block_and_ppn(db_session, tmp_path: Path):
    p = Project(
        proposal_no="TEST-EXCEL-PPN",
        client_name="Excel Client",
        system_type="BWRO",
        capacity_m3_day=7.2,
        raw_tds_ppm=1800.0,
        lab_params_json={"tds_ppm": 1800.0},
        projection_params_json={"feed_flow_m3h": 0.6, "feed_pressure_bar": 10.0},
        field_notes_json={},
        include_ppn=True,
    )
    db_session.add(p)
    db_session.flush()
    generate_recommended_bom(db_session, p)
    db_session.refresh(p)

    out_xlsx = tmp_path / "test_hpp.xlsx"
    generate_hpp_excel(p, out_path=out_xlsx)

    wb = openpyxl.load_workbook(out_xlsx, data_only=False)
    ws_sum = wb["Ringkasan & HPP"]
    ws_ro = wb["Rekap RO Utama"]

    assert ws_sum["B35"].value == "Tangki Produk & Level Control"
    assert ws_sum["B36"].value == "UV Sterilizer & Post-Treatment"
    assert "PPN 11%" in str(ws_sum["B38"].value)
    assert "GRAND TOTAL" in str(ws_sum["B39"].value)

    tank_blocks = [
        ws_ro.cell(r, 2).value
        for r in range(5, 105)
        if ws_ro.cell(r, 4).value and "penguin" in str(ws_ro.cell(r, 4).value).lower()
    ]
    assert tank_blocks and all(b == "Tangki Produk & Level Control" for b in tank_blocks)
