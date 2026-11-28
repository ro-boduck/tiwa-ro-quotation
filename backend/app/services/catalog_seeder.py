from __future__ import annotations

import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf  # PyMuPDF
import openpyxl
from sqlalchemy.orm import Session

from app.config import ASSETS_MEDIA_DIR, RAW_DATA_DIR
from app.constants import CATEGORY_NAME_MAP, DEFAULT_ACTIVE_MODULES
from app.models import MasterItem, Project, ProjectBomItem, SubAssembly
from app.services.calculator import calculate_project_summary


DOCX_IMAGE_MAPPING = {
    "word/media/image1.jpeg": "tiwa_logo.jpeg",
    "word/media/image2.png": "sample_lab_finns.png",
    "word/media/image4.jpeg": "sample_pfd_finns.jpeg",
    "word/media/image5.png": "sample_blueprint_finns.png",
    "word/media/image6.jpeg": "feed_pump.jpeg",
    "word/media/image7.png": "frp_carbon_filter.png",
    "word/media/image8.png": "frp_sand_filter.png",
    "word/media/image9.png": "frp_vessel_icon.png",
    "word/media/image10.png": "cartridge_filter.png",
    "word/media/image11.png": "cartridge_spun.png",
    "word/media/image12.jpeg": "hpp_pump.jpeg",
    "word/media/image13.jpeg": "ro_membrane.jpeg",
    "word/media/image14.jpg": "pressure_vessel.jpg",
    "word/media/image15.png": "product_tank.png",
    "word/media/image16.png": "dosing_pump.png",
    "word/media/image17.jpeg": "ozone_generator.jpeg",
    "word/media/image18.jpg": "pressure_gauge.jpg",
    "word/media/image19.png": "flow_meter.png",
    "word/media/image20.png": "tds_monitor.png",
    "word/media/image21.jpeg": "pressure_switch.jpeg",
    "word/media/image22.png": "panel_box.png",
    "word/media/image23.jpeg": "panel_interior.jpeg",
    "word/media/image24.jpeg": "plc_siemens_logo.jpeg",
    "word/media/image25.png": "vfd_schneider.png",
    "word/media/image26.png": "ppr_pipes.png",
    "word/media/image27.png": "pvc_pipes.png",
    "word/media/image28.jpeg": "ss316_pipes.jpeg",
    "word/media/image29.jpeg": "uv_sterilizer.jpeg",
    "word/media/image30.png": "signature_boen_welly.png",
}


def extract_media_assets() -> dict[str, str]:
    """Extract media photos, logo, signature, and sample lab/blueprint from reference DOCX/PDF."""
    ASSETS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    extracted: dict[str, str] = {}

    docx_path = RAW_DATA_DIR / "PH R1 - Finns VIP Area BWRO 96 CMD 5000 ppm And Distribution System - TiWA.docx"
    if not docx_path.exists():
        dl_docx = Path(r"c:\Users\Maliqy IT\Downloads\PH R1 - Finns VIP Area BWRO 96 CMD 5000 ppm And Distribution System - TiWA.docx")
        if dl_docx.exists():
            shutil.copy2(dl_docx, docx_path)

    if docx_path.exists():
        with zipfile.ZipFile(docx_path) as z:
            for src, dst_name in DOCX_IMAGE_MAPPING.items():
                if src in z.namelist():
                    dst_path = ASSETS_MEDIA_DIR / dst_name
                    dst_path.write_bytes(z.read(src))
                    extracted[dst_name] = f"/media/{dst_name}"

    # Extract pressure tank photo & clean header banner from PDF if available
    pdf_path = RAW_DATA_DIR / "103- Finns VIP Area BWRO 96 CMD 2000 ppm And Distribution System - TiWA.pdf"
    if pdf_path.exists():
        doc = pymupdf.open(pdf_path)
        if len(doc) >= 16:
            page16 = doc[15]
            imgs = page16.get_images(full=True)
            for idx, img_info in enumerate(imgs):
                xref = img_info[0]
                base = doc.extract_image(xref)
                if base and base.get("width", 0) > 100 and base.get("height", 0) > 150:
                    # Save largest vertical image on page 16 (pressure tank or pipes)
                    out_p = ASSETS_MEDIA_DIR / f"pdf_p16_img_{idx}.{base['ext']}"
                    out_p.write_bytes(base["image"])
                    if idx == len(imgs) - 1:
                        pt_path = ASSETS_MEDIA_DIR / f"pressure_tank.{base['ext']}"
                        pt_path.write_bytes(base["image"])
                        extracted["pressure_tank"] = f"/media/pressure_tank.{base['ext']}"
        doc.close()

    return extracted


def _slug_sku(prefix: str, text: str, idx: int) -> str:
    clean = re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")[:36]
    return f"{prefix}-{idx:03d}-{clean}"


def _detect_image_and_symbol(name: str, category_code: str) -> tuple[str | None, str | None]:
    n = name.lower()
    if "chlf" in n or "feed pump" in n or "distribution pump" in n or "multi 4" in n:
        return ("/media/feed_pump.jpeg", "pump_centrifugal")
    if "cdmf" in n or "hpp" in n:
        return ("/media/hpp_pump.jpeg", "pump_hpp")
    if "frp" in n or "nanotec" in n or "runxin" in n or "carbon" in n or "silica" in n:
        return ("/media/frp_carbon_filter.png", "frp_vessel")
    if "cartridge" in n:
        return ("/media/cartridge_filter.png", "cartridge_filter")
    if "membrane" in n or "bw30" in n or "sw30" in n or "bw400" in n or "8040" in n or "4040" in n:
        return ("/media/ro_membrane.jpeg", "ro_membrane")
    if "housing" in n or "pureline" in n or "codeline" in n or "802-" in n or "807-" in n or "801-" in n:
        return ("/media/pressure_vessel.jpg", "pressure_vessel")
    if "tangki" in n or "penguin" in n or "profil" in n or "cip tank" in n:
        return ("/media/product_tank.png", "storage_tank")
    if "dosing" in n or "prominent" in n or "scalant" in n:
        return ("/media/dosing_pump.png", "dosing_pump")
    if "ozone" in n:
        return ("/media/ozone_generator.jpeg", "ozone_generator")
    if "uv" in n or "viqua" in n or "vp 950" in n:
        return ("/media/uv_sterilizer.jpeg", "uv_sterilizer")
    if "panel" in n or "vfd" in n or "plc" in n:
        return ("/media/panel_box.png", "control_panel")
    if "pressure gauge" in n or "pressure indikator" in n:
        return ("/media/pressure_gauge.jpg", "pressure_gauge")
    if "flow meter" in n or "lzs" in n:
        return ("/media/flow_meter.png", "flow_meter")
    if "pressure switch" in n or "danfoss" in n:
        return ("/media/pressure_switch.jpeg", "pressure_switch")
    if "pressure tank" in n or "global" in n:
        return ("/media/pressure_tank.png" if (ASSETS_MEDIA_DIR / "pressure_tank.png").exists() else "/media/product_tank.jpg", "pressure_tank")
    if "ss316" in n or "ss 316" in n:
        return ("/media/ss316_pipes.jpeg", "pipe_ss316")
    if "ppr" in n:
        return ("/media/ppr_pipes.png", "pipe_ppr")
    if "pvc" in n:
        return ("/media/pvc_pipes.png", "pipe_pvc")
    return (None, None)


