from __future__ import annotations

COMPANY_INFO = {
    "name": "PT. Tirtamakmur Wisesa Abadi",
    "short_name": "TiWA",
    "brand": "BIOWATER™",
    "address": "Jl. Patih Jelantik, Central Park Kuta, Blok Techno no 3, Badung - Bali",
    "phone": "(0361) 4753518",
    "mobile": "081337752620",
    "email": "info@tiwa.co.id",
    "website": "www.tiwa.co.id",
    "director_name": "Boen Welly",
    "director_title": "Direktur",
}

CATEGORY_BLOCKS = [
    {"code": "01_SKID", "name": "SKID (Skid Membrane, Skid Cartridge, Support Pompa)", "order": 1, "is_labor": False},
    {"code": "02_PIPA_PVC", "name": "Pipa dan Fitting PVC (Install FRP, Cartridge Low Pressure)", "order": 2, "is_labor": False},
    {"code": "03_PERMEATE_SS316", "name": "PERMEATE (Material Install Pipa Permeate SS316)", "order": 3, "is_labor": False},
    {"code": "04_INSTALASI_DISTRIBUSI", "name": "Material Instalasi Pompa Distribusi, UV & Dosing Chlorine", "order": 4, "is_labor": False},
    {"code": "05_MATERIAL_PPR_HPP", "name": "Material PPR & Victaulic (Install HPP & Housing)", "order": 5, "is_labor": False},
    {"code": "06_PRODUCT_TANK", "name": "Product Tank & Floating Switch", "order": 6, "is_labor": False},
    {"code": "07_KABEL_PANEL", "name": "Kabel, Panel Kontrol PLC Siemens & VFD", "order": 7, "is_labor": False},
    {"code": "08_HOUSING_CARTRIDGE", "name": "Housing & Cartridge Filter", "order": 8, "is_labor": False},
    {"code": "09_MEMBRANE_HOUSING", "name": "Membrane & Housing Membrane RO", "order": 9, "is_labor": False},
    {"code": "10_POMPA_MOTOR", "name": "Pompa & Motor Pompa (Feed, HPP, Distribution)", "order": 10, "is_labor": False},
    {"code": "11_FRP_MEDIA", "name": "FRP Tank, Automatic Valve & Media Filter", "order": 11, "is_labor": False},
    {"code": "12_CHEMICAL_DOSING", "name": "Chemical Dosing System (Antiscalant / Chlorine / Remineral)", "order": 12, "is_labor": False},
    {"code": "13_CIP_SYSTEM", "name": "CIP System (Cleaning-In-Place)", "order": 13, "is_labor": False},
    {"code": "14_UV_STERILIZER", "name": "UV Sterilizer & AVR Stabilizer", "order": 14, "is_labor": False},
    {"code": "15_INSTRUMENT_VALVE", "name": "Instrument, Motorized Valve, Pressure Gauge & Flow Meter", "order": 15, "is_labor": False},
    {"code": "16_CAT_OZONE_LAIN_LABOR", "name": "Cat Jotun, Biaya Lain-lain, Ozone Generator & Tenaga Kerja", "order": 16, "is_labor": True},
]

CATEGORY_NAME_MAP = {c["code"]: c["name"] for c in CATEGORY_BLOCKS}
CATEGORY_ORDER_MAP = {c["code"]: c["order"] for c in CATEGORY_BLOCKS}

DEFAULT_ACTIVE_MODULES = {
    "sand_filter": False,
    "manganese_filter": False,
    "h2s_aeration": False,
    "coagulant_dosing": False,
    "oxidant_dosing": False,
    "carbon_filter": True,
    "sbs_dechlorination": False,
    "softener_filter": False,
    "uf_system": False,
    "cartridge_filter": True,
    "antiscalant_dosing": True,
    "chlorine_dosing_pre": False,
    "ro_skid": True,
    "cip_system": True,
    "ozone_generator": False,
    "product_tank": True,
    "distribution_pump": False,
    "uv_sterilizer": False,
    "post_chlorine_dosing": False,
    "remineral_dosing": False,
    "pressure_tank": False,
}

DEFAULT_CLIENT_RESPONSIBILITIES = [
    "Provision of area safe from rain and direct sunlight as well as appropriate flooring foundation for RO unit.",
    "Provision of Raw water tank and appropriate piping connection points for System Inlet and Outlet area.",
    "Provision of Drainage route and/or piping.",
    "Provision of Stable Electricity including Incoming Power Cable according to power required to the Control Panel.",
    "Provision of Civil Infrastructure required for the RO unit.",
    "Provision of Sufficient Water Flow required according to RO Design parameters.",
    "Provision of Consumables such as Cartridge Filters and Consumables according to SOP, restocking and replacing routinely.",
    "Provision of air circulation to ensure that area temperature does not exceed 30 degrees Celsius.",
]
