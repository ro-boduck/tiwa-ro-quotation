"""Format & layout regression tests for the BIOWATER proposal generator (DOCX + PDF, ID + EN)."""

from __future__ import annotations

import inspect
import zipfile
from pathlib import Path

import docx
import pymupdf
import pytest
from docx.oxml.ns import qn

from app.config import ASSETS_MEDIA_DIR
from app.database import SessionLocal, init_db
from app.models import Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.catalog_seeder import seed_all_tiwa_data
from app.services.proposal_generator import (
    _docx_image_stream,
    _extract_spec_cards,
    _fmt_num,
    _fmt_rp,
    _has_ss316_pump,
    _render_pfd,
    _resolve_language,
    _resolve_media,
    generate_proposal_docx,
    generate_proposal_pdf,
)

BANNED_STRINGS = ("We Manufacture", "Built from zero", "300 - 400 psi")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _bom_item(**kw) -> ProjectBomItem:
    base = dict(
        section_type="RO_MAIN",
        category_name="Test",
        subgroup="",
        sort_order=1,
        item_name="Item",
        specs_note="",
        qty=1.0,
        unit="pcs",
        unit_cost=1_000_000.0,
        shipping_cost=0.0,
        power_kw=0.0,
        formula_note="",
        price_status="CATALOG",
        is_active=True,
    )
    base.update(kw)
    return ProjectBomItem(**base)


def _make_synthetic(project_id: int = 999) -> Project:
    """Small project WITHOUT lab results and WITHOUT WAVE projection."""
    items = [
        _bom_item(id=1, category_code="10_POMPA_MOTOR", item_name="Feed Pump CNP CHLF 2-60", qty=1, unit_cost=10_000_000.0, power_kw=2.2, sort_order=1),
        _bom_item(id=2, category_code="10_POMPA_MOTOR", item_name="HPP Pump CNP CDMF 1-17", qty=1, unit_cost=20_000_000.0, power_kw=4.5, sort_order=2),
        _bom_item(id=3, category_code="08_HOUSING_CARTRIDGE", item_name="Housing Clear 20 inch", qty=4, unit_cost=400_000.0, sort_order=3),
        _bom_item(id=4, category_code="12_CHEMICAL_DOSING", item_name="Dosing Pump Antiscalant", qty=1, unit_cost=5_000_000.0, sort_order=4),
        _bom_item(id=5, category_code="16_CAT_OZONE_LAIN_LABOR", subgroup="labor_workshop", item_name="Fabrikasi Skid Workshop", qty=1, unit_cost=4_000_000.0, sort_order=5),
        _bom_item(id=6, category_code="16_CAT_OZONE_LAIN_LABOR", subgroup="labor_field", item_name="Instalasi Lapangan", qty=1, unit_cost=2_000_000.0, sort_order=6),
        # must never be rendered: inactive line
        _bom_item(id=7, category_code="09_MEMBRANE_HOUSING", item_name="INACTIVE-SENTINEL-ITEM", qty=1, unit_cost=9_000_000.0, is_active=False, sort_order=7),
        # must never be rendered: DISTRIBUTION line while include_distribution_system is False
        _bom_item(id=8, section_type="DISTRIBUTION", category_code="04_INSTALASI_DISTRIBUSI", item_name="DISTRIBUTION-SENTINEL-ITEM", qty=1, unit_cost=7_000_000.0, sort_order=1000),
    ]
    return Project(
        id=project_id,
        proposal_no=f"TEST/SYNTH/{project_id}",
        client_name="PT Synthetic Client",
        attn_name="Mr. Test",
        project_date="10 December 2026",
        system_type="BWRO",
        capacity_m3_day=24.0,
        raw_tds_ppm=1500.0,
        lab_params_json={},
        projection_params_json={},
        field_notes_json={"power_supply": "3ph_380v", "include_distribution_system": False},
        active_modules_json={"carbon_filter": True, "cartridge_filter": True, "antiscalant_dosing": True, "cip_system": True, "product_tank": True},
        pricing_mode="TIWA_ACTUAL",
        markup_material=1.8,
        markup_labor=2.0,
        include_ppn=True,
        status="DRAFT",
        bom_items=items,
    )


