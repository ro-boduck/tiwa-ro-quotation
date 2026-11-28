from __future__ import annotations

from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.config import EXPORTS_DIR
from app.constants import CATEGORY_BLOCKS, CATEGORY_ORDER_MAP
from app.models import Project, ProjectBomItem
from app.services.calculator import is_field_labor_item, is_workshop_labor_item


def _write_bom_sheet(ws, project: Project, items: list[ProjectBomItem], sheet_label: str) -> dict[str, int]:
    """Write one BoM sheet in exact TiWA Rekap Harga Material layout with live Excel formulas."""
    thin = Side(border_style="thin", color="CBD5E1")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    fill_header = PatternFill("solid", fgColor="1E3A8A")
    fill_cat = PatternFill("solid", fgColor="FEF08A")
    fill_sub = PatternFill("solid", fgColor="E2E8F0")
    fill_total = PatternFill("solid", fgColor="DBEAFE")
    fill_summary = PatternFill("solid", fgColor="FEF9C3")

    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_cat = Font(name="Calibri", size=11, bold=True, color="0F172A")
    font_bold = Font(name="Calibri", size=11, bold=True, color="0F172A")
    font_norm = Font(name="Calibri", size=10, color="0F172A")
    font_link = Font(name="Calibri", size=9, color="0369A1", underline="single")

    ws.cell(1, 1, f"REKAP HPP & BOM {sheet_label} : {project.client_name} ({project.proposal_no})").font = Font(
        name="Calibri", size=13, bold=True, color="1E3A8A"
    )
    headers = ["No.", "NAMA BARANG", "HARGA/PCS", "QTY", "TOTAL", "SUBTOTAL BLOK", "KETERANGAN / SUMBER"]
    for col_idx, h in enumerate(headers, 1):
        c = ws.cell(2, col_idx, h)
        c.font = font_header
        c.fill = fill_header
        c.alignment = Alignment(horizontal="center" if col_idx != 2 else "left", vertical="center")
        c.border = border_cell
    ws.row_dimensions[2].height = 24

    items_by_cat: dict[str, list[ProjectBomItem]] = {}
    for it in sorted(items, key=lambda x: (CATEGORY_ORDER_MAP.get(x.category_code, 99), x.sort_order)):
        if it.is_active:
            items_by_cat.setdefault(it.category_code, []).append(it)

    row = 3
    subtotal_cells: list[str] = []
    labor_subtotal_cell = None
    workshop_row = None
    field_row = None

    for cat in CATEGORY_BLOCKS:
        cat_items = items_by_cat.get(cat["code"], [])
        if not cat_items:
            continue

        if cat["code"] == "16_CAT_OZONE_LAIN_LABOR":
            # Split into material subgroups vs labor subgroup to preserve exact labor formulas
            mat_sub = [i for i in cat_items if not (is_workshop_labor_item(i) or is_field_labor_item(i))]
            lab_sub = [i for i in cat_items if (is_workshop_labor_item(i) or is_field_labor_item(i))]
            groups = []
            if mat_sub:
                groups.append(("CAT JOTUN, BIAYA LAIN-LAIN & OZONE", mat_sub, False))
            if lab_sub:
                groups.append(("TENAGA KERJA", lab_sub, True))
        else:
            groups = [(cat["name"], cat_items, False)]

        for grp_title, grp_items, is_labor_grp in groups:
            start_r = row
            ws.cell(row, 2, grp_title).font = font_cat
            for c_i in range(1, 8):
                ws.cell(row, c_i).fill = fill_cat
                ws.cell(row, c_i).border = border_cell
            row += 1

            for idx, it in enumerate(grp_items, 1):
                ws.cell(row, 1, idx).alignment = Alignment(horizontal="center")
                ws.cell(row, 2, it.item_name)
                unit_total = float(it.unit_cost) + float(it.shipping_cost)
                ws.cell(row, 3, unit_total).number_format = "#,##0"
                ws.cell(row, 4, float(it.qty)).number_format = "#,##0.##"
                ws.cell(row, 5, f"=C{row}*D{row}").number_format = "#,##0"
                note = it.source_url or it.specs_note or it.price_status
                c_note = ws.cell(row, 7, note)
                if it.source_url and it.source_url.startswith("http"):
                    c_note.hyperlink = it.source_url
                    c_note.font = font_link
                else:
                    c_note.font = font_norm

                for c_i in range(1, 8):
                    cell = ws.cell(row, c_i)
                    if c_i != 7 or not (it.source_url and it.source_url.startswith("http")):
                        cell.font = font_norm
                    cell.border = border_cell

                if is_workshop_labor_item(it):
                    workshop_row = row
                elif is_field_labor_item(it):
                    field_row = row
                row += 1

            end_r = row - 1
            ws.cell(row, 2, f"Subtotal {grp_title[:38]}").font = font_bold
            ws.cell(row, 6, f"=SUM(E{start_r+1}:E{end_r})").number_format = "#,##0"
            ws.cell(row, 6).font = font_bold
            for c_i in range(1, 8):
                ws.cell(row, c_i).fill = fill_sub
                ws.cell(row, c_i).border = border_cell
            subtotal_cells.append(f"F{row}")
            if is_labor_grp:
                labor_subtotal_cell = f"F{row}"
            row += 1

    # Grand HPP TOTAL row
    total_row = row
    ws.cell(total_row, 1, "TOTAL").font = font_bold
    sum_expr = "=" + "+".join(subtotal_cells) if subtotal_cells else "=0"
    ws.cell(total_row, 6, sum_expr).number_format = "#,##0"
    ws.cell(total_row, 6).font = font_bold
    for c_i in range(1, 8):
        ws.cell(total_row, c_i).fill = fill_total
        ws.cell(total_row, c_i).border = border_cell

    # Summary Block matching Excel lines 268-275
    r_mat = total_row + 2
    r_lab = total_row + 3
    r_tot_hpp = total_row + 4
    r_ph_unit = total_row + 6
    r_ph_inst = total_row + 7
    r_ph_tot = total_row + 8

    lab_ref = labor_subtotal_cell or "0"
    ws_ref = f"E{workshop_row}" if workshop_row else "0"
    fld_ref = f"E{field_row}" if field_row else "0"
    m_mat = float(project.markup_material or 1.8)
    m_lab = float(project.markup_labor or 2.0)

    ws.cell(r_mat, 1, "Modal harga material saja").font = font_bold
    ws.cell(r_mat, 3, f"=F{total_row}-{lab_ref}").number_format = "#,##0"
    ws.cell(r_lab, 1, "Tenaga kerja").font = font_bold
    ws.cell(r_lab, 3, f"={lab_ref}" if labor_subtotal_cell else 0).number_format = "#,##0"
    ws.cell(r_tot_hpp, 2, "Total HPP").font = font_bold
    ws.cell(r_tot_hpp, 3, f"=SUM(C{r_mat}:C{r_lab})").number_format = "#,##0"

    if project.pricing_mode == "SDD_STANDARD":
        ws.cell(r_ph_unit, 2, f"Harga Jual Lump-Sum (Mat*{m_mat} + Lab*{m_lab})").font = font_bold
        ws.cell(r_ph_unit, 3, f"=(C{r_mat}*{m_mat})+(C{r_lab}*{m_lab})").number_format = "#,##0"
        ws.cell(r_ph_inst, 2, "Instalasi (Included in Lump-Sum)").font = font_norm
        ws.cell(r_ph_inst, 3, 0).number_format = "#,##0"
    else:
        ws.cell(r_ph_unit, 2, f"PH material * {m_mat}").font = font_bold
        ws.cell(r_ph_unit, 3, f"=(C{r_mat}*{m_mat})+{ws_ref}").number_format = "#,##0"
        ws.cell(r_ph_inst, 2, "Tenaga Kerja Lapangan (Installation Cost)").font = font_bold
        ws.cell(r_ph_inst, 3, f"={fld_ref}" if field_row else 0).number_format = "#,##0"
        ws.cell(r_ph_inst, 4, "Instalasi lapangan (tanpa double-count workshop)").font = font_norm

    ws.cell(r_ph_tot, 2, f"Total {sheet_label}").font = font_bold
    ws.cell(r_ph_tot, 3, f"=SUM(C{r_ph_unit}:C{r_ph_inst})").number_format = "#,##0"
    for rr in (r_mat, r_lab, r_tot_hpp, r_ph_unit, r_ph_inst, r_ph_tot):
        ws.cell(rr, 3).font = font_bold
        ws.cell(rr, 3).fill = fill_summary
        ws.cell(rr, 3).border = border_cell

    # Column widths
    widths = {1: 8, 2: 64, 3: 18, 4: 10, 5: 18, 6: 18, 7: 44}
    for c_idx, w in widths.items():
        ws.column_dimensions[get_column_letter(c_idx)].width = w

    return {"total_sell_row": r_ph_tot}


