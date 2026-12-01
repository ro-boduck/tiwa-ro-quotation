# DuPont FilmTec™ RAG System Architecture

This document explains how the Retrieval-Augmented Generation (RAG) system works across ingestion, indexing, bilingual BM25 retrieval, answer synthesis, project-context integration, API endpoints, and the frontend UI.

---

## 1. End-to-End Flow

```
PDF Manuals / Uploads ──▶ PyMuPDF Extraction & Chunking ──▶ JSON Index (Built-in + Custom)
                                                                       │
User Query (+ Project Context)                                         ▼
       │                                              _KnowledgeStore (BM25 + ID↔EN Synonyms)
       ▼                                                               │
POST /api/knowledge/query ─────────────────────────────────────────────┤
                                                                       ▼
                                                        Top-K Grounded Chunks (1..12)
                                                                       │
                                            ┌──────────────────────────┴──────────────────────────┐
                                            ▼                                                     ▼
                              LLM Key Configured? (Yes)                             Offline / No Key (Fallback)
                              LLM_RAG via call_llm_json()                         EXTRACTIVE_RAG via _build_extractive_answer()
                                            │                                                     │
                                            └──────────────────────────┬──────────────────────────┘
                                                                       ▼
                                                 RagQueryResponse (answer, key_takeaways, sources)
                                                                       │
                                                                       ▼
                                              RagAssistantPanel + BranchingReasoningChatInput
```

---

## 2. Knowledge Corpus & Storage

The RAG store combines a pre-built built-in index with a persistent custom-upload index, loaded by `_KnowledgeStore` in `backend/app/services/rag_knowledge.py`:

| Store | Path | Documents | Chunks |
|---|---|---|---|
| Built-in index | `backend/assets/knowledge/filmtec_rag_index.json` | 2 (`45-D01504-en` Rev. 17, 184 pages; `45-D03742-en` Rev. 4, 2 pages) | 685 (`682` + `3`) |
| Custom PDF uploads | `DATA_DIR/rag_custom_chunks.json` (`backend/data/rag_custom_chunks.json`) | User-uploaded technical PDFs | Dynamic |

`_KnowledgeStore._current_signature()` checks the file modification times (`st_mtime`) of both JSON files on every query. If either file changes on disk (for example, after a PDF upload), `ensure_loaded()` automatically reloads the documents, chunks, term frequencies, and document frequencies in memory.

---

## 3. PDF Ingestion & Chunking

### Built-in Corpus (`backend/scripts/ingest_filmtec_rag.py`)
1. **BW30 PRO-400 PDS (`45-D03742-en`, 2 pages)**: `_extract_bw30_pds_chunks()` builds 3 structured canonical blocks (`Product Overview & Typical Properties`, `Element Dimensions & Spare Parts`, `Suggested Operating Conditions & Limiting Guidelines`) alongside cleaned raw PDS text so specifications and coupler/O-ring part numbers (`313198`, `151705`) stay intact.
2. **FilmTec™ Technical Manual (`45-D01504-en`, 184 pages)**: `parse_pdf_to_chunks()` skips the cover/TOC (`pages 1–9`), strips repetitive DuPont headers/footers via `BOILERPLATE_LINE_PATTERNS`, tracks active TOC chapters/sections and inline numbered headings (`SECTION_HEADING_RE`), and splits sections via `_chunk_text_segments()` (`target_chars=850`, `max_chars=1150`, `overlap_chars=140` on word boundaries).

### Runtime PDF Upload (`ingest_uploaded_pdf` in `backend/app/services/rag_knowledge.py`)
- Accepts PDFs up to `25 MB` via `POST /api/knowledge/upload` (restricted to `ENGINEER`, `DIRECTOR`, and `ADMIN`).
- Extracts text per page with `pymupdf`, tracks PDF TOC chapters/sections and numbered section headings (`_SECTION_RE`), groups lines into ~`850–900` character chunks, persists metadata and chunks to `rag_custom_chunks.json` (replacing any previous upload with the same `doc_id`), and invalidates `_STORE._signature` so the new PDF is immediately searchable.

