from __future__ import annotations

from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.config import BASE_DIR, EXPORTS_DIR
from app.constants import CATEGORY_ORDER_MAP
from app.models import Project, ProjectBomItem
from app.services.calculator import is_field_labor_item, is_workshop_labor_item


HPP_TEMPLATE_PATH = BASE_DIR / "assets" / "templates" / "Template_HPP_BoM_BWRO_Kosong.xlsx"

_BASE_CATEGORY_TO_BLOCK: dict[str, str] = {
    "01_SKID": "SKID & Frame Support",
    "02_PIPA_PVC": "Pipa & Fitting PVC (Low Pressure)",
    "03_PERMEATE_SS316": "Jalur Permeate (PPR PN16)",
    "04_INSTALASI_DISTRIBUSI": "Pipa High-Pressure (PPR/SS316)",
    "05_MATERIAL_PPR_HPP": "Pipa High-Pressure (PPR/SS316)",
    "06_PRODUCT_TANK": "Tangki Produk & Level Control",
    "07_KABEL_PANEL": "Panel Kontrol PLC & VFD",
    "08_HOUSING_CARTRIDGE": "Housing & Cartridge Filter",
    "09_MEMBRANE_HOUSING": "Membrane & Housing RO",
    "10_POMPA_MOTOR": "Pompa & Motor (Feed & HPP)",
    "11_FRP_MEDIA": "FRP Tank, Auto Valve & Media",
    "12_CHEMICAL_DOSING": "Chemical Dosing System",
    "13_CIP_SYSTEM": "CIP System (Cleaning-In-Place)",
    "14_UV_STERILIZER": "UV Sterilizer & Post-Treatment",
    "15_INSTRUMENT_VALVE": "Instrument, Valve & Gauge",
    "16_CAT_OZONE_LAIN_LABOR": "Cat Jotun & Transportasi",
}


def _resolve_block_name(item: ProjectBomItem, permeate_label: str) -> str:
    if item.category_code == "03_PERMEATE_SS316":
        return permeate_label
    if item.category_code == "16_CAT_OZONE_LAIN_LABOR":
        if is_workshop_labor_item(item) or is_field_labor_item(item):
            return "Tenaga Kerja (Workshop & Lapangan)"
        return "Cat Jotun & Transportasi"
    return _BASE_CATEGORY_TO_BLOCK.get(item.category_code, "Cat Jotun & Transportasi")


def _resolve_cost_type(item: ProjectBomItem) -> str:
    if is_workshop_labor_item(item):
        return "Tenaga Kerja - Workshop"
    if is_field_labor_item(item):
        return "Tenaga Kerja - Lapangan"
    return "Material"


def _populate_bom_sheet(
    ws,
    items: list[ProjectBomItem],
    *,
    permeate_label: str,
) -> int:
    """Populate a template BoM sheet, dynamically extending past row 104 when items > 100.

    Returns the final populated template range end row (>= 104).
    """
    sorted_items = sorted(
        (i for i in items if i.is_active),
        key=lambda x: (CATEGORY_ORDER_MAP.get(x.category_code, 99), x.sort_order),
    )
    font_link = Font(name="Calibri", size=10, color="0369A1", underline="single")

    total_count = len(sorted_items)
    last_row = 104
    if total_count > 100:
        extra = total_count - 100
        ws.insert_rows(105, amount=extra)
        last_row = 104 + extra
        src_height = ws.row_dimensions[104].height
        for r in range(105, last_row + 1):
            if src_height is not None:
                ws.row_dimensions[r].height = src_height
            for c in range(1, 9):
                src = ws.cell(104, c)
                dst = ws.cell(r, c)
                if src.has_style:
                    dst.font = copy(src.font)
                    dst.fill = copy(src.fill)
                    dst.border = copy(src.border)
                    dst.alignment = copy(src.alignment)
                    dst.number_format = src.number_format
            ws.cell(r, 1, f'=IF(D{r}="","",ROW()-4)')
            ws.cell(r, 7, f'=IF(OR(E{r}="",F{r}=""),"",E{r}*F{r})')

        total_row = last_row + 1
        ws.cell(total_row, 6, f"=SUM(F5:F{last_row})")
        ws.cell(total_row, 7, f"=SUM(G5:G{last_row})")

        for dv in ws.data_validations.dataValidation:
            sq = str(dv.sqref)
            if "104" in sq:
                dv.sqref = sq.replace("104", str(last_row))

    for idx, it in enumerate(sorted_items):
        row = 5 + idx
        ws.cell(row, 2, _resolve_block_name(it, permeate_label))
        ws.cell(row, 3, _resolve_cost_type(it))
        ws.cell(row, 4, it.item_name)
        ws.cell(row, 5, float(it.unit_cost) + float(it.shipping_cost))
        c_qty = ws.cell(row, 6, float(it.qty))
        c_qty.number_format = "#,##0.##"

        note = it.source_url or it.specs_note or it.price_status or ""
        c_note = ws.cell(row, 8, note)
        if it.source_url and it.source_url.startswith("http"):
            c_note.hyperlink = it.source_url
            c_note.font = font_link

    return last_row


