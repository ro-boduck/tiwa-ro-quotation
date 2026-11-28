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
]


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
                im.convert("RGB").save(dst, format="PNG")
            imported.append(dst.name)
        elif prefix == "engineering_service_icon" and not dst.exists():
            _render_engineering_fallback(dst)
            imported.append(dst.name)
    return imported


def _pick_image(item: MasterItem) -> str:
    n = (item.standard_name or "").lower()
    cat = item.category_code or ""

    if cat == "15_INSTRUMENT_VALVE":
        if "butterfly" in n or "d371x" in n or "q971f" in n:
            return "/media/butterfly_valve.png"
        if "pneumatic" in n or "pbv" in n or "speed control" in n:
            return "/media/pneumatic_ball_valve.png"
        if "motorized" in n or "q911f" in n or "actuator" in n:
            return "/media/motorized_ball_valve.png"
        return "/media/solenoid_valve.png"

    if cat == "01_SKID":
        if "material kerja" in n:
            return "/media/engineering_service_icon.png"
        return "/media/skid_frame_ss.png"

    if cat == "14_UV_STERILIZER" and ("stabilizer" in n or "avr" in n):
        return "/media/avr_stabilizer.png"

    if cat == "16_CAT_OZONE_LAIN_LABOR":
        if any(k in n for k in ("cat ", "jotamastic", "hardtop", "tinner", "thinner")):
            return "/media/industrial_paint_jotun.png"
        return "/media/engineering_service_icon.png"

    if any(k in n for k in ("air release", "vacuum breaker", "fosetpol")):
        return "/media/air_release_valve.png"
    if any(k in n for k in ("seal tape", "rutape", "onda", "ruglue", "lem")):
        return "/media/pipe_seal_glue.png"
    if any(k in n for k in ("support pipa", "u bolt", "sapot")):
        return "/media/skid_frame_ss.png"
    if any(k in n for k in ("bubut", "grooving", "ongkir", "packing", "pekerjaan", "installasi", "transportasi", "asuransi")):
        return "/media/engineering_service_icon.png"
    if any(k in n for k in ("elbow", "flange", "baut")):
        return "/media/fittings_hardware.png"
    if "material  pipa" in n or "material pipa" in n:
        return "/media/pvc_pipes.png"

    return "/media/engineering_service_icon.png"


def run() -> dict[str, Any]:
    imported = import_generated_images()
    db = SessionLocal()
    fixed_broken = 0
    filled_empty = 0
    still_missing_files = 0
    try:
        items = db.query(MasterItem).all()
        for item in items:
            if item.product_image_path == "/media/pressure_vessel.jpeg":
                item.product_image_path = "/media/pressure_vessel.jpg"
                fixed_broken += 1
            elif item.product_image_path == "/media/product_tank.jpg":
                item.product_image_path = "/media/product_tank.png"
                fixed_broken += 1

            if not item.product_image_path:
                item.product_image_path = _pick_image(item)
                filled_empty += 1
            else:
                fname = item.product_image_path.split("/media/")[-1]
                if not (ASSETS_MEDIA_DIR / fname).exists():
                    item.product_image_path = _pick_image(item)
                    still_missing_files += 1

        db.commit()
        total = len(items)
        empty_after = sum(1 for i in items if not i.product_image_path)
    finally:
        db.close()

    return {
        "imported_pngs": len(imported),
        "fixed_broken": fixed_broken,
        "filled_empty": filled_empty,
        "repaired_missing_files": still_missing_files,
        "total_items": total,
        "empty_after": empty_after,
    }


if __name__ == "__main__":
    print(run())