def _docx_all_text(path: Path) -> str:
    d = docx.Document(path)
    chunks: list[str] = []
    for p in d.element.body.iter(qn("w:p")):
        txt = "".join(node.text or "" for node in p.iter(qn("w:t")))
        if txt:
            chunks.append(txt)
    return "\n".join(chunks)


def _docx_header_text(header) -> str:
    return "".join(node.text or "" for node in header._element.iter(qn("w:t")))


def _pdf_all_text(path: Path) -> str:
    with pymupdf.open(path) as pdf:
        return "\n".join(page.get_text() for page in pdf)


def _pdf_page_texts(path: Path) -> list[str]:
    with pymupdf.open(path) as pdf:
        return [page.get_text() for page in pdf]


def _docx_media(path: Path) -> list[bytes]:
    with zipfile.ZipFile(path) as z:
        return [z.read(n) for n in z.namelist() if n.startswith("word/media/")]


def _pdf_image_count(path: Path) -> int:
    with pymupdf.open(path) as pdf:
        return sum(len(page.get_images(full=True)) for page in pdf)


def _boq_table_docx(path: Path):
    d = docx.Document(path)
    for tbl in d.tables:
        rows = tbl.rows
        if len(rows) >= 3 and len(rows[-1].cells) >= 6 and "GRAND TOTAL" in rows[-1].cells[1].text:
            return tbl
    return None


def _normalized(text: str) -> str:
    return " ".join(text.split())


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def seeded_project():
    init_db()
    db = SessionLocal()
    try:
        seed_all_tiwa_data(db)
        db.commit()
        project = db.query(Project).filter(Project.proposal_no == "BWRO 103/IX/2026").first()
        assert project is not None, "Seeded Finns reference project missing"
        yield project
    finally:
        db.rollback()
        db.close()


