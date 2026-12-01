from __future__ import annotations

import io
import sys
from pathlib import Path

import docx
import openpyxl
import pymupdf
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app


def _make_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pricelist RO"
    ws.append(["Kode SKU", "Nama Komponen", "Kategori", "Satuan", "Harga Satuan"])
    ws.append(["IMP-TEST-001", "Dosing Pump Seko Tekna AKL 603", "Chemical Dosing", "unit", "Rp 6.850.000"])
    ws.append(["IMP-TEST-002", "PVC Ball Valve Rucika 2 inch", "Pipa PVC", "pcs", 145000])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = docx.Document()
    doc.add_heading("Penawaran Sparepart RO", level=1)
    table = doc.add_table(rows=3, cols=4)
    headers = ["SKU", "Uraian Material", "Sat", "Harga Modal"]
    for i, h in enumerate(headers):
        table.rows[0].cells[i].text = h
    r1 = ["DOCX-TEST-01", "Membrane RO FilmTec BW30-400", "pcs", "Rp 8.400.000"]
    r2 = ["DOCX-TEST-02", "Cartridge Filter PP Spun 20 inch 5 micron", "bh", "45.000"]
    for i, v in enumerate(r1):
        table.rows[1].cells[i].text = v
    for i, v in enumerate(r2):
        table.rows[2].cells[i].text = v
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_scanned_like_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=420)
    # Draw minimal rectangle image-like page with < 80 chars selectable text -> triggers OCR path
    page.draw_rect(pymupdf.Rect(30, 30, 560, 380))
    page.insert_text((42, 60), "SCAN PAGE")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_catalog_import_preview_review_and_confirm_flow(monkeypatch) -> None:
    with TestClient(app) as client:
        login_res = client.post("/api/auth/login", json={"username": "engineer", "password": "tiwa2026"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # Invalid extension / magic rejected
        bad = client.post(
            "/api/catalog/import/preview",
            files={"file": ("malware.exe", b"MZ123", "application/octet-stream")},
            headers=headers,
        )
        assert bad.status_code == 400

        # 1. XLSX Preview (no DB write yet)
        xlsx_bytes = _make_xlsx_bytes()
        prev_xlsx = client.post(
            "/api/catalog/import/preview",
            files={
                "file": (
                    "supplier_2026.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"default_category_code": "", "ocr_mode": "auto"},
            headers=headers,
        )
        assert prev_xlsx.status_code == 200
        px = prev_xlsx.json()
        assert px["total_detected"] == 2
        assert px["ocr_used"] is False
        assert px["items"][0]["sku_code"] == "IMP-TEST-001"
        assert px["items"][0]["unit_cost"] == 6850000.0
        assert px["items"][0]["category_code"] == "12_CHEMICAL_DOSING"
        assert px["items"][1]["category_code"] == "02_PIPA_PVC"

        # Verify NOT in DB yet before confirm!
        before_db = client.get("/api/catalog/items?q=IMP-TEST-001", headers=headers).json()
        assert len(before_db) == 0

        # 2. Confirm review edits -> commits into DB
        edited_item = {
            "sku_code": px["items"][0]["sku_code"],
            "category_code": px["items"][0]["category_code"],
            "standard_name": "Dosing Pump Seko Tekna AKL 603 (Reviewed)",
            "unit": px["items"][0]["unit"],
            "unit_cost": 6950000.0,
            "default_shipping_cost": 50000.0,
            "aliases_json": ["Seko AKL"],
            "matched_item_id": None,
        }
        conf = client.post(
            "/api/catalog/import/confirm",
            json={
                "file_name": "supplier_2026.xlsx",
                "price_source": "SUPPLIER_PRICELIST",
                "conflict_mode": "upsert",
                "ocr_used": False,
                "items": [edited_item],
            },
            headers=headers,
        )
        assert conf.status_code == 200
        cf = conf.json()
        assert cf["created_count"] == 1
        assert cf["total_committed"] == 1

        after_db = client.get("/api/catalog/items?q=IMP-TEST-001", headers=headers).json()
        assert len(after_db) == 1
        assert after_db[0]["unit_cost"] == 6950000.0
        assert "(Reviewed)" in after_db[0]["standard_name"]

        # Preview again on same XLSX -> matched as UPDATE_BY_SKU!
        prev_again = client.post(
            "/api/catalog/import/preview",
            files={
                "file": (
                    "supplier_2026.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers=headers,
        ).json()
        assert prev_again["update_count"] >= 1
        matched_row = next(it for it in prev_again["items"] if it["sku_code"] == "IMP-TEST-001")
        assert matched_row["match_status"] == "UPDATE_BY_SKU"
        assert matched_row["existing_unit_cost"] == 6950000.0

        # 3. DOCX preview
        docx_bytes = _make_docx_bytes()
        prev_docx = client.post(
            "/api/catalog/import/preview",
            files={
                "file": (
                    "penawaran_vendor.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            headers=headers,
        )
        assert prev_docx.status_code == 200
        pdx = prev_docx.json()
        assert pdx["total_detected"] == 2
        assert pdx["items"][0]["sku_code"] == "DOCX-TEST-01"
        assert pdx["items"][0]["category_code"] == "09_MEMBRANE_HOUSING"
        assert pdx["items"][0]["unit_cost"] == 8400000.0
        assert pdx["items"][1]["unit"] == "pcs"  # normalized from "bh"
        assert pdx["items"][1]["unit_cost"] == 45000.0

        # 4. Scanned PDF OCR preview (with mocked Vision LLM backend to stay deterministic offline)
        from app.services import catalog_importer

        async def _fake_ocr(*args, **kwargs):
            return [
                {
                    "sku_code": "OCR-UV-40W",
                    "standard_name": "UV Sterilizer 12 GPM Stainless SS304",
                    "category_code": "14_UV_STERILIZER",
                    "unit": "set",
                    "unit_cost": 3250000,
                    "default_shipping_cost": 0,
                    "aliases": ["UV 12 GPM"],
                    "confidence": "HIGH",
                    "source_ref": "Hal. 1 · OCR",
                    "raw_excerpt": "OCR-UV-40W UV Sterilizer 12 GPM Rp 3.250.000",
                }
            ]

        monkeypatch.setattr(catalog_importer, "_has_vision_llm_configured", lambda: True)
        monkeypatch.setattr(catalog_importer, "_call_catalog_llm", _fake_ocr)

        scan_pdf = _make_scanned_like_pdf_bytes()
        prev_pdf = client.post(
            "/api/catalog/import/preview",
            files={"file": ("scan_brosur.pdf", scan_pdf, "application/pdf")},
            headers=headers,
        )
        assert prev_pdf.status_code == 200
        pp = prev_pdf.json()
        assert pp["ocr_used"] is True
        assert pp["extractor_mode"] == "MULTIMODAL_OCR"
        assert pp["total_detected"] == 1
        assert pp["items"][0]["sku_code"] == "OCR-UV-40W"
        assert pp["items"][0]["category_code"] == "14_UV_STERILIZER"

        # 5. Skip existing mode leaves DB price untouched
        skip_res = client.post(
            "/api/catalog/import/confirm",
            json={
                "file_name": "supplier_2026.xlsx",
                "price_source": "SUPPLIER_PRICELIST",
                "conflict_mode": "skip_existing",
                "ocr_used": False,
                "items": [{**edited_item, "unit_cost": 1234.0, "matched_item_id": after_db[0]["id"]}],
            },
            headers=headers,
        )
        assert skip_res.status_code == 200
        assert skip_res.json()["skipped_count"] == 1
        still_same = client.get("/api/catalog/items?q=IMP-TEST-001", headers=headers).json()
        assert still_same[0]["unit_cost"] == 6950000.0

        # Cleanup test row as Admin so dev DB stays clean
        admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "tiwa-admin-2026"})
        assert admin_login.status_code == 200
        admin_h = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        del_res = client.delete(f"/api/catalog/items/{after_db[0]['id']}", headers=admin_h)
        assert del_res.status_code == 200

        # 6. Matrix brochure noise filter: strip asterisk zero-price rows, footer notes, and exact duplicates
        filtered_ocr = catalog_importer._normalize_llm_rows(
            [
                {
                    "standard_name": "Pipa PVC Rucika Standard AW 1/2 inch 4m",
                    "category_code": "02_PIPA_PVC",
                    "unit": "btg",
                    "unit_cost": 28200,
                    "raw_excerpt": "16 1/2 Rp 28.200",
                },
                {
                    "standard_name": "Pipa PVC Rucika Standard AW 1/2 inch 4m",
                    "category_code": "02_PIPA_PVC",
                    "unit": "btg",
                    "unit_cost": 28200,
                    "raw_excerpt": "16 1/2 Rp 28.200",
                },
                {
                    "standard_name": "Pipa PVC Rucika Standard D 1/2 inch 4m",
                    "category_code": "02_PIPA_PVC",
                    "unit": "btg",
                    "unit_cost": 0,
                    "raw_excerpt": "16 1/2 * ",
                },
                {
                    "standard_name": "Khusus Wilayah Medan",
                    "category_code": "02_PIPA_PVC",
                    "unit": "pcs",
                    "unit_cost": 0,
                    "raw_excerpt": "* Khusus Wilayah Medan",
                },
                {
                    "standard_name": "Rucika Standard Brochure Banner",
                    "category_code": "02_PIPA_PVC",
                    "unit": "btg",
                    "unit_cost": 0,
                    "raw_excerpt": "RUCIKA Standard",
                },
            ],
            default_category_code=None,
            extractor_tag="MULTIMODAL_OCR",
        )
        assert len(filtered_ocr) == 1
        assert filtered_ocr[0]["unit_cost"] == 28200.0

        # 7. Catalog item name normalizer preserves specs & fixes typos/casing/clutter
        from app.services.catalog_normalizer import normalize_catalog_item_name

        assert normalize_catalog_item_name("SAPOT POMPA DISTRIBUSI") == "Support Pompa Distribusi"
        assert (
            normalize_catalog_item_name('Reduser drat dalam SS 316 Φ 2 x 1½"')
            == 'Reducer Drat Dalam SS316 2 x 1 1/2"'
        )
        assert (
            normalize_catalog_item_name("pipa + fitting pvc untuk drain 1 lot Rp. 1 jt.")
            == "Pipa + Fitting PVC untuk Drain 1 Lot"
        )
        assert (
            normalize_catalog_item_name("Rucika Kelox Protec Socket PPSU 20mm")
            == "Rucika Kelox Protec Socket PPSU 20mm"
        )
        assert (
            normalize_catalog_item_name("Air Release Valve Vacuum Breakers 1 inch")
            == "Air Release Valve Vacuum Breaker 1 inch"
        )
        assert (
            normalize_catalog_item_name('Pressure Tank - 200 L GLOBAL Pressure Tanks C2B-200LV')
            == "Pressure Tank - 200 L Global Pressure Tank C2B-200LV"
        )

        norm_dry = client.post("/api/catalog/normalize-names?dry_run=true", headers=headers)
        assert norm_dry.status_code == 200
        assert "changed_count" in norm_dry.json()
        # Verify idempotency on any sample
        sample_in = 'FRP 3072 Cap.7-12 m3/hour Nanotec : T&B Opening Size 4", incl Strainer'
        assert normalize_catalog_item_name(normalize_catalog_item_name(sample_in)) == normalize_catalog_item_name(sample_in)