def _infer_aliases(name: str) -> list[str]:
    aliases: list[str] = []
    n = name.lower()
    if "dable niple" in n:
        aliases.extend(["Double nipple", "Double niple", name.replace("Dable", "Double")])
    if "double niple" in n:
        aliases.extend(["Double nipple", "Dable niple"])
    if "reduser" in n:
        aliases.append(name.replace("Reduser", "Reducer").replace("reduser", "reducer"))
    if "sapot" in n:
        aliases.append("Support Pompa")
    if "watermur" in n:
        aliases.append("Union Socket")
    if "sdl" in n:
        aliases.append("Sok Drat Luar / Male Union")
    if "sdd" in n:
        aliases.append("Sok Drat Dalam / Female Union")
    if "motorize" in n:
        aliases.append("Motorized Ball Valve")
    return list(dict.fromkeys(aliases))


def _infer_power_kw(name: str) -> float:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*k[wW]", name)
    if m:
        return float(m.group(1).replace(",", "."))
    if "dosing" in name.lower() and "prominent" in name.lower():
        return 0.02
    if "ozone generator" in name.lower():
        return 0.15
    if "vp 950" in name.lower() or ("uv" in name.lower() and "viqua" in name.lower()):
        return 0.12
    return 0.0


def _infer_material(name: str) -> str:
    n = name.lower()
    if "ss316" in n or "ss 316" in n:
        return "SS316"
    if "ss304" in n or "ss 304" in n:
        return "SS304"
    if "ppr" in n:
        return "PPR"
    if "pvc" in n:
        return "PVC"
    if "frp" in n:
        return "FRP"
    return ""


def _infer_flow_range(name: str) -> tuple[float | None, float | None]:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*m3", name.lower())
    if m:
        return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
    m2 = re.search(r"(\d+(?:[.,]\d+)?)\s*m3\s*/\s*(?:h|hour|jam)", name.lower())
    if m2:
        val = float(m2.group(1).replace(",", "."))
        return val, val
    return None, None


def _infer_head_m(name: str) -> float | None:
    m = re.search(r"(?:head|@)\s*(\d+(?:[.,]\d+)?)\s*m(?:eter)?", name.lower())
    if m:
        return float(m.group(1).replace(",", "."))
    return None


def _upsert_master_item(db: Session, payload: dict[str, Any]) -> MasterItem:
    existing = db.query(MasterItem).filter(MasterItem.sku_code == payload["sku_code"]).first()
    if existing:
        return existing
    by_name = db.query(MasterItem).filter(MasterItem.standard_name == payload["standard_name"]).first()
    if by_name:
        if payload["unit_cost"] > 0 and by_name.unit_cost <= 0:
            by_name.unit_cost = payload["unit_cost"]
        return by_name
    item = MasterItem(**payload)
    db.add(item)
    db.flush()
    return item


def _seed_frp_pricelist(db: Session) -> list[MasterItem]:
    path = RAW_DATA_DIR / "pricelist Frp tank  2026.xlsx"
    if not path.exists():
        return []
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    created: list[MasterItem] = []
    for r in range(5, 21):
        size = str(ws.cell(r, 1).value or "").strip()
        if not size:
            continue
        opening = str(ws.cell(r, 2).value or "").strip()
        flow_raw = str(ws.cell(r, 3).value or "").strip()
        pressure = str(ws.cell(r, 4).value or "").strip()
        dim = str(ws.cell(r, 5).value or "").strip()
        media_l = ws.cell(r, 6).value
        price_tank_dist = ws.cell(r, 8).value
        price_tank_only = ws.cell(r, 7).value
        price = float(price_tank_dist) if isinstance(price_tank_dist, (int, float)) else (
            float(price_tank_only) if isinstance(price_tank_only, (int, float)) else 0.0
        )
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", flow_raw)]
        fmin = nums[0] if nums else None
        fmax = nums[1] if len(nums) > 1 else fmin
        std_name = f"FRP {size} Cap. {flow_raw} (Opening {opening}, {pressure})"
        sku = _slug_sku("FRP", size, r)
        item = _upsert_master_item(
            db,
            {
                "sku_code": sku,
                "category_code": "11_FRP_MEDIA",
                "category_name": CATEGORY_NAME_MAP["11_FRP_MEDIA"],
                "section_type": "RO_MAIN",
                "standard_name": std_name,
                "aliases_json": [f"FRP {size}", f"Tabung FRP {size.split()[0]}"],
                "unit": "unit",
                "specs_json": {
                    "frp_size": size.split()[0],
                    "opening": opening,
                    "flow_m3h_min": fmin,
                    "flow_m3h_max": fmax,
                    "pressure_psi": 150,
                    "dimensions_mm": dim,
                    "media_liters": media_l,
                    "material": "FRP",
                    "brand": "Nanotec",
                },
                "unit_cost": price,
                "default_shipping_cost": 500000.0 if (fmax or 0) >= 6 else 150000.0,
                "price_source": "SUPPLIER_PRICELIST",
                "product_image_path": "/media/frp_carbon_filter.png",
                "diagram_symbol_id": "frp_vessel",
            },
        )
        created.append(item)
    return created