def _append_distribution_summary(ws_summary, project: Project, dist_last_row: int = 104) -> None:
    """Add Distribution System summary block below row 35 on Ringkasan & HPP when active."""
    font_sec = Font(name="Calibri", size=11, bold=True, color="1E3A8A")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_norm = Font(name="Calibri", size=10, color="0F172A")
    fill_hdr = PatternFill("solid", fgColor="E2E8F0")
    fill_tot = PatternFill("solid", fgColor="DBEAFE")
    rp_fmt = '"Rp "#,##0'

    r0 = 41
    ws_summary.cell(r0, 1, "III").font = font_sec
    ws_summary.cell(r0, 2, "RINGKASAN SISTEM DISTRIBUSI (SHEET 'Distribusi')").font = font_sec
    for c in range(1, 5):
        ws_summary.cell(r0, c).fill = fill_hdr

    r_mat = r0 + 1
    r_ws = r0 + 2
    r_fld = r0 + 3
    r_hpp = r0 + 4
    r_sell = r0 + 5
    r_grand = r0 + 6

    ws_summary.cell(r_mat, 2, "Modal Material Distribusi").font = font_norm
    ws_summary.cell(r_mat, 3, f'=SUMIF(Distribusi!$C$5:$C${dist_last_row},"Material",Distribusi!$G$5:$G${dist_last_row})').number_format = rp_fmt

    ws_summary.cell(r_ws, 2, "Tenaga Kerja Distribusi — Workshop").font = font_norm
    ws_summary.cell(r_ws, 3, f'=SUMIF(Distribusi!$C$5:$C${dist_last_row},"Tenaga Kerja - Workshop",Distribusi!$G$5:$G${dist_last_row})').number_format = rp_fmt

    ws_summary.cell(r_fld, 2, "Tenaga Kerja Distribusi — Lapangan").font = font_norm
    ws_summary.cell(r_fld, 3, f'=SUMIF(Distribusi!$C$5:$C${dist_last_row},"Tenaga Kerja - Lapangan",Distribusi!$G$5:$G${dist_last_row})').number_format = rp_fmt

    ws_summary.cell(r_hpp, 2, "Total HPP Distribusi").font = font_bold
    ws_summary.cell(r_hpp, 3, f"=SUM(C{r_mat}:C{r_fld})").number_format = rp_fmt
    ws_summary.cell(r_hpp, 3).font = font_bold

    if project.pricing_mode == "SDD_STANDARD":
        m_lab = float(project.markup_labor or 2.0)
        ws_summary.cell(r_sell, 2, f"Total Penawaran Distribusi (Mat*Markup + Lab*{m_lab})").font = font_bold
        ws_summary.cell(r_sell, 3, f"=(C{r_mat}*$C$7)+((C{r_ws}+C{r_fld})*{m_lab})").number_format = rp_fmt
    else:
        ws_summary.cell(r_sell, 2, "Total Penawaran Distribusi (Mat*Markup + Workshop + Lapangan)").font = font_bold
        ws_summary.cell(r_sell, 3, f"=(C{r_mat}*$C$7)+C{r_ws}+C{r_fld}").number_format = rp_fmt
    ws_summary.cell(r_sell, 3).font = font_bold

    ws_summary.cell(r_grand, 2, "GRAND TOTAL (RO + DISTRIBUSI, Excl. PPN)").font = font_sec
    ws_summary.cell(r_grand, 3, f"=C17+C{r_sell}").number_format = rp_fmt
    ws_summary.cell(r_grand, 3).font = font_sec
    for c in range(1, 5):
        ws_summary.cell(r_grand, c).fill = fill_tot

    ppn_rate = 0.11 if getattr(project, "include_ppn", True) else 0.0
    r_ppn_all = r_grand + 1
    r_incl_all = r_grand + 2
    ws_summary.cell(r_ppn_all, 2, "PPN 11% Gabungan (RO + Distribusi)" if ppn_rate > 0 else "PPN Gabungan (Excluded / 0%)").font = font_bold
    ws_summary.cell(r_ppn_all, 3, f"=ROUND(C{r_grand}*{ppn_rate},0)").number_format = rp_fmt
    ws_summary.cell(r_ppn_all, 3).font = font_bold

    ws_summary.cell(r_incl_all, 2, "GRAND TOTAL PENAWARAN (RO + DISTRIBUSI, Incl. PPN 11%)" if ppn_rate > 0 else "GRAND TOTAL PENAWARAN (RO + DISTRIBUSI, Excl. PPN)").font = font_sec
    ws_summary.cell(r_incl_all, 3, f"=C{r_grand}+C{r_ppn_all}").number_format = rp_fmt
    ws_summary.cell(r_incl_all, 3).font = font_sec
    for c in range(1, 5):
        ws_summary.cell(r_incl_all, c).fill = fill_tot


