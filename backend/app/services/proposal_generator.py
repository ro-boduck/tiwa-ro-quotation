from __future__ import annotations

import inspect
import io
import re
import uuid
from html import escape as _xml_escape
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as RLImage,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.config import ASSETS_MEDIA_DIR, EXPORTS_DIR, UPLOADS_DIR
from app.constants import (
    CATEGORY_BLOCKS,
    COMPANY_INFO,
    DEFAULT_CLIENT_RESPONSIBILITIES,
    resolve_fallback_feed_flow,
    resolve_operating_hours,
)
from app.models import Project, ProjectBomItem
from app.services.calculator import calculate_project_summary, compute_line_total, is_any_labor_item
from app.services.pfd_composer import render_pfd_png


# ---------------------------------------------------------------------------
# A4 geometry (identical for DOCX & PDF), 20 mm L/R -> 170.0 mm content width
# ---------------------------------------------------------------------------
PAGE_W_MM = 210.0
PAGE_H_MM = 297.0
MARGIN_L_MM = 20.0
MARGIN_R_MM = 20.0
MARGIN_T_MM = 18.0
MARGIN_B_MM = 16.0
CONTENT_W_MM = 170.0  # 210 - 20 - 20
CONTENT_W_DXA = 9638  # round(170.0 * 56.6929133858)

_BANNED_STRINGS = ("We Manufacture", "Built from zero", "300 - 400 psi")

_BLUE_DARK = "1F3864"
_BLUE = "4F81BD"
_BLUE_HDR = "6B93C5"
_BLUE_LIGHT = "B4C6E7"
_BLUE_PALE = "D9E1F2"
_AMBER = "FFC000"
_AMBER_LIGHT = "FDE06B"


# ---------------------------------------------------------------------------
# Basic helpers
# ---------------------------------------------------------------------------
def _fmt_rp(val: float) -> str:
    return f"Rp {round(val):,}".replace(",", ",")


def _fmt_num(val: float) -> str:
    return f"{round(val):,}"


def _fmt_any(value: Any) -> str:
    """Compact human formatting without inventing precision."""
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return str(value)
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    if f == int(f):
        return str(int(f))
    return f"{f:.4f}".rstrip("0").rstrip(".")


def _fmt_qty(value: float) -> str:
    try:
        f = float(value or 0)
    except (TypeError, ValueError):
        return str(value)
    if f == int(f):
        return str(int(f))
    return f"{f:.2f}".rstrip("0").rstrip(".")


def _clean_text(value: Any) -> str:
    """Defensive guard: banned legacy marketing strings never reach a document."""
    s = str(value)
    for banned in _BANNED_STRINGS:
        s = s.replace(banned, "")
    return s


def _esc(value: Any) -> str:
    """Escape dynamic text for ReportLab Paragraph markup."""
    return _xml_escape(_clean_text(value), quote=False)


def _resolve_media(rel_or_name: str | None) -> Path | None:
    if not rel_or_name:
        return None
    name = rel_or_name.replace("/media/", "").replace("/uploads/", "")
    for d in (ASSETS_MEDIA_DIR, UPLOADS_DIR):
        p = d / name
        if p.exists():
            return p
    p2 = Path(rel_or_name)
    return p2 if p2.exists() else None


def _has_ss316_pump(project: Project) -> bool:
    return any(
        i.is_active
        and i.category_code == "10_POMPA_MOTOR"
        and any(k in i.item_name.lower() for k in ("ss316", "ss 316", "duplex"))
        for i in (project.bom_items or [])
    )


def _resolve_language(project: Project, lang: str | None = None) -> str:
    """Explicit arg -> field_notes -> narrative -> 'id'. Normalize en/id."""
    candidate: Any = lang
    if not candidate:
        candidate = (project.field_notes_json or {}).get("language")
    if not candidate:
        candidate = (project.narrative_json or {}).get("language")
    if not candidate:
        candidate = "id"
    return "en" if str(candidate).strip().lower().startswith("en") else "id"


def _render_pfd(project: Project, lang: str) -> Path:
    """Call render_pfd_png(project[, lang]) only when the installed composer supports lang."""
    try:
        params = inspect.signature(render_pfd_png).parameters
    except (TypeError, ValueError):
        params = {}
    if "lang" in params:
        return render_pfd_png(project, lang=lang)
    return render_pfd_png(project)


def _power_supply_label(field: dict[str, Any]) -> str:
    power = field.get("power_supply")
    if power == "3ph_380v_1ph_220v":
        return "380V/3ph/50Hz + 220V/1ph/50Hz"
    if power == "3ph_380v":
        return "380V/3ph/50Hz"
    return "220V/1ph/50Hz"


# ---------------------------------------------------------------------------
# Locale texts (ID / EN)
# ---------------------------------------------------------------------------
_TEXTS: dict[str, dict[str, str]] = {
    "id": {
        "proposal_no": "PROPOSAL NO.",
        "client": "CLIENT",
        "attn": "ATTN.",
        "date": "TANGGAL",
        "quotation": "QUOTATION",
        "col_no": "No",
        "col_desc": "Description",
        "col_price": "Price",
        "col_qty": "Qty",
        "col_unit": "Unit",
        "col_total": "Total",
        "stock_nb": "STOCK IS NOT BINDING WITHOUT DOWN PAYMENT",
        "install": "BIAYA INSTALASI SISTEM RO",
        "dist": "SISTEM DISTRIBUSI DENGAN UV & DOSING CHLORINE",
        "dist_install": "BIAYA INSTALASI SISTEM DISTRIBUSI",
        "transport": "BIAYA TRANSPORTASI DAN AKOMODASI UNIT MESIN & TEKNISI",
        "included": "TERMASUK",
        "civil": "PEKERJAAN SIPIL SEPERTI RUMAH RO, PIPING DARI AIR SUMBER KE MESIN RO, DARI MESIN RO KE TANGKI PENAMPUNGAN DILAKUKAN OLEH CLIENT",
        "by_client": "OLEH CLIENT",
        "warranty_line": "GARANSI SISTEM 1 TAHUN TERMASUK MEMBRAN KECUALI CONSUMABLES",
        "total": "Total",
        "vat": "PPN 11%",
        "grand_total": "Grand Total",
        "excluded": "TIDAK TERMASUK",
        "note": "Keterangan:",
        "sincerely": "Dengan Hormat,",
        "director_title": "Direktur",
        "draft_marker": "[DRAFT — PENDING DIRECTOR APPROVAL]",
        # Quotation notes
        "note_dp": "50% Down Payment di Muka, 30% Sebelum Pengiriman (Maks. 7 hari), 20% Pelunasan Setelah Serah Terima.",
        "note_assembly": "Perakitan: 4-6 Minggu setelah down payment diterima, Instalasi di Lapangan 2-4 Minggu.",
        "note_validity": "Masa berlaku harga sampai {valid_until} (30 hari kalender).",
        "note_validity_default": "Masa berlaku harga: 30 hari kalender.",
        "note_ss316": "Pengiriman: POMPA AIR SS316 / DUPLEX 2205 MEMERLUKAN INDENT 6-8 MINGGU, STOCK POMPA TIDAK MENGIKAT.",
        "note_civil": "Tidak termasuk pekerjaan sipil seperti rumah RO, piping dari sumber air ke mesin RO, dan distribusi ke gedung.",
        # RAB / BoQ
        "rab_title": "RAB DETAIL SPESIFIKASI",
        "project_label": "Proyek",
        "rab_col_desc": "Uraian",
        "rab_col_price": "Price (Rp)",
        "rab_col_total": "Total (Rp)",
        "total_upper": "TOTAL",
        "grand_total_upper": "GRAND TOTAL",
        # PFD
        "pfd_intro1": "Perusahaan kami membangun dan menginstalasi sendiri mesin Reverse Osmosis untuk menghasilkan produk air berkualitas tinggi.",
        "pfd_intro2": "Sistem kami menggunakan filtrasi pre-treatment, chemical dosing, dan komponen kontrol otomatis untuk menjaga performa serta umur membran.",
        "pfd_caption": "Process Flow Diagram (Ilustrasi Skematis — Tidak Sesuai Skala)",
        "pfd_features_title": "Fitur Instrumentasi & Proteksi:",
        "pfd_fallback": "Instrumentasi dan proteksi mengikuti konfigurasi BoM proyek ini.",
        # Specifications
        "specs_banner": "SPESIFIKASI",
        "overview_title": "GARIS BESAR:",
        "overview_text": "Sistem RO kami didesain untuk memenuhi kebutuhan dalam berbagai kondisi air sumber. Sistem dilengkapi instrumentasi untuk memonitor pre-treatment, backwash filter otomatis, flushing membran otomatis, serta fitur keamanan untuk memudahkan operasi dan menjamin kestabilan sistem jangka panjang.",
        "design_basis_title": "BASIS DESAIN DAN KONFIGURASI SISTEM",
        "design_basis_label": "Basis Desain",
        "design_basis_suffix": "Desain ini didasarkan pada parameter air sumber sebagai berikut :",
        "raw_caption": "Parameter Air Sumber:",
        "product_caption": "Parameter Air Produk RO:",
        "feed_flow": "Feed Flow",
        "turbidity": "Kekeruhan",
        "temperature": "Temperatur",
        "ph": "pH",
        "quantity": "Quantity",
        "capacity": "Kapasitas",
        "recovery": "Recovery",
        "permeate_tds": "Product Water TDS",
        "specific_energy": "Specific Energy (SEC)",
        "product_flow": "Product Flow",
        "concentrate_flow": "Concentrate Flow",
        "target_quality": "Target Kualitas Produk",
        "target_quality_value": "Memenuhi Permenkes RI No. 2/2023 (TDS < 300 mg/L, Coliform & E. coli = 0).",
        "wave_placeholder": "[Placeholder — Menunggu Hasil Simulasi WAVE]",
        # Lab
        "lab_heading": "HASIL UJI LAB AIR BAKU",
        "lab_footnote": "Baku mutu mengacu Permenkes RI No. 2/2023 (Air Higiene dan Sanitasi). Parameter bertanda merah memerlukan perlakuan khusus.",
        "lab_placeholder": "[PLACEHOLDER — HASIL UJI LAB AIR BAKU BELUM DILAMPIRKAN]",
        "lab_param": "Parameter",
        "lab_result": "Hasil",
        "lab_unit": "Satuan",
        "lab_reference": "Baku Mutu",
        "lab_method": "Metode",
        # RO system
        "ro_system_banner": "1.    RO SISTEM",
        "ro_system_sub": "Berikut adalah spesifikasi teknik.",
        "group_ro_module": "RO MODULE",
        # Warranty
        "warranty_banner": "2.    WARRANTY & CLIENT RESPONSIBILITY",
        "w21_title": "2.1 Ketentuan Garansi",
        "w_parts_head": "Garansi Part (Suku Cadang):",
        "w_parts_body": "Meliputi penggantian atau perbaikan suku cadang yang mengalami kerusakan akibat cacat produksi pabrik selama masa garansi. Garansi part sepenuhnya mengikuti syarat dan ketentuan pabrikan/pemasok. Tidak mencakup kerusakan akibat kelalaian operasional (human error) atau force majeure.",
        "w_system_head": "Garansi Sistem:",
        "w_system_body1": "Menjamin keseluruhan sistem beroperasi dengan baik dan menghasilkan kapasitas serta kualitas output sesuai parameter desain yang disepakati.",
        "w_system_body2": "Garansi berlaku 1 tahun sejak mesin mulai berproduksi selama mengikuti SOP operasi & maintenance, di luar consumables seperti cartridge filter dan chemical.",
        "w_membrane_head": "Garansi Membran:",
        "w_membrane_body": "Garansi membran tidak berlaku jika parameter air baku berubah di luar kapabilitas desain RO, contohnya:",
        "w_membrane_sub1": "TDS melebihi desain.",
        "w_membrane_sub2": "Besi, Mangan, Aluminium melebihi kapasitas desain dan parameter lain yang tercantum pada \"Basis Desain dan Konfigurasi Sistem\".",
        "w_log_body": "Pencatatan Data Operasional: pembeli wajib mencatat data operasional harian (logsheet). Salinan logsheet lengkap merupakan dokumen wajib saat klaim garansi.",
        "w_shutdown_body": "Untuk shutdown melebihi 48 jam, membran wajib direndam dalam larutan preservasi yang disetujui (seperti SMBS 1%). Kerusakan akibat bahan kimia tidak kompatibel menjadi tanggung jawab pembeli.",
        "w22_title": "2.2 Commissioning",
        "w22_body": "Testing dan pengecekan sistem secara keseluruhan pada akhir pekerjaan. Teknisi disediakan untuk commissioning alat selama 1 hari.",
        "w23_title": "2.3 Training & Buku Panduan",
        "w23_body": "Training untuk operator diberikan selama 1 hari sesuai kebutuhan. Buku Panduan diberikan pada saat training.",
        "w24_title": "2.4 Tanggung Jawab Client:",
    },
    "en": {
        "proposal_no": "PROPOSAL NO.",
        "client": "CLIENT",
        "attn": "ATTN.",
        "date": "DATE",
        "quotation": "QUOTATION",
        "col_no": "No",
        "col_desc": "Description",
        "col_price": "Price",
        "col_qty": "Qty",
        "col_unit": "Unit",
        "col_total": "Total",
        "stock_nb": "STOCK IS NOT BINDING WITHOUT DOWN PAYMENT",
        "install": "RO SYSTEM INSTALLATION COST",
        "dist": "DISTRIBUTION SYSTEM WITH UV & CHLORINE DOSING",
        "dist_install": "DISTRIBUTION SYSTEM INSTALLATION COST",
        "transport": "TRANSPORTATION AND ACCOMMODATION FOR EQUIPMENT & TECHNICIANS",
        "included": "INCLUDED",
        "civil": "CIVIL WORKS SUCH AS RO ROOM, PIPING FROM WATER SOURCE TO RO UNIT, AND FROM RO UNIT TO STORAGE TANK BY CLIENT",
        "by_client": "BY CLIENT",
        "warranty_line": "1 YEAR SYSTEM WARRANTY INCLUDING MEMBRANE EXCEPT CONSUMABLES",
        "total": "Total",
        "vat": "VAT (PPN 11%)",
        "grand_total": "Grand Total",
        "excluded": "EXCLUDED",
        "note": "Note:",
        "sincerely": "Sincerely,",
        "director_title": "Director",
        "draft_marker": "[DRAFT — PENDING DIRECTOR APPROVAL]",
        "note_dp": "50% Down Payment Upfront, 30% Before Delivery (Max 7 days), 20% Final Payment After Handover.",
        "note_assembly": "Assembly: 4-6 Weeks from receiving down payment, On-Site Installation 2-4 Weeks.",
        "note_validity": "Price validity: Valid until {valid_until} (30 calendar days).",
        "note_validity_default": "Price validity: 30 calendar days from proposal date.",
        "note_ss316": "Delivery: SS316 / Duplex 2205 WATER PUMPS REQUIRE 6-8 WEEKS INDENT, PUMP STOCK NOT BINDING.",
        "note_civil": "Excludes civil works such as the RO room, piping from the water source to the RO unit, and distribution piping to the building.",
        "rab_title": "DETAILED SPECIFICATION BoQ",
        "project_label": "Project",
        "rab_col_desc": "Description",
        "rab_col_price": "Price (Rp)",
        "rab_col_total": "Total (Rp)",
        "total_upper": "TOTAL",
        "grand_total_upper": "GRAND TOTAL",
        "pfd_intro1": "Our company designs, fabricates, and installs complete Reverse Osmosis water treatment systems engineered for consistent product water quality.",
        "pfd_intro2": "The treatment train incorporates pre-treatment filtration, chemical dosing, and automated control components to protect RO membrane performance and lifespan.",
        "pfd_caption": "Process Flow Diagram (Schematic Illustration Only — Not to Scale)",
        "pfd_features_title": "Key Instrumentation & Protection Features:",
        "pfd_fallback": "Instrumentation and protection features follow this project's BoM configuration.",
        "specs_banner": "SPECIFICATIONS",
        "overview_title": "OVERVIEW:",
        "overview_text": "Our RO system is engineered for reliable operation across varying source water conditions. It incorporates instrumentation to monitor pre-treatment stages, automatic filter backwashing, automated membrane flushing, and safety interlocks to ensure ease of operation and long-term operational stability.",
        "design_basis_title": "SYSTEM DESIGN BASIS AND CONFIGURATION",
        "design_basis_label": "Design Basis",
        "design_basis_suffix": "This design is based on the following raw water parameters:",
        "raw_caption": "Raw Water Parameters:",
        "product_caption": "RO Product Water Parameters:",
        "feed_flow": "Feed Flow",
        "turbidity": "Turbidity",
        "temperature": "Temperature",
        "ph": "pH",
        "quantity": "Quantity",
        "capacity": "Daily Capacity",
        "recovery": "Recovery",
        "permeate_tds": "Product Water TDS",
        "specific_energy": "Specific Energy (SEC)",
        "product_flow": "Product Flow",
        "concentrate_flow": "Concentrate Flow",
        "target_quality": "Product Water Quality Target",
        "target_quality_value": "Meets Permenkes RI No. 2/2023 (TDS < 300 mg/L, Coliform & E. coli = 0).",
        "wave_placeholder": "[Placeholder — Pending WAVE Projection]",
        "lab_heading": "RAW WATER LAB TEST RESULTS",
        "lab_footnote": "Reference standard: Permenkes RI No. 2/2023 (Water for Hygiene and Sanitation). Parameters highlighted in red require dedicated treatment.",
        "lab_placeholder": "[PLACEHOLDER — RAW WATER LABORATORY ANALYSIS REPORT NOT ATTACHED]",
        "lab_param": "Parameter",
        "lab_result": "Result",
        "lab_unit": "Unit",
        "lab_reference": "Standard",
        "lab_method": "Method",
        "ro_system_banner": "1.    RO SYSTEM",
        "ro_system_sub": "Technical specifications for each sub-system are detailed below.",
        "group_ro_module": "RO MODULE",
        "warranty_banner": "2.    WARRANTY & CLIENT RESPONSIBILITY",
        "w21_title": "2.1 Warranty Terms",
        "w_parts_head": "Parts Warranty:",
        "w_parts_body": "Covers replacement or repair of components exhibiting factory manufacturing defects during the warranty period. All component warranties are governed strictly by the terms, conditions, and warranty durations of the respective OEM manufacturers or suppliers. This warranty excludes damage resulting from operator negligence (human error) or force majeure events.",
        "w_system_head": "System Warranty:",
        "w_system_body1": "Guarantees that the complete RO system operates properly and delivers capacity and product water quality in accordance with the agreed design basis.",
        "w_system_body2": "The warranty is valid for 1 year from commissioning/initial production, provided SOP and scheduled maintenance are followed, excluding consumables such as cartridge filters and treatment chemicals.",
        "w_membrane_head": "Membrane Warranty:",
        "w_membrane_body": "Membrane warranty becomes void if feed water quality deviates beyond the agreed RO Design Basis, including:",
        "w_membrane_sub1": "Raw water TDS exceeding the design specification.",
        "w_membrane_sub2": "Iron, Manganese, Aluminium, or other contaminants exceeding pre-treatment design tolerances stated in \"System Design Basis and Configuration\".",
        "w_log_body": "Operational Data Logging: the Client must record daily operating parameters (logsheet) consistently. Complete copies of daily logsheets are mandatory supporting documentation for any warranty claim.",
        "w_shutdown_body": "For any operational shutdown exceeding 48 hours, RO membranes must be flushed and preserved in an approved preservative solution (e.g., 1% SMBS). Membrane damage caused by incompatible chemicals is the Client's responsibility.",
        "w22_title": "2.2 Commissioning",
        "w22_body": "Comprehensive system functional testing and verification will be conducted upon completion of installation. Technician support for commissioning is provided for 1 day.",
        "w23_title": "2.3 Operator Training & Manual Book",
        "w23_body": "On-site operator training will be provided for 1 day as required. An Operation & Maintenance Manual Book will be handed over during training.",
        "w24_title": "2.4 Client Responsibilities:",
    },
}