def _seed_housing_pricelist(db: Session) -> list[MasterItem]:
    path = RAW_DATA_DIR / "Pricelist Housing membrane Pureline ( 2026 ).xlsx"
    if not path.exists():
        return []
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    created: list[MasterItem] = []
    for r in range(5, ws.max_row + 1):
        prod = str(ws.cell(r, 1).value or "").strip()
        if not prod or prod.lower().startswith("spare") or prod.lower().startswith("produk") or prod.lower().startswith("1000"):
            continue
        elements = ws.cell(r, 2).value
        pressure = str(ws.cell(r, 3).value or "").strip()
        port_size = str(ws.cell(r, 5).value or "").strip()
        price_vic = ws.cell(r, 7).value
        price_only = ws.cell(r, 6).value
        price_spare = ws.cell(r, 4).value
        if isinstance(elements, (int, float)) and (isinstance(price_vic, (int, float)) or isinstance(price_only, (int, float))):
            p_psi = 1000 if "1000" in pressure else 300
            price = float(price_vic or price_only)
            std_name = f"Housing Membrane 8 inch {int(elements)} Element : {prod} Pureline {p_psi} Psi"
            item = _upsert_master_item(
                db,
                {
                    "sku_code": _slug_sku("HSG", prod, r),
                    "category_code": "09_MEMBRANE_HOUSING",
                    "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"],
                    "section_type": "RO_MAIN",
                    "standard_name": std_name,
                    "aliases_json": [f"Pureline {prod}", f"Pressure Vessel 8 inch {int(elements)} Element"],
                    "unit": "unit",
                    "specs_json": {
                        "brand": "Pureline",
                        "model": prod,
                        "elements_count": int(elements),
                        "pressure_psi": p_psi,
                        "port_size": port_size,
                        "size_inch": 8,
                        "material": "FRP",
                    },
                    "unit_cost": price,
                    "default_shipping_cost": 200000.0,
                    "price_source": "SUPPLIER_PRICELIST",
                    "product_image_path": "/media/pressure_vessel.jpeg",
                    "diagram_symbol_id": "pressure_vessel",
                },
            )
            created.append(item)
        elif isinstance(price_spare, (int, float)) and r >= 15 and r <= 19:
            item = _upsert_master_item(
                db,
                {
                    "sku_code": _slug_sku("HSG-SP", prod, r),
                    "category_code": "09_MEMBRANE_HOUSING",
                    "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"],
                    "section_type": "RO_MAIN",
                    "standard_name": f"Spare Part Housing Pureline 802 - {prod}",
                    "aliases_json": [prod],
                    "unit": "pcs",
                    "specs_json": {"brand": "Pureline", "material": "FRP/EPDM"},
                    "unit_cost": float(price_spare),
                    "price_source": "SUPPLIER_PRICELIST",
                    "product_image_path": "/media/pressure_vessel.jpeg",
                },
            )
            created.append(item)
    return created


def _parse_rp_text(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or "")
    m = re.search(r"([\d.]+)", s.replace("Rp", "").replace("rp", "").strip())
    if not m:
        return 0.0
    digits = m.group(1).replace(".", "").replace(",", "")
    return float(digits) if digits.isdigit() else 0.0


def _seed_membrane_pricelist(db: Session) -> list[MasterItem]:
    path = RAW_DATA_DIR / "Pricelist PETER JULI 2026- Membrane SILVERTEC dan Membrane LG.xlsx"
    if not path.exists():
        return []
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    created: list[MasterItem] = []
    for r in range(5, 25):
        tipe = str(ws.cell(r, 1).value or "").strip()
        merek = str(ws.cell(r, 2).value or "").strip()
        harga_pcs = _parse_rp_text(ws.cell(r, 4).value or ws.cell(r, 3).value)
        if tipe and merek and harga_pcs > 0 and tipe.lower() != "tipe":
            size_inch = 8 if ("8040" in tipe or "400" in tipe or "440" in tipe) else (4 if "40" in tipe else 2)
            sys_t = "SWRO" if tipe.upper().startswith("SW") else "BWRO"
            item = _upsert_master_item(
                db,
                {
                    "sku_code": _slug_sku("MEM", f"{merek}_{tipe}", r),
                    "category_code": "09_MEMBRANE_HOUSING",
                    "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"],
                    "section_type": "RO_MAIN",
                    "standard_name": f"Membrane {merek} {size_inch}\" {tipe}",
                    "aliases_json": [f"{merek} {tipe}", tipe],
                    "unit": "pcs",
                    "specs_json": {
                        "brand": merek,
                        "model": tipe,
                        "size_inch": size_inch,
                        "system_type": sys_t,
                    },
                    "unit_cost": harga_pcs,
                    "price_source": "SUPPLIER_PRICELIST",
                    "product_image_path": "/media/ro_membrane.jpeg",
                    "diagram_symbol_id": "ro_membrane",
                },
            )
            created.append(item)

        # Column F has FilmTec notes
        col_f = str(ws.cell(r, 6).value or "").strip()
        if "FILMTEC" in col_f.upper():
            price_f = _parse_rp_text(col_f.split("=")[-1] if "=" in col_f else col_f.split(":")[-1])
            if "BW30 PRO 400" in col_f.upper():
                model_name = "BW30 PRO-400"
                size_i, sys_t = 8, "BWRO"
            elif "BW30 PRO 4040" in col_f.upper():
                model_name = "BW30 PRO-4040"
                size_i, sys_t = 4, "BWRO"
            elif "SW30HRLE-4040" in col_f.upper():
                model_name = "SW30HRLE-4040"
                size_i, sys_t = 4, "SWRO"
            elif "SW30HRLE-400" in col_f.upper():
                model_name = "SW30HRLE-400"
                size_i, sys_t = 8, "SWRO"
            else:
                model_name = col_f[:40]
                size_i, sys_t = 8, "BWRO"
            if price_f > 0:
                item = _upsert_master_item(
                    db,
                    {
                        "sku_code": _slug_sku("MEM-FT", model_name, r),
                        "category_code": "09_MEMBRANE_HOUSING",
                        "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"],
                        "section_type": "RO_MAIN",
                        "standard_name": f"Membrane DuPont FilmTec {size_i}\" {model_name}",
                        "aliases_json": [f"FilmTec {model_name}", model_name],
                        "unit": "pcs",
                        "specs_json": {
                            "brand": "DuPont FilmTec",
                            "model": model_name,
                            "size_inch": size_i,
                            "system_type": sys_t,
                        },
                        "unit_cost": price_f,
                        "price_source": "SUPPLIER_PRICELIST",
                        "product_image_path": "/media/ro_membrane.jpeg",
                        "diagram_symbol_id": "ro_membrane",
                    },
                )
                created.append(item)
    return created