@pytest.fixture(scope="module")
def artifacts(seeded_project, tmp_path_factory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("proposal_format")
    art: dict[str, Path] = {}

    seeded_project.status = "DRAFT"
    art["seeded_docx_id"] = generate_proposal_docx(seeded_project, out / "seeded_id.docx", lang="id", include_rab=True)
    art["seeded_docx_en"] = generate_proposal_docx(seeded_project, out / "seeded_en.docx", lang="en", include_rab=True)
    art["seeded_pdf_id"] = generate_proposal_pdf(seeded_project, out / "seeded_id.pdf", lang="id", include_rab=True)
    art["seeded_pdf_en"] = generate_proposal_pdf(seeded_project, out / "seeded_en.pdf", lang="en", include_rab=True)

    seeded_project.status = "APPROVED"
    art["seeded_docx_approved"] = generate_proposal_docx(seeded_project, out / "seeded_approved.docx", lang="id", include_rab=True)
    art["seeded_pdf_approved"] = generate_proposal_pdf(seeded_project, out / "seeded_approved.pdf", lang="id", include_rab=True)

    synthetic = _make_synthetic()
    art["synth_docx_id"] = generate_proposal_docx(synthetic, out / "synth_id.docx", lang="id", include_rab=True)
    art["synth_docx_en"] = generate_proposal_docx(synthetic, out / "synth_en.docx", lang="en", include_rab=True)
    art["synth_pdf_id"] = generate_proposal_pdf(synthetic, out / "synth_id.pdf", lang="id", include_rab=True)
    art["synth_pdf_en"] = generate_proposal_pdf(synthetic, out / "synth_en.pdf", lang="en", include_rab=True)
    return art


# ---------------------------------------------------------------------------
# Public API & helper compatibility
# ---------------------------------------------------------------------------
def test_public_api_signatures_are_backward_compatible():
    for fn in (generate_proposal_docx, generate_proposal_pdf):
        params = inspect.signature(fn).parameters
        assert list(params)[:3] == ["project", "out_path", "lang"]
        assert params["out_path"].default is None
        assert params["lang"].default is None
    for helper in (_extract_spec_cards, _resolve_media, _has_ss316_pump):
        assert callable(helper)


def test_resolve_media_hits_assets_and_handles_missing():
    assert _resolve_media(None) is None
    assert _resolve_media("definitely_missing_xyz.png") is None
    logo = _resolve_media("/media/tiwa_logo.jpeg")
    assert logo is not None and logo.name == "tiwa_logo.jpeg"


def test_has_ss316_pump_detection():
    p = _make_synthetic()
    assert _has_ss316_pump(p) is False
    p.bom_items.append(_bom_item(id=50, category_code="10_POMPA_MOTOR", item_name="HPP Pump SS316"))
    assert _has_ss316_pump(p) is True


def test_extract_spec_cards_structure():
    p = _make_synthetic()
    cards = _extract_spec_cards(p, calculate_project_summary(p))
    assert cards
    titles = [c["title"] for c in cards]
    assert "RO High Pressure Pump" in titles
    for card in cards:
        assert {"num", "title", "desc", "specs", "image"} <= set(card)
        assert isinstance(card["specs"], list)


@pytest.mark.parametrize(
    ("supply", "expected"),
    [
        ("3ph_380v_1ph_220v", "380V/3ph/50Hz + 220V/1ph/50Hz"),
        ("3ph_380v", "380V/3ph/50Hz"),
        ("1ph_220v", "220V/1ph/50Hz"),
        (None, "220V/1ph/50Hz"),
    ],
)
def test_power_supply_formatting_preserved(supply, expected):
    p = _make_synthetic()
    p.field_notes_json = {"power_supply": supply}
    cards = _extract_spec_cards(p, calculate_project_summary(p))
    hpp = next(c for c in cards if c["title"] == "RO High Pressure Pump")
    specs = dict(hpp["specs"])
    assert specs["Electrical"] == expected


def test_language_resolution_chain():
    p = _make_synthetic()
    assert _resolve_language(p) == "id"
    p.narrative_json = {"language": "EN"}
    assert _resolve_language(p) == "en"
    p.field_notes_json = {"language": "id"}
    assert _resolve_language(p) == "id"
    assert _resolve_language(p, "en-US") == "en"
    assert _resolve_language(p, "id") == "id"


def test_pfd_lang_forwarded_only_when_supported(monkeypatch):
    import app.services.proposal_generator as mod

    seen: dict[str, str | None] = {}

    def fake_with_lang(project, out_path=None, lang=None):
        seen["lang"] = lang
        return Path("dummy.png")

    monkeypatch.setattr(mod, "render_pfd_png", fake_with_lang)
    assert _render_pfd(_make_synthetic(), "en") == Path("dummy.png")
    assert seen["lang"] == "en"

    called: dict[str, bool] = {}

    def fake_without_lang(project, out_path=None):
        called["yes"] = True
        return Path("dummy2.png")

    monkeypatch.setattr(mod, "render_pfd_png", fake_without_lang)
    assert _render_pfd(_make_synthetic(), "en") == Path("dummy2.png")
    assert called.get("yes") is True


# ---------------------------------------------------------------------------
# Generation succeeds in both formats & languages
# ---------------------------------------------------------------------------
def test_docx_and_pdf_generated_for_both_languages_and_projects(artifacts):
    for key in (
        "seeded_docx_id",
        "seeded_docx_en",
        "seeded_pdf_id",
        "seeded_pdf_en",
        "seeded_docx_approved",
        "seeded_pdf_approved",
        "synth_docx_id",
        "synth_docx_en",
        "synth_pdf_id",
        "synth_pdf_en",
    ):
        path = artifacts[key]
        assert path.exists() and path.stat().st_size > 5000, key
        if path.suffix == ".pdf":
            assert path.read_bytes()[:4] == b"%PDF", key
        else:
            docx.Document(path)  # parses without error


# ---------------------------------------------------------------------------
# A4 geometry & margins
# ---------------------------------------------------------------------------
def test_docx_a4_page_geometry_and_margins(artifacts):
    doc = docx.Document(artifacts["seeded_docx_id"])
    sec = doc.sections[0]
    assert sec.page_width.pt == pytest.approx(595.3, abs=0.5)
    assert sec.page_height.pt == pytest.approx(841.9, abs=0.5)
    assert sec.left_margin.mm == pytest.approx(20.0, abs=0.1)
    assert sec.right_margin.mm == pytest.approx(20.0, abs=0.1)
    assert sec.top_margin.mm == pytest.approx(18.0, abs=0.1)
    assert sec.bottom_margin.mm == pytest.approx(16.0, abs=0.1)


def test_pdf_a4_page_geometry(artifacts):
    with pymupdf.open(artifacts["seeded_pdf_id"]) as pdf:
        rect = pdf[0].rect
    assert rect.width == pytest.approx(595.3, abs=1.0)
    assert rect.height == pytest.approx(841.9, abs=1.0)


# ---------------------------------------------------------------------------
# Letterhead ONLY on page 1
# ---------------------------------------------------------------------------
def test_docx_letterhead_only_on_first_page(artifacts):
    doc = docx.Document(artifacts["seeded_docx_id"])
    sec = doc.sections[0]
    assert sec.different_first_page_header_footer is True
    first = _docx_header_text(sec.first_page_header)
    assert "Tirtamakmur Wisesa Abadi" in first
    assert "Jl. Patih Jelantik" in first
    later = _docx_header_text(sec.header)
    assert "Jl. Patih Jelantik" not in later
    assert "Tirtamakmur Wisesa Abadi" not in later


def test_pdf_letterhead_only_on_page_1(artifacts):
    pages = _pdf_page_texts(artifacts["seeded_pdf_id"])
    assert "QUOTATION" in pages[0]
    assert "Jl. Patih Jelantik" in pages[0]
    for later in pages[1:]:
        assert "Jl. Patih Jelantik" not in later


# ---------------------------------------------------------------------------
# Banned strings
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "artifact_key",
    ["seeded_docx_id", "seeded_docx_en", "synth_docx_id", "synth_docx_en", "seeded_docx_approved"],
)
def test_banned_strings_absent_from_docx(artifacts, artifact_key):
    text = _docx_all_text(artifacts[artifact_key])
    for banned in BANNED_STRINGS:
        assert banned not in text


