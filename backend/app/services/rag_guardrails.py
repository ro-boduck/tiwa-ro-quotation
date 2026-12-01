"""Citation verification guardrails for DuPont FilmTec™ RAG v2 responses."""
from __future__ import annotations

import re
from typing import Any

_CITATION_RE = re.compile(
    r"\[\s*Form\b(?:\s+No\.?)?\s*:?\s*([^,;\]]+?)(?:\s*[,;]\s*([^\]]*))?\s*\]",
    re.IGNORECASE,
)
_IEEE_CITE_RE = re.compile(r"(?<!\])\[(\d+(?:\s*,\s*\d+)*)\](?!\()")
_PAGE_RE = re.compile(
    r"\b(?:Hal\.?|Halaman|Page|pp?\.?)\s*(\d+)\b",
    re.IGNORECASE,
)


def _build_valid_citation_pairs(sources: list[dict[str, Any]]) -> set[tuple[str, int]]:
    """Build a set of (lowercase_form_no, page_num) pairs from retrieved Top-K sources."""
    pairs: set[tuple[str, int]] = set()
    for src in sources or []:
        if not isinstance(src, dict):
            continue
        raw_form = str(src.get("form_no") or src.get("doc_id") or "").strip().lower()
        if not raw_form:
            continue
        raw_page = src.get("page_num")
        if raw_page is None or isinstance(raw_page, bool):
            continue
        try:
            page_num = int(raw_page)
        except (TypeError, ValueError):
            continue
        pairs.add((raw_form, page_num))
    return pairs


def _extract_form_and_page(match: re.Match[str]) -> tuple[str, int | None]:
    form_part = (match.group(1) or "").strip()
    rest_part = (match.group(2) or "").strip()
    if rest_part:
        page_matches = _PAGE_RE.findall(rest_part)
        page_num = int(page_matches[-1]) if page_matches else None
        return form_part.lower(), page_num

    inline_page = _PAGE_RE.search(form_part)
    if inline_page:
        page_num = int(inline_page.group(1))
        cleaned_form = form_part[: inline_page.start()].strip(" ,;:-")
        return cleaned_form.lower(), page_num

    return form_part.lower(), None


def _repair_spacing_after_strip(text: str) -> str:
    cleaned = re.sub(r"\(\s*\)", "", text)
    cleaned = re.sub(r"\[\s*\]", "", cleaned)
    cleaned = re.sub(r"[ \t]+([,.;:!?\)])", r"\1", cleaned)
    cleaned = re.sub(r"\([ \t]+", "(", cleaned)
    cleaned = re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"(^|\n) (?=\S)", r"\1", cleaned)
    cleaned = "\n".join(line.rstrip() for line in cleaned.splitlines())
    return cleaned.strip()


def _verify_single_text(
    text: str, valid_pairs: set[tuple[str, int]], source_count: int = 0
) -> tuple[str, int, int, int]:
    if not text:
        return "", 0, 0, 0

    total = 0
    verified = 0
    removed = 0

    def _replace_form(match: re.Match[str]) -> str:
        nonlocal total, verified, removed
        total += 1
        form_key, page_num = _extract_form_and_page(match)
        if form_key and page_num is not None and (form_key, page_num) in valid_pairs:
            verified += 1
            return match.group(0)
        removed += 1
        return ""

    def _replace_ieee(match: re.Match[str]) -> str:
        nonlocal total, verified, removed
        nums = [int(p.strip()) for p in match.group(1).split(",") if p.strip().isdigit()]
        kept: list[str] = []
        for n in nums:
            total += 1
            if 1 <= n <= source_count:
                verified += 1
                kept.append(str(n))
            else:
                removed += 1
        if not kept:
            return ""
        return f"[{', '.join(kept)}]"

    replaced = _CITATION_RE.sub(_replace_form, text)
    replaced = _IEEE_CITE_RE.sub(_replace_ieee, replaced)
    if removed > 0:
        replaced = _repair_spacing_after_strip(replaced)
    return replaced, total, verified, removed


def verify_and_clean_citations(
    answer_text: str,
    sources: list[dict[str, Any]],
    takeaways: list[str] | None = None,
) -> tuple[str, list[str], dict[str, Any]]:
    """Verify inline IEEE ``[1]`` and ``[Form ..., Hal. ...]`` citations against Top-K sources.

    Returns ``(cleaned_answer, cleaned_takeaways, metrics)`` where ``metrics`` contains
    ``total_citations``, ``verified_citations``, ``removed_citations``, and ``faithfulness``.
    """
    valid_pairs = _build_valid_citation_pairs(sources)
    source_count = len(sources or [])

    cleaned_answer, total_cites, verified_cites, removed_cites = _verify_single_text(
        str(answer_text or ""), valid_pairs, source_count
    )

    cleaned_takeaways: list[str] = []
    for item in takeaways or []:
        raw_item = str(item or "").strip()
        if not raw_item:
            continue
        cleaned_item, t_tot, t_ver, t_rem = _verify_single_text(
            raw_item, valid_pairs, source_count
        )
        total_cites += t_tot
        verified_cites += t_ver
        removed_cites += t_rem
        cleaned_item = cleaned_item.strip()
        if cleaned_item and re.search(r"[a-zA-Z0-9]", cleaned_item):
            cleaned_takeaways.append(cleaned_item)

    faithfulness = round(verified_cites / total_cites, 4) if total_cites > 0 else 1.0
    metrics = {
        "total_citations": total_cites,
        "verified_citations": verified_cites,
        "removed_citations": removed_cites,
        "faithfulness": faithfulness,
    }
    return cleaned_answer, cleaned_takeaways, metrics
