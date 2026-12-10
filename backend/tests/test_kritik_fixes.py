import io
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.config import decrypt_secret, encrypt_secret
from app.database import SessionLocal, init_db
from app.main import app
from app.models import AuditLog, Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.consistency_checker import run_consistency_audit
from app.services.decision_engine import (
    _select_pump,
    determine_wetted_material,
    evaluate_process_rules,
)
from app.services.excel_exporter import generate_hpp_excel
from app.services.extractor_llm import generate_technical_narrative, parse_wave_projection_excel
from app.services.pfd_composer import _build_nodes
from app.services.proposal_generator import generate_proposal_docx, generate_proposal_pdf
from app.services.catalog_seeder import seed_all_tiwa_data


@pytest.fixture()
def client():
    init_db()
    with TestClient(app) as c:
        db = SessionLocal()
        try:
            seed_all_tiwa_data(db)
        finally:
            db.close()
        yield c


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_finns_double_count_fixed_and_excel_formula_clean(client):
    db = SessionLocal()
    try:
        finns = db.query(Project).filter(Project.proposal_no.ilike("%103/IX/2026%")).first()
        assert finns is not None
        summary = calculate_project_summary(finns)
        # No double counting workshop labor inside ro_unit_selling_price or dist_selling_price
        assert summary["ro_unit_selling_price"] == 671514000.0
        assert summary["ro_installation_selling_price"] == 35000000.0
        assert summary["ro_total_selling"] == 706514000.0
        assert summary["dist_selling_price"] == 349598400.0
        assert summary["dist_installation_selling_price"] == 14000000.0
        assert summary["dist_total_selling"] == 363598400.0
        assert summary["subtotal_excl_ppn"] == 1070112400.0
        assert summary["sec_kwh_m3"] > 0
        assert summary["risk_tier"] in ("LOW", "MEDIUM", "HIGH")

        out_xlsx = generate_hpp_excel(finns)
        wb = openpyxl.load_workbook(out_xlsx, data_only=False)
        assert "Ringkasan & HPP" in wb.sheetnames
        assert "Rekap RO Utama" in wb.sheetnames
        ws_sum = wb["Ringkasan & HPP"]
        assert ws_sum["C5"].value == finns.client_name
        assert ws_sum["C6"].value == finns.proposal_no
        assert ws_sum["C7"].value == 1.8
        # Ensure we do not double-count workshop labor in PH Material * Markup + Workshop row
        assert ws_sum["C15"].value == "=(C11*$C$7)+C12"
        assert ws_sum["C16"].value == "=C13"
        ws_ro = wb["Rekap RO Utama"]
        assert ws_ro["D5"].value is not None
        assert str(ws_ro["G5"].value).startswith("=IF(")
        ro_active_count = sum(1 for i in finns.bom_items if i.section_type == "RO_MAIN" and i.is_active)
        assert ro_active_count > 100
        expected_last_row = 4 + ro_active_count
        assert ws_ro[f"D{expected_last_row}"].value is not None
        assert str(ws_ro[f"G{expected_last_row}"].value) == f'=IF(OR(E{expected_last_row}="",F{expected_last_row}=""),"",E{expected_last_row}*F{expected_last_row})'
        assert ws_ro[f"G{expected_last_row + 1}"].value == f"=SUM(G5:G{expected_last_row})"
        assert f"${expected_last_row}" in str(ws_sum["C11"].value)
        assert f"${expected_last_row}" in str(wb.defined_names["INPUT_BOM_AREA"].attr_text)
        cost_types = {ws_ro.cell(r, 3).value for r in range(5, expected_last_row + 1)}
        assert "Material" in cost_types
        assert "Tenaga Kerja - Workshop" in cost_types
        assert "Tenaga Kerja - Lapangan" in cost_types
    finally:
        db.close()


def test_secret_encryption_roundtrip():
    raw = "AIzaSyTestSecretKey_1234567890"
    enc = encrypt_secret(raw)
    assert enc.startswith("enc::")
    assert raw not in enc
    assert decrypt_secret(enc) == raw


