from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.config import ASSETS_MEDIA_DIR, EXPORTS_DIR
from app.models import Project


def _img_data_uri(filename: str) -> str | None:
    p = ASSETS_MEDIA_DIR / filename
    if not p.exists():
        return None
    ext = p.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _build_nodes(project: Project) -> list[dict[str, Any]]:
    """Build PFD node topology in strict chemical & hydraulic sequence (Carbon/SBS BEFORE Softener & RO)."""
    mods = project.active_modules_json or {}
    field = project.field_notes_json or {}
    proj = project.projection_params_json or {}
    include_dist = bool(field.get("include_distribution_system", False))

    nodes: list[dict[str, Any]] = [
        {"id": "raw_tank", "label": "EXISTING\nRaw Water Tank", "sub": "By Client", "img": None, "row": 1, "col": 0, "color": "#475569"},
    ]
    col = 1

    if mods.get("h2s_aeration"):
        nodes.append({"id": "h2s_aeration", "label": "H2S Aerator\n& Degasser", "sub": "Strip H2S/CO2", "img": "product_tank.png", "row": 1, "col": col, "color": "#0284c7"})
        col += 1

    if mods.get("coagulant_dosing"):
        nodes.append({"id": "coagulant", "label": "Coagulant\nDosing (PAC)", "sub": "Flocculation", "img": "dosing_pump.png", "row": 0, "col": col, "color": "#b45309"})
    if mods.get("oxidant_dosing") or mods.get("chlorine_dosing_pre"):
        nodes.append({"id": "oxidant", "label": "Oxidant / Cl2\nPre-Dosing", "sub": "Fe/Mn/Bio", "img": "dosing_pump.png", "row": 0, "col": col, "color": "#b45309"})

    nodes.append({"id": "feed_pump", "label": "Feed Pump", "sub": f"{proj.get('feed_flow_m3h', 8)} m3/h", "img": "feed_pump.jpeg", "row": 1, "col": col, "color": "#1e3a8a"})
    col += 1

    if mods.get("sand_filter"):
        nodes.append({"id": "sand_filter", "label": "Silica Sand\nFRP Filter", "sub": "Turbidity", "img": "frp_sand_filter.png", "row": 1, "col": col, "color": "#0369a1"})
        col += 1

    if mods.get("manganese_filter"):
        nodes.append({"id": "manganese_filter", "label": "Manganese\nFRP Filter", "sub": "Fe / Mn Media", "img": "frp_sand_filter.png", "row": 1, "col": col, "color": "#0369a1"})
        col += 1

    # Strict rule: Carbon Filter & SBS Dechlorination ALWAYS sit upstream of Softener & RO
    if mods.get("carbon_filter", True):
        nodes.append({"id": "carbon_filter", "label": "Activated Carbon\nFRP Filter", "sub": "Cl2 & Organic", "img": "frp_carbon_filter.png", "row": 1, "col": col, "color": "#0369a1"})
        col += 1

    if mods.get("sbs_dechlorination"):
        nodes.append({"id": "sbs_dosing", "label": "SBS Dosing\nDechlorination", "sub": "Cl2 <0.05 ppm", "img": "dosing_pump.png", "row": 0, "col": max(col - 1, 1), "color": "#b45309"})

    if mods.get("softener_filter"):
        nodes.append({"id": "softener_filter", "label": "Water Softener\n(Resin Ion-Ex)", "sub": "S.M Softener", "img": "frp_carbon_filter.png", "row": 1, "col": col, "color": "#0284c7"})
        col += 1

    if mods.get("uf_system"):
        nodes.append({"id": "uf_system", "label": "Ultrafiltration\n(UF Skid)", "sub": "SDI < 3", "img": "pressure_vessel.jpg", "row": 1, "col": col, "color": "#0284c7"})
        col += 1

    if mods.get("antiscalant_dosing"):
        nodes.append({"id": "antiscalant", "label": "Antiscalant\nDosing System", "sub": "Prominent + 250L", "img": "dosing_pump.png", "row": 0, "col": col, "color": "#b45309", "attach_to": "cartridge"})

    if mods.get("cartridge_filter", True):
        nodes.append({"id": "cartridge", "label": "Cartridge\nFilter", "sub": "5u & 1u", "img": "cartridge_filter.png", "row": 1, "col": col, "color": "#0369a1"})
        col += 1

    nodes.append({"id": "hpp", "label": "High Pressure\nPump", "sub": f"{proj.get('feed_pressure_bar', 12)} bar", "img": "hpp_pump.jpeg", "row": 1, "col": col, "color": "#1e3a8a"})
    col += 1

    nodes.append({"id": "membrane", "label": "RO Membrane\n& Vessel", "sub": f"{proj.get('membrane_qty', 4)}x {proj.get('membrane_model', 'BW30')}", "img": "pressure_vessel.jpg", "row": 1, "col": col, "color": "#0284c7"})

    if mods.get("cip_system"):
        nodes.append({"id": "cip", "label": "CIP System\n(Tank + Pump)", "sub": "250L Cleaning", "img": "product_tank.png", "row": 0, "col": col, "color": "#d97706", "attach_to": "membrane"})
    col += 1

    nodes.append({"id": "tds_monitor", "label": "TDS Monitor", "sub": f"<{proj.get('permeate_tds_ppm', 300)} ppm", "img": "tds_monitor.png", "row": 1, "col": col, "color": "#0f766e"})
    col += 1

    if mods.get("ozone_generator"):
        nodes.append({"id": "ozone", "label": "Ozone\nGenerator", "sub": "Disinfection", "img": "ozone_generator.jpeg", "row": 1, "col": col, "color": "#0f766e"})
        col += 1

    if mods.get("uv_sterilizer") and not include_dist:
        nodes.append({"id": "uv_post", "label": "UV Sterilizer", "sub": "Polishing", "img": "uv_sterilizer.jpeg", "row": 1, "col": col, "color": "#0f766e"})
        col += 1

    if mods.get("product_tank", True):
        cap_l = int(field.get("product_tank_capacity_l", 2000))
        qty_t = int(field.get("product_tank_qty", 1))
        nodes.append({"id": "product_tank", "label": "RO Product\nTank", "sub": f"{qty_t}x {cap_l}L PE", "img": "product_tank.png", "row": 1, "col": col, "color": "#1e3a8a"})

    if include_dist:
        nodes.append({"id": "dist_chlorine", "label": "Chlorine Dosing\n0.2-0.5 ppm", "sub": "Permenkes", "img": "dosing_pump.png", "row": 2, "col": max(2, col - 2), "color": "#b45309"})
        nodes.append({"id": "dist_pump", "label": "Distribution\nJockey Pumps", "sub": "2x SS316 + VFD", "img": "feed_pump.jpeg", "row": 2, "col": max(3, col - 1), "color": "#1e3a8a"})
        nodes.append({"id": "dist_uv", "label": "UV Sterilizer\n& Pressure Tank", "sub": "Building Supply", "img": "uv_sterilizer.jpeg", "row": 2, "col": max(4, col), "color": "#0f766e"})

    return nodes


