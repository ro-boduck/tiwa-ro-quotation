"""Stage 1 PFD Schema (Pydantic v2) and LLM Extractor for TIWA BWRO/SWRO PFD Renderer.

Implements the strict 2-Stage Pipeline from the Engineering Guide:
- Stage 1: LLM extracts structured ``PFDConfig`` JSON (no coordinates, no XML, no SVG, no legend counts).
- Pydantic v2 validates and normalizes units, deduplicates metadata, and validates injection points.
- Stage 2 (in ``pfd_composer.py``) deterministically computes all coordinates, routing, and legends.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.config import EXPORTS_DIR, load_settings
from app.models import Project

logger = logging.getLogger(__name__)


class ProjectMeta(BaseModel):
    system_title: str = Field(
        ...,
        examples=["BIOWATER™ 7.2 M³/DAY (0.3 M³/H PERMEATE) BWRO — 2,000 PPM"],
    )
    project_name: str = Field(
        ...,
        examples=["Villa Mr. Edi — Areguling, Kuta, Lombok Tengah"],
    )
    client_name: str = Field(
        default="",
        examples=["PT. Aslan Lombok Property / PT. Samudra Banyu Biru Pratama"],
    )
    doc_code: str = Field(default="", examples=["BWRO 106/XI/2026"])
    company_name: str = Field(default="PT. TIRTAMAKMUR WISESA ABADI")
    company_site: str = Field(default="www.tiwa.co.id | TIWA")

    @model_validator(mode="after")
    def deduplicate_subtitle(self) -> "ProjectMeta":
        if self.project_name.strip().lower() == self.client_name.strip().lower():
            self.client_name = ""
        return self


class PumpSpec(BaseModel):
    tag: str
    model: str
    flow_m3h: float = 1.0
    head_m: float = 40.0
    power_kw: float = 0.75
    connection: str = ""


class FilterUnit(BaseModel):
    tag: str
    name: str
    vessel_model: str
    valve_model: str = "Manual / Auto Valve"
    media_desc: str = ""


class DosingUnit(BaseModel):
    tag: str
    chemical_name: str
    purpose: str = ""
    inject_before: Literal["first_filter", "cartridge_filter", "hpp"] = "cartridge_filter"


class CartridgeSpec(BaseModel):
    housing_qty: int = Field(default=1, ge=1)
    size_inch: int = Field(default=20, ge=10)
    brand: str = "Nanotec"


class ROMembraneSpec(BaseModel):
    vessel_qty: int = Field(default=1, ge=1, le=8)
    elements_per_vessel: int = Field(default=1, ge=1, le=6)
    membrane_model: str
    vessel_model: str
    skid_material: str = "Stainless Steel 304"


class TankSpec(BaseModel):
    label: str
    capacity_l: int | None = None
    included: bool = True
    note: str = ""


class ControlPanelSpec(BaseModel):
    title: str = "CONTROL PANEL"
    subtitle: str = "with Controller & VFD"
    features: list[str] = Field(
        default_factory=lambda: [
            "CB + VFD + Relay",
            "Auto Control & Flushing System",
            "PLC + Sensor + Protection",
        ]
    )


class PFDConfig(BaseModel):
    meta: ProjectMeta
    control_panel: ControlPanelSpec = Field(default_factory=ControlPanelSpec)
    raw_tank: TankSpec
    cip_tank: TankSpec | None = None
    product_tank: TankSpec
    feed_pump: PumpSpec
    hpp_pump: PumpSpec
    filters: list[FilterUnit] = Field(default_factory=list, max_length=6)
    dosing_units: list[DosingUnit] = Field(default_factory=list, max_length=5)
    cartridge: CartridgeSpec
    ro_module: ROMembraneSpec
    has_auto_flush_mv: bool = True
    mv_spec: str = 'MV 3/4" SS304'
    has_reject_nv: bool = True
    nv_spec: str = 'NV 1" SS316'
    has_tds_monitor: bool = False
    ball_valve_pvc_qty: int = 10
    ball_valve_ss_qty: int = 4
    arv_qty: int = 3
    flow_meter_model: str = "LZS 40 (1-10 m³/h)"


PFD_EXTRACTOR_SYSTEM_PROMPT = """You are a water treatment engineering data extractor.
Extract the RO system equipment list from the user's proposal or BoQ into valid JSON matching the PFDConfig schema.
Rules:
1. Return ONLY raw JSON. No markdown prose, no comments, no coordinates, no colors, no pixel widths.
2. Never truncate names with "...". Write full component names cleanly.
3. If project_name and client_name are identical, leave client_name as an empty string "".
4. Set inject_before strictly to one of: "first_filter" (oxidants like NaOCl, KMnO4), "cartridge_filter" (SMBS, Antiscalant), or "hpp".
5. Never invent unstated equipment or pump power ratings.
"""

_STAGE1_CACHE: dict[str, PFDConfig] = {}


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
        return pool.submit(asyncio.run, coro).result(timeout=90)


def extract_pfd_config_via_llm(
    project: Project,
    fallback_spec: dict[str, Any],
    *,
    lang: str = "id",
) -> PFDConfig | None:
    """Stage 1: Ask the configured LLM to extract a validated PFDConfig JSON (no coordinates/XML)."""
    if not _has_configured_llm():
        return None
    from app.services.extractor_llm import call_llm_json

    pid = getattr(project, "id", "x")
    bom_payload = [
        {
            "section": str(b.section_type or "RO_MAIN"),
            "category": str(b.category_code or ""),
            "item_name": str(b.item_name or ""),
            "qty": float(b.qty or 0),
            "unit": str(b.unit or ""),
            "power_kw": float(b.power_kw or 0),
            "specs_note": str(b.specs_note or ""),
        }
        for b in (getattr(project, "bom_items", None) or [])
        if getattr(b, "is_active", True) and float(getattr(b, "qty", 0) or 0) > 0
    ]
    context = {
        "proposal_no": getattr(project, "proposal_no", ""),
        "client_name": getattr(project, "client_name", ""),
        "system_type": getattr(project, "system_type", "BWRO"),
        "capacity_m3_day": float(getattr(project, "capacity_m3_day", 0) or 0),
        "raw_tds_ppm": float(getattr(project, "raw_tds_ppm", 0) or 0),
        "field_notes": getattr(project, "field_notes_json", None) or {},
        "projection": getattr(project, "projection_params_json", None) or {},
        "active_modules": getattr(project, "active_modules_json", None) or {},
        "bom_items": bom_payload,
        "lang": lang,
    }
    cache_hash = hashlib.sha256(
        json.dumps(context, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    cache_key = f"{pid}_{lang}_{cache_hash}"
    if cache_key in _STAGE1_CACHE:
        return _STAGE1_CACHE[cache_key]

    cache_file = EXPORTS_DIR / f"pfd_config_stage1_{cache_key}.json"
    if cache_file.exists():
        try:
            cfg = PFDConfig.model_validate_json(cache_file.read_text(encoding="utf-8"))
            _STAGE1_CACHE[cache_key] = cfg
            return cfg
        except Exception:
            pass

    prompt = (
        "Extract the RO water treatment equipment configuration into the PFDConfig JSON schema.\n"
        "Use the structured project BoM & parameters below. Do NOT emit coordinates, colors, or XML.\n\n"
        f"<project_context>\n{json.dumps(context, ensure_ascii=False, indent=2)}\n</project_context>\n\n"
        f"<baseline_spec_hint>\n{json.dumps(fallback_spec, ensure_ascii=False, indent=2)}\n</baseline_spec_hint>"
    )

    try:
        raw = _run_coro_sync(
            call_llm_json(
                prompt,
                reasoning_effort="low",
                system_prompt=PFD_EXTRACTOR_SYSTEM_PROMPT,
            )
        )
        if not isinstance(raw, dict):
            return None
        cfg = PFDConfig.model_validate(raw)
        _STAGE1_CACHE[cache_key] = cfg
        try:
            cache_file.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
        except Exception:
            pass
        return cfg
    except Exception as exc:
        logger.warning("Stage 1 LLM PFDConfig extraction fallback (%s)", exc)
        return None