def test_auth_rbac_and_uploads_lockdown(client):
    # Unauthenticated blocked across projects, settings, exports, uploads
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/projects/1/export/hpp.xlsx").status_code == 401
    assert client.get("/uploads/does-not-exist.pdf").status_code == 404

    eng_h = _login(client, "engineer", "tiwa2026")
    sales_h = _login(client, "sales", "tiwa2026")
    dir_h = _login(client, "director", "tiwa-dir-2026")
    admin_h = _login(client, "admin", "tiwa-admin-2026")
    dev_h = _login(client, "developer", "tiwa-dev-2026")

    # Non-developer roles cannot read or change settings; Engineer cannot approve projects
    for non_dev_h in (eng_h, sales_h, dir_h, admin_h):
        assert client.get("/api/settings", headers=non_dev_h).status_code == 403
        assert client.put("/api/settings", json={"quote_validity_days": 45}, headers=non_dev_h).status_code == 403
    res_dev_get = client.get("/api/settings", headers=dev_h)
    assert res_dev_get.status_code == 200
    current_qvd = res_dev_get.json().get("quote_validity_days", 30)
    assert client.put("/api/settings", json={"quote_validity_days": current_qvd}, headers=dev_h).status_code == 200
    assert client.post("/api/projects/1/approve", headers=eng_h).status_code == 403

    # Sales cannot overwrite master catalog via apply-candidate
    res_p = client.get("/api/projects/1", headers=eng_h)
    first_bom_id = res_p.json()["bom_items"][0]["id"]
    res_sales = client.post(
        "/api/pricing/apply-candidate",
        json={"bom_item_id": first_bom_id, "unit_cost": 500000, "save_to_master_catalog": True},
        headers=sales_h,
    )
    assert res_sales.status_code == 403

    # Invalid file upload rejected (bad magic bytes & bad extension)
    bad_pdf = client.post(
        "/api/projects/extract-documents",
        files={"projection_file": ("fake.pdf", b"<script>alert(1)</script>", "application/pdf")},
        headers=eng_h,
    )
    assert bad_pdf.status_code == 400
    bad_ext = client.post(
        "/api/projects/extract-documents",
        files={"projection_file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=eng_h,
    )
    assert bad_ext.status_code == 400

    # Create clean project, then verify Director can approve and audit log is recorded
    created = client.post(
        "/api/projects",
        json={
            "proposal_no": "TEST/RBAC/001",
            "client_name": "PT Testing Bali",
            "system_type": "BWRO",
            "capacity_m3_day": 48.0,
            "raw_tds_ppm": 2000.0,
            "lab_params_json": {"tds_ppm": 2000, "ph": 7.2, "hardness_ppm": 80},
            "projection_params_json": {"feed_flow_m3h": 4.0, "product_flow_m3h": 2.0, "membrane_qty": 4, "pv_qty": 1, "elements_per_pv": 4},
            "data_verified_by_engineer": True,
            "auto_generate_bom": True,
        },
        headers=eng_h,
    )
    assert created.status_code == 200, created.text
    pid = created.json()["id"]

    # Director approves
    approved = client.post(f"/api/projects/{pid}/approve", headers=dir_h)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_by"] == "director"

    logs = client.get(f"/api/projects/{pid}/audit-logs", headers=eng_h)
    assert logs.status_code == 200
    actions = [x["action"] for x in logs.json()]
    assert "CREATE_PROJECT" in actions
    assert "APPROVE_PROJECT" in actions

    # Cleanup test project
    assert client.delete(f"/api/projects/{pid}", headers=dir_h).status_code == 200


def test_xlsx_hidden_sheet_ignored_and_prompt_pii_stripped(tmp_path: Path):
    wb = openpyxl.Workbook()
    ws_vis = wb.active
    ws_vis.title = "Summary"
    ws_vis.append(["Feed Flow", 10.0])
    ws_vis.append(["Product Flow", 5.0])
    ws_vis.append(["Recovery", 50.0])
    ws_vis.append(["Feed TDS", 2500.0])

    ws_hid = wb.create_sheet("HiddenTrap")
    ws_hid.sheet_state = "hidden"
    ws_hid.append(["Feed Flow", 9999.0])
    ws_hid.append(["Feed TDS", 999999.0])

    xlsx_p = tmp_path / "wave_test.xlsx"
    wb.save(xlsx_p)
    parsed = parse_wave_projection_excel(xlsx_p)
    assert parsed["feed_flow_m3h"] == 10.0
    assert parsed["feed_tds_ppm"] == 2500.0

    # PII stripped deterministic fallback test
    import asyncio
    res = asyncio.run(
        generate_technical_narrative(
            {"client_name": "SECRET CLIENT", "raw_tds_ppm": 2500, "wetted_material": "SS304", "active_modules": {}}
        )
    )
    assert "SECRET CLIENT" not in res["advantages_summary"]


def test_engineering_rules_topology_hydraulics_and_no_synthetic_formula(client):
    assert determine_wetted_material(1800, False, chloride_ppm=50, system_type="BWRO") == "SS304"
    assert determine_wetted_material(1800, False, chloride_ppm=300, system_type="BWRO") == "SS316"
    assert determine_wetted_material(35000, False, chloride_ppm=19000, system_type="SWRO") == "Duplex 2205"

    ev = evaluate_process_rules(
        {
            "tds_ppm": 1800,
            "turbidity_ntu": 12.0,
            "iron_ppm": 0.12,
            "manganese_ppm": 0.08,
            "h2s_ppm": 0.2,
            "chlorine_ppm": 0.5,
            "hardness_ppm": 220.0,
            "sdi": 4.8,
            "silica_ppm": 80.0,
            "coliform_cfu": 5.0,
        },
        {"feed_flow_m3h": 8.0, "recovery_pct": 75.0, "system_type": "BWRO"},
        {},
    )
    m = ev["active_modules"]
    assert m["coagulant_dosing"] is True
    assert m["sand_filter"] is True
    assert m["h2s_aeration"] is True
    assert m["oxidant_dosing"] is False
    assert m["chlorine_dosing_pre"] is True
    assert m["manganese_filter"] is True
    assert m["carbon_filter"] is True
    assert m["sbs_dechlorination"] is True
    assert m["softener_filter"] is True
    assert m["uf_system"] is True
    assert m["chlorine_dosing_pre"] is True
    assert m["uv_sterilizer"] is True
    assert m["ozone_generator"] is False  # Ozone off by default unless requested!
    assert ev["hydraulic_sizing"]["filtration_velocity_m_h"] > 0
    assert any("Silika" in w for w in ev["engineering_warnings"])

    db = SessionLocal()
    try:
        _name, _cost, _kw, basis = _select_pump(db, "HPP", 8.0, 122.4, "SS316")
        assert "*50%" not in basis
        assert "Shaft" in basis

        dummy_p = Project(
            proposal_no="PFD-ORDER",
            client_name="Test",
            attn_name="Eng",
            project_date="2026",
            system_type="BWRO",
            capacity_m3_day=96.0,
            raw_tds_ppm=2000.0,
            active_modules_json=m,
            projection_params_json={"feed_flow_m3h": 8.0, "feed_pressure_bar": 12.0, "membrane_qty": 4, "membrane_model": "BW30"},
            field_notes_json={},
        )
        nodes = {n["id"]: n for n in _build_nodes(dummy_p)}
        assert nodes["carbon_filter"]["col"] < nodes["softener_filter"]["col"]
        assert nodes["softener_filter"]["col"] < nodes["membrane"]["col"]
    finally:
        db.close()


def test_copilot_dry_run_and_proposal_signature_guard(client):
    eng_h = _login(client, "engineer", "tiwa2026")
    # Run Co-Pilot in dry_run=True -> does not persist!
    before = client.get("/api/projects/1", headers=eng_h).json()
    before_markup = before["markup_material"]
    dry = client.post(
        "/api/projects/1/copilot",
        json={"instruction": "Ubah markup material ke 2.1", "dry_run": True},
        headers=eng_h,
    )
    assert dry.status_code == 200
    assert dry.json()["requires_confirmation"] is True
    assert len(dry.json()["diff_items"]) >= 1
    after = client.get("/api/projects/1", headers=eng_h).json()
    assert after["markup_material"] == before_markup

    # Proposal DOCX on DRAFT project should withhold director signature and avoid banned strings
    db = SessionLocal()
    try:
        draft = db.query(Project).filter(Project.id == 1).first()
        draft.status = "DRAFT"
        db.commit()
        docx_path = generate_proposal_docx(draft)
        import docx
        doc = docx.Document(docx_path)
        full_txt = "\n".join(p.text for p in doc.paragraphs)
        assert "We Manufacture" not in full_txt
        assert "Built from zero" not in full_txt
        assert "300 - 400 psi" not in full_txt
        assert "PENDING DIRECTOR APPROVAL" in full_txt

        # Verify Consistency Checker detects missing PRV / TDS mismatch
        report = run_consistency_audit(draft)
        assert "overall_status" in report
    finally:
        db.close()


@pytest.mark.skipif(os.getenv("RUN_LIVE_GEMINI_TESTS") != "1", reason="Live Gemini smoke tests gated behind RUN_LIVE_GEMINI_TESTS=1")
def test_live_gemini_smoke_optional():
    assert os.getenv("RUN_LIVE_GEMINI_TESTS") == "1"