@pytest.mark.parametrize(
    "artifact_key",
    ["seeded_pdf_id", "seeded_pdf_en", "synth_pdf_id", "synth_pdf_en", "seeded_pdf_approved"],
)
def test_banned_strings_absent_from_pdf(artifacts, artifact_key):
    text = _normalized(_pdf_all_text(artifacts[artifact_key]))
    for banned in BANNED_STRINGS:
        assert _normalized(banned) not in text


# ---------------------------------------------------------------------------
# Signature guard (DRAFT withholds signature, APPROVED embeds it)
# ---------------------------------------------------------------------------
def test_draft_withholds_signature_and_approved_embeds_it(artifacts):
    draft_docx = _docx_all_text(artifacts["seeded_docx_id"])
    approved_docx = _docx_all_text(artifacts["seeded_docx_approved"])
    assert "PENDING DIRECTOR APPROVAL" in _normalized(draft_docx)
    assert "PENDING DIRECTOR APPROVAL" not in _normalized(approved_docx)

    draft_pdf = _normalized(_pdf_all_text(artifacts["seeded_pdf_id"]))
    approved_pdf = _normalized(_pdf_all_text(artifacts["seeded_pdf_approved"]))
    assert "PENDING DIRECTOR APPROVAL" in draft_pdf
    assert "PENDING DIRECTOR APPROVAL" not in approved_pdf

    # The signature image itself must never leak into DRAFT output.
    sig_png = _docx_image_stream(ASSETS_MEDIA_DIR / "signature_boen_welly.png")
    assert sig_png is not None
    sig_bytes = sig_png.getvalue()
    assert sig_bytes not in _docx_media(artifacts["seeded_docx_id"])
    assert sig_bytes in _docx_media(artifacts["seeded_docx_approved"])

    assert _pdf_image_count(artifacts["seeded_pdf_approved"]) > _pdf_image_count(artifacts["seeded_pdf_id"])