def compose_pfd_svg(project: Project, embed_images: bool = True) -> str:
    """Generate clean interactive SVG Process Flow Diagram based on active modules."""
    nodes = _build_nodes(project)
    max_col = max((n["col"] for n in nodes), default=6)
    has_row2 = any(n["row"] == 2 for n in nodes)

    col_w = 165
    margin_x = 45
    width = max(1120, margin_x * 2 + (max_col + 1) * col_w)
    height = 680 if has_row2 else 480

    row_y = {0: 115, 1: 295, 2: 515}
    main_nodes = [n for n in nodes if n["row"] == 1]
    dist_nodes = [n for n in nodes if n["row"] == 2]
    aux_nodes = [n for n in nodes if n["row"] == 0]

    def cx(col: int) -> int:
        return margin_x + col * col_w + 68

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" height="100%" style="background:#ffffff;font-family:Arial,Helvetica,sans-serif;">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7"/></marker>'
        '<marker id="arrowWarn" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706"/></marker>'
        '<marker id="arrowDrain" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#dc2626"/></marker></defs>',
        f'<rect x="8" y="8" width="{width-16}" height="{height-16}" rx="12" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
        f'<text x="28" y="38" font-size="16" font-weight="bold" fill="#1e3a8a">PROCESS FLOW DIAGRAM : {project.system_type} {project.capacity_m3_day:.0f} M3/DAY ({project.raw_tds_ppm:.0f} PPM)</text>',
        f'<text x="28" y="56" font-size="11" fill="#64748b">Client: {project.client_name} | Proposal: {project.proposal_no}</text>',
    ]

    # Control Panel Badge top-left
    lines.append('<rect x="30" y="75" width="145" height="66" rx="8" fill="#eff6ff" stroke="#1e3a8a" stroke-width="1.5"/>')
    lines.append('<text x="102" y="98" text-anchor="middle" font-size="11" font-weight="bold" fill="#1e3a8a">CONTROL PANEL</text>')
    lines.append('<text x="102" y="114" text-anchor="middle" font-size="10" fill="#334155">PLC Siemens LOGO!</text>')
    lines.append('<text x="102" y="128" text-anchor="middle" font-size="10" fill="#334155">+ VFD Protection</text>')
    lines.append(f'<line x1="102" y1="141" x2="{cx(1)}" y2="{row_y[1]-48}" stroke="#64748b" stroke-dasharray="4,4" stroke-width="1.5"/>')

    # Main flow arrows
    for idx in range(len(main_nodes) - 1):
        n1, n2 = main_nodes[idx], main_nodes[idx + 1]
        x1 = cx(n1["col"]) + 56
        x2 = cx(n2["col"]) - 56
        y = row_y[1]
        lines.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#0284c7" stroke-width="3" marker-end="url(#arrow)"/>')

    # Concentrate Drain from RO Membrane
    mem_node = next((n for n in main_nodes if n["id"] == "membrane"), None)
    if mem_node:
        mx = cx(mem_node["col"])
        my = row_y[1]
        lines.append(f'<line x1="{mx}" y1="{my+52}" x2="{mx}" y2="{my+92}" stroke="#dc2626" stroke-width="2.5" marker-end="url(#arrowDrain)"/>')
        lines.append(f'<text x="{mx+8}" y="{my+84}" font-size="10" font-weight="bold" fill="#dc2626">CONCENTRATE DRAIN</text>')

    # Auxiliary top nodes (Antiscalant & CIP)
    for aux in aux_nodes:
        ax = cx(aux["col"])
        ay = row_y[0]
        lines.append(f'<line x1="{ax}" y1="{ay+48}" x2="{ax}" y2="{row_y[1]-52}" stroke="#d97706" stroke-width="2.2" stroke-dasharray="5,3" marker-end="url(#arrowWarn)"/>')

    # Distribution loop arrows
    if dist_nodes:
        pt = next((n for n in main_nodes if n["id"] == "product_tank"), main_nodes[-1])
        first_d = dist_nodes[0]
        lines.append(
            f'<path d="M {cx(pt["col"])} {row_y[1]+52} L {cx(pt["col"])} {row_y[2]-75} L {cx(first_d["col"])} {row_y[2]-75} L {cx(first_d["col"])} {row_y[2]-52}" '
            'fill="none" stroke="#0284c7" stroke-width="2.8" marker-end="url(#arrow)"/>'
        )
        for idx in range(len(dist_nodes) - 1):
            d1, d2 = dist_nodes[idx], dist_nodes[idx + 1]
            lines.append(f'<line x1="{cx(d1["col"])+56}" y1="{row_y[2]}" x2="{cx(d2["col"])-56}" y2="{row_y[2]}" stroke="#0284c7" stroke-width="3" marker-end="url(#arrow)"/>')
        last_d = dist_nodes[-1]
        lines.append(f'<line x1="{cx(last_d["col"])+56}" y1="{row_y[2]}" x2="{cx(last_d["col"])+115}" y2="{row_y[2]}" stroke="#16a34a" stroke-width="3" marker-end="url(#arrow)"/>')
        lines.append(f'<text x="{cx(last_d["col"])+118}" y="{row_y[2]+4}" font-size="11" font-weight="bold" fill="#15803d">TO BUILDING</text>')

    # Draw node boxes + equipment images
    for n in nodes:
        x = cx(n["col"]) - 55
        y = row_y[n["row"]] - 50
        lines.append(f'<rect x="{x}" y="{y}" width="110" height="100" rx="8" fill="#ffffff" stroke="{n["color"]}" stroke-width="2"/>')
        if embed_images and n.get("img"):
            uri = _img_data_uri(n["img"])
            if uri:
                lines.append(f'<image href="{uri}" x="{x+22}" y="{y+6}" width="66" height="44" preserveAspectRatio="xMidYMid meet"/>')
        else:
            lines.append(f'<circle cx="{x+55}" cy="{y+26}" r="15" fill="{n["color"]}" opacity="0.15"/>')

        lbl_lines = n["label"].split("\n")
        base_y = y + 63
        for li, ltxt in enumerate(lbl_lines[:2]):
            lines.append(f'<text x="{x+55}" y="{base_y + li*12}" text-anchor="middle" font-size="10" font-weight="bold" fill="#0f172a">{ltxt}</text>')
        lines.append(f'<text x="{x+55}" y="{y+92}" text-anchor="middle" font-size="9" fill="#475569">{n["sub"][:20]}</text>')

    lines.append(f'<text x="{width-22}" y="{height-18}" text-anchor="end" font-size="10" fill="#dc2626" font-weight="bold">DISCLAIMER: ILLUSTRATION ONLY (GENERATED BY TiWA AUTOMATION ENGINE)</text>')
    lines.append("</svg>")
    return "\n".join(lines)