_CLIENT_RESP_ID = [
    "Menyediakan tempat aman dari hujan dan matahari beserta fondasi untuk unit RO.",
    "Menyediakan tangki air sumber, tangki produk dan pemipaan sampai unit RO.",
    "Menyediakan jalur dan pemipaan drainase untuk unit RO.",
    "Menyediakan listrik termasuk pemasangan kabel yang cukup dan stabil sampai ke panel RO.",
    "Menyiapkan infrastruktur sipil untuk unit RO.",
    "Menyediakan pompa dari sumur yang cukup sesuai kebutuhan unit RO.",
    "Menyediakan pemipaan dari unit RO dan ke unit RO.",
    "Menyediakan chemical dan cartridge untuk keperluan unit RO setelah 1 bulan instalasi dan menggantinya secara rutin sesuai kondisi air input.",
    "Sirkulasi udara apabila ruangan tertutup dengan temperatur tidak melebihi 30 derajat celcius.",
    "Melakukan perawatan mesin seperti backwash/rinse FRP filter tank, mengisi chemical tangki dosing, mengganti cartridge rutin, dan mencatat pressure indikator, flow meter serta TDS.",
]


def _client_responsibilities(lang: str) -> list[str]:
    if lang == "id":
        return _CLIENT_RESP_ID
    return list(DEFAULT_CLIENT_RESPONSIBILITIES)


def _quotation_notes(project: Project, summary: dict[str, Any], lang: str) -> list[str]:
    t = _TEXTS[lang]
    valid = str(summary.get("valid_until") or "")[:10]
    notes: list[str] = [t["note_dp"], t["note_assembly"]]
    if valid:
        notes.append(t["note_validity"].format(valid_until=valid))
    else:
        notes.append(t["note_validity_default"])
    if _has_ss316_pump(project):
        notes.insert(0, t["note_ss316"])
    notes.append(t["note_civil"])
    return notes