# ---------------------------------------------------------------------------
# Anti-hallucination: no sample_lab_finns fallback, placeholders
# ---------------------------------------------------------------------------
def test_no_sample_lab_fallback_for_project_without_lab(monkeypatch, tmp_path):
    import app.services.proposal_generator as mod

    requested: list[str] = []
    real_resolve = mod._resolve_media

    def spy(name):
        requested.append(str(name))
        return real_resolve(name)

    monkeypatch.setattr(mod, "_resolve_media", spy)
    p = _make_synthetic(project_id=904)
    mod.generate_proposal_docx(p, tmp_path / "nolab.docx", lang="id")
    mod.generate_proposal_pdf(p, tmp_path / "nolab.pdf", lang="en")
    assert not any("sample_lab_finns" in item for item in requested)


def test_placeholder_when_no_lab_data(artifacts):
    docx_text = _docx_all_text(artifacts["synth_docx_id"])
    assert "PLACEHOLDER" in docx_text
    assert "HASIL UJI LAB AIR BAKU BELUM DILAMPIRKAN" in docx_text
    assert "PLACEHOLDER" in _pdf_all_text(artifacts["synth_pdf_id"])

    docx_en = _docx_all_text(artifacts["synth_docx_en"])
    assert "RAW WATER LABORATORY ANALYSIS REPORT NOT ATTACHED" in docx_en
    assert "PLACEHOLDER" in _pdf_all_text(artifacts["synth_pdf_en"])


def test_wave_placeholders_when_projection_missing(artifacts):
    id_text = _normalized(_docx_all_text(artifacts["synth_docx_id"]))
    en_text = _normalized(_docx_all_text(artifacts["synth_docx_en"]))
    assert "Menunggu Hasil Simulasi WAVE" in id_text
    assert "Pending WAVE Projection" in en_text
    id_pdf = _normalized(_pdf_all_text(artifacts["synth_pdf_id"]))
    assert "Menunggu Hasil Simulasi WAVE" in id_pdf


def test_wave_values_used_when_present(seeded_project, artifacts):
    from app.services.proposal_generator import _fmt_any

    proj = seeded_project.projection_params_json or {}
    text = _docx_all_text(artifacts["seeded_docx_id"])
    checked = 0
    for key in ("permeate_tds_ppm", "recovery_pct", "lsi", "sdsi", "specific_energy_kwh_m3"):
        if proj.get(key) is not None:
            assert _fmt_any(proj[key]) in text, key
            checked += 1
    assert checked > 0
    assert "Menunggu Hasil Simulasi WAVE" not in text


def test_lab_lhu_reports_take_priority(tmp_path):
    lab = {
        "lhu_reports": [
            {
                "title": "LHU 1 - Bakteri Air (No. BA-R2.00125/LHU/BLKPK/II/2026)",
                "meta": "Pelanggan: PT. Samudra Banyu Biru Pratama",
                "rows": [
                    ("1", "Total Coliform*", "300", "CFU/100 ml", "0", "APHA 9222.J 2023", True),
                    ("2", "Total E. coli*", "6", "CFU/100 ml", "0", "APHA 9222.J 2023", True),
                ],
            }
        ],
        "tds_ppm": 477.0,  # must be ignored because LHU reports take priority
    }
    p = _make_synthetic(project_id=905)
    p.lab_params_json = lab
    docx_path = generate_proposal_docx(p, tmp_path / "lhu.docx", lang="id")
    pdf_path = generate_proposal_pdf(p, tmp_path / "lhu.pdf", lang="id")
    docx_text = _docx_all_text(docx_path)
    pdf_text = _pdf_all_text(pdf_path)
    assert "BA-R2.00125" in docx_text and "BA-R2.00125" in pdf_text
    assert "Total Coliform" in docx_text and "Total Coliform" in pdf_text


