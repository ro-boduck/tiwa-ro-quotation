"""Ingest DuPont FilmTec™ RO Technical Manual & BW30 PRO-400 PDS into structured RAG JSON index.

Usage:
    py -3.11 scripts/ingest_filmtec_rag.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pymupdf

BACKEND_DIR = Path(__file__).resolve().parents[1]
OUTPUT_INDEX_PATH = BACKEND_DIR / "assets" / "knowledge" / "filmtec_rag_index.json"

DEFAULT_SOURCES = [
    {
        "path": Path(r"C:\Users\Maliqy IT\Downloads\RO-NF-FilmTec-Manual-45-D01504-en (5).pdf"),
        "doc_id": "45-D01504-en",
        "doc_title": "FilmTec™ Reverse Osmosis Membranes Technical Manual (Form No. 45-D01504-en, Rev. 17)",
        "form_no": "45-D01504-en",
        "revision": "Rev. 17 (Oct 2024)",
        "skip_pages": {1, 2, 3, 4, 5, 6, 7, 8, 9},  # Cover & multi-page Table of Contents
    },
    {
        "path": Path(r"C:\Users\Maliqy IT\Downloads\RO-FilmTec-BW30-PRO-400-PDS-45-D03742-en (2).pdf"),
        "doc_id": "45-D03742-en",
        "doc_title": "FilmTec™ BW30 PRO-400 Element Product Data Sheet (Form No. 45-D03742-en, Rev. 4)",
        "form_no": "45-D03742-en",
        "revision": "Rev. 4 (Nov 2024)",
        "skip_pages": set(),
    },
]

BOILERPLATE_LINE_PATTERNS = [
    re.compile(r"^Page\s+\d+\s+of\s+\d+\s*$", re.I),
    re.compile(r"^Form\s+No\.\s+45-D\d+-en.*$", re.I),
    re.compile(r"^(?:October|November)\s+2024\s*$", re.I),
    re.compile(r"^FilmTec[™]?\s+Reverse\s+Osmosis\s+Membranes\s*$", re.I),
    re.compile(r"^Technical\s+Manual\s*$", re.I),
    re.compile(r"^DuPont[™]?,\s+the\s+DuPont\s+Oval\s+Logo", re.I),
    re.compile(r"^All\s+information\s+set\s+forth\s+herein\s+is\s+for\s+informational", re.I),
    re.compile(r"^NO\s+WARRANTIES\s+ARE\s+GIVEN", re.I),
]

SECTION_HEADING_RE = re.compile(r"^(\d+(?:\.\d+){0,3})\s+([A-Z][^\n]{2,110})$")


def _clean_page_text(raw_text: str) -> str:
    """Remove repetitive DuPont header/footer noise while preserving tables and numbers."""
    lines: list[str] = []
    for line in raw_text.splitlines():
        stripped = re.sub(r"[ \t]+", " ", line).strip()
        if not stripped:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if any(p.match(stripped) for p in BOILERPLATE_LINE_PATTERNS):
            continue
        # Stop before legal boilerplate paragraph on PDS page 2
        if stripped.startswith("Have a question? Contact us at:") or stripped.startswith("All information set forth herein is for informational purposes only"):
            break
        lines.append(stripped)
    text = "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _chunk_text_segments(
    text: str,
    target_chars: int = 850,
    max_chars: int = 1150,
    overlap_chars: int = 140,
) -> list[str]:
    """Split normalized section text cleanly on paragraph/line boundaries with overlap."""
    if len(text) <= max_chars:
        return [text] if text.strip() else []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) <= 1:
        paragraphs = [ln.strip() for ln in text.splitlines() if ln.strip()]

    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        # Handle very long single paragraph by splitting sentences
        if len(para) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            sentences = re.split(r"(?<=[.!?])\s+", para)
            buf = ""
            for sent in sentences:
                if buf and len(buf) + len(sent) + 1 > max_chars:
                    chunks.append(buf.strip())
                    tail = buf[-overlap_chars:].strip()
                    buf = f"{tail} {sent}".strip() if tail else sent
                else:
                    buf = f"{buf} {sent}".strip() if buf else sent
            if buf:
                current = buf
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= target_chars:
            current = candidate
        elif len(candidate) <= max_chars and len(current) < target_chars * 0.65:
            current = candidate
        else:
            if current:
                chunks.append(current.strip())
                tail = current[-overlap_chars:].strip()
                # Keep whole words in overlap
                if " " in tail and len(tail) == overlap_chars:
                    tail = tail.split(" ", 1)[1]
                current = f"{tail}\n{para}".strip() if tail else para
            else:
                current = para

    if current.strip():
        chunks.append(current.strip())
    return chunks


def _extract_bw30_pds_chunks(doc: pymupdf.Document, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Produce high-precision structured chunks from BW30 PRO-400 Product Data Sheet."""
    p1 = _clean_page_text(doc[0].get_text("text"))
    p2 = _clean_page_text(doc[1].get_text("text"))

    # Structured canonical summary blocks + full cleaned page text so exact table rows stay intact
    sections = [
        (
            1,
            "Product Overview & Typical Properties",
            "FilmTec™ BW30 PRO-400 Element",
            (
                "FilmTec™ BW30 PRO-400 Element (Form No. 45-D03742-en, Rev. 4, November 2024) — "
                "High Rejection and High Performance Industry-Standard Brackish Water Reverse Osmosis Membrane Element.\n"
                "Typical Properties (2,000 ppm NaCl, 225 psi / 15.5 bar, 77°F / 25°C, pH 8, 15% recovery):\n"
                "- Active Area: 400 ft2 (37 m2)\n"
                "- Feed Spacer Thickness: 28 mil\n"
                "- Permeate Flow Rate: 11,000 gpd (42 m3/d) (individual element flow will be no more than 15% below stated value)\n"
                "- Stabilized Salt Rejection: 99.6%\n"
                "- Minimum Salt Rejection: 99.4%\n"
                "Key Applications: Demineralization for Power Generation, Steel & Metal, Chemical & Petrochemical, Municipal water purification.\n\n"
                "Raw PDS Excerpt:\n" + p1
            ),
        ),
        (
            1,
            "Element Dimensions & Spare Parts",
            "FilmTec™ BW30 PRO-400 Dimensions",
            (
                "FilmTec™ BW30 PRO-400 Element Physical Dimensions & Interconnector Spare Parts:\n"
                "- Length (A): 40.0 inches (1,016 mm)\n"
                "- Outer Diameter (B): 7.9 inches (201 mm) — standard 8-inch nominal RO vessel element\n"
                "- Permeate Tube Inner Diameter (C): 1.125 inches ID (29 mm)\n"
                "- Construction: U-Cup Brine Seal, Fiberglass Outer Wrap, End Cap\n"
                "- Coupler Part Number: 313198 (supplied with each element)\n"
                "- O-Rings: Two 3-912 EPR O-rings per coupler (Part Number 151705)"
            ),
        ),
        (
            2,
            "Suggested Operating Conditions & Limiting Guidelines",
            "BW30 PRO-400 Operating Limits",
            (
                "Suggested Operating Conditions for FilmTec™ BW30 PRO-400 Element (Polyamide Thin-Film Composite):\n"
                "- Maximum Operating Temperature: 113°F (45°C); maximum 95°F (35°C) for continuous operation above pH 10\n"
                "- Maximum Operating Pressure: 600 psi (41 bar)\n"
                "- Maximum Pressure Drop per Element: 15 psi (1.0 bar)\n"
                "- Maximum Pressure Drop per Pressure Vessel (minimum 4 elements): 50 psi (3.5 bar)\n"
                "- pH Range Continuous Operation: 2 - 11\n"
                "- pH Range Short-Term Cleaning (30 min., Form 45-D01696-en): 1 - 13\n"
                "- Maximum Feed Flow (Form 45-D01695-en): 75 gpm (17 m3/h)\n"
                "- Maximum Feed Silt Density Index (SDI): SDI 5\n"
                "- Free Chlorine Tolerance: < 0.1 ppm (oxidation damage not covered under warranty; dechlorinate feedwater per Form 45-D01569-en)\n"
                "- General Practices: Keep moist after initial wetting; discard first-hour permeate; immerse in preservative during prolonged shutdowns; avoid static permeate backpressure.\n\n"
                "Raw Operating Conditions Text:\n" + p2
            ),
        ),
    ]

    out: list[dict[str, Any]] = []
    for idx, (page_num, sec_title, chapter, content) in enumerate(sections, start=1):
        out.append(
            {
                "id": f"{meta['doc_id']}-p{page_num}-{idx}",
                "doc_id": meta["doc_id"],
                "doc_title": meta["doc_title"],
                "form_no": meta["form_no"],
                "revision": meta["revision"],
                "page_num": page_num,
                "chapter": chapter,
                "section": sec_title,
                "content": content.strip(),
            }
        )
    return out


