"""Idempotent 2026 CNP Pump Catalog & Pricelist ingestion for TiWA RO Automation.

1. Upserts all CNP Pump 2026 Pricelist items (enriched with CHLF 50Hz and CDM/CDMF 50Hz
   technical specs) into `tiwa_ro.db` (`master_items` table, `price_source="SUPPLIER_PRICELIST"`)
   without touching existing `HISTORICAL_HPP` rows or existing projects.
2. Ingests the technical pump catalogs (`50 HZ CNP PUMP CHLF ONLY` and `CNP CDM CDMF 50Hz`)
   plus a structured 2026 CNP Pricelist reference into `rag_knowledge.db` (FTS5 + embeddings).

Usage:
    py -3.11 backend/scripts/ingest_cnp_catalogs.py
    py -3.11 backend/scripts/ingest_cnp_catalogs.py --skip-embed
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func  # noqa: E402

from app.config import RAG_DB_PATH  # noqa: E402
from app.constants import CATEGORY_NAME_MAP  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import MasterItem, utcnow  # noqa: E402
from app.services.rag_db import (  # noqa: E402
    RagDatabase,
    compute_content_hash,
    detect_has_table,
)
from app.services.rag_embeddings import (  # noqa: E402
    DEFAULT_BATCH_SIZE,
    DEFAULT_MAX_RPD,
    DEFAULT_MAX_TPM,
    embed_pending_chunks,
)
from app.services.rag_parser import _chunk_markdown_block, parse_pdf_to_chunks_v2  # noqa: E402

KNOWLEDGE_DIR = BACKEND_DIR / "assets" / "knowledge"
PRICELIST_JSON_PATH = KNOWLEDGE_DIR / "cnp_pricelist_2026.json"
CHLF_SPECS_JSON_PATH = KNOWLEDGE_DIR / "cnp_chlf_50hz_specs.json"
CDM_SPECS_JSON_PATH = KNOWLEDGE_DIR / "cnp_cdm_cdmf_specs.json"
CDM_RAG_INDEX_PATH = KNOWLEDGE_DIR / "cnp_cdm_cdmf_rag_index.json"
DEFAULT_CDM_PDF_PATH = Path(r"C:\Users\Maliqy IT\Downloads\CNP CDM CDMF 50Hz pdfgear.pdf")
DEFAULT_CHLF_PDF_PATH = Path(r"C:\Users\Maliqy IT\Downloads\50 HZ CNP PUMP CHLF ONLY pdfgear.pdf")

CHLF_PORTS = {
    "2": ("G1", "G1"),
    "4": ("G1 1/4", "G1"),
    "8": ("G1 1/2", "G1 1/4"),
    "12": ("G1 1/2", "G1 1/2"),
    "16": ("G2", "G2"),
    "20": ("G2", "G2"),
}


def _slug(text: str, max_len: int = 80) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")[:max_len]


def _parse_idr(cell: Any) -> float | None:
    if not cell:
        return None
    s = str(cell).strip()
    if s in ("*", "-", "—", "N/A", ""):
        return None
    if not re.search(r"(?:rp\.?\s*)?\d[\d.,]{3,}", s, re.I):
        return None
    cleaned = re.sub(r"(?i)rp\.?", "", s).strip()
    cleaned = re.sub(r"[^\d.,]", "", cleaned).strip(".,")
    if not cleaned:
        return None
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?", cleaned):
        cleaned = cleaned.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "").replace(".", "")
    try:
        v = float(cleaned)
        return v if v >= 1000.0 else None
    except ValueError:
        return None


def _is_price_col(hdr: str, sample_vals: list[str]) -> bool:
    hl = hdr.lower()
    price_markers = (
        "price", "harga", "phase", "ph", "ss304", "ss316", "ss904", "ht200",
        "ht2000", "fluorin", "dol", "star delta", "pump", "qdc", "elbow",
        "motor", "1 unit", ">5", "pvc", "316ss", "pvdf", "viscosity",
        "sizing", "mixture", "biasa", "gepeng", "pc", "set", "flange",
        "bolt", "net", "e/a", "coupling", "body", "impeller",
    )
    if any(k in hl for k in price_markers):
        if any(_parse_idr(v) is not None for v in sample_vals):
            return True
    price_hits = sum(
        1 for v in sample_vals if isinstance(v, str) and ("rp" in v.lower() or _parse_idr(v) is not None)
    )
    return price_hits >= max(1, len(sample_vals) // 3) and any("rp" in str(v).lower() for v in sample_vals)


def _parse_flow_head(txt: str) -> tuple[float | None, float | None]:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*m3/h\s*@\s*(\d+(?:[.,]\d+)?)\s*m", txt, re.I)
    if not m:
        return None, None
    return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))


def _parse_kw(txt: Any) -> float | None:
    s = str(txt or "").strip().replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def _detect_category(pdf_page: int, series: str, cat_hdr: str, sub: str, name: str) -> str:
    combo = f"{series} {cat_hdr} {sub} {name}".lower()
    if pdf_page in (118, 119) or "gm pump" in combo or "gb pump" in combo or "dosing" in combo:
        return "12_CHEMICAL_DOSING"
    if "float switch" in combo:
        return "06_PRODUCT_TANK"
    if any(k in combo for k in ("pressure gauge", "condor", "pressure control", "mdr", "eds 16", "ev4")):
        return "15_INSTRUMENT_VALVE"
    if any(k in combo for k in ("pressure tank", "pew", "c2b", "vt-", "t5 (5way)")) or "gc" in series.lower():
        return "04_INSTALASI_DISTRIBUSI"
    if pdf_page == 138 or ("flange" in combo and "rubber gasket" in combo):
        return "05_MATERIAL_PPR_HPP"
    if pdf_page in (80, 81, 91, 92, 121, 122, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137):
        panel_keys = (
            "inverter", "controller", "control box", "capacitor", "overload",
            "cable", "touch screen", "relay", "starter", "wld", "b503",
            "b603", "b801", "b2000", "nfk-3bx", "sline", "kz", "m18b",
            "wlc", "keypad", "submonitor", "anode",
        )
        if any(k in combo for k in panel_keys):
            return "07_KABEL_PANEL"
        if "pressure tank" in combo:
            return "04_INSTALASI_DISTRIBUSI"
    if any(k in combo for k in ("inverter", "frequency inverter", "controller", "control box", "touch screen")):
        if not any(k in combo for k in ("chl", "cdlf", "cdmf", "sj", "pump")):
            return "07_KABEL_PANEL"
    return "10_POMPA_MOTOR"


def _pick_image_and_symbol(cat_code: str, name: str) -> tuple[str | None, str | None]:
    n = name.lower()
    if cat_code == "10_POMPA_MOTOR":
        if any(k in n for k in ("cdmf", "cdlf", "cdh", "vmhp", "hp32", "hp42", "high pressure")):
            return ("/media/hpp_pump.jpeg", "pump_hpp")
        return ("/media/feed_pump.jpeg", "pump_centrifugal")
    if cat_code == "12_CHEMICAL_DOSING":
        return ("/media/dosing_pump.png", "dosing_pump")
    if cat_code == "04_INSTALASI_DISTRIBUSI":
        return ("/media/pressure_tank.jpeg", "pressure_tank")
    if cat_code == "06_PRODUCT_TANK":
        return ("/media/product_tank.png", "storage_tank")
    if cat_code == "07_KABEL_PANEL":
        if any(k in n for k in ("inverter", "vfd", "wld", "b503", "b603", "b801")):
            return ("/media/vfd_schneider.png", "control_panel")
        return ("/media/panel_box.png", "control_panel")
    if cat_code == "15_INSTRUMENT_VALVE":
        if "gauge" in n:
            return ("/media/pressure_gauge.jpg", "pressure_gauge")
        return ("/media/pressure_switch.jpeg", "pressure_switch")
    if cat_code == "05_MATERIAL_PPR_HPP":
        return ("/media/fittings_hardware.png", None)
    return (None, None)


def _load_tech_lookups() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    chlf_specs: dict[str, dict[str, Any]] = {}
    if CHLF_SPECS_JSON_PATH.exists():
        for p in json.loads(CHLF_SPECS_JSON_PATH.read_text(encoding="utf-8")):
            for r in p.get("performance_rows", []):
                m = re.sub(r"\(T\)", "", r["model"].upper()).strip()
                sm = re.search(r"CHLF(\d+)-", m)
                inlet, outlet = CHLF_PORTS.get(sm.group(1), (None, None)) if sm else (None, None)
                chlf_specs[m] = {
                    k: v
                    for k, v in {
                        "kw": r.get("kw"),
                        "hp": r.get("hp"),
                        "q_h_points": r.get("q_h_points"),
                        "weight_kg": r.get("weight_kg"),
                        "inlet": inlet,
                        "outlet": outlet,
                        "max_pressure_bar": 10,
                    }.items()
                    if v is not None
                }

    cdm_specs: dict[str, dict[str, Any]] = {}
    if CDM_SPECS_JSON_PATH.exists():
        cdm_specs = json.loads(CDM_SPECS_JSON_PATH.read_text(encoding="utf-8"))

    return chlf_specs, cdm_specs


def build_cnp_catalog_items() -> list[dict[str, Any]]:
    pages = json.loads(PRICELIST_JSON_PATH.read_text(encoding="utf-8"))
    chlf_specs, cdm_specs = _load_tech_lookups()

    items: list[dict[str, Any]] = []
    for p in pages:
        pdf_p = int(p["pdf_page"])
        series = (p.get("series") or "").strip()
        cat_hdr = (p.get("category_header") or "").strip()
        hz = "60Hz" if ("60hz" in cat_hdr.lower() or pdf_p in (8, 9)) else (
            "50Hz" if ("50hz" in cat_hdr.lower() or pdf_p in (6, 7)) else ""
        )
        sj_motor_brand = (
            "Franklin Motor" if 68 <= pdf_p <= 77
            else ("PM Technology Motor" if 82 <= pdf_p <= 88
                  else ("ROTOR Motor" if 93 <= pdf_p <= 97 else ""))
        )

        for ti, t in enumerate(p.get("tables") or []):
            hdrs = [str(h).strip() for h in (t.get("headers") or [])]
            rows = t.get("rows") or []
            sub = (t.get("subtitle") or "").strip()
            if not hdrs or not rows:
                continue

            # Transposed engine spec tables (p139..p142)
            if hdrs[0].upper() == "MODEL" and any(
                r and ("complete unit" in str(r[0]).lower() or "price list" in str(r[0]).lower())
                for r in rows
            ):
                price_row = next(
                    (
                        r for r in reversed(rows)
                        if r and ("complete unit" in str(r[0]).lower() or "price list" in str(r[0]).lower())
                    ),
                    None,
                )
                if price_row:
                    for col_i in range(1, len(hdrs)):
                        m_name = hdrs[col_i]
                        pr = _parse_idr(price_row[col_i]) if col_i < len(price_row) else None
                        if not pr:
                            continue
                        sp = {str(r[0]): str(r[col_i]) for r in rows[:-1] if len(r) > col_i}
                        items.append({
                            "cat": "10_POMPA_MOTOR",
                            "name": f"Engine Fire Pump CNP/ROTOR {m_name}",
                            "unit_cost": pr,
                            "unit": "unit",
                            "aliases": [f"ROTOR {m_name}", f"Engine Fire Pump {m_name}"],
                            "specs": {"brand": "CNP / ROTOR", "pricelist_year": 2026, "inc_ppn": True, "model": m_name, **sp},
                        })
                continue

            # Vertical key-value table p143 (JBQ6.3/13.3)
            if hdrs == ["SPECIFICATION", "DETAILS"]:
                kv = {str(r[0]).strip(): str(r[1]).strip() for r in rows if len(r) >= 2}
                pr = _parse_idr(kv.get("PRICE LIST", ""))
                if pr:
                    m_name = kv.get("MODEL", sub or series)
                    items.append({
                        "cat": "10_POMPA_MOTOR",
                        "name": f"Portable Engine Fire Pump CNP {m_name} ({kv.get('MAX FLOW','')}, {kv.get('MAX HEAD','')})",
                        "unit_cost": pr,
                        "unit": "unit",
                        "aliases": [f"CNP {m_name}", m_name],
                        "specs": {"brand": "CNP", "pricelist_year": 2026, "inc_ppn": True, **kv},
                    })
                continue

            # Paired dual-column Capacitor table p081.0
            if len(hdrs) == 4 and "Starting Capacitor" in hdrs[0]:
                for r in rows:
                    for idx_d, idx_p, kind in [(0, 1, "Starting Capacitor"), (2, 3, "Running Capacitor")]:
                        if idx_p < len(r):
                            pr = _parse_idr(r[idx_p])
                            desc = str(r[idx_d]).strip()
                            if pr and desc and desc not in ("*", "-"):
                                items.append({
                                    "cat": "07_KABEL_PANEL",
                                    "name": f"Franklin {kind} ({desc})",
                                    "unit_cost": pr,
                                    "unit": "pcs",
                                    "aliases": [f"Franklin {kind}", desc],
                                    "specs": {"brand": "Franklin Electric", "pricelist_year": 2026, "inc_ppn": True, "type": kind, "desc": desc},
                                })
                continue

            # p080.3 RELAY
            if pdf_p == 80 and ti == 3:
                for r in rows:
                    pr = _parse_idr(r[1]) if len(r) > 1 else None
                    if pr:
                        items.append({
                            "cat": "07_KABEL_PANEL",
                            "name": f"Franklin Relay {hdrs[0]} ({r[0]})",
                            "unit_cost": pr,
                            "unit": "pcs",
                            "aliases": ["Franklin Relay", str(r[0])],
                            "specs": {"brand": "Franklin Electric", "pricelist_year": 2026, "inc_ppn": True, "part_code": hdrs[0], "rating": str(r[0])},
                        })
                continue

            # Standard tabular pricelist
            price_col_indices: list[int] = []
            for ci, h in enumerate(hdrs):
                col_vals = [str(r[ci]) if ci < len(r) else "" for r in rows]
                if _is_price_col(h, col_vals):
                    price_col_indices.append(ci)
            if not price_col_indices:
                continue

            bulk_col = None
            if any("1 unit" in hdrs[ci].lower() for ci in price_col_indices) and any(">5" in hdrs[ci].lower() for ci in price_col_indices):
                bulk_col = next(ci for ci in price_col_indices if ">5" in hdrs[ci].lower())
                price_col_indices = [ci for ci in price_col_indices if ci != bulk_col]

            set_col = None
            if any(hdrs[ci].upper() in ("PC", "PRICE PC") for ci in price_col_indices) and any(hdrs[ci].upper() in ("SET", "PRICE SET") for ci in price_col_indices):
                set_col = next(ci for ci in price_col_indices if hdrs[ci].upper() in ("SET", "PRICE SET"))
                price_col_indices = [ci for ci in price_col_indices if ci != set_col]

            for r in rows:
                if not r:
                    continue
                attrs = {
                    hdrs[ci]: str(r[ci]).strip()
                    for ci in range(len(hdrs))
                    if ci not in price_col_indices and ci != bulk_col and ci != set_col and ci < len(r)
                }
                valid_prices = [
                    (ci, hdrs[ci], pr)
                    for ci in price_col_indices
                    if ci < len(r) and (pr := _parse_idr(r[ci])) is not None
                ]
                if not valid_prices:
                    continue

                model_val = ""
                for k in (
                    "Model", "MODEL", "Type", "TYPE", "TYPE BARU", "Model NEW",
                    "New Type", "NEW TYPE", "Model No", "Product Code", "TYPE / CODE",
                    "Part Name", "ITEM", "SPECIFICATION", "DESCRIPTION",
                    "PART NAME", "PRODUCT NAME", "4 OM",
                ):
                    if k in attrs and attrs[k] not in ("", "-", "*"):
                        model_val = attrs[k]
                        break
                if not model_val:
                    model_val = next((v for v in attrs.values() if v and v not in ("-", "*")), "")
                if not model_val:
                    continue

                extra_desc = ""
                if "Part Name" in attrs and "Type" in attrs and attrs["Type"] not in ("", "-"):
                    model_val = f"{attrs['Part Name']} {attrs['Type']}"
                    extra_desc = attrs.get("Spesifikasi", "")
                elif "PART NAME" in attrs and "PART NUMBER" in attrs:
                    model_val = f"{attrs.get('TYPE', series)} {attrs['PART NAME']} ({attrs['PART NUMBER']})"
                elif "PRODUCT NAME" in attrs and "SPEC" in attrs:
                    model_val = f"{attrs['PRODUCT NAME']} {attrs['SPEC']}"
                elif "Model No" in attrs and "TYPE" in attrs:
                    model_val = f"{attrs['TYPE']} ({attrs['Model No']})"
                elif "Model No" in attrs and "DESCRIPTION" in attrs:
                    model_val = f"{attrs['DESCRIPTION']} ({attrs['Model No']})"
                elif "Product Code" in attrs and "Description" in attrs:
                    model_val = f"{attrs['Description']} ({attrs['Product Code']})"
                elif "Type Lama" in attrs and "Type Baru" in attrs:
                    model_val = attrs["Type Baru"] if attrs["Type Baru"] not in ("", "-", "*") else attrs["Type Lama"]
                elif "OLD" in attrs and "NEW" in attrs:
                    model_val = attrs["NEW"] if attrs["NEW"] not in ("", "-", "*") else attrs["OLD"]
                elif "Model OLD" in attrs and "Model NEW" in attrs:
                    model_val = attrs["Model NEW"] if attrs["Model NEW"] not in ("", "-", "*") else attrs["Model OLD"]
                elif "OLD TYPE" in attrs and "NEW TYPE" in attrs:
                    model_val = f"{attrs['NEW TYPE']} ({attrs['OLD TYPE']})"
                elif "POWER (KW)" in attrs and len(attrs) == 1:
                    model_val = f"Motor Pompa {sub or series} {attrs['POWER (KW)']} kW"
                elif pdf_p == 124 and "Code" in attrs:
                    model_val = f"Pressure Switch Condor {model_val} ({attrs['Code']})"
                elif pdf_p == 125 and "Description" in attrs:
                    model_val = f"Pressure Tank {model_val} - {attrs['Description']}"
                elif pdf_p == 123:
                    model_val = f"Pressure Control CNP {model_val}"

                kw_val = None
                for k, v in attrs.items():
                    kl = k.lower()
                    if "kw" in kl and "hp" not in kl:
                        kw_val = _parse_kw(v)
                        if kw_val is not None:
                            break
                    elif "hp/kw" in kl:
                        parts_kw = v.replace(",", ".").split("/")
                        if len(parts_kw) == 2:
                            kw_val = _parse_kw(parts_kw[1])
                if kw_val is None and "Power HP" in attrs:
                    hp = _parse_kw(attrs["Power HP"])
                    if hp:
                        kw_val = round(hp * 0.746, 2)

                fh_str = ""
                flow_val, head_val = None, None
                for k, v in attrs.items():
                    if "flow" in k.lower() or "effeciency" in k.lower() or "efficiency" in k.lower():
                        fh_str = v
                        flow_val, head_val = _parse_flow_head(v)
                        break
                if flow_val is None and "Q (m3/h)" in attrs and "H (m)" in attrs:
                    try:
                        flow_val = float(attrs["Q (m3/h)"].replace(",", "."))
                        head_val = float(attrs["H (m)"].replace(",", "."))
                        fh_str = f"{flow_val:g} m3/h @ {head_val:g} m"
                    except ValueError:
                        pass
                if not fh_str and "FLOW (L/h)" in attrs:
                    fh_str = f"{attrs['FLOW (L/h)']} L/h @ {attrs.get('PRESSURE (Mpa)', '')} MPa"

                for _, col_hdr, pr in valid_prices:
                    variant_label = col_hdr.strip()
                    item_model = model_val
                    if pdf_p == 138 and ti == 0:
                        if "BOLT" in col_hdr.upper():
                            item_model = f"Bolt & Nut Flange CNP {attrs.get('SPECIFICATION','')} ({attrs.get('SPEC & QTY of BOLT & NUT','')})"
                            variant_label = attrs.get("MATERIAL", "")
                        else:
                            item_model = f"Flange CNP {attrs.get('MATERIAL','')} {attrs.get('SPECIFICATION','')}"
                            variant_label = ""
                    elif pdf_p == 138 and ti == 1:
                        item_model = f"Flange Rubber Gasket CNP {attrs.get('MATERIAL','')} {attrs.get('ITEM','')} ({attrs.get('SPECIFICATION','')})"
                        variant_label = ""

                    cat_code = _detect_category(pdf_p, series, cat_hdr, sub, item_model)

                    # Disambiguate SJ submersible pump motor brands
                    eff_variant = variant_label
                    if sj_motor_brand:
                        if variant_label.lower() == "pump":
                            eff_variant = "Bare Pump"
                        else:
                            eff_variant = f"{sj_motor_brand} - {variant_label}"

                    parts: list[str] = []
                    if cat_code == "10_POMPA_MOTOR" and not item_model.lower().startswith(("cnp", "franklin", "rotor", "pm ", "pompa", "motor")):
                        if "franklin" in (series + sub).lower():
                            parts.append("Franklin")
                        elif "rotor" in (series + sub).lower():
                            parts.append("ROTOR")
                        else:
                            parts.append("Pompa CNP")
                    elif cat_code == "12_CHEMICAL_DOSING" and "dosing" not in item_model.lower():
                        parts.append("Dosing Pump CNP")

                    parts.append(item_model)
                    if hz and hz not in item_model:
                        parts.append(hz)
                    if kw_val is not None and f"{kw_val:g}kw" not in item_model.lower().replace(" ", ""):
                        parts.append(f"{kw_val:g} kW")
                    if fh_str and fh_str not in item_model:
                        parts.append(f"({fh_str})")

                    if eff_variant:
                        low_v = eff_variant.lower()
                        if low_v in ("pump body ss304",):
                            parts.append("[Bare Pump Only SS304]")
                        elif low_v in ("ss304", "ss304 c/w motor", "pump + motor cnp"):
                            parts.append("[3 Phase SS304]")
                        elif low_v not in ("price", "harga", "harga netto", "price (for 1 pc)", "1 unit"):
                            parts.append(f"[{eff_variant}]")

                    if extra_desc and extra_desc not in item_model:
                        parts.append(f"- {extra_desc}")

                    std_name = re.sub(r"\s+", " ", " ".join(parts)).strip()[:400]

                    specs: dict[str, Any] = {
                        "brand": "CNP",
                        "pricelist_year": 2026,
                        "pricelist_effective": "Juli 2026",
                        "inc_ppn": True,
                        "pdf_page": pdf_p,
                        "series": series,
                        "subtitle": sub,
                        "variant": eff_variant,
                    }
                    if kw_val is not None:
                        specs["power_kw"] = kw_val
                    if flow_val is not None:
                        specs["flow_m3h_min"] = flow_val
                        specs["flow_m3h_max"] = flow_val
                    if head_val is not None:
                        specs["head_m"] = head_val
                    if bulk_col is not None and bulk_col < len(r):
                        bp = _parse_idr(r[bulk_col])
                        if bp:
                            specs["bulk_price_gt5"] = bp
                    if set_col is not None and set_col < len(r):
                        sp = _parse_idr(r[set_col])
                        if sp:
                            specs["set_price"] = sp
                    if any("ss316" in x.lower() or "316ss" in x.lower() for x in (col_hdr, sub, item_model)):
                        specs["material"] = "SS316"
                    elif any("ss304" in x.lower() or "chlf" in x.lower() or "cdlf" in x.lower() or "cdmf" in x.lower() for x in (col_hdr, sub, item_model)):
                        specs["material"] = "SS304"
                    elif "ss904" in col_hdr.lower():
                        specs["material"] = "SS904L"

                    # Technical catalog enrichment (CHLF 50Hz & CDM/CDMF 50Hz)
                    norm_m = re.sub(r"\s+", "", item_model.upper())
                    if norm_m in chlf_specs:
                        specs.update(chlf_specs[norm_m])
                        specs["tech_catalog"] = "50 HZ CNP PUMP CHLF ONLY"
                    cdm_m = re.match(r"CDM[F]?(\d+-\d+(?:-\d+)?(?:-[A-Z])?)", norm_m)
                    if cdm_m and cdm_m.group(1) in cdm_specs:
                        specs["q_h_points"] = cdm_specs[cdm_m.group(1)]["q_h_points"]
                        specs["hp"] = cdm_specs[cdm_m.group(1)]["hp"]
                        specs["tech_catalog"] = "CNP CDM CDMF 50Hz"

                    aliases = list(dict.fromkeys([a for a in (item_model, norm_m if norm_m != item_model else "", series) if a]))
                    items.append({
                        "cat": cat_code,
                        "name": std_name,
                        "unit_cost": pr,
                        "unit": "unit" if cat_code in ("10_POMPA_MOTOR", "12_CHEMICAL_DOSING") else "pcs",
                        "aliases": aliases,
                        "specs": specs,
                    })

    # Deduplicate by normalized lower standard_name (preserving first/canonical occurrence)
    deduped: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for it in items:
        key = it["name"].lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        deduped.append(it)
    return deduped


def upsert_cnp_catalog_to_db() -> dict[str, int]:
    rows = build_cnp_catalog_items()
    db = SessionLocal()
    inserted = 0
    updated = 0
    try:
        existing_all = db.query(MasterItem).all()
        by_sku = {it.sku_code: it for it in existing_all}
        by_supplier_name = {
            it.standard_name.lower(): it
            for it in existing_all
            if it.price_source == "SUPPLIER_PRICELIST"
        }

        used_skus = set(by_sku.keys())
        for idx, r in enumerate(rows, start=1):
            cat_code = r["cat"]
            std_name = r["name"]
            h = hashlib.sha1(std_name.encode("utf-8")).hexdigest()[:6].upper()
            sku_base = f"CNP26-{cat_code.split('_')[0]}-{_slug(std_name, 75)}-{h}"[:120]
            img_path, sym_id = _pick_image_and_symbol(cat_code, std_name)

            existing = by_sku.get(sku_base) or by_supplier_name.get(std_name.lower())
            if existing:
                # Never overwrite HISTORICAL_HPP items
                if existing.price_source != "SUPPLIER_PRICELIST":
                    continue
                existing.category_code = cat_code
                existing.category_name = CATEGORY_NAME_MAP[cat_code]
                existing.standard_name = std_name
                existing.unit = r["unit"]
                existing.unit_cost = float(r["unit_cost"])
                existing.aliases_json = r.get("aliases", [])
                existing.specs_json = r.get("specs", {})
                existing.price_updated_at = utcnow()
                if img_path:
                    existing.product_image_path = img_path
                if sym_id:
                    existing.diagram_symbol_id = sym_id
                updated += 1
                continue

            sku = sku_base
            if sku in used_skus:
                sku = f"{sku_base[:110]}-{idx}"
            used_skus.add(sku)

            item = MasterItem(
                sku_code=sku,
                category_code=cat_code,
                category_name=CATEGORY_NAME_MAP[cat_code],
                section_type="RO_MAIN",
                standard_name=std_name,
                aliases_json=r.get("aliases", []),
                unit=r["unit"],
                specs_json=r.get("specs", {}),
                unit_cost=float(r["unit_cost"]),
                price_source="SUPPLIER_PRICELIST",
                price_updated_at=utcnow(),
                product_image_path=img_path,
                diagram_symbol_id=sym_id,
            )
            db.add(item)
            by_sku[sku] = item
            by_supplier_name[std_name.lower()] = item
            inserted += 1

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return {"total_catalog_rows": len(rows), "inserted": inserted, "updated": updated}


def _build_chlf_rag_doc() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    chlf_pages = json.loads(CHLF_SPECS_JSON_PATH.read_text(encoding="utf-8"))
    doc_id = "CNP-CHLF-50HZ"
    doc_title = "CNP CHLF / CHLF(T) 50Hz Horizontal Multistage Pump Technical Catalog"
    form_no = "CNP-CHLF-50Hz"
    revision = "50Hz"

    chunks: list[dict[str, Any]] = []
    seq = 0
    for p in chlf_pages:
        pno = int(p["pdf_page"])
        sec = str(p.get("section_title") or doc_title).strip()
        md = str(p.get("markdown") or "").strip()
        if not md:
            continue
        for piece in _chunk_markdown_block(md):
            seq += 1
            ext_id = f"{doc_id}-p{pno}-{seq}"
            chunks.append({
                "id": ext_id,
                "external_id": ext_id,
                "doc_id": doc_id,
                "doc_title": doc_title,
                "form_no": form_no,
                "revision": revision,
                "page_num": pno,
                "chapter": "CNP CHLF 50Hz",
                "section": sec,
                "has_table": detect_has_table(piece),
                "content_hash": compute_content_hash(piece),
                "content": piece,
            })

    sha = (
        hashlib.sha256(DEFAULT_CHLF_PDF_PATH.read_bytes()).hexdigest()
        if DEFAULT_CHLF_PDF_PATH.exists()
        else hashlib.sha256(CHLF_SPECS_JSON_PATH.read_bytes()).hexdigest()
    )
    doc_meta = {
        "doc_id": doc_id,
        "form_no": form_no,
        "title": doc_title,
        "doc_title": doc_title,
        "revision": revision,
        "source_type": "custom",
        "total_pages": len(chlf_pages),
        "membrane_models": [],
        "part_numbers": [],
        "sha256": sha,
        "filename": DEFAULT_CHLF_PDF_PATH.name,
    }
    return doc_meta, chunks


def ingest_cnp_tech_to_rag(
    *,
    db_path: Path = RAG_DB_PATH,
    skip_embed: bool = False,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_tpm: int = DEFAULT_MAX_TPM,
    max_rpd: int = DEFAULT_MAX_RPD,
) -> dict[str, Any]:
    db = RagDatabase(db_path)
    docs_ingested: list[dict[str, Any]] = []

    # 1. CHLF 50Hz technical catalog (OCR-cleaned Markdown)
    chlf_meta, chlf_chunks = _build_chlf_rag_doc()
    res_chlf = db.upsert_document(chlf_meta, chlf_chunks)
    docs_ingested.append({
        "doc_id": chlf_meta["doc_id"],
        "chunks": len(chlf_chunks),
        "reused_embeddings": res_chlf.get("reused_embeddings", 0),
        "pending": len(res_chlf.get("pending_chunk_ids", [])),
    })

    # 2. CDM/CDMF 50Hz technical catalog (45 pages)
    if DEFAULT_CDM_PDF_PATH.exists():
        cdm_meta, cdm_chunks = parse_pdf_to_chunks_v2(
            DEFAULT_CDM_PDF_PATH,
            doc_id="CNP-CDM-CDMF-50HZ",
            doc_title="CNP CDM / CDMF Series 50Hz Vertical Multistage Pump Technical Catalog",
            form_no="CNP-CDM-CDMF-50Hz",
            revision="50Hz",
            source_type="custom",
            filename=DEFAULT_CDM_PDF_PATH.name,
        )
    elif CDM_RAG_INDEX_PATH.exists():
        payload = json.loads(CDM_RAG_INDEX_PATH.read_text(encoding="utf-8"))
        cdm_meta = payload["doc_meta"]
        cdm_chunks = payload["chunks"]
    else:
        cdm_meta, cdm_chunks = None, []

    if cdm_meta and cdm_chunks:
        res_cdm = db.upsert_document(cdm_meta, cdm_chunks)
        docs_ingested.append({
            "doc_id": cdm_meta["doc_id"],
            "chunks": len(cdm_chunks),
            "reused_embeddings": res_cdm.get("reused_embeddings", 0),
            "pending": len(res_cdm.get("pending_chunk_ids", [])),
        })

    embed_summary = {"pending": 0, "embedded": 0, "skipped": 0}
    if not skip_embed:
        embed_summary = embed_pending_chunks(
            db,
            batch_size=batch_size,
            max_tpm=max_tpm,
            max_rpd=max_rpd,
        )

    return {"docs_ingested": docs_ingested, "embed_summary": embed_summary}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest CNP 2026 Pricelist & Technical Catalogs.")
    parser.add_argument("--skip-embed", action="store_true", help="Skip vector embeddings for RAG chunks.")
    args = parser.parse_args(argv)

    cat_res = upsert_cnp_catalog_to_db()
    print("Catalog DB (tiwa_ro.db) upsert:", cat_res)

    rag_res = ingest_cnp_tech_to_rag(skip_embed=args.skip_embed)
    print("Knowledge DB (rag_knowledge.db) ingest:", rag_res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
