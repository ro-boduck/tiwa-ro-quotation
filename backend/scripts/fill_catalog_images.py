"""Fill missing and broken catalog product images in tiwa_ro.db.

Converts Nano Banana generated images from the artifact directory into
backend/assets/media/*.png, repairs broken /media/ extensions, and assigns
appropriate product photos to all MasterItem rows with empty product_image_path.
"""
from __future__ import annotations

import glob
import pathlib
import sys
from typing import Any

from PIL import Image

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import ASSETS_MEDIA_DIR  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import MasterItem  # noqa: E402


BRAIN_ROOT = pathlib.Path(r"C:\Users\Maliqy IT\.gemini\antigravity\brain")

GENERATED_PREFIXES = [
    "solenoid_valve",
    "motorized_ball_valve",
    "pneumatic_ball_valve",
    "butterfly_valve",
    "skid_frame_ss",
    "pipe_seal_glue",
    "fittings_hardware",
    "avr_stabilizer",
    "industrial_paint_jotun",
    "engineering_service_icon",
    "air_release_valve",
    "submersible_borehole_pump",
    "submersible_motor",
    "electric_induction_motor",
    "diesel_fire_pump",
    "inline_booster_pump",
    "vertical_multistage_pump",
    "pvc_elbow_fitting",
    "pvc_transparent_fitting",
    "ppr_fitting_union",
    "stainless_flange_bolts",
    "brass_check_valve",
    "dosing_tank_set",
    "submersible_flat_cable",
]

# Legacy/generic bucket images eligible for re-assignment to finer subtype photos.
GENERIC_BUCKET_IMAGES = {
    "",
    "/media/feed_pump.jpeg",
    "/media/hpp_pump.jpeg",
    "/media/pvc_pipes.png",
    "/media/ppr_pipes.png",
    "/media/panel_box.png",
    "/media/dosing_pump.png",
    "/media/pressure_tank.jpeg",
    "/media/ss316_pipes.jpeg",
    "/media/product_tank.png",
    "/media/pressure_vessel.jpeg",
    "/media/pressure_vessel.jpg",
    "/media/fittings_hardware.png",
    "/media/engineering_service_icon.png",
    "/media/tds_monitor.png",
    "/media/panel_interior.jpeg",
    "/media/pressure_switch.jpeg",
}


def _render_engineering_fallback(dst: pathlib.Path) -> None:
    from PIL import ImageDraw

    im = Image.new("RGB", (512, 512), "#ffffff")
    d = ImageDraw.Draw(im)
    # Technical blueprint sheet + TiWA Cobalt header bar + crisp gear/wrench lines
    d.rounded_rectangle([88, 96, 424, 416], radius=24, fill="#ededfc", outline="#393691", width=10)
    d.rectangle([120, 140, 392, 168], fill="#393691")
    for y in (206, 246, 286):
        d.line([(128, y), (312, y)], fill="#151438", width=10)
    d.ellipse([284, 256, 396, 368], fill="#ffffff", outline="#393691", width=12)
    d.ellipse([320, 292, 360, 332], fill="#393691")
    im.save(dst, format="PNG")


def import_generated_images() -> list[str]:
    ASSETS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    imported: list[str] = []
    for prefix in GENERATED_PREFIXES:
        matches = sorted(BRAIN_ROOT.glob(f"*/{prefix}_*.jpg"))
        if not matches:
            matches = sorted(BRAIN_ROOT.glob(f"*/{prefix}_*.png"))
        dst = ASSETS_MEDIA_DIR / f"{prefix}.png"
        if matches:
            src = max(matches, key=lambda p: p.stat().st_mtime)
            with Image.open(src) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((640, 640), Image.Resampling.LANCZOS)
                rgb.save(dst, format="PNG", optimize=True)
            imported.append(dst.name)
        elif prefix == "engineering_service_icon" and not dst.exists():
            _render_engineering_fallback(dst)
            imported.append(dst.name)
    return imported