---

## 4. Hybrid Retrieval & Scoring (`_KnowledgeStore`)

Instead of requiring external vector databases or embedding models, retrieval runs locally in Python using BM25 + bilingual Reverse Osmosis domain expansion:

1. **Tokenization (`_tokenize`)**:
   - Lowercases text and normalizes `pro-400` → `pro400 pro 400`.
   - Extracts alphanumeric/dotted/hyphenated tokens (`[a-z0-9][a-z0-9.\-_/]*`) and indexes both compound tokens and split sub-tokens (e.g. `bw30`, `45-d01504-en`).
   - Filters English and Indonesian stopwords (`STOPWORDS`).
   - Indexes composite chunk text with `section` repeated twice to weight section titles higher (`form_no`, `chapter`, `section`, `section`, `content`).

2. **Bilingual Query Expansion (`expand_query` & `RO_SYNONYM_MAP`)**:
   - Maps Indonesian and English RO engineering terms to English/numeric manual terminology (for example: `klorin` → `chlorine`, `dechlorination`, `smbs`, `metabisulfite`, `oxidation`, `orp`, `carbon`; `kapur`/`sadah` → `hardness`, `calcium`, `caco3`, `scaling`, `softener`, `lsi`; `kopling` → `coupler`, `313198`, `interconnector`, `151705`; `korosi` → `corrosion`, `316l`, `904l`, `254smo`, `chloride`).

3. **BM25 Ranking & Boosts (`search`)**:
   - Uses BM25 parameters `k1 = 1.4` and `b = 0.72`.
   - Primary query tokens (`base_tokens`) carry weight `1.0`; expanded synonym tokens (`expanded_tokens`) carry weight `0.45`.
   - Applies exact domain boosts:
     - `× 1.45` when `"bw30"` is in the query and the chunk's section or `doc_id` matches `45-D03742-en` / `"bw30"`.
     - `× 1.50` when `"pro-400"` or `"pro 400"` is in the query and matches content or `45-D03742-en`.
     - `+ 1.2` per primary token (`len >= 3`) found directly in `chunk["section"]`.
   - Returns up to `top_k` hits (clamped to `1..12`), optionally filtered by `doc_id`, with `score`, `excerpt` (<= 360 chars), and full `content`.

---

## 5. Answer Synthesis & Grounding (`answer_rag_question`)

1. **Optional Project Query Augmentation**:
   - When `project_id` is passed and the question references project specifics (`proyek ini`, `rekomendasi`, `audit`, `limit`, `aman`), `_build_project_query()` appends relevant technical terms derived from the project's `system_type`, `raw_tds_ppm`, `lab_params_json`, and `projection_params_json`.

2. **LLM Synthesis (`mode = "LLM_RAG"`)**:
   - If `sources` are found and either `gemini_api_key` or `openai_api_key` is configured in settings, `answer_rag_question()` calls `call_llm_json()` with `<retrieved_manual_excerpts>` and optional project summary context (`Konteks Proyek Saat Ini: ...`).
   - The prompt enforces strict grounding: Indonesian engineering response, inline citations in `[Form <form_no>, Sec. <section>, Hal. <page_num>]` format, no invented numbers, and JSON output `{"answer": "...", "key_takeaways": [...]}`.

3. **Deterministic Fallback (`mode = "EXTRACTIVE_RAG"`)**:
   - When no LLM API key is configured, the LLM call fails, or no valid JSON answer is returned, `_build_extractive_answer()` formats the top 3 retrieved chunks with exact `[Form ..., Sec. ..., Hal. ...]` citations and section takeaways without calling any external API.

---

## 6. Integration With Design Rules & Proposal Narratives