def _seed_valve_pricelist(db: Session) -> list[MasterItem]:
    path = RAW_DATA_DIR / "Pricelist Solenoid,Motorized and Pneumatic Valve.2026 (1).xlsx"
    if not path.exists():
        return []
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    created: list[MasterItem] = []
    # Solenoid Valves rows 5-9
    for r in range(5, 10):
        size = str(ws.cell(r, 3).value or "").strip()
        p_ss304 = ws.cell(r, 5).value
        if size and isinstance(p_ss304, (int, float)):
            created.append(
                _upsert_master_item(
                    db,
                    {
                        "sku_code": _slug_sku("VLV-SOL", f"SS304_{size}", r),
                        "category_code": "15_INSTRUMENT_VALVE",
                        "category_name": CATEGORY_NAME_MAP["15_INSTRUMENT_VALVE"],
                        "section_type": "RO_MAIN",
                        "standard_name": f"Solenoid Valve Normally Closed SS304 {size}",
                        "aliases_json": [f"Solenoid {size}"],
                        "unit": "pcs",
                        "specs_json": {"material": "SS304", "size_inch": size},
                        "unit_cost": float(p_ss304),
                        "price_source": "SUPPLIER_PRICELIST",
                    },
                )
            )
    # Motorized Ball Valves rows 14-25
    for r in range(14, 26):
        prod = str(ws.cell(r, 1).value or "").strip()
        size = str(ws.cell(r, 3).value or "").strip()
        conn = str(ws.cell(r, 4).value or "").strip()
        p304 = ws.cell(r, 5).value
        p316 = ws.cell(r, 6).value
        if prod and isinstance(p304, (int, float)):
            created.append(
                _upsert_master_item(
                    db,
                    {
                        "sku_code": _slug_sku("VLV-MOT304", f"{prod}_{conn}", r),
                        "category_code": "15_INSTRUMENT_VALVE",
                        "category_name": CATEGORY_NAME_MAP["15_INSTRUMENT_VALVE"],
                        "section_type": "RO_MAIN",
                        "standard_name": f"Motorized Ball Valve SS304 {prod} ({size}, {conn})",
                        "aliases_json": [f"Motorize ball valve ss304 {prod}"],
                        "unit": "pcs",
                        "specs_json": {"material": "SS304", "size_inch": size, "model": prod, "connection": conn},
                        "unit_cost": float(p304),
                        "price_source": "SUPPLIER_PRICELIST",
                    },
                )
            )
        if prod and isinstance(p316, (int, float)):
            created.append(
                _upsert_master_item(
                    db,
                    {
                        "sku_code": _slug_sku("VLV-MOT316", f"{prod}_{conn}", r),
                        "category_code": "15_INSTRUMENT_VALVE",
                        "category_name": CATEGORY_NAME_MAP["15_INSTRUMENT_VALVE"],
                        "section_type": "RO_MAIN",
                        "standard_name": f"Motorized Ball Valve SS316 {prod} ({size}, {conn})",
                        "aliases_json": [f"Motorize ball valve ss316 {prod}"],
                        "unit": "pcs",
                        "specs_json": {"material": "SS316", "size_inch": size, "model": prod, "connection": conn},
                        "unit_cost": float(p316),
                        "price_source": "SUPPLIER_PRICELIST",
                    },
                )
            )
    return created


def _map_row_to_category(row_num: int, name: str) -> tuple[str, str]:
    n = name.lower()
    if row_num <= 17:
        return ("01_SKID", "skid")
    if row_num <= 43:
        return ("02_PIPA_PVC", "pvc")
    if row_num <= 66:
        return ("03_PERMEATE_SS316", "permeate")
    if row_num <= 104:
        return ("04_INSTALASI_DISTRIBUSI", "distribusi_pipa")
    if row_num <= 146:
        return ("05_MATERIAL_PPR_HPP", "ppr_hpp")
    if row_num <= 152:
        return ("06_PRODUCT_TANK", "product_tank")
    if row_num <= 159:
        return ("07_KABEL_PANEL", "panel")
    if row_num <= 167:
        return ("08_HOUSING_CARTRIDGE", "cartridge")
    if row_num <= 181:
        return ("09_MEMBRANE_HOUSING", "membrane_housing")
    if row_num <= 197:
        return ("10_POMPA_MOTOR", "pump")
    if row_num <= 208:
        return ("11_FRP_MEDIA", "frp_media")
    if row_num <= 211:
        return ("12_CHEMICAL_DOSING", "dosing")
    if row_num <= 216:
        return ("13_CIP_SYSTEM", "cip")
    if row_num <= 222:
        return ("14_UV_STERILIZER", "uv")
    if row_num <= 233:
        return ("15_INSTRUMENT_VALVE", "instrument_valve")
    if row_num <= 240:
        return ("15_INSTRUMENT_VALVE", "pressure_gauge_flow")
    if row_num <= 248:
        return ("16_CAT_OZONE_LAIN_LABOR", "cat_jotun")
    if row_num <= 252:
        return ("16_CAT_OZONE_LAIN_LABOR", "biaya_lain")
    if row_num <= 260:
        return ("16_CAT_OZONE_LAIN_LABOR", "ozone")
    if "workshop" in n:
        return ("16_CAT_OZONE_LAIN_LABOR", "labor_workshop")
    return ("16_CAT_OZONE_LAIN_LABOR", "labor_field")