def _pick_image(item: MasterItem) -> str:
    n = (item.standard_name or "").lower()
    cat = item.category_code or ""

    if cat == "10_POMPA_MOTOR":
        if any(k in n for k in ("fire pump", "4jb1", "diesel")):
            return "/media/diesel_fire_pump.png"
        if any(k in n for k in ("motor pompa niso", "induction", "[motor only]")):
            return "/media/electric_induction_motor.png" if "niso" in n else "/media/submersible_motor.png"
        if any(k in n for k in ("nut + washer", "resin + tabung")):
            return "/media/fittings_hardware.png"
        if any(k in n for k in ("booster", "sdil", "sd 1100", "pi-chlf")):
            return "/media/inline_booster_pump.png"
        if "franklin" in n and not any(k in n for k in ("sdsp", "pump", "booster")):
            return "/media/submersible_motor.png"
        if any(k in n for k in ("sp-3", "sp-4", "sp-6", "sp-", "sj", "sdsp", "submersible", "deep well")):
            return "/media/submersible_borehole_pump.png"
        if any(k in n for k in ("cdmf", "cdm", "vertical")) and "cdlf" not in n:
            return "/media/vertical_multistage_pump.png"
        if any(k in n for k in ("cdlf", "hpp", "high pressure")):
            return "/media/hpp_pump.jpeg"
        return "/media/feed_pump.jpeg"

    if cat == "02_PIPA_PVC":
        if "transparent" in n or "transparan" in n:
            return "/media/pvc_transparent_fitting.png"
        if any(k in n for k in ("seal tape", "rutape", "ruglue", "lem", "glue")):
            return "/media/pipe_seal_glue.png"
        if any(k in n for k in ("air release", "vacuum breaker")):
            return "/media/air_release_valve.png"
        if any(k in n for k in ("fitting", "elbow", "tee", "reducer", "increaser", "socket", "sdl", "sdd", "watermur", "union", "cap", "dop", "flange")):
            return "/media/pvc_elbow_fitting.png"
        return "/media/pvc_pipes.png"

    if cat == "05_MATERIAL_PPR_HPP":
        if "grooving" in n or "bubut" in n:
            return "/media/machining_lathe_service.png"
        if any(k in n for k in ("flange", "bolt", "nut", "gasket")):
            return "/media/stainless_flange_bolts.png"
        if any(k in n for k in ("fitting", "kelox protec", "elbow", "tee", "reducer", "socket", "sdl", "sdd", "watermur", "union")):
            return "/media/ppr_fitting_union.png"
        return "/media/ppr_pipes.png"

    if cat == "07_KABEL_PANEL":
        if any(k in n for k in ("awg ", "kabel", "cable", "nyy", "nyaf")):
            return "/media/submersible_flat_cable.png"
        if any(k in n for k in ("vfd", "inverter", "b801-", "a2-", "a6-", "a8-", "[type baru]", "submonitor", "schneider")):
            return "/media/vfd_schneider.png"
        if any(k in n for k in ("relay", "capacitor", "overload", "kontaktor", "contactor", "mcb", "2803", "2823", "350", "400")):
            return "/media/relay_capacitor_box.png"
        return "/media/panel_box.png"

    if cat == "12_CHEMICAL_DOSING":
        if "tangki" in n or "1 set dosing" in n or "tank" in n:
            return "/media/dosing_tank_set.png"
        return "/media/dosing_pump.png"

    if cat == "04_INSTALASI_DISTRIBUSI":
        if any(k in n for k in ("brass", "check valve", "foot valve", "tusen klep")):
            return "/media/brass_check_valve.png"
        if any(k in n for k in ("pi-chlf", "nozzle jet", "ejector", "booster")):
            return "/media/inline_booster_pump.png"
        if "gauge" in n:
            return "/media/pressure_gauge.jpg"
        if any(k in n for k in ("membrane butyl", "rubber/", "bladder")):
            return "/media/rubber_tank_bladder.png"
        if any(k in n for k in ("pressure tank", "tangki")):
            return "/media/pressure_tank.jpeg"
        if any(k in n for k in ("ongkir", "transport", "packing")):
            return "/media/transport_delivery.png"
        if any(k in n for k in ("bubut", "grooving", "drat pipa")):
            return "/media/machining_lathe_service.png"
        if any(k in n for k in ("installasi", "instalasi")):
            return "/media/labor_field_install.png"
        if "biaya" in n:
            return "/media/workshop_consumables.png"
        if any(k in n for k in ("elbow", "tee", "nipple", "watermur", "reducer", "dop", "cap", "ball valve", "flange")):
            return "/media/fittings_hardware.png"
        return "/media/ss316_pipes.jpeg"

    if cat == "03_PERMEATE_SS316":
        if "bubut" in n or "grooving" in n:
            return "/media/machining_lathe_service.png"
        if "pvc" in n or "drain" in n:
            return "/media/pvc_elbow_fitting.png"
        if n.startswith("pipa ss"):
            return "/media/ss316_pipes.jpeg"
        return "/media/fittings_hardware.png"

    if cat == "06_PRODUCT_TANK":
        specs = str(item.specs_json or "").lower()
        if "cable connector" in specs or "phase" in n or n.startswith("070-34"):
            return "/media/submersible_flat_cable.png"
        if "float" in n or "float" in specs:
            return "/media/pressure_switch.jpeg"
        return "/media/product_tank.png"

    if cat == "11_FRP_MEDIA":
        if "brine tank" in n or "tangki" in n:
            return "/media/product_tank.png"
        if "sand" in n or "silika" in n:
            return "/media/frp_sand_filter.png"
        return "/media/frp_carbon_filter.png"

    if cat == "13_CIP_SYSTEM":
        if "pompa" in n or "chlf" in n:
            return "/media/feed_pump.jpeg"
        if "tank" in n or "tangki" in n:
            return "/media/product_tank.png"
        if "pvc" in n:
            return "/media/pvc_elbow_fitting.png"
        return "/media/fittings_hardware.png"

    if cat == "09_MEMBRANE_HOUSING":
        if any(k in n for k in ("packing", "ongkir", "peti")):
            return "/media/transport_delivery.png"
        if any(k in n for k in ("dupont", "filmtec", "membrane lg", "silvertec", "ro membrane")):
            return "/media/ro_membrane.jpeg"
        if "spare part" in n or "end cap" in n:
            return "/media/membrane_vessel_endcap.png"
        return "/media/pressure_vessel.jpg"

    if cat == "15_INSTRUMENT_VALVE":
        if any(k in n for k in ("orp", "ph ", "analyzer", "sensor")):
            return "/media/orp_analyzer_sensor.png"
        if "tds" in n:
            return "/media/tds_monitor.png"
        if any(k in n for k in ("flow meter", "rotameter")):
            return "/media/flow_meter.png"
        if "pressure gauge" in n:
            return "/media/pressure_gauge.jpg"
        if "pressure control" in n:
            return "/media/industrial_pressure_control.png"
        if "pressure switch" in n:
            return "/media/pressure_switch.jpeg"
        if "butterfly" in n or "d371x" in n or "q971f" in n:
            return "/media/butterfly_valve.png"
        if "pneumatic" in n or "pbv" in n or "speed control" in n:
            return "/media/pneumatic_ball_valve.png"
        if "motorized" in n or "q911f" in n or "actuator" in n:
            return "/media/motorized_ball_valve.png"
        return "/media/solenoid_valve.png"

    if cat == "01_SKID":
        if "material kerja" in n:
            return "/media/workshop_consumables.png"
        return "/media/skid_frame_ss.png"

    if cat == "14_UV_STERILIZER" and ("stabilizer" in n or "avr" in n):
        return "/media/avr_stabilizer.png"

    if cat == "16_CAT_OZONE_LAIN_LABOR":
        if "ozone" in n:
            return "/media/ozone_generator.jpeg"
        if "venturi" in n:
            return "/media/fittings_hardware.png"
        if any(k in n for k in ("cat ", "jotamastic", "hardtop", "tinner", "thinner")):
            return "/media/industrial_paint_jotun.png"
        if any(k in n for k in ("workshop", "fabrikasi")):
            return "/media/labor_workshop.png"
        if any(k in n for k in ("lapangan", "instalasi", "installasi", "commissioning")):
            return "/media/labor_field_install.png"
        if any(k in n for k in ("transport", "ongkir", "asuransi", "pengiriman", "packing")):
            return "/media/transport_delivery.png"
        return "/media/workshop_consumables.png"

    if any(k in n for k in ("air release", "vacuum breaker", "fosetpol")):
        return "/media/air_release_valve.png"
    if any(k in n for k in ("seal tape", "rutape", "onda", "ruglue", "lem")):
        return "/media/pipe_seal_glue.png"
    if any(k in n for k in ("support pipa", "u bolt", "sapot")):
        return "/media/skid_frame_ss.png"
    if any(k in n for k in ("bubut", "grooving")):
        return "/media/machining_lathe_service.png"
    if any(k in n for k in ("ongkir", "packing", "transportasi", "asuransi")):
        return "/media/transport_delivery.png"
    if any(k in n for k in ("pekerjaan di workshop", "fabrikasi")):
        return "/media/labor_workshop.png"
    if any(k in n for k in ("instalasi", "installasi", "lapangan")):
        return "/media/labor_field_install.png"
    if any(k in n for k in ("elbow", "flange", "baut")):
        return "/media/fittings_hardware.png"
    if "material  pipa" in n or "material pipa" in n:
        return "/media/pvc_pipes.png"

    return "/media/workshop_consumables.png"


