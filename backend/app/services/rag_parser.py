"""Table-aware PDF parser for DuPont FilmTec™ RAG v2 using PyMuPDF + pymupdf4llm."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import pymupdf
import pymupdf4llm

from app.services.rag_db import (
    compute_content_hash,
    detect_has_table,
    extract_membrane_models,
    extract_part_numbers,
)

BOILERPLATE_LINE_PATTERNS = [
    re.compile(r"^Page\s+\d+\s+of\s+\d+\s*$", re.I),
    re.compile(r"^Form\s+No\.\s+45-D\d+-en.*$", re.I),
    re.compile(
        r"^(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d{2}\s*$",
        re.I,
    ),
    re.compile(r"^FilmTec[™]?\s+Reverse\s+Osmosis\s+Membranes\s*$", re.I),
    re.compile(r"^Technical\s+Manual\s*$", re.I),
    re.compile(r"^DuPont[™]?\s*,\s*the\s+DuPont\s+Oval\s+Logo", re.I),
    re.compile(r"^All\s+information\s+set\s+forth\s+herein\s+is\s+for\s+informational", re.I),
    re.compile(r"^NO\s+WARRANTIES\s+ARE\s+GIVEN", re.I),
    re.compile(r"^©\s*20\d{2}\s+DuPont\.", re.I),
]

_STOP_TAIL_PREFIXES = (
    "Have a question? Contact us at:",
    "All information set forth herein is for informational purposes only",
)

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_SECTION_HEADING_RE = re.compile(r"^(\d+(?:\.\d+){0,3})\s+([A-Z][^\n]{2,110})$")
_MD_PIPE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_MD_SEP_CELL_RE = re.compile(r"^:?-{1,}:?$")
_HTML_INLINE_TAG_RE = re.compile(r"</?(?:sup|sub|u)>", re.I)
_PICTURE_COMMENT_RE = re.compile(r"<!--\s*(?:Start|End)\s+of\s+picture\s+text\s*-->", re.I)
_BR_TAG_RE = re.compile(r"<br\s*/?>", re.I)


def _strip_md_decorators(text: str) -> str:
    """Strip inline Markdown emphasis markers for heading/boilerplate matching."""
    cleaned = re.sub(r"[*_`]+", "", text)
    return re.sub(r"[ \t]+", " ", cleaned).strip()


def _is_pipe_row(line: str) -> bool:
    return bool(_MD_PIPE_ROW_RE.match(line))


def _is_table_separator(line: str) -> bool:
    if not _is_pipe_row(line):
        return False
    stripped = line.strip()
    inner = stripped[1:-1] if len(stripped) >= 2 else ""
    cells = [c.strip() for c in inner.split("|")]
    has_sep_cell = any(bool(_MD_SEP_CELL_RE.match(c)) for c in cells)
    return bool(cells) and has_sep_cell and all(
        c == "" or bool(_MD_SEP_CELL_RE.match(c)) for c in cells
    )


def clean_markdown_page(raw_markdown: str) -> str:
    """Remove repetitive DuPont header/footer/legal boilerplate while keeping tables."""
    if not raw_markdown:
        return ""

    normalized = _PICTURE_COMMENT_RE.sub("", raw_markdown)
    normalized = _HTML_INLINE_TAG_RE.sub("", normalized)

    expanded_lines: list[str] = []
    for raw_line in normalized.splitlines():
        if _is_pipe_row(raw_line):
            expanded_lines.append(raw_line.strip())
        elif _BR_TAG_RE.search(raw_line):
            for part in _BR_TAG_RE.split(raw_line):
                expanded_lines.append(part.strip())
        else:
            expanded_lines.append(raw_line)

    out_lines: list[str] = []
    for line in expanded_lines:
        is_table = _is_pipe_row(line)
        plain = _strip_md_decorators(line)
        if not plain:
            if out_lines and out_lines[-1] != "":
                out_lines.append("")
            continue

        stop_cut: int | None = None
        plain_lower = plain.lower()
        for prefix in _STOP_TAIL_PREFIXES:
            pos = plain_lower.find(prefix.lower())
            if pos != -1:
                stop_cut = pos if stop_cut is None else min(stop_cut, pos)
        if stop_cut is not None:
            if stop_cut > 0:
                prefix_text = plain[:stop_cut].strip()
                if prefix_text:
                    out_lines.append(prefix_text)
            break
        if any(pattern.match(plain) for pattern in BOILERPLATE_LINE_PATTERNS):
            continue

        if is_table:
            out_lines.append(line.strip())
        else:
            out_lines.append(re.sub(r"[ \t]+", " ", line).strip())

    text = "\n".join(out_lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def split_markdown_table(
    table_lines: list[str],
    *,
    max_chars: int = 1150,
) -> list[str]:
    """Split a large Markdown table row-by-row while repeating header + separator."""
    cleaned_rows = [ln.strip() for ln in table_lines if _is_pipe_row(ln)]
    if not cleaned_rows:
        return []

    full_table = "\n".join(cleaned_rows)
    if len(full_table) <= max_chars:
        return [full_table]

    sep_idx: int | None = None
    for idx, row in enumerate(cleaned_rows[:4]):
        if _is_table_separator(row):
            sep_idx = idx
            break

    if sep_idx is not None and sep_idx >= 1:
        header_lines = cleaned_rows[: sep_idx + 1]
        body_rows = cleaned_rows[sep_idx + 1 :]
    else:
        header_lines = cleaned_rows[:1]
        body_rows = cleaned_rows[1:]

    if not body_rows:
        return ["\n".join(header_lines)]

    header_block = "\n".join(header_lines)
    chunks: list[str] = []
    cur_lines = list(header_lines)
    cur_len = len(header_block)

    for row in body_rows:
        projected_len = cur_len + 1 + len(row)
        if len(cur_lines) > len(header_lines) and projected_len > max_chars:
            chunks.append("\n".join(cur_lines))
            cur_lines = list(header_lines) + [row]
            cur_len = len(header_block) + 1 + len(row)
        else:
            cur_lines.append(row)
            cur_len = projected_len

    if len(cur_lines) > len(header_lines):
        chunks.append("\n".join(cur_lines))

    return chunks


def _chunk_prose_segments(
    text: str,
    target_chars: int = 850,
    max_chars: int = 1150,
    overlap_chars: int = 140,
) -> list[str]:
    """Split normalized prose text cleanly on paragraph/sentence boundaries with overlap."""
    stripped = text.strip()
    if not stripped:
        return []
    if len(stripped) <= max_chars:
        return [stripped]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", stripped) if p.strip()]
    if len(paragraphs) <= 1:
        paragraphs = [ln.strip() for ln in stripped.splitlines() if ln.strip()]

    chunks: list[str] = []
    current = ""
    for para in paragraphs:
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
                raw_tail = current[-overlap_chars:]
                m_ws = re.search(r"\s+(\S.*)", raw_tail, re.S)
                tail = m_ws.group(1).strip() if m_ws else raw_tail.strip()
                current = f"{tail}\n{para}".strip() if tail else para
            else:
                current = para

    if current.strip():
        chunks.append(current.strip())
    return chunks


def _partition_prose_and_tables(block_text: str) -> list[tuple[str, list[str]]]:
    """Partition a markdown block into ordered ('prose'|'table', lines) segments."""
    segments: list[tuple[str, list[str]]] = []
    cur_kind: str | None = None
    cur_lines: list[str] = []

    for line in block_text.splitlines():
        kind = "table" if _is_pipe_row(line) else "prose"
        if kind != cur_kind and cur_lines:
            segments.append((cur_kind or "prose", cur_lines))
            cur_lines = []
        cur_kind = kind
        cur_lines.append(line)

    if cur_lines and cur_kind is not None:
        segments.append((cur_kind, cur_lines))
    return segments


def _chunk_markdown_block(
    block_text: str,
    *,
    target_chars: int = 850,
    max_chars: int = 1150,
    overlap_chars: int = 140,
) -> list[str]:
    """Chunk a markdown block while preserving and row-splitting tables cleanly."""
    stripped = block_text.strip()
    if not stripped:
        return []
    if len(stripped) <= max_chars:
        return [stripped]

    segments = _partition_prose_and_tables(stripped)
    chunks: list[str] = []
    pending_prose = ""

    def _flush_prose() -> None:
        nonlocal pending_prose
        if pending_prose.strip():
            chunks.extend(
                _chunk_prose_segments(
                    pending_prose,
                    target_chars=target_chars,
                    max_chars=max_chars,
                    overlap_chars=overlap_chars,
                )
            )
            pending_prose = ""

    for kind, lines in segments:
        if kind == "prose":
            text_part = "\n".join(lines).strip()
            if not text_part:
                continue
            pending_prose = f"{pending_prose}\n\n{text_part}".strip() if pending_prose else text_part
            continue

        table_pieces = split_markdown_table(lines, max_chars=max_chars)
        if not table_pieces:
            continue

        if len(table_pieces) == 1 and pending_prose.strip():
            combined = f"{pending_prose.strip()}\n\n{table_pieces[0]}"
            if len(combined) <= max_chars:
                chunks.append(combined)
                pending_prose = ""
                continue

        _flush_prose()
        chunks.extend(table_pieces)

    _flush_prose()
    return chunks


def _extract_heading(line: str) -> str | None:
    """Detect Markdown ATX headings or numbered section titles outside tables."""
    if _is_pipe_row(line):
        return None
    m_md = _MD_HEADING_RE.match(line.strip())
    if m_md:
        title = _strip_md_decorators(m_md.group(2))
        return title or None
    plain = _strip_md_decorators(line)
    m_sec = _SECTION_HEADING_RE.match(plain)
    if m_sec:
        return f"{m_sec.group(1)} {m_sec.group(2)}".strip()
    return None


def _extract_bw30_pds_chunks(
    page_markdowns: dict[int, str],
    meta: dict[str, Any],
    *,
    skip_pages: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Produce canonical structured + Markdown table chunks for BW30 PRO-400 PDS."""
    skip_set = skip_pages or set()
    p1_md = clean_markdown_page(page_markdowns.get(1, ""))
    p2_md = clean_markdown_page(page_markdowns.get(2, ""))

    p1_dim_lines = [
        ln
        for ln in p1_md.splitlines()
        if any(
            kw in ln.lower()
            for kw in ("dimension", "313198", "151705", "3-912", "40.0", "1,016", "7.9", "1.125", "u-cup")
        )
    ]
    dim_excerpt = "\n".join(p1_dim_lines).strip()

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
                "Key Applications: Demineralization for Power Generation, Steel & Metal, Chemical & Petrochemical, Municipal water purification."
                + (f"\n\nPDS Page 1 Markdown & Table:\n{p1_md}" if p1_md else "")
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
                + (f"\n\nExtracted PDS Dimension Notes:\n{dim_excerpt}" if dim_excerpt else "")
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
                "- General Practices: Keep moist after initial wetting; discard first-hour permeate; immerse in preservative during prolonged shutdowns; avoid static permeate backpressure."
                + (f"\n\nPDS Page 2 Markdown & Table:\n{p2_md}" if p2_md else "")
            ),
        ),
    ]

    out: list[dict[str, Any]] = []
    for idx, (page_num, sec_title, chapter, raw_content) in enumerate(sections, start=1):
        if page_num in skip_set:
            continue
        content = raw_content.strip()
        ext_id = f"{meta['doc_id']}-p{page_num}-{idx}"
        out.append(
            {
                "id": ext_id,
                "external_id": ext_id,
                "doc_id": meta["doc_id"],
                "doc_title": meta["doc_title"],
                "form_no": meta["form_no"],
                "revision": meta["revision"],
                "page_num": page_num,
                "chapter": chapter,
                "section": sec_title,
                "has_table": detect_has_table(content),
                "content_hash": compute_content_hash(content),
                "content": content,
            }
        )
    return out


