"""DuPont FilmTec™ Retrieval-Augmented Generation (RAG) Knowledge Service.

Provides:
- Zero-bloat BM25 + bilingual (ID/EN) RO domain synonym hybrid retrieval over
  DuPont FilmTec™ Technical Manual (Form No. 45-D01504-en, Rev. 17) &
  BW30 PRO-400 PDS (Form No. 45-D03742-en, Rev. 4), plus custom uploaded PDFs.
- Grounded Q&A synthesis with Gemini/OpenAI (strictly citing Form No., Section, Page)
  and deterministic extractive engineering summary fallback when offline.
- Project-context citation helper for decision rules & proposal narratives.
"""
from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import pymupdf

from app.config import BASE_DIR, DATA_DIR, load_settings
from app.services.extractor_llm import call_llm_json

BUILTIN_INDEX_PATH = BASE_DIR / "assets" / "knowledge" / "filmtec_rag_index.json"
CUSTOM_INDEX_PATH = DATA_DIR / "rag_custom_chunks.json"

STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "should", "may", "into",
    "than", "then", "also", "more", "when", "where", "which", "their", "them",
    "yang", "dan", "untuk", "dengan", "dari", "pada", "adalah", "atau", "jika",
    "akan", "bisa", "dapat", "harus", "pada", "agar", "saat", "tidak", "berapa",
    "bagaimana", "apa", "kenapa", "mengapa", "dalam", "sebelum", "sesudah",
}

# Bilingual ID <-> EN Reverse Osmosis engineering synonym expansion
RO_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "kapur": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener", "lsi", "cation"),
    "sadah": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener"),
    "kesadahan": ("hardness", "calcium", "magnesium", "caco3", "scaling", "softener"),
    "hardness": ("calcium", "magnesium", "caco3", "scaling", "softener", "lsi"),
    "klorin": ("chlorine", "dechlorination", "smbs", "metabisulfite", "oxidation", "orp", "carbon"),
    "chlorine": ("dechlorination", "smbs", "metabisulfite", "oxidation", "orp", "0.1"),
    "smbs": ("metabisulfite", "bisulfite", "dechlorination", "chlorine", "na2s2o5"),
    "karbon": ("carbon", "activated", "gac", "dechlorination", "organics"),
    "silika": ("silica", "sio2", "silicate", "polymerization", "scaling"),
    "silica": ("sio2", "silicate", "scaling", "cleaning", "caustic"),
    "besi": ("iron", "ferric", "ferrous", "oxidation", "fouling", "greensand", "manganese"),
    "mangan": ("manganese", "greensand", "oxidation", "fouling"),
    "kerak": ("scaling", "scale", "antiscalant", "caco3", "sulfate", "lsi", "cleaning"),
    "scaling": ("scale", "caco3", "antiscalant", "lsi", "sio2", "sulfate"),
    "antiscalant": ("scale", "inhibitor", "polymer", "lsi", "caco3", "dosing"),
    "cuci": ("cleaning", "cip", "chemical", "hcl", "naoh", "edta", "flushing"),
    "cip": ("cleaning", "clean", "hcl", "naoh", "na4edta", "dss", "foulant", "acid", "alkaline"),
    "cleaning": ("cip", "hcl", "naoh", "citric", "edta", "foulant", "pressure", "drop"),
    "biofilm": ("biofouling", "biological", "bacteria", "biocide", "dbnpa", "slime"),
    "bakteri": ("biofouling", "biological", "bacteria", "microorganism", "biocide", "coliform"),
    "tekanan": ("pressure", "bar", "psi", "psig", "drop", "differential", "pump"),
    "pressure": ("bar", "psi", "psig", "drop", "differential", "maximum"),
    "suhu": ("temperature", "celsius", "fahrenheit", "viscosity", "flux", "permeate"),
    "korosi": ("corrosion", "stainless", "316l", "904l", "254smo", "chloride", "duplex"),
    "material": ("stainless", "steel", "316l", "904l", "254smo", "corrosion", "piping"),
    "pipa": ("piping", "stainless", "316l", "904l", "pvc", "frp", "pressure"),
    "membran": ("membrane", "element", "filmtec", "bw30", "sw30", "polyamide", "rejection"),
    "bw30": ("bw30", "pro-400", "400", "11000", "99.6", "41", "600", "313198", "151705"),
    "pro400": ("bw30", "pro-400", "400", "37", "42", "99.6", "313198"),
    "coupler": ("313198", "interconnector", "o-ring", "151705", "3-912", "epr"),
    "kopling": ("coupler", "313198", "interconnector", "o-ring", "151705"),
    "oring": ("151705", "3-912", "o-ring", "epr", "coupler", "seal"),
    "sdi": ("silt", "density", "index", "turbidity", "fouling", "colloidal", "pretreatment"),
    "kekeruhan": ("turbidity", "ntu", "sdi", "suspended", "sand", "multimedia", "filtration"),
    "pasir": ("sand", "multimedia", "filtration", "velocity", "turbidity", "sdi"),
    "flushing": ("flush", "start-up", "shutdown", "permeate", "preservative"),
    "awet": ("preservative", "preservation", "storage", "shutdown", "bisulfite", "sbs"),
    "simpan": ("storage", "preservation", "preservative", "shutdown", "bisulfite"),
    "recovery": ("recovery", "concentrate", "staging", "array", "brine", "permeate"),
    "rejeksi": ("rejection", "salt", "passage", "permeate", "tds", "conductivity"),
    "laut": ("seawater", "swro", "sw30", "35000", "high", "pressure", "corrosion"),
    "payau": ("brackish", "bwro", "bw30", "2000"),
    "batas": ("limit", "limiting", "maximum", "tolerance", "operating", "conditions"),
    "ph": ("ph", "acid", "alkaline", "caustic", "hydrochloric", "continuous", "cleaning"),
}

