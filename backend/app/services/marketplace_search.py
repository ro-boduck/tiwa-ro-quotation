from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential_jitter

from app.config import load_settings
from app.models import MasterItem, PriceCache
from app.schemas import MarketplaceCandidate, MarketplaceSearchResponse, MasterItemOut
from app.services.extractor_llm import call_gemini_decision


SYNONYM_REPLACEMENTS = {
    "dable niple": "double nipple",
    "double niple": "double nipple",
    "reduser": "reducer",
    "sapot": "support",
    "watermur": "union socket",
    "tusen klep": "check valve spring",
    "motorize": "motorized",
    "indikator": "pressure gauge",
    "φ": " ",
    "ø": " ",
    "\"": " inch ",
    "1 1/2": "1.5",
    "1 1/4": "1.25",
    "½": "0.5",
    "1½": "1.5",
}


def normalize_search_text(text: str) -> str:
    s = text.lower()
    for k, v in SYNONYM_REPLACEMENTS.items():
        s = s.replace(k, v)
    s = re.sub(r"[^a-z0-9.\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def find_catalog_matches(db: Session, query: str, limit: int = 5) -> list[MasterItem]:
    """Tier 1: Master Database & Synonym/Token Similarity Match."""
    q_norm = normalize_search_text(query)
    q_tokens = set(q_norm.split())
    if not q_tokens:
        return []

    scored: list[tuple[float, MasterItem]] = []
    for item in db.query(MasterItem).all():
        haystack = " ".join([item.standard_name] + (item.aliases_json or []))
        h_norm = normalize_search_text(haystack)
        h_tokens = set(h_norm.split())
        if not h_tokens:
            continue
        overlap = len(q_tokens & h_tokens)
        if overlap == 0:
            continue
        score = overlap / max(len(q_tokens), 1)
        if q_norm in h_norm:
            score += 0.5
        if (item.price_source or "") == "SUPPLIER_WRITTEN_QUOTE":
            score += 0.35
        scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit] if x[0] >= 0.35]


_NON_COMPONENT_MARKERS = ("dp ", "down payment", "jasa pasang", "brosur", "katalog pdf", "mainan", "toy")


def _compute_keyword_relevance(target_query: str, listing_title: str) -> float:
    t_norm = normalize_search_text(listing_title)
    if any(marker in t_norm for marker in _NON_COMPONENT_MARKERS):
        return 0.0
    q_tokens = set(normalize_search_text(target_query).split())
    t_tokens = set(t_norm.split())
    if not q_tokens or not t_tokens:
        return 0.0
    overlap = len(q_tokens & t_tokens)
    return round(overlap / max(len(q_tokens), 1), 3)


def _extract_idr_price(text: str) -> float | None:
    m = re.search(r"rp\.?\s*([\d.]{4,14})", text, re.I)
    if not m:
        return None
    raw_digits = m.group(1).replace(".", "")
    if not raw_digits.isdigit():
        return None
    val = float(raw_digits)
    # Price Guardrail: reject < Rp 5,000 (DP / dummy / spacer)
    if val < 5000.0:
        return None
    return val


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential_jitter(initial=1, max=4),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError)),
    reraise=True,
)
async def _call_serper_api(api_key: str, query: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=12.0) as client:
        res = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "gl": "id", "hl": "id", "num": 10},
        )
        if res.status_code == 429 or res.status_code >= 500:
            res.raise_for_status()
        res.raise_for_status()
        return res.json()


def _flag_anomalies(candidates: list[MarketplaceCandidate], reference_avg: float | None) -> list[MarketplaceCandidate]:
    out: list[MarketplaceCandidate] = []
    for c in candidates:
        if c.price < 5000:
            continue
        if reference_avg and reference_avg > 0:
            diff_ratio = abs(c.price - reference_avg) / reference_avg
            if diff_ratio > 0.50:
                c.is_anomaly = True
                pct = round(diff_ratio * 100)
                c.anomaly_reason = f"Selisih harga {pct}% dari rata-rata katalog sejenis (>50%)"
        out.append(c)
    return out