def generate_hpp_excel(project: Project, out_path: Path | None = None) -> Path:
    """Export internal HPP & BoM workbook (.xlsx) with live Excel formulas."""
    wb = openpyxl.Workbook()
    ws_ro = wb.active
    ws_ro.title = "Rekap RO Utama"

    ro_items = [i for i in project.bom_items if i.section_type == "RO_MAIN"]
    ro_meta = _write_bom_sheet(ws_ro, project, ro_items, "RO")

    include_dist = bool((project.field_notes_json or {}).get("include_distribution_system", False))
    dist_items = [i for i in project.bom_items if i.section_type == "DISTRIBUTION" and i.is_active]

    if include_dist and dist_items:
        ws_dist = wb.create_sheet("Distribusi")
        dist_meta = _write_bom_sheet(ws_dist, project, dist_items, "Distribusi")
        grand_r = ro_meta["total_sell_row"] + 2
        ws_ro.cell(grand_r, 2, "GRAND TOTAL (RO + DISTRIBUSI, Excl. PPN)").font = Font(name="Calibri", size=11, bold=True, color="1E3A8A")
        c_g = ws_ro.cell(grand_r, 3, f"=C{ro_meta['total_sell_row']}+Distribusi!C{dist_meta['total_sell_row']}")
        c_g.number_format = "#,##0"
        c_g.font = Font(name="Calibri", size=11, bold=True, color="1E3A8A")

    if out_path is None:
        safe_no = "".join(ch if ch.isalnum() else "_" for ch in project.proposal_no)
        out_path = EXPORTS_DIR / f"HPP_BoM_{safe_no}.xlsx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path