def _open_pdf(pdf_source: Path | str | bytes | bytearray) -> tuple[pymupdf.Document, str]:
    """Open a PDF from a filesystem path or raw bytes and compute its SHA-256."""
    if isinstance(pdf_source, (bytes, bytearray)):
        raw_bytes = bytes(pdf_source)
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    else:
        path = Path(pdf_source)
        raw_bytes = path.read_bytes()
        doc = pymupdf.open(path)
    return doc, hashlib.sha256(raw_bytes).hexdigest()


def parse_pdf_to_chunks_v2(
    pdf_source: Path | bytes,
    *,
    doc_id: str,
    doc_title: str,
    form_no: str = "",
    revision: str = "",
    source_type: str = "custom",
    skip_pages: set[int] | None = None,
    filename: str = "document.pdf",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Parse PDF into table-aware Markdown chunks and RagDatabase-compatible doc metadata."""
    doc, doc_sha256 = _open_pdf(pdf_source)
    eff_form_no = form_no or doc_id
    skip_set = set(skip_pages or set())

    try:
        total_pages = len(doc)
        target_pages = [p - 1 for p in range(1, total_pages + 1) if p not in skip_set]

        page_markdowns: dict[int, str] = {}
        if target_pages:
            if skip_set:
                md_pages = pymupdf4llm.to_markdown(
                    doc, pages=target_pages, page_chunks=True, write_images=False
                )
            else:
                md_pages = pymupdf4llm.to_markdown(
                    doc, page_chunks=True, write_images=False
                )
            for idx, page_item in enumerate(md_pages, start=1):
                meta_block = page_item.get("metadata") or {}
                pno = int(meta_block.get("page_number") or idx)
                page_markdowns[pno] = str(page_item.get("text") or "")

        meta_ctx = {
            "doc_id": doc_id,
            "doc_title": doc_title,
            "form_no": eff_form_no,
            "revision": revision,
        }

        if doc_id == "45-D03742-en" and total_pages == 2:
            chunks = _extract_bw30_pds_chunks(
                page_markdowns, meta_ctx, skip_pages=skip_set
            )
        else:
            toc = doc.get_toc() or []
            toc_by_page: dict[int, list[tuple[int, str]]] = {}
            for level, title, pno in toc:
                if 1 <= int(pno) <= total_pages:
                    toc_by_page.setdefault(int(pno), []).append((int(level), str(title).strip()))

            page_chapters: dict[int, str] = {}
            page_sections: dict[int, str] = {}
            active_chapter = doc_title
            active_section = doc_title
            for pno in range(1, total_pages + 1):
                for level, title in toc_by_page.get(pno, []):
                    if level == 1:
                        active_chapter = title
                        active_section = title
                    else:
                        active_section = title
                page_chapters[pno] = active_chapter
                page_sections[pno] = active_section

            chunks = []
            chunk_seq = 0
            min_non_table_chars = 10 if total_pages <= 5 else 25

            for pno in sorted(page_markdowns.keys()):
                if pno in skip_set:
                    continue
                cleaned = clean_markdown_page(page_markdowns[pno])
                if not cleaned:
                    continue

                subblocks: list[tuple[str, str]] = []
                current_heading = page_sections.get(pno, doc_title)
                current_lines: list[str] = []

                for line in cleaned.splitlines():
                    heading = _extract_heading(line)
                    if heading is not None and len(current_lines) >= 2:
                        subblocks.append((current_heading, "\n".join(current_lines).strip()))
                        current_heading = heading
                        current_lines = [line]
                    else:
                        if heading is not None and not current_lines:
                            current_heading = heading
                        current_lines.append(line)

                if current_lines:
                    subblocks.append((current_heading, "\n".join(current_lines).strip()))

                chapter = page_chapters.get(pno, doc_title)
                for heading, block_text in subblocks:
                    if not block_text:
                        continue
                    if len(block_text) < min_non_table_chars and not detect_has_table(block_text):
                        continue
                    for piece in _chunk_markdown_block(block_text):
                        chunk_seq += 1
                        ext_id = f"{doc_id}-p{pno}-{chunk_seq}"
                        chunks.append(
                            {
                                "id": ext_id,
                                "external_id": ext_id,
                                "doc_id": doc_id,
                                "doc_title": doc_title,
                                "form_no": eff_form_no,
                                "revision": revision,
                                "page_num": pno,
                                "chapter": chapter,
                                "section": heading,
                                "has_table": detect_has_table(piece),
                                "content_hash": compute_content_hash(piece),
                                "content": piece,
                            }
                        )

        combined_text = "\n".join([doc_title, *(c["content"] for c in chunks)])
        doc_meta: dict[str, Any] = {
            "doc_id": doc_id,
            "form_no": eff_form_no,
            "title": doc_title,
            "doc_title": doc_title,
            "revision": revision,
            "source_type": source_type,
            "total_pages": total_pages,
            "membrane_models": extract_membrane_models(combined_text),
            "part_numbers": extract_part_numbers(combined_text),
            "sha256": doc_sha256,
            "filename": filename,
        }
        return doc_meta, chunks
    finally:
        doc.close()