_SECTION_RE = re.compile(r"^(\d+(?:\.\d+){0,3})\s+([A-Z][^\n]{2,110})$")


class _KnowledgeStore:
    def __init__(self) -> None:
        self._signature: tuple[float, float] | None = None
        self.documents: list[dict[str, Any]] = []
        self.chunks: list[dict[str, Any]] = []
        self._chunk_tokens: list[Counter[str]] = []
        self._chunk_lengths: list[int] = []
        self._df: Counter[str] = Counter()
        self._avgdl: float = 1.0

    def _tokenize(self, text: str) -> list[str]:
        normalized = text.lower().replace("pro-400", "pro400 pro 400")
        raw_tokens = re.findall(r"[a-z0-9][a-z0-9.\-_/]*", normalized)
        tokens: list[str] = []
        for tok in raw_tokens:
            clean = tok.strip("._-/")
            if not clean or (len(clean) == 1 and not clean.isdigit()):
                continue
            if clean in STOPWORDS:
                continue
            tokens.append(clean)
            if "." in clean or "-" in clean or "/" in clean:
                for sub in re.split(r"[.\-/]+", clean):
                    if sub and len(sub) > 1 and sub not in STOPWORDS:
                        tokens.append(sub)
        return tokens

    def _current_signature(self) -> tuple[float, float]:
        b_mtime = BUILTIN_INDEX_PATH.stat().st_mtime if BUILTIN_INDEX_PATH.exists() else -1.0
        c_mtime = CUSTOM_INDEX_PATH.stat().st_mtime if CUSTOM_INDEX_PATH.exists() else -1.0
        return (b_mtime, c_mtime)

    def ensure_loaded(self) -> None:
        sig = self._current_signature()
        if self._signature == sig and self.chunks:
            return

        docs: list[dict[str, Any]] = []
        chunks: list[dict[str, Any]] = []

        if BUILTIN_INDEX_PATH.exists():
            data = json.loads(BUILTIN_INDEX_PATH.read_text(encoding="utf-8"))
            docs.extend(data.get("documents", []))
            chunks.extend(data.get("chunks", []))

        if CUSTOM_INDEX_PATH.exists():
            custom = json.loads(CUSTOM_INDEX_PATH.read_text(encoding="utf-8"))
            docs.extend(custom.get("documents", []))
            chunks.extend(custom.get("chunks", []))

        self.documents = docs
        self.chunks = chunks
        self._chunk_tokens = []
        self._chunk_lengths = []
        self._df = Counter()

        for chunk in chunks:
            composite = (
                f"{chunk.get('form_no', '')} {chunk.get('chapter', '')} "
                f"{chunk.get('section', '')} {chunk.get('section', '')} "
                f"{chunk.get('content', '')}"
            )
            toks = self._tokenize(composite)
            tf = Counter(toks)
            self._chunk_tokens.append(tf)
            self._chunk_lengths.append(len(toks) or 1)
            for term in tf.keys():
                self._df[term] += 1

        self._avgdl = (
            sum(self._chunk_lengths) / len(self._chunk_lengths)
            if self._chunk_lengths
            else 1.0
        )
        self._signature = sig

    def expand_query(self, query: str) -> tuple[list[str], list[str]]:
        base_tokens = self._tokenize(query)
        expanded: list[str] = []
        seen = set(base_tokens)
        for tok in base_tokens:
            for syn in RO_SYNONYM_MAP.get(tok, ()):
                if syn not in seen:
                    seen.add(syn)
                    expanded.append(syn)
        return base_tokens, expanded

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        doc_id: str | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_loaded()
        if not self.chunks or not query.strip():
            return []

        base_tokens, expanded_tokens = self.expand_query(query)
        n_docs = len(self.chunks)
        k1 = 1.4
        b = 0.72
        query_lower = query.lower()

        scored: list[tuple[float, int]] = []
        for idx, chunk in enumerate(self.chunks):
            if doc_id and chunk.get("doc_id") != doc_id:
                continue

            tf = self._chunk_tokens[idx]
            dl = self._chunk_lengths[idx]
            score = 0.0

            # Primary user query terms (weight 1.0)
            for term in base_tokens:
                freq = tf.get(term, 0)
                if not freq:
                    continue
                df = self._df.get(term, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = freq + k1 * (1.0 - b + b * dl / self._avgdl)
                score += idf * (freq * (k1 + 1.0)) / denom

            # Expanded RO bilingual synonym terms (weight 0.45)
            for term in expanded_tokens:
                freq = tf.get(term, 0)
                if not freq:
                    continue
                df = self._df.get(term, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = freq + k1 * (1.0 - b + b * dl / self._avgdl)
                score += 0.45 * idf * (freq * (k1 + 1.0)) / denom

            if score <= 0:
                continue

            # Exact section / model / form number boost
            section_lower = str(chunk.get("section", "")).lower()
            content_lower = str(chunk.get("content", "")).lower()
            if "bw30" in query_lower and ("bw30" in section_lower or chunk.get("doc_id") == "45-D03742-en"):
                score *= 1.45
            if "pro-400" in query_lower or "pro 400" in query_lower:
                if "pro-400" in content_lower or chunk.get("doc_id") == "45-D03742-en":
                    score *= 1.5
            for term in base_tokens:
                if term in section_lower and len(term) >= 3:
                    score += 1.2

            scored.append((score, idx))

        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[dict[str, Any]] = []
        for score, idx in scored[: max(1, min(top_k, 12))]:
            c = self.chunks[idx]
            content = str(c.get("content", ""))
            excerpt = content if len(content) <= 360 else content[:357].rsplit(" ", 1)[0] + "..."
            results.append(
                {
                    "id": c["id"],
                    "doc_id": c["doc_id"],
                    "doc_title": c["doc_title"],
                    "form_no": c.get("form_no", c["doc_id"]),
                    "revision": c.get("revision", ""),
                    "page_num": c["page_num"],
                    "chapter": c.get("chapter", ""),
                    "section": c.get("section", ""),
                    "score": round(score, 3),
                    "excerpt": excerpt,
                    "content": content,
                }
            )
        return results


_STORE = _KnowledgeStore()


def get_knowledge_stats() -> dict[str, Any]:
    """Return catalog metadata for all indexed technical manuals & PDS documents."""
    _STORE.ensure_loaded()
    return {
        "total_documents": len(_STORE.documents),
        "total_chunks": len(_STORE.chunks),
        "documents": _STORE.documents,
    }


def search_knowledge(
    query: str,
    *,
    top_k: int = 5,
    doc_id: str | None = None,
) -> list[dict[str, Any]]:
    """Run hybrid BM25 + bilingual RO synonym search across indexed FilmTec™ docs."""
    return _STORE.search(query, top_k=top_k, doc_id=doc_id)


def _build_project_query(project_context: dict[str, Any] | None) -> tuple[str, list[str]]:
    """Construct a technical search query and relevance reasons from RO project parameters."""
    if not project_context:
        return "", []
    lab = project_context.get("lab_params_json") or project_context.get("lab_params") or {}
    proj = project_context.get("projection_params_json") or project_context.get("projection_params") or {}
    sys_type = str(project_context.get("system_type") or proj.get("system_type") or "BWRO").upper()
    raw_tds = float(project_context.get("raw_tds_ppm") or lab.get("tds_ppm") or 0.0)
    membrane_model = str(proj.get("membrane_model") or ("SW30HR" if sys_type == "SWRO" else "BW30 PRO-400"))

    terms: list[str] = [membrane_model]
    reasons: list[str] = [f"Spesifikasi & batas operasi elemen {membrane_model}"]

    chlorine = lab.get("chlorine_ppm")
    if chlorine is not None and float(chlorine) > 0:
        terms.append("dechlorination free chlorine SMBS 0.1 ppm")
        reasons.append(f"Klorin bebas terdeteksi ({chlorine} ppm)")

    turbidity = lab.get("turbidity_ntu")
    sdi = lab.get("sdi")
    if (turbidity is not None and float(turbidity) > 1.0) or (sdi is not None and float(sdi) > 3.0):
        terms.append("SDI turbidity media filtration pretreatment 5")
        reasons.append("Kontrol kekeruhan & SDI pretreatment")

    hardness = lab.get("hardness_ppm")
    silica = lab.get("silica_ppm")
    lsi = proj.get("lsi")
    if (hardness is not None and float(hardness) >= 100) or (silica is not None and float(silica) >= 25) or (lsi is not None and float(lsi) > 0):
        terms.append("calcium carbonate silica scaling antiscalant softener LSI")
        reasons.append("Pencegahan kerak kalsium karbonat & silika")

    chloride = lab.get("chloride_ppm")
    if raw_tds >= 3000 or sys_type == "SWRO" or (chloride is not None and float(chloride) >= 250):
        terms.append("corrosion stainless steel 316L 904L 254SMO chloride 7000 ppm")
        reasons.append("Seleksi material tahan korosi klorida/TDS tinggi")

    return " ".join(terms), reasons


def retrieve_project_engineering_refs(
    lab_params: dict[str, Any] | None = None,
    projection_params: dict[str, Any] | None = None,
    active_modules: dict[str, Any] | None = None,
    *,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    """Retrieve contextual DuPont FilmTec™ engineering references for rule evaluation & narratives."""
    ctx = {
        "lab_params": lab_params or {},
        "projection_params": projection_params or {},
        "active_modules": active_modules or {},
        "system_type": (projection_params or {}).get("system_type", "BWRO"),
        "raw_tds_ppm": (lab_params or {}).get("tds_ppm") or (projection_params or {}).get("feed_tds_ppm") or 0,
    }
    auto_query, _ = _build_project_query(ctx)
    if not auto_query.strip():
        auto_query = "BW30 PRO-400 operating limits SDI free chlorine"
    hits = search_knowledge(auto_query, top_k=top_k)
    return [
        {
            "id": h["id"],
            "form_no": h["form_no"],
            "doc_title": h["doc_title"],
            "page_num": h["page_num"],
            "section": h["section"],
            "score": h["score"],
            "excerpt": h["excerpt"],
        }
        for h in hits
    ]


def _build_extractive_answer(
    query: str,
    sources: list[dict[str, Any]],
    project_context: dict[str, Any] | None = None,
) -> tuple[str, list[str]]:
    """Deterministic engineering answer grounded strictly in retrieved DuPont FilmTec™ chunks."""
    if not sources:
        return (
            "Tidak ditemukan rujukan yang cocok pada indeks manual FilmTec™ untuk kata kunci tersebut. "
            "Coba gunakan istilah teknis seperti `chlorine`, `SMBS`, `CIP`, `BW30 PRO-400`, `SDI`, `silica`, atau `904L`.",
            [],
        )

    lines: list[str] = []
    if project_context and project_context.get("proposal_no"):
        lines.append(
            f"Ringkasan referensi DuPont FilmTec™ untuk proyek **{project_context.get('proposal_no')}** "
            f"({project_context.get('system_type', 'RO')} {project_context.get('capacity_m3_day', '')} m3/day):"
        )
    else:
        lines.append("Ringkasan teknis berdasarkan referensi resmi DuPont FilmTec™:")

    takeaways: list[str] = []
    for idx, src in enumerate(sources[:3], start=1):
        cite = f"[Form {src['form_no']}, Sec. {src['section']}, Hal. {src['page_num']}]"
        cleaned = re.sub(r"\s+", " ", src["content"]).strip()
        snippet = cleaned if len(cleaned) <= 320 else cleaned[:317].rsplit(" ", 1)[0] + "..."
        lines.append(f"{idx}. **{src['section']}** {cite}: {snippet}")
        takeaways.append(f"{src['section']} ({cite})")

    return "\n\n".join(lines), takeaways


async def answer_rag_question(
    query: str,
    *,
    project_context: dict[str, Any] | None = None,
    doc_id: str | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Answer an engineering question grounded strictly in retrieved FilmTec™ RAG chunks."""
    combined_query = query.strip()
    if project_context:
        proj_terms, _ = _build_project_query(project_context)
        if proj_terms and any(k in combined_query.lower() for k in ("proyek ini", "rekomendasi", "audit", "limit", "aman")):
            combined_query = f"{combined_query} {proj_terms}"

    sources = search_knowledge(combined_query, top_k=top_k, doc_id=doc_id)
    if not sources and combined_query != query.strip():
        sources = search_knowledge(query.strip(), top_k=top_k, doc_id=doc_id)

    settings = load_settings()
    answer_text = ""
    takeaways: list[str] = []
    mode = "EXTRACTIVE_RAG"

    if sources and (settings.gemini_api_key or settings.openai_api_key):
        context_blocks = []
        for s in sources:
            context_blocks.append(
                f"SOURCE [{s['form_no']} | {s['section']} | Page {s['page_num']}]:\n{s['content']}"
            )
        proj_summary = ""
        if project_context:
            proj_summary = (
                f"\nKonteks Proyek Saat Ini: Tipe={project_context.get('system_type')}, "
                f"Kapasitas={project_context.get('capacity_m3_day')} m3/day, "
                f"TDS Baku={project_context.get('raw_tds_ppm')} ppm, "
                f"Membran={((project_context.get('projection_params_json') or {}).get('membrane_model') or 'BW30 PRO-400')}.\n"
            )
        prompt = (
            "Anda adalah Senior RO Process Engineer PT Tirtamakmur Wisesa Abadi (TiWA BIOWATER™). "
            "Jawab pertanyaan teknis pengguna DALAM BAHASA INDONESIA profesional secara akurat dan ringkas "
            "HANYA berdasarkan kutipan dokumen DuPont FilmTec™ di dalam <retrieved_manual_excerpts>.\n"
            "ATURAN KETAT:\n"
            "1. Wajib sertakan sitasi inline format [Form <form_no>, Sec. <section>, Hal. <page_num>] untuk setiap angka batas, rumus, bahan kimia, atau part number.\n"
            "2. Dilarang keras mengarang angka spesifikasi di luar kutipan.\n"
            "3. Jika informasi tidak lengkap dalam kutipan, nyatakan batasannya dengan jujur.\n"
            f"{proj_summary}"
            f"<question>{query.strip()}</question>\n"
            "<retrieved_manual_excerpts>\n"
            + "\n\n---\n\n".join(context_blocks)
            + "\n</retrieved_manual_excerpts>\n"
            'Kembalikan hanya JSON valid: {"answer": "...", "key_takeaways": ["...", "..."]}'
        )
        llm_res = await call_llm_json(prompt)
        if isinstance(llm_res, dict) and llm_res.get("answer"):
            answer_text = str(llm_res["answer"]).strip()
            raw_tk = llm_res.get("key_takeaways") or []
            takeaways = [str(x) for x in raw_tk if str(x).strip()][:5]
            mode = "LLM_RAG"

    if not answer_text:
        answer_text, takeaways = _build_extractive_answer(query, sources, project_context)
        mode = "EXTRACTIVE_RAG"

    return {
        "query": query.strip(),
        "mode": mode,
        "answer": answer_text,
        "key_takeaways": takeaways,
        "sources": sources,
        "total_indexed_chunks": len(_STORE.chunks),
    }


def ingest_uploaded_pdf(
    filename: str,
    pdf_bytes: bytes,
    *,
    doc_title: str | None = None,
    form_no: str | None = None,
) -> dict[str, Any]:
    """Extract and index an additional technical PDF manual into persistent custom RAG store."""
    safe_name = Path(filename).name
    doc_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(safe_name).stem).strip("-").lower() or f"doc-{uuid.uuid4().hex[:8]}"
    resolved_title = (doc_title or safe_name).strip()
    resolved_form = (form_no or doc_id).strip()

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        new_chunks: list[dict[str, Any]] = []
        seq = 0
        toc = doc.get_toc() or []
        toc_by_page: dict[int, list[tuple[int, str]]] = {}
        for level, title, pno in toc:
            toc_by_page.setdefault(pno, []).append((level, title.strip()))

        active_chapter = resolved_title
        active_section = resolved_title

        for pno in range(1, total_pages + 1):
            for level, title in toc_by_page.get(pno, []):
                if level == 1:
                    active_chapter = title
                    active_section = title
                else:
                    active_section = title

            raw = doc[pno - 1].get_text("text")
            lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
            cleaned = "\n".join(ln for ln in lines if ln and not re.match(r"^Page\s+\d+\s+of\s+\d+$", ln, re.I))
            if len(cleaned) < 40:
                continue

            # Group into ~850 char blocks
            buf = ""
            for ln in cleaned.splitlines():
                m = _SECTION_RE.match(ln)
                if m and buf and len(buf) >= 240:
                    seq += 1
                    new_chunks.append(
                        {
                            "id": f"{doc_id}-p{pno}-{seq}",
                            "doc_id": doc_id,
                            "doc_title": resolved_title,
                            "form_no": resolved_form,
                            "revision": "Custom Upload",
                            "page_num": pno,
                            "chapter": active_chapter,
                            "section": active_section,
                            "content": buf.strip(),
                        }
                    )
                    buf = ln
                    active_section = f"{m.group(1)} {m.group(2)}"
                elif len(buf) + len(ln) + 1 > 900 and buf:
                    seq += 1
                    new_chunks.append(
                        {
                            "id": f"{doc_id}-p{pno}-{seq}",
                            "doc_id": doc_id,
                            "doc_title": resolved_title,
                            "form_no": resolved_form,
                            "revision": "Custom Upload",
                            "page_num": pno,
                            "chapter": active_chapter,
                            "section": active_section,
                            "content": buf.strip(),
                        }
                    )
                    buf = ln
                else:
                    buf = f"{buf}\n{ln}".strip() if buf else ln
            if buf.strip():
                seq += 1
                new_chunks.append(
                    {
                        "id": f"{doc_id}-p{pno}-{seq}",
                        "doc_id": doc_id,
                        "doc_title": resolved_title,
                        "form_no": resolved_form,
                        "revision": "Custom Upload",
                        "page_num": pno,
                        "chapter": active_chapter,
                        "section": active_section,
                        "content": buf.strip(),
                    }
                )
    finally:
        doc.close()

    existing: dict[str, Any] = {"documents": [], "chunks": []}
    if CUSTOM_INDEX_PATH.exists():
        existing = json.loads(CUSTOM_INDEX_PATH.read_text(encoding="utf-8"))

    docs = [d for d in existing.get("documents", []) if d.get("doc_id") != doc_id]
    chunks = [c for c in existing.get("chunks", []) if c.get("doc_id") != doc_id]
    doc_entry = {
        "doc_id": doc_id,
        "doc_title": resolved_title,
        "form_no": resolved_form,
        "revision": "Custom Upload",
        "total_pages": total_pages,
        "chunk_count": len(new_chunks),
    }
    docs.append(doc_entry)
    chunks.extend(new_chunks)

    CUSTOM_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_INDEX_PATH.write_text(
        json.dumps({"documents": docs, "chunks": chunks}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    _STORE._signature = None
    _STORE.ensure_loaded()
    return doc_entry
