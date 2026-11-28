from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RAW_DATA_DIR, load_settings
from app.services.decision_engine import determine_wetted_material, evaluate_process_rules
from app.services.extractor_llm import call_llm_json, parse_projection_file


def test_material_upgrade_rule() -> None:
    assert determine_wetted_material(2000.0, is_coastal_corrosive=False) == "SS304"
    assert determine_wetted_material(3000.0, is_coastal_corrosive=False) == "SS316"
    assert determine_wetted_material(5000.0, is_coastal_corrosive=False) == "SS316"
    assert determine_wetted_material(1200.0, is_coastal_corrosive=True) == "SS316"


def test_process_rules_activation() -> None:
    eval_res = evaluate_process_rules(
        lab_params={
            "tds_ppm": 3500.0,
            "turbidity_ntu": 3.5,
            "chlorine_ppm": 0.25,
            "hardness_ppm": 120.0,
            "coliform_cfu": 5.0,
        },
        projection_params={"lsi": 0.2},
        field_notes={"include_distribution_system": True},
    )
    mods = eval_res["active_modules"]
    assert eval_res["wetted_material"] == "SS316"
    assert mods["sand_filter"] is True
    assert mods["carbon_filter"] is True
    assert mods["antiscalant_dosing"] is True
    assert mods["chlorine_dosing_pre"] is True
    assert mods["ozone_generator"] is False
    assert mods["uv_sterilizer"] is True
    assert mods["distribution_pump"] is True


def test_filter_media_selection_softener_and_manganese() -> None:
    # High hardness (>= 150 ppm CaCO3 / kapur) + high Iron/Manganese
    eval_res = evaluate_process_rules(
        lab_params={
            "tds_ppm": 1800.0,
            "turbidity_ntu": 2.4,
            "chlorine_ppm": 0.2,
            "hardness_ppm": 260.0,
            "iron_ppm": 0.8,
            "manganese_ppm": 0.25,
            "coliform_cfu": 0.0,
        },
        projection_params={"feed_flow_m3h": 8.0, "lsi": 0.4},
        field_notes={"is_coastal_corrosive": False},
    )
    mods = eval_res["active_modules"]
    assert mods["sand_filter"] is True
    assert mods["manganese_filter"] is True
    assert mods["carbon_filter"] is True
    assert mods["softener_filter"] is True
    assert mods["antiscalant_dosing"] is True

    media_keys = {m["module_key"]: m for m in eval_res["recommended_filter_media"]}
    assert "softener_filter" in media_keys
    assert "Resin Kation" in media_keys["softener_filter"]["media_name"]
    assert "S.M Softener" in media_keys["softener_filter"]["valve_type"]
    assert "manganese_filter" in media_keys
    assert "Ferrolite" in media_keys["manganese_filter"]["media_name"]


def test_wave_pdf_parser_finns_and_parewa() -> None:
    finns_pdf = RAW_DATA_DIR / "SUMMARY export Projection Finns Beach Club VIP Area BWRO 96 CMD 2000 ppm.pdf"
    parewa_pdf = RAW_DATA_DIR / "SUMMARY Export Projection Parewa Catering BWRO 6 CMD 2000 ppm.pdf"
    f_res = parse_projection_file(finns_pdf)
    assert f_res["feed_flow_m3h"] == 8.0
    assert f_res["product_flow_m3h"] == 4.0
    assert f_res["recovery_pct"] == 50.0
    assert f_res["feed_tds_ppm"] == 2000.0
    assert abs(f_res["permeate_tds_ppm"] - 18.39) < 0.05
    assert "BW30" in f_res["membrane_model"]
    assert f_res["membrane_qty"] == 4

    p_res = parse_projection_file(parewa_pdf)
    assert p_res["feed_flow_m3h"] == 1.0
    assert p_res["product_flow_m3h"] == 0.25
    assert p_res["recovery_pct"] == 25.0
    assert "BW30-4040" in p_res["membrane_model"]
    assert p_res["membrane_qty"] == 2


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS") != "1",
    reason="Live Gemini API tests disabled by default; set RUN_LIVE_GEMINI_TESTS=1 to run.",
)
def test_gemini_3_5_flash_lite_and_decision_1_live() -> None:
    s = load_settings()
    assert s.gemini_model == "gemini-3.5-flash-lite"
    assert s.gemini_decision_model == "gemini-decision-1"
    assert s.gemini_api_key

    # 1. Live Decisions API (gemini-decision-1)
    eval_res = evaluate_process_rules(
        lab_params={"tds_ppm": 5000.0, "turbidity_ntu": 3.5, "hardness_ppm": 120.0, "coliform_cfu": 2.0},
        projection_params={"lsi": 0.2},
        field_notes={"is_coastal_corrosive": True},
    )
    assert eval_res["decision_model_used"] == "gemini-decision-1"
    scores = eval_res["decision_model_scores"]
    assert scores["wetted_material"]["choice"] == "SS316"
    assert scores["sand_filter"]["noul"] > 0.5

    # 2. Live Generative JSON API (gemini-3.5-flash-lite)
    res = asyncio.run(
        call_llm_json('Return JSON exactly with {"ok": true, "model": "gemini-3.5-flash-lite"}')
    )
    assert isinstance(res, dict)
    assert res.get("ok") is True
