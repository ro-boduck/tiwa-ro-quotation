from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app


def test_end_to_end_api_exports_and_zero_price_guardrail() -> None:
    with TestClient(app) as client:
        # 1. Health check & login
        assert client.get("/api/health").status_code == 200
        login_res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
        projects = client.get("/api/projects", headers=headers).json()
        assert len(projects) >= 3

        finns = next(p for p in projects if p["proposal_no"] == "BWRO 103/IX/2026")
        pid = finns["id"]

        # 2. Export PFD SVG, PFD Draw.io, PFD PNG, Excel HPP, Proposal DOCX & PDF on seeded Finns project
        r_svg = client.get(f"/api/projects/{pid}/export/pfd.svg", headers=headers)
        assert r_svg.status_code == 200
        assert "<svg" in r_svg.text

        r_drawio = client.get(f"/api/projects/{pid}/export/pfd.drawio", headers=headers)
        assert r_drawio.status_code == 200
        assert "<mxfile" in r_drawio.text

        r_png = client.get(f"/api/projects/{pid}/export/pfd.png", headers=headers)
        assert r_png.status_code == 200
        assert len(r_png.content) > 5000

        r_xlsx = client.get(f"/api/projects/{pid}/export/hpp.xlsx", headers=headers)
        assert r_xlsx.status_code == 200
        tmp_xlsx = Path("data/exports/test_verify_hpp.xlsx")
        tmp_xlsx.write_bytes(r_xlsx.content)
        wb = openpyxl.load_workbook(tmp_xlsx, data_only=False)
        assert "Ringkasan & HPP" in wb.sheetnames
        assert "Rekap RO Utama" in wb.sheetnames
        assert "Distribusi" in wb.sheetnames
        assert "INPUT_KLIEN" in wb.defined_names
        assert "OUTPUT_TOTAL_RO" in wb.defined_names
        # Ensure live Excel formulas exist across template sheets
        ws = wb["Rekap RO Utama"]
        formulas = [
            ws.cell(r, c).value
            for r in range(1, ws.max_row + 1)
            for c in (1, 6, 7)
            if isinstance(ws.cell(r, c).value, str) and ws.cell(r, c).value.startswith("=")
        ]
        assert len(formulas) > 100
        ws_sum = wb["Ringkasan & HPP"]
        sum_formulas = [
            ws_sum.cell(r, c).value
            for r in range(1, ws_sum.max_row + 1)
            for c in (3, 4)
            if isinstance(ws_sum.cell(r, c).value, str) and ws_sum.cell(r, c).value.startswith("=")
        ]
        assert len(sum_formulas) >= 30

        r_docx = client.get(f"/api/projects/{pid}/export/proposal.docx", headers=headers)
        assert r_docx.status_code == 200
        assert len(r_docx.content) > 10000

        r_pdf = client.get(f"/api/projects/{pid}/export/proposal.pdf", headers=headers)
        assert r_pdf.status_code == 200
        assert r_pdf.content[:4] == b"%PDF"

        r_pdf_rab = client.get(f"/api/projects/{pid}/export/proposal.pdf?include_rab=true", headers=headers)
        assert r_pdf_rab.status_code == 200
        assert len(r_pdf_rab.content) > len(r_pdf.content)

        r_pdf_en = client.get(f"/api/projects/{pid}/export/proposal.pdf?lang=en", headers=headers)
        assert r_pdf_en.status_code == 200
        assert r_pdf_en.content[:4] == b"%PDF"

        # 3. Create new custom project with High TDS (4500 ppm) & verify Zero-Price Guardrail + Co-Pilot
        create_res = client.post(
            "/api/projects",
            json={
                "proposal_no": "BWRO 999/TEST/2026",
                "client_name": "PT TEST RESORT BALI",
                "attn_name": "Bpk. Made",
                "system_type": "BWRO",
                "capacity_m3_day": 48.0,
                "raw_tds_ppm": 4500.0,
                "lab_params_json": {"tds_ppm": 4500.0, "turbidity_ntu": 2.5, "chlorine_ppm": 0.2},
                "projection_params_json": {"feed_flow_m3h": 4.0, "product_flow_m3h": 2.0, "recovery_pct": 50.0, "feed_pressure_bar": 15.0, "membrane_qty": 4, "pv_qty": 2, "elements_per_pv": 2},
                "field_notes_json": {"include_distribution_system": False},
            },
            headers=headers,
        )
        assert create_res.status_code == 200
        new_p = create_res.json()
        new_id = new_p["id"]
        assert any("SS316" in b["item_name"] for b in new_p["bom_items"] if b["category_code"] == "10_POMPA_MOTOR")

        # Add a custom Rp 0 item -> MUST trigger Zero-Price Guardrail on PDF export (HTTP 422)
        add_zero = client.post(
            f"/api/projects/{new_id}/bom",
            json={
                "section_type": "RO_MAIN",
                "category_code": "15_INSTRUMENT_VALVE",
                "item_name": "Sensor Khusus ORP Analyzer Custom",
                "qty": 1,
                "unit": "pcs",
                "unit_cost": 0,
            },
            headers=headers,
        )
        assert add_zero.status_code == 200
        zero_bom_id = add_zero.json()["bom_items"][-1]["id"]
        assert add_zero.json()["summary_json"]["pdf_export_locked"] is True

        blocked_pdf = client.get(f"/api/projects/{new_id}/export/proposal.pdf", headers=headers)
        assert blocked_pdf.status_code == 422
        assert "ZERO_PRICE_GUARDRAIL" in blocked_pdf.json()["detail"]

        # Resolve price via Marketplace apply -> unlocks PDF export
        search_res = client.post("/api/pricing/search", json={"query": "Pressure Switch Danfoss"}, headers=headers)
        assert search_res.status_code == 200
        assert len(search_res.json()["candidates"]) >= 1

        apply_res = client.post(
            "/api/pricing/apply-candidate",
            json={
                "bom_item_id": zero_bom_id,
                "unit_cost": 1850000.0,
                "shipping_cost": 50000.0,
                "price_status": "MARKETPLACE",
                "source_url": "https://www.tokopedia.com/example-orp",
                "save_to_master_catalog": True,
            },
            headers=headers,
        )
        assert apply_res.status_code == 200
        assert apply_res.json()["summary"]["pdf_export_locked"] is False

        unlocked_pdf = client.get(f"/api/projects/{new_id}/export/proposal.pdf", headers=headers)
        assert unlocked_pdf.status_code == 200
        assert unlocked_pdf.content[:4] == b"%PDF"

        # 4. Test Co-Pilot command
        cp_res = client.post(
            f"/api/projects/{new_id}/copilot",
            json={"instruction": "Tambahkan modul UV Sterilizer dan ubah markup material ke 1.85"},
            headers=headers,
        )
        assert cp_res.status_code == 200
        assert cp_res.json()["project"]["markup_material"] == 1.85
        assert cp_res.json()["project"]["active_modules_json"]["uv_sterilizer"] is True

        # Clean up temporary test project
        assert client.delete(f"/api/projects/{new_id}", headers=headers).status_code == 200


