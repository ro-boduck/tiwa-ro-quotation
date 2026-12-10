"""Unit tests for the Hybrid Decision Model + LLM BoM Planner architecture."""
from __future__ import annotations

import asyncio
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import RuntimeSettings
from app.database import Base
from app.models import MasterItem, Project
from app.services import bom_planner_llm
from app.services.consistency_checker import run_consistency_audit
from app.services.decision_engine import generate_recommended_bom_hybrid


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        catalog = [
            MasterItem(sku_code="SKU-SKID-SS304", category_code="01_SKID", category_name="Skid", standard_name="Hollow SS 50 x 50 (SS304)", unit="pcs", unit_cost=714000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PVC-PIPE-35", category_code="02_PIPA_PVC", category_name="Pipa PVC", standard_name='Pipa PVC Rucika AW DN35 (1 1/4") x 4M', unit="pcs", unit_cost=89500.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PPR-PIPE-32", category_code="05_MATERIAL_PPR_HPP", category_name="Pipa PPR HPP", standard_name='Pipa PP-R Rucika PN20 DN32 (1") x 4M (HPP)', unit="pcs", unit_cost=262400.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PPR-ELB-32", category_code="05_MATERIAL_PPR_HPP", category_name="Pipa PPR HPP", standard_name='Elbow PPR PN20 1"', unit="pcs", unit_cost=28800.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-FEED-PUMP", category_code="10_POMPA_MOTOR", category_name="Pompa", standard_name="Feed Pump CNP CHLF 2-50 (2 m3/h @ 40m, 0.75kW, SS304)", unit="unit", unit_cost=4650000.0, specs_json={"power_kw": 0.75}, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-HPP-PUMP", category_code="10_POMPA_MOTOR", category_name="Pompa", standard_name="HPP Pump CNP CDMF 1-17 (1 m3/h @ 120m, 1.1kW, SS304)", unit="unit", unit_cost=7600000.0, specs_json={"power_kw": 1.1}, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-MEM-4040", category_code="09_MEMBRANE_HOUSING", category_name="Membrane", standard_name="Membrane DuPont BW30-4040", unit="pcs", unit_cost=3500000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PV-4040", category_code="09_MEMBRANE_HOUSING", category_name="Membrane", standard_name="Housing Membrane 4 inch 2 Element Pureline", unit="pcs", unit_cost=4500000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-TDS-MON", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name="In-line TDS Monitor", unit="unit", unit_cost=1450000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PRV-304", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name="Pressure Relief Valve (PRV) SS304", unit="pcs", unit_cost=1850000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-NV-316", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name='Needle Valve SS316 1"', unit="pcs", unit_cost=850000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-MV-1", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name="Motorized Ball Valve SS304 Q911F-16P G1", unit="pcs", unit_cost=1800000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PG-LP", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name="Pressure Gauge 0-10 bar SS316", unit="pcs", unit_cost=215000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-PG-HP", category_code="15_INSTRUMENT_VALVE", category_name="Instrument", standard_name="Pressure Gauge 0-25 bar SS316", unit="pcs", unit_cost=215000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-LABOR-WS", category_code="16_CAT_OZONE_LAIN_LABOR", category_name="Labor", standard_name="Pekerjaan di workshop 10 hari x 3 orang", unit="hari", unit_cost=600000.0, price_source="HISTORICAL_HPP"),
            MasterItem(sku_code="SKU-LABOR-FLD", category_code="16_CAT_OZONE_LAIN_LABOR", category_name="Labor", standard_name="Installasi di lapangan 10 hari x 5 orang", unit="hari", unit_cost=1250000.0, price_source="HISTORICAL_HPP"),
        ]
        db.add_all(catalog)
        db.commit()
        yield db
    finally:
        db.close()


def _sample_project(proposal_no: str = "HYB-72-001") -> Project:
    return Project(
        proposal_no=proposal_no,
        client_name="Villa Hybrid Test",
        system_type="BWRO",
        capacity_m3_day=7.2,
        raw_tds_ppm=1800.0,
        lab_params_json={"tds_ppm": 1800.0, "turbidity_ntu": 0.4},
        projection_params_json={
            "feed_flow_m3h": 0.72,
            "product_flow_m3h": 0.36,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 10.0,
            "membrane_qty": 2,
            "pv_qty": 1,
            "elements_per_pv": 2,
        },
        field_notes_json={"skid_material": "SS304"},
    )


def _base_valid_plan_items() -> list[dict]:
    return [
        {"category_code": "01_SKID", "sku_code": "SKU-SKID-SS304", "qty": 3, "unit": "pcs", "reason": "SS304 skid"},
        {"category_code": "02_PIPA_PVC", "sku_code": "SKU-PVC-PIPE-35", "qty": 3, "unit": "pcs", "reason": "PVC DN35"},
        {"category_code": "05_MATERIAL_PPR_HPP", "sku_code": "SKU-PPR-PIPE-32", "qty": 2, "unit": "pcs", "reason": "PPR 1 inch"},
        {"category_code": "05_MATERIAL_PPR_HPP", "sku_code": "SKU-PPR-ELB-32", "qty": 4, "unit": "pcs", "reason": "Elbow PPR 1 inch"},
        {"category_code": "10_POMPA_MOTOR", "sku_code": "SKU-FEED-PUMP", "qty": 1, "unit": "unit", "reason": "Feed pump"},
        {"category_code": "10_POMPA_MOTOR", "sku_code": "SKU-HPP-PUMP", "qty": 1, "unit": "unit", "reason": "HPP pump"},
        {"category_code": "09_MEMBRANE_HOUSING", "sku_code": "SKU-MEM-4040", "qty": 2, "unit": "pcs", "reason": "BW30-4040"},
        {"category_code": "09_MEMBRANE_HOUSING", "sku_code": "SKU-PV-4040", "qty": 1, "unit": "pcs", "reason": "PV 4040"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-TDS-MON", "qty": 1, "unit": "unit", "reason": "TDS monitor"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-PRV-304", "qty": 1, "unit": "pcs", "reason": "PRV safety"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-NV-316", "qty": 1, "unit": "pcs", "reason": "Needle valve"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-MV-1", "qty": 2, "unit": "pcs", "reason": "Auto flush MV"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-PG-LP", "qty": 4, "unit": "pcs", "reason": "PG 0-10 bar"},
        {"category_code": "15_INSTRUMENT_VALVE", "sku_code": "SKU-PG-HP", "qty": 1, "unit": "pcs", "reason": "PG 0-25 bar"},
        {"category_code": "16_CAT_OZONE_LAIN_LABOR", "sku_code": "SKU-LABOR-WS", "qty": 10, "unit": "hari", "reason": "Workshop"},
        {"category_code": "16_CAT_OZONE_LAIN_LABOR", "sku_code": "SKU-LABOR-FLD", "qty": 10, "unit": "hari", "reason": "Field"},
    ]


def test_hybrid_planner_happy_path_and_db_price_authority(db_session, monkeypatch):
    p = _sample_project("HYB-HAPPY-01")
    db_session.add(p)
    db_session.flush()

    monkeypatch.setattr(
        bom_planner_llm,
        "load_settings",
        lambda: RuntimeSettings(bom_planner_mode="hybrid", bom_planner_max_retries=1),
    )
    monkeypatch.setattr(
        bom_planner_llm,
        "call_gemini_decision_sync",
        lambda *_args, **_kwargs: {"sand_filter": {"score": 0.9}},
    )

    async def _mock_llm_json(*_args, **_kwargs):
        return {
            "final_modules": {"sand_filter": True, "carbon_filter": True, "antiscalant_dosing": True},
            "engineering_summary": "7.2 CMD BWRO proportional SS304 plan",
            "items": _base_valid_plan_items(),
        }

    monkeypatch.setattr(bom_planner_llm, "call_llm_json", _mock_llm_json)

    rows = asyncio.run(generate_recommended_bom_hybrid(db_session, p))
    assert len(rows) == len(_base_valid_plan_items())
    hpp_row = next(r for r in rows if "CDMF 1-17" in r.item_name)
    assert hpp_row.unit_cost == 7600000.0
    assert hpp_row.power_kw == 1.1
    assert p.summary_json["design_basis"]["planner_mode"] == "HYBRID_DECISION_LLM"
    assert p.summary_json["design_basis"]["self_correction_attempts"] == 0


def test_hybrid_planner_qa_self_correction_loop(db_session, monkeypatch):
    p = _sample_project("HYB-RETRY-02")
    db_session.add(p)
    db_session.flush()

    monkeypatch.setattr(
        bom_planner_llm,
        "load_settings",
        lambda: RuntimeSettings(bom_planner_mode="hybrid", bom_planner_max_retries=1),
    )
    monkeypatch.setattr(bom_planner_llm, "call_gemini_decision_sync", lambda *_a, **_kw: None)

    calls: list[str] = []

    async def _mock_llm_retry(prompt: str, **_kwargs):
        calls.append(prompt)
        items = _base_valid_plan_items()
        if len(calls) == 1:
            # First attempt omits Needle Valve -> triggers MISSING_NEEDLE_VALVE CRITICAL
            items = [it for it in items if it["sku_code"] != "SKU-NV-316"]
        return {
            "final_modules": {"sand_filter": True, "carbon_filter": True},
            "engineering_summary": "Recovered with Needle Valve",
            "items": items,
        }

    monkeypatch.setattr(bom_planner_llm, "call_llm_json", _mock_llm_retry)

    rows = asyncio.run(generate_recommended_bom_hybrid(db_session, p))
    assert len(calls) == 2
    assert "MISSING_NEEDLE_VALVE" in calls[1]
    assert p.summary_json["design_basis"]["planner_mode"] == "HYBRID_DECISION_LLM"
    assert p.summary_json["design_basis"]["self_correction_attempts"] == 1
    assert run_consistency_audit(p, rows)["critical_count"] == 0


def test_hybrid_planner_deterministic_fallback_when_llm_unavailable(db_session, monkeypatch):
    p = _sample_project("HYB-FALLBACK-03")
    db_session.add(p)
    db_session.flush()

    monkeypatch.setattr(
        bom_planner_llm,
        "load_settings",
        lambda: RuntimeSettings(bom_planner_mode="hybrid", bom_planner_max_retries=1),
    )
    monkeypatch.setattr(bom_planner_llm, "call_gemini_decision_sync", lambda *_a, **_kw: None)

    async def _mock_llm_none(*_args, **_kwargs):
        return None

    monkeypatch.setattr(bom_planner_llm, "call_llm_json", _mock_llm_none)

    rows = asyncio.run(generate_recommended_bom_hybrid(db_session, p))
    assert len(rows) > 0
    assert p.summary_json["design_basis"]["planner_mode"] == "DETERMINISTIC"
    assert run_consistency_audit(p, rows)["critical_count"] == 0