def _parse_excel_sheet_rows(
    ws_val,
    ws_formula,
    section_type: str,
    start_order: int = 1,
) -> list[dict[str, Any]]:
    rows_out: list[dict[str, Any]] = []
    current_sub_header = ""
    order = start_order

    for r in range(3, 265):
        name_raw = ws_val.cell(r, 2).value
        if name_raw is None:
            continue
        name = str(name_raw).strip()
        if not name:
            continue
        price_val = ws_val.cell(r, 3).value
        qty_val = ws_val.cell(r, 4).value
        note_val = ws_val.cell(r, 7).value
        formula_raw = ws_formula.cell(r, 3).value

        # Pure section header rows (no price and no qty)
        if price_val is None and qty_val is None:
            current_sub_header = name
            continue

        cat_code, subgroup = _map_row_to_category(r, name)
        unit_cost = float(price_val) if isinstance(price_val, (int, float)) else 0.0
        qty = float(qty_val) if isinstance(qty_val, (int, float)) else 0.0
        formula_note = str(formula_raw) if isinstance(formula_raw, str) and formula_raw.startswith("=") else ""
        source_url = str(note_val).strip() if note_val and str(note_val).strip().startswith("http") else None
        specs_note = ""
        if note_val and not source_url:
            specs_note = str(note_val).strip()
        elif current_sub_header and current_sub_header.lower() not in name.lower():
            specs_note = current_sub_header[:120]

        unit = "hari" if subgroup.startswith("labor_") else (
            "lot" if ("lot" in name.lower() or "ongkir" in name.lower() or "biaya" in name.lower()) else (
                "bag" if "bag" in name.lower() else (
                    "set" if "set" in name.lower() else "pcs"
                )
            )
        )

        # In reference project, keep rows with qty > 0 active; keep 0-qty template rows inactive unless needed
        is_active = qty > 0
        price_status = "ESTIMATE" if "ESTIMASI" in (name + " " + specs_note).upper() else (
            "NEEDS_MANUAL_QUOTE" if (is_active and unit_cost <= 0) else "CATALOG"
        )

        rows_out.append(
            {
                "row_num": r,
                "section_type": section_type,
                "category_code": cat_code,
                "category_name": CATEGORY_NAME_MAP[cat_code],
                "subgroup": subgroup,
                "sort_order": order,
                "item_name": name,
                "specs_note": specs_note,
                "qty": qty,
                "unit": unit,
                "unit_cost": unit_cost,
                "shipping_cost": 0.0,
                "power_kw": _infer_power_kw(name),
                "formula_note": formula_note,
                "price_status": price_status,
                "source_url": source_url,
                "is_active": is_active,
            }
        )
        order += 1
    return rows_out


def _seed_sub_assemblies(db: Session) -> None:
    if db.query(SubAssembly).count() > 0:
        return
    all_items = db.query(MasterItem).all()

    def find_first(substr: str, cat: str | None = None) -> MasterItem | None:
        s = substr.lower()
        for it in all_items:
            if cat and it.category_code != cat:
                continue
            if s in it.standard_name.lower():
                return it
        return None

    links = [
        ("Housing Membrane", "Packing Peti kayu", 0.5, "Packing kayu pelindung housing membrane"),
        ("Housing Membrane", "Grooving", 4.0, "Grooving konektor victaulic per housing"),
        ("FRP 3072", "RUNXIN Automatic Carbon Filter", 1.0, "Kepala valve otomatis Runxin F77B1"),
        ("FRP 3072", "Activated carbon filter Haycarb", 9.0, "Media karbon aktif 9 sak @25kg untuk FRP 3072"),
        ("Dosing Pump", "Material Instalasi", 1.0, "Pipa & valve injeksi dosing"),
        ("UV", "Stabilizer MATSUYAMA", 1.0, "AVR Stabilizer pelindung ballast lampu UV"),
    ]
    for p_kw, c_kw, mult, note in links:
        p_item = find_first(p_kw)
        c_item = find_first(c_kw)
        if p_item and c_item and p_item.id != c_item.id:
            db.add(
                SubAssembly(
                    parent_item_id=p_item.id,
                    child_item_id=c_item.id,
                    qty_multiplier=mult,
                    notes=note,
                )
            )