def test_project_brief_parse_and_field_notes_narrative() -> None:
    with TestClient(app) as client:
        login_res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        brief_res = client.post(
            "/api/projects/parse-brief",
            json={
                "notes": (
                    "Klien Hotel Ombak Pesisir di pinggir pantai butuh BWRO 50 m3/hari "
                    "TDS 3500 ppm, listrik 1 phase 220V, air sumur bor agak keruh dan berbau besi, "
                    "sertakan UV sterilizer dan pompa distribusi."
                ),
                "current_system_type": "BWRO",
                "current_capacity_m3_day": 96.0,
            },
            headers=headers,
        )
        assert brief_res.status_code == 200
        parsed = brief_res.json()
        assert parsed["system_type"] == "BWRO"
        assert parsed["capacity_m3_day"] == 50.0
        assert parsed["raw_tds_ppm"] == 3500.0
        assert parsed["source_water_type"] == "BOREHOLE"
        assert parsed["power_supply"] == "1ph_220v"
        assert parsed["is_coastal_corrosive"] is True
        assert parsed["include_distribution_system"] is True
        assert parsed["recommended_modules"].get("uv_sterilizer") is True
        assert parsed["recommended_modules"].get("sand_filter") is True
        assert parsed["recommended_modules"].get("manganese_filter") is True
        assert len(parsed["applied_points"]) >= 4

        create_res = client.post(
            "/api/projects",
            json={
                "proposal_no": "TEST-BRIEF-01",
                "client_name": "PT TEST BRIEF",
                "system_type": "BWRO",
                "capacity_m3_day": 50.0,
                "raw_tds_ppm": 3500.0,
                "pricing_mode": "TIWA_ACTUAL",
                "field_notes_json": {
                    "power_supply": "1ph_220v",
                    "is_coastal_corrosive": True,
                    "include_distribution_system": True,
                    "notes": "Lokasi pesisir pantai dengan ruang panel terbatas dan permintaan UV post-treatment.",
                },
                "auto_generate_bom": True,
            },
            headers=headers,
        )
        assert create_res.status_code == 200
        created = create_res.json()
        assert created["field_notes_json"]["notes"].startswith("Lokasi pesisir pantai")
        assert created["narrative_json"]["treatment_justification"]
        assert client.delete(f"/api/projects/{created['id']}", headers=headers).status_code == 200