def test_structured_lab_table_uses_only_provided_values(tmp_path):
    p = _make_synthetic(project_id=906)
    p.lab_params_json = {"tds_ppm": 477.0, "ph": 6.95, "iron_ppm": 0.35}
    docx_path = generate_proposal_docx(p, tmp_path / "num.docx", lang="en")
    pdf_path = generate_proposal_pdf(p, tmp_path / "num.pdf", lang="en")
    docx_text = _docx_all_text(docx_path)
    pdf_text = _pdf_all_text(pdf_path)
    for text in (docx_text, pdf_text):
        assert "Total Dissolved Solids (TDS)" in text
        assert "Dissolved Iron (Fe)" in text
        assert "Permenkes" in text
    # Parameters that were not provided must not be fabricated into the table.
    assert "Total Hardness" not in docx_text
    assert "Total Hardness" not in pdf_text


# ---------------------------------------------------------------------------
# BoQ parity with calculator.py
# ---------------------------------------------------------------------------
def test_boq_grand_total_matches_calculator(seeded_project, artifacts):
    summary = calculate_project_summary(seeded_project)
    tbl = _boq_table_docx(artifacts["seeded_docx_id"])
    assert tbl is not None
    rows = tbl.rows
    assert rows[-3].cells[5].text.strip() == _fmt_num(summary["subtotal_excl_ppn"])
    assert rows[-2].cells[5].text.strip() == _fmt_num(summary["ppn_11_amount"])
    assert rows[-1].cells[5].text.strip() == _fmt_num(summary["grand_total_incl_ppn"])

    pdf_text = _pdf_all_text(artifacts["seeded_pdf_id"])
    assert "GRAND TOTAL" in pdf_text
    assert _fmt_num(summary["grand_total_incl_ppn"]) in pdf_text


def test_boq_rows_follow_active_bom(seeded_project, artifacts):
    include_dist = bool((seeded_project.field_notes_json or {}).get("include_distribution_system", False))
    expected = sum(
        1
        for i in seeded_project.bom_items
        if i.is_active and (i.section_type != "DISTRIBUTION" or include_dist)
    )
    tbl = _boq_table_docx(artifacts["seeded_docx_id"])
    assert tbl is not None
    item_rows = [r for r in tbl.rows if r.cells[0].text.strip().isdigit()]
    assert len(item_rows) == expected


def test_boq_excludes_inactive_and_disabled_distribution(artifacts):
    text = _docx_all_text(artifacts["synth_docx_id"])
    assert "INACTIVE-SENTINEL-ITEM" not in text
    assert "DISTRIBUTION-SENTINEL-ITEM" not in text


def test_quotation_uses_calculator_summary(seeded_project, artifacts):
    summary = calculate_project_summary(seeded_project)
    text = _docx_all_text(artifacts["seeded_docx_id"])
    assert _fmt_rp(summary["ro_unit_selling_price"]) in text
    assert _fmt_rp(summary["subtotal_excl_ppn"]) in text
    assert _fmt_rp(summary["grand_total_incl_ppn"]) in text


def test_boq_table_uses_fixed_170mm_layout(artifacts):
    tbl = _boq_table_docx(artifacts["seeded_docx_id"])
    assert tbl is not None
    tbl_pr = tbl._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    assert layout is not None and layout.get(qn("w:type")) == "fixed"
    tbl_w = tbl_pr.find(qn("w:tblW"))
    assert tbl_w is not None and tbl_w.get(qn("w:w")) == "9638"


# ---------------------------------------------------------------------------
# Document content sanity
# ---------------------------------------------------------------------------
def test_required_sections_present(artifacts):
    seeded = _normalized(_docx_all_text(artifacts["seeded_docx_id"]))
    for needle in ("QUOTATION", "RAB DETAIL SPESIFIKASI", "PROCESS FLOW DIAGRAM", "SPESIFIKASI", "WARRANTY & CLIENT RESPONSIBILITY", "2.1", "2.2", "2.3", "2.4", "1. RO SISTEM"):
        assert needle in seeded, needle

    synth_en = _normalized(_docx_all_text(artifacts["synth_docx_en"]))
    for needle in ("QUOTATION", "DETAILED SPECIFICATION BoQ", "PROCESS FLOW DIAGRAM", "SPECIFICATIONS", "WARRANTY & CLIENT RESPONSIBILITY", "OVERVIEW", "SYSTEM DESIGN BASIS AND CONFIGURATION", "1. RO SYSTEM"):
        assert needle in synth_en, needle