# ---------------------------------------------------------------------------
# Equipment specification cards (dynamic, derived from active BoM + projection)
# ---------------------------------------------------------------------------
def _extract_spec_cards(project: Project, summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Build dynamic equipment specification cards derived strictly from active BoM items & projection."""
    mods = project.active_modules_json or {}
    proj = project.projection_params_json or {}
    field = project.field_notes_json or {}
    active_items = [i for i in (project.bom_items or []) if i.is_active]

    def find_bom(cat: str, kw: str = "") -> ProjectBomItem | None:
        for it in active_items:
            if it.category_code == cat and (not kw or kw.lower() in it.item_name.lower()):
                return it
        return None

    feed_flow = resolve_fallback_feed_flow(project.capacity_m3_day, proj, field)
    feed_pump = find_bom("10_POMPA_MOTOR", "feed") or find_bom("10_POMPA_MOTOR", "chlf")
    hpp_pump = (
        find_bom("10_POMPA_MOTOR", "hpp")
        or find_bom("10_POMPA_MOTOR", "cdmf")
        or find_bom("10_POMPA_MOTOR", "cdlf")
        or find_bom("10_POMPA_MOTOR", "high-pressure")
        or find_bom("10_POMPA_MOTOR", "plunger")
    )

    cards: list[dict[str, Any]] = []

    # 1.1 Feed Pump
    fp_mat = "Duplex 2205" if (feed_pump and "duplex" in feed_pump.item_name.lower()) else (
        "SS316" if (feed_pump and "316" in feed_pump.item_name) else "SS304"
    )
    fp_kw = feed_pump.power_kw if (feed_pump and feed_pump.power_kw > 0) else 2.2
    power_phase_lbl = _power_supply_label(field)
    cards.append(
        {
            "num": "1.1",
            "title": "FEED PUMP",
            "desc": "",
            "specs": [
                ("Quantity", f"{int(feed_pump.qty) if feed_pump else 1} pc"),
                ("Brand", "CNP or equal"),
                ("Model", feed_pump.item_name[:48] if feed_pump else "CNP CHLF"),
                ("Flow", f"{feed_flow} m3 / jam"),
                ("Material", fp_mat),
                ("Power", f"{fp_kw} kW / {power_phase_lbl}, 50Hz"),
            ],
            "image": "feed_pump.jpeg",
        }
    )

    sec_idx = 2
    if mods.get("sand_filter"):
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "SILICA SAND FILTER",
                "desc": "Silica Sand is used to capture suspended particles and sediments before downstream filtration.",
                "specs": [
                    ("Quantity", "1 pc with Automatic Valve"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Material", "FRP (150 Psi)"),
                    ("Media Type", "Silica Sand (KDK High Quality)"),
                    ("Brand", "Nanotec / Runxin"),
                ],
                "image": "frp_sand_filter.png",
            }
        )
        sec_idx += 1

    if mods.get("manganese_filter"):
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "MANGANESE GREENSAND FILTER",
                "desc": "Ferrolite / Manganese Greensand removes dissolved Iron (Fe), Manganese (Mn), and H2S before entering the RO system.",
                "specs": [
                    ("Quantity", "1 pc with Automatic 3-Way Valve"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Material", "FRP (150 Psi, S.M Filter)"),
                    ("Media Type", "Manganese Greensand / Ferrolite"),
                    ("Brand", "Nanotec / Runxin"),
                ],
                "image": "frp_sand_filter.png",
            }
        )
        sec_idx += 1

    if mods.get("carbon_filter", True):
        frp_b = find_bom("11_FRP_MEDIA", "frp")
        frp_size = "3072"
        if frp_b:
            m = re.search(r"FRP\s+(\d{4})", frp_b.item_name)
            if m:
                frp_size = m.group(1)
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "ACTIVATED CARBON FILTER",
                "desc": "Activated carbon is used to capture organic matter, odor, and residual chlorine from the source water.",
                "specs": [
                    ("Quantity", "1 pc with Automatic Valve"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Size", frp_size),
                    ("Material", "FRP"),
                    ("Media Type", "Activated Carbon Filter"),
                    ("Brand", "Nanotec / Haycarb"),
                ],
                "image": "frp_carbon_filter.png",
            }
        )
        sec_idx += 1

    if mods.get("softener_filter"):
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "WATER SOFTENER (ION EXCHANGE RESIN)",
                "desc": "Strong acid cation exchange resin removes Calcium and Magnesium hardness ions (kapur) to prevent severe RO membrane scaling.",
                "specs": [
                    ("Quantity", "1 pc FRP Vessel + Brine Tank 100L"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Material", "FRP (150 Psi, S.M Softener)"),
                    ("Media Type", "Cation Exchange Resin (Purolite C100E / Lewatit)"),
                    ("Control Valve", "Runxin Automatic 5-Cycle Brine Regeneration"),
                ],
                "image": "frp_carbon_filter.png",
            }
        )
        sec_idx += 1

    if mods.get("cartridge_filter", True):
        cart_item = find_bom("08_HOUSING_CARTRIDGE", "housing") or find_bom("08_HOUSING_CARTRIDGE", "cartridge")
        cart_size_lbl = '40" UPVC Multi-Cartridge' if (cart_item and '40"' in cart_item.item_name) else (
            '20" Big Blue' if (cart_item and '20"' in cart_item.item_name) else ('40"' if feed_flow >= 5 else '20" Big Blue')
        )
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "CARTRIDGE FILTER",
                "desc": "Cartridge Filters capture fine suspended solids before the RO membranes using corrosion-free UPVC/PP housing.",
                "specs": [
                    ("Quantity", "1 set (5 Micron & 1 Micron)"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Cartridge Size", cart_size_lbl),
                ],
                "image": "cartridge_filter.png",
            }
        )
        sec_idx += 1

    # RO MODULE
    hpp_mat = (
        "Duplex 2205"
        if (hpp_pump and "duplex" in hpp_pump.item_name.lower())
        else ("SS316" if (hpp_pump and "316" in hpp_pump.item_name) else "SS304")
    )
    hpp_kw = hpp_pump.power_kw if (hpp_pump and hpp_pump.power_kw > 0) else 4.5
    cards.append(
        {
            "num": f"1.{sec_idx}.1",
            "title": "RO High Pressure Pump",
            "desc": "",
            "specs": [
                ("Quantity of Pump", f"{int(hpp_pump.qty) if hpp_pump else 1} Unit"),
                ("Brand", "CNP or equal"),
                ("Nominal Capacity", f"{feed_flow} m3/hour"),
                ("Operating Pressure", f"{proj.get('feed_pressure_bar', 12)} bar"),
                ("Material of Construction", hpp_mat),
                ("Power", f"{hpp_kw} kW"),
                ("Electrical", _power_supply_label(field)),
            ],
            "image": "hpp_pump.jpeg",
        }
    )
    cards.append(
        {
            "num": f"1.{sec_idx}.2",
            "title": "RO Membranes",
            "desc": "",
            "specs": [
                ("Quantity", f"{proj.get('membrane_qty', 4)} Unit"),
                ("Brand", str(proj.get("membrane_brand", "DuPont FilmTec / LG or equal"))),
                ("Model", str(proj.get("membrane_model", "BW30 PRO-400"))),
                ("Type", "Spiral wound, Thin-Film Composite (TFC)"),
            ],
            "image": "ro_membrane.jpeg",
        }
    )
    cards.append(
        {
            "num": f"1.{sec_idx}.3",
            "title": "Pressure Vessels",
            "desc": "",
            "specs": [
                ("Quantity", f"{proj.get('pv_qty', 1)} PV x {proj.get('elements_per_pv', 4)} Element"),
                ("Material", "FRP"),
                ("Pressure Rating", "1000 psi" if (project.system_type == "SWRO" or project.raw_tds_ppm >= 10000) else ("450 psi" if (float(proj.get("feed_pressure_bar") or 12) > 20 or project.raw_tds_ppm >= 3000) else "300 psi")),
                ("Size", '8"' if "400" in str(proj.get("membrane_model", "400")) else '4"'),
            ],
            "image": "pressure_vessel.jpg",
        }
    )
    if mods.get("product_tank", True):
        cards.append(
            {
                "num": f"1.{sec_idx}.4",
                "title": "RO PRODUCT TANK",
                "desc": "Total Drain (TD) Polyethylene storage tank for clean RO permeate water.",
                "specs": [
                    ("Quantity", f"{field.get('product_tank_qty', 5)} pcs"),
                    ("Merk", "Penguin or Mpoin or equal"),
                    ("Material", "PE (Polyethylene)"),
                    ("Type", "TD (Total Drain)"),
                    ("Capacity", f"{field.get('product_tank_capacity_l', 2000)} Liter"),
                ],
                "image": "product_tank.png",
            }
        )
    if mods.get("antiscalant_dosing"):
        cards.append(
            {
                "num": f"1.{sec_idx}.5",
                "title": "ANTISCALANT DOSING SYSTEM",
                "desc": "Antiscalant Dosing system to prevent mineral scaling on RO membranes.",
                "specs": [
                    ("Dosing Pump", "(INCLUDED)"),
                    ("Brand", "PROMINENT® GERMANY / LMI Milton Roy USA"),
                    ("Capacity", "max 5 L/h"),
                    ("Dosing Tank", "250 Liter PE (INCLUDED)"),
                ],
                "image": "dosing_pump.png",
            }
        )
    if mods.get("ozone_generator"):
        cards.append(
            {
                "num": f"1.{sec_idx}.6",
                "title": "OZONE GENERATOR",
                "desc": "Ozone injected after RO Permeate before Clean Tank for sanitation.",
                "specs": [("Capacity", "Max 10 gram/hour"), ("Power", "220V 50Hz")],
                "image": "ozone_generator.jpeg",
            }
        )
    sec_idx += 1

    if mods.get("cip_system"):
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "CIP SYSTEM (CLEANING-IN-PLACE)",
                "desc": "Dedicated membrane chemical cleaning pump, 250L CIP tank, and cartridge filter.",
                "specs": [
                    ("CIP Tank", "250 Liter PE"),
                    ("CIP Pump", f"CNP CHLF / DAB ({hpp_mat})"),
                    ("Piping", "PVC / SS316"),
                ],
                "image": "feed_pump.jpeg",
            }
        )
        sec_idx += 1

    cards.append(
        {
            "num": f"1.{sec_idx}",
            "title": "INSTRUMENTATION, PLC CONTROL PANEL & PIPING",
            "desc": "Automated PLC Siemens LOGO! operation (Normal Production, Auto Flushing, Emergency Stop, Fault Protection) with Schneider VFD & SS316 instrumentation.",
            "specs": [
                ("PLC & HMI", "SIEMENS LOGO! with Built-in LCD"),
                ("VFD & Electrical", "Schneider / ABB Industrial Parts"),
                ("Pressure Gauge & Switch", "SS316 Liquid Filled & Danfoss KP1/KP5"),
                ("Flow & TDS Monitor", "Permeate/Concentrate Flow Meter & In-line TDS"),
                ("High/Low/Permeate Pipes", "PPR PN20 / PVC AW / Permeate SS316"),
                ("Skid Structure", "Stainless / Steel with Marine Grade Paint"),
            ],
            "image": "plc_siemens_logo.jpeg",
        }
    )

    if field.get("include_distribution_system"):
        cards.append(
            {
                "num": "1.10",
                "title": "DISTRIBUTION SYSTEM (JOCKEY PUMPS, UV & CHLORINE DOSING)",
                "desc": "Dual Jockey Pump configuration with VFD, Viqua UV Sterilizer, Chlorine Dosing (0.2-0.5 mg/L Permenkes), SS316 distribution manifold, and 200L Global Pressure Tank.",
                "specs": [
                    ("Distribution Pumps", "2 Units Jockey Configuration (SS316)"),
                    ("UV Sterilizer", "Viqua VP 950 (up to 6000 L/h) + Matsuyama AVR 1kW"),
                    ("Chlorine Dosing", "PROMINENT® / LMI + 250L PE Tank"),
                    ("Pressure Tank", "Global 200L (10 bar / 150 psi)"),
                    ("Distribution Power", f"{summary.get('dist_power_kw', 4.4)} kW"),
                ],
                "image": "uv_sterilizer.jpeg",
            }
        )

    return cards


# ---------------------------------------------------------------------------
# Lab data helpers
# ---------------------------------------------------------------------------
_LAB_PARAM_SPECS: list[dict[str, Any]] = [
    {"key": "tds_ppm", "id": "Padatan Terlarut Total (TDS)", "en": "Total Dissolved Solids (TDS)", "unit": "mg/L", "limit": 300.0},
    {"key": "turbidity_ntu", "id": "Kekeruhan", "en": "Turbidity", "unit": "NTU", "limit": 3.0},
    {"key": "ph", "id": "pH", "en": "pH", "unit": "-", "limit": None, "range": (6.5, 8.5)},
    {"key": "iron_ppm", "id": "Besi Terlarut (Fe)", "en": "Dissolved Iron (Fe)", "unit": "mg/L", "limit": 0.2},
    {"key": "manganese_ppm", "id": "Mangan Terlarut (Mn)", "en": "Dissolved Manganese (Mn)", "unit": "mg/L", "limit": 0.1},
    {"key": "hardness_ppm", "id": "Kesadahan Total", "en": "Total Hardness", "unit": "mg/L", "limit": 500.0},
    {"key": "chlorine_ppm", "id": "Klorin Bebas", "en": "Free Chlorine", "unit": "mg/L", "limit": 5.0},
    {"key": "chloride_ppm", "id": "Klorida (Cl)", "en": "Chloride (Cl)", "unit": "mg/L", "limit": 250.0},
    {"key": "silica_ppm", "id": "Silika (SiO2)", "en": "Silica (SiO2)", "unit": "mg/L", "limit": None},
    {"key": "temperature_c", "id": "Temperatur", "en": "Temperature", "unit": "°C", "limit": None},
    {"key": "calcium_ppm", "id": "Kalsium (Ca)", "en": "Calcium (Ca)", "unit": "mg/L", "limit": None},
    {"key": "magnesium_ppm", "id": "Magnesium (Mg)", "en": "Magnesium (Mg)", "unit": "mg/L", "limit": None},
    {"key": "bicarbonate_ppm", "id": "Bikarbonat (HCO3)", "en": "Bicarbonate (HCO3)", "unit": "mg/L", "limit": None},
    {"key": "sulfate_ppm", "id": "Sulfat (SO4)", "en": "Sulfate (SO4)", "unit": "mg/L", "limit": 250.0},
    {"key": "coliform_cfu", "id": "Total Coliform", "en": "Total Coliform", "unit": "CFU/100 mL", "limit": 0.0},
    {"key": "h2s_ppm", "id": "Hidrogen Sulfida (H2S)", "en": "Hydrogen Sulfide (H2S)", "unit": "mg/L", "limit": None},
    {"key": "aluminium_ppm", "id": "Aluminium (Al)", "en": "Aluminium (Al)", "unit": "mg/L", "limit": 0.2},
    {"key": "toc_ppm", "id": "Total Organic Carbon (TOC)", "en": "Total Organic Carbon (TOC)", "unit": "mg/L", "limit": None},
    {"key": "oil_grease_ppm", "id": "Minyak & Lemak", "en": "Oil & Grease", "unit": "mg/L", "limit": None},
    {"key": "sdi", "id": "SDI (Silt Density Index)", "en": "SDI (Silt Density Index)", "unit": "-", "limit": None},
    {"key": "color_tcu", "id": "Warna", "en": "Color", "unit": "TCU", "limit": 15.0},
]


def _lab_param_label(spec: dict[str, Any], lang: str) -> str:
    return str(spec["id"] if lang == "id" else spec["en"])


def _lab_reference(spec: dict[str, Any], lang: str) -> str:
    if spec.get("range"):
        lo, hi = spec["range"]
        return f"{lo:g} - {hi:g}"
    limit = spec.get("limit")
    if limit is None:
        return "n/a"
    unit = spec.get("unit") or ""
    return f"{_fmt_any(limit)} {unit}".strip()


def _lab_is_high(spec: dict[str, Any], value: Any) -> bool:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return False
    rng = spec.get("range")
    if rng:
        return not (float(rng[0]) <= f <= float(rng[1]))
    limit = spec.get("limit")
    return limit is not None and f > float(limit)


def _has_numeric_lab_data(lab: dict[str, Any]) -> bool:
    if any(lab.get(s["key"]) is not None and lab.get(s["key"]) != "" for s in _LAB_PARAM_SPECS):
        return True
    extras = lab.get("extra_parameters")
    return isinstance(extras, list) and any(
        isinstance(e, dict) and e.get("value") is not None and str(e.get("value")).strip() != ""
        for e in extras
    )


def _extra_is_high(value: Any, limit: Any, status: Any) -> bool:
    if str(status or "").strip().upper() in {"HIGH", "EXCEED", "FAIL", "WARNING"}:
        return True
    try:
        v = float(value)
        lim = float(str(limit).replace("<", "").replace("<=", "").strip().split()[0])
        return v > lim
    except (TypeError, ValueError, IndexError):
        return False


def _lab_rows(lab: dict[str, Any], lang: str) -> list[tuple[str, str, str, str, bool]]:
    """(parameter label, result, unit, reference, is_high) for actually provided values only."""
    rows: list[tuple[str, str, str, str, bool]] = []
    seen_keys: set[str] = set()
    for spec in _LAB_PARAM_SPECS:
        value = lab.get(spec["key"])
        if value is None or value == "":
            continue
        seen_keys.add(str(spec["key"]))
        rows.append(
            (
                _lab_param_label(spec, lang),
                _fmt_any(value),
                str(spec.get("unit") or "-"),
                _lab_reference(spec, lang),
                _lab_is_high(spec, value),
            )
        )
    extras = lab.get("extra_parameters")
    if isinstance(extras, list):
        for item in extras:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip()
            if key and key in seen_keys:
                continue
            label = str(item.get("label") or key or "").strip()
            val = item.get("value")
            if not label or val is None or str(val).strip() == "":
                continue
            unit = str(item.get("unit") or "-").strip() or "-"
            limit = item.get("limit")
            ref_str = str(limit).strip() if limit is not None and str(limit).strip() != "" else "n/a"
            rows.append(
                (
                    label,
                    _fmt_any(val) if isinstance(val, (int, float)) else str(val).strip(),
                    unit,
                    ref_str,
                    _extra_is_high(val, limit, item.get("status")),
                )
            )
    return rows


def _normalize_lhu_reports(lab: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize lab_params_json['lhu_reports'] into title/meta/rows for native tables."""
    raw = lab.get("lhu_reports")
    if not isinstance(raw, list):
        return []
    reports: list[dict[str, Any]] = []
    for rep in raw:
        if not isinstance(rep, dict):
            continue
        raw_rows = rep.get("rows") or rep.get("results") or []
        rows: list[tuple[str, str, str, str, str, str, bool]] = []
        for item in raw_rows:
            if isinstance(item, dict):
                rows.append(
                    (
                        str(item.get("no", len(rows) + 1)),
                        str(item.get("parameter") or item.get("name") or ""),
                        str(item.get("result") or item.get("value") or ""),
                        str(item.get("unit") or ""),
                        str(item.get("standard") or item.get("reference") or item.get("limit") or ""),
                        str(item.get("method") or ""),
                        bool(item.get("is_high") or item.get("exceeds") or item.get("over_limit") or False),
                    )
                )
            elif isinstance(item, (list, tuple)):
                vals = [str(v) for v in item] + [""] * 7
                rows.append((vals[0], vals[1], vals[2], vals[3], vals[4], vals[5], bool(item[6]) if len(item) > 6 else False))
        if rows:
            reports.append(
                {
                    "title": str(rep.get("title") or rep.get("name") or f"LHU {len(reports) + 1}"),
                    "meta": str(rep.get("meta") or rep.get("metadata") or rep.get("subtitle") or ""),
                    "rows": rows,
                }
            )
    return reports


def _lab_image_paths(lab: dict[str, Any]) -> list[Path]:
    names: list[str] = []
    for name in lab.get("lab_image_paths") or []:
        if isinstance(name, str) and name:
            names.append(name)
    if isinstance(lab.get("lab_image_path"), str) and lab["lab_image_path"]:
        names.append(lab["lab_image_path"])
    paths: list[Path] = []
    seen: set[Path] = set()
    for name in names:
        p = _resolve_media(name)
        if p is not None and p.exists() and p not in seen:
            seen.add(p)
            paths.append(p)
    return paths


def _rasterize_pdf_first_page(pdf_path: Path) -> Path | None:
    """Rasterize page 1 of a PDF lab report to PNG (PyMuPDF) so it can be embedded."""
    try:
        import pymupdf
    except Exception:
        return None
    try:
        with pymupdf.open(str(pdf_path)) as pdf:
            if pdf.page_count == 0:
                return None
            pix = pdf[0].get_pixmap(dpi=150)
            out = EXPORTS_DIR / f"_lab_raster_{uuid.uuid4().hex}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            pix.save(str(out))
            return out
    except Exception:
        return None


def _embed_ready_image(path: Path) -> Path | None:
    if not path.exists():
        return None
    if path.suffix.lower() == ".pdf":
        return _rasterize_pdf_first_page(path)
    return path


# ---------------------------------------------------------------------------
# DOCX low-level helpers
# ---------------------------------------------------------------------------
def _mm_to_dxa(val_mm: float) -> int:
    return round(val_mm * 56.6929133858)


def _set_cell_width_mm(cell, width_mm: float) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag == qn("w:tcW"):
            tc_pr.remove(child)
    tc_w = OxmlElement("w:tcW")
    tc_w.set(qn("w:w"), str(_mm_to_dxa(width_mm)))
    tc_w.set(qn("w:type"), "dxa")
    tc_pr.append(tc_w)


def _set_table_fixed_width(table, col_widths_mm: list[float]) -> None:
    table.autofit = False
    total_dxa = _mm_to_dxa(sum(col_widths_mm))
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout", "w:tblInd"):
        for child in list(tbl_pr):
            if child.tag == qn(tag):
                tbl_pr.remove(child)

    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(total_dxa))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)

    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), "0")
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_ind)

    tbl_layout = OxmlElement("w:tblLayout")
    tbl_layout.set(qn("w:type"), "fixed")
    tbl_pr.append(tbl_layout)

    tbl_grid = table._tbl.tblGrid
    for child in list(tbl_grid):
        tbl_grid.remove(child)
    for w_mm in col_widths_mm:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(_mm_to_dxa(w_mm)))
        tbl_grid.append(gc)

    for row in table.rows:
        for idx, w_mm in enumerate(col_widths_mm):
            if idx < len(row.cells):
                _set_cell_width_mm(row.cells[idx], w_mm)


def _merge_row_cells(row, start_idx: int, end_idx: int, total_width_mm: float) -> Any:
    merged = row.cells[start_idx].merge(row.cells[end_idx])
    _set_cell_width_mm(merged, total_width_mm)
    return merged


def _set_cell_bg(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag == qn("w:shd"):
            tc_pr.remove(child)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_cell_borders(cell, color: str = "FFFFFF", sz: str = "6", val: str = "single") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag == qn("w:tcBorders"):
            tc_pr.remove(child)
    tc_borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        tc_borders.append(el)
    tc_pr.append(tc_borders)


def _clear_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    for child in list(tbl_pr):
        if child.tag == qn("w:tblBorders"):
            tbl_pr.remove(child)
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tbl_pr.append(borders)


def _set_cell_margins(cell, top: int = 60, bottom: int = 60, left: int = 90, right: int = 90) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag == qn("w:tcMar"):
            tc_pr.remove(child)
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


_PPR_AFTER_PBDR = (
    "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap", "w:overflowPunct",
    "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi", "w:adjustRightInd",
    "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing", "w:mirrorIndents",
    "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment", "w:textboxTightWrap",
    "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
)
_PPR_AFTER_SHD = _PPR_AFTER_PBDR[1:]


def _set_paragraph_box(paragraph, color: str = "94A3B8", fill: str = "F8FAFC", sz: str = "12", val: str = "dashed") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "6")
        el.set(qn("w:color"), color)
        p_bdr.append(el)
    p_pr.insert_element_before(p_bdr, *_PPR_AFTER_PBDR)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.insert_element_before(shd, *_PPR_AFTER_SHD)


