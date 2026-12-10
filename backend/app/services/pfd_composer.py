"""PFD (Process Flow Diagram) composer for TiWA Automation Penawaran.

Single source of truth pipeline:

    project (DB)  ->  extract_pfd_spec()  ->  pfd_spec (canonical JSON)
    pfd_spec      ->  compute_pfd_layout() ->  canonical coordinates + waypoints
    layout        ->  compose_pfd_drawio() ->  native .drawio (mxGraph XML)
    layout        ->  compose_pfd_svg()    ->  vector SVG preview
    layout        ->  render_pfd_png()     ->  1.5x PNG via PyMuPDF

The legacy ``_build_nodes()`` topology helper is kept 100% backward compatible
for the existing API / tests.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import math
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from app.constants import resolve_operating_hours
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from app.config import ASSETS_MEDIA_DIR, EXPORTS_DIR, load_settings
from app.constants import DEFAULT_ACTIVE_MODULES
from app.models import Project

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    m = _NUM_RE.search(str(value).replace(",", "."))
    return float(m.group(0)) if m else default


def _fmt_num(value: Any) -> str:
    v = _num(value)
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


_STRINGS: dict[str, tuple[str, str]] = {
    "raw_existing": ("EXISTING Raw Water Tank", "EXISTING Raw Water Tank"),
    "raw_included": ("Raw Water Tank", "Raw Water Tank"),
    "by_client": ("(By Client / Not Included)", "(By Client / Not Included)"),
    "included": ("(INCLUDED)", "(INCLUDED)"),
    "product": ("RO Product Tank", "RO Product Tank"),
    "backwash": ("BACKWASH TO DRAIN", "BACKWASH TO DRAIN"),
    "drain": ("DRAIN", "DRAIN"),
    "disclaimer": ("DISCLAIMER: ILLUSTRATION ONLY", "DISCLAIMER: ILLUSTRATION ONLY"),
}


def _t(lang: str, key: str) -> str:
    id_text, en_text = _STRINGS[key]
    return en_text if lang == "en" else id_text


# ---------------------------------------------------------------------------
# Image assets (kept for backward compatibility with the SVG preview)
# ---------------------------------------------------------------------------

def _img_data_uri(filename: str) -> str | None:
    p = ASSETS_MEDIA_DIR / filename
    if not p.exists():
        return None
    ext = p.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


# ---------------------------------------------------------------------------
# Legacy node topology (kept 100% backward compatible)
# ---------------------------------------------------------------------------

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


# ===========================================================================
# SECTION 1 - pfd_spec extraction
# ===========================================================================

_POWER_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*kw", re.I)
_FLOW_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*m3\s*/\s*(?:h|hour|jam)\b", re.I)
_HEAD_AT_RE = re.compile(r"@\s*(\d+(?:[.,]\d+)?)\s*m(?:eter)?\b", re.I)
_HEAD_KW_RE = re.compile(r"head\s*(\d+(?:[.,]\d+)?)\s*m(?:eter)?\b", re.I)
_HEAD_SUFFIX_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*m(?:eter)?\s*head\b", re.I)
_PUMP_MODEL_RE = re.compile(r"((?:CNP\s+)?(?:CHL[FS]|CDM[FL]|CRN|CR)\s*\d+(?:\.\d+)?\s*-\s*\d+)", re.I)
_FRP_RE = re.compile(r"FRP\s*(\d{3,4})", re.I)
_RUNXIN_PAREN_RE = re.compile(r"RUNXIN[^(]*\(([^)]+)\)", re.I)
_RUNXIN_CODE_RE = re.compile(r"\b(F\d{2}[A-Z0-9]*)\b", re.I)
_GAUGE_RANGE_RE = re.compile(r"0\s*[-\u2013]\s*(\d+)\s*bar", re.I)
_CONN_RE = re.compile(r"\bG\s*(\d+(?:/\d+)?)", re.I)


def _active_bom(project: Project) -> list[Any]:
    items = list(getattr(project, "bom_items", None) or [])
    out: list[Any] = []
    for it in items:
        if not getattr(it, "is_active", True):
            continue
        try:
            qty = float(getattr(it, "qty", 0) or 0)
        except (TypeError, ValueError):
            qty = 0.0
        if qty > 0:
            out.append(it)
    out.sort(key=lambda i: (getattr(i, "sort_order", 0) or 0))
    return out


def _name(item: Any) -> str:
    return str(getattr(item, "item_name", "") or "")


def _cat(items: list[Any], code: str) -> list[Any]:
    return [i for i in items if str(getattr(i, "category_code", "")) == code]


def _sum_qty(items: list[Any]) -> float:
    total = 0.0
    for it in items:
        try:
            total += float(getattr(it, "qty", 0) or 0)
        except (TypeError, ValueError):
            pass
    return total


def _contains(items: list[Any], *words: str) -> list[Any]:
    keys = [w.lower() for w in words]
    return [i for i in items if any(k in _name(i).lower() for k in keys)]


def _exclude(items: list[Any], *words: str) -> list[Any]:
    keys = [w.lower() for w in words]
    return [i for i in items if not any(k in _name(i).lower() for k in keys)]


def _parse_pump(name: str) -> dict[str, Any]:
    name = name or ""
    out: dict[str, Any] = {}
    m = _PUMP_MODEL_RE.search(name)
    if m:
        out["model"] = re.sub(r"\s+", " ", m.group(1).upper().replace("CNP ", "")).strip()
    fm = _FLOW_RE.search(name)
    if fm:
        out["flow_m3h"] = _num(fm.group(1))
    for rx in (_HEAD_AT_RE, _HEAD_KW_RE, _HEAD_SUFFIX_RE):
        hm = rx.search(name)
        if hm:
            out["head_m"] = _num(hm.group(1))
            break
    pm = _POWER_RE.search(name)
    if pm:
        out["power_kw"] = _num(pm.group(1))
    cm = _CONN_RE.search(name)
    if cm:
        out["conn"] = f'G{cm.group(1)}"'
    return out


def _pump_power_kw(item: Any) -> float:
    pk = _num(getattr(item, "power_kw", 0))
    if pk:
        return pk
    return _num(_parse_pump(_name(item)).get("power_kw"))


def _media_label(items: list[Any], keywords: tuple[str, ...]) -> str | None:
    matches = [
        i
        for i in items
        if any(k in _name(i).lower() for k in keywords)
        and "ongkir" not in _name(i).lower()
        and "packing" not in _name(i).lower()
    ]
    if not matches:
        return None
    parts: list[str] = []
    for it in matches[:2]:
        parts.append(f"{_name(it)} × {_fmt_num(getattr(it, 'qty', 0))} {getattr(it, 'unit', 'pcs')}")
    return " | ".join(parts)


_FRP_SEQUENCE: list[tuple[str, str, tuple[str, ...]]] = [
    ("h2s_aeration", "H2S AERATOR & DEGASSER", ("h2s", "aerator")),
    ("sand_filter", "SAND FILTER", ("silica", "sand pasir", "sand")),
    ("manganese_filter", "MANGANESE FILTER", ("manganese", "mangan", "greensand")),
    ("carbon_filter", "ACTIVATED CARBON", ("carbon", "karbon", "haycarb")),
    ("softener_filter", "WATER SOFTENER", ("resin", "softener")),
    ("uf_system", "ULTRAFILTRATION", ("uf ", "ultra")),
]


def _module_on(mods: dict[str, Any], key: str) -> bool:
    if key in mods:
        return bool(mods[key])
    return bool(DEFAULT_ACTIVE_MODULES.get(key, False))


def _valve_label(name: str, code: str, auto_flush: bool = False) -> str:
    size_m = re.search(r"(\d+\s*/?\s*\d*)\s*(?:\"|inch|\u201d)", name or "", re.I)
    size = size_m.group(1).replace(" ", "") + '"' if size_m else ""
    material = "SS316" if "316" in (name or "") else ("SS304" if "304" in (name or "") else "")
    bits = [code]
    if size:
        bits.append(size)
    if material:
        bits.append(f"({material})")
    label = " ".join(bits)
    if auto_flush:
        label += " (Auto Flush)"
    return label


def extract_pfd_spec(project: Project, lang: str = "id") -> dict[str, Any]:
    """Extract the canonical ``pfd_spec.json`` object dynamically from a project.

    Only active BOM rows (``is_active`` and ``qty > 0``) are considered, so an
    item removed from the BoM can never be drawn on the PFD.
    """
    bom = _active_bom(project)
    mods = dict(project.active_modules_json or {})
    field = dict(project.field_notes_json or {})
    proj = dict(project.projection_params_json or {})
    lab = dict(project.lab_params_json or {})

    capacity = _num(project.capacity_m3_day)
    op_hours = resolve_operating_hours(proj, field)
    flow_m3h = round(capacity / op_hours, 2) if capacity else _num(proj.get("feed_flow_m3h"))
    tds = _num(project.raw_tds_ppm) or _num(lab.get("tds_ppm"))
    system_type = (project.system_type or "BWRO").upper()

    skid_items = _cat(bom, "01_SKID")
    pvc_items = _cat(bom, "02_PIPA_PVC")
    permeate_items = _cat(bom, "03_PERMEATE_SS316")
    ppr_items = _cat(bom, "05_MATERIAL_PPR_HPP")
    product_items = _cat(bom, "06_PRODUCT_TANK")
    panel_items = _cat(bom, "07_KABEL_PANEL")
    cart_items = _cat(bom, "08_HOUSING_CARTRIDGE")
    mem_items = _cat(bom, "09_MEMBRANE_HOUSING")
    pump_items = _cat(bom, "10_POMPA_MOTOR")
    frp_items = _cat(bom, "11_FRP_MEDIA")
    chem_items = _cat(bom, "12_CHEMICAL_DOSING")
    cip_items = _cat(bom, "13_CIP_SYSTEM")
    uv_items = _cat(bom, "14_UV_STERILIZER")
    ins_items = _cat(bom, "15_INSTRUMENT_VALVE")
    misc_items = _cat(bom, "16_CAT_OZONE_LAIN_LABOR")

    # -- project header ------------------------------------------------------
    project_block = {
        "title": f"BIOWATER\u2122 {_fmt_num(flow_m3h)} M\u00b3/HOUR {system_type} ({_fmt_num(tds)} PPM)",
        "location": field.get("location") or field.get("project_location") or project.client_name,
        "client": project.client_name,
        "proposal_no": project.proposal_no,
        "company": "PT. TIRTAMAKMUR WISESA ABADI",
        "website": "www.tiwa.co.id | TIWA",
    }

    # -- raw tank ------------------------------------------------------------
    raw_included = bool(field.get("raw_tank_included", False))
    raw_tank = {
        "included": raw_included,
        "label": _t(lang, "raw_included" if raw_included else "raw_existing"),
        "note": _t(lang, "included" if raw_included else "by_client"),
    }

    # -- pumps ---------------------------------------------------------------
    feed_items = [i for i in pump_items if "feed" in _name(i).lower()]
    hpp_items = [
        i
        for i in pump_items
        if i not in feed_items
        and any(k in _name(i).lower() for k in ("hpp", "high pressure", "cdmf", "cdlf"))
    ]
    if not hpp_items:
        hpp_items = [
            i
            for i in _exclude(pump_items, "feed")
            if str(getattr(i, "section_type", "RO_MAIN")) != "DISTRIBUTION"
        ][:1]
    if not feed_items:
        feed_items = [
            i
            for i in pump_items
            if i not in hpp_items and str(getattr(i, "section_type", "RO_MAIN")) != "DISTRIBUTION"
        ][:1]

    feed_src = feed_items[0] if feed_items else None
    feed_parsed = _parse_pump(_name(feed_src)) if feed_src else {}
    feed_flow = _num(proj.get("feed_flow_m3h")) or flow_m3h
    feed_head = _num(proj.get("feed_head_m")) or _num(feed_parsed.get("head_m"))
    if not feed_head:
        feed_head = round(_num(proj.get("feed_pressure_bar"), 10.0) * 10.2, 1)
    feed_kw = _pump_power_kw(feed_src) if feed_src else 0.0
    feed_power = f"{_fmt_num(feed_kw)} kW"
    if feed_parsed.get("conn"):
        feed_power += f" ({feed_parsed['conn']})"
    feed_pump = {
        "model": feed_parsed.get("model"),
        "spec": f"{_fmt_num(feed_flow)} m\u00b3/h | {_fmt_num(feed_head)} m",
        "power": feed_power if feed_kw else None,
    }

    hpp_src = hpp_items[0] if hpp_items else None
    hpp_parsed = _parse_pump(_name(hpp_src)) if hpp_src else {}
    hpp_flow = _num(hpp_parsed.get("flow_m3h")) or _num(proj.get("product_flow_m3h")) or flow_m3h
    hpp_head = _num(hpp_parsed.get("head_m")) or round(_num(proj.get("feed_pressure_bar"), 12.0) * 10.2, 1)
    hpp_kw = _pump_power_kw(hpp_src) if hpp_src else 0.0
    hpp = {
        "model": hpp_parsed.get("model"),
        "flow": f"{_fmt_num(hpp_flow)} m\u00b3/jam",
        "head": f"Head {_fmt_num(hpp_head)} m",
        "power": f"{_fmt_num(hpp_kw)} kW" if hpp_kw else None,
    }

    # -- CIP tank ------------------------------------------------------------
    cip_capacity = 0
    for it in cip_items:
        m = re.search(r"(\d+)\s*l\b", _name(it), re.I)
        if m:
            cip_capacity = int(m.group(1))
            break
    cip_tank = {
        "included": bool(_module_on(mods, "cip_system") or cip_items),
        "capacity_l": cip_capacity or (250 if cip_items else 0),
    }

    # -- control panel -------------------------------------------------------
    panel_text = " ".join(_name(i) for i in panel_items)
    power_supply = _norm(field.get("power_supply"))
    power_label = {
        "1ph_220v": "1 Phase 220V",
        "3ph_380v": "3 Phase 380V",
        "1ph": "1 Phase 220V",
        "3ph": "3 Phase 380V",
    }.get(power_supply, field.get("power_supply") or "")
    features: list[str] = []
    if panel_items:
        feats: list[str] = []
        if re.search(r"circuit breaker|\bcb\b|\bmcb\b", panel_text, re.I):
            feats.append("CB")
        if re.search(r"vfd|variable speed", panel_text, re.I):
            feats.append("VFD")
        if re.search(r"relay", panel_text, re.I):
            feats.append("Relay")
        if feats:
            features.append(" \u2022 ".join(feats))
    features.extend(["Auto Control &", "Flushing System"])
    if power_label:
        features.append(power_label)
    control_panel = {
        "subtitle": "with Controller & VFD" if any("vfd" in _name(i).lower() for i in panel_items) else "with Controller & Protection",
        "features": features[:4],
        "power_supply": power_label or None,
    }

    # -- pretreatment FRP ----------------------------------------------------
    vessels: list[str] = []
    for it in frp_items:
        m = _FRP_RE.search(_name(it))
        if m and f"FRP {m.group(1)}" not in vessels:
            vessels.append(f"FRP {m.group(1)}")
    runxin_valve: str | None = None
    for it in frp_items:
        m = _RUNXIN_PAREN_RE.search(_name(it))
        if m:
            runxin_valve = f"Runxin {m.group(1).strip()}"
            break
    if not runxin_valve:
        for it in frp_items:
            m = _RUNXIN_CODE_RE.search(_name(it))
            if m:
                runxin_valve = f"Runxin {m.group(1).upper()}"
                break

    def _default_vessel() -> str:
        if flow_m3h <= 2:
            return "FRP 1054"
        if flow_m3h <= 8:
            return "FRP 3072"
        return "FRP 3672"

    pretreatment_frp: list[dict[str, Any]] = []
    for idx, (key, label, media_keys) in enumerate(_FRP_SEQUENCE):
        if not _module_on(mods, key):
            continue
        media = _media_label(frp_items, media_keys)
        if key == "h2s_aeration":
            vessel = None
            valve = None
        else:
            vessel = vessels[idx] if idx < len(vessels) else (vessels[0] if vessels else _default_vessel())
            valve = runxin_valve or ("Runxin F67C" if flow_m3h <= 2 else "Runxin F77B1")
        pretreatment_frp.append(
            {
                "key": key,
                "name": label,
                "vessel": vessel,
                "valve": valve,
                "media": media,
            }
        )

    # -- chemical dosing (deterministic placement rules) ---------------------
    chem_names = [_name(i).lower() for i in chem_items]

    def _has_chem(*keywords: str) -> bool:
        return any(k in n for n in chem_names for k in keywords)

    chemical_dosing: list[dict[str, Any]] = []

    def _add_chem(chemical: str, purpose: str, injection: str) -> None:
        if any(c["chemical"].lower() == chemical.lower() for c in chemical_dosing):
            return
        chemical_dosing.append(
            {
                "id": len(chemical_dosing) + 1,
                "chemical": chemical,
                "purpose": purpose,
                "injection_point": injection,
            }
        )

    if _module_on(mods, "coagulant_dosing") or _has_chem("coagulant", " pac"):
        _add_chem("Coagulant (PAC)", "Flokulasi & Koagulasi", "before_sand_filter")
    if _module_on(mods, "oxidant_dosing"):
        _add_chem("Oxidant (KMnO4)", "Oksidasi Fe / Mn", "before_sand_filter")
    if _module_on(mods, "chlorine_dosing_pre") or _has_chem("chlorine", "naocl", "hypochlorite"):
        _add_chem("Sodium Hypochlorite (NaOCl)", "Disinfeksi & Oksidasi As(III)", "before_sand_filter")
    if _module_on(mods, "sbs_dechlorination") or _has_chem("smbs", "metabisulfite", "metabisulphite"):
        _add_chem("SMBS", "Deklorinasi (Sisa Klorin)", "after_carbon_filter")
    if _module_on(mods, "antiscalant_dosing") or _has_chem("anti scalant", "antiscalant", "antisclant"):
        _add_chem("Antiscalant", "Anti-Kerak (Proteksi RO)", "after_carbon_filter")

    # -- cartridge filter ----------------------------------------------------
    housing_items = [
        i
        for i in cart_items
        if re.search(r"housing|cartridge\s*filter|filter\s*upvc|big blue", _name(i), re.I)
    ]
    if not housing_items:
        housing_items = [
            i
            for i in cart_items
            if "cartridge" in _name(i).lower() and not re.match(r"^\s*cartridge\s*\d", _name(i), re.I)
        ]
    cartridge_elems = [i for i in cart_items if i not in housing_items]
    cart_qty = int(_sum_qty(housing_items)) or int(_sum_qty(cartridge_elems)) or max(1, int(math.ceil(flow_m3h / 2)))
    cartridge_filter = {
        "qty": cart_qty,
        "housing": " + ".join(_name(i) for i in housing_items[:2]) or 'Housing Clear 20"',
        "detail": " + ".join(_name(i) for i in cartridge_elems[:2]) or "5\u00b5 & 1\u00b5 Cartridge",
    }

    # -- RO module -----------------------------------------------------------
    membrane_items = _contains(mem_items, "membrane")
    housing_mem_items = _contains(mem_items, "housing")
    membrane_items = _exclude(membrane_items, "packing", "ongkir")
    housing_mem_items = _exclude(housing_mem_items, "packing", "ongkir")
    vessel_qty = int(_sum_qty(housing_mem_items)) or int(_num(proj.get("pv_qty"))) or int(_num(proj.get("membrane_qty"))) or 1
    membrane_qty = int(_sum_qty(membrane_items)) or int(_num(proj.get("membrane_qty"))) or vessel_qty
    elements_per_pv = int(_num(proj.get("elements_per_pv"))) or max(1, round(membrane_qty / max(1, vessel_qty)))
    membrane_model = (
        next((_name(i) for i in membrane_items), None)
        or proj.get("membrane_model")
    )
    housing_model = next((_name(i) for i in housing_mem_items), None)
    skid_text = " ".join(_name(i) for i in skid_items)
    if "316" in skid_text:
        skid_mat_short = "SS316"
    elif "304" in skid_text or "ss" in _norm(skid_text) or "stainless" in _norm(skid_text):
        skid_mat_short = "SS304"
    else:
        skid_mat_short = None
    size_hint = "8\"" if re.search(r"8\s*(?:inch|\")", f"{membrane_model} {housing_model}", re.I) else "4\""
    skid_material = f"Skid {skid_mat_short or 'FRP/Steel'} \u2014 {vessel_qty}× {size_hint} End Port"
    ro_module = {
        "vessel_qty": vessel_qty,
        "membrane_model": membrane_model,
        "housing_model": housing_model,
        "skid_material": skid_material,
        "pv_qty": int(_num(proj.get("pv_qty"))) or vessel_qty,
        "elements_per_pv": elements_per_pv,
    }

    # -- product tank --------------------------------------------------------
    pt_text = " ".join(_name(i) for i in product_items)
    pt_capacity = int(_num(field.get("product_tank_capacity_l")))
    if not pt_capacity:
        m = re.search(r"(\d{3,5})\s*l\b", pt_text, re.I)
        pt_capacity = int(m.group(1)) if m else 0
    pt_qty = int(_num(field.get("product_tank_qty"))) or int(_sum_qty(product_items))
    if "penguin" in pt_text.lower():
        pt_brand = "Penguin Total Drain"
    else:
        pt_brand = next((_name(i) for i in product_items), None)
    if permeate_items:
        pt_piping = "Pipa SS316" if any("316" in _name(i) for i in permeate_items) else "Pipa PPR"
    else:
        pt_piping = "Pipa PPR"
    product_included = bool(_module_on(mods, "product_tank")) and bool(field.get("product_tank_included", True))
    product_tank = {
        "included": product_included,
        "brand": pt_brand,
        "capacity_l": pt_capacity,
        "qty": pt_qty,
        "piping": field.get("product_tank_piping") or pt_piping,
    }

    # -- post treatment & distribution --------------------------------------
    post_treatment = {
        "ozone_generator": bool(_module_on(mods, "ozone_generator") or _contains(misc_items, "ozone")),
        "uv_sterilizer": bool(_module_on(mods, "uv_sterilizer") or uv_items),
        "remineral_dosing": bool(_module_on(mods, "remineral_dosing")),
        "post_chlorine_dosing": bool(_module_on(mods, "post_chlorine_dosing")),
    }
    dist_pump_items = [i for i in pump_items if str(getattr(i, "section_type", "")) == "DISTRIBUTION"]
    distribution = {
        "included": bool(field.get("include_distribution_system", False)) or bool(_module_on(mods, "distribution_pump")),
        "pump_model": next((_name(i) for i in dist_pump_items), None),
        "uv_model": next((_name(i) for i in uv_items), None),
        "chlorine_dosing": bool(_module_on(mods, "post_chlorine_dosing")),
    }

    # -- instrumentation -----------------------------------------------------
    gauge_items = _contains(ins_items, "pressure gauge") + [i for i in ins_items if re.search(r"\bpg\b", _name(i), re.I)]
    gauge_items = list(dict.fromkeys(gauge_items))

    def _gauge_bar(item: Any) -> int | None:
        m = _GAUGE_RANGE_RE.search(_name(item))
        return int(m.group(1)) if m else None

    pg_low = [i for i in gauge_items if _gauge_bar(i) is None or (_gauge_bar(i) or 0) <= 10]
    pg_high = [i for i in gauge_items if (_gauge_bar(i) or 0) > 10]
    low_range = next((_GAUGE_RANGE_RE.search(_name(i)).group(0) for i in pg_low if _GAUGE_RANGE_RE.search(_name(i))), "0-10 bar")
    high_range = next((_GAUGE_RANGE_RE.search(_name(i)).group(0) for i in pg_high if _GAUGE_RANGE_RE.search(_name(i))), "0-25 bar")

    ps_items = _contains(ins_items, "pressure switch")
    fm_items = _contains(ins_items, "flow meter")
    tds_from_bom = any(
        "tds" in _name(i).lower() and ("monitor" in _name(i).lower() or "analyzer" in _name(i).lower())
        for i in bom
    )
    arv_items = _contains(ins_items, "air release", "arv")
    if not arv_items:
        arv_items = _contains(pvc_items, "air release valve")
    instrumentation = {
        "pg_low_range": low_range,
        "pg_low_qty": int(_sum_qty(pg_low)),
        "pg_high_range": high_range,
        "pg_high_qty": int(_sum_qty(pg_high)),
        "pressure_switch": " / ".join(dict.fromkeys(_name(i) for i in ps_items)) or None,
        "ps_qty": int(_sum_qty(ps_items)) or (1 if ps_items else 0),
        "flow_meter_model": next((_name(i) for i in fm_items), None),
        "flow_meter_qty": int(_sum_qty(fm_items)),
        "tds_monitor": bool(field.get("tds_monitor")) or tds_from_bom,
        "arv_label": _valve_label(_name(arv_items[0]), "ARV") if arv_items else "ARV",
        "arv_qty": int(_sum_qty(arv_items)),
    }

    # -- valves --------------------------------------------------------------
    cv_items = _contains(bom, "check valve")
    nv_items = _contains(ins_items, "needle valve")
    mv_items = _contains(ins_items, "motorized", "motorize")
    bv_items = _exclude(_contains(bom, "ball valve"), "motoriz")
    valves = {
        "check_valve": _valve_label(_name(cv_items[0]), "CV") if cv_items else None,
        "needle_valve": _valve_label(_name(nv_items[0]), "NV") if nv_items else None,
        "motorized_valve": _valve_label(_name(mv_items[0]), "MV", auto_flush=True) if mv_items else None,
        "ball_valve_summary": f"BV \u00d7 {_fmt_num(_sum_qty(bv_items))}" if bv_items else None,
        "bv_qty": int(_sum_qty(bv_items)),
        "cv_qty": 1 if cv_items else 0,
        "nv_qty": 1 if nv_items else 0,
        "mv_qty": 1 if mv_items else 0,
    }

    # -- summary -------------------------------------------------------------
    total_kw = sum(
        _pump_power_kw(i) * max(1.0, _num(getattr(i, "qty", 1), 1.0)) for i in pump_items
    )
    if "316" in skid_text:
        skid_summary = "Material Stainless Steel 316"
    elif "304" in skid_text or "ss" in _norm(skid_text) or "stainless" in _norm(skid_text):
        skid_summary = "Material Stainless Steel 304"
    elif skid_items:
        skid_summary = "Material Carbon Steel"
    else:
        skid_summary = None
    summary = {
        "skid": skid_summary,
        "total_pump_kw": f"{_fmt_num(total_kw)} kW",
        "total_pump_kw_value": round(total_kw, 3),
    }

    return {
        "project": project_block,
        "raw_tank": raw_tank,
        "feed_pump": feed_pump,
        "cip_tank": cip_tank,
        "control_panel": control_panel,
        "pretreatment_frp": pretreatment_frp,
        "chemical_dosing": chemical_dosing,
        "cartridge_filter": cartridge_filter,
        "hpp": hpp,
        "ro_module": ro_module,
        "product_tank": product_tank,
        "post_treatment": post_treatment,
        "distribution": distribution,
        "instrumentation": instrumentation,
        "valves": valves,
        "summary": summary,
        "meta": {
            "flow_m3h": round(flow_m3h, 3),
            "capacity_m3_day": capacity,
            "tds_ppm": tds,
            "system_type": system_type,
            "pvc_piping": next((_name(i) for i in pvc_items), None),
            "ppr_piping": next((_name(i) for i in ppr_items), None),
        },
    }


# ===========================================================================
# SECTION 2 - canonical layout engine
# ===========================================================================

PIPE_STYLES: dict[str, dict[str, Any]] = {
    "low_pressure": {"color": "#1E293B", "width": 2.4, "dash": None, "label": "LOW PRESSURE (PVC AW)", "legend_label": "Low Pressure Pipe — PVC AW"},
    "high_pressure": {"color": "#1D4ED8", "width": 3.0, "dash": None, "label": "HIGH PRESSURE (PPR PN20)", "legend_label": "High Pressure Pipe — PPR PN20"},
    "chemical": {"color": "#DC2626", "width": 1.8, "dash": (6, 4), "label": "CHEMICAL DOSING", "legend_label": "Chemical Dosing Line"},
    "permeate": {"color": "#0D9488", "width": 2.6, "dash": None, "label": "PERMEATE / PRODUCT (PPR)", "legend_label": "Product / Permeate Line — PPR"},
    "reject": {"color": "#64748B", "width": 2.2, "dash": None, "label": "CONCENTRATE / REJECT", "legend_label": "Concentrate / Reject Line"},
    "backwash": {"color": "#64748B", "width": 1.8, "dash": (5, 4), "label": "BACKWASH", "legend_label": "Backwash to Drain"},
    "auto_flush": {"color": "#B45309", "width": 1.8, "dash": None, "label": "AUTO-FLUSH BYPASS", "legend_label": "Auto-Flush Bypass"},
    "cip": {"color": "#D97706", "width": 2.0, "dash": None, "label": "CIP / FLUSHING", "legend_label": "CIP / Flushing Line"},
    "control": {"color": "#64748B", "width": 1.3, "dash": (4, 4), "label": "CONTROL SIGNAL", "legend_label": "Control Signal"},
}


def compute_pfd_layout(spec: dict[str, Any], lang: str = "id") -> dict[str, Any]:
    """Compute the single canonical coordinate layout shared by drawio/svg/png."""
    project = spec.get("project") or {}
    frps = spec.get("pretreatment_frp") or []
    chem = spec.get("chemical_dosing") or []
    instr = spec.get("instrumentation") or {}
    valves = spec.get("valves") or {}
    ro = spec.get("ro_module") or {}
    cart = spec.get("cartridge_filter") or {}
    product = spec.get("product_tank") or {}
    dist = spec.get("distribution") or {}
    post = spec.get("post_treatment") or {}
    feed = spec.get("feed_pump") or {}
    hpp = spec.get("hpp") or {}
    cip = spec.get("cip_tank") or {}
    raw_tank = spec.get("raw_tank") or {}

    has_dist = bool(dist.get("included"))
    height = 1120 if has_dist else 1000

    vertices: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    def V(vid: str, x: float, y: float, w: float, h: float, kind: str, value: str = "", is_container: bool = False) -> dict[str, Any]:
        v = {
            "id": vid,
            "x": float(x),
            "y": float(y),
            "w": float(w),
            "h": float(h),
            "kind": kind,
            "value": value,
            "is_container": bool(is_container),
        }
        vertices.append(v)
        return v

    def E(eid: str, points: list[tuple[float, float]], kind: str, value: str = "", source: str | None = None, target: str | None = None, no_arrow: bool = False) -> None:
        edges.append(
            {
                "id": eid,
                "points": [(float(x), float(y)) for x, y in points],
                "kind": kind,
                "value": value,
                "source": source,
                "target": target,
                "no_arrow": bool(no_arrow),
            }
        )

    # ---- horizontal spine (minimum spacing budgets, then slack spread) ----
    raw_w, raw_h = 100.0, 110.0
    feed_w, feed_h = 90.0, 90.0
    frp_w, frp_h = 84.0, 130.0
    cart_w, cart_h = 96.0, 100.0
    hpp_w, hpp_h = 90.0, 90.0
    ro_w = 300.0
    right_col_w = 180.0
    pipe_y = 470.0

    pre_chem = [c for c in chem if c.get("injection_point") == "before_sand_filter"]
    post_chem = [c for c in chem if c.get("injection_point") == "after_carbon_filter"]
    arv_on = int(instr.get("arv_qty") or 0) > 0

    gap_pre = 220 if len(pre_chem) >= 2 else (150 if pre_chem else (150 if arv_on else 50))
    gap_post = 220 if len(post_chem) >= 2 else (150 if post_chem else (150 if arv_on else 50))
    has_frp = bool(frps)
    if not has_frp:
        # Single combined gap: both dosing groups inject between feed pump & cartridge.
        n_combined = len(pre_chem) + len(post_chem)
        gap_pre = 220 if n_combined >= 2 else (150 if n_combined else (150 if arv_on else 50))

    seg_defs: list[dict[str, Any]] = [
        {"id": "seg_raw_feed", "gap": 72.0, "pg": False, "bv": True, "arv": False, "ps": False},
        {"id": "seg_feed_pre", "gap": float(gap_pre), "pg": True, "bv": False, "arv": arv_on, "ps": False},
    ]
    for i in range(max(0, len(frps) - 1)):
        seg_defs.append({"id": f"seg_frp_{i + 1}_{i + 2}", "gap": 100.0, "pg": True, "bv": True, "arv": False, "ps": False})
    if has_frp:
        seg_defs.append({"id": "seg_post_cart", "gap": float(gap_post), "pg": True, "bv": False, "arv": arv_on, "ps": False})
    seg_defs.append({"id": "seg_cart_hpp", "gap": 115.0, "pg": True, "bv": False, "arv": False, "ps": True})
    seg_defs.append({"id": "seg_hpp_ro", "gap": 96.0, "pg": False, "bv": False, "arv": False, "ps": False})

    fixed_w = raw_w + feed_w + len(frps) * frp_w + cart_w + hpp_w
    min_ro_x = 20.0 + fixed_w + sum(s["gap"] for s in seg_defs)
    width = max(1840, int(math.ceil(min_ro_x + ro_w + right_col_w + 20.0)))
    slack = width - 20.0 - (min_ro_x + ro_w + right_col_w)
    extra = max(0.0, slack) / max(1, len(seg_defs))
    for s in seg_defs:
        s["final_gap"] = s["gap"] + extra

    seg_iter = iter(seg_defs)

    def _next_gap() -> float:
        return next(seg_iter)["final_gap"]

    x = 20.0
    raw_x = x
    x += raw_w
    x += _next_gap()
    feed_x = x
    x += feed_w
    x += _next_gap()
    frp_xs: list[float] = []
    for i in range(len(frps)):
        frp_xs.append(x)
        x += frp_w
        if i < len(frps) - 1:
            x += _next_gap()
    if has_frp:
        x += _next_gap()
    cart_x = x
    x += cart_w
    x += _next_gap()
    hpp_x = x
    x += hpp_w
    x += _next_gap()
    ro_x = x

    # segment x ranges (for pipe badges)
    seg_ranges: dict[str, tuple[float, float]] = {
        "seg_raw_feed": (raw_x + raw_w, feed_x),
        "seg_feed_pre": (feed_x + feed_w, frp_xs[0] if frp_xs else cart_x),
        "seg_cart_hpp": (cart_x + cart_w, hpp_x),
        "seg_hpp_ro": (hpp_x + hpp_w, ro_x),
    }
    if has_frp:
        seg_ranges["seg_post_cart"] = (frp_xs[-1] + frp_w, cart_x)
    for i in range(max(0, len(frps) - 1)):
        seg_ranges[f"seg_frp_{i + 1}_{i + 2}"] = (frp_xs[i] + frp_w, frp_xs[i + 1])

    # ---------------------------- Zone 1 -----------------------------------
    V("canvas_frame", 0, 0, width, height, "canvas", is_container=True)
    V("header_banner", 20, 26, width - 40, 66, "header", is_container=True)
    V("header_title", 36, 34, 820, 22, "title", value=str(project.get("title") or "PROCESS FLOW DIAGRAM"))
    loc_str = str(project.get("location") or "").strip()
    cli_str = str(project.get("client") or "").strip()
    prop_str = str(project.get("proposal_no") or "").strip()
    sub_parts = [p for p in (loc_str, "" if cli_str.lower() == loc_str.lower() else cli_str, prop_str) if p and p != "-"]
    V(
        "header_subtitle",
        36,
        60,
        920,
        20,
        "subtitle",
        value="  |  ".join(sub_parts) if sub_parts else "-",
    )
    V(
        "header_badge",
        width - 320,
        36,
        288,
        46,
        "company_badge",
        value=f"{project.get('company') or 'PT. TIRTAMAKMUR WISESA ABADI'}\n{project.get('website') or 'www.tiwa.co.id | TIWA'}",
    )

    # Single-source-of-truth RenderRegistry
    reg_counts: dict[str, int] = {
        "pg_lp": 0,
        "pg_hp": 0,
        "ps": 0,
        "fm": 0,
        "cv": 0,
        "nv": 0,
        "mv": 0,
        "bv": 0,
        "arv": int(instr.get("arv_qty") or 0),
        "ro_vessel": 0,
        "cartridge_housing": int(cart.get("qty") or 0),
        "dosing_units": len(chem),
    }

    # ---------------------------- Zone 2 -----------------------------------
    cp_x, cp_y, cp_w, cp_h = 20.0, 112.0, 220.0, 146.0
    V("control_panel_box", cp_x, cp_y, cp_w, cp_h, "control_panel", is_container=True)
    panel = spec.get("control_panel") or {}
    V("cp_title", cp_x + 12, cp_y + 10, cp_w - 24, 18, "text_bold", value="CONTROL PANEL")
    V("cp_subtitle", cp_x + 12, cp_y + 30, cp_w - 24, 16, "text", value=str(panel.get("subtitle") or "with Controller & VFD"))
    feat_lines = list(panel.get("features") or ["Auto Control &", "Flushing System"])
    for i, line in enumerate(feat_lines[:3]):
        V(f"cp_feat_{i + 1}", cp_x + 12, cp_y + 52 + i * 18, cp_w - 24, 16, "text", value=str(line))
    V("cp_footer", cp_x + 12, cp_y + 116, cp_w - 24, 16, "text", value="PLC \u2022 Sensor \u2022 Protection")

    # chemical dosing tanks & pumps (>= 28 px horizontal gap between tanks)
    tank_w, tank_h = 104.0, 44.0
    dpump_w, dpump_h = 74.0, 28.0
    tank_gap = 28.0
    n_chem = len(chem)
    dos_start_x = 276.0
    if n_chem:
        total_dos_w = n_chem * tank_w + (n_chem - 1) * tank_gap
        if dos_start_x + total_dos_w > ro_x - 40:
            dos_start_x = max(260.0, ro_x - 40 - total_dos_w)
        for i, c in enumerate(chem):
            ux = dos_start_x + i * (tank_w + tank_gap)
            V(f"dosing_tank_{i + 1}", ux, 112, tank_w, tank_h, "dosing_tank", value=str(c.get("chemical") or f"Dosing {i + 1}"))
            V(f"dosing_pump_{i + 1}", ux + (tank_w - dpump_w) / 2, 174, dpump_w, dpump_h, "dosing_pump", value=f"DP-{i + 1}")
            E(f"dose_drop_{i + 1}", [(ux + tank_w / 2, 156), (ux + tank_w / 2, 174)], "chemical", no_arrow=True)

    # RO membrane module (dashed wrapper) + internal manifolds connected directly to PV-1..PV-N ports
    n_vessel = max(1, min(6, int(ro.get("vessel_qty") or 2)))
    ro_y = 150.0
    ro_h = max(195.0, 56.0 + n_vessel * 64.0 + 30.0)
    V("ro_module_box", ro_x, ro_y, ro_w, ro_h, "ro_module", is_container=True)
    V("ro_module_title", ro_x + 8, ro_y + 6, ro_w - 16, 16, "text_bold", value="RO MEMBRANE MODULE")

    vessel_x = ro_x + 42.0
    vessel_w = ro_w - 84.0
    vessel_h = 44.0
    vessel_ys: list[float] = []
    if n_vessel == 2:
        v_tops = [216.0, 282.0]
    else:
        v_tops = [ro_y + 34.0 + vi * 60.0 for vi in range(n_vessel)]
    for vi, vy in enumerate(v_tops):
        vessel_ys.append(vy + vessel_h / 2)
        V(
            f"ro_vessel_{vi + 1}",
            vessel_x,
            vy,
            vessel_w,
            vessel_h,
            "ro_vessel",
            value=f"PV-{vi + 1} | {ro.get('elements_per_pv') or 1} EL",
        )
        reg_counts["ro_vessel"] += 1
    V("ro_module_spec", ro_x + 8, ro_y + ro_h - 24, ro_w - 16, 16, "text", value=str(ro.get("membrane_model") or "RO Membrane"))

    if n_vessel == 2:
        feed_y, reject_y, permeate_y = 272.0, 234.0, 308.0
    else:
        feed_y = sum(vessel_ys) / len(vessel_ys)
        reject_y = vessel_ys[0] - 8.0
        permeate_y = vessel_ys[-1] + 8.0

    # Internal manifolds inside RO Module connected directly to PV-1..PV-N left/right ports
    in_mani_x = ro_x + 20.0
    out_mani_x = ro_x + ro_w - 20.0
    if len(vessel_ys) > 1:
        E("ro_in_manifold", [(in_mani_x, vessel_ys[0]), (in_mani_x, vessel_ys[-1])], "high_pressure", no_arrow=True)
        E("ro_perm_manifold", [(out_mani_x, vessel_ys[0] + 8), (out_mani_x, vessel_ys[-1] + 8)], "permeate", no_arrow=True)
        E("ro_rej_manifold", [(out_mani_x + 8, vessel_ys[0] - 8), (out_mani_x + 8, vessel_ys[-1] - 8)], "reject", no_arrow=True)
    for vi, vcy in enumerate(vessel_ys):
        E(f"ro_pv_{vi + 1}_in", [(in_mani_x, vcy), (vessel_x, vcy)], "high_pressure")
        E(f"ro_pv_{vi + 1}_perm", [(vessel_x + vessel_w, vcy + 8), (out_mani_x, vcy + 8)], "permeate", no_arrow=True)
        E(f"ro_pv_{vi + 1}_rej", [(vessel_x + vessel_w, vcy - 8), (out_mani_x + 8, vcy - 8)], "reject", no_arrow=True)

    nv_x, nv_w, nv_h = ro_x + 314, 52.0, 24.0
    nv_y = reject_y - nv_h / 2
    V("nv_valve", nv_x, nv_y, nv_w, nv_h, "badge", value=str(valves.get("needle_valve") or 'NV 1"'))
    reg_counts["nv"] += 1
    mv_w, mv_h = 68.0, 24.0
    mv_x, mv_y = ro_x + 310, max(112.0, reject_y - 78.0)
    V("mv_valve", mv_x, mv_y, mv_w, mv_h, "badge", value=str(valves.get("motorized_valve") or "MV Auto Flush"))
    reg_counts["mv"] += 1

    fm_qty_spec = int(instr.get("flow_meter_qty") or 0)
    if fm_qty_spec >= 3:
        fm3_x, fm3_y, fm3_w, fm3_h = ro_x - 42.0, feed_y - 12.0, 56.0, 24.0
        V("fm3_feed", fm3_x, fm3_y, fm3_w, fm3_h, "badge", value="FM 3\nFeed")
        reg_counts["fm"] += 1
        E("fm3_feed_tap", [(fm3_x, feed_y), (fm3_x + fm3_w, feed_y)], "high_pressure", no_arrow=True)
    V("drain_box", ro_x + 372, reject_y + 48, 100, 36, "drain", value=_t(lang, "drain"))
    if fm_qty_spec > 0:
        fm2_x, fm2_y, fm2_w, fm2_h = ro_x + 394, reject_y - 12, 56.0, 24.0
        V("fm2_reject", fm2_x, fm2_y, fm2_w, fm2_h, "badge", value="FM 2\nReject")
        reg_counts["fm"] += 1
        E("pipe_reject_1", [(out_mani_x + 8, reject_y), (nv_x, reject_y)], "reject")
        E("pipe_reject_2", [(nv_x + nv_w, reject_y), (fm2_x, reject_y)], "reject")
        E("pipe_reject_3", [(fm2_x + fm2_w / 2, fm2_y + fm2_h), (fm2_x + fm2_w / 2, reject_y + 48)], "reject")
    else:
        E("pipe_reject_1", [(out_mani_x + 8, reject_y), (nv_x, reject_y)], "reject")
        E("pipe_reject_2", [(nv_x + nv_w, reject_y), (ro_x + 422, reject_y), (ro_x + 422, reject_y + 48)], "reject")

    # Auto-flush bypass stays >= 64 px above the NV line
    E(
        "pipe_auto_flush_1",
        [(ro_x + 306, reject_y), (ro_x + 306, mv_y + mv_h / 2), (mv_x, mv_y + mv_h / 2)],
        "auto_flush",
    )
    E(
        "pipe_auto_flush_2",
        [(mv_x + mv_w, mv_y + mv_h / 2), (ro_x + 388, mv_y + mv_h / 2), (ro_x + 388, reject_y)],
        "auto_flush",
    )

    fm1_x, fm1_y, fm1_w, fm1_h = ro_x + 294, max(permeate_y + 42, 368.0), 64.0, 24.0
    if fm_qty_spec > 0:
        V("fm1_product", fm1_x, fm1_y, fm1_w, fm1_h, "badge", value="FM 1\nProduct")
        reg_counts["fm"] += 1
    if instr.get("tds_monitor"):
        V("tds_monitor", fm1_x, fm1_y + 38, 64, 24, "badge", value="TDS\nMonitor")

    # ---------------------------- Zone 3 -----------------------------------
    tank_y = pipe_y - raw_h / 2
    V("raw_tank", raw_x, tank_y, raw_w, raw_h, "raw_tank", value=f"{raw_tank.get('label') or 'Raw Water Tank'}\n{raw_tank.get('note') or ''}")
    V("feed_pump", feed_x, pipe_y - feed_h / 2, feed_w, feed_h, "feed_pump", value="")
    V("feed_pump_label", feed_x - 26, pipe_y + feed_h / 2 + 8, feed_w + 52, 38, "equip_label", value=f"FEED PUMP\n{feed.get('model') or ''}\n{feed.get('power') or ''}".strip())
    for i, frp in enumerate(frps):
        V(
            f"frp_{i + 1}",
            frp_xs[i],
            pipe_y - frp_h / 2,
            frp_w,
            frp_h,
            "frp",
            value=f"{frp.get('name')}\n{frp.get('vessel') or ''}\n{frp.get('valve') or ''}",
        )
    V("cartridge_filter", cart_x, pipe_y - cart_h / 2, cart_w, cart_h, "cartridge", value="")
    V("cartridge_label", cart_x - 16, pipe_y + cart_h / 2 + 8, cart_w + 32, 32, "equip_label", value=f"CARTRIDGE FILTER\n{_fmt_num(cart.get('qty') or 1)}× HOUSING")
    V("cartridge_skid_box", cart_x - 6, pipe_y - cart_h / 2 - 10, cart_w + 12, cart_h + 20, "cartridge_skid", is_container=True)
    V("hpp", hpp_x, pipe_y - hpp_h / 2, hpp_w, hpp_h, "hpp", value="")
    V("hpp_label", hpp_x - 24, pipe_y + hpp_h / 2 + 8, hpp_w + 48, 38, "equip_label", value=f"HPP PUMP\n{hpp.get('model') or ''}\n{hpp.get('power') or ''}".strip())

    # main water train pipes
    E("pipe_raw_feed", [(raw_x + raw_w, pipe_y), (feed_x, pipe_y)], "low_pressure")
    first_after_feed = frp_xs[0] if frp_xs else cart_x
    E("pipe_feed_pre", [(feed_x + feed_w, pipe_y), (first_after_feed, pipe_y)], "low_pressure")
    for i in range(max(0, len(frps) - 1)):
        E(f"pipe_frp_{i + 1}_{i + 2}", [(frp_xs[i] + frp_w, pipe_y), (frp_xs[i + 1], pipe_y)], "low_pressure")
    if frp_xs:
        E("pipe_post_cart", [(frp_xs[-1] + frp_w, pipe_y), (cart_x, pipe_y)], "low_pressure")
    E("pipe_cart_hpp", [(cart_x + cart_w, pipe_y), (hpp_x, pipe_y)], "low_pressure")

    # High-pressure discharge: HPP -> PG (0-25 bar) stub + inline CV -> internal RO manifold
    hpp_ro_turn = hpp_x + hpp_w + 76.0
    cv_x, cv_w, cv_h = hpp_x + hpp_w + 18.0, 38.0, 22.0
    V("cv_valve", cv_x, pipe_y - cv_h / 2, cv_w, cv_h, "badge", value="CV")
    reg_counts["cv"] += 1
    if int(instr.get("pg_high_qty") or 0) > 0:
        pg_hp_x, pg_hp_w, pg_hp_h = hpp_x + hpp_w + 10.0, 56.0, 24.0
        pg_hp_y = pipe_y - 62.0
        V("pg_high", pg_hp_x, pg_hp_y, pg_hp_w, pg_hp_h, "badge", value=f"PG\n{instr.get('pg_high_range') or '0-25 bar'}")
        reg_counts["pg_hp"] += 1
        E("pg_high_stub", [(pg_hp_x + pg_hp_w / 2, pg_hp_y + pg_hp_h), (pg_hp_x + pg_hp_w / 2, pipe_y)], "control", no_arrow=True)
    if int(instr.get("pg_high_qty") or 0) >= 2:
        pg_hp2_x, pg_hp2_y, pg_hp2_w, pg_hp2_h = in_mani_x - 24.0, ro_y - 36.0, 48.0, 24.0
        V("pg_high_2", pg_hp2_x, pg_hp2_y, pg_hp2_w, pg_hp2_h, "badge", value=f"PG\n{instr.get('pg_high_range') or '0-25 bar'}")
        reg_counts["pg_hp"] += 1
        E("pg_high_2_stub", [(in_mani_x, pg_hp2_y + pg_hp2_h), (in_mani_x, feed_y)], "control", no_arrow=True)
    E("pipe_hpp_cv", [(hpp_x + hpp_w, pipe_y), (cv_x, pipe_y)], "high_pressure")
    E(
        "pipe_hpp_ro",
        [(cv_x + cv_w, pipe_y), (hpp_ro_turn, pipe_y), (hpp_ro_turn, feed_y), (in_mani_x, feed_y)],
        "high_pressure",
    )

    # Control signal: Control Panel -> Feed Pump
    E(
        "pipe_control_feed",
        [(cp_x + cp_w / 2, cp_y + cp_h), (cp_x + cp_w / 2, 342), (feed_x + feed_w / 2, 342), (feed_x + feed_w / 2, pipe_y - feed_h / 2)],
        "control",
    )

    # ---------------------------- dosing lines (dedicated bus lanes) --------
    def _injection_x(point: str) -> float:
        if point == "before_sand_filter":
            return ((feed_x + feed_w) + (frp_xs[0] if frp_xs else cart_x)) / 2
        if point == "after_carbon_filter":
            left = (frp_xs[-1] + frp_w) if frp_xs else (feed_x + feed_w)
            return (left + cart_x) / 2
        if point == "before_hpp":
            return (cart_x + cart_w + hpp_x) / 2
        return (frp_xs[0] if frp_xs else cart_x)

    for i, c in enumerate(chem):
        ux = dos_start_x + i * (tank_w + tank_gap)
        point = str(c.get("injection_point") or "")
        inj_x = _injection_x(point)
        same_group = [g for g in chem if str(g.get("injection_point") or "") == point]
        k = same_group.index(c)
        inj_x += (k - (len(same_group) - 1) / 2) * 18.0
        lane_y = 262.0 + i * 18.0
        E(
            f"dose_line_{i + 1}",
            [(ux + tank_w / 2, 202), (ux + tank_w / 2, lane_y), (inj_x, lane_y), (inj_x, pipe_y)],
            "chemical",
        )

    # ---------------------------- pipe badges + mandatory stubs ------------
    target_pg_lp = int(instr.get("pg_low_qty") or 0)

    def _badge_seq(seg: dict[str, Any], x0: float, x1: float) -> None:
        g = x1 - x0
        items: list[tuple[str, float, float]] = []
        if seg.get("pg") and reg_counts["pg_lp"] < target_pg_lp:
            items.append(("pg", 50.0, 24.0))
        if seg.get("bv"):
            items.append(("bv", 28.0, 22.0))
        if seg.get("arv"):
            items.append(("arv", 46.0, 24.0))
        total = sum(w for _, w, _ in items)
        margin = max(4.0, (g - total) / (len(items) + 1)) if items else 0.0
        cx = x0 + margin
        for name, w, h in items:
            if name == "pg":
                label = f"PG\n{instr.get('pg_low_range') or '0-10 bar'}"
                y = pipe_y - 62.0
                V(f"{seg['id']}_{name}", cx, y, w, h, "badge", value=label)
                E(f"{seg['id']}_{name}_stub", [(cx + w / 2, y + h), (cx + w / 2, pipe_y)], "control", no_arrow=True)
                reg_counts["pg_lp"] += 1
            elif name == "bv":
                label = "BV"
                y = pipe_y - 11.0
                V(f"{seg['id']}_{name}", cx, y, w, h, "badge", value=label)
                E(f"{seg['id']}_{name}_tap", [(cx, pipe_y), (cx + w, pipe_y)], "low_pressure", no_arrow=True)
                reg_counts["bv"] += 1
            elif name == "arv":
                label = "ARV 1\""
                y = pipe_y - 62.0
                V(f"{seg['id']}_{name}", cx, y, w, h, "badge", value=label)
                E(f"{seg['id']}_{name}_stub", [(cx + w / 2, y + h), (cx + w / 2, pipe_y)], "control", no_arrow=True)
            cx += w + margin
        if seg.get("ps"):
            ps_x = x0 + (g - 58.0) / 2
            ps_y = pipe_y + 38.0
            V(f"{seg['id']}_ps", ps_x, ps_y, 58.0, 24.0, "badge", value="PS (KP1)")
            E(f"{seg['id']}_ps_stub", [(ps_x + 29.0, ps_y), (ps_x + 29.0, pipe_y)], "control", no_arrow=True)
            reg_counts["ps"] += 1

    for seg in seg_defs:
        x0, x1 = seg_ranges[seg["id"]]
        _badge_seq(seg, x0, x1)

    # Mount any remaining BoM low-pressure PGs on top of Cartridge Filter and FRP vessels
    extra_pg_anchors: list[tuple[float, float]] = [
        (cart_x + 4.0, pipe_y - cart_h / 2),
        (cart_x + cart_w - 44.0, pipe_y - cart_h / 2),
    ]
    for fx in frp_xs:
        extra_pg_anchors.append((fx + 2.0, pipe_y - frp_h / 2))
        extra_pg_anchors.append((fx + frp_w - 40.0, pipe_y - frp_h / 2))
    extra_pg_anchors.append((hpp_x + (hpp_w - 38.0) / 2, pipe_y - hpp_h / 2))
    extra_pg_anchors.append((raw_x + (raw_w - 38.0) / 2, pipe_y - raw_h / 2))
    extra_pg_idx = 0
    while reg_counts["pg_lp"] < target_pg_lp and extra_pg_idx < len(extra_pg_anchors):
        pg_w, pg_h = 38.0, 24.0
        px, top_y = extra_pg_anchors[extra_pg_idx]
        py = top_y - 40.0
        V(f"cart_pg_{extra_pg_idx + 1}", px, py, pg_w, pg_h, "badge", value=f"PG\n{instr.get('pg_low_range') or '0-10 bar'}")
        E(f"cart_pg_{extra_pg_idx + 1}_stub", [(px + pg_w / 2, py + pg_h), (px + pg_w / 2, top_y)], "control", no_arrow=True)
        reg_counts["pg_lp"] += 1
        extra_pg_idx += 1

    # ---------------------------- Zone 4 -----------------------------------
    if cip.get("included"):
        V("cip_tank", feed_x - 30, 625, 140, 56, "cip_tank", value=f"CIP TANK\n{_fmt_num(cip.get('capacity_l') or 0)} L")
        V("bv_cip", feed_x + 15, 576, 50, 22, "badge", value="BV CIP")
        E("cip_supply_1", [(feed_x + 40, 625), (feed_x + 40, 598)], "cip", no_arrow=True)
        E("cip_supply_2", [(feed_x + 40, 576), (feed_x + 40, pipe_y + feed_h / 2)], "cip")

    backwash_x0 = frp_xs[0] + frp_w / 2 if frp_xs else cart_x + cart_w / 2
    backwash_x1 = (frp_xs[-1] + frp_w / 2 if frp_xs else cart_x + cart_w / 2) + 120
    for i in range(max(1, len(frps))):
        bx = frp_xs[i] + frp_w / 2 if frp_xs else cart_x + cart_w / 2
        E(f"backwash_drop_{i + 1}", [(bx, pipe_y + frp_h / 2), (bx, 608)], "backwash")
    E("backwash_collect", [(backwash_x0, 608), (backwash_x1, 608)], "backwash")
    E("backwash_drain", [(backwash_x1, 608), (backwash_x1, 668)], "backwash")
    V("backwash_label", backwash_x0 + 20, 628, 160, 20, "pipe_label", value=_t(lang, "backwash"))
    V("drain_label", backwash_x1 - 20, 672, 80, 20, "pipe_label", value=_t(lang, "drain"))

    V(
        "product_tank",
        ro_x + 256,
        590,
        140,
        80,
        "product_tank",
        value=(
            f"{_t(lang, 'product')} {'(INCLUDED)' if product.get('included') else '(By Client / Not Included)'}\n"
            f"{_fmt_num(product.get('qty') or 0)}× {_fmt_num(product.get('capacity_l') or 0)}L\n"
            f"{product.get('piping') or ''}"
        ),
    )
    permeate_x = ro_x + 326
    if fm_qty_spec > 0:
        E("pipe_permeate", [(out_mani_x, permeate_y), (permeate_x, permeate_y), (permeate_x, fm1_y)], "permeate")
        E("pipe_permeate_tank", [(permeate_x, fm1_y + fm1_h), (permeate_x, 590)], "permeate")
    else:
        E("pipe_permeate", [(out_mani_x, permeate_y), (permeate_x, permeate_y), (permeate_x, 590)], "permeate")

    V("disclaimer", (width - 380) / 2, 728, 380, 22, "disclaimer", value=_t(lang, "disclaimer"))

    if has_dist:
        dist_labels = [
            ("dist_chlorine", "CHLORINE\nDOSING"),
            ("dist_pump", "JOCKEY\nPUMP"),
            ("dist_uv", "UV +\nPRESSURE TANK"),
        ]
        for i, (vid, label) in enumerate(dist_labels):
            V(vid, 700 + i * 130, 765, 110, 60, "distribution", value=label)
        E("pipe_distribution", [(ro_x + 326, 670), (ro_x + 326, 740), (755, 740), (755, 765)], "permeate")

    # ---------------------------- Zone 5 (Single-Source-of-Truth Legend) ----
    legend_y = 782 + (height - 1000)
    V("legend_box", 20, legend_y, width - 40, 178, "legend", is_container=True)
    col_gap = 24.0
    inner_w = (width - 40) - 32 - 2 * col_gap
    col_w = inner_w / 3
    col_xs = [36.0, 36.0 + col_w + col_gap, 36.0 + 2 * (col_w + col_gap)]
    headers = ["PIPE LEGEND", "INSTRUMENTATION", "VALVES & SKID"]
    for i, head in enumerate(headers):
        V(f"legend_col{i + 1}_header", col_xs[i], legend_y + 10, col_w, 18, "legend_header", value=head)

    col1_lines = [PIPE_STYLES[k]["legend_label"] for k in PIPE_STYLES]
    col2_lines = [
        f"PG (0-10 & 0-25 bar) \u00d7 {reg_counts['pg_lp'] + reg_counts['pg_hp']}",
        f"PS (KP1) \u00d7 {reg_counts['ps']}",
        f"FM \u00d7 {reg_counts['fm']}",
        f"ARV \u00d7 {reg_counts['arv']}",
        f"TDS Monitor \u00d7 {1 if instr.get('tds_monitor') else 0}",
        f"Cartridge Housing \u00d7 {reg_counts['cartridge_housing']}",
        f"RO Vessel \u00d7 {reg_counts['ro_vessel']}",
        f"Chemical Dosing \u00d7 {reg_counts['dosing_units']}",
    ]
    col3_lines = [
        f"CV \u00d7 {reg_counts['cv']}",
        f"NV \u00d7 {reg_counts['nv']}",
        f"MV \u00d7 {reg_counts['mv']}",
        f"BV \u00d7 {max(reg_counts['bv'], int(valves.get('bv_qty') or 0))}",
        f"Skid: {(spec.get('summary') or {}).get('skid') or '-'}",
        f"Total Pump: {(spec.get('summary') or {}).get('total_pump_kw') or '-'}",
    ]
    for i, lines in enumerate((col1_lines, col2_lines, col3_lines)):
        V(f"legend_col{i + 1}_body", col_xs[i], legend_y + 34, col_w, 138, "legend_body", value="\n".join(lines))

    # ---------------------------- metadata ---------------------------------
    meta = {
        "pipe_y": pipe_y,
        "ro_module_x": ro_x,
        "ro_feed_y": feed_y,
        "ro_reject_y": reject_y,
        "ro_permeate_y": permeate_y,
        "nv_center_y": nv_y + nv_h / 2,
        "mv_center_y": mv_y + mv_h / 2,
        "dosing_tank_gap": tank_gap,
        "dosing_tank_count": n_chem,
        "spine": {
            "raw_x": raw_x,
            "feed_x": feed_x,
            "frp_xs": frp_xs,
            "cart_x": cart_x,
            "hpp_x": hpp_x,
            "ro_x": ro_x,
        },
        "segments": {s["id"]: round(s["final_gap"], 2) for s in seg_defs},
    }

    return {
        "width": width,
        "height": height,
        "vertices": vertices,
        "edges": edges,
        "meta": meta,
        "zones": {
            "zone1_header": [26, 92],
            "zone2_equipment": [112, 350],
            "zone3_process": [370, 580],
            "zone4_lower": [580, 745],
            "zone5_legend": [legend_y, legend_y + 178],
        },
    }


# ===========================================================================
# SECTION 3 - draw.io generator
# ===========================================================================

_DRAWIO_KIND: dict[str, str] = {
    "canvas": "rounded=0;fillColor=none;strokeColor=none;",
    "header": "rounded=0;fillColor=#0A2540;strokeColor=none;",
    "title": "text;fillColor=none;strokeColor=none;fontColor=#FFFFFF;fontSize=15;fontStyle=1;align=left;verticalAlign=middle;",
    "subtitle": "text;fillColor=none;strokeColor=none;fontColor=#CBD5E1;fontSize=9.5;align=left;verticalAlign=middle;",
    "company_badge": "rounded=1;arcSize=18;fillColor=#F59E0B;strokeColor=#B45309;fontColor=#0A2540;fontSize=10;fontStyle=1;",
    "control_panel": "rounded=1;fillColor=#EFF6FF;strokeColor=#1E3A8A;strokeWidth=1.6;",
    "text_bold": "text;fillColor=none;strokeColor=none;fontColor=#0F172A;fontSize=10;fontStyle=1;align=left;verticalAlign=middle;",
    "text": "text;fillColor=none;strokeColor=none;fontColor=#334155;fontSize=9;align=left;verticalAlign=middle;",
    "dosing_tank": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=8;fillColor=#FEF3C7;strokeColor=#D97706;strokeWidth=1.6;fontColor=#78350F;fontSize=8;",
    "dosing_pump": "rounded=1;arcSize=30;fillColor=#FFFBEB;strokeColor=#B45309;strokeWidth=1.2;fontColor=#78350F;fontSize=7.5;",
    "ro_module": "rounded=1;fillColor=#F8FAFC;strokeColor=#1E3A8A;strokeWidth=1.6;dashed=1;dashPattern=8 6;",
    "ro_vessel": "rounded=1;arcSize=50;fillColor=#1E3A8A;strokeColor=#0F172A;strokeWidth=1.4;fontColor=#FFFFFF;fontSize=8;",
    "badge": "rounded=1;arcSize=36;fillColor=#FFFFFF;strokeColor=#475569;strokeWidth=1;fontColor=#0F172A;fontSize=7.5;",
    "drain": "rounded=0;fillColor=#FEF2F2;strokeColor=#DC2626;strokeWidth=1.4;fontColor=#7F1D1D;fontSize=9;fontStyle=1;",
    "raw_tank": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=9;fillColor=#EFF6FF;strokeColor=#1E40AF;strokeWidth=1.8;fontColor=#0F172A;fontSize=8;",
    "feed_pump": "rounded=1;arcSize=40;fillColor=#DBEAFE;strokeColor=#1E3A8A;strokeWidth=1.8;fontColor=#0F172A;fontSize=8;",
    "frp": "rounded=1;arcSize=40;fillColor=#E0F2FE;strokeColor=#0369A1;strokeWidth=1.6;fontColor=#0F172A;fontSize=7.5;",
    "cartridge": "rounded=1;fillColor=#E0F2FE;strokeColor=#0369A1;strokeWidth=1.6;fontColor=#0F172A;fontSize=7.5;",
    "cartridge_skid": "rounded=1;fillColor=none;strokeColor=#94A3B8;strokeWidth=1;dashed=1;dashPattern=6 4;",
    "hpp": "rounded=1;arcSize=40;fillColor=#BFDBFE;strokeColor=#1E3A8A;strokeWidth=1.8;fontColor=#0F172A;fontSize=8;",
    "cip_tank": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=8;fillColor=#ECFEFF;strokeColor=#0891B2;strokeWidth=1.6;fontColor=#164E63;fontSize=8;",
    "pipe_label": "text;fillColor=none;strokeColor=none;fontColor=#475569;fontSize=7.5;fontStyle=2;align=left;verticalAlign=middle;",
    "product_tank": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=9;fillColor=#ECFDF5;strokeColor=#059669;strokeWidth=1.6;fontColor=#064E3B;fontSize=8;",
    "disclaimer": "text;fillColor=none;strokeColor=none;fontColor=#DC2626;fontSize=10;fontStyle=1;align=center;verticalAlign=middle;",
    "distribution": "rounded=1;fillColor=#F0FDFA;strokeColor=#0D9488;strokeWidth=1.4;fontColor=#134E4A;fontSize=7.5;",
    "legend": "rounded=1;fillColor=#FFFFFF;strokeColor=#CBD5E1;strokeWidth=1.2;",
    "legend_header": "text;fillColor=none;strokeColor=none;fontColor=#0F172A;fontSize=8.5;fontStyle=1;align=left;verticalAlign=middle;",
    "legend_body": "text;fillColor=none;strokeColor=none;fontColor=#334155;fontSize=8;align=left;verticalAlign=top;",
    "equip_label": "text;fillColor=none;strokeColor=none;fontColor=#0F172A;fontSize=7.5;fontStyle=1;align=center;verticalAlign=top;",
}


def _drawio_style(v: dict[str, Any]) -> str:
    base = "html=1;whiteSpace=wrap;verticalAlign=middle;align=center;"
    if v.get("is_container"):
        base += "container=1;collapsible=0;pointerEvents=0;"
    base += _DRAWIO_KIND.get(v["kind"], "rounded=1;fillColor=#FFFFFF;strokeColor=#334155;")
    return base


def _drawio_edge_style(e: dict[str, Any]) -> str:
    st = PIPE_STYLES.get(e["kind"], PIPE_STYLES["low_pressure"])
    style = (
        f"edgeStyle=none;rounded=0;html=1;strokeColor={st['color']};strokeWidth={st['width']};"
        "endArrow=block;endFill=1;"
    )
    if st["dash"]:
        style += f"dashed=1;dashPattern={st['dash'][0]} {st['dash'][1]};"
    return style


def _drawio_value(value: str) -> str:
    return str(value or "").replace("\n", "<br>")


def _layout_to_drawio_xml(project: Project, layout: dict[str, Any]) -> str:
    """Serialize a layout dict ({width, height, vertices, edges}) to draw.io mxGraph XML."""
    width, height = int(layout["width"]), int(layout["height"])

    mxfile = ET.Element("mxfile", host="draw.io", agent="TiWA-PFD-Composer", version="24.7.17")
    diagram = ET.SubElement(
        mxfile,
        "diagram",
        id=f"pfd-{getattr(project, 'id', 'project')}",
        name=f"PFD {getattr(project, 'proposal_no', '')}".strip(),
    )
    model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx=str(width),
        dy=str(height),
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth=str(width),
        pageHeight=str(height),
        background="#FFFFFF",
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")

    for v in layout["vertices"]:
        cell = ET.SubElement(
            root,
            "mxCell",
            id=str(v["id"]),
            value=_drawio_value(v.get("value", "")),
            style=_drawio_style(v),
            vertex="1",
            parent="1",
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            x=_fmt_num(v["x"]),
            y=_fmt_num(v["y"]),
            width=_fmt_num(v["w"]),
            height=_fmt_num(v["h"]),
            **{"as": "geometry"},
        )

    for e in layout["edges"]:
        attrs: dict[str, str] = {
            "id": str(e["id"]),
            "value": _drawio_value(e.get("value", "")),
            "style": _drawio_edge_style(e),
            "edge": "1",
            "parent": "1",
        }
        if e.get("source"):
            attrs["source"] = str(e["source"])
        if e.get("target"):
            attrs["target"] = str(e["target"])
        cell = ET.SubElement(root, "mxCell", **attrs)
        geom = ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
        pts = e["points"]
        ET.SubElement(geom, "mxPoint", x=_fmt_num(pts[0][0]), y=_fmt_num(pts[0][1]), **{"as": "sourcePoint"})
        ET.SubElement(geom, "mxPoint", x=_fmt_num(pts[-1][0]), y=_fmt_num(pts[-1][1]), **{"as": "targetPoint"})
        arr = ET.SubElement(geom, "Array", **{"as": "points"})
        for px, py in pts[1:-1]:
            ET.SubElement(arr, "mxPoint", x=_fmt_num(px), y=_fmt_num(py))

    ET.indent(mxfile, space="  ")
    return ET.tostring(mxfile, encoding="unicode")


_LLM_PFD_CACHE: dict[str, dict[str, Any]] = {}

PFD_LLM_SYSTEM_PROMPT = """You are a Senior Water Treatment Process Engineer & draw.io PFD Architect for PT Tirtamakmur Wisesa Abadi (TIWA BIOWATER).
Your task is to generate a complete, collision-free, technically accurate Process Flow Diagram (PFD) layout JSON from the provided pfd_spec.json.
Return ONLY valid JSON with keys: "width", "height", "vertices", "edges".

