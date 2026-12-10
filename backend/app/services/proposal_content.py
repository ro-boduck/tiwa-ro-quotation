"""Hallucination-free, bilingual (ID/EN) content builders for DOCX/PDF proposals.

Every engineering value comes from the project record, its lab/projection JSON,
or `calculator.calculate_project_summary`. Missing values render as explicit
placeholders instead of invented numbers. BoQ rows are reconciled so that
`sum(row["total_price_int"]) == round(summary["subtotal_excl_ppn"])`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import ASSETS_MEDIA_DIR, UPLOADS_DIR
from app.constants import (
    CATEGORY_BLOCKS,
    DEFAULT_CLIENT_RESPONSIBILITIES,
    resolve_fallback_feed_flow,
    resolve_operating_hours,
)
from app.models import Project, ProjectBomItem
from app.services.calculator import (
    calculate_project_summary,
    compute_line_total,
    is_any_labor_item,
    is_field_labor_item,
    is_workshop_labor_item,
)

BANNED_STRINGS = ("We Manufacture", "Built from zero", "300 - 400 psi")
WAVE_PLACEHOLDER = {"en": "[Placeholder — Pending WAVE Projection]", "id": "[Placeholder — Menunggu Simulasi WAVE]"}
NOT_TESTED = {"en": "[Not Tested / Placeholder]", "id": "[Belum Diuji / Placeholder]"}
LAB_FOOTNOTE = {
    "id": "Baku mutu mengacu Permenkes RI No. 2/2023 (Air Higiene dan Sanitasi). Parameter bertanda merah memerlukan perlakuan khusus.",
    "en": "Reference standard: Permenkes RI No. 2/2023 (Water for Hygiene and Sanitation). Highlighted parameters require dedicated treatment.",
}


def _fmt_any(value: Any) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return str(value)
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f == int(f) else f"{f:.4f}".rstrip("0").rstrip(".")


def _rp(value: Any) -> str:
    return f"Rp {round(float(value or 0)):,}"


def _resolve_media(rel_or_name: str | None) -> Path | None:
    if not rel_or_name:
        return None
    name = rel_or_name.replace("/media/", "").replace("/uploads/", "")
    for folder in (ASSETS_MEDIA_DIR, UPLOADS_DIR):
        candidate = folder / name
        if candidate.exists():
            return candidate
    direct = Path(rel_or_name)
    return direct if direct.exists() else None


def _media_name(name: str | None) -> str | None:
    """Only return an asset filename that really exists in ASSETS_MEDIA_DIR."""
    if not name or name == "sample_lab_finns.png":
        return None
    return name if (ASSETS_MEDIA_DIR / name).exists() else None


def resolve_language(project: Project, lang: str | None = None) -> str:
    candidate: Any = lang or (project.field_notes_json or {}).get("language")
    candidate = candidate or (project.narrative_json or {}).get("language") or "id"
    return "en" if str(candidate).strip().lower().startswith("en") else "id"


def _power_supply_label(field: dict[str, Any]) -> str:
    power = (field or {}).get("power_supply")
    if power == "3ph_380v_1ph_220v":
        return "380V/3ph/50Hz + 220V/1ph/50Hz"
    if power == "3ph_380v":
        return "380V/3ph/50Hz"
    return "220V/1ph/50Hz"


# ---------------------------------------------------------------------------
# BoQ / quotation (exact Rupiah parity with calculator.py)
# ---------------------------------------------------------------------------
def compute_bom_selling_rows(project: Project, lang: str = "id") -> dict[str, Any]:
    summary = calculate_project_summary(project)
    include_dist = bool((project.field_notes_json or {}).get("include_distribution_system", False))
    m_mat = float(project.markup_material if project.markup_material is not None else 1.8)
    m_lab = float(project.markup_labor if project.markup_labor is not None else 2.0)
    sdd = (project.pricing_mode or "TIWA_ACTUAL") == "SDD_STANDARD"

    active = [
        i for i in (project.bom_items or [])
        if i.is_active and float(i.qty or 0) > 0 and not (i.section_type == "DISTRIBUTION" and not include_dist)
    ]
    by_cat: dict[str, list[ProjectBomItem]] = {}
    for item in active:
        by_cat.setdefault(item.category_code, []).append(item)

    groups: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    display_rows: list[dict[str, Any]] = []

    for cat in sorted(CATEGORY_BLOCKS, key=lambda c: c["order"]):
        items = sorted(by_cat.get(cat["code"]) or [], key=lambda x: (x.sort_order or 0, x.id or 0))
        if not items:
            continue
        display_rows.append({"kind": "category", "code": cat["code"], "label": cat["name"]})
        group_rows: list[dict[str, Any]] = []
        for item in items:
            line_total = compute_line_total(item)
            workshop, field_labor = is_workshop_labor_item(item), is_field_labor_item(item)
            if sdd and is_any_labor_item(item):
                factor = m_lab
            elif workshop or field_labor:
                factor = 1.0
            else:
                factor = m_mat
            qty = float(item.qty or 0)
            raw_total = line_total * factor
            row = {
                "kind": "item", "no": len(rows) + 1,
                "category_code": cat["code"], "category_name": cat["name"], "section_type": item.section_type,
                "item": item, "item_name": item.item_name, "specs_note": item.specs_note or "",
                "qty": qty, "unit": item.unit or "",
                "is_workshop_labor": workshop, "is_field_labor": field_labor, "is_labor": workshop or field_labor,
                "markup_factor": factor, "hpp_total": round(line_total, 2),
                "unit_price": round(raw_total / qty, 2) if qty > 0 else 0.0,
                "total_price": round(raw_total, 2), "total_price_int": int(round(raw_total)),
            }
            rows.append(row)
            group_rows.append(row)
            display_rows.append(row)
        groups.append({"code": cat["code"], "name": cat["name"], "order": cat["order"], "items": group_rows,
                       "subtotal": sum(r["total_price_int"] for r in group_rows)})

    # Rounding residual is absorbed by the single largest line so printed BoQ reconciles exactly.
    target = int(round(float(summary.get("subtotal_excl_ppn") or 0.0)))
    residual = target - sum(r["total_price_int"] for r in rows)
    if rows and residual:
        max(rows, key=lambda r: r["total_price"])["total_price_int"] += residual
    for group in groups:
        group["subtotal"] = sum(r["total_price_int"] for r in group["items"])

    return {
        "summary": summary, "groups": groups, "rows": rows, "display_rows": display_rows,
        "subtotal": round(float(summary["subtotal_excl_ppn"])),
        "ppn": round(float(summary["ppn_11_amount"])),
        "grand_total": round(float(summary["grand_total_incl_ppn"])),
    }


def quotation_summary_rows(project: Project, summary: dict[str, Any], lang: str = "id") -> list[dict[str, Any]]:
    system = "SEA WATER REVERSE OSMOSIS" if (project.system_type or "").upper() == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"
    unit = "M3/HARI" if lang == "id" else "M3/DAY"
    rows: list[dict[str, Any]] = []

    def add(description: str, price: Any) -> None:
        amount = round(float(price or 0))
        rows.append({"no": str(len(rows) + 1), "description": description, "price": amount, "price_text": _rp(amount),
                     "qty": "1", "unit": "Lot", "total": amount, "total_text": _rp(amount), "is_bold": True})

    add(f"BIOWATER™ {project.capacity_m3_day:.0f} {unit} {project.raw_tds_ppm:.0f} PPM\n{system}", summary["ro_unit_selling_price"])
    if float(summary.get("ro_installation_selling_price") or 0) > 0:
        add("BIAYA INSTALASI & COMMISSIONING SISTEM RO" if lang == "id" else "RO SYSTEM INSTALLATION & COMMISSIONING",
            summary["ro_installation_selling_price"])
    if summary.get("include_distribution_system"):
        add("SISTEM DISTRIBUSI DENGAN UV & DOSING CHLORINE" if lang == "id" else "DISTRIBUTION SYSTEM WITH UV & CHLORINE DOSING",
            summary["dist_selling_price"])
        if float(summary.get("dist_installation_selling_price") or 0) > 0:
            add("BIAYA INSTALASI SISTEM DISTRIBUSI" if lang == "id" else "DISTRIBUTION SYSTEM INSTALLATION",
                summary["dist_installation_selling_price"])
    return rows


# ---------------------------------------------------------------------------
# Lab section (never falls back to sample_lab_finns.png)
# ---------------------------------------------------------------------------
LAB_SPECS: list[dict[str, Any]] = [
    {"key": "tds_ppm", "id": "Padatan Terlarut Total (TDS)", "en": "Total Dissolved Solids (TDS)", "unit": "mg/L", "limit": 300.0},
    {"key": "turbidity_ntu", "id": "Kekeruhan", "en": "Turbidity", "unit": "NTU", "limit": 3.0},
    {"key": "ph", "id": "pH", "en": "pH", "unit": "-", "range": (6.5, 8.5)},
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


def _lab_reference(spec: dict[str, Any]) -> str:
    if spec.get("range"):
        return f"{spec['range'][0]:g} - {spec['range'][1]:g}"
    if spec.get("limit") is None:
        return "n/a"
    return f"{_fmt_any(spec['limit'])} {spec.get('unit') or ''}".strip()


def _lab_exceeds(spec: dict[str, Any], value: Any) -> bool:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return False
    if spec.get("range"):
        return not (float(spec["range"][0]) <= f <= float(spec["range"][1]))
    return spec.get("limit") is not None and f > float(spec["limit"])


def _real_lab_images(lab: dict[str, Any]) -> list[str]:
    names = [str(n) for n in (lab.get("lab_image_paths") or []) if isinstance(n, str) and n]
    if isinstance(lab.get("lab_image_path"), str) and lab["lab_image_path"]:
        names.append(lab["lab_image_path"])
    images = []
    for name in names:
        resolved = _resolve_media(name)
        if resolved is not None and resolved.name != "sample_lab_finns.png":
            images.append(str(resolved))
    return list(dict.fromkeys(images))


def _normalize_lhu_reports(lab: dict[str, Any]) -> list[dict[str, Any]]:
    raw = lab.get("lhu_reports")
    if not isinstance(raw, list):
        return []
    reports: list[dict[str, Any]] = []
    for rep in raw:
        if not isinstance(rep, dict):
            continue
        rows: list[tuple[str, str, str, str, str, str, bool]] = []
        for item in rep.get("rows") or rep.get("results") or []:
            if isinstance(item, dict):
                rows.append((str(item.get("no", len(rows) + 1)), str(item.get("parameter") or item.get("name") or ""),
                             str(item.get("result") or item.get("value") or ""), str(item.get("unit") or ""),
                             str(item.get("standard") or item.get("reference") or item.get("limit") or ""),
                             str(item.get("method") or ""), bool(item.get("is_high") or item.get("exceeds") or item.get("over_limit"))))
            elif isinstance(item, (list, tuple)):
                vals = [str(v) for v in item] + [""] * 7
                rows.append((vals[0], vals[1], vals[2], vals[3], vals[4], vals[5], bool(item[6]) if len(item) > 6 else False))
        if rows:
            reports.append({"title": str(rep.get("title") or rep.get("name") or f"LHU {len(reports) + 1}"),
                            "meta": str(rep.get("meta") or rep.get("metadata") or rep.get("subtitle") or ""), "rows": rows})
    return reports


def extract_lab_section(project: Project, lang: str = "id") -> dict[str, Any]:
    lab = project.lab_params_json or {}
    footnote = LAB_FOOTNOTE[lang]
    images = _real_lab_images(lab)
    reports = _normalize_lhu_reports(lab)
    if reports:
        return {"mode": "lhu_reports", "reports": reports, "footnote": footnote, "images": images}

    rows = [
        {"parameter": str(spec["id"] if lang == "id" else spec["en"]), "result": _fmt_any(lab[spec["key"]]),
         "unit": str(spec.get("unit") or "-"), "standard": _lab_reference(spec), "method": "",
         "flag_exceeded": _lab_exceeds(spec, lab[spec["key"]])}
        for spec in LAB_SPECS if lab.get(spec["key"]) not in (None, "")
    ]
    if rows or images:
        return {"mode": "measured_params", "rows": rows, "footnote": footnote, "images": images}

    return {
        "mode": "placeholder",
        "title": "HASIL UJI LAB AIR BAKU" if lang == "id" else "RAW WATER LABORATORY ANALYSIS REPORT",
        "placeholder_text": "[PLACEHOLDER — HASIL UJI LAB AIR BAKU BELUM DILAMPIRKAN]" if lang == "id"
        else "[PLACEHOLDER — RAW WATER LABORATORY ANALYSIS REPORT NOT ATTACHED]",
        "note": "Belum ada laporan laboratorium atau parameter air baku terukur yang diunggah untuk proyek ini." if lang == "id"
        else "No laboratory report or measured raw water parameters have been uploaded for this project.",
        "footnote": footnote, "images": [],
    }


# ---------------------------------------------------------------------------
# Design basis tables
# ---------------------------------------------------------------------------
def build_design_basis_tables(project: Project, lang: str = "id") -> tuple[list[tuple], list[tuple]]:
    proj, lab = project.projection_params_json or {}, project.lab_params_json or {}
    untested, wave = NOT_TESTED[lang], WAVE_PLACEHOLDER[lang]

    raw_rows: list[tuple] = []
    if lab.get("tds_ppm") not in (None, ""):
        raw_rows.append(("TDS (Lab)", "mg/L", _fmt_any(lab["tds_ppm"]), _lab_exceeds(LAB_SPECS[0], lab["tds_ppm"])))
    elif project.raw_tds_ppm is not None:
        raw_rows.append(("Raw Water TDS", "mg/L", f"{float(project.raw_tds_ppm):.0f}", float(project.raw_tds_ppm) > 1000.0))
    else:
        raw_rows.append(("Raw Water TDS", "mg/L", untested, False))

    for key in ("turbidity_ntu", "ph", "hardness_ppm", "iron_ppm", "manganese_ppm", "chloride_ppm", "silica_ppm", "temperature_c"):
        spec = next(s for s in LAB_SPECS if s["key"] == key)
        value = lab.get(key)
        label, unit = str(spec["id"] if lang == "id" else spec["en"]), str(spec.get("unit") or "-")
        raw_rows.append((label, unit, untested, False) if value in (None, "")
                        else (label, unit, _fmt_any(value), _lab_exceeds(spec, value)))

    def value_or_placeholder(value: Any) -> str:
        return wave if value in (None, "") else _fmt_any(value)

    feed_flow, product_flow = proj.get("feed_flow_m3h"), proj.get("product_flow_m3h")
    op_hours = resolve_operating_hours(proj, project.field_notes_json)
    feed_txt = (
        _fmt_any(feed_flow)
        if feed_flow not in (None, "")
        else f"{resolve_fallback_feed_flow(project.capacity_m3_day, proj, project.field_notes_json):.2f} (nominal)"
    )
    product_txt = (
        _fmt_any(product_flow)
        if product_flow not in (None, "")
        else f"{project.capacity_m3_day / op_hours:.2f} (nominal)"
    )
    concentrate_txt = wave
    if feed_flow not in (None, "") and product_flow not in (None, ""):
        try:
            concentrate_txt = _fmt_any(float(feed_flow) - float(product_flow))
        except (TypeError, ValueError):
            concentrate_txt = wave

    target = ("Memenuhi Permenkes RI No. 2/2023 (TDS < 300 mg/L, Coliform & E. coli = 0)." if lang == "id"
              else "Meets Permenkes RI No. 2/2023 (TDS < 300 mg/L, Coliform & E. coli = 0).")
    product_rows: list[tuple] = [
        ("Quantity", "Set", "1", False),
        ("Kapasitas" if lang == "id" else "Capacity", "m3/hari" if lang == "id" else "m3/day", f"{project.capacity_m3_day:.0f}", False),
        ("Feed Flow", "m3/jam", feed_txt, False),
        ("Product Flow", "m3/jam", product_txt, False),
        ("Concentrate Flow", "m3/jam", concentrate_txt, False),
        ("Recovery", "%", value_or_placeholder(proj.get("recovery_pct")), False),
        ("Product Water TDS", "mg/L", value_or_placeholder(proj.get("permeate_tds_ppm")), False),
        ("LSI", "-", value_or_placeholder(proj.get("lsi")), False),
        ("Specific Energy (SEC)", "kWh/m3", value_or_placeholder(proj.get("specific_energy_kwh_m3")), False),
        ("Target Kualitas Produk" if lang == "id" else "Product Water Quality Target", "-", target, False),
    ]
    return raw_rows, product_rows


# ---------------------------------------------------------------------------
# RO component sections
# ---------------------------------------------------------------------------
_LBL_PAIRS = [
    ("quantity", "Jumlah", "Quantity"), ("brand", "Merek", "Brand"), ("model", "Model", "Model"),
    ("type", "Tipe", "Type"), ("material", "Material", "Material"), ("power", "Daya", "Power"),
    ("electrical", "Kelistrikan", "Electrical"), ("flow", "Kapasitas", "Capacity"),
    ("pressure", "Tekanan Operasi", "Operating Pressure"), ("media", "Media", "Media"),
    ("housing", "Housing", "Housing"), ("element", "Elemen", "Elements"),
    ("rating", "Rating Tekanan", "Pressure Rating"), ("micron", "Ukuran Cartridge", "Cartridge Size"),
    ("chemical", "Chemical", "Chemical"), ("tank", "Tanki", "Tank"), ("pump", "Pompa", "Pump"),
    ("piping", "Pemipaan", "Piping"), ("plc", "PLC & HMI", "PLC & HMI"), ("vfd", "VFD & Elektrikal", "VFD & Electrical"),
    ("gauge", "Pressure Gauge & Switch", "Pressure Gauge & Switch"), ("monitor", "Flow & TDS Monitor", "Flow & TDS Monitor"),
    ("skid", "Struktur Skid", "Skid Structure"), ("brand_uv", "UV Sterilizer", "UV Sterilizer"),
    ("pressure_tank", "Pressure Tank", "Pressure Tank"),
]

# key, ID title, EN title, ID intro, EN intro
_SEC_TEXT = [
    ("feed_pump", "POMPA UMPAN", "FEED PUMP",
     "Pompa umpan mengalirkan air baku terfiltrasi menuju tahap pre-treatment dan membran RO.",
     "The feed pump delivers filtered raw water into the pre-treatment train and RO membranes."),
    ("pretreatment", "FILTER PRE-TREATMENT", "PRETREATMENT FILTERS",
     "Tahap filtrasi awal menghilangkan partikel tersuspensi, organik, dan kontaminan terlarut sebelum air masuk ke membran RO.",
     "Initial filtration stages remove suspended solids, organics, and dissolved contaminants before the RO membranes."),
    ("dosing", "SISTEM DOSING CHEMICAL", "CHEMICAL DOSING SYSTEM",
     "Sistem dosing kimia melindungi membran dari scaling, fouling biologis, dan menjaga kualitas air produk.",
     "The chemical dosing system protects membranes from scaling and biological fouling while conditioning product water."),
    ("cartridge", "CARTRIDGE FILTER", "CARTRIDGE FILTER",
     "Cartridge filter menahan partikel halus tersuspensi sebelum air masuk ke high pressure pump dan membran RO.",
     "The cartridge filter retains fine suspended particles before water enters the high pressure pump and RO membranes."),
    ("hpp", "POMPA TEKANAN TINGGI", "HIGH PRESSURE PUMP",
     "High pressure pump memberikan tekanan operasi yang dibutuhkan untuk mendorong air melewati membran RO.",
     "The high pressure pump provides the operating pressure required to drive water through the RO membranes."),
    ("membrane", "MEMBRAN & HOUSING RO", "RO MEMBRANE & HOUSING",
     "Membran RO merupakan inti proses pemisahan, sedangkan pressure vessel menahan tekanan operasi sistem.",
     "RO membranes perform the core separation process while pressure vessels contain the system operating pressure."),
    ("skid", "SKID, PIPING & PANEL KONTROL", "SKID, PIPING & CONTROL PANEL",
     "Seluruh komponen dipasang pada skid kokoh dengan pemipaan, instrumentasi, dan panel kontrol otomatis.",
     "All components are mounted on a rigid skid with piping, instrumentation, and an automated control panel."),
    ("cip", "SISTEM CIP (CLEANING-IN-PLACE)", "CIP SYSTEM (CLEANING-IN-PLACE)",
     "Sistem CIP memungkinkan pembersihan kimia membran secara terkontrol tanpa membongkar elemen membran.",
     "The CIP system enables controlled chemical membrane cleaning without dismantling membrane elements."),
    ("tank", "TANGKI PRODUK", "PRODUCT TANK",
     "Tangki produk menampung air permeat RO berkualitas tinggi sebelum didistribusikan ke titik pemakaian.",
     "The product tank stores high-quality RO permeate before distribution to points of use."),
    ("ozone", "OZONE GENERATOR", "OZONE GENERATOR",
     "Ozone diinjeksikan ke jalur permeat sebagai disinfektan untuk sanitasi air produk.",
     "Ozone is injected into the permeate line as a disinfectant for product water sanitation."),
    ("uv", "UV STERILIZER", "UV STERILIZER",
     "UV sterilizer mempolisikan air produk secara mikrobiologis pada panjang gelombang 254 nm.",
     "The UV sterilizer provides microbiological polishing of product water at 254 nm wavelength."),
    ("distribution", "SISTEM DISTRIBUSI", "DISTRIBUTION SYSTEM",
     "Sistem distribusi bertekanan mengalirkan air produk ke gedung klien dengan pompa jockey, UV, dan dosing chlorine.",
     "The pressurised distribution system delivers product water to the client building with jockey pumps, UV, and chlorine dosing."),
]


def extract_ro_component_sections(project: Project, lang: str = "id") -> list[dict[str, Any]]:
    mods, proj, field = project.active_modules_json or {}, project.projection_params_json or {}, project.field_notes_json or {}
    active = [i for i in (project.bom_items or []) if i.is_active]
    labels = {k: (en if lang == "en" else id_) for k, id_, en in _LBL_PAIRS}
    sec_text = {s[0]: s for s in _SEC_TEXT}

    def sp(key: str, value: Any, bold: bool = False) -> tuple:
        return (labels[key], str(value), bold)

    def find_bom(cat: str, kw: str = "") -> ProjectBomItem | None:
        return next((it for it in active if it.category_code == cat and (not kw or kw.lower() in (it.item_name or "").lower())), None)

    sections: list[dict[str, Any]] = []

    def add(key: str, specs: list[tuple], images: list[str]) -> None:
        _, id_title, en_title, id_intro, en_intro = sec_text[key]
        sections.append({"num": f"1.{len(sections) + 1}", "title": en_title if lang == "en" else id_title,
                         "title_id": id_title, "title_en": en_title, "intro": en_intro if lang == "en" else id_intro,
                         "specs": specs, "images": [n for n in (_media_name(x) for x in images) if n]})

    feed_flow = resolve_fallback_feed_flow(project.capacity_m3_day, proj, field)
    feed_pump = find_bom("10_POMPA_MOTOR", "feed") or find_bom("10_POMPA_MOTOR", "chlf")
    hpp_pump = (
        find_bom("10_POMPA_MOTOR", "hpp")
        or find_bom("10_POMPA_MOTOR", "cdmf")
        or find_bom("10_POMPA_MOTOR", "cdlf")
        or find_bom("10_POMPA_MOTOR", "high-pressure")
        or find_bom("10_POMPA_MOTOR", "plunger")
    )
    feed_name = feed_pump.item_name if feed_pump else ""
    fp_mat = "Duplex 2205" if "duplex" in feed_name.lower() else ("SS316" if "316" in feed_name else "SS304")
    fp_kw = feed_pump.power_kw if (feed_pump and feed_pump.power_kw > 0) else 2.2
    add("feed_pump", [sp("quantity", f"{int(feed_pump.qty) if feed_pump else 1} pc"), sp("brand", "CNP or equal"),
                      sp("model", feed_name[:48] if feed_name else "CNP CHLF"), sp("flow", f"{_fmt_any(feed_flow)} m3/jam"),
                      sp("material", fp_mat), sp("power", f"{fp_kw} kW"),
                      sp("electrical", _power_supply_label(field), True)], ["feed_pump.jpeg"])

    frp_rows = []
    for flag, media in (("sand_filter", "Silica Sand Filter"), ("manganese_filter", "Manganese Greensand Filter"),
                        ("carbon_filter", "Activated Carbon Filter"), ("softener_filter", "Water Softener (Cation Resin)"),
                        ("uf_system", "Ultrafiltration (UF)"), ("h2s_aeration", "H2S Aeration System")):
        if mods.get(flag, flag == "carbon_filter"):
            frp_rows.append(sp("media", f"{media} — FRP + Auto Valve"))
    if frp_rows:
        frp_rows += [sp("flow", f"{_fmt_any(feed_flow)} m3/jam"), sp("brand", "Nanotec / Runxin")]
        add("pretreatment", frp_rows, ["frp_carbon_filter.png", "frp_sand_filter.png"])

    dosing = [sp("chemical", chemical) for flag, chemical in (
        ("antiscalant_dosing", "Antiscalant"), ("chlorine_dosing_pre", "Chlorine (Pre-treatment)"),
        ("post_chlorine_dosing", "Chlorine (Product)"), ("remineral_dosing", "Remineralisation"),
        ("coagulant_dosing", "Coagulant"), ("oxidant_dosing", "Oxidant")) if mods.get(flag)]
    if dosing:
        dosing += [sp("pump", "PROMINENT® / LMI Milton Roy"), sp("tank", "250 Liter PE"), sp("flow", "max 5 L/h")]
        add("dosing", dosing, ["dosing_pump.png"])

    if mods.get("cartridge_filter", True):
        cart_item = find_bom("08_HOUSING_CARTRIDGE", "housing") or find_bom("08_HOUSING_CARTRIDGE", "cartridge")
        cart_name_low = (cart_item.item_name or "").lower() if cart_item else ""
        cart_size_lbl = (
            '40"'
            if ("40" in cart_name_low and "big blue" not in cart_name_low)
            else ('20" Big Blue' if cart_item else ('40"' if feed_flow > 3.0 else '20" Big Blue'))
        )
        add(
            "cartridge",
            [
                sp("quantity", "1 set"),
                sp("micron", "5 Micron & 1 Micron"),
                sp("flow", f"{_fmt_any(feed_flow)} m3/jam"),
                sp("housing", cart_size_lbl),
            ],
            ["cartridge_filter.png"],
        )

    hpp_name = hpp_pump.item_name if hpp_pump else ""
    hpp_mat = "Duplex 2205" if "duplex" in hpp_name.lower() else ("SS316" if "316" in hpp_name else "SS304")
    hpp_kw = hpp_pump.power_kw if (hpp_pump and hpp_pump.power_kw > 0) else 4.5
    add("hpp", [sp("quantity", f"{int(hpp_pump.qty) if hpp_pump else 1} unit"), sp("brand", "CNP or equal"),
                sp("flow", f"{_fmt_any(feed_flow)} m3/jam"), sp("pressure", f"{_fmt_any(proj.get('feed_pressure_bar', 12))} bar"),
                sp("material", hpp_mat), sp("power", f"{hpp_kw} kW"),
                sp("electrical", _power_supply_label(field), True)], ["hpp_pump.jpeg"])

    rating = "1000 psi" if ((project.system_type or "").upper() == "SWRO" or float(project.raw_tds_ppm or 0) >= 10000) else (
        "450 psi" if (float(proj.get("feed_pressure_bar") or 12) > 20 or float(project.raw_tds_ppm or 0) >= 3000) else "300 psi")
    add("membrane", [sp("quantity", f"{proj.get('membrane_qty', 4)} unit"),
                     sp("brand", proj.get("membrane_brand", "DuPont FilmTec / LG or equal")),
                     sp("model", proj.get("membrane_model", "BW30 PRO-400")), sp("type", "Spiral wound TFC"),
                     sp("housing", f"{proj.get('pv_qty', 1)} PV x {proj.get('elements_per_pv', 4)} element"),
                     sp("rating", rating), sp("element", '8"' if "400" in str(proj.get("membrane_model", "400")) else '4"')],
        ["ro_membrane.jpeg", "pressure_vessel.jpg"])

    add("skid", [sp("skid", "Stainless / Steel, marine grade paint"), sp("piping", "PPR PN20 / PVC AW / Permeate SS316"),
                 sp("plc", "SIEMENS LOGO! with built-in LCD"), sp("vfd", "Schneider / ABB industrial parts"),
                 sp("gauge", "SS316 liquid filled & Danfoss KP1/KP5"),
                 sp("monitor", "Permeate/Concentrate flow meter & in-line TDS"),
                 sp("electrical", _power_supply_label(field), True)], ["plc_siemens_logo.jpeg", "skid_frame_ss.png"])

    if mods.get("cip_system"):
        add("cip", [sp("tank", "250 Liter PE"), sp("pump", f"CNP CHLF / DAB ({hpp_mat})"), sp("piping", "PVC / SS316")],
            ["feed_pump.jpeg"])

    if mods.get("product_tank", True):
        add("tank", [sp("quantity", f"{field.get('product_tank_qty', 5)} pcs"), sp("brand", "Penguin or Mpoin or equal"),
                     sp("material", "PE (Polyethylene)"), sp("type", "TD (Total Drain)"),
                     sp("flow", f"{field.get('product_tank_capacity_l', 2000)} Liter")], ["product_tank.png"])

    if mods.get("ozone_generator"):
        add("ozone", [sp("flow", "max 10 gram/hour"), sp("power", "220V 50Hz")], ["ozone_generator.jpeg"])

    if mods.get("uv_sterilizer"):
        add("uv", [sp("quantity", "1 unit"), sp("flow", "up to 6000 L/h"), sp("power", "220V 50Hz"),
                   sp("rating", "254 nm germicidal")], ["uv_sterilizer.jpeg"])

    if field.get("include_distribution_system"):
        add("distribution", [sp("pump", "2 units jockey configuration (SS316)"),
                             sp("brand_uv", "Viqua VP 950 + Matsuyama AVR 1kW"),
                             sp("chemical", "Chlorine dosing 0.2 - 0.5 mg/L"),
                             sp("pressure_tank", "Global 200L (10 bar / 150 psi)"),
                             sp("power", f"{_fmt_any(field.get('dist_power_kw', 4.4))} kW"),
                             sp("electrical", _power_supply_label(field), True)],
            ["uv_sterilizer.jpeg", "pressure_tank.jpeg"])

    return sections


# ---------------------------------------------------------------------------
# Localized copy (quotation terms, BoQ, PFD, overview, warranty)
# ---------------------------------------------------------------------------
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

# key, EN, ID
_COPY_PAIRS = [
    ("banner", "QUOTATION", "QUOTATION"),
    ("proposal_no", "PROPOSAL NO.", "PROPOSAL NO."), ("client", "CLIENT", "CLIENT"),
    ("attn", "ATTN.", "ATTN."), ("date", "DATE", "TANGGAL"), ("note_heading", "Note:", "Keterangan:"),
    ("intro", "Dear {client_name}, thank you for your inquiry. We are pleased to submit our technical and commercial proposal for the supply, installation, testing, and commissioning of the Reverse Osmosis (RO) water treatment system described below.",
     "Kepada {client_name}, terima kasih atas permintaan penawaran Anda. Kami dengan hormat menyampaikan proposal teknis dan komersial untuk pengadaan, instalasi, pengujian, serta commissioning sistem pengolahan air Reverse Osmosis (RO) sesuai spesifikasi di bawah ini."),
    ("boq_title", "DETAILED SPECIFICATION BoQ", "RAB DETAIL SPESIFIKASI"),
    ("total", "TOTAL", "TOTAL"), ("vat", "VAT (PPN 11%)", "PPN 11%"), ("grand_total", "GRAND TOTAL", "GRAND TOTAL"),
    ("excluded", "EXCLUDED", "TIDAK TERMASUK"),
    ("pfd_intro1", "Our company designs, fabricates, and installs complete Reverse Osmosis water treatment systems engineered for consistent product water quality.",
     "Perusahaan kami membangun dan menginstalasi sendiri mesin Reverse Osmosis untuk menghasilkan produk air berkualitas tinggi."),
    ("pfd_intro2", "The treatment train incorporates pre-treatment filtration, chemical dosing, and automated control components to protect RO membrane performance and lifespan.",
     "Sistem kami menggunakan filtrasi pre-treatment, chemical dosing, dan komponen kontrol otomatis untuk menjaga performa serta umur membran."),
    ("pfd_caption", "Process Flow Diagram (Schematic Illustration Only — Not to Scale)", "Process Flow Diagram (Ilustrasi Skematis — Tidak Sesuai Skala)"),
    ("pfd_features_title", "Key Instrumentation & Protection Features:", "Fitur Instrumentasi & Proteksi:"),
    ("pfd_fallback", "Instrumentation and protection features follow this project's BoM configuration.", "Instrumentasi dan proteksi mengikuti konfigurasi BoM proyek ini."),
    ("overview_title", "OVERVIEW:", "GARIS BESAR:"),
    ("overview_text", "Our RO system is engineered for reliable operation across varying source water conditions. It incorporates instrumentation to monitor pre-treatment stages, automatic filter backwashing, automated membrane flushing, and safety interlocks to ensure ease of operation and long-term operational stability.",
     "Sistem RO kami didesain untuk memenuhi kebutuhan dalam berbagai kondisi air sumber. Sistem dilengkapi instrumentasi untuk memonitor pre-treatment, backwash filter otomatis, flushing membran otomatis, serta fitur keamanan untuk memudahkan operasi dan menjamin kestabilan sistem jangka panjang."),
    ("warranty_banner", "2.    WARRANTY & CLIENT RESPONSIBILITY", "2.    WARRANTY & CLIENT RESPONSIBILITY"),
    ("w21_title", "2.1 Warranty Terms", "2.1 Ketentuan Garansi"),
    ("parts_head", "Parts Warranty:", "Garansi Part (Suku Cadang):"),
    ("parts_body", "Covers replacement or repair of components exhibiting factory manufacturing defects during the warranty period. All component warranties are governed strictly by the terms, conditions, and warranty durations of the respective OEM manufacturers or suppliers. This warranty excludes damage resulting from operator negligence (human error) or force majeure events.",
     "Meliputi penggantian atau perbaikan suku cadang yang mengalami kerusakan akibat cacat produksi pabrik selama masa garansi. Garansi part sepenuhnya mengikuti syarat dan ketentuan pabrikan/pemasok. Tidak mencakup kerusakan akibat kelalaian operasional (human error) atau force majeure."),
    ("system_head", "System Warranty:", "Garansi Sistem:"),
    ("system_body1", "Guarantees that the complete RO system operates properly and delivers capacity and product water quality in accordance with the agreed design basis.",
     "Menjamin keseluruhan sistem beroperasi dengan baik dan menghasilkan kapasitas serta kualitas output sesuai parameter desain yang disepakati."),
    ("system_body2", "The warranty is valid for 1 year from commissioning/initial production, provided SOP and scheduled maintenance are followed, excluding consumables such as cartridge filters and treatment chemicals.",
     "Garansi berlaku 1 tahun sejak mesin mulai berproduksi selama mengikuti SOP operasi & maintenance, di luar consumables seperti cartridge filter dan chemical."),
    ("membrane_head", "Membrane Warranty:", "Garansi Membran:"),
    ("membrane_body", "Membrane warranty becomes void if feed water quality deviates beyond the agreed RO Design Basis, including:",
     "Garansi membran tidak berlaku jika parameter air baku berubah di luar kapabilitas desain RO, contohnya:"),
    ("membrane_sub1", "Raw water TDS exceeding the design specification.", "TDS melebihi desain."),
    ("membrane_sub2", "Iron, Manganese, Aluminium, or other contaminants exceeding pre-treatment design tolerances stated in \"System Design Basis and Configuration\".",
     "Besi, Mangan, Aluminium melebihi kapasitas desain dan parameter lain yang tercantum pada \"Basis Desain dan Konfigurasi Sistem\"."),
    ("log_body", "Operational Data Logging: the Client must record daily operating parameters (logsheet) consistently. Complete copies of daily logsheets are mandatory supporting documentation for any warranty claim.",
     "Pencatatan Data Operasional: pembeli wajib mencatat data operasional harian (logsheet). Salinan logsheet lengkap merupakan dokumen wajib saat klaim garansi."),
    ("shutdown_body", "For any operational shutdown exceeding 48 hours, RO membranes must be flushed and preserved in an approved preservative solution (e.g., 1% SMBS). Membrane damage caused by incompatible chemicals is the Client's responsibility.",
     "Untuk shutdown melebihi 48 jam, membran wajib direndam dalam larutan preservasi yang disetujui (seperti SMBS 1%). Kerusakan akibat bahan kimia tidak kompatibel menjadi tanggung jawab pembeli."),
    ("w22_title", "2.2 Commissioning", "2.2 Commissioning"),
    ("w22_body", "Comprehensive system functional testing and verification will be conducted upon completion of installation. Technician support for commissioning is provided for 1 day.",
     "Testing dan pengecekan sistem secara keseluruhan pada akhir pekerjaan. Teknisi disediakan untuk commissioning alat selama 1 hari."),
    ("w23_title", "2.3 Operator Training & Manual Book", "2.3 Training & Buku Panduan"),
    ("w23_body", "On-site operator training will be provided for 1 day as required. An Operation & Maintenance Manual Book will be handed over during training.",
     "Training untuk operator diberikan selama 1 hari sesuai kebutuhan. Buku Panduan diberikan pada saat training."),
    ("w24_title", "2.4 Client Responsibilities:", "2.4 Tanggung Jawab Client:"),
]
_COPY = {"en": {k: en for k, en, _ in _COPY_PAIRS}, "id": {k: id_ for k, _, id_ in _COPY_PAIRS}}
_COPY["en"]["client_responsibilities"] = list(DEFAULT_CLIENT_RESPONSIBILITIES)
_COPY["id"]["client_responsibilities"] = _CLIENT_RESP_ID


def _quotation_terms(project: Project, summary: dict[str, Any], lang: str) -> list[str]:
    valid = str(summary.get("valid_until") or "")[:10]
    has_ss316 = any(
        i.is_active and i.category_code == "10_POMPA_MOTOR"
        and any(k in (i.item_name or "").lower() for k in ("ss316", "ss 316", "duplex"))
        for i in (project.bom_items or [])
    )
    sdd = (project.pricing_mode or "TIWA_ACTUAL") == "SDD_STANDARD"
    if lang == "id":
        return [
            "50% Down Payment di Muka, 30% Sebelum Pengiriman (Maks. 7 hari), 20% Pelunasan Setelah Serah Terima.",
            "Perakitan: 4-6 minggu setelah down payment diterima; instalasi dan commissioning di lapangan: 2-4 minggu.",
            f"Masa berlaku harga sampai {valid} (30 hari kalender)." if valid else "Masa berlaku harga: 30 hari kalender.",
            "Pengiriman: POMPA AIR SS316 / DUPLEX 2205 MEMERLUKAN INDENT 6-8 MINGGU, STOCK POMPA TIDAK MENGIKAT." if has_ss316
            else "Waktu pengiriman mengikuti ketersediaan BoM yang dikonfirmasi; stock tidak mengikat sebelum down payment.",
            "Tidak termasuk pekerjaan sipil seperti rumah RO, fondasi, piping dari sumber air ke mesin RO, dan distribusi ke gedung.",
            "Tidak termasuk consumables (cartridge filter, chemical) dan suplai listrik di luar panel kontrol.",
            "Harga dalam Rupiah dan SUDAH TERMASUK PPN 11%." if project.include_ppn else "Harga dalam Rupiah dan BELUM TERMASUK PPN 11%.",
            "Garansi sistem 1 tahun termasuk membran, kecuali consumables, dengan syarat operasi sesuai SOP dan logsheet terdokumentasi.",
            "Harga mengikuti konfigurasi BoM aktual proyek ini (basis TIWA_ACTUAL)." if not sdd else "Harga mengikuti basis standar SDD (mark-up material & labor).",
        ]
    return [
        "50% Down Payment Upfront, 30% Before Delivery (max 7 days), 20% Final Payment After Handover.",
        "Assembly: 4-6 weeks after down payment received; on-site installation and commissioning: 2-4 weeks.",
        f"Price validity: valid until {valid} (30 calendar days)." if valid else "Price validity: 30 calendar days.",
        "Delivery: SS316 / DUPLEX 2205 WATER PUMPS REQUIRE 6-8 WEEKS INDENT, PUMP STOCK NOT BINDING." if has_ss316
        else "Delivery time follows confirmed BoM availability; stock is not binding before down payment.",
        "Excludes civil works such as the RO room, foundation, piping from the water source to the RO unit, and distribution to the building.",
        "Excludes consumables (cartridge filters, chemicals) and electrical supply beyond the control panel.",
        "Prices are in Rupiah and INCLUDE 11% VAT (PPN)." if project.include_ppn else "Prices are in Rupiah and EXCLUDE 11% VAT (PPN).",
        "One (1) year system warranty including membranes, excluding consumables, subject to operation per SOP with documented logsheets.",
        "Pricing reflects this project's actual BoM configuration (TIWA_ACTUAL basis)." if not sdd else "Pricing follows the SDD standard basis (material & labour mark-up).",
    ]


def _instrumentation_bullets(project: Project, lang: str) -> list[str]:
    mods = project.active_modules_json or {}
    active = [i for i in (project.bom_items or []) if i.is_active]
    names = " ".join((i.item_name or "").lower() for i in active)
    cats = {i.category_code for i in active}
    bullets: list[str] = []

    def add(cond: bool, id_txt: str, en_txt: str) -> None:
        if cond:
            bullets.append(id_txt if lang == "id" else en_txt)

    add("pressure switch" in names or "pressure gauge" in names or "15_INSTRUMENT_VALVE" in cats,
        "Pressure Switch & Pressure Gauge untuk proteksi dan monitoring tekanan sistem.",
        "Pressure switch & pressure gauges for system pressure protection and monitoring.")
    add("tds" in names, "In-line TDS Monitor untuk memantau kualitas air permeat secara real-time.",
        "In-line TDS monitor for real-time permeate water quality tracking.")
    add("flow meter" in names, "Flow Meter permeat & konsentrat untuk verifikasi kapasitas dan recovery desain.",
        "Permeate & concentrate flow meters to verify design capacity and recovery.")
    add("motorized" in names or "plc" in names or "panel" in names,
        "PLC Siemens LOGO! & VFD dengan automatic flushing dan proteksi fault.",
        "Siemens LOGO! PLC & VFD with automatic flushing and fault protection.")
    add(bool(mods.get("antiscalant_dosing")), "Antiscalant Dosing untuk mencegah scaling membran RO.",
        "Antiscalant dosing to prevent RO membrane scaling.")
    add(bool(mods.get("uv_sterilizer")), "UV Sterilizer untuk polisasi mikrobiologi produk air.",
        "UV sterilizer for product water microbiological polishing.")
    add(bool(mods.get("ozone_generator")), "Ozone Generator untuk sanitasi produk air.",
        "Ozone generator for product water sanitation.")
    add(bool((project.field_notes_json or {}).get("include_distribution_system")),
        "Sistem distribusi (Jockey Pump, UV & Chlorine Dosing) ke gedung klien.",
        "Distribution system (jockey pumps, UV & chlorine dosing) to the client building.")
    return bullets or [_COPY[lang]["pfd_fallback"]]


def get_localized_copy(project: Project, lang: str = "id") -> dict[str, Any]:
    copy = _COPY["en" if lang == "en" else "id"]
    summary = calculate_project_summary(project)
    return {
        "lang": lang,
        "quotation": {
            "banner": copy["banner"],
            "meta_labels": {"proposal_no": copy["proposal_no"], "client": copy["client"],
                            "attn": copy["attn"], "date": copy["date"]},
            "table_headers": ["No", "Description", "Price", "Qty", "Unit", "Total"],
            "intro": copy["intro"].format(client_name=project.client_name),
            "note_heading": copy["note_heading"], "excluded_heading": copy["excluded"],
            "terms": _quotation_terms(project, summary, lang),
            "include_ppn": bool(project.include_ppn), "pricing_mode": project.pricing_mode,
            "valid_until": str(summary.get("valid_until") or "")[:10],
        },
        "boq": {"title": copy["boq_title"], "headers": ["No", "Description", "Price (Rp)", "Qty", "Unit", "Total (Rp)"],
                "total": copy["total"], "vat": copy["vat"], "grand_total": copy["grand_total"], "excluded": copy["excluded"]},
        "pfd": {"intro": [copy["pfd_intro1"], copy["pfd_intro2"]], "caption": copy["pfd_caption"],
                "features_title": copy["pfd_features_title"], "features": _instrumentation_bullets(project, lang)},
        "overview": {"title": copy["overview_title"], "text": copy["overview_text"]},
        "warranty": {
            "banner": copy["warranty_banner"], "w21_title": copy["w21_title"],
            "parts_head": copy["parts_head"], "parts_body": copy["parts_body"],
            "system_head": copy["system_head"], "system_body": [copy["system_body1"], copy["system_body2"]],
            "membrane_head": copy["membrane_head"], "membrane_body": copy["membrane_body"],
            "membrane_sub": [copy["membrane_sub1"], copy["membrane_sub2"]],
            "log_body": copy["log_body"], "shutdown_body": copy["shutdown_body"],
            "w22_title": copy["w22_title"], "w22_body": copy["w22_body"],
            "w23_title": copy["w23_title"], "w23_body": copy["w23_body"],
            "w24_title": copy["w24_title"], "client_responsibilities": copy["client_responsibilities"],
        },
    }