def test_pfd_diagram_embedded(artifacts):
    # render_pfd_png output is a real PNG embedded as media in DOCX and as image in PDF.
    assert _pdf_image_count(artifacts["synth_pdf_id"]) >= 1
    assert len(_docx_media(artifacts["synth_docx_id"])) >= 2  # spec thumbnails + PFD


def test_proposal_numbers_and_client_present(artifacts, seeded_project):
    text = _docx_all_text(artifacts["seeded_docx_id"])
    assert seeded_project.proposal_no in text
    assert seeded_project.client_name in text


def test_dynamic_extra_lab_parameters_rendered_in_proposal(tmp_path):
    from app.services.proposal_generator import _has_numeric_lab_data, _lab_rows

    proj = _make_synthetic(project_id=998)
    proj.lab_params_json = {
        "tds_ppm": 1500.0,
        "extra_parameters": [
            {"key": "arsenic_ppm", "label": "Arsenic (As)", "value": 0.045, "unit": "mg/L", "limit": "0.01", "status": "HIGH"},
            {"key": "nitrate_ppm", "label": "Nitrate (NO3)", "value": 12.0, "unit": "mg/L", "limit": "50", "status": "NORMAL"},
        ],
    }
    assert _has_numeric_lab_data(proj.lab_params_json) is True
    rows = _lab_rows(proj.lab_params_json, "id")
    labels = {r[0]: r for r in rows}
    assert "Arsenic (As)" in labels
    assert labels["Arsenic (As)"][1] == "0.045"
    assert labels["Arsenic (As)"][4] is True
    assert "Nitrate (NO3)" in labels
    assert labels["Nitrate (NO3)"][4] is False

    docx_out = generate_proposal_docx(proj, tmp_path / "extra_lab.docx", lang="en")
    pdf_out = generate_proposal_pdf(proj, tmp_path / "extra_lab.pdf", lang="en")
    assert "Arsenic (As)" in _docx_all_text(docx_out)
    assert "Arsenic (As)" in _pdf_all_text(pdf_out)


def test_rab_omitted_by_default_and_toggled_via_field_notes(tmp_path):
    proj = _make_synthetic(project_id=997)
    # Default include_rab is False: lump-sum quotation without itemized RAB page
    docx_no_rab = generate_proposal_docx(proj, tmp_path / "no_rab.docx", lang="id")
    pdf_no_rab = generate_proposal_pdf(proj, tmp_path / "no_rab.pdf", lang="id")

    for txt in (_normalized(_docx_all_text(docx_no_rab)), _normalized(_pdf_all_text(pdf_no_rab))):
        assert "QUOTATION" in txt
        assert "PROCESS FLOW DIAGRAM" in txt
        assert "WARRANTY & CLIENT RESPONSIBILITY" in txt
        assert "RAB DETAIL SPESIFIKASI" not in txt
        assert "Price (Rp)" not in txt
        assert "Fabrikasi Skid Workshop" not in txt

    # Explicitly enabling include_rab in field_notes_json restores Page 2 RAB
    proj.field_notes_json = {**(proj.field_notes_json or {}), "include_rab": True}
    docx_with_rab = generate_proposal_docx(proj, tmp_path / "with_rab.docx", lang="en")
    pdf_with_rab = generate_proposal_pdf(proj, tmp_path / "with_rab.pdf", lang="en")

    for txt in (_normalized(_docx_all_text(docx_with_rab)), _normalized(_pdf_all_text(pdf_with_rab))):
        assert "DETAILED SPECIFICATION BoQ" in txt
        assert "Price (Rp)" in txt
        assert "Fabrikasi Skid Workshop" in txt