def _set_row_height_mm(row, height_mm: float) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_h = OxmlElement("w:trHeight")
    tr_h.set(qn("w:val"), str(_mm_to_dxa(height_mm)))
    tr_h.set(qn("w:hRule"), "atLeast")
    tr_pr.append(tr_h)


def _add_field_run(paragraph, field_code: str) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_code} "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def _docx_image_stream(path: Path) -> io.BytesIO | None:
    """Convert any image (JPEG included) to a PNG BytesIO so python-docx never raises UnrecognizedImageError."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
                im = im.convert("RGBA")
            elif im.mode != "RGB":
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            buf.seek(0)
            return buf
    except Exception:
        return None


def _add_picture_docx(paragraph, path: Path | str, width_mm: float | None = None, height_mm: float | None = None) -> bool:
    stream = _docx_image_stream(Path(path))
    if stream is None:
        return False
    run = paragraph.add_run()
    kwargs: dict[str, Any] = {}
    if width_mm:
        kwargs["width"] = Mm(width_mm)
    if height_mm:
        kwargs["height"] = Mm(height_mm)
    try:
        run.add_picture(stream, **kwargs)
        return True
    except Exception:
        return False


def _spacer_docx(doc, pts: float = 6) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().font.size = Pt(pts)


def _banner_docx(doc, title: str, bg: str = _AMBER, fg: tuple[int, int, int] = (0, 0, 0), centered: bool = True, underline: bool = False, size: float = 13) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
    _set_table_fixed_width(tbl, [CONTENT_W_MM])
    cell = tbl.rows[0].cells[0]
    _set_cell_bg(cell, bg)
    _set_cell_borders(cell, color=bg, sz="4", val="single")
    _set_cell_margins(cell, top=70, bottom=70, left=120, right=120)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if centered else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(title)
    r.bold = True
    r.underline = underline
    r.font.name = "Cambria"
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor(*fg)


def _heading_docx(doc, text: str, size: float = 11.5, underline: bool = True, space_before: float = 8, space_after: float = 4, color: RGBColor | None = None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    r.bold = True
    r.underline = underline
    r.font.size = Pt(size)
    if color is not None:
        r.font.color.rgb = color
    return p


def _body_docx(doc, text: str, size: float = 9.5, italic: bool = False, justify: bool = False, space_after: float = 4):
    p = doc.add_paragraph()
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(_clean_text(text))
    r.font.size = Pt(size)
    r.italic = italic
    return p


# ---------------------------------------------------------------------------
# DOCX header / footer (letterhead ONLY on the first page)
# ---------------------------------------------------------------------------
def _add_letterhead_docx(header) -> None:
    tbl = header.add_table(rows=1, cols=2, width=Mm(CONTENT_W_MM))
    tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
    _clear_table_borders(tbl)
    _set_table_fixed_width(tbl, [60.0, 110.0])
    c0, c1 = tbl.rows[0].cells
    _set_cell_margins(c0, top=0, bottom=40, left=0, right=60)
    _set_cell_margins(c1, top=0, bottom=40, left=0, right=0)
    c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    logo_path = _resolve_media("tiwa_logo.jpeg")
    if logo_path:
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        _add_picture_docx(p0, logo_path, width_mm=52)

    p1 = c1.paragraphs[0]
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(1)
    r_name = p1.add_run(f"{COMPANY_INFO['name']}\n")
    r_name.bold = True
    r_name.font.name = "Cambria"
    r_name.font.size = Pt(14)
    r_name.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    r_addr = p1.add_run(COMPANY_INFO["address"])
    r_addr.font.name = "Cambria"
    r_addr.font.size = Pt(8.5)
    r_addr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    ct = c1.add_table(rows=2, cols=4)
    _clear_table_borders(ct)
    _set_table_fixed_width(ct, [13.0, 41.0, 15.0, 41.0])
    contact_grid = [
        ("Telp", f": {COMPANY_INFO['phone']}", "Mobile", f": {COMPANY_INFO['mobile']}"),
        ("Email", f": {COMPANY_INFO['email']}", "Website", f": {COMPANY_INFO['website']}"),
    ]
    for r_i, row_vals in enumerate(contact_grid):
        for c_i, val in enumerate(row_vals):
            cc = ct.rows[r_i].cells[c_i]
            _set_cell_margins(cc, top=10, bottom=10, left=0, right=20)
            cp = cc.paragraphs[0]
            cp.paragraph_format.space_before = Pt(0)
            cp.paragraph_format.space_after = Pt(0)
            cr = cp.add_run(val)
            cr.font.name = "Cambria"
            cr.font.size = Pt(8.5)
            cr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    rule_tbl = header.add_table(rows=1, cols=1, width=Mm(CONTENT_W_MM))
    rule_tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
    _set_table_fixed_width(rule_tbl, [CONTENT_W_MM])
    rc = rule_tbl.rows[0].cells[0]
    _set_cell_margins(rc, top=0, bottom=0, left=0, right=0)
    tc_pr = rc._tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    for s in ("left", "right", "bottom"):
        el = OxmlElement(f"w:{s}")
        el.set(qn("w:val"), "none")
        tc_borders.append(el)
    top_b = OxmlElement("w:top")
    top_b.set(qn("w:val"), "single")
    top_b.set(qn("w:sz"), "12")
    top_b.set(qn("w:color"), "1E3A8A")
    tc_borders.append(top_b)
    tc_pr.append(tc_borders)
    rc.paragraphs[0].paragraph_format.space_before = Pt(0)
    rc.paragraphs[0].paragraph_format.space_after = Pt(0)


def _add_footer_docx(footer, lang: str) -> None:
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    label = "Halaman " if lang == "id" else "Page "
    r = p.add_run(label)
    r.font.size = Pt(8)
    r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    _add_field_run(p, "PAGE")
    r2 = p.add_run(" / ")
    r2.font.size = Pt(8)
    r2.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    _add_field_run(p, "NUMPAGES")


# ---------------------------------------------------------------------------
# DOCX shared sections
# ---------------------------------------------------------------------------
def _add_signature_docx(doc, project: Project, lang: str) -> None:
    t = _TEXTS[lang]
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    p.add_run(f"{t['sincerely']}\n{COMPANY_INFO['name']}")
    if project.status == "APPROVED":
        sig = _resolve_media("signature_boen_welly.png")
        p_sig = doc.add_paragraph()
        p_sig.paragraph_format.space_before = Pt(4)
        p_sig.paragraph_format.space_after = Pt(4)
        if sig:
            _add_picture_docx(p_sig, sig, width_mm=38)
    else:
        p_d = doc.add_paragraph(t["draft_marker"])
        p_d.runs[0].italic = True
        p_d.paragraph_format.space_before = Pt(10)
        p_d.paragraph_format.space_after = Pt(10)
    p_dir = doc.add_paragraph()
    r = p_dir.add_run(f"{COMPANY_INFO['director_name']}\n")
    r.bold = True
    r.underline = True
    p_dir.add_run(t["director_title"])


def _quotation_rows(project: Project, summary: dict[str, Any], lang: str) -> list[tuple[str, str, str, str, str, str, bool, bool]]:
    t = _TEXTS[lang]
    sys_full = "SEA WATER REVERSE OSMOSIS" if project.system_type == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"
    rows: list[tuple[str, str, str, str, str, str, bool, bool]] = [
        (
            "1",
            f"BIOWATER™ {project.capacity_m3_day:.0f} M3/DAY {project.raw_tds_ppm:.0f} PPM\n{sys_full}",
            _fmt_rp(summary["ro_unit_selling_price"]),
            "1",
            "Lot",
            _fmt_rp(summary["ro_unit_selling_price"]),
            True,
            False,
        ),
        ("", t["stock_nb"], "", "", "", "", False, True),
    ]
    item_no = 2
    if summary.get("ro_installation_selling_price", 0) > 0:
        rows.append((str(item_no), t["install"], _fmt_rp(summary["ro_installation_selling_price"]), "1", "Lot", _fmt_rp(summary["ro_installation_selling_price"]), True, False))
        item_no += 1
    if summary.get("include_distribution_system"):
        rows.append((str(item_no), t["dist"], _fmt_rp(summary["dist_selling_price"]), "1", "Lot", _fmt_rp(summary["dist_selling_price"]), True, False))
        item_no += 1
        if summary.get("dist_installation_selling_price", 0) > 0:
            rows.append((str(item_no), t["dist_install"], _fmt_rp(summary["dist_installation_selling_price"]), "1", "Lot", _fmt_rp(summary["dist_installation_selling_price"]), True, False))
            item_no += 1
    rows.append((str(item_no), t["transport"], t["included"], "1", "Lot", t["included"], False, False))
    rows.append((str(item_no + 1), t["civil"], t["by_client"], "", "", "", True, True))
    rows.append((str(item_no + 2), t["warranty_line"], "", "", "", "", True, False))
    return rows


def _quotation_page_docx(doc, project: Project, summary: dict[str, Any], lang: str) -> None:
    t = _TEXTS[lang]
    _banner_docx(doc, t["quotation"], bg=_BLUE, fg=(255, 255, 255), centered=True, underline=False)
    _spacer_docx(doc, 5)

    meta_tbl = doc.add_table(rows=4, cols=3)
    meta_tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
    _clear_table_borders(meta_tbl)
    _set_table_fixed_width(meta_tbl, [36.0, 4.0, 130.0])
    for idx, (k, v) in enumerate(
        [
            (t["proposal_no"], project.proposal_no),
            (t["client"], project.client_name),
            (t["attn"], project.attn_name),
            (t["date"], project.project_date),
        ]
    ):
        row = meta_tbl.rows[idx]
        for ci, txt in enumerate((k, ":", str(v or ""))):
            cell = row.cells[ci]
            _set_cell_margins(cell, top=25, bottom=25, left=0, right=40)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(_clean_text(txt))
            r.font.name = "Cambria"
            r.font.size = Pt(10.5)

    _spacer_docx(doc, 6)

    q_widths = [10.0, 82.0, 28.0, 10.0, 12.0, 28.0]
    q_rows = _quotation_rows(project, summary, lang)
    qt = doc.add_table(rows=1 + len(q_rows) + 3, cols=6)
    qt.alignment = WD_TABLE_ALIGNMENT.LEFT
    _set_table_fixed_width(qt, q_widths)

    for ci, htxt in enumerate((t["col_no"], t["col_desc"], t["col_price"], t["col_qty"], t["col_unit"], t["col_total"])):
        c = qt.rows[0].cells[ci]
        _set_cell_bg(c, _BLUE_HDR)
        _set_cell_borders(c, color="FFFFFF", sz="6")
        _set_cell_margins(c, top=50, bottom=50, left=70, right=70)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 3, 4) else (WD_ALIGN_PARAGRAPH.RIGHT if ci in (2, 5) else WD_ALIGN_PARAGRAPH.LEFT)
        r = p.add_run(htxt)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for idx_r, (no_s, desc_s, pr_s, qty_s, un_s, tot_s, is_bold, is_red) in enumerate(q_rows, 1):
        bg = _BLUE_LIGHT if idx_r % 2 == 1 else _BLUE_PALE
        for ci, val in enumerate((no_s, desc_s, pr_s, qty_s, un_s, tot_s)):
            c = qt.rows[idx_r].cells[ci]
            _set_cell_bg(c, bg)
            _set_cell_borders(c, color="FFFFFF", sz="6")
            _set_cell_margins(c, top=45, bottom=45, left=70, right=70)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 3, 4) else (WD_ALIGN_PARAGRAPH.RIGHT if ci in (2, 5) else WD_ALIGN_PARAGRAPH.LEFT)
            lines = _clean_text(val).split("\n")
            r = p.add_run(lines[0])
            for extra in lines[1:]:
                r.add_break()
                r.add_text(extra)
            r.font.name = "Calibri"
            r.font.size = Pt(8.5)
            if is_bold:
                r.bold = True
            if is_red:
                r.bold = True
                r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)

    foot_rows = [
        (t["total"], _fmt_rp(summary["subtotal_excl_ppn"])),
        (t["vat"], _fmt_rp(summary["ppn_11_amount"]) if project.include_ppn else t["excluded"]),
        (t["grand_total"], _fmt_rp(summary["grand_total_incl_ppn"])),
    ]
    for f_off, (lbl, val) in enumerate(foot_rows):
        rr = qt.rows[1 + len(q_rows) + f_off]
        for ci in range(6):
            _set_cell_bg(rr.cells[ci], _BLUE_LIGHT)
            _set_cell_borders(rr.cells[ci], color="FFFFFF", sz="6")
            _set_cell_margins(rr.cells[ci], top=45, bottom=45, left=70, right=70)
        rr.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rl = rr.cells[1].paragraphs[0].add_run(lbl)
        rl.bold = True
        rl.font.name = "Calibri"
        rl.font.size = Pt(9)
        rr.cells[5].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rv = rr.cells[5].paragraphs[0].add_run(val)
        rv.bold = True
        rv.font.name = "Calibri"
        rv.font.size = Pt(9)

    _spacer_docx(doc, 4)

    nt = doc.add_table(rows=1, cols=1)
    nt.alignment = WD_TABLE_ALIGNMENT.LEFT
    _set_table_fixed_width(nt, [CONTENT_W_MM])
    nc = nt.rows[0].cells[0]
    _set_cell_bg(nc, _BLUE)
    _set_cell_borders(nc, color="FFFFFF", sz="6")
    _set_cell_margins(nc, top=80, bottom=80, left=110, right=110)
    pn_h = nc.paragraphs[0]
    pn_h.paragraph_format.space_after = Pt(3)
    rn_h = pn_h.add_run(t["note"])
    rn_h.bold = True
    rn_h.font.name = "Cambria"
    rn_h.font.size = Pt(9.5)
    rn_h.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for note_ln in _quotation_notes(project, summary, lang):
        pn = nc.add_paragraph()
        pn.paragraph_format.left_indent = Mm(4.0)
        pn.paragraph_format.first_line_indent = Mm(-4.0)
        pn.paragraph_format.space_after = Pt(1)
        rn = pn.add_run(f"• {note_ln}")
        rn.font.name = "Cambria"
        rn.font.size = Pt(8.5)
        rn.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    _spacer_docx(doc, 4)
    _add_signature_docx(doc, project, lang)


def _boq_rows(project: Project, summary: dict[str, Any]) -> list[dict[str, Any]]:
    """BoQ lines from the real BoM, grouped by CATEGORY_BLOCKS and priced exactly like calculator.py."""
    include_dist = bool((project.field_notes_json or {}).get("include_distribution_system", False))
    m_mat = float(project.markup_material) if project.markup_material is not None else 1.8
    m_lab = float(project.markup_labor) if project.markup_labor is not None else 2.0
    sdd = (project.pricing_mode or "TIWA_ACTUAL") == "SDD_STANDARD"

    active = [
        i
        for i in (project.bom_items or [])
        if i.is_active and not (i.section_type == "DISTRIBUTION" and not include_dist)
    ]
    by_cat: dict[str, list[ProjectBomItem]] = {}
    for it in active:
        by_cat.setdefault(it.category_code, []).append(it)

    rows: list[dict[str, Any]] = []
    for cat in sorted(CATEGORY_BLOCKS, key=lambda c: c["order"]):
        items = by_cat.get(cat["code"]) or []
        if not items:
            continue
        items.sort(key=lambda x: (x.sort_order or 0, x.id or 0))
        rows.append({"kind": "cat", "label": cat["name"]})
        for it in items:
            line_total = compute_line_total(it)
            factor = (m_lab if sdd else 1.0) if is_any_labor_item(it) else m_mat
            rows.append(
                {
                    "kind": "item",
                    "item": it,
                    "qty": float(it.qty or 0),
                    "unit": it.unit or "",
                    "raw": line_total * factor,
                }
            )

    item_rows = [r for r in rows if r["kind"] == "item"]
    for r in item_rows:
        r["sell"] = int(round(r["raw"]))
    target = int(round(float(summary.get("subtotal_excl_ppn") or 0.0)))
    residual = target - sum(r["sell"] for r in item_rows)
    if item_rows and residual:
        biggest = max(item_rows, key=lambda r: r["raw"])
        biggest["sell"] += residual
    return rows


def _boq_footer_rows(project: Project, summary: dict[str, Any], lang: str) -> list[tuple[str, str]]:
    t = _TEXTS[lang]
    footer = [
        (t["total_upper"], _fmt_num(summary["subtotal_excl_ppn"])),
        (t["vat"], _fmt_num(summary["ppn_11_amount"]) if project.include_ppn else t["excluded"]),
        (t["grand_total_upper"], _fmt_num(summary["grand_total_incl_ppn"])),
    ]
    return footer


def _rab_page_docx(doc, project: Project, summary: dict[str, Any], lang: str) -> None:
    t = _TEXTS[lang]
    sys_full = "SEA WATER REVERSE OSMOSIS" if project.system_type == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(2)
    r_title = p_title.add_run(f"{t['rab_title']} :")
    r_title.bold = True
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(13)
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(6)
    r_sub = p_sub.add_run(
        f"BIOWATER™ {project.capacity_m3_day:.0f} M3/{'HARI' if lang == 'id' else 'DAY'} "
        f"({project.raw_tds_ppm:.0f} PPM) — {sys_full}"
    )
    r_sub.italic = True
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(8.5)

    rows = _boq_rows(project, summary)
    footer = _boq_footer_rows(project, summary, lang)
    widths = [10.0, 101.0, 20.0, 10.0, 9.0, 20.0]
    rt = doc.add_table(rows=1 + len(rows) + len(footer), cols=6)
    rt.alignment = WD_TABLE_ALIGNMENT.LEFT
    _set_table_fixed_width(rt, widths)

    for ci, htxt in enumerate((t["col_no"], t["rab_col_desc"], t["rab_col_price"], t["col_qty"], t["col_unit"], t["rab_col_total"])):
        c = rt.rows[0].cells[ci]
        _set_cell_bg(c, _BLUE_DARK)
        _set_cell_borders(c, color="8EA9DB", sz="4")
        _set_cell_margins(c, top=40, bottom=40, left=55, right=55)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 3, 4) else (WD_ALIGN_PARAGRAPH.RIGHT if ci in (2, 5) else WD_ALIGN_PARAGRAPH.LEFT)
        r = p.add_run(htxt)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    item_no = 0
    r_idx = 1
    for row in rows:
        if row["kind"] == "cat":
            merged = _merge_row_cells(rt.rows[r_idx], 0, 5, CONTENT_W_MM)
            _set_cell_bg(merged, _BLUE_PALE)
            _set_cell_borders(merged, color="BFBFBF", sz="4")
            _set_cell_margins(merged, top=30, bottom=30, left=55, right=55)
            p = merged.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(_clean_text(row["label"]))
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(7.5)
        else:
            item_no += 1
            it: ProjectBomItem = row["item"]
            qty = row["qty"]
            sell = int(row["sell"])
            unit_price = int(round(sell / qty)) if qty > 0 else sell
            vals = (
                str(item_no),
                _clean_text(it.item_name),
                _fmt_num(unit_price),
                _fmt_qty(qty),
                str(row["unit"]),
                _fmt_num(sell),
            )
            for ci, val in enumerate(vals):
                c = rt.rows[r_idx].cells[ci]
                _set_cell_bg(c, "FFFFFF")
                _set_cell_borders(c, color="BFBFBF", sz="4")
                _set_cell_margins(c, top=22, bottom=22, left=55, right=55)
                p = c.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 3, 4) else (WD_ALIGN_PARAGRAPH.RIGHT if ci in (2, 5) else WD_ALIGN_PARAGRAPH.LEFT)
                r = p.add_run(val)
                r.font.name = "Calibri"
                r.font.size = Pt(7.5)
        r_idx += 1

    for lbl, val in footer:
        rr = rt.rows[r_idx]
        for ci in range(6):
            _set_cell_bg(rr.cells[ci], _BLUE_PALE)
            _set_cell_borders(rr.cells[ci], color="8EA9DB", sz="4")
            _set_cell_margins(rr.cells[ci], top=32, bottom=32, left=55, right=55)
        rr.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rl = rr.cells[1].paragraphs[0].add_run(lbl)
        rl.bold = True
        rl.font.name = "Calibri"
        rl.font.size = Pt(8)
        rr.cells[5].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rv = rr.cells[5].paragraphs[0].add_run(val)
        rv.bold = True
        rv.font.name = "Calibri"
        rv.font.size = Pt(8)
        r_idx += 1


def _pfd_features(project: Project, lang: str) -> list[str]:
    mods = project.active_modules_json or {}
    active = [i for i in (project.bom_items or []) if i.is_active]
    names = " ".join((i.item_name or "").lower() for i in active)
    cats = {i.category_code for i in active}
    features: list[str] = []

    def add(cond: bool, id_txt: str, en_txt: str) -> None:
        if cond:
            features.append(id_txt if lang == "id" else en_txt)

    add(
        "pressure switch" in names or "pressure gauge" in names or "15_INSTRUMENT_VALVE" in cats,
        "Pressure Switch & Pressure Gauge untuk proteksi dan monitoring tekanan sistem.",
        "Pressure switch & pressure gauges for system pressure protection and monitoring.",
    )
    add(
        "tds" in names,
        "In-line TDS Monitor untuk memantau kualitas air permeat secara real-time.",
        "In-line TDS monitor for real-time permeate water quality tracking.",
    )
    add(
        "flow meter" in names,
        "Flow Meter permeat & konsentrat untuk verifikasi kapasitas dan recovery desain.",
        "Permeate & concentrate flow meters to verify design capacity and recovery.",
    )
    add(
        "motorized" in names or "plc" in names or "panel" in names,
        "PLC Siemens LOGO! & VFD dengan Automatic Flushing dan proteksi fault.",
        "Siemens LOGO! PLC & VFD with automatic flushing and fault protection.",
    )
    add(
        bool(mods.get("antiscalant_dosing")),
        "Antiscalant Dosing untuk mencegah scaling membran RO.",
        "Antiscalant dosing to prevent RO membrane scaling.",
    )
    add(
        bool(mods.get("uv_sterilizer")),
        "UV Sterilizer untuk polisasi mikrobiologi produk air.",
        "UV sterilizer for product water microbiological polishing.",
    )
    add(
        bool(mods.get("ozone_generator")),
        "Ozone Generator untuk sanitasi produk air.",
        "Ozone generator for product water sanitation.",
    )
    add(
        "air release" in names,
        "Air Release / Vacuum Relief Valve untuk pelepasan udara dan proteksi vakum jalur pipa.",
        "Air release / vacuum relief valves for air venting and pipeline vacuum protection.",
    )
    add(
        bool((project.field_notes_json or {}).get("include_distribution_system")),
        "Sistem distribusi (Jockey Pump, UV & Chlorine Dosing) ke gedung klien.",
        "Distribution system (jockey pumps, UV & chlorine dosing) to the client building.",
    )
    if not features:
        features.append(_TEXTS[lang]["pfd_fallback"])
    return features


def _pfd_page_docx(doc, project: Project, pfd_png: Path | None, lang: str) -> None:
    t = _TEXTS[lang]
    _banner_docx(doc, "PROCESS FLOW DIAGRAM (PFD)", bg=_AMBER, centered=True, underline=True)
    _spacer_docx(doc, 5)
    for txt in (t["pfd_intro1"], t["pfd_intro2"]):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(6)
        p.add_run(txt).font.size = Pt(9.5)

    if pfd_png and Path(pfd_png).exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_after = Pt(3)
        _add_picture_docx(p_img, Path(pfd_png), width_mm=CONTENT_W_MM)
        p_cap = doc.add_paragraph(t["pfd_caption"])
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(8)
        p_cap.runs[0].italic = True
        p_cap.runs[0].font.size = Pt(8.5)

    p_fh = doc.add_paragraph()
    p_fh.paragraph_format.space_after = Pt(4)
    r_fh = p_fh.add_run(t["pfd_features_title"])
    r_fh.bold = True
    r_fh.font.size = Pt(9.5)
    for idx, feat in enumerate(_pfd_features(project, lang), 1):
        pf = doc.add_paragraph()
        pf.paragraph_format.left_indent = Mm(7.0)
        pf.paragraph_format.first_line_indent = Mm(-5.0)
        pf.paragraph_format.space_after = Pt(2)
        pf.add_run(f"{idx}.\t{feat}").font.size = Pt(9.5)


def _wave_placeholder(lang: str) -> str:
    return _TEXTS[lang]["wave_placeholder"]


def _fmt_or_placeholder(value: Any, lang: str) -> str:
    if value is None or value == "":
        return _wave_placeholder(lang)
    return _fmt_any(value)


def _design_basis_tables(project: Project, summary: dict[str, Any], lang: str) -> list[tuple[str, list[tuple[str, str, str, bool]]]]:
    """(caption, rows) built only from real project/lab/WAVE values, placeholders otherwise."""
    t = _TEXTS[lang]
    proj = project.projection_params_json or {}
    lab = project.lab_params_json or {}

    op_hours = resolve_operating_hours(proj, project.field_notes_json)
    feed_flow = proj.get("feed_flow_m3h")
    feed_flow_txt = (
        _fmt_any(feed_flow)
        if feed_flow not in (None, "")
        else f"{resolve_fallback_feed_flow(project.capacity_m3_day, proj, project.field_notes_json):.2f} (nominal)"
    )
    product_flow = proj.get("product_flow_m3h")
    product_flow_txt = (
        _fmt_any(product_flow)
        if product_flow not in (None, "")
        else f"{project.capacity_m3_day / op_hours:.2f} (nominal)"
    )

    raw_rows: list[tuple[str, str, str, bool]] = [
        (t["feed_flow"], "m3/jam", feed_flow_txt, False),
        ("Raw Water TDS", "mg/L", f"< {project.raw_tds_ppm:.0f}", False),
    ]
    for key, label, unit in (
        ("turbidity_ntu", t["turbidity"], "NTU"),
        ("ph", t["ph"], "-"),
        ("temperature_c", t["temperature"], "°C"),
    ):
        if lab.get(key) is not None and lab.get(key) != "":
            spec = next((s for s in _LAB_PARAM_SPECS if s["key"] == key), None)
            raw_rows.append((label, unit, _fmt_any(lab[key]), bool(spec and _lab_is_high(spec, lab[key]))))

    concentrate_txt = _wave_placeholder(lang)
    try:
        if feed_flow not in (None, "") and product_flow not in (None, ""):
            concentrate_txt = _fmt_any(float(feed_flow) - float(product_flow))
    except (TypeError, ValueError):
        concentrate_txt = _wave_placeholder(lang)

    product_rows: list[tuple[str, str, str, bool]] = [
        (t["quantity"], "Set", "1", False),
        (t["capacity"], "m3/hari" if lang == "id" else "m3/day", f"{project.capacity_m3_day:.0f}", False),
        (t["product_flow"], "m3/jam", product_flow_txt, False),
        (t["concentrate_flow"], "m3/jam", concentrate_txt, False),
        (t["recovery"], "%", _fmt_or_placeholder(proj.get("recovery_pct"), lang), False),
        (t["permeate_tds"], "mg/L", _fmt_or_placeholder(proj.get("permeate_tds_ppm"), lang), False),
        ("LSI", "-", _fmt_or_placeholder(proj.get("lsi"), lang), False),
        ("SDSI", "-", _fmt_or_placeholder(proj.get("sdsi"), lang), False),
        (t["specific_energy"], "kWh/m3", _fmt_or_placeholder(proj.get("specific_energy_kwh_m3"), lang), False),
        (t["target_quality"], "-", t["target_quality_value"], False),
    ]
    return [(t["raw_caption"], raw_rows), (t["product_caption"], product_rows)]


def _add_design_table_docx(doc, caption: str, rows_data: list[tuple[str, str, str, bool]]) -> None:
    pt = doc.add_paragraph()
    pt.paragraph_format.space_before = Pt(4)
    pt.paragraph_format.space_after = Pt(2)
    pt.add_run(caption).bold = True
    t = doc.add_table(rows=1 + len(rows_data), cols=3)
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.style = "Table Grid"
    _set_table_fixed_width(t, [56.0, 22.0, 92.0])
    for ci, htxt in enumerate(("Parameter", "Unit", "Value")):
        c = t.rows[0].cells[ci]
        _set_cell_bg(c, _AMBER)
        _set_cell_margins(c, top=30, bottom=30, left=70, right=70)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci > 0 else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(htxt)
        r.bold = True
        r.font.size = Pt(9)
    for ri, (pn, un, vn, is_red) in enumerate(rows_data, 1):
        for ci, txt in enumerate((pn, un, vn)):
            c = t.rows[ri].cells[ci]
            _set_cell_margins(c, top=25, bottom=25, left=70, right=70)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci > 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(_clean_text(txt))
            r.font.size = Pt(8.5)
            if is_red and ci == 2:
                r.bold = True
                r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)


def _add_lab_images_docx(doc, lab: dict[str, Any]) -> None:
    for img in _lab_image_paths(lab):
        ready = _embed_ready_image(img)
        if ready is None:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        _add_picture_docx(p, ready, width_mm=160)


def _add_lhu_tables_docx(doc, reports: list[dict[str, Any]], lang: str) -> None:
    t = _TEXTS[lang]
    widths = [8.0, 48.0, 20.0, 21.0, 23.0, 50.0]
    headers = (t["col_no"], t["lab_param"], t["lab_result"], t["lab_unit"], t["lab_reference"], t["lab_method"])
    for rep in reports:
        pt_t = doc.add_paragraph()
        pt_t.paragraph_format.space_before = Pt(4)
        pt_t.paragraph_format.space_after = Pt(2)
        rt_h = pt_t.add_run(_clean_text(rep["title"]) + "\n")
        rt_h.bold = True
        rt_h.font.name = "Calibri"
        rt_h.font.size = Pt(8.5)
        rt_h.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        if rep["meta"]:
            rt_m = pt_t.add_run(_clean_text(rep["meta"]))
            rt_m.italic = True
            rt_m.font.name = "Calibri"
            rt_m.font.size = Pt(7.5)

        lt = doc.add_table(rows=1 + len(rep["rows"]), cols=6)
        lt.alignment = WD_TABLE_ALIGNMENT.LEFT
        lt.style = "Table Grid"
        _set_table_fixed_width(lt, widths)
        for ci, htxt in enumerate(headers):
            c = lt.rows[0].cells[ci]
            _set_cell_bg(c, _BLUE_DARK)
            _set_cell_margins(c, top=25, bottom=25, left=45, right=45)
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 2, 3, 4) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(htxt)
            r.bold = True
            r.font.name = "Calibri"
            r.font.size = Pt(7.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, (no_s, param_s, res_s, unit_s, bm_s, meth_s, is_high) in enumerate(rep["rows"], 1):
            bg = "FEF2F2" if is_high else ("F8FAFC" if ri % 2 == 0 else "FFFFFF")
            for ci, txt in enumerate((no_s, param_s, res_s, unit_s, bm_s, meth_s)):
                c = lt.rows[ri].cells[ci]
                _set_cell_bg(c, bg)
                _set_cell_margins(c, top=20, bottom=20, left=45, right=45)
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 2, 3, 4) else WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(_clean_text(txt))
                r.font.name = "Calibri"
                r.font.size = Pt(7.5)
                if is_high and ci == 2:
                    r.bold = True
                    r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)


def _add_lab_analysis_table_docx(doc, lab: dict[str, Any], lang: str) -> None:
    t = _TEXTS[lang]
    rows = _lab_rows(lab, lang)
    widths = [52.0, 28.0, 18.0, 72.0]
    lt = doc.add_table(rows=1 + len(rows), cols=4)
    lt.alignment = WD_TABLE_ALIGNMENT.LEFT
    lt.style = "Table Grid"
    _set_table_fixed_width(lt, widths)
    for ci, htxt in enumerate((t["lab_param"], t["lab_result"], t["lab_unit"], t["lab_reference"])):
        c = lt.rows[0].cells[ci]
        _set_cell_bg(c, _AMBER)
        _set_cell_margins(c, top=30, bottom=30, left=60, right=60)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(htxt)
        r.bold = True
        r.font.size = Pt(8.5)
    for ri, (label, value, unit, reference, is_high) in enumerate(rows, 1):
        for ci, txt in enumerate((label, value, unit, reference)):
            c = lt.rows[ri].cells[ci]
            _set_cell_margins(c, top=22, bottom=22, left=60, right=60)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (1, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(_clean_text(txt))
            r.font.size = Pt(8.5)
            if is_high and ci == 1:
                r.bold = True
                r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)


def _add_placeholder_box_docx(doc, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(16)
    _set_paragraph_box(p)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(10)
    r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)


def _lab_section_docx(doc, project: Project, lang: str) -> None:
    t = _TEXTS[lang]
    lab = project.lab_params_json or {}
    _heading_docx(doc, t["lab_heading"], size=11, space_before=10, space_after=4)

    reports = _normalize_lhu_reports(lab)
    if reports:
        _add_lhu_tables_docx(doc, reports, lang)
        _add_lab_images_docx(doc, lab)
    elif _has_numeric_lab_data(lab):
        _add_lab_analysis_table_docx(doc, lab, lang)
        _add_lab_images_docx(doc, lab)
    else:
        images = _lab_image_paths(lab)
        if images:
            _add_lab_images_docx(doc, lab)
        else:
            _add_placeholder_box_docx(doc, t["lab_placeholder"])
        return
    p_cap = doc.add_paragraph(t["lab_footnote"])
    p_cap.paragraph_format.space_before = Pt(4)
    p_cap.runs[0].italic = True
    p_cap.runs[0].font.size = Pt(8)


def _spec_cards_docx(doc, cards: list[dict[str, Any]], lang: str) -> None:
    group_added = False
    for card in cards:
        if card["num"].count(".") >= 2 and not group_added:
            pg = doc.add_paragraph()
            pg.paragraph_format.space_before = Pt(8)
            pg.paragraph_format.space_after = Pt(4)
            rg = pg.add_run(_TEXTS[lang]["group_ro_module"])
            rg.bold = True
            rg.underline = True
            rg.font.size = Pt(11)
            group_added = True

        img_p = _resolve_media(card.get("image"))
        tbl = doc.add_table(rows=1, cols=2 if img_p else 1)
        tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
        _clear_table_borders(tbl)
        _set_table_fixed_width(tbl, [120.0, 50.0] if img_p else [CONTENT_W_MM])
        c_left = tbl.rows[0].cells[0]
        _set_cell_margins(c_left, top=0, bottom=0, left=0, right=40 if img_p else 0)
        c_left.vertical_alignment = WD_ALIGN_VERTICAL.TOP

        pl = c_left.paragraphs[0]
        pl.paragraph_format.space_before = Pt(0)
        pl.paragraph_format.space_after = Pt(3)
        rh = pl.add_run(f"{card['num']}    {card['title']}")
        rh.bold = True
        rh.underline = True
        rh.font.size = Pt(10.5)

        if card.get("desc"):
            pi = c_left.add_paragraph(_clean_text(card["desc"]))
            pi.paragraph_format.space_after = Pt(4)
            pi.runs[0].font.size = Pt(9.5)

        specs = card.get("specs") or []
        if specs:
            spec_widths = [38.0, 4.0, 76.0] if img_p else [42.0, 4.0, 124.0]
            stbl = c_left.add_table(rows=len(specs), cols=3)
            stbl.alignment = WD_TABLE_ALIGNMENT.LEFT
            _clear_table_borders(stbl)
            _set_table_fixed_width(stbl, spec_widths)
            for s_i, (lbl, val) in enumerate(specs):
                for sc_i, s_txt in enumerate((str(lbl), ":", str(val))):
                    sc = stbl.rows[s_i].cells[sc_i]
                    _set_cell_margins(sc, top=15, bottom=15, left=0, right=20)
                    sc.vertical_alignment = WD_ALIGN_VERTICAL.TOP
                    sp_p = sc.paragraphs[0]
                    sp_p.paragraph_format.space_before = Pt(0)
                    sp_p.paragraph_format.space_after = Pt(0)
                    sr = sp_p.add_run(_clean_text(s_txt).replace("\n", " "))
                    sr.font.size = Pt(9.5)

        if img_p:
            c_right = tbl.rows[0].cells[1]
            _set_cell_margins(c_right, top=0, bottom=0, left=40, right=0)
            c_right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            pr = c_right.paragraphs[0]
            pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _add_picture_docx(pr, img_p, width_mm=42)

        sp = doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(4)


def _specs_pages_docx(doc, project: Project, summary: dict[str, Any], cards: list[dict[str, Any]], lang: str) -> None:
    t = _TEXTS[lang]
    _banner_docx(doc, t["specs_banner"], bg=_AMBER, centered=True, underline=True)
    _spacer_docx(doc, 5)

    _heading_docx(doc, t["overview_title"], size=11.5, space_before=2)
    _body_docx(doc, t["overview_text"], size=9.5, justify=True)

    _heading_docx(doc, t["design_basis_title"], size=11, space_before=10)
    p_bds = doc.add_paragraph()
    r_bds = p_bds.add_run(t["design_basis_label"])
    r_bds.bold = True
    p_bds.add_run(" — " + t["design_basis_suffix"])
    for run in p_bds.runs:
        run.font.size = Pt(9.5)

    for caption, rows_data in _design_basis_tables(project, summary, lang):
        _add_design_table_docx(doc, caption, rows_data)

    _lab_section_docx(doc, project, lang)

    _banner_docx(doc, t["ro_system_banner"], bg=_AMBER_LIGHT, centered=False)
    p_sub = doc.add_paragraph(t["ro_system_sub"])
    p_sub.paragraph_format.space_before = Pt(6)
    p_sub.paragraph_format.space_after = Pt(8)
    p_sub.runs[0].font.size = Pt(9.5)

    _spec_cards_docx(doc, cards, lang)


def _warranty_page_a_docx(doc, lang: str) -> None:
    t = _TEXTS[lang]
    _banner_docx(doc, t["warranty_banner"], bg=_AMBER_LIGHT, centered=False)
    _spacer_docx(doc, 4)
    _heading_docx(doc, t["w21_title"], size=11, space_before=2)

    def _w_head(title: str) -> None:
        pw = doc.add_paragraph()
        pw.paragraph_format.left_indent = Mm(6.0)
        pw.paragraph_format.first_line_indent = Mm(-4.0)
        pw.paragraph_format.space_before = Pt(4)
        pw.paragraph_format.space_after = Pt(1)
        rw = pw.add_run(f"- {title}")
        rw.bold = True
        rw.font.size = Pt(10)

    def _w_body(text: str, indent: float = 6.0) -> None:
        pwb = doc.add_paragraph(text)
        pwb.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pwb.paragraph_format.left_indent = Mm(indent)
        pwb.paragraph_format.space_after = Pt(4)
        pwb.runs[0].font.size = Pt(9.5)

    _w_head(t["w_parts_head"])
    _w_body(t["w_parts_body"])
    _w_head(t["w_system_head"])
    _w_body(t["w_system_body1"])
    _w_body(t["w_system_body2"])
    _w_head(t["w_membrane_head"])
    _w_body(t["w_membrane_body"])
    _w_body("- " + t["w_membrane_sub1"], indent=10.0)
    _w_body("- " + t["w_membrane_sub2"], indent=10.0)
    _w_body(t["w_log_body"])
    _w_body(t["w_shutdown_body"])

    _heading_docx(doc, t["w22_title"], size=11, space_before=8)
    _body_docx(doc, t["w22_body"], justify=True)


def _warranty_page_b_docx(doc, project: Project, lang: str) -> None:
    t = _TEXTS[lang]
    _heading_docx(doc, t["w23_title"], size=11, space_before=2)
    _body_docx(doc, t["w23_body"], justify=True)
    _heading_docx(doc, t["w24_title"], size=11, space_before=8)
    for idx, cr in enumerate(_client_responsibilities(lang), 1):
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pc.paragraph_format.left_indent = Mm(7.0)
        pc.paragraph_format.first_line_indent = Mm(-7.0)
        pc.paragraph_format.space_after = Pt(2)
        rc = pc.add_run(f"{idx}.\t{_clean_text(cr)}")
        rc.font.size = Pt(9.5)
    _add_signature_docx(doc, project, lang)


# ---------------------------------------------------------------------------
# Public DOCX entry point
# ---------------------------------------------------------------------------
def generate_proposal_docx(
    project: Project,
    out_path: Path | None = None,
    lang: str | None = None,
    include_rab: bool | None = None,
) -> Path:
    """Generate official TiWA BIOWATER™ client proposal (.docx) in Indonesian or English."""
    lang = _resolve_language(project, lang)
    show_rab = bool((project.field_notes_json or {}).get("include_rab", False)) if include_rab is None else bool(include_rab)
    summary = calculate_project_summary(project)
    pfd_png = _render_pfd(project, lang)
    cards = _extract_spec_cards(project, summary)

    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Cambria"
    normal_style.font.size = Pt(10)

    sec = doc.sections[0]
    sec.page_width = Mm(PAGE_W_MM)
    sec.page_height = Mm(PAGE_H_MM)
    sec.top_margin = Mm(MARGIN_T_MM)
    sec.bottom_margin = Mm(MARGIN_B_MM)
    sec.left_margin = Mm(MARGIN_L_MM)
    sec.right_margin = Mm(MARGIN_R_MM)
    sec.different_first_page_header_footer = True

    _add_letterhead_docx(sec.first_page_header)
    _add_footer_docx(sec.footer, lang)
    _add_footer_docx(sec.first_page_footer, lang)

    # Page 1: QUOTATION + metadata + client + table + note box + signature
    _quotation_page_docx(doc, project, summary, lang)
    doc.add_page_break()

    if show_rab:
        # Page 2: RAB DETAIL SPESIFIKASI / DETAILED SPECIFICATION BoQ
        _rab_page_docx(doc, project, summary, lang)
        doc.add_page_break()

    # Page 3: PROCESS FLOW DIAGRAM (PFD)
    _pfd_page_docx(doc, project, pfd_png, lang)
    doc.add_page_break()

    # Pages 4+: SPECIFICATIONS
    _specs_pages_docx(doc, project, summary, cards, lang)
    doc.add_page_break()

    # Final 2 pages: WARRANTY & CLIENT RESPONSIBILITY
    _warranty_page_a_docx(doc, lang)
    doc.add_page_break()
    _warranty_page_b_docx(doc, project, lang)

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"Proposal_BIOWATER_{safe_no}_{lang.upper()}.docx"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


# ---------------------------------------------------------------------------
# PDF helpers (ReportLab, zero-padding Frames, letterhead only on Cover)
# ---------------------------------------------------------------------------
def _draw_letterhead_pdf(canvas, doc, lang: str) -> None:
    canvas.saveState()
    w, h = A4
    logo_path = _resolve_media("tiwa_logo.jpeg")
    if logo_path:
        try:
            canvas.drawImage(str(logo_path), 20 * mm, h - 27 * mm, width=56 * mm, height=17 * mm, preserveAspectRatio=True, mask="auto")
        except Exception:
            pass
    canvas.setFillColor(colors.HexColor("#1e3a8a"))
    canvas.setFont("Times-Bold", 14)
    canvas.drawString(80 * mm, h - 13 * mm, COMPANY_INFO["name"])
    canvas.setFont("Times-Roman", 8.5)
    canvas.drawString(80 * mm, h - 17.5 * mm, COMPANY_INFO["address"])
    for y, left_lbl, left_val, right_lbl, right_val in (
        (h - 21.5 * mm, "Telp", COMPANY_INFO["phone"], "Mobile", COMPANY_INFO["mobile"]),
        (h - 25.5 * mm, "Email", COMPANY_INFO["email"], "Website", COMPANY_INFO["website"]),
    ):
        canvas.drawString(80 * mm, y, left_lbl)
        canvas.drawString(91 * mm, y, ":")
        canvas.drawString(93.5 * mm, y, left_val)
        canvas.drawString(136 * mm, y, right_lbl)
        canvas.drawString(149.5 * mm, y, ":")
        canvas.drawString(152 * mm, y, right_val)
    canvas.setStrokeColor(colors.HexColor("#1e3a8a"))
    canvas.setLineWidth(1.5)
    canvas.line(20 * mm, h - 29 * mm, 190 * mm, h - 29 * mm)
    canvas.restoreState()


def _draw_footer_pdf(canvas, doc, lang: str) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#94a3b8"))
    canvas.setLineWidth(0.6)
    canvas.line(20 * mm, 12.5 * mm, 190 * mm, 12.5 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#475569"))
    label = "Halaman" if lang == "id" else "Page"
    canvas.drawCentredString(A4[0] / 2.0, 8.2 * mm, f"{label} {doc.page}")
    canvas.restoreState()


def _banner_pdf(title: str, style: ParagraphStyle, bg_hex: str = "#ffc000", width_cm: float = 17.0) -> Table:
    tbl = Table([[Paragraph(title, style)]], colWidths=[width_cm * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg_hex)),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tbl


def _pdf_image(path: Path | str, max_w: float, max_h: float) -> RLImage | None:
    """Scale an image to fit a box, preserving aspect ratio."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            w, h = im.size
        ratio = min(max_w / float(w), max_h / float(h))
        return RLImage(str(path), width=w * ratio, height=h * ratio)
    except Exception:
        try:
            return RLImage(str(path), width=max_w, height=max_h, kind="proportional")
        except Exception:
            return None


