from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal
from app.models import Project
from app.services.calculator import calculate_project_summary


def test_finns_96cmd_2000ppm_exact_tiwa_calculation() -> None:
    with SessionLocal() as db:
        p = db.query(Project).filter(Project.proposal_no == "BWRO 103/IX/2026").first()
        assert p is not None, "Seeded reference project BWRO 103/IX/2026 must exist"
        s = calculate_project_summary(p)
        assert s["ro_material_hpp"] == 367_730_000.0
        assert s["ro_labor_workshop"] == 9_600_000.0
        assert s["ro_labor_field"] == 35_000_000.0
        assert s["ro_labor_total"] == 44_600_000.0
        assert s["ro_total_hpp"] == 412_330_000.0
        assert s["ro_unit_selling_price"] == 671_514_000.0
        assert s["ro_installation_selling_price"] == 35_000_000.0
        assert s["ro_total_selling"] == 706_514_000.0
        assert s["dist_material_hpp"] == 191_888_000.0
        assert s["dist_labor_total"] == 18_200_000.0
        assert s["dist_selling_price"] == 349_598_400.0
        assert s["dist_installation_selling_price"] == 14_000_000.0
        assert s["dist_total_selling"] == 363_598_400.0
        assert s["subtotal_excl_ppn"] == 1_070_112_400.0
        assert s["unpriced_active_items_count"] == 0
        assert s["pdf_export_locked"] is False


def test_sdd_standard_formula_mode() -> None:
    with SessionLocal() as db:
        p = db.query(Project).filter(Project.proposal_no == "BWRO 103/IX/2026").first()
        assert p is not None
        original_mode = p.pricing_mode
        p.pricing_mode = "SDD_STANDARD"
        s = calculate_project_summary(p)
        expected_ro = round((367_730_000.0 * 1.8) + (44_600_000.0 * 2.0), 2)
        assert s["ro_unit_selling_price"] == expected_ro
        assert s["ro_installation_selling_price"] == 0.0
        p.pricing_mode = original_mode