def _create_reference_project(
    db: Session,
    proposal_no: str,
    client_name: str,
    attn_name: str,
    project_date: str,
    system_type: str,
    capacity_m3_day: float,
    raw_tds_ppm: float,
    lab_params: dict[str, Any],
    projection_params: dict[str, Any],
    field_notes: dict[str, Any],
    active_modules: dict[str, bool],
    bom_rows: list[dict[str, Any]],
    narrative: dict[str, Any],
) -> Project:
    existing = db.query(Project).filter(Project.proposal_no == proposal_no).first()
    if existing:
        return existing

    # Ensure every unique item in BOM is linked to master_items
    master_by_name = {m.standard_name.lower(): m for m in db.query(MasterItem).all()}

    project = Project(
        proposal_no=proposal_no,
        client_name=client_name,
        attn_name=attn_name,
        project_date=project_date,
        system_type=system_type,
        capacity_m3_day=capacity_m3_day,
        raw_tds_ppm=raw_tds_ppm,
        lab_params_json=lab_params,
        projection_params_json=projection_params,
        field_notes_json=field_notes,
        active_modules_json=active_modules,
        pricing_mode="TIWA_ACTUAL",
        markup_material=1.8,
        markup_labor=2.0,
        include_ppn=True,
        narrative_json=narrative,
        status="APPROVED",
        is_reference=True,
    )
    db.add(project)
    db.flush()

    created_bom: list[ProjectBomItem] = []
    for idx, row in enumerate(bom_rows, 1):
        key = row["item_name"].lower()
        m_item = master_by_name.get(key)
        if not m_item:
            img_path, sym_id = _detect_image_and_symbol(row["item_name"], row["category_code"])
            fmin, fmax = _infer_flow_range(row["item_name"])
            m_item = MasterItem(
                sku_code=_slug_sku("TIWA", row["item_name"], len(master_by_name) + idx),
                category_code=row["category_code"],
                category_name=row["category_name"],
                section_type=row["section_type"],
                standard_name=row["item_name"],
                aliases_json=_infer_aliases(row["item_name"]),
                unit=row["unit"],
                specs_json={
                    "material": _infer_material(row["item_name"]),
                    "flow_m3h_min": fmin,
                    "flow_m3h_max": fmax,
                    "head_m": _infer_head_m(row["item_name"]),
                    "power_kw": row["power_kw"],
                    "formula_note": row["formula_note"],
                },
                unit_cost=row["unit_cost"],
                default_shipping_cost=row["shipping_cost"],
                price_source="HISTORICAL_HPP",
                source_url=row["source_url"],
                price_updated_at=datetime.now(timezone.utc),
                product_image_path=img_path,
                diagram_symbol_id=sym_id,
            )
            db.add(m_item)
            db.flush()
            master_by_name[key] = m_item

        b = ProjectBomItem(
            project_id=project.id,
            item_id=m_item.id,
            section_type=row["section_type"],
            category_code=row["category_code"],
            category_name=row["category_name"],
            subgroup=row["subgroup"],
            sort_order=row["sort_order"],
            item_name=row["item_name"],
            specs_note=row["specs_note"],
            qty=row["qty"],
            unit=row["unit"],
            unit_cost=row["unit_cost"],
            shipping_cost=row["shipping_cost"],
            power_kw=row["power_kw"],
            formula_note=row["formula_note"],
            price_status=row["price_status"],
            source_url=row["source_url"],
            is_active=row["is_active"],
        )
        db.add(b)
        created_bom.append(b)

    db.flush()
    project.summary_json = calculate_project_summary(project, created_bom)
    return project