def render_pfd_png(project: Project, out_path: Path | None = None) -> Path:
    """Render high-resolution PNG Process Flow Diagram for embedding into DOCX/PDF proposals."""
    nodes = _build_nodes(project)
    max_col = max((n["col"] for n in nodes), default=6)
    has_row2 = any(n["row"] == 2 for n in nodes)

    col_w = 185
    margin_x = 55
    width = max(1320, margin_x * 2 + (max_col + 1) * col_w)
    height = 760 if has_row2 else 540
    row_y = {0: 135, 1: 335, 2: 580}

    img = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 22)
        font_sub = ImageFont.truetype("arial.ttf", 14)
        font_bold = ImageFont.truetype("arialbd.ttf", 12)
        font_sm = ImageFont.truetype("arial.ttf", 11)
    except Exception:
        font_title = font_sub = font_bold = font_sm = ImageFont.load_default()

    draw.rounded_rectangle([10, 10, width - 10, height - 10], radius=14, fill="#f8fafc", outline="#cbd5e1", width=2)
    draw.text((32, 24), f"PROCESS FLOW DIAGRAM : {project.system_type} {project.capacity_m3_day:.0f} M3/DAY ({project.raw_tds_ppm:.0f} PPM)", fill="#1e3a8a", font=font_title)
    draw.text((32, 52), f"Client: {project.client_name} | Proposal: {project.proposal_no}", fill="#475569", font=font_sub)

    def cx(col: int) -> int:
        return margin_x + col * col_w + 74

    def draw_arrow(x1: int, y1: int, x2: int, y2: int, color: str = "#0284c7", width_px: int = 4) -> None:
        draw.line([(x1, y1), (x2, y2)], fill=color, width=width_px)
        # simple arrowhead
        if abs(x2 - x1) >= abs(y2 - y1):
            dx = -10 if x2 > x1 else 10
            draw.polygon([(x2, y2), (x2 + dx, y2 - 6), (x2 + dx, y2 + 6)], fill=color)
        else:
            dy = -10 if y2 > y1 else 10
            draw.polygon([(x2, y2), (x2 - 6, y2 + dy), (x2 + 6, y2 + dy)], fill=color)

    # Control panel box
    draw.rounded_rectangle([32, 85, 195, 162], radius=8, fill="#eff6ff", outline="#1e3a8a", width=2)
    draw.text((48, 96), "CONTROL PANEL", fill="#1e3a8a", font=font_bold)
    draw.text((48, 116), "PLC Siemens LOGO!", fill="#334155", font=font_sm)
    draw.text((48, 134), "+ VFD Protection", fill="#334155", font=font_sm)
    draw.line([(114, 162), (cx(1), row_y[1] - 58)], fill="#64748b", width=2)

    main_nodes = [n for n in nodes if n["row"] == 1]
    dist_nodes = [n for n in nodes if n["row"] == 2]
    aux_nodes = [n for n in nodes if n["row"] == 0]

    for idx in range(len(main_nodes) - 1):
        n1, n2 = main_nodes[idx], main_nodes[idx + 1]
        draw_arrow(cx(n1["col"]) + 65, row_y[1], cx(n2["col"]) - 65, row_y[1])

    mem_node = next((n for n in main_nodes if n["id"] == "membrane"), None)
    if mem_node:
        mx = cx(mem_node["col"])
        draw_arrow(mx, row_y[1] + 58, mx, row_y[1] + 108, color="#dc2626", width_px=3)
        draw.text((mx + 8, row_y[1] + 88), "DRAIN", fill="#dc2626", font=font_bold)

    for aux in aux_nodes:
        ax = cx(aux["col"])
        draw_arrow(ax, row_y[0] + 56, ax, row_y[1] - 60, color="#d97706", width_px=3)

    if dist_nodes:
        pt = next((n for n in main_nodes if n["id"] == "product_tank"), main_nodes[-1])
        fd = dist_nodes[0]
        mid_y = row_y[2] - 85
        draw.line([(cx(pt["col"]), row_y[1] + 58), (cx(pt["col"]), mid_y), (cx(fd["col"]), mid_y)], fill="#0284c7", width=3)
        draw_arrow(cx(fd["col"]), mid_y, cx(fd["col"]), row_y[2] - 60)
        for idx in range(len(dist_nodes) - 1):
            d1, d2 = dist_nodes[idx], dist_nodes[idx + 1]
            draw_arrow(cx(d1["col"]) + 65, row_y[2], cx(d2["col"]) - 65, row_y[2])
        last_d = dist_nodes[-1]
        draw_arrow(cx(last_d["col"]) + 65, row_y[2], cx(last_d["col"]) + 115, row_y[2], color="#16a34a")
        draw.text((cx(last_d["col"]) + 70, row_y[2] - 24), "TO BUILDING", fill="#15803d", font=font_bold)

    for n in nodes:
        x = cx(n["col"]) - 64
        y = row_y[n["row"]] - 58
        draw.rounded_rectangle([x, y, x + 128, y + 116], radius=8, fill="#ffffff", outline=n["color"], width=2)
        if n.get("img"):
            p = ASSETS_MEDIA_DIR / n["img"]
            if p.exists():
                try:
                    icon = Image.open(p).convert("RGBA")
                    icon.thumbnail((84, 52), Image.Resampling.LANCZOS)
                    ix = x + (128 - icon.width) // 2
                    iy = y + 8 + (52 - icon.height) // 2
                    img.paste(icon, (ix, iy), icon if icon.mode == "RGBA" else None)
                except Exception:
                    pass
        lbl_lines = n["label"].split("\n")
        for li, ltxt in enumerate(lbl_lines[:2]):
            draw.text((x + 10, y + 66 + li * 15), ltxt[:18], fill="#0f172a", font=font_bold)
        draw.text((x + 10, y + 98), n["sub"][:20], fill="#475569", font=font_sm)

    draw.text((width - 370, height - 34), "DISCLAIMER: ILLUSTRATION ONLY", fill="#dc2626", font=font_bold)

    if out_path is None:
        out_path = EXPORTS_DIR / f"pfd_project_{project.id}.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path