def _pdf_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "cover": ParagraphStyle("Cover", parent=base["Normal"], fontName="Times-Bold", fontSize=18, leading=25, alignment=1, textColor=colors.black),
        "banner_c": ParagraphStyle("BanC", parent=base["Normal"], fontName="Times-Bold", fontSize=13, leading=16, alignment=1, textColor=colors.black),
        "banner_l": ParagraphStyle("BanL", parent=base["Normal"], fontName="Times-Bold", fontSize=13, leading=16, alignment=0, textColor=colors.black),
        "body": ParagraphStyle("Body", parent=base["Normal"], fontName="Times-Roman", fontSize=10, leading=14, textColor=colors.black),
        "body_j": ParagraphStyle("BodyJ", parent=base["Normal"], fontName="Times-Roman", fontSize=10, leading=14, alignment=4, textColor=colors.black),
        "small": ParagraphStyle("Small", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, textColor=colors.black),
        "small_j": ParagraphStyle("SmallJ", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, alignment=4, textColor=colors.black),
        "h": ParagraphStyle("H", parent=base["Normal"], fontName="Times-Bold", fontSize=11.5, leading=15, textColor=colors.black),
        "h_sm": ParagraphStyle("HSm", parent=base["Normal"], fontName="Times-Bold", fontSize=11, leading=14, textColor=colors.black),
        "cap": ParagraphStyle("Cap", parent=base["Normal"], fontName="Times-Italic", fontSize=8.5, leading=11, alignment=1, textColor=colors.HexColor("#475569")),
        "q_hdr": ParagraphStyle("QHdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1, textColor=colors.white),
        "q_col_c": ParagraphStyle("QColC", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, alignment=1, textColor=colors.white),
        "q_col_l": ParagraphStyle("QColL", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, alignment=0, textColor=colors.white),
        "q_col_r": ParagraphStyle("QColR", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, alignment=2, textColor=colors.white),
        "q_cell": ParagraphStyle("QCell", parent=base["Normal"], fontName="Helvetica", fontSize=8.3, leading=10.8, textColor=colors.black),
        "q_cell_r": ParagraphStyle("QCellR", parent=base["Normal"], fontName="Helvetica", fontSize=8.3, leading=10.8, alignment=2, textColor=colors.black),
        "q_cell_c": ParagraphStyle("QCellC", parent=base["Normal"], fontName="Helvetica", fontSize=8.3, leading=10.8, alignment=1, textColor=colors.black),
        "q_note_h": ParagraphStyle("QNoteH", parent=base["Normal"], fontName="Times-Bold", fontSize=9.2, leading=12.5, textColor=colors.white),
        "q_note_i": ParagraphStyle("QNoteI", parent=base["Normal"], fontName="Times-Roman", fontSize=8.6, leading=11.8, leftIndent=4 * mm, firstLineIndent=-4 * mm, textColor=colors.white),
        "rab_title": ParagraphStyle("RabTitle", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.black),
        "rab_hdr_c": ParagraphStyle("RabHdrC", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, alignment=1, textColor=colors.white),
        "rab_hdr_l": ParagraphStyle("RabHdrL", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, alignment=0, textColor=colors.white),
        "rab_hdr_r": ParagraphStyle("RabHdrR", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, alignment=2, textColor=colors.white),
        "rab_cell": ParagraphStyle("RabCell", parent=base["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.8, textColor=colors.black),
        "rab_cat": ParagraphStyle("RabCat", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.0, leading=8.8, textColor=colors.black),
        "rab_cell_c": ParagraphStyle("RabCellC", parent=base["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.8, alignment=1, textColor=colors.black),
        "rab_cell_r": ParagraphStyle("RabCellR", parent=base["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.8, alignment=2, textColor=colors.black),
        "rab_cat_r": ParagraphStyle("RabCatR", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.0, leading=8.8, alignment=2, textColor=colors.black),
        "pfd_feat": ParagraphStyle("PfdF", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, leftIndent=7 * mm, firstLineIndent=-5 * mm, textColor=colors.black),
        "w_head": ParagraphStyle("WHead", parent=base["Normal"], fontName="Times-Bold", fontSize=9.8, leading=13, leftIndent=6 * mm, firstLineIndent=-4 * mm, textColor=colors.black),
        "w_body": ParagraphStyle("WBody", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, leftIndent=6 * mm, alignment=4, textColor=colors.black),
        "w_sub": ParagraphStyle("WSub", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, leftIndent=11 * mm, firstLineIndent=-4 * mm, alignment=4, textColor=colors.black),
        "cr_item": ParagraphStyle("CrItem", parent=base["Normal"], fontName="Times-Roman", fontSize=9.5, leading=13, leftIndent=7 * mm, firstLineIndent=-7 * mm, alignment=4, textColor=colors.black),
        "lab_title": ParagraphStyle("LabT", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.8, leading=9.5, textColor=colors.HexColor("#1e3a8a")),
        "lab_meta": ParagraphStyle("LabM", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=7.0, leading=8.5, textColor=colors.HexColor("#334155")),
        "lab_hdr": ParagraphStyle("LabH", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.0, leading=8.5, textColor=colors.white),
        "lab_hdr_c": ParagraphStyle("LabHC", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=7.0, leading=8.5, alignment=1, textColor=colors.white),
        "lab_cell": ParagraphStyle("LabC", parent=base["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.5, textColor=colors.black),
        "lab_cell_c": ParagraphStyle("LabCC", parent=base["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.5, alignment=1, textColor=colors.black),
        "db_cell": ParagraphStyle("DbC", parent=base["Normal"], fontName="Times-Roman", fontSize=8.3, leading=10.2, textColor=colors.black),
        "db_val": ParagraphStyle("DbV", parent=base["Normal"], fontName="Times-Roman", fontSize=8.3, leading=10.2, alignment=1, textColor=colors.black),
        "ph": ParagraphStyle("Ph", parent=base["Normal"], fontName="Times-Bold", fontSize=10, leading=14, alignment=1, textColor=colors.HexColor("#1e3a8a")),
    }


def _quotation_table_pdf(project: Project, summary: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> Table:
    t = _TEXTS[lang]
    q_rows = _quotation_rows(project, summary, lang)
    data: list[list[Any]] = [
        [Paragraph(t["quotation"], st["q_hdr"]), "", "", "", "", ""],
        [
            Paragraph(t["col_no"], st["q_col_c"]),
            Paragraph(t["col_desc"], st["q_col_l"]),
            Paragraph(t["col_price"], st["q_col_r"]),
            Paragraph(t["col_qty"], st["q_col_c"]),
            Paragraph(t["col_unit"], st["q_col_c"]),
            Paragraph(t["col_total"], st["q_col_r"]),
        ],
    ]
    cmds: list[Any] = [
        ("SPAN", (0, 0), (5, 0)),
        ("BACKGROUND", (0, 0), (5, 0), colors.HexColor("#4f81bd")),
        ("BACKGROUND", (0, 1), (5, 1), colors.HexColor("#6b93c5")),
        ("GRID", (0, 0), (-1, -1), 0.7, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ("ALIGN", (3, 1), (4, -1), "CENTER"),
        ("ALIGN", (5, 1), (5, -1), "RIGHT"),
        ("FONTSIZE", (0, 2), (5, -1), 8.3),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for idx, (no_s, desc_s, pr_s, qty_s, un_s, tot_s, is_bold, is_red) in enumerate(q_rows, 2):
        bg = colors.HexColor("#b4c6e7") if idx % 2 == 0 else colors.HexColor("#d9e1f2")
        cmds.append(("BACKGROUND", (0, idx), (5, idx), bg))
        desc_style = ParagraphStyle(f"QD{idx}", parent=st["q_cell"])
        if is_bold:
            desc_style = ParagraphStyle(f"QDB{idx}", parent=desc_style, fontName="Helvetica-Bold")
        if is_red:
            desc_style = ParagraphStyle(f"QDR{idx}", parent=desc_style, fontName="Helvetica-Bold", textColor=colors.HexColor("#dc2626"))
        data.append(
            [
                Paragraph(_esc(no_s), st["q_cell_c"]),
                Paragraph(_esc(desc_s).replace("\n", "<br/>"), desc_style),
                Paragraph(_esc(pr_s), st["q_cell_r"]),
                Paragraph(_esc(qty_s), st["q_cell_c"]),
                Paragraph(_esc(un_s), st["q_cell_c"]),
                Paragraph(_esc(tot_s), st["q_cell_r"]),
            ]
        )

    foot = [
        (t["total"], _fmt_rp(summary["subtotal_excl_ppn"])),
        (t["vat"], _fmt_rp(summary["ppn_11_amount"]) if project.include_ppn else t["excluded"]),
        (t["grand_total"], _fmt_rp(summary["grand_total_incl_ppn"])),
    ]
    for f_off, (lbl, val) in enumerate(foot):
        idx = 2 + len(q_rows) + f_off
        cmds.append(("BACKGROUND", (0, idx), (5, idx), colors.HexColor("#b4c6e7")))
        data.append(
            [
                "",
                Paragraph(f"<b>{_esc(lbl)}</b>", st["q_cell_r"]),
                "",
                "",
                "",
                Paragraph(f"<b>{_esc(val)}</b>", st["q_cell_r"]),
            ]
        )

    return Table(data, colWidths=[1.0 * cm, 8.2 * cm, 2.8 * cm, 1.0 * cm, 1.2 * cm, 2.8 * cm], style=TableStyle(cmds))


def _note_box_pdf(project: Project, summary: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> Table:
    t = _TEXTS[lang]
    items: list[Any] = [Paragraph(t["note"], st["q_note_h"])]
    for ln in _quotation_notes(project, summary, lang):
        items.append(Paragraph(f"-&nbsp;&nbsp;{_esc(ln)}", st["q_note_i"]))
    tbl = Table([[items]], colWidths=[17.0 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#4f81bd")),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tbl


def _signature_pdf(story: list[Any], project: Project, lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(f"{t['sincerely']}<br/>{_esc(COMPANY_INFO['name'])}", st["body"]))
    story.append(Spacer(1, 0.2 * cm))
    if project.status == "APPROVED":
        sig = _resolve_media("signature_boen_welly.png")
        if sig:
            img = _pdf_image(sig, 3.5 * cm, 1.8 * cm)
            if img is not None:
                story.append(img)
    else:
        story.append(Paragraph(f"<i>{_esc(t['draft_marker'])}</i>", st["small"]))
        story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(f"<u><b>{_esc(COMPANY_INFO['director_name'])}</b></u><br/>{_esc(t['director_title'])}", st["body"]))


def _quotation_page_pdf(story: list[Any], project: Project, summary: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(
        Table(
            [[Paragraph(t["quotation"], ParagraphStyle("QB", parent=st["q_hdr"], fontSize=13))]],
            colWidths=[17.0 * cm],
            style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#4f81bd")), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]),
        )
    )
    story.append(Spacer(1, 0.2 * cm))

    meta = [
        [t["proposal_no"], ":", _clean_text(project.proposal_no)],
        [t["client"], ":", _clean_text(project.client_name)],
        [t["attn"], ":", _clean_text(project.attn_name)],
        [t["date"], ":", _clean_text(project.project_date)],
    ]
    meta_tbl = Table(meta, colWidths=[3.6 * cm, 0.4 * cm, 13.0 * cm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Times-Roman"),
                ("FONTSIZE", (0, 0), (-1, -1), 10.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 0.25 * cm))
    story.append(_quotation_table_pdf(project, summary, lang, st))
    story.append(Spacer(1, 0.2 * cm))
    story.append(_note_box_pdf(project, summary, lang, st))
    _signature_pdf(story, project, lang, st)


def _rab_table_pdf(project: Project, summary: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> Table:
    t = _TEXTS[lang]
    rows = _boq_rows(project, summary)
    footer = _boq_footer_rows(project, summary, lang)
    data: list[list[Any]] = [
        [
            Paragraph(t["col_no"], st["rab_hdr_c"]),
            Paragraph(t["rab_col_desc"], st["rab_hdr_l"]),
            Paragraph(t["rab_col_price"], st["rab_hdr_r"]),
            Paragraph(t["col_qty"], st["rab_hdr_c"]),
            Paragraph(t["col_unit"], st["rab_hdr_c"]),
            Paragraph(t["rab_col_total"], st["rab_hdr_r"]),
        ]
    ]
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (5, 0), colors.HexColor("#1f3864")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8ea9db")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    item_no = 0
    for row in rows:
        r_idx = len(data)
        if row["kind"] == "cat":
            data.append([Paragraph(f"<b>{_esc(row['label'])}</b>", st["rab_cat"]), "", "", "", "", ""])
            cmds.append(("SPAN", (0, r_idx), (5, r_idx)))
            cmds.append(("BACKGROUND", (0, r_idx), (5, r_idx), colors.HexColor("#d9e1f2")))
        else:
            item_no += 1
            it: ProjectBomItem = row["item"]
            qty = row["qty"]
            sell = int(row["sell"])
            unit_price = int(round(sell / qty)) if qty > 0 else sell
            data.append(
                [
                    Paragraph(str(item_no), st["rab_cell_c"]),
                    Paragraph(_esc(it.item_name), st["rab_cell"]),
                    Paragraph(_fmt_num(unit_price), st["rab_cell_r"]),
                    Paragraph(_fmt_qty(qty), st["rab_cell_c"]),
                    Paragraph(_esc(it.unit or ""), st["rab_cell_c"]),
                    Paragraph(_fmt_num(sell), st["rab_cell_r"]),
                ]
            )
    for lbl, val in footer:
        r_idx = len(data)
        data.append(["", Paragraph(f"<b>{_esc(lbl)}</b>", st["rab_cat_r"]), "", "", "", Paragraph(f"<b>{_esc(val)}</b>", st["rab_cat_r"])])
        cmds.append(("SPAN", (1, r_idx), (4, r_idx)))
        cmds.append(("BACKGROUND", (0, r_idx), (5, r_idx), colors.HexColor("#d9e1f2")))
    return Table(data, colWidths=[1.0 * cm, 10.1 * cm, 2.0 * cm, 1.0 * cm, 0.9 * cm, 2.0 * cm], repeatRows=1, style=TableStyle(cmds))


def _rab_page_pdf(story: list[Any], project: Project, summary: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    sys_full = "SEA WATER REVERSE OSMOSIS" if project.system_type == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"
    story.append(Paragraph(f"{_esc(t['rab_title'])} :", st["rab_title"]))
    story.append(Spacer(1, 0.1 * cm))
    story.append(
        Paragraph(
            f"<i>BIOWATER™ {project.capacity_m3_day:.0f} M3/{'HARI' if lang == 'id' else 'DAY'} ({project.raw_tds_ppm:.0f} PPM) — {_esc(sys_full)}</i>",
            ParagraphStyle("RabSub", parent=st["rab_cell"], fontSize=8.5, leading=10.5),
        )
    )
    story.append(Spacer(1, 0.15 * cm))
    story.append(_rab_table_pdf(project, summary, lang, st))


def _pfd_page_pdf(story: list[Any], project: Project, pfd_png: Path | None, lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(_banner_pdf(f"<u>PROCESS FLOW DIAGRAM (PFD)</u>", st["banner_c"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(_esc(t["pfd_intro1"]), st["body_j"]))
    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph(_esc(t["pfd_intro2"]), st["body_j"]))
    story.append(Spacer(1, 0.3 * cm))
    if pfd_png and Path(pfd_png).exists():
        img = _pdf_image(pfd_png, 17.0 * cm, 10.0 * cm)
        if img is not None:
            story.append(img)
            story.append(Spacer(1, 0.12 * cm))
            story.append(Paragraph(f"<i>{_esc(t['pfd_caption'])}</i>", st["cap"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(f"<b>{_esc(t['pfd_features_title'])}</b>", st["body"]))
    story.append(Spacer(1, 0.1 * cm))
    for idx, feat in enumerate(_pfd_features(project, lang), 1):
        story.append(Paragraph(f"{idx}.&nbsp;&nbsp;{_esc(feat)}", st["pfd_feat"]))
        story.append(Spacer(1, 0.06 * cm))


def _design_table_pdf(caption: str, rows_data: list[tuple[str, str, str, bool]], st: dict[str, ParagraphStyle]) -> list[Any]:
    out: list[Any] = [
        Paragraph(f"<b>{_esc(caption)}</b>", ParagraphStyle("DbCap", parent=st["body"], fontSize=9.2, leading=11.5)),
        Spacer(1, 0.08 * cm),
    ]
    tdata: list[list[Any]] = [["Parameter", "Unit", "Value"]]
    for pn, un, vn, is_red in rows_data:
        safe_vn = _esc(vn)
        vp = Paragraph(f"<font color='#dc2626'><b>{safe_vn}</b></font>" if is_red else safe_vn, st["db_val"])
        tdata.append([Paragraph(_esc(pn), st["db_cell"]), Paragraph(_esc(un), st["db_val"]), vp])
    tbl = Table(tdata, colWidths=[5.6 * cm, 2.2 * cm, 9.2 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ffc000")),
                ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.8),
                ("ALIGN", (1, 0), (2, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    out.append(tbl)
    out.append(Spacer(1, 0.22 * cm))
    return out


def _lab_images_pdf(story: list[Any], lab: dict[str, Any]) -> None:
    for img in _lab_image_paths(lab):
        ready = _embed_ready_image(img)
        if ready is None:
            continue
        el = _pdf_image(ready, 17.0 * cm, 9.0 * cm)
        if el is not None:
            story.append(Spacer(1, 0.15 * cm))
            story.append(el)


def _lhu_tables_pdf(story: list[Any], reports: list[dict[str, Any]], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    headers = (t["col_no"], t["lab_param"], t["lab_result"], t["lab_unit"], t["lab_reference"], t["lab_method"])
    for rep in reports:
        story.append(Paragraph(_esc(rep["title"]), st["lab_title"]))
        if rep["meta"]:
            story.append(Paragraph(_esc(rep["meta"]), st["lab_meta"]))
        story.append(Spacer(1, 0.08 * cm))
        tdata: list[list[Any]] = [
            [
                Paragraph(headers[0], st["lab_hdr_c"]),
                Paragraph(headers[1], st["lab_hdr"]),
                Paragraph(headers[2], st["lab_hdr_c"]),
                Paragraph(headers[3], st["lab_hdr_c"]),
                Paragraph(headers[4], st["lab_hdr_c"]),
                Paragraph(headers[5], st["lab_hdr"]),
            ]
        ]
        tcmds: list[Any] = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94a3b8")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]
        for ri, (no_s, param_s, res_s, unit_s, bm_s, meth_s, is_high) in enumerate(rep["rows"], 1):
            if is_high:
                tcmds.append(("BACKGROUND", (0, ri), (-1, ri), colors.HexColor("#fef2f2")))
            elif ri % 2 == 0:
                tcmds.append(("BACKGROUND", (0, ri), (-1, ri), colors.HexColor("#f8fafc")))
            res_p = Paragraph(f"<font color='#dc2626'><b>{_esc(res_s)}</b></font>" if is_high else _esc(res_s), st["lab_cell_c"])
            tdata.append(
                [
                    Paragraph(_esc(no_s), st["lab_cell_c"]),
                    Paragraph(_esc(param_s), st["lab_cell"]),
                    res_p,
                    Paragraph(_esc(unit_s), st["lab_cell_c"]),
                    Paragraph(_esc(bm_s), st["lab_cell_c"]),
                    Paragraph(_esc(meth_s), st["lab_cell"]),
                ]
            )
        ltbl = Table(tdata, colWidths=[0.8 * cm, 4.8 * cm, 2.0 * cm, 2.1 * cm, 2.3 * cm, 5.0 * cm])
        ltbl.setStyle(TableStyle(tcmds))
        story.append(ltbl)
        story.append(Spacer(1, 0.22 * cm))


def _lab_analysis_table_pdf(story: list[Any], lab: dict[str, Any], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    rows = _lab_rows(lab, lang)
    tdata: list[list[Any]] = [
        [
            Paragraph(t["lab_param"], st["rab_hdr_l"]),
            Paragraph(t["lab_result"], st["rab_hdr_c"]),
            Paragraph(t["lab_unit"], st["rab_hdr_c"]),
            Paragraph(t["lab_reference"], st["rab_hdr_c"]),
        ]
    ]
    tcmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ffc000")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#64748b")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for ri, (label, value, unit, reference, is_high) in enumerate(rows, 1):
        val_p = Paragraph(f"<font color='#dc2626'><b>{_esc(value)}</b></font>" if is_high else _esc(value), st["lab_cell_c"])
        tdata.append([Paragraph(_esc(label), st["lab_cell"]), val_p, Paragraph(_esc(unit), st["lab_cell_c"]), Paragraph(_esc(reference), st["lab_cell_c"])])
    tbl = Table(tdata, colWidths=[5.2 * cm, 2.8 * cm, 1.8 * cm, 7.2 * cm])
    tbl.setStyle(TableStyle(tcmds))
    story.append(tbl)


def _placeholder_box_pdf(text: str, st: dict[str, ParagraphStyle]) -> Table:
    tbl = Table([[Paragraph(f"<b>{_esc(text)}</b>", st["ph"])]], colWidths=[17.0 * cm], rowHeights=[2.6 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor("#94a3b8"), None, (4, 3)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 16),
            ]
        )
    )
    return tbl


def _lab_section_pdf(story: list[Any], project: Project, lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    lab = project.lab_params_json or {}
    story.append(Paragraph(f"<b><u>{_esc(t['lab_heading'])}</u></b>", st["h_sm"]))
    story.append(Spacer(1, 0.15 * cm))

    reports = _normalize_lhu_reports(lab)
    if reports:
        _lhu_tables_pdf(story, reports, lang, st)
        _lab_images_pdf(story, lab)
    elif _has_numeric_lab_data(lab):
        _lab_analysis_table_pdf(story, lab, lang, st)
        _lab_images_pdf(story, lab)
    else:
        images = _lab_image_paths(lab)
        if images:
            _lab_images_pdf(story, lab)
        else:
            story.append(_placeholder_box_pdf(t["lab_placeholder"], st))
        return
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph(f"<i>{_esc(t['lab_footnote'])}</i>", ParagraphStyle("LabF", parent=st["small"], fontSize=8.0, leading=10.5)))


def _spec_cards_pdf(story: list[Any], cards: list[dict[str, Any]], st: dict[str, ParagraphStyle], lang: str) -> None:
    group_added = False
    for card in cards:
        if card["num"].count(".") >= 2 and not group_added:
            story.append(Spacer(1, 0.2 * cm))
            story.append(Paragraph(f"<b><u>{_esc(_TEXTS[lang]['group_ro_module'])}</u></b>", ParagraphStyle("GH", parent=st["body"], fontName="Times-Bold", fontSize=11)))
            story.append(Spacer(1, 0.2 * cm))
            group_added = True

        img_p = _resolve_media(card.get("image"))
        left_els: list[Any] = [
            Paragraph(f"<b><u>{_esc(card['num'])}&nbsp;&nbsp;&nbsp;{_esc(card['title'])}</u></b>", ParagraphStyle("SH", parent=st["body"], fontName="Times-Bold", fontSize=10.5)),
            Spacer(1, 0.12 * cm),
        ]
        if card.get("desc"):
            left_els.append(Paragraph(_esc(card["desc"]), st["small"]))
            left_els.append(Spacer(1, 0.12 * cm))

        specs = card.get("specs") or []
        if specs:
            spec_rows = []
            for lbl, val in specs:
                spec_rows.append([Paragraph(_esc(lbl), st["small"]), ":", Paragraph(_esc(str(val).replace("\n", " ")), st["small"])])
            spec_col_w = [3.8 * cm, 0.4 * cm, 7.8 * cm] if img_p else [4.2 * cm, 0.4 * cm, 12.4 * cm]
            stbl = Table(spec_rows, colWidths=spec_col_w)
            stbl.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                    ]
                )
            )
            left_els.append(stbl)

        if img_p:
            right_cell = _pdf_image(img_p, 4.4 * cm, 3.2 * cm)
            block_tbl = Table([[left_els, right_cell if right_cell is not None else ""]], colWidths=[12.0 * cm, 5.0 * cm])
            block_tbl.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (0, 0), "TOP"),
                        ("VALIGN", (1, 0), (1, 0), "MIDDLE"),
                        ("ALIGN", (1, 0), (1, 0), "CENTER"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ]
                )
            )
            story.append(KeepTogether([block_tbl, Spacer(1, 0.3 * cm)]))
        else:
            story.append(KeepTogether([*left_els, Spacer(1, 0.25 * cm)]))


def _specs_pages_pdf(story: list[Any], project: Project, summary: dict[str, Any], cards: list[dict[str, Any]], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(_banner_pdf(f"<u>{_esc(t['specs_banner'])}</u>", st["banner_c"]))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(f"<b><u>{_esc(t['overview_title'])}</u></b>", ParagraphStyle("GB", parent=st["body"], fontName="Times-Bold", fontSize=11.5)))
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph(_esc(t["overview_text"]), ParagraphStyle("GbB", parent=st["body_j"], fontSize=9.2, leading=12)))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(f"<b><u>{_esc(t['design_basis_title'])}</u></b>", ParagraphStyle("BD", parent=st["body"], fontName="Times-Bold", fontSize=11)))
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph(f"<b>{_esc(t['design_basis_label'])}</b> — {_esc(t['design_basis_suffix'])}", ParagraphStyle("Bds", parent=st["body"], fontSize=9.2, leading=12)))
    story.append(Spacer(1, 0.18 * cm))
    for caption, rows_data in _design_basis_tables(project, summary, lang):
        story.extend(_design_table_pdf(caption, rows_data, st))

    _lab_section_pdf(story, project, lang, st)

    story.append(Spacer(1, 0.2 * cm))
    story.append(_banner_pdf(_esc(t["ro_system_banner"]), st["banner_l"], bg_hex="#fde06b"))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(_esc(t["ro_system_sub"]), st["body"]))
    story.append(Spacer(1, 0.3 * cm))
    _spec_cards_pdf(story, cards, st, lang)


def _warranty_page_a_pdf(story: list[Any], lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(_banner_pdf(_esc(t["warranty_banner"]), st["banner_l"], bg_hex="#fde06b"))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(f"<b><u>{_esc(t['w21_title'])}</u></b>", ParagraphStyle("W1", parent=st["body"], fontName="Times-Bold", fontSize=11)))
    story.append(Spacer(1, 0.15 * cm))
    for head_key, body_keys, sub_keys in (
        ("w_parts_head", ["w_parts_body"], []),
        ("w_system_head", ["w_system_body1", "w_system_body2"], []),
        ("w_membrane_head", ["w_membrane_body"], ["w_membrane_sub1", "w_membrane_sub2"]),
    ):
        story.append(Paragraph(f"-&nbsp;&nbsp;{_esc(t[head_key])}", st["w_head"]))
        story.append(Spacer(1, 0.06 * cm))
        for bk in body_keys:
            story.append(Paragraph(_esc(t[bk]), st["w_body"]))
            story.append(Spacer(1, 0.1 * cm))
        for sk in sub_keys:
            story.append(Paragraph(f"-&nbsp;&nbsp;{_esc(t[sk])}", st["w_sub"]))
        story.append(Spacer(1, 0.18 * cm))
    story.append(Paragraph(_esc(t["w_log_body"]), st["w_body"]))
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph(_esc(t["w_shutdown_body"]), st["w_body"]))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(f"<b><u>{_esc(t['w22_title'])}</u></b>", ParagraphStyle("W2", parent=st["body"], fontName="Times-Bold", fontSize=11)))
    story.append(Spacer(1, 0.08 * cm))
    story.append(Paragraph(_esc(t["w22_body"]), st["body_j"]))


def _warranty_page_b_pdf(story: list[Any], project: Project, lang: str, st: dict[str, ParagraphStyle]) -> None:
    t = _TEXTS[lang]
    story.append(Paragraph(f"<b><u>{_esc(t['w23_title'])}</u></b>", ParagraphStyle("W3", parent=st["body"], fontName="Times-Bold", fontSize=11)))
    story.append(Spacer(1, 0.08 * cm))
    story.append(Paragraph(_esc(t["w23_body"]), st["body_j"]))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(f"<b><u>{_esc(t['w24_title'])}</u></b>", ParagraphStyle("W4", parent=st["body"], fontName="Times-Bold", fontSize=11)))
    story.append(Spacer(1, 0.12 * cm))
    for idx, cr in enumerate(_client_responsibilities(lang), 1):
        pad = "&nbsp;&nbsp;" if idx < 10 else "&nbsp;"
        story.append(Paragraph(f"{idx}.{pad}{_esc(cr)}", st["cr_item"]))
        story.append(Spacer(1, 0.05 * cm))
    story.append(Spacer(1, 0.4 * cm))
    _signature_pdf(story, project, lang, st)


# ---------------------------------------------------------------------------
# Public PDF entry point
# ---------------------------------------------------------------------------
def generate_proposal_pdf(
    project: Project,
    out_path: Path | None = None,
    lang: str | None = None,
    include_rab: bool | None = None,
) -> Path:
    """Generate official TiWA BIOWATER™ client proposal (.pdf) in Indonesian or English."""
    lang = _resolve_language(project, lang)
    show_rab = bool((project.field_notes_json or {}).get("include_rab", False)) if include_rab is None else bool(include_rab)
    summary = calculate_project_summary(project)
    pfd_png = _render_pfd(project, lang)
    cards = _extract_spec_cards(project, summary)

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"Proposal_BIOWATER_{safe_no}_{lang.upper()}.pdf"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = BaseDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=MARGIN_L_MM * mm,
        rightMargin=MARGIN_R_MM * mm,
        topMargin=MARGIN_T_MM * mm,
        bottomMargin=MARGIN_B_MM * mm,
        title=f"Proposal {project.proposal_no}",
        author=COMPANY_INFO["name"],
    )
    frame_h = A4[1] - (MARGIN_T_MM + MARGIN_B_MM) * mm
    cover_frame = Frame(
        MARGIN_L_MM * mm,
        MARGIN_B_MM * mm,
        CONTENT_W_MM * mm,
        frame_h - 12 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="cover_f",
    )
    normal_frame = Frame(
        MARGIN_L_MM * mm,
        MARGIN_B_MM * mm,
        CONTENT_W_MM * mm,
        frame_h,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="normal_f",
    )

    def _on_cover(canvas, doc_) -> None:
        _draw_letterhead_pdf(canvas, doc_, lang)
        _draw_footer_pdf(canvas, doc_, lang)

    def _on_normal(canvas, doc_) -> None:
        _draw_footer_pdf(canvas, doc_, lang)

    doc.addPageTemplates(
        [
            PageTemplate(id="Cover", frames=[cover_frame], onPage=_on_cover),
            PageTemplate(id="Normal", frames=[normal_frame], onPage=_on_normal),
        ]
    )

    st = _pdf_styles()
    story: list[Any] = []

    # Page 1: QUOTATION
    _quotation_page_pdf(story, project, summary, lang, st)
    story.append(NextPageTemplate("Normal"))
    story.append(PageBreak())

    if show_rab:
        # Page 2: RAB DETAIL SPESIFIKASI / DETAILED SPECIFICATION BoQ
        _rab_page_pdf(story, project, summary, lang, st)
        story.append(PageBreak())

    # Page 3: PROCESS FLOW DIAGRAM (PFD)
    _pfd_page_pdf(story, project, pfd_png, lang, st)
    story.append(PageBreak())

    # Pages 4+: SPECIFICATIONS
    _specs_pages_pdf(story, project, summary, cards, lang, st)
    story.append(PageBreak())

    # Final 2 pages: WARRANTY & CLIENT RESPONSIBILITY
    _warranty_page_a_pdf(story, lang, st)
    story.append(PageBreak())
    _warranty_page_b_pdf(story, project, lang, st)

    doc.build(story)
    return out_path