def seed_all_tiwa_data(db: Session) -> dict[str, Any]:
    """Extract media assets, import all supplier pricelists, and seed 3 historical TiWA projects."""
    extracted_media = extract_media_assets()
    _seed_frp_pricelist(db)
    _seed_housing_pricelist(db)
    _seed_membrane_pricelist(db)
    _seed_valve_pricelist(db)

    hpp_path = RAW_DATA_DIR / "Rekap Harga Material FINNS BWRO 4M3 PER JAM 5000ppm.xlsx"
    if not hpp_path.exists():
        db.commit()
        return {"media": len(extracted_media), "master_items": db.query(MasterItem).count(), "projects": 0}

    wb_val = openpyxl.load_workbook(hpp_path, data_only=True)
    wb_frm = openpyxl.load_workbook(hpp_path, data_only=False)

    # 1. Seed Finns 96 CMD 2000 ppm + Distribution System
    rows_2000 = _parse_excel_sheet_rows(
        wb_val["Rekap RO 97 CMD 2000 (RO SAJA)"],
        wb_frm["Rekap RO 97 CMD 2000 (RO SAJA)"],
        section_type="RO_MAIN",
        start_order=1,
    )
    rows_dist = _parse_excel_sheet_rows(
        wb_val["Distribusi"],
        wb_frm["Distribusi"],
        section_type="DISTRIBUTION",
        start_order=1000,
    )
    # Keep only active rows for DISTRIBUTION section so sheet 4 isn't duplicated with 0-qty RO rows
    rows_dist_active = [r for r in rows_dist if r["is_active"]]

    _create_reference_project(
        db=db,
        proposal_no="BWRO 103/IX/2026",
        client_name="FINNS BEACH CLUB VIP AREA",
        attn_name="BAPAK SUJANA",
        project_date="29 SEPTEMBER 2026",
        system_type="BWRO",
        capacity_m3_day=96.0,
        raw_tds_ppm=2000.0,
        lab_params={
            "tds_ppm": 486.0,
            "turbidity_ntu": 3.0,
            "ph": 7.6,
            "iron_ppm": 0.028,
            "manganese_ppm": 0.032,
            "hardness_ppm": 85.0,
            "chlorine_ppm": 0.02,
            "coliform_cfu": 0.0,
            "aluminium_ppm": 0.015,
            "toc_ppm": 0.5,
            "sdi": 3.0,
            "sample_source_name": "AIR RO FBC KITCHEN",
            "lab_name": "Laboratorium Kesehatan Masyarakat Panureksa Utama",
            "lab_image_path": "/media/sample_lab_finns.png",
        },
        projection_params={
            "feed_flow_m3h": 8.0,
            "product_flow_m3h": 4.0,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 12.0,
            "feed_tds_ppm": 2000.0,
            "permeate_tds_ppm": 18.39,
            "membrane_brand": "DuPont FilmTec",
            "membrane_model": "BW30 PRO-400",
            "membrane_qty": 4,
            "pv_qty": 2,
            "elements_per_pv": 2,
            "lsi": 0.0,
            "sdsi": 0.0,
            "specific_energy_kwh_m3": 0.83,
        },
        field_notes={
            "power_supply": "3ph_380v",
            "is_coastal_corrosive": False,
            "raw_tank_included": False,
            "product_tank_included": True,
            "product_tank_capacity_l": 2000,
            "product_tank_qty": 5,
            "include_distribution_system": True,
            "blueprint_image_path": "/media/sample_blueprint_finns.png",
            "notes": "Dilengkapi sistem distribusi Jockey Pump SS316, UV Viqua VP 950 & Chlorine Dosing.",
        },
        active_modules={
            **DEFAULT_ACTIVE_MODULES,
            "sand_filter": False,
            "carbon_filter": True,
            "antiscalant_dosing": True,
            "cip_system": True,
            "ozone_generator": True,
            "distribution_pump": True,
            "uv_sterilizer": True,
            "post_chlorine_dosing": True,
            "pressure_tank": True,
        },
        bom_rows=[r for r in rows_2000 if r["is_active"]] + rows_dist_active,
        narrative={
            "advantages_summary": "Capable of handling raw water feed quality up to 2000 ppm TDS with Automatic Flushing, Siemens LOGO! PLC, and full SS316 Permeate & Distribution piping.",
            "treatment_justification": "Activated Carbon Filter (FRP 3072 + Haycarb) removes organic matter & residual chlorine; Antiscalant Dosing prevents membrane scaling; Ozone Generator & UV Sterilizer + Post-Chlorine ensure microbiological safety per Permenkes.",
        },
    )

    # 2. Seed Finns 96 CMD 5000 ppm (SS316 Upgrade)
    rows_5000 = _parse_excel_sheet_rows(
        wb_val["Rekap RO 97 CMD 5000 (RO SAJA)"],
        wb_frm["Rekap RO 97 CMD 5000 (RO SAJA)"],
        section_type="RO_MAIN",
        start_order=1,
    )
    _create_reference_project(
        db=db,
        proposal_no="BWRO 105/X/2026-R1",
        client_name="FINNS BEACH CLUB VIP AREA (5000 PPM)",
        attn_name="MANAGEMENT FINNS BEACH CLUB",
        project_date="15 OKTOBER 2026",
        system_type="BWRO",
        capacity_m3_day=96.0,
        raw_tds_ppm=5000.0,
        lab_params={
            "tds_ppm": 5000.0,
            "turbidity_ntu": 2.1,
            "ph": 7.4,
            "iron_ppm": 0.04,
            "manganese_ppm": 0.02,
            "hardness_ppm": 180.0,
            "chlorine_ppm": 0.05,
            "coliform_cfu": 0.0,
            "sdi": 3.0,
            "lab_image_path": "/media/sample_lab_finns.png",
        },
        projection_params={
            "feed_flow_m3h": 8.0,
            "product_flow_m3h": 4.0,
            "recovery_pct": 50.0,
            "feed_pressure_bar": 16.5,
            "feed_tds_ppm": 5000.0,
            "permeate_tds_ppm": 35.0,
            "membrane_brand": "LG",
            "membrane_model": "BW400R",
            "membrane_qty": 4,
            "pv_qty": 1,
            "elements_per_pv": 4,
            "lsi": 0.1,
        },
        field_notes={
            "power_supply": "3ph_380v",
            "is_coastal_corrosive": True,
            "raw_tank_included": False,
            "product_tank_included": True,
            "product_tank_capacity_l": 2000,
            "product_tank_qty": 5,
            "include_distribution_system": True,
            "blueprint_image_path": "/media/sample_blueprint_finns.png",
            "notes": "High-TDS 5000 ppm coastal area: All wetted parts & pumps upgraded to SS316 (indent 2 months).",
        },
        active_modules={
            **DEFAULT_ACTIVE_MODULES,
            "sand_filter": False,
            "carbon_filter": True,
            "antiscalant_dosing": True,
            "cip_system": True,
            "ozone_generator": True,
            "distribution_pump": True,
            "uv_sterilizer": True,
            "post_chlorine_dosing": True,
            "pressure_tank": True,
        },
        bom_rows=[r for r in rows_5000 if r["is_active"]] + rows_dist_active,
        narrative={
            "advantages_summary": "High-TDS 5000 ppm Brackish Water RO with full SS316 corrosion-resistant wetted parts (Feed Pump, HPP CDMF 15-14 SS316, CIP Pump SS316).",
            "treatment_justification": "TDS >= 3000 ppm triggers mandatory SS316 material upgrade on pumps, valves, and permeate lines to prevent pitting corrosion.",
        },
    )

    # 3. Seed Parewa Catering BWRO 6 CMD 2000 ppm (small scale reference)
    parewa_bom = [
        {"section_type": "RO_MAIN", "category_code": "01_SKID", "category_name": CATEGORY_NAME_MAP["01_SKID"], "subgroup": "skid", "sort_order": 1, "item_name": "Skid Frame Stainless Steel Compact 6 CMD", "specs_note": "Hollow SS 40x40 + finishing", "qty": 1, "unit": "lot", "unit_cost": 4500000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "02_PIPA_PVC", "category_name": CATEGORY_NAME_MAP["02_PIPA_PVC"], "subgroup": "pvc", "sort_order": 2, "item_name": "Paket Pipa & Fitting PVC AW 1\" (Install Pre-Treatment)", "specs_note": "Scale 6 CMD", "qty": 1, "unit": "lot", "unit_cost": 3500000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "03_PERMEATE_SS316", "category_name": CATEGORY_NAME_MAP["03_PERMEATE_SS316"], "subgroup": "permeate", "sort_order": 3, "item_name": "Paket Pipa & Fitting Permeate SS316 3/4\"", "specs_note": "Wetted parts SS316", "qty": 1, "unit": "lot", "unit_cost": 4800000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "05_MATERIAL_PPR_HPP", "category_name": CATEGORY_NAME_MAP["05_MATERIAL_PPR_HPP"], "subgroup": "ppr_hpp", "sort_order": 4, "item_name": "Paket Pipa & Fitting PPR PN20 1\" (Install HPP)", "specs_note": "High pressure line", "qty": 1, "unit": "lot", "unit_cost": 3200000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "07_KABEL_PANEL", "category_name": CATEGORY_NAME_MAP["07_KABEL_PANEL"], "subgroup": "panel", "sort_order": 5, "item_name": "Panel Kontrol RO Compact (PLC Siemens LOGO! + Proteksi)", "specs_note": "1-Phase 220V", "qty": 1, "unit": "set", "unit_cost": 9500000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "08_HOUSING_CARTRIDGE", "category_name": CATEGORY_NAME_MAP["08_HOUSING_CARTRIDGE"], "subgroup": "cartridge", "sort_order": 6, "item_name": "Housing cartridge Big Blue Transparan 20\" + Filter 5u & 1u", "specs_note": "Pre-RO Cartridge", "qty": 2, "unit": "set", "unit_cost": 1350000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "09_MEMBRANE_HOUSING", "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"], "subgroup": "membrane_housing", "sort_order": 7, "item_name": "Membrane LG BW4040R (4 inch)", "specs_note": "2 elements", "qty": 2, "unit": "pcs", "unit_cost": 1900000, "shipping_cost": 100000, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "09_MEMBRANE_HOUSING", "category_name": CATEGORY_NAME_MAP["09_MEMBRANE_HOUSING"], "subgroup": "membrane_housing", "sort_order": 8, "item_name": "Housing Membrane 4 inch 2 Element SS304 / FRP 300 Psi", "specs_note": "1 PV x 2 Els", "qty": 1, "unit": "unit", "unit_cost": 2650000, "shipping_cost": 100000, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "10_POMPA_MOTOR", "category_name": CATEGORY_NAME_MAP["10_POMPA_MOTOR"], "subgroup": "pump", "sort_order": 9, "item_name": "Feed Pump CNP CHLF 2-40 (1.5 m3/h @ 32m, 0.55kW, SS304)", "specs_note": "Feed Pump", "qty": 1, "unit": "unit", "unit_cost": 4200000, "shipping_cost": 150000, "power_kw": 0.55, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "10_POMPA_MOTOR", "category_name": CATEGORY_NAME_MAP["10_POMPA_MOTOR"], "subgroup": "pump", "sort_order": 10, "item_name": "HPP Pump CNP CDLF 2-13 (2 m3/h @ 85m, 1.1kW, SS304)", "specs_note": "High Pressure Pump", "qty": 1, "unit": "unit", "unit_cost": 7800000, "shipping_cost": 150000, "power_kw": 1.1, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "11_FRP_MEDIA", "category_name": CATEGORY_NAME_MAP["11_FRP_MEDIA"], "subgroup": "frp_media", "sort_order": 11, "item_name": "FRP 1465 Cap. 1,9 - 2,4 m3'jam (Opening 2,5\", 150 Psi)", "specs_note": "Carbon Filter Vessel", "qty": 1, "unit": "unit", "unit_cost": 1192500, "shipping_cost": 150000, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "11_FRP_MEDIA", "category_name": CATEGORY_NAME_MAP["11_FRP_MEDIA"], "subgroup": "frp_media", "sort_order": 12, "item_name": "Activated carbon filter Haycarb @25kg / bag", "specs_note": "Media Carbon", "qty": 3, "unit": "bag", "unit_cost": 980000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "15_INSTRUMENT_VALVE", "category_name": CATEGORY_NAME_MAP["15_INSTRUMENT_VALVE"], "subgroup": "pressure_gauge_flow", "sort_order": 13, "item_name": "Pressure Gauge, Flow Meter & In-line TDS Monitor", "specs_note": "1 Lot Instrumentation", "qty": 1, "unit": "lot", "unit_cost": 2850000, "shipping_cost": 0, "power_kw": 0, "formula_note": "", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "16_CAT_OZONE_LAIN_LABOR", "category_name": CATEGORY_NAME_MAP["16_CAT_OZONE_LAIN_LABOR"], "subgroup": "labor_workshop", "sort_order": 14, "item_name": "Pekerjaan di workshop 5 hari x 2 orang", "specs_note": "Workshop assembly", "qty": 5, "unit": "hari", "unit_cost": 400000, "shipping_cost": 0, "power_kw": 0, "formula_note": "=200000*2", "price_status": "CATALOG", "source_url": None, "is_active": True},
        {"section_type": "RO_MAIN", "category_code": "16_CAT_OZONE_LAIN_LABOR", "category_name": CATEGORY_NAME_MAP["16_CAT_OZONE_LAIN_LABOR"], "subgroup": "labor_field", "sort_order": 15, "item_name": "Installasi di lapangan 5 hari x 3 orang", "specs_note": "Site commissioning", "qty": 5, "unit": "hari", "unit_cost": 750000, "shipping_cost": 0, "power_kw": 0, "formula_note": "=250000*3", "price_status": "CATALOG", "source_url": None, "is_active": True},
    ]
    _create_reference_project(
        db=db,
        proposal_no="BWRO 088/X/2026",
        client_name="PT PAREWA KATERING",
        attn_name="TIM ENGINEERING PAREWA",
        project_date="15 OKTOBER 2026",
        system_type="BWRO",
        capacity_m3_day=6.0,
        raw_tds_ppm=2000.0,
        lab_params={
            "tds_ppm": 2000.0,
            "turbidity_ntu": 0.8,
            "ph": 6.9,
            "iron_ppm": 0.03,
            "manganese_ppm": 0.02,
            "hardness_ppm": 45.0,
            "chlorine_ppm": 0.15,
            "coliform_cfu": 0.0,
            "sdi": 2.5,
        },
        projection_params={
            "feed_flow_m3h": 1.0,
            "product_flow_m3h": 0.25,
            "recovery_pct": 25.0,
            "feed_pressure_bar": 7.4,
            "feed_tds_ppm": 2000.0,
            "permeate_tds_ppm": 31.37,
            "membrane_brand": "DuPont FilmTec",
            "membrane_model": "BW30-4040",
            "membrane_qty": 2,
            "pv_qty": 1,
            "elements_per_pv": 2,
            "lsi": 0.0,
        },
        field_notes={
            "power_supply": "1ph_220v",
            "is_coastal_corrosive": False,
            "raw_tank_included": False,
            "product_tank_included": False,
            "product_tank_capacity_l": 1000,
            "product_tank_qty": 1,
            "include_distribution_system": False,
            "notes": "Compact 6 CMD BWRO unit with 2x4040 membranes.",
        },
        active_modules={
            **DEFAULT_ACTIVE_MODULES,
            "sand_filter": False,
            "carbon_filter": True,
            "antiscalant_dosing": False,
            "cip_system": False,
            "ozone_generator": False,
            "product_tank": False,
        },
        bom_rows=parewa_bom,
        narrative={
            "advantages_summary": "Compact 6 M3/Day BWRO system engineered for 1-phase 220V kitchen & catering water supply.",
            "treatment_justification": "Activated Carbon 1465 protects BW30-4040 membranes from chlorine; compact SS304 pumps keep capex optimal for 2000 ppm raw water.",
        },
    )

    _seed_sub_assemblies(db)
    db.commit()

    return {
        "media": len(extracted_media),
        "master_items": db.query(MasterItem).count(),
        "sub_assemblies": db.query(SubAssembly).count(),
        "projects": db.query(Project).count(),
    }