STRICT RULES:
1. Canvas: width >= 1840 (expand width if many FRP/equipment units), height = 1000 (or 1120 if distribution equipment is included).
2. 5 Vertical Zones:
   - Zone 1 Header (y=26..92): header banner, title, subtitle, company_badge.
   - Zone 2 Upper (y=112..350): control_panel (left), chemical dosing_tank + dosing_pump (top center), ro_module (container=true, is_container=true) with ro_vessel inside + NV/MV bypass + FM2 + drain (top right).
   - Zone 3 Spine (y=370..580): left-to-right main flow: raw_tank -> feed_pump -> pretreatment_frp -> cartridge_skid (is_container=true) + cartridge -> hpp.
   - Zone 4 Lower (y=580..745): cip_tank below feed_pump (if included), product_tank (bottom right), distribution (if active), disclaimer ("DISCLAIMER: ILLUSTRATION ONLY").
   - Zone 5 Legend (y=782..960 or y=902..1080): legend container (is_container=true) + legend_header + 3 columns (legend_col1, legend_col2, legend_col3).
3. Process Placement Rules:
   - NaOCl dosing injects AFTER feed_pump and BEFORE first Sand Filter.
   - SMBS and Antiscalant inject AFTER Carbon Filter and BEFORE Cartridge Filter (tank horizontal gap >= 28 px).
   - PS (KP1) sits BELOW main pipe between Cartridge Filter and HPP; PG6 sits ABOVE pipe (opposite).
   - PG High (0-25 bar) sits on PPR PN20 high-pressure line AFTER HPP Check Valve before RO Membrane Module.
   - Zero-Crossing RO Module: Feed enters left-middle (y~272), Concentrate exits top-right (y~234) -> NV 1" & MV 3/4" bypass (vertical gap >= 64 px) -> FM 2 -> DRAIN; Permeate exits bottom-right (y~308) -> FM 1 -> Product Tank.
