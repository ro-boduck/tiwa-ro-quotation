"""Deterministic engineering name normalization for TiWA Master Catalog items."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.models import MasterItem

# Exact word/token replacements for common typos, lowercase abbreviations, and Indonesian/English casing
TOKEN_CANONICAL_MAP: dict[str, str] = {
    "sapot": "Support",
    "niple": "Nipple",
    "dable": "Double",
    "reduser": "Reducer",
    "motorize": "Motorized",
    "variabel": "Variable",
    "kontroller": "Controller",
    "accesories": "Accessories",
    "accessories": "Accessories",
    "tinner": "Thinner",
    "ventury": "Venturi",
    "installasi": "Instalasi",
    "alternatif": "Alternatif",
    "indikator": "Indikator",
    "breakers": "Breaker",
    "breaker": "Breaker",
    "tanks": "Tank",
    "global": "Global",
    "pipa": "Pipa",
    "fitting": "Fitting",
    "valve": "Valve",
    "ball": "Ball",
    "check": "Check",
    "spring": "Spring",
    "needle": "Needle",
    "butterfly": "Butterfly",
    "globe": "Globe",
    "watermur": "Watermur",
    "elbow": "Elbow",
    "tee": "Tee",
    "reducer": "Reducer",
    "double": "Double",
    "nipple": "Nipple",
    "socket": "Socket",
    "flange": "Flange",
    "plug": "Plug",
    "cap": "Cap",
    "dop": "Dop",
    "pompa": "Pompa",
    "tangki": "Tangki",
    "panel": "Panel",
    "kabel": "Kabel",
    "baut": "Baut",
    "mur": "Mur",
    "lem": "Lem",
    "seal": "Seal",
    "tape": "Tape",
    "selang": "Selang",
    "support": "Support",
    "cat": "Cat",
    "biaya": "Biaya",
    "ongkir": "Ongkir",
    "packing": "Packing",
    "peti": "Peti",
    "kayu": "Kayu",
    "kartridge": "Cartridge",
    "cartridge": "Cartridge",
    "housing": "Housing",
    "membrane": "Membrane",
    "membran": "Membrane",
    "pressure": "Pressure",
    "switch": "Switch",
    "gauge": "Gauge",
    "flow": "Flow",
    "meter": "Meter",
    "sensor": "Sensor",
    "dosing": "Dosing",
    "tank": "Tank",
    "pump": "Pump",
    "filter": "Filter",
    "strainer": "Strainer",
    "manual": "Manual",
    "automatic": "Automatic",
    "auto": "Auto",
    "floating": "Floating",
    "drat": "Drat",
    "dalam": "Dalam",
    "luar": "Luar",
    "lurus": "Lurus",
    "biasa": "Biasa",
    "tusen": "Tusen",
    "klep": "Klep",
    "siku": "Siku",
    "hollow": "Hollow",
    "material": "Material",
    "kerja": "Kerja",
    "finishing": "Finishing",
    "bubut": "Bubut",
    "grooving": "Grooving",
    "stabilizer": "Stabilizer",
    "stabiliser": "Stabilizer",
    "generator": "Generator",
    "ozone": "Ozone",
    "chlorine": "Chlorine",
    "antiscalant": "Antiscalant",
    "carbon": "Carbon",
    "activated": "Activated",
    "silica": "Silica",
    "sand": "Sand",
    "manganese": "Manganese",
    "resin": "Resin",
    "kation": "Kation",
    "anion": "Anion",
    "softener": "Softener",
    "brine": "Brine",
    "cadangan": "Cadangan",
    "termasuk": "Termasuk",
    "distribusi": "Distribusi",
    "jalur": "Jalur",
    "jalannya": "Jalannya",
    "pekerjaan": "Pekerjaan",
    "instalasi": "Instalasi",
    "lapangan": "Lapangan",
    "workshop": "Workshop",
    "kontaktor": "Kontaktor",
    "relay": "Relay",
    "kontrol": "Kontrol",
    "breaker": "Breaker",
    "circuit": "Circuit",
    "lubang": "Lubang",
    "tebal": "Tebal",
    "top": "Top",
    "coat": "Coat",
    "primer": "Primer",
    "box": "Box",
    "set": "Set",
    "lot": "Lot",
    "unit": "Unit",
    "inch": "inch",
    "element": "Element",
    "psi": "Psi",
    "bar": "Bar",
    "head": "Head",
    "cap.": "Cap.",
    "incl": "incl",
    "toped": "Marketplace",
    "onda": "Onda",
    "danfoss": "Danfoss",
    "wika": "WIKA",
    "prominent": "ProMinent",
    "haycarb": "Haycarb",
    "runxin": "RUNXIN",
    "pureline": "Pureline",
    "filmtec": "FilmTec",
    "dupont": "DuPont",
    "rucika": "Rucika",
    "siemens": "Siemens",
    "matsuyama": "Matsuyama",
    "jotamastic": "Jotamastic",
    "hardtop": "Hardtop",
}

UPPERCASE_ACRONYMS = {
    "SS",
    "SS304",
    "SS316",
    "PVC",
    "UPVC",
    "PPR",
    "FRP",
    "SDL",
    "SDD",
    "AW",
    "PLC",
    "VFD",
    "CIP",
    "HPP",
    "RO",
    "UV",
    "AVR",
    "BWRO",
    "SWRO",
    "GPD",
    "GPM",
    "DN",
    "OD",
    "UNP",
    "T&B",
    "ORP",
    "PH",
    "SDI",
    "TDS",
    "KVA",
    "AC",
    "DC",
    "JIS",
    "PTFE",
    "EPDM",
    "KDK",
    "PE",
    "RAL",
    "MCB",
    "NYYHY",
    "LZS",
    "KEI",
    "TH",
    "WIKA",
    "RUNXIN",
    "CHLF",
    "CDMF",
    "CDLF",
    "KPI",
    "KP1",
    "KP5",
    "LOGO!",
    "PBV",
    "Q911F-16P",
    "Q971F-16Q",
    "D371X-10Q",
    "BW30",
    "SW30",
    "C100E",
}

LOWERCASE_CONNECTORS = {"dan", "untuk", "dari", "ke", "di", "dengan", "dll", "with", "for", "of", "and"}


def normalize_catalog_item_name(raw_name: str) -> str:
    """Normalize component naming (casing, spacing, typos, units, embedded prices/gossip) cleanly."""
    s = (raw_name or "").strip()
    if not s:
        return ""

    # 1. Collapse newlines/tabs and fix Unicode fraction/diameter clutter
    s = re.sub(r"[\r\n\t]+", " ", s)
    s = re.sub(r"(\d)\s*½", r"\1 1/2", s)
    s = re.sub(r"(\d)\s*¼", r"\1 1/4", s)
    s = re.sub(r"(\d)\s*¾", r"\1 3/4", s)
    s = s.replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4")
    s = re.sub(r"\s*[ΦØø]\s*", " ", s)

    # 2. Strip embedded price literals & internal purchasing chatter while keeping specs
    s = re.sub(r"\s*[-:]?\s*\bRp\.?\s*[\d.,]+\s*(?:jt|juta|rb|ribu)?\.?", "", s, flags=re.I)
    s = re.sub(r"\s*:\s*[\d.,]+\s*/\s*(?:liter|pcs|kg|unit|btg)\b", "", s, flags=re.I)
    s = re.sub(r"\(\s*STOCK\s+GUDANG\s+KANTOR\s*\)", "", s, flags=re.I)
    s = re.sub(
        r"\(\s*ESTIMASI\s+HARGA\s+BARANG\s+IMPOR\s*\)\s*(?:ALIBABA\s+BY\s+DARREL)?\s*\[?\s*ESTIMASI\s+HARGA\s+([^\]]+)\]?",
        r"(Impor \1)",
        s,
        flags=re.I,
    )
    s = re.sub(r"\(\s*DIATAS\s+KAPASITAS\s+MITRA\s+PRODIN[^)]*\)", "", s, flags=re.I)
    s = re.sub(
        r"\(\s*Ganti\s+dengan\s+custom\s+floating\s+menggunakan\s+as\s+SS\s*316\s*\)",
        "(Custom As SS316)",
        s,
        flags=re.I,
    )
    s = re.sub(r"\bAda\s+VP\s+950\s+Bu\b", "UV Viqua/Pro VP 950", s, flags=re.I)

    # 3. Compound phrases & material normalization before tokenization
    s = re.sub(r"\bss\s*316\b", "SS316", s, flags=re.I)
    s = re.sub(r"\bss\s*304\b", "SS304", s, flags=re.I)
    s = re.sub(r"\bdable\s+niple\b|\bdouble\s+niple\b", "Double Nipple", s, flags=re.I)
    s = re.sub(r"\banti\s+scalant\b", "Antiscalant", s, flags=re.I)
    s = re.sub(r"\bpvc\s+aw\b", "PVC AW", s, flags=re.I)
    s = re.sub(r"\bu\s*[-]?\s*bolt\b", "U-Bolt", s, flags=re.I)
    s = re.sub(r"m3\s*/\s*(?:jam|hour|hr|h)\b", "m3/h", s, flags=re.I)
    s = re.sub(r"(\d)\s*m3/h\b", r"\1 m3/h", s, flags=re.I)
    s = re.sub(r"(\d+(?:[.,]\d+)?)\s*kw\b", r"\1 kW", s, flags=re.I)
    s = re.sub(r"(\d+(?:[.,]\d+)?)\s*kva\b", r"\1 kVA", s, flags=re.I)
    s = re.sub(r"(\d+(?:[.,]\d+)?)\s*lt(?:/set)?\b", lambda m: m.group(0).replace("lt", "L"), s, flags=re.I)
    s = re.sub(r"\bPN\s*(\d+)\b", r"PN\1", s, flags=re.I)
    s = re.sub(r"\bsch\.?\s*(\d+)\b", r"Sch. \1", s, flags=re.I)
    s = re.sub(r"\bcap\.?\s*(\d)", r"Cap. \1", s, flags=re.I)
    s = re.sub(r"\bTH\s*/\s*KEI\b", "TH/KEI", s, flags=re.I)
    s = re.sub(r"@\s*1\s*lot\b", "@ 1 lot", s, flags=re.I)
    s = re.sub(r"\s+x(\d)", r" x \1", s)
    s = re.sub(r"(\d(?:/\d+)?)x\s+(\d)", r"\1 x \2", s)
    s = re.sub(r"\(\s*TEE\s+LURUS\s+BIASA\s*\)", "(Tee Lurus)", s, flags=re.I)
    s = re.sub(r"(\d)\s*,\s*(\d+\"?)", r"\1.\2", s)

    # Tidy separators like "  :  " -> " - ", " ; " -> " - ", commas, quotes
    s = re.sub(r"\s*;\s*", " - ", s)
    s = re.sub(r"\s+:\s+", " - ", s)
    s = re.sub(r"(\w):\s*", lambda m: f"{m.group(1)}: " if m.group(1) else ": ", s)
    s = re.sub(r"\s*-\s*ALTERNATIF\b", " - Alternatif", s, flags=re.I)
    s = re.sub(r"\s+ALTERNATIF\b", " - Alternatif", s, flags=re.I)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r'(\d)\s+"', r'\1"', s)
    s = re.sub(r"\s*,\s*$", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ,;:-")

    # 4. Token-level capitalization / typo / acronym pass
    words = s.split(" ")
    alpha_words = [re.sub(r"[^A-Za-z]", "", w) for w in words]
    alpha_words = [w for w in alpha_words if len(w) >= 4]
    shouting_phrase = bool(alpha_words) and (
        sum(1 for w in alpha_words if w.isupper()) / len(alpha_words) >= 0.45
    )

    out_words: list[str] = []
    for idx, tok in enumerate(words):
        # Handle optional leading/trailing brackets around a word
        m = re.match(r"^([(\[\"]*)(.+?)([)\]\.,\":;]*)$", tok)
        if not m:
            out_words.append(tok)
            continue
        lead, core, trail = m.groups()
        low = core.lower()

        if core == "uPVC":
            repl = "uPVC"
        elif low in TOKEN_CANONICAL_MAP:
            repl = TOKEN_CANONICAL_MAP[low]
        elif core.upper() in UPPERCASE_ACRONYMS:
            repl = core.upper()
            if repl == "PSI":
                repl = "Psi"
        elif low == "pp-r":
            repl = "PP-R"
        elif idx > 0 and low in LOWERCASE_CONNECTORS and not lead:
            repl = low
        elif shouting_phrase and core.isupper() and len(core) >= 4 and core.isalpha():
            repl = core.capitalize()
        elif core.islower() and len(core) >= 2 and core.isalpha() and low not in ("cm", "mm", "kg", "gpd", "gpm", "bar", "pcs", "lot", "set", "unit", "bag", "x"):
            repl = core.capitalize() if low not in LOWERCASE_CONNECTORS or idx == 0 else low
        else:
            repl = core

        out_words.append(f"{lead}{repl}{trail}")

    cleaned = " ".join(out_words)
    cleaned = re.sub(r"\.\.+", ".", cleaned)
    cleaned = re.sub(r"\bPacking Size\b", "Packing", cleaned, flags=re.I)
    cleaned = re.sub(r"\bPP-R\b", "PP-R", cleaned)
    cleaned = re.sub(r"\s+,", ",", cleaned)
    cleaned = re.sub(r"\s+-\s+-\s+", " - ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;:-")
    return cleaned[:400]


_POLLUTED_ALIAS_RE = re.compile(
    r"(?:dable\b|niple\b|reduser\b|sapot\b|motorize\b|tinner\b|ventury\b|variabel\b|kontroller\b|accesories\b|installasi\b|rp\.|stock\s+gudang|alibaba|darrel|mitra\s+prodin|m3/jam|m3/hour|lt/set|½|¼|¾|Φ|Ø|breakers\b|\(toped\)|union\s+toped)",
    re.I,
)


def _clean_aliases_for_item(aliases: list[str] | None, canonical_name: str) -> list[str]:
    """Drop typo aliases, redundant typo-replacement tags, and old-name copies from aliases_json."""
    if not aliases:
        return []
    cleaned: list[str] = []
    canonical_low = canonical_name.strip().lower()
    for raw in aliases:
        a = str(raw).strip()
        if not a:
            continue
        if _POLLUTED_ALIAS_RE.search(a):
            continue
        al = a.lower()
        if al == canonical_low or normalize_catalog_item_name(a).lower() == canonical_low:
            continue
        if canonical_low.startswith(al) and al in ("double nipple", "motorized ball valve"):
            continue
        if a not in cleaned:
            cleaned.append(a)
    return cleaned[:15]


def normalize_catalog_database(
    db: Session,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Normalize standard_name across all MasterItem rows without polluting aliases_json with typos/old names."""
    items = db.query(MasterItem).order_by(MasterItem.id).all()
    changes: list[dict[str, Any]] = []

    for it in items:
        old_name = it.standard_name or ""
        new_name = normalize_catalog_item_name(old_name)
        old_aliases = list(it.aliases_json or [])
        new_aliases = _clean_aliases_for_item(old_aliases, new_name or old_name)

        name_changed = bool(new_name and new_name != old_name)
        aliases_changed = new_aliases != old_aliases
        if not name_changed and not aliases_changed:
            continue

        changes.append(
            {
                "id": it.id,
                "sku_code": it.sku_code,
                "before": old_name,
                "after": new_name if name_changed else old_name,
                "aliases_before": len(old_aliases),
                "aliases_after": len(new_aliases),
            }
        )
        if not dry_run:
            if name_changed:
                it.standard_name = new_name
            if aliases_changed:
                it.aliases_json = new_aliases

    if not dry_run and changes:
        db.flush()

    return {
        "total_scanned": len(items),
        "changed_count": len(changes),
        "dry_run": dry_run,
        "changes": changes,
    }