def generate_hpp_excel(project: Project, out_path: Path | None = None) -> Path:
    """Export internal HPP & BoM workbook (.xlsx) using the standardized TiWA template."""
    wb = openpyxl.load_workbook(HPP_TEMPLATE_PATH)
    ws_summary = wb["Ringkasan & HPP"]
    ws_ro = wb["Rekap RO Utama"]

    # Tambahkan Blok O (Product Tank) & Blok P (UV Sterilizer) pada baris 35-36 dengan menggeser TOTAL HPP ke baris 37
    ws_summary.insert_rows(35, amount=2)
    for new_r, code_lbl, blk_lbl in (
        (35, "O", "Tangki Produk & Level Control"),
        (36, "P", "UV Sterilizer & Post-Treatment"),
    ):
        for col_i in range(1, 5):
            src_c = ws_summary.cell(34, col_i)
            dst_c = ws_summary.cell(new_r, col_i)
            if src_c.has_style:
                dst_c.font = copy(src_c.font)
                dst_c.fill = copy(src_c.fill)
                dst_c.border = copy(src_c.border)
                dst_c.alignment = copy(src_c.alignment)
                dst_c.number_format = src_c.number_format
        ws_summary.cell(new_r, 1, code_lbl)
        ws_summary.cell(new_r, 2, blk_lbl)
        ws_summary.cell(new_r, 3, f"=SUMIF('Rekap RO Utama'!$B$5:$B$104,B{new_r},'Rekap RO Utama'!$G$5:$G$104)")
        ws_summary.cell(new_r, 4, f"=IF($C$37=0,0,C{new_r}/$C$37)")

    for blk_r in range(21, 35):
        ws_summary.cell(blk_r, 4, f"=IF($C$37=0,0,C{blk_r}/$C$37)")
    ws_summary.cell(37, 2, "TOTAL HPP (16 BLOK)")
    ws_summary.cell(37, 3, "=SUM(C21:C36)")
    ws_summary.cell(37, 4, "=SUM(D21:D36)")

    rp_fmt = '"Rp "#,##0'
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    ppn_rate = 0.11 if getattr(project, "include_ppn", True) else 0.0
    ws_summary.cell(38, 2, "PPN 11%" if ppn_rate > 0 else "PPN (Excluded / 0%)").font = font_bold
    ws_summary.cell(38, 3, f"=ROUND(C17*{ppn_rate},0)").number_format = rp_fmt
    ws_summary.cell(38, 3).font = font_bold
    ws_summary.cell(39, 2, "GRAND TOTAL PENAWARAN (Incl. PPN 11%)" if ppn_rate > 0 else "GRAND TOTAL PENAWARAN (Excl. PPN)").font = font_bold
    ws_summary.cell(39, 3, "=C17+C38").number_format = rp_fmt
    ws_summary.cell(39, 3).font = font_bold

    for dv in ws_ro.data_validations.dataValidation:
        if dv.formula1 and "$B$21:$B$34" in dv.formula1:
            dv.formula1 = dv.formula1.replace("$B$21:$B$34", "$B$21:$B$36")

    sys_type = (project.system_type or "BWRO").upper()
    if sys_type != "BWRO":
        for ws_t in (ws_summary, ws_ro):
            if isinstance(ws_t["A1"].value, str):
                ws_t["A1"].value = ws_t["A1"].value.replace("SISTEM BWRO", f"SISTEM {sys_type}")

    # Populate Named Range input cells on 'Ringkasan & HPP'
    ws_summary["C5"] = project.client_name
    ws_summary["C6"] = project.proposal_no
    m_mat = float(project.markup_material or 1.8)
    m_lab = float(project.markup_labor or 2.0)
    ws_summary["C7"] = m_mat

    ro_items = [i for i in project.bom_items if i.section_type == "RO_MAIN"]
    uses_ss316_perm = any(
        i.is_active and i.category_code == "03_PERMEATE_SS316" and "ss316" in (i.item_name or "").lower()
        for i in ro_items
    )
    permeate_label = "Jalur Permeate (SS316)" if uses_ss316_perm else "Jalur Permeate (PPR PN16)"
    ws_summary["B23"] = permeate_label

    if project.pricing_mode == "SDD_STANDARD":
        ws_summary["B15"] = f"Harga Jual Lump-Sum (Mat*{m_mat} + Lab*{m_lab})"
        ws_summary["C15"] = f"=(C11*$C$7)+((C12+C13)*{m_lab})"
        ws_summary["B16"] = "Instalasi (Included in Lump-Sum)"
        ws_summary["C16"] = 0

    include_dist = bool((project.field_notes_json or {}).get("include_distribution_system", False))
    dist_items = [i for i in project.bom_items if i.section_type == "DISTRIBUTION" and i.is_active]

    # Clone clean 100-row template before ws_ro is populated or expanded
    ws_dist = None
    if include_dist and dist_items:
        ws_dist = wb.copy_worksheet(ws_ro)
        ws_dist.title = "Distribusi"
        ws_dist["A1"] = f'="DATA BoM & HPP — SISTEM DISTRIBUSI"&IF(\'Ringkasan & HPP\'!C5="",""," ("&UPPER(\'Ringkasan & HPP\'!C5)&")")'
        dv_blk = DataValidation(type="list", formula1="'Ringkasan & HPP'!$B$21:$B$36", allow_blank=True)
        dv_typ = DataValidation(type="list", formula1='"Material,Tenaga Kerja - Workshop,Tenaga Kerja - Lapangan"', allow_blank=True)
        ws_dist.add_data_validation(dv_blk)
        ws_dist.add_data_validation(dv_typ)
        dv_blk.add("B5:B104")
        dv_typ.add("C5:C104")

    ro_last_row = _populate_bom_sheet(ws_ro, ro_items, permeate_label=permeate_label)
    if ro_last_row > 104:
        for r in range(11, 37):
            cell = ws_summary.cell(r, 3)
            if isinstance(cell.value, str) and "$104" in cell.value:
                cell.value = cell.value.replace("$104", f"${ro_last_row}")
        dn_area = wb.defined_names.get("INPUT_BOM_AREA")
        if dn_area is not None and "$104" in (dn_area.attr_text or ""):
            dn_area.attr_text = dn_area.attr_text.replace("$104", f"${ro_last_row}")

    if ws_dist is not None:
        dist_last_row = _populate_bom_sheet(ws_dist, dist_items, permeate_label=permeate_label)
        _append_distribution_summary(ws_summary, project, dist_last_row=dist_last_row)

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"HPP_BoM_{safe_no}.xlsx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path