4. Anti-Overlap & Quality Gate:
   - Every non-container vertex MUST have zero bounding-box overlap with every other non-container vertex!
   - Legend text MUST include exact counts matching pfd_spec.json in format: "PG × N", "FM × N", "ARV × N", "Cartridge Housing × N", "RO Vessel × N", "Chemical Dosing × N".
5. Vertex schema:
   {"id": str, "kind": one of ["header","title","subtitle","company_badge","control_panel","text_bold","text","dosing_tank","dosing_pump","ro_module","ro_vessel","badge","drain","raw_tank","feed_pump","frp","cartridge","cartridge_skid","hpp","cip_tank","pipe_label","product_tank","disclaimer","distribution","legend","legend_header","legend_body"], "x": number, "y": number, "w": number, "h": number, "value": str, "is_container": bool}
6. Edge schema:
   {"id": str, "kind": one of ["low_pressure","high_pressure","chemical","permeate","reject","backwash","auto_flush","cip","control"], "source": str|null, "target": str|null, "points": [[x,y], ...], "color": "#1E293B"|"#1D4ED8"|"#DC2626"|"#0D9488"|"#64748B"|"#B45309"|"#D97706", "width": number, "dashed": bool, "value": str}
"""


def _has_configured_llm() -> bool:
    s = load_settings()
    return bool(
        (getattr(s, "openrouter_api_key", "") or "").strip()
        or (getattr(s, "gemini_api_key", "") or "").strip()
        or (getattr(s, "openai_api_key", "") or "").strip()
    )


def _run_coro_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result(timeout=120)


def _sanitize_llm_layout(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    raw_verts = raw.get("vertices")
    raw_edges = raw.get("edges")
    if not isinstance(raw_verts, list) or not raw_verts or not isinstance(raw_edges, list):
        return None
    width = int(max(1200, _num(raw.get("width"), 1840)))
    height = int(max(800, _num(raw.get("height"), 1000)))
    vertices: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, v in enumerate(raw_verts):
        if not isinstance(v, dict):
            continue
        vid = str(v.get("id") or f"v_{idx}").strip()
        if vid in ("0", "1") or vid in seen_ids:
            vid = f"{vid}_{idx}"
        seen_ids.add(vid)
        kind = str(v.get("kind") or "text").strip()
        if kind not in _DRAWIO_KIND:
            kind = "text"
        vertices.append({
            "id": vid,
            "kind": kind,
            "x": float(_num(v.get("x"), 0)),
            "y": float(_num(v.get("y"), 0)),
            "w": max(1.0, float(_num(v.get("w"), 80))),
            "h": max(1.0, float(_num(v.get("h"), 30))),
            "value": str(v.get("value") or ""),
            "is_container": bool(v.get("is_container", kind in ("ro_module", "cartridge_skid", "legend"))),
        })
    edges: list[dict[str, Any]] = []
    for idx, e in enumerate(raw_edges):
        if not isinstance(e, dict):
            continue
        pts_raw = e.get("points")
        if not isinstance(pts_raw, list) or len(pts_raw) < 2:
            continue
        pts: list[list[float]] = []
        for pt in pts_raw:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                pts.append([float(_num(pt[0], 0)), float(_num(pt[1], 0))])
        if len(pts) < 2:
            continue
        eid = str(e.get("id") or f"e_{idx}").strip()
        if eid in ("0", "1") or eid in seen_ids:
            eid = f"edge_{idx}_{eid}"
        seen_ids.add(eid)
        color = str(e.get("color") or "#1E293B").strip()
        dashed = bool(e.get("dashed", False))
        ekind = str(e.get("kind") or "").strip()
        if ekind not in PIPE_STYLES:
            color_up = color.upper()
            if color_up == "#1D4ED8":
                ekind = "high_pressure"
            elif color_up == "#DC2626":
                ekind = "chemical"
            elif color_up == "#0D9488":
                ekind = "permeate"
            elif color_up == "#B45309":
                ekind = "auto_flush"
            elif color_up == "#D97706":
                ekind = "cip"
            elif color_up == "#64748B":
                ekind = "backwash" if dashed else "reject"
            else:
                ekind = "low_pressure"
        edges.append({
            "id": eid,
            "kind": ekind,
            "source": str(e["source"]) if e.get("source") else None,
            "target": str(e["target"]) if e.get("target") else None,
            "points": pts,
            "color": color,
            "width": float(_num(e.get("width"), 2.0)) or 2.0,
            "dashed": dashed,
            "value": str(e.get("value") or ""),
            "no_arrow": bool(e.get("no_arrow", False)),
        })
    if not vertices or not edges:
        return None
    return {
        "width": width,
        "height": height,
        "vertices": vertices,
        "edges": edges,
        "meta": {"generator_mode": "LLM"},
    }


def _generate_pfd_layout_via_llm(project: Project, spec: dict[str, Any], lang: str = "id") -> dict[str, Any] | None:
    """Generate and quality-gate-verify PFD layout JSON via the configured LLM, with disk+memory cache."""
    if not _has_configured_llm():
        return None
    from app.services.extractor_llm import call_llm_json

    pid = getattr(project, "id", "x")
    spec_hash = hashlib.sha256(
        json.dumps({"spec": spec, "lang": lang}, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    cache_key = f"{pid}_{lang}_{spec_hash}"
    if cache_key in _LLM_PFD_CACHE:
        return _LLM_PFD_CACHE[cache_key]

    cache_file = EXPORTS_DIR / f"pfd_llm_layout_{cache_key}.json"
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            sanitized = _sanitize_llm_layout(cached)
            if sanitized is not None:
                _LLM_PFD_CACHE[cache_key] = sanitized
                return sanitized
        except Exception:
            pass

    prompt = (
        f"Generate the complete PFD layout JSON (language='{lang}') for the following pfd_spec.json.\n"
        f"Remember: ALL non-container vertices must have ZERO bounding-box overlap, and legend_col2/legend_col3 "
        f"must include exact counts: PG x {int((spec.get('instrumentation') or {}).get('pg_low_qty') or 0) + int((spec.get('instrumentation') or {}).get('pg_high_qty') or 0)}, "
        f"FM x {int((spec.get('instrumentation') or {}).get('flow_meter_qty') or 0)}, "
        f"ARV x {int((spec.get('instrumentation') or {}).get('arv_qty') or 0)}, "
        f"Cartridge Housing x {int((spec.get('cartridge_filter') or {}).get('qty') or 0)}, "
        f"RO Vessel x {int((spec.get('ro_module') or {}).get('vessel_qty') or 0)}, "
        f"Chemical Dosing x {len(spec.get('chemical_dosing') or [])} (use unicode multiplication sign '\u00d7' or 'x').\n\n"
        f"<pfd_spec>\n{json.dumps(spec, ensure_ascii=False, indent=2)}\n</pfd_spec>"
    )

    try:
        raw = _run_coro_sync(
            call_llm_json(
                prompt,
                reasoning_effort="high",
                system_prompt=PFD_LLM_SYSTEM_PROMPT,
            )
        )
    except Exception as exc:
        logger.warning("LLM PFD generation failed (%s); using deterministic fallback", exc)
        return None

    layout = _sanitize_llm_layout(raw)
    if layout is None:
        return None

    # Quality gate + 1-shot LLM repair if overlaps or legend mismatches exist
    xml = _layout_to_drawio_xml(project, layout)
    qa = validate_pfd_artifacts(xml, spec)
    if not qa["ok"]:
        repair_prompt = (
            "Your previous PFD layout JSON failed the automated Quality Gate with these errors:\n"
            + "\n".join(f"- {err}" for err in qa["errors"])
            + "\n\nFix ALL bounding-box overlaps and legend count mismatches and return the corrected full JSON.\n"
            + f"<previous_layout>\n{json.dumps(layout, ensure_ascii=False)}\n</previous_layout>"
        )
        try:
            repaired_raw = _run_coro_sync(
                call_llm_json(
                    repair_prompt,
                    reasoning_effort="high",
                    system_prompt=PFD_LLM_SYSTEM_PROMPT,
                )
            )
            repaired = _sanitize_llm_layout(repaired_raw)
            if repaired is not None:
                repaired_xml = _layout_to_drawio_xml(project, repaired)
                repaired_qa = validate_pfd_artifacts(repaired_xml, spec)
                if repaired_qa["ok"] or len(repaired_qa["errors"]) < len(qa["errors"]):
                    layout = repaired
                    qa = repaired_qa
        except Exception as exc:
            logger.warning("LLM PFD repair pass failed (%s)", exc)

    if not qa["ok"]:
        logger.warning("LLM PFD failed quality gate (%s); using deterministic fallback", qa["errors"][:3])
        return None

    _LLM_PFD_CACHE[cache_key] = layout
    try:
        cache_file.write_text(json.dumps(layout, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return layout


def _apply_stage1_config_to_spec(spec: dict[str, Any], cfg: Any) -> dict[str, Any]:
    """Merge Pydantic-validated Stage 1 PFDConfig into canonical spec without overriding counts with LLM guesses."""
    out = dict(spec)
    proj = dict(out.get("project") or {})
    proj["title"] = cfg.meta.system_title or proj.get("title")
    proj["location"] = cfg.meta.project_name or proj.get("location")
    proj["client"] = cfg.meta.client_name
    if cfg.meta.doc_code:
        proj["proposal_no"] = cfg.meta.doc_code
    out["project"] = proj

    feed = dict(out.get("feed_pump") or {})
    if cfg.feed_pump.model:
        feed["model"] = cfg.feed_pump.model
    if cfg.feed_pump.power_kw > 0:
        feed["power"] = f"{cfg.feed_pump.power_kw:g} kW"
    out["feed_pump"] = feed

    hpp = dict(out.get("hpp") or {})
    if cfg.hpp_pump.model:
        hpp["model"] = cfg.hpp_pump.model
    if cfg.hpp_pump.power_kw > 0:
        hpp["power"] = f"{cfg.hpp_pump.power_kw:g} kW"
    out["hpp"] = hpp

    ro = dict(out.get("ro_module") or {})
    if cfg.ro_module.membrane_model:
        ro["membrane_model"] = cfg.ro_module.membrane_model
    if cfg.ro_module.vessel_model:
        ro["housing_model"] = cfg.ro_module.vessel_model
    out["ro_module"] = ro
    return out


def resolve_pfd_layout(
    project: Project,
    spec: dict[str, Any] | None = None,
    *,
    lang: str = "id",
    use_llm: bool = True,
) -> dict[str, Any]:
    """2-Stage PFD Pipeline: Stage 1 LLM extracts PFDConfig -> Stage 2 deterministic layout engine."""
    resolved_spec = spec or extract_pfd_spec(project, lang=lang)
    stage_mode = "DETERMINISTIC_FALLBACK"
    if use_llm:
        from app.services.pfd_schema import extract_pfd_config_via_llm

        cfg = extract_pfd_config_via_llm(project, resolved_spec, lang=lang)
        if cfg is not None:
            resolved_spec = _apply_stage1_config_to_spec(resolved_spec, cfg)
            stage_mode = "2STAGE_LLM_CONFIG_DETERMINISTIC_LAYOUT"
    layout = compute_pfd_layout(resolved_spec, lang=lang)
    layout.setdefault("meta", {})["generator_mode"] = stage_mode
    return layout


def compose_pfd_drawio(project: Project, lang: str = "id", *, use_llm: bool = True) -> str:
    """Generate a native draw.io (mxGraph) XML string (LLM-first with deterministic fallback)."""
    spec = extract_pfd_spec(project, lang=lang)
    layout = resolve_pfd_layout(project, spec, lang=lang, use_llm=use_llm)
    return _layout_to_drawio_xml(project, layout)


def generate_pfd_drawio(
    project: Project,
    out_path: Path | None = None,
    lang: str = "id",
    *,
    use_llm: bool = True,
) -> Path:
    """Write the draw.io XML to disk (defaults to ``EXPORTS_DIR/pfd_project_<id>.drawio``)."""
    xml_text = compose_pfd_drawio(project, lang=lang, use_llm=use_llm)
    if out_path is None:
        out_path = EXPORTS_DIR / f"pfd_project_{getattr(project, 'id', 'x')}.drawio"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(xml_text, encoding="utf-8")
    return out_path


# ===========================================================================
# SECTION 4 - SVG renderer (vector, PyMuPDF-friendly)
# ===========================================================================

_SVG_FONT = "Arial, Helvetica, sans-serif"


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else ""), {'"': "&quot;"})


def _fit_text(text: str, size: float, width: float, max_lines: int = 2) -> list[str]:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    max_chars = max(4, int(width / (size * 0.58)))
    if max_chars <= 0:
        return [text]
    words = text.split(" ")
    lines: list[str] = []
    cur = ""
    for word in words:
        cand = f"{cur} {word}".strip()
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = word
            if len(lines) == max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def _wrap_value(value: str, size: float, width: float, max_lines: int = 2) -> list[str]:
    raw = str(value or "").replace("<br/>", "\n").replace("<br>", "\n").split("\n")
    out: list[str] = []
    for chunk in raw:
        if len(out) >= max_lines:
            break
        if not chunk.strip():
            continue
        out.extend(_fit_text(chunk, size, width, max_lines - len(out)))
    return out[:max_lines] or [""]


def _text(x: float, y: float, value: str, size: float = 9, fill: str = "#0F172A", anchor: str = "middle", weight: str = "normal", italic: bool = False, opacity: float | None = None) -> str:
    extra = ' font-style="italic"' if italic else ""
    if opacity is not None:
        extra += f' opacity="{opacity}"'
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{_SVG_FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{extra}>{_esc(value)}</text>'
    )


def _rect(x: float, y: float, w: float, h: float, fill: str, stroke: str | None = None, sw: float = 1.0, rx: float = 0) -> str:
    rx_attr = f' rx="{rx}"' if rx else ""
    stroke_attr = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ' stroke="none"'
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"{rx_attr} fill="{fill}"{stroke_attr}/>'


def _dash_polyline(points: list[tuple[float, float]], on: float, off: float) -> list[tuple[float, float, float, float]]:
    out: list[tuple[float, float, float, float]] = []
    drawing = True
    remaining = on
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len <= 1e-9:
            continue
        t = 0.0
        while t < seg_len - 1e-9:
            step = min(remaining, seg_len - t)
            if drawing:
                ax = x1 + (x2 - x1) * (t / seg_len)
                ay = y1 + (y2 - y1) * (t / seg_len)
                bx = x1 + (x2 - x1) * ((t + step) / seg_len)
                by = y1 + (y2 - y1) * ((t + step) / seg_len)
                out.append((ax, ay, bx, by))
            t += step
            remaining -= step
            if remaining <= 1e-9:
                drawing = not drawing
                remaining = on if drawing else off
    return out


def _dash_rect(x: float, y: float, w: float, h: float, on: float = 8, off: float = 6) -> list[tuple[float, float, float, float]]:
    return _dash_polyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)],
        on,
        off,
    )


def _lines(segs: list[tuple[float, float, float, float]], color: str, sw: float) -> list[str]:
    return [
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{sw}" stroke-linecap="butt"/>'
        for x1, y1, x2, y2 in segs
    ]


def _arrowhead(p1: tuple[float, float], p2: tuple[float, float], color: str, size: float = 7.0) -> str:
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    base = (p2[0] - ux * size, p2[1] - uy * size)
    a = (base[0] + px * size * 0.5, base[1] + py * size * 0.5)
    b = (base[0] - px * size * 0.5, base[1] - py * size * 0.5)
    return f'<polygon points="{p2[0]:.1f},{p2[1]:.1f} {a[0]:.1f},{a[1]:.1f} {b[0]:.1f},{b[1]:.1f}" fill="{color}"/>'


def _svg_edge(e: dict[str, Any]) -> list[str]:
    st = PIPE_STYLES.get(e["kind"], PIPE_STYLES["low_pressure"])
    color, sw = st["color"], st["width"]
    pts = [(float(x), float(y)) for x, y in e["points"]]
    out: list[str] = []
    if st["dash"]:
        out.extend(_lines(_dash_polyline(pts, st["dash"][0], st["dash"][1]), color, sw))
    else:
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"/>')
    if len(pts) >= 2 and not e.get("no_arrow"):
        out.append(_arrowhead(pts[-2], pts[-1], color))
    return out


def _box_text(v: dict[str, Any], size: float, fill: str, weight: str = "bold", anchor: str = "middle", max_lines: int = 2, italic: bool = False) -> list[str]:
    lines = _wrap_value(v["value"], size, v["w"] - 8, max_lines)
    lh = size * 1.25
    cy = v["y"] + v["h"] / 2 - (len(lines) - 1) * lh / 2
    out: list[str] = []
    for i, line in enumerate(lines):
        yy = cy + i * lh + size * 0.35
        xx = v["x"] + v["w"] / 2 if anchor == "middle" else v["x"] + 5
        out.append(_text(xx, yy, line, size, fill, anchor, weight, italic))
    return out


def _cylinder(x: float, y: float, w: float, h: float, fill: str, stroke: str, sw: float = 1.6, dashed: bool = False) -> list[str]:
    ry = min(9.0, h / 6)
    out: list[str] = []
    if dashed:
        out.append(_rect(x, y, w, h, "#FFFFFF"))
        out.extend(_lines(_dash_rect(x, y, w, h, 6, 4), stroke, sw))
        out.append(f'<path d="M {x:.1f} {y + ry:.1f} A {w / 2:.1f} {ry:.1f} 0 0 1 {x + w:.1f} {y + ry:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw}"/>')
    else:
        out.append(f'<path d="M {x:.1f} {y + ry:.1f} L {x:.1f} {y + h - ry:.1f} A {w / 2:.1f} {ry:.1f} 0 0 0 {x + w:.1f} {y + h - ry:.1f} L {x + w:.1f} {y + ry:.1f} Z" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        out.append(f'<ellipse cx="{x + w / 2:.1f}" cy="{y + ry:.1f}" rx="{w / 2:.1f}" ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    return out


def _pump_shape(x: float, y: float, w: float, h: float, fill: str, stroke: str, label: str = "", size: float = 8) -> list[str]:
    cx, cy = x + w / 2, y + h / 2
    r = min(w, h) / 2 - 4
    return [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>',
        f'<polygon points="{cx - r * 0.42:.1f},{cy - r * 0.36:.1f} {cx + r * 0.5:.1f},{cy:.1f} {cx - r * 0.42:.1f},{cy + r * 0.36:.1f}" fill="{stroke}" opacity="0.85"/>',
    ]


def _svg_vertex(v: dict[str, Any], embed_images: bool) -> list[str]:
    kind = v["kind"]
    x, y, w, h = v["x"], v["y"], v["w"], v["h"]
    out: list[str] = []

    if kind == "canvas":
        out.append(_rect(0, 0, w, h, "#F8FAFC"))
        out.append(_rect(10, 10, w - 20, h - 20, "none", "#CBD5E1", 1.5, rx=12))
    elif kind == "header":
        out.append(_rect(x, y, w, h, "#0A2540", rx=8))
    elif kind == "title":
        out.extend(_box_text(v, 15, "#FFFFFF", "bold", "left", 1))
    elif kind == "subtitle":
        out.extend(_box_text(v, 9.5, "#CBD5E1", "normal", "left", 1))
    elif kind == "company_badge":
        out.append(_rect(x, y, w, h, "#F59E0B", "#B45309", 1.2, rx=8))
        out.extend(_box_text(v, 10, "#0A2540", "bold", "middle", 2))
    elif kind == "control_panel":
        out.append(_rect(x, y, w, h, "#EFF6FF", "#1E3A8A", 1.6, rx=8))
        out.append(_rect(x, y, w, 4, "#1E3A8A", rx=2))
    elif kind == "text_bold":
        out.extend(_box_text(v, 10, "#0F172A", "bold", "left", 1))
    elif kind == "text":
        out.extend(_box_text(v, 9, "#334155", "normal", "left", 1))
    elif kind == "dosing_tank":
        out.extend(_cylinder(x, y, w, h, "#FEF3C7", "#D97706", 1.5))
        out.extend(_box_text(v, 7.5, "#78350F", "bold", "middle", 2))
    elif kind == "dosing_pump":
        out.append(_rect(x, y, w, h, "#FFFBEB", "#B45309", 1.2, rx=6))
        out.append(f'<circle cx="{x + 12:.1f}" cy="{y + h / 2:.1f}" r="6" fill="#B45309" opacity="0.7"/>')
        out.append(_text(x + w / 2 + 5, y + h / 2 + 3, v["value"], 7.5, "#78350F", "middle", "bold"))
    elif kind == "ro_module":
        out.append(_rect(x, y, w, h, "#F8FAFC"))
        out.extend(_lines(_dash_rect(x, y, w, h, 8, 6), "#1E3A8A", 1.6))
    elif kind == "ro_vessel":
        out.append(_rect(x, y, w, h, "#1E3A8A", "#0F172A", 1.4, rx=h / 2))
        out.append(f'<circle cx="{x + w - 6:.1f}" cy="{y + h / 2:.1f}" r="4" fill="#93C5FD"/>')
        out.extend(_box_text(v, 7.5, "#FFFFFF", "bold", "middle", 2))
    elif kind == "badge":
        out.append(_rect(x, y, w, h, "#FFFFFF", "#475569", 1.0, rx=4))
        out.extend(_box_text(v, 7.2, "#0F172A", "bold", "middle", 2))
    elif kind == "drain":
        out.append(_rect(x, y, w, h, "#FEF2F2", "#DC2626", 1.4))
        out.extend(_box_text(v, 9, "#7F1D1D", "bold", "middle", 1))
    elif kind == "raw_tank":
        dashed = "EXISTING" in str(v["value"]).upper() or "BY CLIENT" in str(v["value"]).upper()
        out.extend(_cylinder(x, y, w, h, "#FFFFFF" if dashed else "#EFF6FF", "#1E40AF", 1.8, dashed=dashed))
        out.extend(_box_text(v, 8, "#0F172A", "bold", "middle", 3))
    elif kind == "feed_pump":
        out.extend(_pump_shape(x, y, w, h, "#DBEAFE", "#1E3A8A", v["value"], 7.5))
    elif kind == "frp":
        out.append(_rect(x, y, w, h, "#E0F2FE", "#0369A1", 1.6, rx=14))
        out.append(_rect(x + 12, y - 6, w - 24, 12, "#BAE6FD", "#0369A1", 1.2, rx=4))
        out.extend(_box_text(v, 7.2, "#0F172A", "bold", "middle", 3))
    elif kind == "cartridge":
        out.append(_rect(x, y, w, h, "#E0F2FE", "#0369A1", 1.6, rx=6))
        n_tubes = 4
        tw = (w - 16) / n_tubes
        for i in range(n_tubes):
            out.append(_rect(x + 8 + i * tw + 2, y + 8, tw - 4, h - 16, "#FFFFFF", "#0369A1", 1.0, rx=3))
    elif kind == "equip_label":
        out.extend(_box_text(v, 7.5, "#0F172A", "bold", "middle", 3))
    elif kind == "cartridge_skid":
        out.extend(_lines(_dash_rect(x, y, w, h, 6, 4), "#94A3B8", 1.0))
    elif kind == "hpp":
        out.extend(_pump_shape(x, y, w, h, "#BFDBFE", "#1E3A8A", v["value"], 7.5))
    elif kind == "cip_tank":
        out.extend(_cylinder(x, y, w, h, "#ECFEFF", "#0891B2", 1.6))
        out.extend(_box_text(v, 8, "#164E63", "bold", "middle", 2))
    elif kind == "pipe_label":
        out.extend(_box_text(v, 7.5, "#475569", "normal", "left", 1, italic=True))
    elif kind == "product_tank":
        dashed = not product_included_from_value(v["value"])
        out.extend(_cylinder(x, y, w, h, "#FFFFFF" if dashed else "#ECFDF5", "#059669", 1.6, dashed=dashed))
        out.extend(_box_text(v, 7.5, "#064E3B", "bold", "middle", 3))
    elif kind == "disclaimer":
        out.append(_text(x + w / 2, y + h / 2 + 4, v["value"], 10, "#DC2626", "middle", "bold"))
    elif kind == "distribution":
        out.append(_rect(x, y, w, h, "#F0FDFA", "#0D9488", 1.4, rx=6))
        out.extend(_box_text(v, 7.5, "#134E4A", "bold", "middle", 2))
    elif kind == "legend":
        out.append(_rect(x, y, w, h, "#FFFFFF", "#CBD5E1", 1.2, rx=10))
    elif kind == "legend_header":
        out.extend(_box_text(v, 8.5, "#0F172A", "bold", "left", 1))
    elif kind == "legend_body":
        lines = str(v["value"]).split("\n")
        lh = 13.0
        for i, line in enumerate(lines):
            yy = y + 12 + i * lh
            if kind == "legend_body" and v["id"].startswith("legend_col1"):
                st = next(
                    (s for s in PIPE_STYLES.values() if s["legend_label"].lower() == line.strip().lower()),
                    PIPE_STYLES["low_pressure"],
                )
                if st["dash"]:
                    out.extend(_lines(_dash_polyline([(x, yy - 3), (x + 22, yy - 3)], st["dash"][0], st["dash"][1]), st["color"], float(st["width"])))
                else:
                    out.append(f'<line x1="{x:.1f}" y1="{yy - 3:.1f}" x2="{x + 22:.1f}" y2="{yy - 3:.1f}" stroke="{st["color"]}" stroke-width="{st["width"]}"/>')
                out.append(_text(x + 28, yy, line, 8, "#334155", "start", "normal"))
            else:
                out.append(_text(x + 2, yy, line, 8, "#334155", "start", "normal"))
    else:
        out.append(_rect(x, y, w, h, "#FFFFFF", "#475569", 1.0))
        out.extend(_box_text(v, 8, "#0F172A", "normal", "middle", 2))

    return out


def product_included_from_value(value: str) -> bool:
    """Product tank label is solid only when the tank is included."""
    upper = value.upper()
    return "NOT INCLUDED" not in upper and "BY CLIENT" not in upper


def compose_pfd_svg(
    project: Project,
    embed_images: bool = True,
    lang: str = "id",
    *,
    use_llm: bool = True,
) -> str:
    """Generate a clean vector engineering PFD (SVG) (LLM-first with deterministic fallback)."""
    spec = extract_pfd_spec(project, lang=lang)
    layout = resolve_pfd_layout(project, spec, lang=lang, use_llm=use_llm)
    width, height = layout["width"], layout["height"]

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'style="background:#F8FAFC;font-family:{_SVG_FONT};">',
    ]

    # containers first (background), then pipes, then equipment / labels
    for v in layout["vertices"]:
        if v["is_container"]:
            parts.extend(_svg_vertex(v, embed_images))
    for e in layout["edges"]:
        parts.extend(_svg_edge(e))
    for v in layout["vertices"]:
        if not v["is_container"]:
            parts.extend(_svg_vertex(v, embed_images))
    parts.append("</svg>")
    return "\n".join(parts)


# ===========================================================================
# SECTION 5 - PNG rasterizer (PyMuPDF)
# ===========================================================================

def render_pfd_png(
    project: Project,
    out_path: Path | None = None,
    lang: str = "id",
    scale: float = 1.5,
    *,
    use_llm: bool = True,
) -> Path:
    """Rasterize the SVG PFD to PNG (1.5x -> 2760x1500 for the standard canvas)."""
    import os

    import pymupdf

    svg = compose_pfd_svg(project, embed_images=False, lang=lang, use_llm=use_llm)
    doc = pymupdf.open(stream=svg.encode("utf-8"), filetype="svg")
    try:
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        if out_path is None:
            out_path = EXPORTS_DIR / f"pfd_project_{getattr(project, 'id', 'x')}.png"
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: never let a concurrent reader (reportlab/DOCX/PDF) see a partial PNG.
        tmp_path = out_path.with_name(out_path.name + ".tmp.png")
        pix.save(str(tmp_path))
        os.replace(tmp_path, out_path)
    finally:
        doc.close()
    return out_path


# ===========================================================================
# SECTION 6 - Quality gate / validator
# ===========================================================================

def _rect_intersects(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def _strip_tags(value: str) -> str:
    return re.sub(r"<[^>]+>", "", value or "")


def validate_pfd_artifacts(drawio_xml: str, spec: dict[str, Any]) -> dict[str, Any]:
    """Quality gate: XML validity, unique IDs, bbox overlaps and BoM legend counts."""
    result: dict[str, Any] = {
        "ok": True,
        "errors": [],
        "warnings": [],
        "overlaps": [],
        "vertices_checked": 0,
        "containers": [],
        "legend_counts": {},
    }
    try:
        root_el = ET.fromstring(drawio_xml)
    except ET.ParseError as exc:
        result["ok"] = False
        result["errors"].append(f"XML parse error: {exc}")
        return result

    ids: list[str] = []
    boxes: list[tuple[str, float, float, float, float]] = []
    cell_values: dict[str, str] = {}

    for cell in root_el.iter("mxCell"):
        cid = cell.get("id")
        if cid is None:
            result["errors"].append("mxCell without id attribute")
            continue
        ids.append(cid)
        cell_values[cid] = _strip_tags(cell.get("value") or "")
        if cell.get("vertex") != "1":
            continue
        geom = cell.find("mxGeometry")
        if geom is None:
            result["errors"].append(f"vertex {cid} has no mxGeometry")
            continue
        style = cell.get("style") or ""
        is_container = "container=1" in style
        x = _num(geom.get("x"))
        y = _num(geom.get("y"))
        w = _num(geom.get("width"))
        h = _num(geom.get("height"))
        if is_container:
            result["containers"].append(cid)
            continue
        boxes.append((cid, x, y, w, h))

    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        result["errors"].append(f"Duplicate mxCell ids: {', '.join(dupes)}")
    for root_id in ("0", "1"):
        if root_id not in ids:
            result["errors"].append(f"Missing base mxCell id={root_id}")

    result["vertices_checked"] = len(boxes)
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if _rect_intersects(a[1:], b[1:]):
                result["overlaps"].append((a[0], b[0]))
    if result["overlaps"]:
        pairs = ", ".join(f"{a}<->{b}" for a, b in result["overlaps"][:12])
        result["errors"].append(f"Bounding-box overlap detected: {pairs}")

    # ---- Collect edge endpoints for connectivity & RO vessel invariants ----
    edge_endpoints: list[tuple[float, float]] = []
    for cell in root_el.iter("mxCell"):
        if cell.get("edge") != "1":
            continue
        geom = cell.find("mxGeometry")
        if geom is None:
            continue
        for pt in geom.findall("mxPoint"):
            px, py = pt.get("x"), pt.get("y")
            if px is not None and py is not None:
                edge_endpoints.append((_num(px), _num(py)))

    def _point_near_box(px: float, py: float, box: tuple[float, float, float, float], tol: float = 2.5) -> bool:
        bx, by, bw, bh = box
        return (bx - tol) <= px <= (bx + bw + tol) and (by - tol) <= py <= (by + bh + tol)

    # Invariant 2: Zero floating instruments / valves
    for cid, bx, by, bw, bh in boxes:
        is_instr = (
            cid in ("pg_high", "cv_valve", "nv_valve", "mv_valve", "fm1_product", "fm2_reject", "bv_cip")
            or cid.endswith(("_pg", "_arv", "_ps", "_bv"))
        )
        if not is_instr:
            continue
        if not any(_point_near_box(px, py, (bx, by, bw, bh), tol=2.5) for px, py in edge_endpoints):
            result["errors"].append(f"Floating instrument/valve with no pipe connection: {cid}")

    # Invariant 6: RO vessels directly connected to internal manifolds on left & right ports
    for cid, bx, by, bw, bh in boxes:
        if not cid.startswith("ro_vessel_"):
            continue
        has_left = any(abs(px - bx) <= 2.5 and abs(py - (by + bh / 2)) <= 12.0 for px, py in edge_endpoints)
        has_right = any(abs(px - (bx + bw)) <= 2.5 and abs(py - (by + bh / 2)) <= 12.0 for px, py in edge_endpoints)
        if not (has_left and has_right):
            result["errors"].append(f"RO vessel {cid} missing direct left/right manifold connection")

    # Invariant 3 & 4: Zero ellipsis truncation and zero hex/px style leaks in visible text
    for cid, val in cell_values.items():
        if not val:
            continue
        if "..." in val or "\u2026" in val:
            result["errors"].append(f"Ellipsis truncation detected in {cid}: {val!r}")
        if re.search(r"#[0-9A-Fa-f]{6}|\b\d+(?:\.\d+)?\s*px\b", val):
            result["errors"].append(f"Style leak (#hex or px) in visible text of {cid}: {val!r}")

    # ---- BoM legend count audit (Invariant 5) ------------------------------
    instr = spec.get("instrumentation") or {}
    ro_mod = spec.get("ro_module") or {}
    cart = spec.get("cartridge_filter") or {}
    chem = spec.get("chemical_dosing") or []
    expected = {
        "PG": int(instr.get("pg_low_qty") or 0) + int(instr.get("pg_high_qty") or 0),
        "FM": int(instr.get("flow_meter_qty") or 0),
        "ARV": int(instr.get("arv_qty") or 0),
        "Cartridge Housing": int(cart.get("qty") or 0),
        "RO Vessel": int(ro_mod.get("vessel_qty") or 0),
        "Chemical Dosing": len(chem),
    }
    legend_text = "\n".join(val for cid, val in cell_values.items() if cid.startswith("legend"))
    for label, exp in expected.items():
        m = re.search(re.escape(label) + r"[^\n\u00d7]*\u00d7\s*(\d+)", legend_text)
        if not m:
            result["errors"].append(f"Legend count missing for '{label}' (expected {exp})")
            continue
        found = int(m.group(1))
        result["legend_counts"][label] = found
        if found != exp:
            result["errors"].append(f"Legend count mismatch for '{label}': legend={found} spec={exp}")

    result["ok"] = not result["errors"]
    return result