def run(upgrade_existing: bool = True) -> dict[str, Any]:
    imported = import_generated_images()
    db = SessionLocal()
    fixed_broken = 0
    filled_empty = 0
    upgraded_existing = 0
    still_missing_files = 0
    try:
        items = db.query(MasterItem).all()
        for item in items:
            cur = item.product_image_path or ""
            if cur == "/media/pressure_vessel.jpeg":
                item.product_image_path = "/media/pressure_vessel.jpg"
                cur = item.product_image_path
                fixed_broken += 1
            elif cur == "/media/product_tank.jpg":
                item.product_image_path = "/media/product_tank.png"
                cur = item.product_image_path
                fixed_broken += 1

            if not cur:
                item.product_image_path = _pick_image(item)
                filled_empty += 1
            else:
                fname = cur.split("/media/")[-1]
                if not (ASSETS_MEDIA_DIR / fname).exists():
                    item.product_image_path = _pick_image(item)
                    still_missing_files += 1
                elif upgrade_existing and (cur in GENERIC_BUCKET_IMAGES or item.category_code == "07_KABEL_PANEL"):
                    nxt = _pick_image(item)
                    if nxt != cur and (ASSETS_MEDIA_DIR / nxt.split("/media/")[-1]).exists():
                        item.product_image_path = nxt
                        upgraded_existing += 1

        db.commit()
        total = len(items)
        empty_after = sum(1 for i in items if not i.product_image_path)
        unique_images = len({i.product_image_path for i in items if i.product_image_path})
    finally:
        db.close()

    return {
        "imported_pngs": len(imported),
        "fixed_broken": fixed_broken,
        "filled_empty": filled_empty,
        "upgraded_existing": upgraded_existing,
        "repaired_missing_files": still_missing_files,
        "total_items": total,
        "empty_after": empty_after,
        "unique_images": unique_images,
    }


if __name__ == "__main__":
    print(run())