def parse_pdf_to_chunks(
    pdf_path: Path,
    *,
    doc_id: str,
    doc_title: str,
    form_no: str = "",
    revision: str = "",
    skip_pages: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Parse any technical PDF using bookmarks + section headings into RAG chunks."""
    doc = pymupdf.open(pdf_path)
    meta = {
        "doc_id": doc_id,
        "doc_title": doc_title,
        "form_no": form_no or doc_id,
        "revision": revision,
    }
    try:
        if doc_id == "45-D03742-en" and len(doc) == 2:
            return _extract_bw30_pds_chunks(doc, meta)

        toc = doc.get_toc() or []
        # Map 1-based page -> active TOC chapter & headings
        page_chapters: dict[int, str] = {}
        page_sections: dict[int, str] = {}
        active_chapter = doc_title
        active_section = doc_title

        toc_by_page: dict[int, list[tuple[int, str]]] = {}
        for level, title, pno in toc:
            toc_by_page.setdefault(pno, []).append((level, title.strip()))

        for pno in range(1, len(doc) + 1):
            for level, title in toc_by_page.get(pno, []):
                if level == 1:
                    active_chapter = title
                    active_section = title
                else:
                    active_section = title
            page_chapters[pno] = active_chapter
            page_sections[pno] = active_section

        chunks: list[dict[str, Any]] = []
        skip_set = skip_pages or set()
        chunk_seq = 0

        for pno in range(1, len(doc) + 1):
            if pno in skip_set:
                continue
            raw = doc[pno - 1].get_text("text")
            cleaned = _clean_page_text(raw)
            if len(cleaned) < 40:
                continue

            # Split page on inline numbered headings if multiple subsections start on same page
            subblocks: list[tuple[str, str]] = []
            current_heading = page_sections.get(pno, doc_title)
            current_lines: list[str] = []

            for line in cleaned.splitlines():
                m = SECTION_HEADING_RE.match(line)
                if m and len(current_lines) >= 3:
                    subblocks.append((current_heading, "\n".join(current_lines).strip()))
                    current_heading = f"{m.group(1)} {m.group(2)}"
                    current_lines = [line]
                else:
                    if m and not current_lines:
                        current_heading = f"{m.group(1)} {m.group(2)}"
                    current_lines.append(line)

            if current_lines:
                subblocks.append((current_heading, "\n".join(current_lines).strip()))

            chapter = page_chapters.get(pno, doc_title)
            for heading, block_text in subblocks:
                if len(block_text) < 40:
                    continue
                for piece in _chunk_text_segments(block_text):
                    chunk_seq += 1
                    chunks.append(
                        {
                            "id": f"{doc_id}-p{pno}-{chunk_seq}",
                            "doc_id": doc_id,
                            "doc_title": doc_title,
                            "form_no": form_no or doc_id,
                            "revision": revision,
                            "page_num": pno,
                            "chapter": chapter,
                            "section": heading,
                            "content": piece,
                        }
                    )
        return chunks
    finally:
        doc.close()


def main() -> int:
    all_chunks: list[dict[str, Any]] = []
    documents_meta: list[dict[str, Any]] = []

    for src in DEFAULT_SOURCES:
        pdf_path = src["path"]
        if not pdf_path.exists():
            print(f"[WARN] Source PDF not found: {pdf_path}", file=sys.stderr)
            continue
        doc = pymupdf.open(pdf_path)
        total_pages = len(doc)
        doc.close()

        chunks = parse_pdf_to_chunks(
            pdf_path,
            doc_id=src["doc_id"],
            doc_title=src["doc_title"],
            form_no=src["form_no"],
            revision=src["revision"],
            skip_pages=src["skip_pages"],
        )
        all_chunks.extend(chunks)
        documents_meta.append(
            {
                "doc_id": src["doc_id"],
                "doc_title": src["doc_title"],
                "form_no": src["form_no"],
                "revision": src["revision"],
                "total_pages": total_pages,
                "chunk_count": len(chunks),
            }
        )
        print(f"Indexed {src['doc_title']}: {total_pages} pages -> {len(chunks)} chunks")

    OUTPUT_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "documents": documents_meta,
        "chunks": all_chunks,
    }
    OUTPUT_INDEX_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    size_kb = OUTPUT_INDEX_PATH.stat().st_size / 1024.0
    print(f"Saved RAG index to {OUTPUT_INDEX_PATH} ({len(all_chunks)} chunks, {size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
