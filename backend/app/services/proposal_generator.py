from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.config import ASSETS_MEDIA_DIR, EXPORTS_DIR, UPLOADS_DIR
from app.constants import COMPANY_INFO, DEFAULT_CLIENT_RESPONSIBILITIES
from app.models import Project, ProjectBomItem
from app.services.calculator import calculate_project_summary
from app.services.pfd_composer import render_pfd_png


def _fmt_rp(val: float) -> str:
    return f"Rp {round(val):,}".replace(",", ",")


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
        for i in project.bom_items
    )


def _extract_spec_cards(project: Project, summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Build dynamic equipment specification cards derived strictly from active BoM items & projection."""
    mods = project.active_modules_json or {}
    proj = project.projection_params_json or {}
    field = project.field_notes_json or {}
    active_items = [i for i in project.bom_items if i.is_active]

    def find_bom(cat: str, kw: str = "") -> ProjectBomItem | None:
        for it in active_items:
            if it.category_code == cat and (not kw or kw.lower() in it.item_name.lower()):
                return it
        return None

    feed_flow = proj.get("feed_flow_m3h") or round(project.capacity_m3_day / 12.0, 2)
    feed_pump = find_bom("10_POMPA_MOTOR", "feed") or find_bom("10_POMPA_MOTOR", "chlf")
    hpp_pump = find_bom("10_POMPA_MOTOR", "hpp") or find_bom("10_POMPA_MOTOR", "cdmf") or find_bom("10_POMPA_MOTOR", "cdlf")

    cards: list[dict[str, Any]] = []

    # 1.1 Feed Pump
    fp_mat = "Duplex 2205" if (feed_pump and "duplex" in feed_pump.item_name.lower()) else (
        "SS316" if (feed_pump and "316" in feed_pump.item_name) else "SS304"
    )
    fp_kw = feed_pump.power_kw if (feed_pump and feed_pump.power_kw > 0) else 2.2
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
                ("Power", f"{fp_kw} kW / {'3ph x 380V' if fp_kw >= 3 else '1ph x 220V'}, 50Hz"),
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
        cards.append(
            {
                "num": f"1.{sec_idx}",
                "title": "CARTRIDGE FILTER",
                "desc": "Cartridge Filters capture fine suspended solids before the RO membranes using corrosion-free UPVC/PP housing.",
                "specs": [
                    ("Quantity", "1 set (5 Micron & 1 Micron)"),
                    ("Capacity", f"{feed_flow} m3 / jam"),
                    ("Cartridge Size", '40"' if project.capacity_m3_day >= 20 else '20" Big Blue'),
                ],
                "image": "cartridge_filter.png",
            }
        )
        sec_idx += 1

    # RO MODULE
    hpp_mat = "SS316" if (hpp_pump and "316" in hpp_pump.item_name) else "SS304"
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
                ("Electrical", "380V/3ph/50Hz" if field.get("power_supply") == "3ph_380v" else "220V/1ph/50Hz"),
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


def _set_cell_bg(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _add_tiwa_docx_header(section) -> None:
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    logo_path = _resolve_media("tiwa_logo.jpeg")
    tbl = header.add_table(rows=1, cols=2, width=Inches(6.8))
    tbl.autofit = False
    c0, c1 = tbl.rows[0].cells
    c0.width = Inches(2.1)
    c1.width = Inches(4.7)
    if logo_path:
        r0 = c0.paragraphs[0].add_run()
        r0.add_picture(str(logo_path), width=Inches(1.85))
    p1 = c1.paragraphs[0]
    r_title = p1.add_run(f"{COMPANY_INFO['name']}\n")
    r_title.bold = True
    r_title.font.size = Pt(13)
    r_title.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    r_sub = p1.add_run(
        f"{COMPANY_INFO['address']}\n"
        f"Telp: {COMPANY_INFO['phone']} | Mobile: {COMPANY_INFO['mobile']}\n"
        f"Email: {COMPANY_INFO['email']} | Website: {COMPANY_INFO['website']}"
    )
    r_sub.font.size = Pt(8.5)
    r_sub.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)


def generate_proposal_docx(project: Project, out_path: Path | None = None) -> Path:
    """Generate official TiWA BIOWATER™ client proposal (.docx)."""
    summary = calculate_project_summary(project)
    pfd_png = render_pfd_png(project)
    cards = _extract_spec_cards(project, summary)
    proj = project.projection_params_json or {}
    lab = project.lab_params_json or {}
    field = project.field_notes_json or {}
    narr = project.narrative_json or {}

    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Inches(1.0)
    sec.bottom_margin = Inches(0.7)
    sec.left_margin = Inches(0.75)
    sec.right_margin = Inches(0.75)
    _add_tiwa_docx_header(sec)

    # Page 1: Cover
    doc.add_paragraph("\n\n")
    p_cov = doc.add_paragraph()
    p_cov.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sys_full = "SEA WATER REVERSE OSMOSIS" if project.system_type == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"
    for line in [
        "PROPOSAL :",
        f"BIOWATER™ {project.capacity_m3_day:.0f} M3/DAY",
        sys_full,
        f"{project.raw_tds_ppm:.0f} PPM",
    ]:
        r = p_cov.add_run(line + "\n")
        r.bold = True
        r.font.size = Pt(18)
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    doc.add_paragraph("\n\n")
    meta_tbl = doc.add_table(rows=4, cols=2)
    meta_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (k, v) in enumerate([
        ("PROPOSAL NO.", f": {project.proposal_no}"),
        ("CLIENT", f": {project.client_name}"),
        ("ATTN.", f": {project.attn_name}"),
        ("DATE", f": {project.project_date}"),
    ]):
        row = meta_tbl.rows[idx]
        row.cells[0].text = k
        row.cells[1].text = v
    doc.add_page_break()

    # Page 2: Advantages
    h = doc.add_heading("ADVANTAGES OF OUR SYSTEM", level=1)
    h.runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
    adv_points = [
        f"1. Engineered for raw water feed quality up to {project.raw_tds_ppm:.0f} ppm TDS. {narr.get('advantages_summary', '')}",
        "2. Product Water Quality engineered to meet client design targets (Permeate monitoring included).",
        "3. Automatic Flushing controlled by PLC to avoid human error and protect membrane elements.",
        "4. Custom Engineered, Assembled, & Tested by PT Tirtamakmur Wisesa Abadi (TiWA) in Indonesia with local spareparts & service support.",
        "5. 1 Year System Warranty (excluding Consumables such as Cartridge Filters and Chemicals).",
    ]
    for pt_txt in adv_points:
        p = doc.add_paragraph(pt_txt)
        p.paragraph_format.space_after = Pt(8)
    if narr.get("treatment_justification"):
        p_j = doc.add_paragraph()
        rj = p_j.add_run("Engineering Justification: " + str(narr["treatment_justification"]))
        rj.italic = True
    doc.add_page_break()

    # Page 3: Lab Water Test
    doc.add_heading("LAB WATER TEST PROVIDED:", level=1)
    lab_img = _resolve_media(lab.get("lab_image_path")) or _resolve_media("sample_lab_finns.png")
    if lab_img:
        doc.add_picture(str(lab_img), width=Inches(6.2))
    doc.add_paragraph("As parameters for the RO system detailed in this price quotation, this document will be used as the reference for Feed water quality.")
    doc.add_page_break()

    # Page 4: Quotation (Commercial Lump-Sum Table)
    doc.add_heading("QUOTATION", level=1)
    q_rows: list[tuple[str, str, str, str, str]] = [
        (
            "1",
            f"BIOWATER {project.capacity_m3_day:.0f} M3/DAY {project.raw_tds_ppm:.0f} ppm {sys_full}\nSTOCK IS NOT BINDING WITHOUT DOWN PAYMENT",
            _fmt_rp(summary["ro_unit_selling_price"]),
            "1 Lot",
            _fmt_rp(summary["ro_unit_selling_price"]),
        )
    ]
    item_no = 2
    if summary.get("ro_installation_selling_price", 0) > 0:
        q_rows.append((str(item_no), "INSTALLATION COST (RO SYSTEM)", _fmt_rp(summary["ro_installation_selling_price"]), "1 Lot", _fmt_rp(summary["ro_installation_selling_price"])))
        item_no += 1
    if summary.get("include_distribution_system"):
        q_rows.append((str(item_no), "DISTRIBUTION SYSTEM WITH UV & CHLORINE DOSING", _fmt_rp(summary["dist_selling_price"]), "1 Lot", _fmt_rp(summary["dist_selling_price"])))
        item_no += 1
        if summary.get("dist_installation_selling_price", 0) > 0:
            q_rows.append((str(item_no), "INSTALLATION COST (DISTRIBUTION SYSTEM)", _fmt_rp(summary["dist_installation_selling_price"]), "1 Lot", _fmt_rp(summary["dist_installation_selling_price"])))
            item_no += 1
    q_rows.extend([
        (str(item_no), "TRANSPORTATION AND ACCOMMODATION COST FOR MACHINE UNIT AND TECHNICIANS", "INCLUDED", "1 Lot", "INCLUDED"),
        (str(item_no + 1), "CIVIL WORKS SUCH AS RO ROOM, PIPING FROM WATER SOURCE TO RO, & DISTRIBUTION TO BUILDING", "BY CLIENT", "1 Lot", "BY CLIENT"),
        (str(item_no + 2), "1 YEAR SYSTEM WARRANTY INCLUDING MEMBRANE EXCEPT CONSUMABLES", "INCLUDED", "1 Lot", "INCLUDED"),
    ])

    qt = doc.add_table(rows=1 + len(q_rows) + 3, cols=5)
    qt.style = "Table Grid"
    headers = ["No", "Description", "Price", "Qty", "Total"]
    for ci, htxt in enumerate(headers):
        cell = qt.rows[0].cells[ci]
        cell.text = htxt
        _set_cell_bg(cell, "1E3A8A")
        for r in cell.paragraphs[0].runs:
            r.bold = True
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for r_i, row_data in enumerate(q_rows, 1):
        for c_i, val in enumerate(row_data):
            qt.rows[r_i].cells[c_i].text = val
            _set_cell_bg(qt.rows[r_i].cells[c_i], "E0F2FE" if r_i % 2 == 1 else "FFFFFF")

    foot_rows = [
        ("Total", _fmt_rp(summary["subtotal_excl_ppn"])),
        ("PPN 11%", _fmt_rp(summary["ppn_11_amount"]) if project.include_ppn else "EXCLUDED"),
        ("Grand Total", _fmt_rp(summary["grand_total_incl_ppn"])),
    ]
    for f_off, (lbl, val) in enumerate(foot_rows):
        rr = qt.rows[1 + len(q_rows) + f_off]
        rr.cells[1].text = lbl
        rr.cells[4].text = val
        for c in rr.cells:
            _set_cell_bg(c, "BFDBFE")
            for r in c.paragraphs[0].runs:
                r.bold = True

    valid_until_str = summary.get("valid_until", "")[:10] or "30 days from date of proposal"
    doc.add_paragraph("\nNote:")
    notes_list = [
        "• 50% Down Payment Upfront, 30% Before Delivery (Max 7 days), 20% Final Payment After Handover.",
        "• Assembly: 4-6 Weeks from receiving down payment, On Site Installation 2-4 Weeks.",
        f"• Price validity: Valid until {valid_until_str} (30 calendar days).",
    ]
    if _has_ss316_pump(project):
        notes_list.insert(2, "• Delivery: SS316 / Duplex 2205 WATER PUMPS REQUIRE 6-8 WEEKS INDENT, PUMP STOCK NOT BINDING.")
    for nl in notes_list:
        doc.add_paragraph(nl)
    doc.add_page_break()

    # Page 5: Process Flow Diagram
    doc.add_heading("PROCESS FLOW DIAGRAM", level=1)
    doc.add_picture(str(pfd_png), width=Inches(6.6))
    doc.add_paragraph("Features:\n1. Low Pressure Protector Switch.\n2. In-line TDS Monitor.\n3. Permeate & Concentrate Flow Meters.\n4. Pressure Relief / Safety Valve.")
    doc.add_page_break()

    # Page 6: Design Basis
    doc.add_heading("SYSTEM CONFIGURATION AND DESIGN BASIS", level=1)
    src_tbl = doc.add_table(rows=8, cols=3)
    src_tbl.style = "Table Grid"
    src_rows = [
        ("Parameter", "Unit", "Value"),
        ("Feed Flow", "m3/jam", f"{proj.get('feed_flow_m3h', 8.0)}"),
        ("Raw Water TDS", "ppm", f"< {project.raw_tds_ppm:.0f}"),
        ("Feed Water Turbidity", "NTU", f"{lab.get('turbidity_ntu') if lab.get('turbidity_ntu') is not None else '< 1'}"),
        ("pH Range", "-", f"{lab.get('ph') if lab.get('ph') is not None else '6.5 - 8.5'}"),
        ("Product Flow", "m3/jam", f"{proj.get('product_flow_m3h', round(project.capacity_m3_day / 24.0, 2))}"),
        ("Product Water TDS", "ppm", f"< 300 (WAVE Calc: {proj.get('permeate_tds_ppm', 20)} ppm)"),
        ("Specific Energy (SEC)", "kWh/m3", f"{summary.get('sec_kwh_m3', 0.0):.2f} kWh/m3 permeate"),
    ]
    for r_i, (p_n, u_n, v_n) in enumerate(src_rows):
        for c_i, txt in enumerate((p_n, u_n, v_n)):
            src_tbl.rows[r_i].cells[c_i].text = txt
            if r_i == 0:
                _set_cell_bg(src_tbl.rows[r_i].cells[c_i], "FACC15")

    doc.add_heading("1. RO SISTEM : COMPONENT SPECIFICATIONS", level=1)
    for card in cards:
        ct = doc.add_table(rows=1, cols=2)
        c_left, c_right = ct.rows[0].cells
        c_left.width = Inches(4.5)
        c_right.width = Inches(2.1)
        p_card = c_left.paragraphs[0]
        r_h = p_card.add_run(f"{card['num']}  {card['title']}\n")
        r_h.bold = True
        r_h.font.size = Pt(11)
        if card["desc"]:
            p_card.add_run(card["desc"] + "\n").font.size = Pt(9.5)
        for sk, sv in card["specs"]:
            r_line = p_card.add_run(f"{sk}: {sv}\n")
            r_line.font.size = Pt(9.5)
        img_p = _resolve_media(card.get("image"))
        if img_p:
            try:
                c_right.paragraphs[0].add_run().add_picture(str(img_p), width=Inches(1.8))
            except Exception:
                pass
        doc.add_paragraph("")

    doc.add_paragraph(
        f"POWER REQUIRED FOR RO SYSTEM: Total Connected = {summary['ro_main_pump_kw']:.2f} kW "
        f"| Est. SEC = {summary.get('sec_kwh_m3', 0.0):.2f} kWh/m3 "
        f"(Total System incl. Distribution = {summary['total_power_kw']:.2f} kW)"
    )
    doc.add_page_break()

    # Final Page: Warranty & Client Responsibility
    doc.add_heading("2. WARRANTY & CLIENT RESPONSIBILITY", level=1)
    doc.add_paragraph("2.1 Warranty: 1 Year warranty valid for Equipment and Components as long as SOP is followed, excluding consumables (Cartridge filters & Chemicals).")
    doc.add_paragraph("2.2 Commissioning & Training: Up to 1 Day commissioning and operator training + Manual Book.")
    doc.add_paragraph("2.3 Client Responsibilities:")
    for idx, cr in enumerate(DEFAULT_CLIENT_RESPONSIBILITIES, 1):
        doc.add_paragraph(f"{idx}. {cr}")

    doc.add_paragraph("\nDengan Hormat,\nPT Tirtamakmur Wisesa Abadi")
    if project.status == "APPROVED":
        sig_p = _resolve_media("signature_boen_welly.png")
        if sig_p:
            doc.add_picture(str(sig_p), width=Inches(1.5))
    else:
        doc.add_paragraph("[DRAFT — PENDING DIRECTOR APPROVAL / SIGNATURE WITHHELD]")
    doc.add_paragraph(f"{COMPANY_INFO['director_name']}\n{COMPANY_INFO['director_title']}")

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"Proposal_BIOWATER_{safe_no}.docx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def _draw_pdf_header(canvas, doc) -> None:
    canvas.saveState()
    w, h = A4
    logo_path = _resolve_media("tiwa_logo.jpeg")
    if logo_path:
        try:
            canvas.drawImage(str(logo_path), 18 * mm, h - 24 * mm, width=48 * mm, height=15 * mm, preserveAspectRatio=True, mask="auto")
        except Exception:
            pass
    canvas.setFillColor(colors.HexColor("#1e3a8a"))
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(70 * mm, h - 13 * mm, COMPANY_INFO["name"])
    canvas.setFont("Helvetica", 8)
    canvas.drawString(70 * mm, h - 17 * mm, COMPANY_INFO["address"])
    canvas.drawString(70 * mm, h - 20.5 * mm, f"Telp: {COMPANY_INFO['phone']}   Mobile: {COMPANY_INFO['mobile']}")
    canvas.drawString(70 * mm, h - 24 * mm, f"Email: {COMPANY_INFO['email']}   Website: {COMPANY_INFO['website']}")
    canvas.setStrokeColor(colors.HexColor("#1e3a8a"))
    canvas.setLineWidth(1.5)
    canvas.line(18 * mm, h - 26.5 * mm, w - 18 * mm, h - 26.5 * mm)
    canvas.restoreState()


def generate_proposal_pdf(project: Project, out_path: Path | None = None) -> Path:
    """Generate official TiWA BIOWATER™ client proposal (.pdf) using ReportLab natively."""
    summary = calculate_project_summary(project)
    pfd_png = render_pfd_png(project)
    cards = _extract_spec_cards(project, summary)
    proj = project.projection_params_json or {}
    lab = project.lab_params_json or {}
    field = project.field_notes_json or {}
    narr = project.narrative_json or {}

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"Proposal_BIOWATER_{safe_no}.pdf"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        topMargin=32 * mm,
        bottomMargin=16 * mm,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
    )

    styles = getSampleStyleSheet()
    st_cover = ParagraphStyle("Cover", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=18, leading=24, alignment=1, textColor=colors.HexColor("#0f172a"))
    st_banner = ParagraphStyle("Banner", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=colors.HexColor("#0f172a"), alignment=1)
    st_h2 = ParagraphStyle("H2", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=colors.HexColor("#1e3a8a"), spaceAfter=4)
    st_body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=colors.HexColor("#1e293b"))
    st_small = ParagraphStyle("Small", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=colors.HexColor("#334155"))

    story: list[Any] = []
    sys_full = "SEA WATER REVERSE OSMOSIS" if project.system_type == "SWRO" else "BRACKISH WATER REVERSE OSMOSIS"

    # Page 1: Cover
    story.append(Spacer(1, 3.2 * cm))
    story.append(Paragraph(f"PROPOSAL :<br/>BIOWATER™ {project.capacity_m3_day:.0f} M3/DAY<br/>{sys_full}<br/>{project.raw_tds_ppm:.0f} PPM", st_cover))
    story.append(Spacer(1, 3.0 * cm))
    cov_tbl = Table(
        [
            ["PROPOSAL NO.", f": {project.proposal_no}"],
            ["CLIENT", f": {project.client_name}"],
            ["ATTN.", f": {project.attn_name}"],
            ["DATE", f": {project.project_date}"],
        ],
        colWidths=[4.2 * cm, 11.0 * cm],
    )
    cov_tbl.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 11), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story.append(cov_tbl)
    story.append(PageBreak())

    # Page 2: Advantages
    banner = Table([[Paragraph("<u>ADVANTAGES OF OUR SYSTEM</u>", st_banner)]], colWidths=[17.4 * cm])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#facc15")), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(banner)
    story.append(Spacer(1, 0.5 * cm))
    adv_items = [
        f"<b>1. Engineered for Raw Water Feed Quality up to:</b><br/><font color='#dc2626'><b>{project.raw_tds_ppm:.0f} ppm TDS</b></font><br/>{narr.get('advantages_summary', '')}",
        "<b>2. Product Water Quality</b><br/>Engineered to meet client design targets with continuous in-line permeate TDS monitoring.",
        "<b>3. Automatic Flushing</b><br/>Uses PLC-controlled Automatic Flushing instead of manual flushing to prevent human error and protect membrane elements.",
        "<b>4. Custom Engineered, Assembled &amp; Tested in Indonesia</b><br/>Full engineering, panel integration, and local spareparts support by PT Tirtamakmur Wisesa Abadi.",
        "<b>5. Warranty</b><br/>1 year System warranty (excluding Consumables such as Cartridge Filters and Chemicals).",
    ]
    for a in adv_items:
        story.append(Paragraph(a, st_body))
        story.append(Spacer(1, 0.35 * cm))
    if narr.get("treatment_justification"):
        story.append(Spacer(1, 0.2 * cm))
        story.append(Paragraph(f"<i>Technical Basis: {narr['treatment_justification']}</i>", st_small))
    story.append(PageBreak())

    # Page 3: Lab Water Test
    story.append(Paragraph("<font color='#dc2626'><b>LAB WATER TEST PROVIDED:</b></font>", ParagraphStyle("LabTitle", parent=st_banner, fontSize=14)))
    story.append(Spacer(1, 0.4 * cm))
    lab_img = _resolve_media(lab.get("lab_image_path")) or _resolve_media("sample_lab_finns.png")
    if lab_img:
        story.append(RLImage(str(lab_img), width=14.8 * cm, height=18.5 * cm, kind="proportional"))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph("As parameters for the RO system detailed in this price quotation, this document will be used as the reference for Feed water quality.", st_body))
    story.append(PageBreak())

    # Page 4: Commercial Quotation Table
    q_data: list[list[Any]] = [
        [Paragraph("<b><font color='white'>QUOTATION</font></b>", st_banner), "", "", "", ""],
        [Paragraph("<b><font color='white'>No</font></b>", st_small), Paragraph("<b><font color='white'>Description</font></b>", st_small), Paragraph("<b><font color='white'>Price</font></b>", st_small), Paragraph("<b><font color='white'>Qty</font></b>", st_small), Paragraph("<b><font color='white'>Total</font></b>", st_small)],
        [
            "1",
            Paragraph(f"<b>BIOWATER {project.capacity_m3_day:.0f} M3/DAY {project.raw_tds_ppm:.0f} ppm<br/>{sys_full}</b><br/><font color='#dc2626'>STOCK IS NOT BINDING WITHOUT DOWN PAYMENT</font>", st_small),
            _fmt_rp(summary["ro_unit_selling_price"]),
            "1 Lot",
            _fmt_rp(summary["ro_unit_selling_price"]),
        ],
    ]
    no_i = 2
    if summary.get("ro_installation_selling_price", 0) > 0:
        q_data.append([str(no_i), Paragraph("<b>INSTALLATION COST (RO SYSTEM)</b>", st_small), _fmt_rp(summary["ro_installation_selling_price"]), "1 Lot", _fmt_rp(summary["ro_installation_selling_price"])])
        no_i += 1
    if summary.get("include_distribution_system"):
        q_data.append([str(no_i), Paragraph("<b>DISTRIBUTION SYSTEM WITH UV &amp; CHLORINE DOSING</b>", st_small), _fmt_rp(summary["dist_selling_price"]), "1 Lot", _fmt_rp(summary["dist_selling_price"])])
        no_i += 1
        if summary.get("dist_installation_selling_price", 0) > 0:
            q_data.append([str(no_i), Paragraph("<b>INSTALLATION COST (DISTRIBUTION SYSTEM)</b>", st_small), _fmt_rp(summary["dist_installation_selling_price"]), "1 Lot", _fmt_rp(summary["dist_installation_selling_price"])])
            no_i += 1
    q_data.extend([
        [str(no_i), Paragraph("TRANSPORTATION AND ACCOMMODATION COST FOR MACHINE UNIT AND TECHNICIANS", st_small), "INCLUDED", "1 Lot", "INCLUDED"],
        [str(no_i + 1), Paragraph("CIVIL WORKS SUCH AS RO ROOM, PIPING FROM SOURCE TO RO, &amp; STORAGE TO BUILDING", st_small), "BY CLIENT", "1 Lot", "BY CLIENT"],
        [str(no_i + 2), Paragraph("1 YEAR SYSTEM WARRANTY INCLUDING MEMBRANE EXCEPT CONSUMABLES", st_small), "INCLUDED", "1 Lot", "INCLUDED"],
        ["", "", "", Paragraph("<b>Total</b>", st_small), Paragraph(f"<b>{_fmt_rp(summary['subtotal_excl_ppn'])}</b>", st_small)],
        ["", "", "", Paragraph("<b>PPN 11%</b>", st_small), Paragraph(f"<b>{_fmt_rp(summary['ppn_11_amount']) if project.include_ppn else 'EXCLUDED'}</b>", st_small)],
        ["", "", "", Paragraph("<b>Grand Total</b>", st_small), Paragraph(f"<b>{_fmt_rp(summary['grand_total_incl_ppn'])}</b>", st_small)],
    ])
    qt = Table(q_data, colWidths=[1.0 * cm, 8.8 * cm, 2.8 * cm, 1.5 * cm, 3.3 * cm])
    qt.setStyle(TableStyle([
        ("SPAN", (0, 0), (4, 0)),
        ("BACKGROUND", (0, 0), (4, 1), colors.HexColor("#4775b3")),
        ("BACKGROUND", (0, 2), (4, -4), colors.HexColor("#dbeafe")),
        ("BACKGROUND", (0, -3), (4, -1), colors.HexColor("#bfdbfe")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 2), (4, -1), "RIGHT"),
        ("ALIGN", (3, 2), (3, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(qt)
    story.append(Spacer(1, 0.35 * cm))
    valid_until_str = summary.get("valid_until", "")[:10] or "30 days from proposal date"
    note_lines = [
        "<b>Note:</b>",
        "• 50% Down Payment Upfront, 30% Before Delivery (Max 7 days), 20% Final Payment After Handover.",
        "• Assembly: 4-6 Weeks from receiving down payment, On Site Installation 2-4 Weeks.",
        f"• Price validity: Valid until {valid_until_str} (30 calendar days).",
    ]
    if _has_ss316_pump(project):
        note_lines.insert(2, "• Delivery: SS316 / Duplex 2205 WATER PUMPS REQUIRE 6-8 WEEKS INDENT, PUMP STOCK NOT BINDING.")
    note_box = Table([[Paragraph("<br/>".join(note_lines), ParagraphStyle("N", parent=st_small, textColor=colors.white))]], colWidths=[17.4 * cm])
    note_box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#4775b3")), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))
    story.append(note_box)
    story.append(PageBreak())

    # Page 5: Process Flow Diagram
    pfd_ban = Table([[Paragraph("<u>PROCESS FLOW DIAGRAM</u>", st_banner)]], colWidths=[17.4 * cm])
    pfd_ban.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#facc15"))]))
    story.append(pfd_ban)
    story.append(Spacer(1, 0.3 * cm))
    story.append(RLImage(str(pfd_png), width=17.2 * cm, height=10.5 * cm, kind="proportional"))
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("<b>Features:</b><br/>1. Low Pressure Protector Switch to prevent dry-run damage.<br/>2. In-line TDS Monitor to track permeate quality in real time.<br/>3. Permeate &amp; Concentrate Flow meters to verify design recovery.<br/>4. Pressure Relief / Safety Valve protection on RO manifold.", st_body))
    story.append(PageBreak())

    # Page 6: Design Basis + Component Spec Cards
    spec_ban = Table([[Paragraph("<u>SYSTEM SPECIFICATION &amp; DESIGN BASIS</u>", st_banner)]], colWidths=[17.4 * cm])
    spec_ban.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#facc15"))]))
    story.append(spec_ban)
    story.append(Spacer(1, 0.3 * cm))

    basis_data = [
        ["Parameter", "Unit", "Design Basis"],
        ["Feed Flow", "m3/jam", f"{proj.get('feed_flow_m3h', 8.0)}"],
        ["Raw Water TDS", "ppm", f"< {project.raw_tds_ppm:.0f}"],
        ["Feed Water Turbidity", "NTU", f"{lab.get('turbidity_ntu') if lab.get('turbidity_ntu') is not None else '< 1'}"],
        ["pH Range", "-", f"{lab.get('ph') if lab.get('ph') is not None else '6.5 - 8.5'}"],
        ["Product Capacity", "m3/hari", f"{project.capacity_m3_day:.0f}"],
        ["Recovery", "%", f"{proj.get('recovery_pct', 50.0)}"],
        ["Product Flow", "m3/jam", f"{proj.get('product_flow_m3h', round(project.capacity_m3_day / 24.0, 2))}"],
        ["Product Water TDS", "ppm", f"< 300 (WAVE Calc: {proj.get('permeate_tds_ppm', 20)} ppm)"],
        ["Specific Energy (SEC)", "kWh/m3", f"{summary.get('sec_kwh_m3', 0.0):.2f} kWh/m3 permeate"],
    ]
    bt = Table(basis_data, colWidths=[6.5 * cm, 3.0 * cm, 7.9 * cm])
    bt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#facc15")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#64748b")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(bt)
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("1. RO SISTEM : COMPONENT SPECIFICATIONS", st_h2))

    for card in cards:
        spec_lines = [f"<b>{card['num']}  {card['title']}</b>"]
        if card["desc"]:
            spec_lines.append(card["desc"])
        for sk, sv in card["specs"]:
            spec_lines.append(f"<b>{sk}:</b> {sv}")
        left_p = Paragraph("<br/>".join(spec_lines), st_small)
        img_p = _resolve_media(card.get("image"))
        right_el: Any = ""
        if img_p:
            try:
                right_el = RLImage(str(img_p), width=4.0 * cm, height=2.8 * cm, kind="proportional")
            except Exception:
                right_el = ""
        ct = Table([[left_p, right_el]], colWidths=[12.6 * cm, 4.8 * cm])
        ct.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(ct)
        story.append(Spacer(1, 0.2 * cm))

    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(
        f"<b>POWER REQUIRED FOR RO SYSTEM:</b> Total Connected = {summary['ro_main_pump_kw']:.2f} kW "
        f"| Est. SEC = {summary.get('sec_kwh_m3', 0.0):.2f} kWh/m3 "
        f"(incl. Distribution if active = {summary['total_power_kw']:.2f} kW)",
        st_body,
    ))
    story.append(PageBreak())

    # Final Page: Warranty & Signature
    w_ban = Table([[Paragraph("<u>2. WARRANTY &amp; CLIENT RESPONSIBILITY</u>", st_banner)]], colWidths=[17.4 * cm])
    w_ban.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#facc15"))]))
    story.append(w_ban)
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("<b>2.1 Warranty:</b> 1 Year warranty valid for Equipment and Components as long as SOP is followed, excluding consumables (Cartridge filters and Chemicals).", st_body))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph("<b>2.2 Commissioning &amp; Training:</b> Up to 1 Day commissioning &amp; operator training including Manual Book.", st_body))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph("<b>2.3 Client Responsibilities:</b>", st_body))
    for idx, cr in enumerate(DEFAULT_CLIENT_RESPONSIBILITIES, 1):
        story.append(Paragraph(f"{idx}. {cr}", st_small))
    story.append(Spacer(1, 0.7 * cm))
    story.append(Paragraph(f"Dengan Hormat,<br/>{COMPANY_INFO['name']}", st_body))
    if project.status == "APPROVED":
        sig_p = _resolve_media("signature_boen_welly.png")
        if sig_p:
            story.append(RLImage(str(sig_p), width=3.5 * cm, height=1.8 * cm, kind="proportional"))
    else:
        story.append(Paragraph("<i>[DRAFT — PENDING DIRECTOR APPROVAL / SIGNATURE WITHHELD]</i>", st_small))
    story.append(Paragraph(f"<u><b>{COMPANY_INFO['director_name']}</b></u><br/>{COMPANY_INFO['director_title']}", st_body))

    doc.build(story, onFirstPage=_draw_pdf_header, onLaterPages=_draw_pdf_header)
    return out_path