def test_quotation_uses_deepseek_high_thinking(monkeypatch) -> None:
    import asyncio
    import httpx
    from app.config import RuntimeSettings
    from app.services import extractor_llm

    captured: list[dict] = []

    class _MockResponse:
        def __init__(self, payload: dict):
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    class _MockAsyncClient:
        def __init__(self, timeout: float | None = None):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict, json: dict):
            captured.append({"url": url, "json": json, "timeout": self.timeout})
            return _MockResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "<think>internal reasoning omitted</think>\n"
                                    '{"advantages_summary": "BWRO SS316 high reliability", '
                                    '"treatment_justification": "Silica sand and UV sterilizer applied."}'
                                )
                            }
                        }
                    ]
                }
            )

    monkeypatch.setattr(httpx, "AsyncClient", _MockAsyncClient)
    monkeypatch.setattr(
        extractor_llm,
        "load_settings",
        lambda: RuntimeSettings(
            llm_provider="openrouter",
            openrouter_api_key="sk-or-test",
            gemini_api_key="",
            openai_api_key="",
            quotation_llm_model="deepseek/deepseek-v4.1-flash",
            deepseek_reasoning_effort="high",
        ),
    )

    out = asyncio.run(
        extractor_llm.generate_technical_narrative(
            {
                "system_type": "BWRO",
                "capacity_m3_day": 50,
                "raw_tds_ppm": 3500,
                "wetted_material": "SS316",
                "is_coastal_corrosive": True,
                "field_notes": "Lokasi pesisir butuh UV",
            }
        )
    )
    assert out["advantages_summary"] == "BWRO SS316 high reliability"
    assert len(captured) == 1
    assert captured[0]["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured[0]["json"]["model"] == "deepseek/deepseek-v4.1-flash"
    assert captured[0]["json"]["reasoning"] == {"effort": "high", "exclude": True}
    assert captured[0]["json"]["max_tokens"] == 8192
    msgs = captured[0]["json"]["messages"]
    assert msgs[0]["role"] == "system"
    assert "ANTI-HALUSINASI DATA" in msgs[0]["content"]
    assert "WAJIB Housing 4 inch" in msgs[0]["content"]
    assert msgs[1]["role"] == "user"


def test_extract_documents_multiple_projection_and_lab_files(tmp_path: Path, monkeypatch) -> None:
    import pymupdf
    from app.routers import projects as projects_router

    def _pdf_with_text(text: str) -> bytes:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((40, 60), text, fontsize=10)
        data = doc.tobytes()
        doc.close()
        return data

    wave_pdf_1 = _pdf_with_text(
        "Net Feed = 8.0\nNet Product = 4.0\nRO Recovery 50 %\nFeed Pressure (bar) 12.0\nNumber of Elements 4\n"
    )
    wave_pdf_2 = _pdf_with_text(
        "Net Feed = 16.0\nNet Product = 8.0\nRO Recovery 50 %\nFeed Pressure (bar) 14.5\nNumber of Elements 8\n"
    )
    lab_pdf_1 = _pdf_with_text("TDS 2400 ppm\nTurbidity 2.1 NTU\npH 7.3\n")
    lab_pdf_2 = _pdf_with_text("Silica 24 ppm\nChloride 310 ppm\nSDI 2.8\n")

    async def _offline_llm(*_args, **_kwargs):
        return None

    monkeypatch.setattr("app.services.extractor_llm.call_llm_json", _offline_llm)

    with TestClient(app) as client:
        login_res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        files = [
            ("projection_files", ("wave_case_a.pdf", wave_pdf_1, "application/pdf")),
            ("projection_files", ("wave_case_b.pdf", wave_pdf_2, "application/pdf")),
            ("lab_files", ("lab_page_1.pdf", lab_pdf_1, "application/pdf")),
            ("lab_files", ("lab_page_2.pdf", lab_pdf_2, "application/pdf")),
            ("lab_files", ("bad_file.txt", b"not a pdf", "text/plain")),
        ]
        res = client.post("/api/projects/extract-documents", files=files, headers=headers)
        assert res.status_code == 200
        body = res.json()

        assert len(body["projection_files"]) == 2
        assert all(item["status"] == "uploaded" for item in body["projection_files"])
        assert body["projection_params"]["product_flow_m3h"] == 8.0
        assert len(body["projection_params"]["projection_file_paths"]) == 2

        assert len(body["lab_files"]) == 3
        ok_labs = [item for item in body["lab_files"] if item["status"] == "uploaded"]
        err_labs = [item for item in body["lab_files"] if item["status"] == "error"]
        assert len(ok_labs) == 2
        assert len(err_labs) == 1
        assert err_labs[0]["uploaded_filename"] == "bad_file.txt"

        merged_lab = body["lab_params"]
        assert merged_lab["tds_ppm"] == 2400.0
        assert merged_lab["turbidity_ntu"] == 2.1
        assert merged_lab["silica_ppm"] == 24.0
        assert merged_lab["chloride_ppm"] == 310.0
        assert merged_lab["sdi"] == 2.8
        assert merged_lab["matched_fields_count"] == 6
        assert len(merged_lab["lab_image_paths"]) == 2

        # 5. Extra / non-standard lab parameters (e.g. Arsenic, Nitrate, EC) are detected & merged dynamically
        extra_lab_pdf = _pdf_with_text("Arsenic (As) 0.045 mg/L\nNitrate 18.5 mg/L\nConductivity 1450 uS/cm\n")
        extra_res = client.post(
            "/api/projects/extract-documents",
            files=[("lab_files", ("heavy_metals.pdf", extra_lab_pdf, "application/pdf"))],
            headers=headers,
        )
        assert extra_res.status_code == 200
        extra_body = extra_res.json()
        assert extra_body["lab_files"][0]["status"] == "uploaded"
        extras = extra_body["lab_params"]["extra_parameters"]
        extra_keys = {e["key"]: e for e in extras}
        assert extra_keys["arsenic_ppm"]["value"] == 0.045
        assert extra_keys["nitrate_ppm"]["value"] == 18.5
        assert extra_keys["ec_us_cm"]["value"] == 1450.0