async def search_marketplace_candidates(
    db: Session,
    query: str,
    material: str | None = None,
    size: str | None = None,
    relax_query: bool = False,
) -> MarketplaceSearchResponse:
    """Cascading Pricing Pipeline (Master DB -> Cache -> Serper Tokopedia -> B2B Relaxed -> Or Equal)."""
    settings = load_settings()
    catalog_hits = find_catalog_matches(db, query, limit=5)
    priced_hits = [h.unit_cost for h in catalog_hits if h.unit_cost > 0]
    ref_avg = (sum(priced_hits) / len(priced_hits)) if priced_hits else None

    clean_q = normalize_search_text(query) if relax_query else query.strip()
    extra = " ".join(x for x in [material, size] if x)
    site_clause = "(site:indotrading.com OR site:monotaro.id OR site:tokopedia.com)" if relax_query else "site:tokopedia.com"
    full_query = f"{site_clause} {clean_q} {extra}".strip()

    q_hash = hashlib.sha256(full_query.lower().encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    cached = db.query(PriceCache).filter(PriceCache.query_hash == q_hash).first()
    if cached:
        fetched = cached.fetched_at
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        if now - fetched < timedelta(days=14):
            cands = [MarketplaceCandidate(**c) for c in (cached.candidates_json or [])]
            return MarketplaceSearchResponse(
                query_used=full_query,
                tier_used=2 if relax_query else 1,
                from_cache=True,
                candidates=_flag_anomalies(cands, ref_avg)[:3],
                or_equal_substitutes=[MasterItemOut.model_validate(m) for m in catalog_hits[:3]],
            )

    candidates: list[MarketplaceCandidate] = []
    tier_used = 2 if relax_query else 1

    if settings.serper_api_key:
        try:
            data = await _call_serper_api(settings.serper_api_key, full_query)
            for item in data.get("organic", [])[:10]:
                title = str(item.get("title") or "")
                snippet = str(item.get("snippet") or "")
                link = str(item.get("link") or "")
                price = _extract_idr_price(title + " " + snippet)
                if not price:
                    continue
                domain = "tokopedia.com" if "tokopedia.com" in link else (
                    "indotrading.com" if "indotrading.com" in link else "monotaro.id"
                )
                candidates.append(
                    MarketplaceCandidate(
                        title=title[:140],
                        price=price,
                        store_name=item.get("source") or domain,
                        location="Indonesia",
                        url=link,
                        source_domain=domain,
                        tier=tier_used,
                    )
                )
        except Exception:
            candidates = []

    # Offline / Missing Serper Key Fallback using Catalog + Historical TiWA Benchmarks
    if not candidates:
        tier_used = 3 if catalog_hits else 2
        for m in catalog_hits[:3]:
            if m.unit_cost > 0:
                candidates.append(
                    MarketplaceCandidate(
                        title=f"[Ref. Katalog / Marketplace TiWA] {m.standard_name}",
                        price=round(m.unit_cost, 0),
                        store_name=f"Supplier TiWA ({m.price_source})",
                        location="Denpasar / Jakarta",
                        url=m.source_url or f"https://www.tokopedia.com/search?st=product&q={clean_q.replace(' ', '%20')}",
                        source_domain="tokopedia.com" if not m.source_url else "catalog",
                        tier=tier_used,
                    )
                )
        if not candidates and ref_avg is None:
            # Provide transparent Tokopedia & B2B direct search links (still flagged if no price)
            encoded = clean_q.replace(" ", "%20")
            candidates.append(
                MarketplaceCandidate(
                    title=f"Cari Langsung di Tokopedia: {clean_q[:70]}",
                    price=0.0,
                    store_name="Tokopedia Search (Masukkan Harga Manual / Isi SERPER_API_KEY)",
                    location="Indonesia",
                    url=f"https://www.tokopedia.com/search?st=product&q={encoded}",
                    source_domain="tokopedia.com",
                    tier=4,
                    is_anomaly=True,
                    anomaly_reason="SERPER_API_KEY belum diisi. Buka tautan untuk cek harga aktual atau gunakan Mode Estimasi Lot.",
                )
            )

    if candidates and any(c.price > 0 for c in candidates):
        cache_obj = PriceCache(
            query_hash=q_hash,
            query_text=full_query,
            candidates_json=[c.model_dump() for c in candidates[:5]],
            fetched_at=now,
        )
        db.merge(cache_obj)
        db.commit()

    flagged = _flag_anomalies([c for c in candidates if c.price > 0 or c.tier == 4], ref_avg)[:5]
    pre_filtered: list[MarketplaceCandidate] = []
    for cand in flagged:
        rel = _compute_keyword_relevance(clean_q, cand.title)
        cand.relevance_score = rel
        cand.is_reference_only = True
        if cand.tier == 4 or rel >= 0.2:
            pre_filtered.append(cand)
    flagged = (pre_filtered or flagged)[:3]

    if flagged and settings.gemini_api_key:
        for cand in flagged:
            if cand.price > 0 and cand.relevance_score >= 0.25:
                ans = await call_gemini_decision(
                    f"Target component: {clean_q}. Candidate listing: '{cand.title}' at Rp {cand.price:,.0f} from {cand.store_name}.",
                    {
                        "is_valid_component": {
                            "type": "noul",
                            "instructions": "Is this listing a genuine industrial water-treatment component matching the target (not a dummy DP, down payment, or unrelated tiny accessory)?",
                        }
                    },
                )
                if ans and "is_valid_component" in ans:
                    cand.decision_confidence = round(float(ans["is_valid_component"].get("noul", 0.0)), 4)

    return MarketplaceSearchResponse(
        query_used=full_query,
        tier_used=tier_used,
        from_cache=False,
        candidates=flagged,
        or_equal_substitutes=[MasterItemOut.model_validate(m) for m in catalog_hits[:3]],
    )
