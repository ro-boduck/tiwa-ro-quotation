"""Idempotent 2026 Master Pricelist updater for TiWA RO Automation (tiwa_ro.db).

Upserts SUPPLIER_PRICELIST SKUs across Valves/Actuators, Pureline Housings,
Membrane RO (Juli 2026), FRP/FRP SS Vessels, and Rucika Pipes & Fittings
(Efektif 26 Maret 2026) without altering HISTORICAL_HPP rows or existing projects.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func  # noqa: E402
from app.constants import CATEGORY_NAME_MAP  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import MasterItem, utcnow  # noqa: E402


def _slug(text: str, max_len: int = 80) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")[:max_len]


def upsert_item(
    db: Any,
    seen_skus: set[str],
    counters: dict[str, int],
    *,
    sku_code: str,
    category_code: str,
    standard_name: str,
    unit_cost: float,
    unit: str = "pcs",
    aliases: list[str] | None = None,
    specs: dict[str, Any] | None = None,
    image: str | None = None,
    symbol: str | None = None,
) -> MasterItem:
    assert sku_code not in seen_skus, f"Duplicate generated sku_code: {sku_code}"
    assert len(sku_code) <= 120, f"sku_code too long ({len(sku_code)}): {sku_code}"
    seen_skus.add(sku_code)

    aliases_clean = [a for a in (aliases or []) if a]
    specs_clean = dict(specs or {})

    existing = db.query(MasterItem).filter(MasterItem.sku_code == sku_code).first()
    if not existing:
        existing = (
            db.query(MasterItem)
            .filter(
                MasterItem.price_source == "SUPPLIER_PRICELIST",
                func.lower(MasterItem.standard_name) == standard_name.lower(),
            )
            .first()
        )

    if existing:
        existing.standard_name = standard_name
        existing.category_code = category_code
        existing.category_name = CATEGORY_NAME_MAP[category_code]
        existing.unit_cost = float(unit_cost)
        existing.unit = unit
        existing.aliases_json = aliases_clean
        existing.specs_json = specs_clean
        existing.price_source = "SUPPLIER_PRICELIST"
        existing.price_updated_at = utcnow()
        if image:
            existing.product_image_path = image
        if symbol:
            existing.diagram_symbol_id = symbol
        counters["updated"] += 1
        return existing

    item = MasterItem(
        sku_code=sku_code,
        category_code=category_code,
        category_name=CATEGORY_NAME_MAP[category_code],
        section_type="RO_MAIN",
        standard_name=standard_name,
        aliases_json=aliases_clean,
        unit=unit,
        specs_json=specs_clean,
        unit_cost=float(unit_cost),
        price_source="SUPPLIER_PRICELIST",
        price_updated_at=utcnow(),
        product_image_path=image,
        diagram_symbol_id=symbol,
    )
    db.add(item)
    counters["inserted"] += 1
    return item


def _seed_valves_and_actuators(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    cat = "15_INSTRUMENT_VALVE"
    # Existing Solenoid SS304 SKUs from initial seeder + new Kuningan variants
    solenoid_rows = [
        ('1/2"', 230000, 275000, "VLV-SOL-005-SS304_1_2"),
        ('3/4"', 235000, 290000, "VLV-SOL-006-SS304_3_4"),
        ('1"', 310000, 395000, "VLV-SOL-007-SS304_1"),
        ('1 1/2"', 660000, 780000, "VLV-SOL-008-SS304_11_2"),
        ('2"', 825000, 935000, "VLV-SOL-009-SS304_2"),
    ]
    for size, p_brass, p_ss304, sku_304 in solenoid_rows:
        upsert_item(
            db, seen, cnt,
            sku_code=f"VLV-SOL-BRASS-{_slug(size, 20)}",
            category_code=cat,
            standard_name=f"Solenoid Valve Normally Closed Kuningan {size}",
            unit_cost=p_brass,
            aliases=[f"Solenoid Kuningan {size}", f"Solenoid NC Brass {size}"],
            specs={"type": "Solenoid Valve", "mode": "Normally Closed", "material": "Kuningan", "size_inch": size},
        )
        upsert_item(
            db, seen, cnt,
            sku_code=sku_304,
            category_code=cat,
            standard_name=f"Solenoid Valve Normally Closed SS304 {size}",
            unit_cost=p_ss304,
            aliases=[f"Solenoid {size}", f"Solenoid SS304 {size}"],
            specs={"type": "Solenoid Valve", "mode": "Normally Closed", "material": "SS304", "size_inch": size},
        )

    # Motorized Ball Valve Q911F-16P AC 220V (preserves existing VLV-MOT304/316 SKUs)
    mot_bv_rows = [
        (14, "Q911F-16P G1/2", 'DN15 (1/2")', "Thread", 810000, 870000, "G1_2_THREAD"),
        (15, "Q911F-16P G3/4", 'DN20 (3/4")', "Thread", 850000, 900000, "G3_4_THREAD"),
        (16, "Q911F-16P G1", 'DN25 (1")', "Thread", 1120000, 1200000, "G1_THREAD"),
        (17, "Q911F-16P G1-1/4", 'DN32 (1 1/4")', "Thread", 1250000, 1375000, "G1_1_4_THREAD"),
        (18, "Q911F-16P G1-1/2", 'DN40 (1 1/2")', "Thread", 1775000, 1950000, "G1_1_2_THREAD"),
        (19, "Q911F-16P G2", 'DN50 (2")', "Thread", 1950000, 2150000, "G2_THREAD"),
        (20, "Q911F-16P G2-1/2", 'DN65 (2 1/2")', "Thread", 2625000, 2950000, "G2_1_2_THREAD"),
        (21, "Q911F-16P G3", 'DN80 (3")', "Thread", 3825000, 4325000, "G3_THREAD"),
        (22, "Q911F-16P G4", 'DN100 (4")', "Thread", 5400000, 6150000, "G4_THREAD"),
        (23, "Q911F-16P G2-1/2", 'DN65 (2 1/2")', "Flange (JIS)", 3575000, 4350000, "G2_1_2_FLANGE_JIS"),
        (24, "Q911F-16P G3", 'DN80 (3")', "Flange (JIS)", 4950000, 6000000, "G3_FLANGE_JIS"),
        (25, "Q911F-16P G4", 'DN100 (4")', "Flange (JIS)", 6100000, 7500000, "G4_FLANGE_JIS"),
    ]
    for row_idx, prod, size, conn, p304, p316, tail in mot_bv_rows:
        for mat, price, pfx in [("SS304", p304, "VLV-MOT304"), ("SS316", p316, "VLV-MOT316")]:
            upsert_item(
                db, seen, cnt,
                sku_code=f"{pfx}-{row_idx:03d}-Q911F_16P_{tail}",
                category_code=cat,
                standard_name=f"Motorized Ball Valve {mat} {prod} ({size}, {conn}, AC 220V)",
                unit_cost=price,
                aliases=[f"Motorize ball valve {mat.lower()} {prod}", f"Motorized Ball Valve {mat} {size}"],
                specs={"type": "Motorized Ball Valve", "model": prod, "voltage": "AC 220V", "size": size, "connection": conn, "material": mat},
            )

    # Motor Actuator AC 220V
    for size, price in [
        ("DN15 - DN25", 1175000),
        ("DN32 - DN40", 1660000),
        ("DN50", 1750000),
        ("DN65", 2375000),
        ("DN80", 2475000),
        ("DN100", 2650000),
    ]:
        upsert_item(
            db, seen, cnt,
            sku_code=f"ACT-MOT-{_slug(size, 25)}",
            category_code=cat,
            standard_name=f"Motor Actuator Motorized Valve {size} AC 220V",
            unit_cost=price,
            aliases=[f"Motor Valve {size}", f"Actuator {size}"],
            specs={"type": "Motor Actuator", "size_range": size, "voltage": "AC 220V"},
        )

    # Pneumatic Ball Valve + accessories
    pbv_rows = [
        ("PBV - G1/2", 'DN15 (1/2")', "Thread", 470000, 520000),
        ("PBV - G3/4", 'DN20 (3/4")', "Thread", 490000, 560000),
        ("PBV - G1", 'DN25 (1")', "Thread", 565000, 650000),
        ("PBV - G1-1/4", 'DN32 (1 1/4")', "Thread", 800000, 940000),
        ("PBV - G1-1/2", 'DN40 (1 1/2")', "Thread", 975000, 1130000),
        ("PBV - G2", 'DN50 (2")', "Thread", 1210000, 1450000),
        ("PBV - G2-1/2", 'DN65 (2 1/2")', "Flange (JIS)", 3520000, 3750000),
        ("PBV - G3", 'DN80 (3")', "Flange (JIS)", 3750000, 4825000),
        ("PBV - G4", 'DN100 (4")', "Flange (JIS)", 5100000, 6500000),
    ]
    for prod, size, conn, p304, p316 in pbv_rows:
        for mat, price in [("SS304", p304), ("SS316", p316)]:
            upsert_item(
                db, seen, cnt,
                sku_code=f"VLV-PBV-{mat}-{_slug(prod + '_' + conn, 40)}",
                category_code=cat,
                standard_name=f"Pneumatic Ball Valve {mat} {prod} ({size}, {conn})",
                unit_cost=price,
                aliases=[f"Pneumatic Ball Valve {mat} {size}", prod],
                specs={"type": "Pneumatic Ball Valve", "model": prod, "size": size, "connection": conn, "material": mat},
            )

    upsert_item(
        db, seen, cnt,
        sku_code="VLV-PILOT-4V220_08_G1_4",
        category_code=cat,
        standard_name="Pilot Solenoid Valve 4V220-08 G1/4",
        unit_cost=125000,
        aliases=["Pilot Solenoid 4V220-08"],
        specs={"type": "Pilot Solenoid Valve", "model": "4V220-08", "port": "G1/4"},
    )
    upsert_item(
        db, seen, cnt,
        sku_code="VLV-SPD-SL8_02_BPST1_4",
        category_code=cat,
        standard_name="Pneumatic Speed Control SL8-02 BPST1/4",
        unit_cost=60000,
        aliases=["Speed Control SL8-02"],
        specs={"type": "Speed Control", "model": "SL8-02 BPST1/4"},
    )

    # Motorized Butterfly Valve Q971F-16Q AC 220V
    mbfv_rows = [
        ("DN40", None, None, 1200000, ""),
        ("DN50", 1800000, 2150000, 1250000, "EPDM"),
        ("DN65", 1900000, 2250000, 1100000, "EPDM"),
        ("DN80", 2000000, 2350000, 1150000, "EPDM"),
        ("DN100", 2850000, 3500000, 1650000, "EPDM"),
        ("DN125", 3100000, 3700000, 1825000, "EPDM"),
        ("DN150", 3400000, 4050000, 2000000, "EPDM"),
        ("DN200", 5400000, 6500000, None, "EPDM"),
        ("DN250", 6100000, 7300000, None, "EPDM"),
        ("DN300", 9300000, 11000000, None, "EPDM"),
    ]
    for size, p304, p316, ppvc, seal in mbfv_rows:
        for mat, price in [("SS304", p304), ("SS316", p316), ("PVC", ppvc)]:
            if price is None:
                continue
            seal_txt = f" Seal {seal}" if seal else ""
            upsert_item(
                db, seen, cnt,
                sku_code=f"VLV-MBFV-{mat}-{size}",
                category_code=cat,
                standard_name=f"Motorized Butterfly Valve {mat} Q971F-16Q {size} AC 220V{seal_txt}",
                unit_cost=price,
                aliases=[f"Motorized Butterfly Valve {mat} {size}", f"Q971F-16Q {mat} {size}"],
                specs={"type": "Motorized Butterfly Valve", "model": "Q971F-16Q", "seal": seal or None, "size": size, "voltage": "AC 220V", "material": mat},
            )

    # Pneumatic Butterfly Valve PVC AC 220V
    for size, price in [
        ("DN50", 425000), ("DN65", 450000), ("DN80", 625000),
        ("DN100", 800000), ("DN125", 1100000), ("DN150", 1600000),
    ]:
        upsert_item(
            db, seen, cnt,
            sku_code=f"VLV-PBFV-PVC-{size}",
            category_code=cat,
            standard_name=f"Pneumatic Butterfly Valve PVC {size} AC 220V",
            unit_cost=price,
            aliases=[f"Pneumatic Butterfly Valve {size}"],
            specs={"type": "Pneumatic Butterfly Valve", "material": "PVC", "size": size, "voltage": "AC 220V"},
        )

    # Manual Butterfly Valve D371X-10Q EPDM
    bfv_rows = [
        ("DN50", '2"', 260000, 510000, 200000),
        ("DN65", '2 1/2"', 280000, 525000, 220000),
        ("DN80", '3"', 340000, 610000, 280000),
        ("DN100", '4"', 450000, 740000, 350000),
        ("DN125", '5"', 600000, 940000, 525000),
        ("DN150", '6"', 730000, 1150000, 650000),
        ("DN200", '7"', 1300000, 1900000, None),
        ("DN250", '8"', 2225000, 2750000, None),
    ]
    for dn, inch, p304, p316, ppvc in bfv_rows:
        for mat, price in [("SS304", p304), ("SS316", p316), ("PVC", ppvc)]:
            if price is None:
                continue
            upsert_item(
                db, seen, cnt,
                sku_code=f"VLV-BFV-{mat}-{dn}",
                category_code=cat,
                standard_name=f"Butterfly Valve Manual {mat} D371X-10Q EPDM {dn} ({inch})",
                unit_cost=price,
                aliases=[f"Butterfly Valve {mat} {dn}", f"Butterfly Valve {mat} {inch}", f"D371X-10Q {mat} {dn}"],
                specs={"type": "Butterfly Valve", "model": "D371X-10Q", "seal": "EPDM", "dn": dn, "size_inch": inch, "material": mat},
            )


def _seed_pureline_housings(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    cat = "09_MEMBRANE_HOUSING"
    img = "/media/pressure_vessel.jpg"
    sym = "pressure_vessel"

    # 802 (300 Psi)
    rows_802 = [
        (5, "802-1", 1, 3100000, 3400000, 3475000),
        (6, "802-2", 2, 3900000, 4200000, 4275000),
        (7, "802-3", 3, 4800000, 5100000, 5175000),
        (8, "802-4", 4, 5700000, 6000000, 6075000),
        (9, "802-5", 5, 6700000, 7000000, 7075000),
        (10, "802-6", 6, 7500000, 7800000, 7875000),
        (11, "802-7", 7, 8700000, 9000000, 9075000),
    ]
    for r, model, el, p_only, p_vic, p_con in rows_802:
        base_specs = {"brand": "Pureline", "model": model, "elements_count": el, "pressure_psi": 300, "port_count": 2, "port_size": '1,5"', "size_inch": 8, "material": "FRP"}
        # Primary Hous+Vic keeps legacy SKU
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-{r:03d}-{_slug(model, 20)}",
            category_code=cat,
            standard_name=f"Housing Membrane 8 inch {el} Element : {model} Pureline 300 Psi",
            unit_cost=p_vic,
            unit="unit",
            aliases=[f"Pureline {model}", f"Pressure Vessel 8 inch {el} Element", f"{model} Hous+Vic"],
            specs={**base_specs, "package": "Hous+Vic"},
            image=img, symbol=sym,
        )
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-ONLY-{_slug(model, 20)}",
            category_code=cat,
            standard_name=f"Housing Membrane 8 inch {el} Element : {model} Pureline 300 Psi (Housing Only)",
            unit_cost=p_only,
            unit="unit",
            aliases=[f"Pureline {model} Housing Only"],
            specs={**base_specs, "package": "Housing only"},
            image=img, symbol=sym,
        )
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-CON-{_slug(model, 20)}",
            category_code=cat,
            standard_name=f"Housing Membrane 8 inch {el} Element : {model} Pureline 300 Psi (Hous+Vic+Con)",
            unit_cost=p_con,
            unit="unit",
            aliases=[f"Pureline {model} Hous+Vic+Con"],
            specs={**base_specs, "package": "Hous+Vic+Con"},
            image=img, symbol=sym,
        )

    # Spare Part 802 (legacy SKUs)
    for r, part, price in [
        (15, "End Cap", 1100000),
        (16, "O-Ring Seal", 75000),
        (17, "Strap", 125000),
        (18, "saddle", 100000),
        (19, "Connector", 80000),
    ]:
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-SP-{r:03d}-{_slug(part, 20)}",
            category_code=cat,
            standard_name=f"Spare Part Housing Pureline 802 - {part.title()}",
            unit_cost=price,
            aliases=[part, f"Spare Part Pureline 802 {part}"],
            specs={"brand": "Pureline", "for_model": "802", "material": "FRP/EPDM"},
            image=img,
        )

    # 807 (1000 Psi)
    rows_807 = [
        (22, "807-1", 1, 10000000, 10900000),
        (23, "807-2", 2, 11000000, 11900000),
        (24, "807-3", 3, 13000000, 13900000),
        (25, "807-4", 4, 14500000, 15400000),
        (26, "807-5", 5, 15800000, 16700000),
        (27, "807-6", 6, 16700000, 17600000),
        (28, "807-7", 7, 18750000, 19650000),
    ]
    for r, model, el, p_only, p_vic in rows_807:
        base_specs = {"brand": "Pureline", "model": model, "elements_count": el, "pressure_psi": 1000, "port_count": 2, "port_size": '1,5"', "size_inch": 8, "material": "FRP"}
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-{r:03d}-{_slug(model, 20)}",
            category_code=cat,
            standard_name=f"Housing Membrane 8 inch {el} Element : {model} Pureline 1000 Psi",
            unit_cost=p_vic,
            unit="unit",
            aliases=[f"Pureline {model}", f"SWRO Vessel 8 inch {el} Element"],
            specs={**base_specs, "package": "Hous+Vic"},
            image=img, symbol=sym,
        )
        upsert_item(
            db, seen, cnt,
            sku_code=f"HSG-ONLY-{_slug(model, 20)}",
            category_code=cat,
            standard_name=f"Housing Membrane 8 inch {el} Element : {model} Pureline 1000 Psi (Housing Only)",
            unit_cost=p_only,
            unit="unit",
            aliases=[f"Pureline {model} Housing Only"],
            specs={**base_specs, "package": "Housing only"},
            image=img, symbol=sym,
        )

    # 4040 & 2521 housings (legacy SKUs fixed + additional pressure tiers)
    small_housings = [
        ("HSG-031-4040_1", 'Housing Membrane 4 inch 1 Element : 4040-1 Pureline 300 Psi (End port)', 775000, {"model": "4040-1", "size_inch": 4, "elements_count": 1, "pressure_psi": 300, "port": "End port"}),
        ("HSG-032-4040_2", 'Housing Membrane 4 inch 2 Element : 4040-2 Pureline 300 Psi (End port)', 1200000, {"model": "4040-2", "size_inch": 4, "elements_count": 2, "pressure_psi": 300, "port": "End port"}),
        ("HSG-033-4040_3", 'Housing Membrane 4 inch 3 Element : 4040-3 Pureline 300 Psi (End port)', 1500000, {"model": "4040-3", "size_inch": 4, "elements_count": 3, "pressure_psi": 300, "port": "End port"}),
        ("HSG-4040_1-450", 'Housing Membrane 4 inch 1 Element : 4040-1 Pureline 450 Psi (End port)', 1300000, {"model": "4040-1", "size_inch": 4, "elements_count": 1, "pressure_psi": 450, "port": "End port"}),
        ("HSG-4040_2-450", 'Housing Membrane 4 inch 2 Element : 4040-2 Pureline 450 Psi (End port)', 1700000, {"model": "4040-2", "size_inch": 4, "elements_count": 2, "pressure_psi": 450, "port": "End port"}),
        ("HSG-038-2521", 'Housing Membrane 2.5 inch 1 Element : 2521 Pureline 1000 Psi (End port)', 3300000, {"model": "2521", "size_inch": 2.5, "elements_count": 1, "pressure_psi": 1000, "port": "End port"}),
        ("HSG-4040_1-1000", 'Housing Membrane 4 inch 1 Element : 4040-1 Pureline 1000 Psi (End port)', 4550000, {"model": "4040-1", "size_inch": 4, "elements_count": 1, "pressure_psi": 1000, "port": "End port"}),
        ("HSG-4040_2-1000", 'Housing Membrane 4 inch 2 Element : 4040-2 Pureline 1000 Psi (Side port)', 7500000, {"model": "4040-2", "size_inch": 4, "elements_count": 2, "pressure_psi": 1000, "port": "Side port"}),
    ]
    for sku, name, price, sp in small_housings:
        upsert_item(
            db, seen, cnt,
            sku_code=sku,
            category_code=cat,
            standard_name=name,
            unit_cost=price,
            unit="unit",
            aliases=[f"Pureline {sp['model']} {sp['pressure_psi']} Psi", f"Housing {sp['model']}"],
            specs={"brand": "Pureline", "material": "FRP", **sp},
            image=img, symbol=sym,
        )


def _seed_membranes(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    cat = "09_MEMBRANE_HOUSING"
    img = "/media/ro_membrane.jpeg"
    sym = "ro_membrane"

    # Legacy SKUs preserved & accurate prices applied
    membranes = [
        ("MEM-005-SILVERTEC_75_GPD", 'Membrane Silvertec 2" 75 GPD', 75000, "Silvertec", "75 GPD", 2, "BWRO", {"price_dus": 90000}),
        ("MEM-006-SILVERTEC_100_GPD", 'Membrane Silvertec 2" 100 GPD', 107500, "Silvertec", "100 GPD", 2, "BWRO", {"price_dus": 87500}),
        ("MEM-007-SILVERTEC_400_GPD", 'Membrane Silvertec 400 GPD', 300000, "Silvertec", "400 GPD", 3, "BWRO", {"price_dus": 280000}),
        ("MEM-008-SILVERTEC_500_GPD", 'Membrane Silvertec 500 GPD', 320000, "Silvertec", "500 GPD", 3, "BWRO", {"price_dus": 305000}),
        ("MEM-009-SILVERTEC_4021", 'Membrane Silvertec 4" 4021', 850000, "Silvertec", "4021", 4, "BWRO", {"price_5_btg": 775000}),
        ("MEM-010-SILVERTEC_4040", 'Membrane Silvertec 4" 4040', 775000, "Silvertec", "4040", 4, "BWRO", {"price_5_btg": 755000}),
        ("MEM-011-SILVERTEC_8040", 'Membrane Silvertec 8" 8040', 5000000, "Silvertec", "8040", 8, "BWRO", {"price_5_btg": 4900000}),
        ("MEM-012-SILVERTEC_SW2521", 'Membrane Silvertec 2.5" SW2521', 2500000, "Silvertec", "SW2521", 2.5, "SWRO", {}),
        ("MEM-015-LG_BW4040R", 'Membrane LG 4" BW4040R', 1900000, "LG", "BW4040R", 4, "BWRO", {"price_5_btg": 1875000}),
        ("MEM-016-LG_BW4040UES", 'Membrane LG 4" BW4040UES', 1900000, "LG", "BW4040UES", 4, "BWRO", {"price_5_btg": 1875000}),
        ("MEM-017-LG_BW4040SF", 'Membrane LG 4" BW4040SF', 1900000, "LG", "BW4040SF", 4, "BWRO", {"price_5_btg": 1875000}),
        ("MEM-018-LG_SW4040R", 'Membrane LG 4" SW4040R', 4000000, "LG", "SW4040R", 4, "SWRO", {}),
        ("MEM-019-LG_BW400R", 'Membrane LG 8" BW400R', 7700000, "LG", "BW400R", 8, "BWRO", {"price_5_btg": 7600000}),
        ("MEM-020-LG_BW400ES", 'Membrane LG 8" BW400ES', 7700000, "LG", "BW400ES", 8, "BWRO", {"price_5_btg": 7600000}),
        ("MEM-021-LG_BW440R", 'Membrane LG 8" BW440R', 8700000, "LG", "BW440R", 8, "BWRO", {"price_5_btg": 8600000}),
        ("MEM-022-LG_SW400R", 'Membrane LG 8" SW400R', 9750000, "LG", "SW400R", 8, "SWRO", {"price_5_btg": 9650000}),
        # Fixed FilmTec prices (previously parsed erroneously as 3.0 / 30.0)
        ("MEM-FT-014-BW30_PRO_4040", 'Membrane DuPont FilmTec 4" BW30 PRO-4040', 3500000, "DuPont FilmTec", "BW30 PRO-4040", 4, "BWRO", {}),
        ("MEM-FT-015-BW30_PRO_400", 'Membrane DuPont FilmTec 8" BW30 PRO-400', 8800000, "DuPont FilmTec", "BW30 PRO-400", 8, "BWRO", {"tax_note": "+ PPN"}),
        ("MEM-FT-019-SW30HRLE_4040", 'Membrane DuPont FilmTec 4" SW30HRLE-4040', 8000000, "DuPont FilmTec", "SW30HRLE-4040", 4, "SWRO", {}),
        ("MEM-FT-020-SW30HRLE_400", 'Membrane DuPont FilmTec 8" SW30HRLE-400', 12500000, "DuPont FilmTec", "SW30HRLE-400", 8, "SWRO", {}),
    ]
    for sku, name, price, brand, model, sz, sys_t, extra in membranes:
        upsert_item(
            db, seen, cnt,
            sku_code=sku,
            category_code=cat,
            standard_name=name,
            unit_cost=price,
            aliases=[f"{brand} {model}", model],
            specs={"brand": brand, "model": model, "size_inch": sz, "system_type": sys_t, "pricelist_period": "JULI 2026", **extra},
            image=img, symbol=sym,
        )


def _seed_frp_vessels(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    cat = "11_FRP_MEDIA"
    img = "/media/frp_carbon_filter.png"
    sym = "frp_vessel"

    frp_rows = [
        ("FRP-005-735", "735", '2,5"', "0.7 m3/jam", "", 15, 250000, None, 362250, 482250),
        ("FRP-006-1465", "1465", '2,5"', "1,9 - 2,4 m3/jam", "", 100, 1065000, None, 1192500, 1325000),
        ("FRP-007-1665", "1665", '2,5"', "2,5 - 3 m3/jam", "T1630XDia406,5", 125, 1250000, 1280000, 1375000, 1557500),
        ("FRP-008-1665", "1665", '4"', "2,5 - 3 m3/jam", "T1630XDia406,5", 125, 1250000, 1600000, 2400000, 2560000),
        ("FRP-009-1865", "1865", '2,5"', "2,5 - 3 m3/jam", "T1630XDia533,4", 150, 2000000, 2030000, 2125000, 2307500),
        ("FRP-010-1865", "1865", '4"', "3 - 4 m3/jam", "T1630XDia533,4", 150, 2010000, 2360000, 3135000, 3290000),
        ("FRP-011-2162_TOP", "2162 Top", '4"', "4 - 5 m3/jam", "T1755XDia533,4", 200, 2515000, 2865000, 3940000, 4100000),
        ("FRP-012-2162_T_B", "2162 T&B", '4" - 4"', "4 - 5 m3/jam", "T1755XDia533,4", 200, 2600000, 3350000, 4720000, 4825000),
        ("FRP-013-2472_T_B", "2472 T&B", '4" - 4"', "5 - 8 m3/jam", "T1920XDia609,6", 250, 3435000, 4400000, 5780000, 5885000),
        ("FRP-014-3072_T_B", "3072 T&B", '4" - 4"', "8 - 12 m3/jam", "T1930XDia762", 450, 4640000, 6000000, 7375000, 7475000),
        ("FRP-015-3672_T_B", "3672 T&B", '4" - 4"', "12 - 16 m3/jam", "T2180XDia914,4", 600, 7200000, 8400000, 9800000, 9950000),
        ("FRP-016-4272_T_B", "4272 T&B", '6" - 6"', "16 - 22 m3/jam", "T2260XDia1066,8", 850, 9700000, 11600000, 13000000, 13150000),
        ("FRP-017-4872_T_B", "4872 T&B", '6" - 6"', "22 - 27 m3/jam", "T2190XDia1219,2", 1000, 13000000, 15000000, 16400000, 16550000),
        ("FRP-018-6386_T_B", "6386 T&B", '6" - 6"', "28 - 34 m3/jam", "T2425XDia1601", 2000, 26000000, 29500000, None, None),
        ("FRP-019-7296", "7296", '6" - 6"', "34 - 42 m3/jam", "T2400XDia1800", 2200, 45000000, 48000000, None, None),
        ("FRP-020-8096", "8096", '6" - 6"', "42 - 50 m3/jam", "T2400XDia2000", 4000, 52500000, 56000000, None, None),
    ]
    for legacy_sku, size, opening, flow, dim, media_l, p_tank, p_dist, p_sm_flt, p_sm_sft in frp_rows:
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", flow)]
        fmin = nums[0] if nums else None
        fmax = nums[1] if len(nums) > 1 else fmin
        base_specs = {
            "frp_size": size.split()[0], "opening": opening, "flow_m3h_min": fmin, "flow_m3h_max": fmax,
            "pressure_psi": 150, "dimensions_mm": dim, "media_liters": media_l, "material": "FRP",
        }
        primary_price = p_dist if p_dist is not None else p_tank
        primary_pkg = "Tank + Distributor" if p_dist is not None else "Tank Only"
        upsert_item(
            db, seen, cnt,
            sku_code=legacy_sku,
            category_code=cat,
            standard_name=f"FRP {size} Cap. {flow} (Opening {opening}, 150 Psi)",
            unit_cost=primary_price,
            unit="unit",
            aliases=[f"FRP {size}", f"Tabung FRP {size.split()[0]}", primary_pkg],
            specs={**base_specs, "package": primary_pkg},
            image=img, symbol=sym,
        )
        # Add Tank Only (when p_dist existed) & S.M Filter / S.M Softener variants
        open_tag = "2_5IN" if "2,5" in opening else ("4IN_TB" if "4\" - 4" in opening else _slug(opening, 8))
        if p_dist is not None:
            upsert_item(
                db, seen, cnt,
                sku_code=f"FRP-TANK-{_slug(size, 15)}-{open_tag}",
                category_code=cat,
                standard_name=f"FRP {size} Tank Only (Opening {opening}, 150 Psi)",
                unit_cost=p_tank,
                unit="unit",
                aliases=[f"FRP {size} Tank Only"],
                specs={**base_specs, "package": "Tank Only"},
                image=img, symbol=sym,
            )
        if p_sm_flt is not None:
            upsert_item(
                db, seen, cnt,
                sku_code=f"FRP-SMF-{_slug(size, 15)}-{open_tag}",
                category_code=cat,
                standard_name=f"FRP {size} + Distributor + S.M Filter (Opening {opening}, 150 Psi)",
                unit_cost=p_sm_flt,
                unit="unit",
                aliases=[f"FRP {size} Filter Complete"],
                specs={**base_specs, "package": "Tank + Distributor + S.M Filter"},
                image=img, symbol=sym,
            )
        if p_sm_sft is not None:
            upsert_item(
                db, seen, cnt,
                sku_code=f"FRP-SMS-{_slug(size, 15)}-{open_tag}",
                category_code=cat,
                standard_name=f"FRP {size} + Distributor + S.M Softener (Opening {opening}, 150 Psi)",
                unit_cost=p_sm_sft,
                unit="unit",
                aliases=[f"FRP {size} Softener Complete"],
                specs={**base_specs, "package": "Tank + Distributor + S.M Softener"},
                image=img, symbol=sym,
            )

    # FRP SS
    frp_ss_rows = [
        ("1054", '2,5"', 50, 1025000, 1140000, 1285000),
        ("1354", '2,5"', 75, 1900000, 2015000, 2160000),
        ("1465", '2,5"', 100, 2240000, 2360000, 2505000),
        ("1665", '2,5"', 125, 2750000, 2840000, 2985000),
    ]
    for size, opening, media_l, p_tank, p_flt, p_sft in frp_ss_rows:
        sp = {"frp_size": size, "opening": opening, "media_liters": media_l, "material": "FRP SS"}
        for tag, pkg, price in [
            ("TANK", "Tank Only", p_tank),
            ("SMF", "Tank + Distributor + S.M Filter", p_flt),
            ("SMS", "Tank + Distributor + S.M Softener", p_sft),
        ]:
            upsert_item(
                db, seen, cnt,
                sku_code=f"FRP-SS-{size}-{tag}",
                category_code=cat,
                standard_name=f"FRP SS {size} {pkg} (Opening {opening})",
                unit_cost=price,
                unit="unit",
                aliases=[f"FRP SS {size}"],
                specs={**sp, "package": pkg},
                image=img, symbol=sym,
            )


def _seed_rucika_all(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    pvc_cat = "02_PIPA_PVC"
    pvc_img = "/media/pvc_pipes.png"
    ppr_cat = "05_MATERIAL_PPR_HPP"
    ppr_img = "/media/ppr_pipes.png"

    # Page 2: RUTape & Fosetpol
    upsert_item(db, seen, cnt, sku_code="RCK-RUTAPE-1_2", category_code=pvc_cat,
                standard_name='RUTape PTFE Thread Seal Tape 1/2" (12mm x 0.1mm x 10m)', unit_cost=4700,
                aliases=["Seal Tape 1/2", "RUTape 1/2"], specs={"brand": "Rucika", "effective": "2026-03-26"})
    upsert_item(db, seen, cnt, sku_code="RCK-RUTAPE-1", category_code=pvc_cat,
                standard_name='RUTape PTFE Thread Seal Tape 1" (25mm x 0.1mm x 10m)', unit_cost=11200,
                aliases=["Seal Tape 1", "RUTape 1"], specs={"brand": "Rucika", "effective": "2026-03-26"})
    upsert_item(db, seen, cnt, sku_code="RCK-FOSETPOL-IVORY", category_code=pvc_cat,
                standard_name="Rucika Fosetpol Tiang Keran Ivory", unit_cost=210000,
                aliases=["Fosetpol Ivory"], specs={"brand": "Rucika", "color": "Ivory"})
    upsert_item(db, seen, cnt, sku_code="RCK-FOSETPOL-MIKAGE", category_code=pvc_cat,
                standard_name="Rucika Fosetpol Tiang Keran Mikage", unit_cost=210000,
                aliases=["Fosetpol Mikage"], specs={"brand": "Rucika", "color": "Mikage"})

    # Page 3: Pipa Rucika Kelox ALU & ECO + Kelox Protec PPSU
    kelox_pipes = [
        ("ALU", 16, 2, 0.113, 200, 5460000),
        ("ALU", 16, 2, 0.113, 100, 2740000),
        ("ALU", 16, 2, 0.113, 50, 1460000),
        ("ALU", 20, 2.25, 0.189, 100, 4400000),
        ("ALU", 20, 2.25, 0.189, 50, 2282500),
        ("ALU", 25, 2.5, 0.314, 50, 3450000),
        ("ECO", 16, 2, 0.09, 200, 3960000),
        ("ECO", 20, 2.25, 0.125, 100, 2675000),
        ("ECO", 25, 2.5, 0.156, 50, 1890000),
    ]
    for kind, dn, s_mm, kgm, roll_m, price in kelox_pipes:
        upsert_item(
            db, seen, cnt,
            sku_code=f"RCK-KELOX-{kind}-DN{dn}-{roll_m}M",
            category_code=ppr_cat,
            standard_name=f"Pipa Rucika Kelox {kind} DN {dn}mm x {roll_m}m (S={s_mm})",
            unit_cost=price, unit="roll",
            aliases=[f"Kelox {kind} {dn}mm {roll_m}m"],
            specs={"brand": "Rucika Kelox", "series": kind, "dn_mm": dn, "thickness_mm": s_mm, "weight_kg_m": kgm, "roll_m": roll_m, "inc_ppn": True},
            image=ppr_img,
        )

    kelox_fittings = [
        ("Socket PPSU", [("16mm", 64300), ("20mm", 80300), ("25mm", 164400)]),
        ("Reduced Socket PPSU", [("20x16mm", 78200), ("25x16mm", 174400), ("25x20mm", 128200)]),
        ("Elbow 90° PPSU", [("16mm", 80300), ("20mm", 95800), ("25mm", 158100)]),
        ("Equal Tee PPSU", [("16mm", 107500), ("20mm", 131000), ("25mm", 243400)]),
        ("Slanted Seat Valve Kelox", [("16 DN15", 851500), ("20 DN15", 941100), ("25 DN20", 1123600)]),
        ("End Cap PPSU", [("16mm", 51000), ("20mm", 55900)]),
        ("Wall Bracket 90° Female Kelox", [('16 x 1/2"', 154400), ('20 x 1/2"', 163400), ('20 x 3/4"', 283100), ('25 x 3/4"', 289500)]),
        ("Elbow Male Adaptor Kelox", [('16 x 1/2"', 116400), ('20 x 1/2"', 182900), ('20 x 3/4"', 165500), ('25 x 3/4"', 224500)]),
        ("Elbow Female Adaptor Kelox", [('16 x 1/2"', 109500), ('20 x 1/2"', 81900), ('20 x 3/4"', 178700), ('25 x 3/4"', 217100)]),
        ("Male Adaptor Kelox", [('16 x 1/2"', 144600), ('20 x 1/2"', 93600), ('20 x 3/4"', 164900), ('25 x 3/4"', 244100), ('25 x 1"', 220800)]),
        ("Female Adaptor Kelox", [('16 x 1/2"', 103700), ('20 x 1/2"', 98900), ('20 x 3/4"', 148300), ('25 x 3/4"', 216500), ('25 x 1"', 261200)]),
        ("Union with Female Thread Kelox", [('16 x 1/2"', 314700), ('16 x 3/4"', 158400), ('20 x 3/4"', 217400), ('25 x 3/4"', 350500), ('25 x 1"', 245200)]),
        ("Tee Female Adaptor Kelox", [('16 x 1/2"', 196300), ('20 x 1/2"', 198000), ('25 x 1/2"', 353400), ('25 x 3/4"', 437400)]),
        ("Union with Male Thread Kelox", [('16 x 1/2"', 405200), ('20 x 1/2"', 473300), ('20 x 3/4"', 479100), ('25 x 3/4"', 533100), ('25 x 1"', 560200)]),
        ("Reduced Tee PPSU", [("20x16x16mm", 111300), ("20x16x20mm", 133100), ("25x16x25mm", 211400), ("25x20x20mm", 179000), ("25x20x25mm", 206200)]),
        ("Chamfering Tools Kelox", [("16-20mm", 319000), ("16-20-25mm", 1443000)]),
        ("Tools Calibration Set Kelox", [("1 Set", 9131900)]),
    ]
    for f_name, variants in kelox_fittings:
        for sz, price in variants:
            u = "set" if "Set" in sz else "pcs"
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-KLXP-{_slug(f_name, 30)}-{_slug(sz, 25)}",
                category_code=ppr_cat,
                standard_name=f"Rucika Kelox Protec {f_name} {sz}",
                unit_cost=price, unit=u,
                aliases=[f"Kelox {f_name} {sz}"],
                specs={"brand": "Rucika Kelox Protec", "size": sz, "inc_ppn": True},
                image=ppr_img,
            )

    # Page 4: Rucika Special Fitting (PVC)
    special_fittings = [
        ("Elbow Socket Spigot 45° (45KL)", [("DN50 / 2\"", 15800), ("DN75 / 3\"", 34700), ("DN100 / 4\"", 59400)]),
        ("Elbow Socket Spigot 90° (90KL)", [("DN50 / 2\"", 15200), ("DN75 / 3\"", 35600), ("DN100 / 4\"", 71200)]),
        ("S Socket (VUSS)", [("DN50 / 2\"", 33900), ("DN75 / 3\"", 74600), ("DN100 / 4\"", 127400)]),
        ("Eccentric Increaser (OJH)", [('DN75x50 / 3"x2"', 20500), ('DN100x50 / 4"x2"', 34300), ('DN100x75 / 4"x3"', 39800)]),
        ("Eccentric Increaser Bushing (VUHB)", [('DN75x50 / 3"x2"', 20500), ('DN100x50 / 4"x2"', 34300), ('DN100x75 / 4"x3"', 39800)]),
        ("Elbow Increaser 45° (VU45L)", [('DN75x50 / 3"x2"', 37100), ('DN100x50 / 4"x2"', 49500), ('DN100x75 / 4"x3"', 63800)]),
        ("Backflow Valve (LBFA)", [('DN75 / 3"', 29600), ('DN100 / 4"', 45300), ('DN150 / 6"', 114900)]),
        ("Elbow Increaser 90° (VUL)", [('DN50x40 / 2"x1 1/2"', 79300), ('DN75x50 / 3"x2"', 18600), ('DN75x65 / 3"x2 1/2"', 134700), ('DN100x50 / 4"x2"', 25000), ('DN100x75 / 4"x3"', 38100)]),
        ("Flexible Elbow (ML)", [('DN50 / 2"', 172500), ('DN75 / 3"', 227700), ('DN100 / 4"', 378300)]),
        ("Transparent Fitting Tee (AW)", [('DN16 / 1/2"', 8400), ('DN20 / 3/4"', 11400)]),
        ("Transparent Fitting Elbow 90° (AW)", [('DN16 / 1/2"', 5900), ('DN20 / 3/4"', 7800), ('DN25 / 1"', 11000), ('DN50 / 2"', 47300), ('DN75 / 3"', 107800)]),
        ("Stop Keran PVC Rucika", [('DN16 / 1/2"', 21600), ('DN20 / 3/4"', 31400), ('DN25 / 1"', 38500)]),
        ("Transparent Fitting Elbow 90° (D)", [('DN100 / 4"', 74200)]),
        ("Transparent Fitting Elbow 45° (D)", [('DN100 / 4"', 61900)]),
        ("Special Fitting 90L (D) Access Cap", [('DN100x150 / 4"x6"', 615200)]),
        ("Special Fitting 90L (D) Grille Cap", [('DN100x150 / 4"x6"', 761100)]),
        ("Special Fitting 90Y Left (D) Access Cap", [('DN100x150 / 4"x6"', 674500)]),
        ("Special Fitting 90Y Left (D) Grille Cap", [('DN100x150 / 4"x6"', 820700)]),
        ("Special Fitting 90Y Right (D) Access Cap", [('DN100x150 / 4"x6"', 674500)]),
        ("Special Fitting 90Y Right (D) Grille Cap", [('DN100x150 / 4"x6"', 820700)]),
        ("Special Fitting ST (D) Access Cap", [('DN100x150 / 4"x6"', 606900)]),
        ("Special Fitting ST (D) Grille Cap", [('DN100x150 / 4"x6"', 752800)]),
    ]
    for f_name, variants in special_fittings:
        for sz, price in variants:
            u = "set" if "Cap" in f_name else "pcs"
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-SPL-{_slug(f_name, 34)}-{_slug(sz, 24)}",
                category_code=pvc_cat,
                standard_name=f"Rucika {f_name} {sz}",
                unit_cost=price, unit=u,
                aliases=[f"Rucika {f_name} {sz}"],
                specs={"brand": "Rucika Special Fitting", "size": sz, "inc_ppn": True},
                image=pvc_img,
            )

    # Page 5: Pipa PVC Rucika Standard (AW & D) + JIS (VP & VU) + RUGlue
    # (dn, inch, od, aw_4m, d_4m, aw_58m, d_58m)
    std_pipes = [
        (16, '1/2"', 22, 28200, None, 41700, None),
        (20, '3/4"', 26, 38200, None, 57200, None),
        (25, '1"', 32, 52200, None, 77900, None),
        (35, '1 1/4"', 42, 78000, 49000, 116900, 73800),
        (40, '1 1/2"', 48, 89500, 55400, 134000, 82700),
        (50, '2"', 60, 114400, 70900, 171100, 106100),
        (65, '2 1/2"', 76, 166700, 95800, 249700, 143500),
        (75, '3"', 89, 234700, 127100, 351800, 190200),
        (100, '4"', 114, 388900, 199900, 582800, 299400),
        (125, '5"', 140, 615900, 307600, 923600, 460800),
        (150, '6"', 165, 863700, 405600, 1295400, 607800),
        (200, '8"', 216, 1449000, 713000, 2173700, 1069100),
        (250, '10"', 267, 2240400, 1174400, 3360600, 1761200),
        (300, '12"', 318, 3159000, 1648200, 4738200, 2472300),
    ]
    for dn, inch, od, aw4, d4, aw58, d58 in std_pipes:
        for cls_name, length, price in [
            ("AW", "4M", aw4), ("D", "4M", d4), ("AW", "5.8M", aw58), ("D", "5.8M", d58)
        ]:
            if price is None:
                continue
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-PIPE-STD-{cls_name}-DN{dn}-{_slug(length, 6)}",
                category_code=pvc_cat,
                standard_name=f"Pipa PVC Rucika Standard {cls_name} DN{dn} ({inch}) x {length}",
                unit_cost=price, unit="batang",
                aliases=[f"Pipa PVC {cls_name} {inch} {length}", f"Pipa Rucika {cls_name} DN{dn} {length}"],
                specs={"brand": "Rucika Standard", "class": cls_name, "dn_mm": dn, "size_inch": inch, "od_mm": od, "length": length, "inc_ppn": True},
                image=pvc_img,
            )

    jis_pipes = [
        (16, '1/2"', 22, 51000, None, 73200, None),
        (20, '3/4"', 26, 60900, None, 88500, None),
        (25, '1"', 32, 88500, None, 127800, None),
        (35, '1 1/4"', 42, 119300, None, 172200, None),
        (40, '1 1/2"', 48, 154900, 81300, 224400, 117500),
        (50, '2"', 60, 219900, 102500, 318600, 148200),
        (65, '2 1/2"', 76, 282800, 162100, 410000, 234600),
        (75, '3"', 89, 450500, 236800, 652500, 343400),
        (100, '4"', 114, 696000, 355300, 1008800, 515000),
        (125, '5"', 140, 871100, 534900, 1263000, 775500),
        (150, '6"', 165, 1307700, 768900, 1896200, 1114900),
        (200, '8"', 216, 1977800, 1282700, 2867200, 1859800),
        (250, '10"', 267, 3013200, 1899500, 4368600, None),
        (300, '12"', 318, 4274400, 2666900, 6197300, None),
    ]
    for dn, inch, od, vp4, vu4, vp58, vu58 in jis_pipes:
        for cls_name, length, price in [
            ("VP", "4M", vp4), ("VU", "4M", vu4), ("VP", "5.8M", vp58), ("VU", "5.8M", vu58)
        ]:
            if price is None:
                continue
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-PIPE-JIS-{cls_name}-DN{dn}-{_slug(length, 6)}",
                category_code=pvc_cat,
                standard_name=f"Pipa PVC Rucika JIS {cls_name} DN{dn} ({inch}) x {length}",
                unit_cost=price, unit="batang",
                aliases=[f"Pipa PVC JIS {cls_name} {inch} {length}", f"Pipa Rucika JIS {cls_name} DN{dn}"],
                specs={"brand": "Rucika JIS K-6741/6742", "class": cls_name, "dn_mm": dn, "size_inch": inch, "od_mm": od, "length": length, "inc_ppn": True},
                image=pvc_img,
            )

    for pack, unit_lbl, price in [
        ("Kemasan Tube 40 g", "tube", 9900),
        ("Kemasan Botol 60 g", "botol", 15600),
        ("Kemasan Kaleng 100 g", "kaleng", 22200),
        ("Kemasan Kaleng 400 g", "kaleng", 61100),
    ]:
        upsert_item(
            db, seen, cnt,
            sku_code=f"RCK-RUGLUE-{_slug(pack, 24)}",
            category_code=pvc_cat,
            standard_name=f"RUGlue Lem Pipa & Fitting uPVC {pack}",
            unit_cost=price, unit=unit_lbl,
            aliases=[f"Lem PVC Rucika {pack}", f"RUGlue {pack}"],
            specs={"brand": "Rucika RUGlue", "packaging": pack, "inc_ppn": True},
        )

    # Pages 6-7: Fitting Rucika Standard JIS K-6743 (AW)
    aw_fittings: list[tuple[str, str, list[tuple[str, str, int]]]] = [
        ("ELBOW", "AW", [
            ("16", '1/2"', 2700), ("20", '3/4"', 3400), ("25", '1"', 5000), ("35", '1 1/4"', 8600),
            ("40", '1 1/2"', 11800), ("50", '2"', 17800), ("65", '2 1/2"', 28100), ("75", '3"', 46700),
            ("100", '4"', 86300), ("125", '5"', 130500), ("150", '6"', 217900), ("200", '8"', 493300),
            ("250", '10"', 659300), ("300", '12"', 979400),
        ]),
        ("VALVE SOCKET", "AW", [
            ("16x1/2", '1/2"', 1800), ("20x1/2", '1/2" x 3/4"', 2900), ("16x3/4", '3/4" x 1/2"', 2600),
            ("20x3/4", '3/4"', 2700), ("16x1", '1" x 1/2"', 2900), ("20x1", '1" x 3/4"', 3000),
            ("25x1", '1"', 3400), ("35x1 1/4", '1 1/4"', 6000), ("40x1 1/2", '1 1/2"', 8200),
            ("50x2", '2"', 11900), ("65x2 1/2", '2 1/2"', 13300), ("75x3", '3"', 27600), ("100x4", '4"', 48600),
        ]),
        ("SOCKET", "AW", [
            ("16", '1/2"', 2400), ("20", '3/4"', 2800), ("25", '1"', 4000), ("35", '1 1/4"', 6700),
            ("40", '1 1/2"', 9600), ("50", '2"', 14700), ("65", '2 1/2"', 24500), ("75", '3"', 35200),
            ("100", '4"', 69500), ("150", '6"', 146100), ("200", '8"', 294900), ("250", '10"', 467000),
        ]),
        ("CAP", "AW", [
            ("16", '1/2"', 1600), ("20", '3/4"', 1800), ("25", '1"', 2800), ("35", '1 1/4"', 4400),
            ("40", '1 1/2"', 7400), ("50", '2"', 8600), ("65", '2 1/2"', 17500), ("75", '3"', 26300),
            ("100", '4"', 55000), ("150", '6"', 94200), ("200", '8"', 184700),
        ]),
        ("FAUCET ELBOW", "AW", [
            ("16x1/2", '1/2"', 2700), ("20x1/2", '1/2" x 3/4"', 3000), ("20x3/4", '3/4"', 3900), ("25x1", '1"', 5600),
        ]),
        ("UNION THREAD", "AW", [
            ("16", '1/2"', 34300), ("20", '3/4"', 41900), ("25", '1"', 57600), ("35", '1 1/4"', 95500), ("40", '1 1/2"', 130100),
        ]),
        ("REDUCING SOCKET", "AW", [
            ("20x16", '3/4" x 1/2"', 2900), ("25x16", '1" x 1/2"', 3000), ("25x20", '1" x 3/4"', 3800),
            ("35x16", '1 1/4" x 1/2"', 4100), ("35x20", '1 1/4" x 3/4"', 4900), ("35x25", '1 1/4" x 1"', 5600),
            ("40x16", '1 1/2" x 1/2"', 6000), ("40x20", '1 1/2" x 3/4"', 6300), ("40x25", '1 1/2" x 1"', 7700),
            ("40x35", '1 1/2" x 1 1/4"', 8700), ("50x16", '2" x 1/2"', 9000), ("50x20", '2" x 3/4"', 9600),
            ("50x25", '2" x 1"', 10500), ("50x35", '2" x 1 1/4"', 12200), ("50x40", '2" x 1 1/2"', 13100),
            ("65x40", '2 1/2" x 1 1/2"', 18800), ("65x50", '2 1/2" x 2"', 20400), ("75x20", '3" x 3/4"', 15200),
            ("75x25", '3" x 1"', 15700), ("75x35", '3" x 1 1/4"', 19200), ("75x40", '3" x 1 1/2"', 21300),
            ("75x50", '3" x 2"', 22700), ("75x65", '3" x 2 1/2"', 33800), ("100x40", '4" x 1 1/2"', 55500),
            ("100x50", '4" x 2"', 60300), ("100x65", '4" x 2 1/2"', 61600), ("100x75", '4" x 3"', 64400),
            ("125x75", '5" x 3"', 87800), ("125x100", '5" x 4"', 97100), ("150x75", '6" x 3"', 110600),
            ("150x100", '6" x 4"', 120600), ("150x125", '6" x 5"', 126300), ("200x100", '8" x 4"', 216700),
            ("200x125", '8" x 5"', 232600), ("200x150", '8" x 6"', 247000), ("250x200", '10" x 8"', 431700),
        ]),
        ("FLANGE", "AW", [
            ("50", '2"', 35200), ("65", '2 1/2"', 45900), ("75", '3"', 54400), ("100", '4"', 89800), ("150", '6"', 204800),
        ]),
        ("Y-BRANCH", "AW", [
            ("50", '2"', 39100), ("65x50", '2 1/2" x 2"', 50700), ("65", '2 1/2"', 55500),
            ("75x50", '3" x 2"', 59500), ("75", '3"', 84600), ("100x50", '4" x 2"', 106700),
            ("100x75", '4" x 3"', 121400), ("100", '4"', 178000), ("150x75", '6" x 3"', 312900),
            ("150x100", '6" x 4"', 335900), ("200x100", '8" x 4"', 522100), ("200", '8"', 1505600),
        ]),
        ("PLUG", "AW", [("16", '1/2"', 1500), ("20", '3/4"', 1800), ("25", '1"', 2000)]),
        ("DOUBLE NIPPLE", "AW", [("16", '1/2"', 1500), ("20", '3/4"', 1800), ("25", '1"', 3000)]),
        ("TEE", "AW", [
            ("16", '1/2"', 3400), ("20x16", '3/4" x 1/2"', 4600), ("20", '3/4"', 4600),
            ("25x16", '1" x 1/2"', 6700), ("25x20", '1" x 3/4"', 6900), ("25", '1"', 7300),
            ("35x16", '1 1/4" x 1/2"', 9600), ("35x20", '1 1/4" x 3/4"', 10300), ("35x25", '1 1/4" x 1"', 11600),
            ("35", '1 1/4"', 11900), ("40x16", '1 1/2" x 1/2"', 13300), ("40x20", '1 1/2" x 3/4"', 13300),
            ("40x25", '1 1/2" x 1"', 14200), ("40x35", '1 1/2" x 1 1/4"', 15800), ("40", '1 1/2"', 15800),
            ("50x16", '2" x 1/2"', 15900), ("50x20", '2" x 3/4"', 16100), ("50x25", '2" x 1"', 16700),
            ("50x35", '2" x 1 1/4"', 22800), ("50x40", '2" x 1 1/2"', 22900), ("50", '2"', 25000),
            ("65x40", '2 1/2" x 1 1/2"', 38000), ("65x50", '2 1/2" x 2"', 38200), ("65", '2 1/2"', 40800),
            ("75x20", '3" x 3/4"', 34000), ("75x25", '3" x 1"', 35000), ("75x35", '3" x 1 1/4"', 40800),
            ("75x40", '3" x 1 1/2"', 41100), ("75x50", '3" x 2"', 44300), ("75x65", '3" x 2 1/2"', 50600),
            ("75", '3"', 57600), ("100x40", '4" x 1 1/2"', 87900), ("100x50", '4" x 2"', 88800),
            ("100x65", '4" x 2 1/2"', 105400), ("100x75", '4" x 3"', 107800), ("100", '4"', 114900),
            ("125x75", '5" x 3"', 152500), ("125x100", '5" x 4"', 156600), ("125", '5"', 202500),
            ("150x50", '6" x 2"', 228200), ("150x75", '6" x 3"', 253600), ("150x100", '6" x 4"', 264400),
            ("150x125", '6" x 5"', 286100), ("150", '6"', 288700), ("200", '8"', 598100),
        ]),
        ("45° ELBOW", "AW", [
            ("25", '1"', 5600), ("35", '1 1/4"', 9600), ("40", '1 1/2"', 12000), ("50", '2"', 20300),
            ("65", '2 1/2"', 30900), ("75", '3"', 48700), ("100", '4"', 84300), ("125", '5"', 124300),
            ("150", '6"', 240300), ("200", '8"', 516000), ("250", '10"', 1041300),
        ]),
        ("FAUCET ELBOW WITH METAL INSERT", "AW", [
            ("16", '1/2"', 11000), ("16x20", '1/2" x 3/4"', 15900), ("20", '3/4"', 18500),
        ]),
        ("CLEAN OUT", "AW", [("50", '2"', 14900), ("75", '3"', 32600), ("100", '4"', 54100), ("150", '6"', 141700)]),
        ("FAUCET SOCKET", "AW", [
            ("16x1/2", '1/2"', 2400), ("20x1/2", '1/2" x 3/4"', 2800), ("20x3/4", '3/4"', 3000),
            ("25x1/2", '1/2" x 1"', 3000), ("25x3/4", '3/4" x 1"', 3700), ("16x1", '1" x 1/2"', 3700),
            ("20x1", '1" x 3/4"', 3900), ("25x1", '1"', 4900), ("35x1 1/4", '1 1/4"', 7300),
            ("40x1 1/2", '1 1/2"', 9600), ("50x2", '2"', 11900), ("65x2 1/2", '2 1/2"', 12400),
            ("75x3", '3"', 29900), ("100x4", '4"', 58300),
        ]),
        ("FAUCET SOCKET WITH METAL INSERT", "AW", [
            ("16", '1/2"', 10700), ("16x20", '1/2" x 3/4"', 15600), ("20", '3/4"', 17600),
        ]),
        ("FAUCET TEE", "AW", [("16x1/2", '1/2"', 4400), ("20x1/2", '1/2" x 3/4"', 4600), ("20x3/4", '3/4"', 4900)]),
        ("FAUCET TEE WITH METAL INSERT", "AW", [
            ("16x1/2", '1/2"', 17200), ("20x1/2", '1/2" x 3/4"', 17800), ("20x3/4", '3/4"', 30900),
        ]),
        ("LARGE RADIUS TEE", "AW", [
            ("40", '1 1/2"', 13700), ("50x40", '2" x 1 1/2"', 24200), ("50", '2"', 33100),
            ("65x40", '2 1/2" x 1 1/2"', 38000), ("65x50", '2 1/2" x 2"', 44700), ("65", '2 1/2"', 47100),
            ("75x50", '3" x 2"', 58100), ("75", '3"', 63400), ("100x40", '4" x 1 1/2"', 95900),
            ("100x50", '4" x 2"', 110600), ("100x65", '4" x 2 1/2"', 133500), ("100x75", '4" x 3"', 155700),
            ("100", '4"', 186200), ("125x75", '5" x 3"', 187800), ("125x100", '5" x 4"', 219900),
            ("125", '5"', 264400), ("150x75", '6" x 3"', 298000), ("150x100", '6" x 4"', 353800),
            ("150", '6"', 396300), ("200x100", '8" x 4"', 554600), ("200x150", '8" x 6"', 706900), ("200", '8"', 822900),
        ]),
        ("UNION SOCKET", "AW", [
            ("16", '1/2"', 34300), ("20", '3/4"', 41900), ("25", '1"', 57600), ("35", '1 1/4"', 95500), ("40", '1 1/2"', 130100),
        ]),
    ]

    # Pages 8-9: Fitting Rucika Standard JIS K-6739 (D)
    d_fittings: list[tuple[str, str, list[tuple[str, str, int]]]] = [
        ("CLEAN OUT", "D", [("50", '2"', 7500), ("75", '3"', 11800), ("100", '4"', 30400)]),
        ("P-TRAP", "D", [("40", '1 1/2"', 16400), ("50", '2"', 17300), ("75", '3"', 36700)]),
        ("LARGE RADIUS TEE", "D-LT", [
            ("40x35", '1 1/2" x 1 1/4"', 8300), ("40", '1 1/2"', 8400), ("50x40", '2" x 1 1/2"', 12000),
            ("50", '2"', 16400), ("65x40", '2 1/2" x 1 1/2"', 16700), ("65x50", '2 1/2" x 2"', 20400),
            ("65", '2 1/2"', 25600), ("75x50", '3" x 2"', 26700), ("75x65", '3" x 2 1/2"', 34500),
            ("75", '3"', 35100), ("100x40", '4" x 1 1/2"', 38100), ("100x50", '4" x 2"', 41200),
            ("100x75", '4" x 3"', 56300), ("100", '4"', 64400), ("125x100", '5" x 4"', 111000),
            ("150x75", '6" x 3"', 113400), ("150x100", '6" x 4"', 141300), ("150", '6"', 208600),
            ("200x100", '8" x 4"', 309100), ("200x150", '8" x 6"', 345300),
        ]),
        ("INCREASER", "D-IN", [
            ("40x35", '1 1/2" x 1 1/4"', 3600), ("50x35", '2" x 1 1/4"', 4600), ("50x40", '2" x 1 1/2"', 4800),
            ("65x40", '2 1/2" x 1 1/2"', 7300), ("65x50", '2 1/2" x 2"', 7700), ("75x35", '3" x 1 1/4"', 6700),
            ("75x40", '3" x 1 1/2"', 9200), ("75x50", '3" x 2"', 9800), ("75x65", '3" x 2 1/2"', 9900),
            ("100x50", '4" x 2"', 16400), ("100x65", '4" x 2 1/2"', 18200), ("100x75", '4" x 3"', 19200),
            ("125x75", '5" x 3"', 34000), ("125x100", '5" x 4"', 36000), ("150x75", '6" x 3"', 52900),
            ("150x100", '6" x 4"', 53600), ("150x125", '6" x 5"', 68200), ("200x100", '8" x 4"', 114400),
            ("200x150", '8" x 6"', 118600),
        ]),
        ("LARGE RADIUS ELBOW", "D-LL", [
            ("35", '1 1/4"', 5600), ("40", '1 1/2"', 8400), ("50", '2"', 12000), ("65", '2 1/2"', 17600),
            ("75", '3"', 26800), ("100", '4"', 55800), ("125", '5"', 100600), ("150", '6"', 167400),
        ]),
        ("LARGE RADIUS DOUBLE TEE", "D-WLT", [
            ("50x50", '2" x 2"', 20500), ("75x50", '3" x 2"', 30400), ("100x100", '4" x 4"', 104100),
        ]),
        ("Y-BRANCH", "D-Y", [
            ("40x35", '1 1/2" x 1 1/4"', 8000), ("40", '1 1/2"', 9500), ("50x35", '2" x 1 1/4"', 9600),
            ("50", '2"', 14700), ("65x50", '2 1/2" x 2"', 17800), ("65", '2 1/2"', 20400),
            ("75x50", '3" x 2"', 25800), ("75", '3"', 31500), ("100x50", '4" x 2"', 40200),
            ("100x75", '4" x 3"', 56400), ("100", '4"', 65600), ("125x100", '5" x 4"', 94500),
            ("150x75", '6" x 3"', 137800), ("150x100", '6" x 4"', 164300), ("150", '6"', 204200),
            ("200x100", '8" x 4"', 325300), ("200x150", '8" x 6"', 383300),
        ]),
        ("CAP", "D", [
            ("35", '1 1/4"', 4100), ("40", '1 1/2"', 5600), ("50", '2"', 7700),
            ("65", '2 1/2"', 9600), ("75", '3"', 12000), ("100", '4"', 22400),
        ]),
        ("45° ELBOW", "D-45L", [
            ("35", '1 1/4"', 3400), ("40", '1 1/2"', 3900), ("50", '2"', 7700), ("65", '2 1/2"', 10300),
            ("75", '3"', 16700), ("100", '4"', 28300), ("125", '5"', 53800), ("150", '6"', 104100),
            ("200", '8"', 229600), ("250", '10"', 319600), ("300", '12"', 502200),
        ]),
        ("TEE", "D-DT", [
            ("35", '1 1/4"', 4800), ("40", '1 1/2"', 6700), ("50", '2"', 9800),
            ("65x40", '2 1/2" x 1 1/2"', 12500), ("65x50", '2 1/2" x 2"', 15200), ("65", '2 1/2"', 17500),
            ("75x40", '3" x 1 1/2"', 17500), ("75x50", '3" x 2"', 20200), ("75x65", '3" x 2 1/2"', 22400),
            ("75", '3"', 26200), ("100x40", '4" x 1 1/2"', 31300), ("100x50", '4" x 2"', 33300),
            ("100x75", '4" x 3"', 39100), ("100", '4"', 44700), ("125x75", '5" x 3"', 63600),
            ("125x100", '5" x 4"', 75600), ("125", '5"', 79200), ("150x100", '6" x 4"', 106700),
            ("150", '6"', 136300), ("200x100", '8" x 4"', 144900), ("200", '8"', 282900), ("250x200", '10" x 8"', 457300),
        ]),
        ("CLEAN OUT CAP", "D-CO", [("100", '4"', 31000)]),
        ("SOCKET", "D-DS", [
            ("35", '1 1/4"', 2500), ("40", '1 1/2"', 2900), ("50", '2"', 4200), ("65", '2 1/2"', 6900),
            ("75", '3"', 10700), ("100", '4"', 18800), ("125", '5"', 35300), ("150", '6"', 45900),
            ("200", '8"', 121500), ("250", '10"', 185700),
        ]),
        ("ELBOW", "D-DL", [
            ("35", '1 1/4"', 3600), ("40", '1 1/2"', 4600), ("50", '2"', 7400), ("65", '2 1/2"', 11800),
            ("75", '3"', 17200), ("100", '4"', 34000), ("125", '5"', 83200), ("150", '6"', 99000),
            ("200", '8"', 217800), ("250", '10"', 433500), ("300", '12"', 655400),
        ]),
    ]

    for fname, cls_tag, rows in aw_fittings + d_fittings:
        std_type = "AW (JIS K-6743)" if cls_tag == "AW" else f"{cls_tag} (JIS K-6739)"
        for dn_mm, inch, price in rows:
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-PVC-{_slug(cls_tag, 8)}-{_slug(fname, 28)}-{_slug(dn_mm, 18)}",
                category_code=pvc_cat,
                standard_name=f"Fitting PVC Rucika {fname.title()} ({cls_tag}) DN{dn_mm} ({inch})",
                unit_cost=price,
                aliases=[f"{fname.title()} PVC {cls_tag} {inch}", f"{fname.title()} Rucika {dn_mm}mm"],
                specs={"brand": "Rucika", "standard": std_type, "dn_mm": dn_mm, "size_inch": inch, "inc_ppn": True},
                image=pvc_img,
            )

    # Pages 9-11: Pipa & Fitting PP-R Rucika Kelen Green
    ppr_pipes = [
        ('1/2"', 20, 43874, 48700, 53964, 59900, 60811, 67500),
        ('3/4"', 25, 57387, 63700, 84234, 93500, 93333, 103600),
        ('1"', 32, 92342, 102500, 135405, 150300, 153333, 170200),
        ('1 1/4"', 40, 146216, 162300, 210450, 233600, 236396, 262400),
        ('1 1/2"', 50, 226667, 251600, 328559, 364700, 369369, 410000),
        ('2"', 63, 358739, 398200, 516667, 573500, 585225, 649600),
        ('2 1/2"', 75, 501982, 557200, 735586, 816500, 828468, 919600),
        ('3"', 90, 724595, 804300, 1054234, 1170200, 1190721, 1321700),
        ('4"', 110, 1075946, 1194300, 1579369, 1753100, 1779459, 1975200),
        ('6"', 160, 3666847, 4070200, 5316847, 5901700, 6064234, 6731300),
    ]
    for inch, mm, e10, i10, e16, i16, e20, i20 in ppr_pipes:
        for pn, exc_p, inc_p in [("PN10", e10, i10), ("PN16", e16, i16), ("PN20", e20, i20)]:
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-PPR-{pn}-DN{mm}",
                category_code=ppr_cat,
                standard_name=f"Pipa PP-R Rucika Kelen Green {pn} DN{mm} ({inch}) x 4M",
                unit_cost=inc_p, unit="batang",
                aliases=[f"Pipa PPR {pn} {mm}mm", f"Pipa PPR {pn} {inch}", f"Kelen Green {pn} {mm}"],
                specs={"brand": "Rucika Kelen Green", "pn": pn, "dn_mm": mm, "size_inch": inch, "length_m": 4, "price_exc_ppn": exc_p, "price_inc_ppn": inc_p},
                image=ppr_img,
            )

    ppr_fittings: list[tuple[str, list[tuple[str, int, int]]]] = [
        ("MALE UNION THREAD", [
            ('20x1/2"', 137297, 152400), ('25x3/4"', 183604, 203800),
            ('32x1"', 264414, 293500), ('50x1-1/2"', 611982, 679300),
        ]),
        ("REDUCED ELBOW", [("25x20", 6667, 7400), ("32x20", 6847, 7600), ("32x25", 7748, 8600)]),
        ("ELBOW MALE THREAD 90°", [
            ('20x1/2"', 48468, 53800), ('25x1/2"', 52883, 58700),
            ('25x3/4"', 74685, 82900), ('32x1"', 114595, 127200),
        ]),
        ("ELBOW FEMALE THREAD 90°", [
            ('20x1/2"', 33874, 37600), ('25x1/2"', 43784, 48600),
            ('25x3/4"', 51261, 56900), ('32x1"', 107387, 119200),
        ]),
        ("ELBOW FEMALE THREAD WITH DISK", [('20x1/2"', 50360, 55900), ('25x1/2"', 50721, 56300)]),
        ("ELBOW MALE THREAD WITH DISK", [('20x1/2"', 71171, 79000), ('25x1/2"', 72883, 80900)]),
        ("REDUCED TEE", [
            ("25x20x25", 9730, 10800), ("32x20x32", 11081, 12300), ("32x25x32", 11892, 13200),
            ("40x20x40", 23784, 26400), ("40x25x40", 24324, 27000), ("40x32x40", 30450, 33800),
            ("50x20x50", 44505, 49400), ("50x25x50", 49459, 54900), ("50x32x50", 51081, 56700),
            ("50x40x50", 62252, 69100), ("63x20x63", 78649, 87300), ("63x25x63", 79910, 88700),
            ("63x32x63", 81081, 90000), ("63x40x63", 83063, 92200), ("63x50x63", 86577, 96100),
            ("75x25x75", 99279, 110200), ("75x32x75", 104865, 116400), ("75x40x75", 111712, 124000),
            ("75x50x75", 157207, 174500), ("75x63x75", 157207, 174500), ("90x32x90", 166847, 185200),
            ("90x40x90", 178829, 198500), ("90x50x90", 196216, 217800), ("90x63x90", 203964, 226400),
            ("90x75x90", 255315, 283400), ("110x50x110", 293333, 325600), ("110x63x110", 316667, 351500),
            ("110x75x110", 361351, 401100), ("110x90x110", 397568, 441300), ("160x90x160", 854505, 948500),
            ("160x110x160", 957207, 1062500),
        ]),
        ("STRAIGHT WAY VALVE", [
            ("20", 120721, 134000), ("25", 193423, 214700), ("32", 271982, 301900),
            ("40", 410180, 455300), ("50", 497027, 551700), ("63", 862613, 957500),
        ]),
        ("MALE THREAD TEE", [
            ('20x1/2"', 53423, 59300), ('20x3/4"', 72973, 81000), ('25x1/2"', 55946, 62100),
            ('25x3/4"', 68649, 76200), ('32x1/2"', 127568, 141600), ('32x3/4"', 131622, 146100),
            ('32x1"', 194685, 216100),
        ]),
        ("EQUAL TEE", [
            ("20", 5856, 6500), ("25", 7207, 8000), ("32", 10360, 11500), ("40", 21982, 24400),
            ("50", 35676, 39600), ("63", 85495, 94900), ("75", 136126, 151100), ("90", 176847, 196300),
            ("110", 311712, 346000), ("160", 1587838, 1762500),
        ]),
        ("MALE THREAD JOINT", [
            ('20x1/2"', 40270, 44700), ('20x3/4"', 60901, 44900), ('25x1/2"', 40450, 62700),
            ('25x3/4"', 56486, 67600), ('32x3/4"', 88559, 98300), ('32x1"', 104505, 116000),
            ('40x1-1/4"', 200000, 222000), ('50x1-1/2"', 314865, 349500), ('63x2"', 478288, 530900),
            ('75x2-1/2"', 882432, 979500), ('90x3"', 1382883, 1535000),
        ]),
        ("FEMALE THREAD JOINT", [
            ('20x1/2"', 31441, 34900), ('20x3/4"', 45946, 37700), ('25x1/2"', 33964, 46100),
            ('25x3/4"', 41532, 51000), ('32x3/4"', 79459, 88200), ('32x1"', 87387, 97000),
            ('40x1-1/4"', 233333, 259000), ('50x1-1/2"', 237838, 264000), ('63x2"', 435586, 483500),
            ('75x2-1/2"', 549730, 610200), ('90x3"', 808919, 897900),
        ]),
        ("ELBOW 90°", [
            ("20", 5856, 6500), ("25", 7568, 8400), ("32", 8649, 9600), ("40", 18018, 20000),
            ("50", 28559, 31700), ("63", 48829, 54200), ("75", 85045, 94400), ("90", 141351, 156900),
            ("110", 217658, 241600), ("160", 1270360, 1410100),
        ]),
        ("COUPLER", [
            ("20", 3784, 4200), ("25", 4144, 4600), ("32", 5495, 6100), ("40", 10631, 11800),
            ("50", 20811, 23100), ("63", 33063, 36700), ("75", 79099, 87800), ("90", 95946, 106500),
            ("110", 141171, 156700), ("160", 706216, 783900),
        ]),
        ("REDUCER FEMALE", [
            ("25x20", 4144, 4600), ("32x20", 6847, 7600), ("32x25", 8108, 9000),
            ("40x20", 10631, 11800), ("40x25", 10631, 11800), ("40x32", 12613, 14000),
            ("50x20", 14685, 16300), ("50x25", 16847, 18700), ("50x32", 19009, 21100),
            ("50x40", 20360, 22600), ("63x25", 22432, 24900), ("63x32", 23604, 26200),
            ("63x40", 34595, 38400), ("63x50", 36667, 40700), ("75x32", 42973, 47700),
            ("75x40", 47117, 52300), ("75x50", 49189, 54600), ("75x63", 54865, 60900),
            ("90x32", 58198, 64600), ("90x40", 60991, 67700), ("90x50", 63243, 70200),
            ("90x63", 73153, 81200), ("90x75", 83063, 92200), ("110x50", 117387, 130300),
            ("110x63", 119279, 132400), ("110x75", 155495, 172600), ("110x90", 193514, 214800),
            ("160x110", 307387, 341200),
        ]),
        ("FLANGE ADAPTOR", [
            ("63", 46486, 51600), ("75", 103784, 115200), ("90", 159009, 176500), ("110", 198829, 220700),
        ]),
        ("CAP", [
            ("20", 2973, 3300), ("25", 3694, 4100), ("32", 6216, 6900), ("40", 28018, 31100),
            ("50", 30541, 33900), ("63", 43153, 47900), ("75", 117928, 130900), ("90", 410180, 455300),
            ("110", 453243, 503100), ("160", 1940090, 2153500),
        ]),
        ("ELBOW 45°", [
            ("20", 5135, 5700), ("25", 7297, 8100), ("32", 9730, 10800), ("40", 18468, 20500),
            ("50", 32703, 36300), ("63", 68739, 76300), ("75", 102072, 113300), ("90", 174595, 193800),
            ("110", 276757, 307200), ("160", 1118468, 1241500),
        ]),
        ("REDUCER MALE / FEMALE", [
            ("25x20", 5045, 5600), ("32x20", 6937, 7700), ("32x25", 8919, 9900),
            ("40x25", 13243, 14700), ("40x32", 15586, 17300), ("50x32", 23514, 26100),
        ]),
        ("FEMALE THREAD TEE", [
            ('20x1/2"', 38468, 42700), ('20x3/4"', 43604, 48400), ('25x1/2"', 48739, 54100),
            ('25x3/4"', 55946, 62100), ('32x1/2"', 64324, 71400), ('32x3/4"', 72793, 80800),
            ('32x1"', 117477, 130400),
        ]),
    ]

    for fname, rows in ppr_fittings:
        for dn, exc_p, inc_p in rows:
            upsert_item(
                db, seen, cnt,
                sku_code=f"RCK-PPR-{_slug(fname, 28)}-{_slug(dn, 20)}",
                category_code=ppr_cat,
                standard_name=f"Fitting PP-R Rucika Kelen Green {fname.title()} DN{dn}",
                unit_cost=inc_p,
                aliases=[f"Fitting PPR {fname.title()} {dn}", f"Kelen Green {fname.title()} {dn}"],
                specs={"brand": "Rucika Kelen Green", "dn_mm": dn, "price_exc_ppn": exc_p, "price_inc_ppn": inc_p},
                image=ppr_img,
            )


def _seed_filter_media_skus(db: Any, seen: set[str], cnt: dict[str, int]) -> None:
    cat = "11_FRP_MEDIA"
    media_rows = [
        ("MED-SILICA-SAND-40KG", "Silica Sand @40kg/bag KDK", "bag", 150000.0, ["Silica Sand KDK", "Pasir Silika 40kg"], {"media_type": "Silica Sand", "weight_kg": 40, "target_contaminant": "Turbidity / TSS"}, "/media/frp_sand_filter.png"),
        ("MED-MANGANESE-25KG", "Manganese Greensand / Ferrolite @25kg/bag", "bag", 475000.0, ["Ferrolite 25kg", "Manganese Greensand"], {"media_type": "Manganese Greensand", "weight_kg": 25, "target_contaminant": "Fe / Mn / H2S"}, "/media/frp_sand_filter.png"),
        ("MED-RESIN-CATION-25L", "Resin Kation Softener (Purolite C100E / Lewatit) @25L/bag", "bag", 1150000.0, ["Resin Softener 25L", "Resin Kation Kapur"], {"media_type": "Strong Acid Cation Resin", "volume_l": 25, "target_contaminant": "Hardness / Kapur CaCO3"}, "/media/frp_carbon_filter.png"),
        ("MED-BRINE-TANK-100L", "Brine Tank PE 100L + Garam Industri Regenerasi Resin", "set", 1650000.0, ["Brine Tank Softener", "Tangki Garam Softener"], {"media_type": "Brine Tank + Salt", "capacity_l": 100}, "/media/product_tank.png"),
        ("VLV-RUNXIN-FLT-F77BS", "RUNXIN F77BS / Automatic Filter Valve", "unit", 4700000.0, ["Runxin Filter Valve", "S.M Filter Auto Valve"], {"valve_type": "S.M Filter", "brand": "Runxin"}, "/media/frp_sand_filter.png"),
        ("VLV-RUNXIN-SFT-F63P3", "RUNXIN Automatic Softener Valve (F63P3 / F79B)", "unit", 5200000.0, ["Runxin Softener Valve", "S.M Softener Auto Valve"], {"valve_type": "S.M Softener", "brand": "Runxin"}, "/media/frp_carbon_filter.png"),
    ]
    for sku, name, unit, price, aliases, sp, img in media_rows:
        upsert_item(
            db, seen, cnt,
            sku_code=sku,
            category_code=cat,
            standard_name=name,
            unit_cost=price,
            unit=unit,
            aliases=aliases,
            specs=sp,
            image=img,
            symbol="frp_vessel",
        )


def run() -> dict[str, int]:
    db = SessionLocal()
    seen: set[str] = set()
    cnt = {"inserted": 0, "updated": 0}
    try:
        _seed_valves_and_actuators(db, seen, cnt)
        _seed_pureline_housings(db, seen, cnt)
        _seed_membranes(db, seen, cnt)
        _seed_frp_vessels(db, seen, cnt)
        _seed_filter_media_skus(db, seen, cnt)
        _seed_rucika_all(db, seen, cnt)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return {"processed": len(seen), **cnt}


if __name__ == "__main__":
    summary = run()
    print("Pricelist 2026 update summary:", summary)