Beyond interactive Q&A, `retrieve_project_engineering_refs()` in `backend/app/services/rag_knowledge.py` automatically retrieves FilmTec™ references from project water-analysis parameters (`chlorine_ppm`, `turbidity_ntu`, `sdi`, `hardness_ppm`, `silica_ppm`, `chloride_ppm`, `raw_tds_ppm`, `membrane_model`):

- **Decision Engine (`backend/app/services/decision_engine.py`)**: Attaches up to `top_k=4` `rag_references` to project rule-evaluation results (`evaluate_design_rules()`).
- **Proposal Narrative Generator (`backend/app/services/extractor_llm.py`)**: Injects up to `top_k=2` `<filmtec_manual_references>` into `generate_technical_narrative()` while stripping client PII (`client_name`, `attn_name`, `client_address`, `contact_phone`, `contact_email`) unless `allow_external_llm_client_pii` is enabled.

---

## 7. API Endpoints (`backend/app/routers/knowledge.py`)

All endpoints require authentication (`get_current_user`).

| Method & Path | Purpose | Auth / Role |
|---|---|---|
| `GET /api/knowledge/stats` | Returns `RagStatsResponse` (`total_documents`, `total_chunks`, `documents`) | Any authenticated user |
| `GET /api/knowledge/search` | Direct BM25 search (`q`, `top_k=5`, optional `doc_id`) returning `list[RagSourceChunk]` | Any authenticated user |
| `POST /api/knowledge/query` | Runs `answer_rag_question()` with `RagQueryRequest` (`query`, optional `project_id`, `doc_id`, `top_k=5`) returning `RagQueryResponse` | Any authenticated user |
| `POST /api/knowledge/upload` | Indexes a PDF (`file`, optional `doc_title`, `form_no`) and logs `KNOWLEDGE_UPLOAD_PDF` audit event | `ENGINEER`, `DIRECTOR`, `ADMIN` |

---

## 8. Frontend Architecture

The RAG UI is rendered in two places:
- Standalone route: `frontend/src/app/knowledge/page.tsx` (`/knowledge`)
- Project detail tab (`tab === "rag"`): `frontend/src/app/projects/[id]/page.tsx` (passes `project` so queries include `project_id`)

### Components
- **`frontend/src/components/RagAssistantPanel.tsx`**:
  - Loads corpus stats via `api.ragStats()` and provides a document filter (`docIdFilter`), quick-prompt presets (`QUICK_PROMPTS`), expandable full-page chunk citations (`Sumber kutipan`), and PDF upload (`api.ragUpload()`).
  - Calls `api.ragQuery()` and maps the top 3 `RagSourceChunk` results into normalized `ReasoningBranch[]` scores (`toReasoningBranches()`), driving the `idle` → `branching` → `choosing` → `answering` → `done` stages (or jumping directly to `done` when `prefers-reduced-motion: reduce` is active).
- **`frontend/src/components/ui/branching-reasoning-chat-input.tsx`**:
  - Implements `BranchingReasoningChatInput` using TiWA BIOWATER™ color tokens (`#3B3E95` primary, `#4F6BED` secondary, `#EEF2FF` soft tint, `#FFFFFF` / `#F8FAFC` surfaces, `#E2E8F0` borders).
  - Uses FLIP layout animations (`Element.animate()`) to fan out the top retrieved manual chunks and collapse/expand secondary citations around the highest-scoring primary citation.

---

## 9. Verification

Automated RAG tests live in `backend/tests/test_rag_knowledge.py` and verify:
- Pre-built index loading (`685` chunks across `45-D01504-en` and `45-D03742-en`)
- Bilingual Indonesian/English retrieval accuracy (free chlorine & SMBS dechlorination, BW30 PRO-400 coupler/O-ring part numbers, SS904L/254SMO chloride corrosion thresholds)
- Grounded `answer_rag_question()` output and `retrieve_project_engineering_refs()` project-context citations

Run locally:
```powershell
cd backend
py -3.11 -m pytest tests/test_rag_knowledge.py -v
```
