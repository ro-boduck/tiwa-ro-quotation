# Presentasi Arsitektur Codebase & Sistem: TiWA BIOWATER™
## Sistem Otomasi Penawaran, BoM 16 Kategori HPP, & Engineering Decision Engine Custom RO

Dokumen ini disusun sebagai materi presentasi teknis dan panduan menyeluruh atas **codebase**, **arsitektur sistem**, **alur data end-to-end**, **logika rekayasa proses RO**, **perhitungan komersial**, serta **rencana pengembangan lanjutan** aplikasi milik **PT Tirtamakmur Wisesa Abadi (TiWA BIOWATER™)**.

---

## Ringkasan Eksekutif

- **Tujuan Sistem:** Mengotomatiskan proses penyusunan **Bill of Materials (BoM) 16 Kategori**, kalkulasi **Harga Pokok Penjualan (HPP)**, penentuan **media & peralatan pretreatment** dari hasil uji lab air baku, diagram **PFD/P&ID**, hingga ekspor dokumen penawaran resmi (**Excel `.xlsx`**, **Word `.docx`**, dan **PDF final**).
- **Pendekatan Hybrid (Deterministik + AI):**
  - **Kalkulasi finansial, ukuran pompa/FRP, dan guardrail harga** dijalankan **100% secara deterministik di Python** sehingga angka penawaran akurat hingga rupiah terakhir dan tidak pernah berhalusinasi.
  - **Ekstraksi dokumen lab tidak terstruktur, narasi proposal, Co-Pilot, dan validasi probabilistik** ditangani oleh **Google AI Studio (`gemini-3.5-flash-lite` & `gemini-decision-1`)**.
- **Status Codebase Saat Ini:**
  - Backend: **22 modul aplikasi** (`FastAPI` + `SQLAlchemy` + `SQLite`), **3 skrip otomasi/seeding**, dan **8 automated tests (`8 passed`)**.
  - Frontend: **16 file Next.js 15 / React 19 / Tailwind CSS** dengan palet resmi logo **TiWA (`#393691` Cobalt Indigo & `#ffffff` Pure White)** dan rute `/` yang membuka Dashboard operasional secara langsung.
  - Database Katalog (`backend/data/tiwa_ro.db`): **1.239 SKU master** (100% terisi foto produk lokal, `0` kosong & `0` broken), **5 aturan sub-assembly**, serta **4 proyek tersimpan** (`408` baris BoM).

---

## 1. Gambaran Umum Arsitektur Sistem

Frontend dan backend berjalan terpisah pada host yang sama, dengan **Next.js rewrites (`next.config.ts`)** mem-proxy seluruh request `/api/*`, `/media/*`, dan `/uploads/*` ke server **FastAPI** pada port `8000`.

```mermaid
flowchart LR
    U["Engineer / Sales TiWA"] -->|"http://localhost:3000"| FE["Frontend Next.js 15 (React 19 + Tailwind)"]
    FE -->|"Proxy /api/*, /media/*, /uploads/*"| BE["Backend FastAPI (127.0.0.1:8000)"]

    subgraph BE_CORE["Backend Core Services"]
        direction TB
        EXT["extractor_llm.py (WAVE Parser + Lab OCR)"]
        ENG["decision_engine.py (Rule Engine + Sizing + BoM)"]
        CAL["calculator.py (TIWA_ACTUAL & SDD_STANDARD)"]
        MKT["marketplace_search.py (4-Tier Search & Cache)"]
        COP["copilot.py (BoM Mutation Engine)"]
        EXP["excel_exporter / pfd_composer / proposal_generator"]
    end

    BE --> BE_CORE
    BE_CORE <-->|"SQLAlchemy ORM"| DB[("SQLite tiwa_ro.db")]
    BE_CORE -->|"Static Files"| MEDIA["backend/assets/media & uploads & exports"]
    EXT -.->|"HTTPS"| AI["Google AI Studio (Gemini 3.5 Flash Lite & Decision 1)"]
    ENG -.->|"HTTPS"| AI
    MKT -.->|"HTTPS"| AI
    MKT -.->|"HTTPS"| SERP["Serper.dev Search (Tokopedia / B2B)"]
```

### Tumpukan Teknologi (*Tech Stack*)

| Lapisan | Teknologi Utama | Lokasi / Referensi |
| :--- | :--- | :--- |
| **Frontend UI** | Next.js `^15.1.7`, React `^19.0.0`, TypeScript `^5.7.2`, Tailwind CSS `^3.4.17`, `lucide-react` | `frontend/package.json` |
| **Backend API** | FastAPI `>=0.115.0`, Uvicorn, Pydantic `>=2.9.0`, SQLAlchemy `>=2.0.35`, SQLite | `backend/requirements.txt` |
| **AI & Ekstraksi** | `google-genai`, `httpx`, PyMuPDF (`pymupdf`), `openpyxl`, `tenacity` | `backend/app/services/extractor_llm.py` |
| **Generator Dokumen & Grafis** | `openpyxl` (Excel berumus), `python-docx` (Word), `reportlab` (PDF), `pillow` (PNG/Media) | `backend/app/services/` |
| **Testing** | `pytest >=8.3.0`, `pytest-asyncio` | `backend/tests/` |
| **Desktop Launcher** | Batch launcher Windows port `8000` & `3000` otomatis | `Desktop/Start TiWA Dashboard.bat` |

---

## 2. Peta Lengkap Codebase

### A. Backend (`backend/`)

```text
backend/
|-- app/
|   |-- main.py                     # Entrypoint FastAPI, lifespan init_db & auto-seed, static mount /media & /uploads
|   |-- config.py                   # RuntimeSettings (API keys, model names, markup 1.8x/2.0x, PPN 11%, approval gate)
|   |-- constants.py                # IDENTITAS TiWA BIOWATER, 16 CATEGORY_BLOCKS, DEFAULT_ACTIVE_MODULES
|   |-- database.py                 # Engine SQLite, SessionLocal, get_db()
|   |-- models.py                   # ORM: MasterItem, SubAssembly, PriceCache, Project, ProjectBomItem
|   |-- schemas.py                  # Skema Pydantic request/response (LabParams, ProjectionParams, Project, BoM)
|   |-- routers/
|   |   |-- catalog.py              # CRUD MasterItem (default limit=2000), kategori, sub-assemblies
|   |   |-- projects.py             # Extract WAVE/Lab, sample loaders, evaluate-rules, CRUD Project & BoM, Co-Pilot, Approve
|   |   |-- pricing.py              # Cascading marketplace search & apply candidate (Self-Growing Catalog)
|   |   |-- exports.py              # Export .svg, .png, .xlsx, .docx, .pdf (+ Zero-Price & Approval Guardrail)
|   |   `-- settings.py             # GET/PUT konfigurasi runtime dengan masking API Key
|   `-- services/
|       |-- catalog_seeder.py       # Ekstraksi 30 aset media & seeding 3 proyek historis TiWA (Finns & Parewa)
|       |-- extractor_llm.py        # Parser PDF/Excel DuPont WAVE + Gemini 3.5 Flash Lite + Gemini Decision 1
|       |-- decision_engine.py      # Aturan material SS304/SS316, filter/media pretreatment, sizing pompa/FRP, rakit BoM
|       |-- calculator.py           # Mesin hitung deterministik HPP, margin, daya kW, & guardrail PDF
|       |-- marketplace_search.py   # Pencarian harga 4-tier + normalisasi sinonim + filter anomali
|       |-- copilot.py              # Parser perintah engineer menjadi mutasi BoM deterministik
|       |-- excel_exporter.py       # Generator Excel 16 kategori + Distribusi dengan rumus =C*D & =SUM()
|       |-- pfd_composer.py         # Generator PFD SVG interaktif & PNG resolusi tinggi
|       `-- proposal_generator.py   # Generator proposal resmi BIOWATER (.docx & .pdf)
|-- scripts/
|   |-- extract_tiwa_assets_and_seed.py  # Runner ekstraksi aset & seeding database awal
|   |-- update_pricelist_2026.py         # Updater idempoten 1.053 SKU pricelist 2026 (Valve, Pureline, Membrane, FRP, Rucika, Media)
|   `-- fill_catalog_images.py           # Pengisian gambar produk Nano Banana & perbaikan path media katalog
`-- tests/
    |-- test_calculator.py          # Uji kalkulasi presisi Finns 96 CMD (TIWA_ACTUAL) & SDD_STANDARD
    |-- test_decision_engine.py     # Uji rule material SS316, modul proses, softener/manganese, WAVE parser, & live Gemini API
    `-- test_api_and_exports.py     # Uji E2E API, Zero-Price Guardrail HTTP 422, Co-Pilot, & semua ekspor dokumen
```

### B. Frontend (`frontend/src/`)

| File | Peran Utama |
| :--- | :--- |
| `app/page.tsx` | **Dashboard Utama (`/`)** : langsung membuka ringkasan KPI (Total Proyek, Approved, Avg Margin, Total SKU) & tabel proyek tanpa halaman landing terpisah. |
| `app/projects/new/page.tsx` | **Wizard Penawaran Baru (`/projects/new`)** : upload Summary WAVE & Hasil Uji Lab (indikator 4-state `SIAP UNGGAH` / `MEMPROSES` / `BERHASIL` / `GAGAL`), input parameter air (termasuk Hardness Kapur, Besi Fe, Mangan Mn), preview Rule Engine & **Penentuan Media Filter FRP**. |
| `app/projects/[id]/page.tsx` | **Workspace Rekayasa (`/projects/[id]`)** : editor BoM 16 kategori (`Unit RO Utama` & `Sistem Distribusi`), Co-Pilot bar, tab `Diagram PFD`, `Preview Proposal`, dan panel komersial lump-sum. |
| `app/catalog/page.tsx` | **Master Katalog (`/catalog`)** : daftar lengkap 1.239 SKU dengan thumbnail foto, pencarian sinonim, filter 16 kategori, edit harga modal inline, dan tambah SKU baru. |
| `app/settings/page.tsx` | **API & Konfigurasi (`/settings`)** : pengaturan provider LLM, Gemini API Key, `gemini-3.5-flash-lite`, `gemini-decision-1`, Serper API Key, default markup, PPN 11%, dan Approval Gate Direktur. |
| `components/AppShell.tsx` | Shell navigasi bawah tetap `50px` (`#151438`), mobile drawer menu, dan direktori sistem + footer 12 kolom. |
| `components/BomTableEditor.tsx` | Editor tabel BoM 16 kategori (toggle aktif, edit qty/harga/ongkir, tambah baris, hapus, buka pencarian harga Marketplace). |
| `components/CommercialSummary.tsx` | Panel ringkasan HPP & harga jual lump-sum, pemilih rumus `Aktual TiWA` vs `Standar SDD`, PPN 11%, status Approval, serta tombol ekspor PDF/Excel/Word. |
| `components/CoPilotSidebar.tsx` | Kontrol perintah cepat engineer (preset SS316, modul UV/Sand, markup, Sistem Distribusi, input teks bebas). |
| `components/MarketplaceModal.tsx` | Modal pencarian harga 4-tier, penanda anomali (>50%), tombol `Perluas B2B`, dan opsi simpan permanen ke Master Katalog. |
| `components/PfdVisualizer.tsx` | Viewer SVG Diagram Alir Proses (PFD) dengan tombol sakelar modul proses realtime & unduh PNG. |
| `components/YugaGraphics.tsx` | Komponen logo vektor melingkar 3-gelombang `TiwaEmblem` dan elemen grafis sistem desain. |
| `lib/api.ts` & `lib/types.ts` | Klien HTTP terpusat & definisi tipe TypeScript seluruh entitas proyek/BoM/katalog. |

---

## 3. Skema Database & Katalog Master (`tiwa_ro.db`)

Database SQLite didefinisikan di `backend/app/models.py` melalui 5 tabel utama:

1. **`master_items` (1.239 baris saat ini):** Menyimpan `sku_code` unik, `category_code` (`01_SKID` .. `16_CAT_OZONE_LAIN_LABOR`), `section_type` (`RO_MAIN` / `DISTRIBUTION`), `standard_name`, `aliases_json`, `specs_json`, `unit_cost`, `default_shipping_cost`, `price_source` (`HISTORICAL_HPP`, `SUPPLIER_PRICELIST`, `TOKOPEDIA`, `MANUAL`), `source_url`, `product_image_path`, dan `diagram_symbol_id`.
2. **`sub_assemblies` (5 aturan):** Relasi parent-child agar item utama otomatis mengekspansi komponen pendukung (contoh: peti kayu & pengemasan membran).
3. **`price_cache`:** Cache hasil pencarian marketplace berdasarkan hash SHA-256 query dengan masa berlaku **14 hari**.
4. **`projects` (4 proyek):** Menyimpan identitas proposal, parameter lab (`lab_params_json`), proyeksi WAVE (`projection_params_json`), catatan lapangan (`field_notes_json`), sakelar modul (`active_modules_json`), konfigurasi rumus (`pricing_mode`, `markup_material`, `markup_labor`, `include_ppn`), ringkasan hitung (`summary_json`), narasi teknis (`narrative_json`), serta status (`DRAFT` / `READY` / `APPROVED`).
5. **`project_bom_items` (408 baris):** Item BoM aktual per proyek dengan `section_type`, `category_code`, `subgroup`, `qty`, `unit_cost`, `shipping_cost`, `power_kw`, `formula_note`, `price_status`, dan `is_active`.

### Distribusi Katalog Master 16 Kategori (`1.239` SKU)

Isi katalog saat ini merupakan gabungan komponen historis TiWA dan pembaruan **Pricelist 2026** (Valves & Actuators, Pureline Housing 300/450/1000 Psi, Membrane Silvertec/LG/FilmTec Juli 2026, FRP & FRP SS Nanotec + Media Filter, serta Rucika Standard/JIS/Kelox/PP-R Kelen Green Efektif 26 Maret 2026). Seluruh 1.239 item terverifikasi memiliki foto produk lokal di `backend/assets/media/` (`EMPTY: 0`, `BROKEN: 0`).

---

## 4. Alur Kerja End-to-End (*System Workflow*)

```mermaid
sequenceDiagram
    participant User as Engineer (Wizard /projects/new)
    participant API as FastAPI /api/projects
    participant LLM as Extractor & Gemini
    participant Rules as Decision Engine
    participant Calc as Calculator Engine

    User->>API: POST /extract-documents (WAVE .pdf/.xlsx & Lab .pdf/.png/.jpg)
    API->>LLM: Parse WAVE (PyMuPDF/openpyxl) + Ekstrak Lab (Gemini 3.5 Flash Lite / regex fallback)
    LLM-->>API: projection_params + lab_params + matched_fields_count
    API-->>User: Isi form + status card (BERHASIL / GAGAL)

    User->>API: POST /evaluate-rules (Parameter Lab & Konteks)
    API->>Rules: Evaluasi deterministik + Gemini Decision 1
    Rules-->>User: active_modules, wetted_material, reasons, recommended_filter_media

    User->>API: POST /api/projects (auto_generate_bom=true)
    API->>Rules: generate_recommended_bom() (16 Kategori + Media Filter & Sizing Pompa/FRP)
    API->>Calc: calculate_project_summary()
    API-->>User: Redirect ke Workspace /projects/{id}
```

### Detail Ekstraksi Dokumen (`extractor_llm.py`)
- **DuPont WAVE PDF (`parse_wave_projection_pdf`):** Parsing deterministik 4 halaman laporan WAVE menggunakan `PyMuPDF` + regex terkalibrasi untuk mengekstrak `feed_flow_m3h`, `product_flow_m3h`, `recovery_pct`, `feed_pressure_bar`, `feed_tds_ppm`, `permeate_tds_ppm`, `membrane_model`, `membrane_qty`, `pv_qty`, `elements_per_pv`, `lsi`, `sdsi`, dan `specific_energy_kwh_m3`.
- **Sertifikat Uji Lab Air (`extract_lab_certificate`):** Menggunakan `gemini-3.5-flash-lite` dengan prompt JSON terketat untuk 14 parameter air (`tds_ppm`, `turbidity_ntu`, `ph`, `iron_ppm`, `manganese_ppm`, `hardness_ppm`, `chlorine_ppm`, `coliform_cfu`, `h2s_ppm`, `aluminium_ppm`, `toc_ppm`, `oil_grease_ppm`, `sdi`, `color_tcu`) dan melarang karangan angka (`null` jika tidak terbaca). Jika kunci AI tidak tersedia dan file berupa PDF digital, sistem otomatis memakai fallback regex offline.

---

## 5. Engineering Decision Engine & Penentuan Media Filter

Mesin keputusan di `backend/app/services/decision_engine.py` menggabungkan aturan teknik baku pengolahan air RO dan konfirmasi **Gemini Decision 1 (`POST /v1beta/decisions`)**.

### Matriks Aturan Teknik & Pemilihan Media (`evaluate_process_rules`)

| Parameter Uji Lab / Lapangan | Kondisi Pemicu | Keputusan Modul & Peralatan | Media & Spesifikasi BoM yang Dipilih |
| :--- | :--- | :--- | :--- |
| **TDS / Lingkungan Korosif** | `TDS >= 3000 ppm` atau `is_coastal_corrosive = True` | Kunci Material Basah ke **SS316** | Pompa CNP + Valve upgrade **SS316** (`* 1.35` faktor harga); `< 3000` pakai **SS304** (jalur permeate tetap SS316). |
| **Turbidity (Kekeruhan)** | `turbidity_ntu > 1.0 NTU` | Aktifkan `sand_filter` | Tabung `FRP-SMF-*` (**S.M Filter**) + `RUNXIN F77BS` + `Silica Sand @40kg/bag KDK`. |
| **Besi / Mangan / H2S** | `iron_ppm > 0.3` atau `manganese_ppm > 0.1` atau `h2s_ppm > 0.05` | Aktifkan `manganese_filter` | Tabung `FRP-SMF-*` (**S.M Filter**) + `RUNXIN F77BS` + `Manganese Greensand / Ferrolite @25kg/bag`. |
| **Klorin / Organik / Warna** | `chlorine > 0.1` / `toc > 1.0` / `color > 5.0` (atau standar proteksi RO) | Aktifkan `carbon_filter` | Tabung `FRP-SMF-*` (**S.M Filter**) + `RUNXIN F77B1` + `Activated carbon filter Haycarb @25kg/bag`. |
| **Hardness / Kapur Tinggi** | `hardness_ppm >= 150 ppm CaCO3` | Aktifkan `softener_filter` | Tabung `FRP-SMS-*` (**S.M Softener**) + `RUNXIN Softener Valve (F63P3/F79B)` + `Resin Kation @25L/bag` + `Brine Tank PE 100L + Garam Industri`. |
| **Potensi Scaling** | `hardness > 50` / `lsi > 0` / `TDS >= 1000` | Aktifkan `antiscalant_dosing` | `1 Set Dosing Pump Prominent/LMI + Tangki 250L & Antiscalant`. |
| **Mikrobiologi (Coliform)** | `coliform_cfu > 0 CFU/100ml` | Aktifkan `chlorine_dosing_pre`, `ozone_generator`, `uv_sterilizer` | Disinfeksi pra-RO dan pasca-RO. |
| **Sistem Distribusi Gedung** | `include_distribution_system = True` | Aktifkan `distribution_pump`, `uv_sterilizer`, `post_chlorine_dosing`, `pressure_tank` | Menambah blok section `DISTRIBUTION` terpisah (Pompa Jockey SS316 + 2 VFD, UV Viqua, Chlorine, Pressure Tank, Pipa). |

### Sizing Kapasitas Otomatis (`_select_frp_vessel`, `_select_pump`, & `_estimate_media_liters`)
- **Pemilihan Tabung FRP:** Sistem memilih tabung dengan `flow_m3h_max >= feed_flow` paling pas dari katalog `FRP-SMF-*` (untuk filter 3-way) dan `FRP-SMS-*` (untuk softener 5-cycle), lalu menghitung volume media (`15L` s/d `2200L`) untuk menentukan jumlah zak/bag media secara otomatis.
- **Pemilihan Pompa (`FEED` & `HPP`):** Memilih seri CNP `CHLF` (Feed) dan `CDLF`/`CDMF` (HPP) berdasarkan `feed_flow_m3h` dan kebutuhan head (`feed_pressure_bar * 10.2` meter), serta memilih Housing Pureline `300 Psi` / `400 Psi` / `1000 Psi` sesuai tekanan kerja BWRO/SWRO.

---

## 6. Mesin Kalkulasi Komersial & Guardrail (`calculator.py`)

Seluruh perhitungan berada di `calculate_project_summary()` menggunakan tipe numerik pasti (tanpa LLM).

### Rumus Penjualan & Biaya Proyek

Misalkan:
- $M_{\text{RO}}$ = Total modal material unit RO (`ro_material_hpp`)
- $L_{\text{ws}}$ = Biaya tenaga kerja workshop (`ro_labor_workshop`)
- $L_{\text{fld}}$ = Biaya tenaga kerja lapangan (`ro_labor_field`)
- $L_{\text{tot}} = L_{\text{ws}} + L_{\text{fld}}$
- $m_{\text{mat}}$ = Markup material (default `1.8x`), $m_{\text{lab}}$ = Markup labor (default `2.0x`)

1. **Mode `TIWA_ACTUAL` (Default Aktual TiWA, sesuai `calculator.py:137–143`):**
   - $\text{Harga Unit Mesin RO} = (M_{\text{RO}} \times m_{\text{mat}}) + L_{\text{ws}}$
   - $\text{Installation Cost RO} = L_{\text{fld}}$ *(ditagihkan terpisah di tabel quotation)*
   - Jika Sistem Distribusi aktif, rumus identik diterapkan ke material & tenaga kerja `section_type = "DISTRIBUTION"`.
   - Catatan: `markup_labor` ($m_{\text{lab}}$) hanya berlaku pada mode `SDD_STANDARD`.
2. **Mode `SDD_STANDARD` (Paket Lump-Sum Gabungan):**
   - $\text{Harga Unit RO} = (M_{\text{RO}} \times m_{\text{mat}}) + (L_{\text{tot}} \times m_{\text{lab}})$
   - $\text{Installation Cost RO} = 0$ *(sudah tergabung di harga paket)*.
3. **Pajak & Margin:**
   - $\text{Subtotal} = \text{Total RO} + \text{Total Distribusi}$
   - $\text{PPN 11\%} = \text{Subtotal} \times 0.11$ (jika `include_ppn = True`)
   - $\text{Grand Total} = \text{Subtotal} + \text{PPN 11\%}$
   - $\text{Gross Margin (\%)} = \frac{\text{Subtotal} - \text{Total HPP}}{\text{Subtotal}} \times 100\%$

### Guardrail Keamanan Komersial (`routers/exports.py`)
- **Zero-Price Guardrail (`HTTP 422 ZERO_PRICE_GUARDRAIL`):** Ekspor `proposal.pdf` otomatis **dikunci** apabila masih ada minimal 1 baris BoM aktif (`is_active = True`, `qty > 0`) dengan `unit_cost <= 0` atau berstatus `NEEDS_MANUAL_QUOTE`.
- **Director Approval Gate (`HTTP 403 APPROVAL_REQUIRED`):** Jika `require_director_approval = True` dan `grand_total_incl_ppn >= approval_threshold_idr` (default `Rp 1.500.000.000`), ekspor PDF final menunggu tombol `APPROVE` oleh Direktur (`POST /api/projects/{id}/approve`).

---

## 7. Cascading Marketplace Pricing & Co-Pilot

### Pencarian Harga Bertingkat (`marketplace_search.py`)
1. **Normalisasi Sinonim (`normalize_search_text`):** Menyamakan istilah lapangan Indonesia agar cocok di katalog & marketplace (`"dable niple"` -> `"double nipple"`, `"reduser"` -> `"reducer"`, `"watermur"` -> `"union socket"`, `"tusen klep"` -> `"check valve spring"`, `"sapot"` -> `"support"`, `"½"` -> `"0.5"`).
2. **Cache SQLite 14 Hari (`PriceCache`):** Menghindari request berulang untuk query identik.
3. **Serper.dev (`site:tokopedia.com` / B2B `indotrading.com` & `monotaro.id`) + Exponential Backoff:** Mengambil hingga 10 hasil organik dan mengekstrak nominal IDR dengan `tenacity` retry.
4. **Filter Guardrail & Anomali:**
   - Harga $< \text{Rp } 5.000$ langsung ditolak (mencegah harga DP / pancingan palsu).
   - Selisih $> 50\%$ dibanding rata-rata item katalog sejenis ditandai `is_anomaly = True`.
   - **`gemini-decision-1`** mengevaluasi apakah judul produk benar-benar komponen pengolahan air industri dan memberi skor `decision_confidence`.
5. **Self-Growing Catalog (`POST /api/pricing/apply-candidate`):** Saat engineer menerapkan harga marketplace ke baris BoM dengan opsi simpan aktif, harga baru, `source_url`, dan SKU tercatat permanen ke `master_items`.

### Engineer Co-Pilot (`copilot.py`)
Mendukung modifikasi cepat via bahasa natural (memakai `call_llm_json` dengan fallback regex deterministik sehingga tetap berfungsi walau API LLM sedang offline):
- Upgrade/downgrade material pompa & valve ke `SS316` / `SS304` (+ penyesuaian otomatis faktor `1.35x`).
- Toggle aktif/nonaktif modul (`cip_system`, `uv_sterilizer`, `ozone_generator`, `sand_filter`, `manganese_filter`, `carbon_filter`, `softener_filter`, `antiscalant_dosing`, `distribution_pump`) sekaligus menyalakan/menambah baris BoM terkait.
- Mengubah `markup_material`, `markup_labor`, dan `include_distribution_system`.

---

## 8. Engine Ekspor Dokumen (`excel_exporter`, `pfd_composer`, `proposal_generator`)

- **Excel HPP Berumus (`GET /api/projects/{id}/export/hpp.xlsx`):**
  Membuat workbook **Unit RO** dan **Distribusi** sesuai format 16 kategori TiWA lengkap dengan rumus Excel hidup (`=C*D`, `=SUM(...)`), link sumber marketplace yang bisa diklik, serta ringkasan **Margin & Harga Jual** di bagian bawah sheet.
- **PFD SVG & PNG (`GET /api/projects/{id}/export/pfd.svg` & `pfd.png`):**
  Merakit blok proses interaktif sesuai `active_modules_json` (Feed Pump -> Media Filter -> Manganese Filter -> Water Softener -> Cartridge Filter -> HPP Pump -> RO Membrane -> TDS Monitor -> Ozone -> Product Tank -> Loop Distribusi + Antiscalant/CIP & Control Panel PLC Siemens LOGO!).
- **Proposal Resmi BIOWATER™ (`.docx` & `.pdf`):**
  Menghasilkan penawaran lengkap berisi Cover Page identitas TiWA, Advantages & Treatment Justification, Tabel Hasil Uji Lab, Tabel Quotation Lump-Sum, Diagram PFD tersemat, Design Basis, Kartu Spesifikasi bergambar produk dari `backend/assets/media/`, Rincian Konsumsi Daya Listrik (`kW`), Lingkup Tanggung Jawab Klien, Garansi, serta Tanda Tangan Direktur (`Boen Welly`).

---

## 9. Referensi API Endpoint & Verifikasi

### Ringkasan Endpoint FastAPI (`http://127.0.0.1:8000`)

| Group | Endpoint Utama | Fungsi |
| :--- | :--- | :--- |
| **Health** | `GET /api/health` | Status layanan backend |
| **Catalog** | `GET /api/catalog/categories`, `GET/POST/PATCH/DELETE /api/catalog/items` | Manajemen 16 kategori & 1.239 SKU master |
| **Projects** | `GET/POST/PATCH/DELETE /api/projects` | Manajemen daftar proyek & pembuatan BoM otomatis |
| **Extraction & Rules** | `POST /api/projects/extract-documents`, `POST /api/projects/evaluate-rules` | Ekstraksi WAVE/Lab + preview aturan & media filter |
| **BoM & Co-Pilot** | `POST/PATCH/DELETE /api/projects/{id}/bom...`, `POST .../copilot`, `POST .../regenerate-bom`, `POST .../approve` | Edit baris BoM, perintah cepat, rakit ulang, & persetujuan |
| **Pricing** | `POST /api/pricing/search`, `POST /api/pricing/apply-candidate` | Pencarian harga pasar bertingkat & simpan ke katalog |
| **Exports** | `GET /api/projects/{id}/export/{hpp.xlsx\|pfd.svg\|pfd.png\|proposal.docx\|proposal.pdf}` | Unduh seluruh keluaran teknik & komersial |
| **Settings** | `GET/PUT /api/settings` | Konfigurasi API Key AI/Serper & parameter harga |

### Hasil Pengujian Codebase Terbaru
- **Backend Automated Suite (`py -3.11 -m pytest tests -v`):** **`8 passed in 14.78s`** (`test_calculator.py`, `test_decision_engine.py`, `test_api_and_exports.py`, termasuk uji presisi Finns 96 CMD, Softener/Manganese rules, Zero-Price Guardrail, ekspor `.xlsx`/`.svg`/`.png`/`.docx`/`.pdf`, serta koneksi live `gemini-3.5-flash-lite` & `gemini-decision-1`).
- **Frontend Production Build (`npm.cmd run build`):** Exit code `0` (`7/7` rute terkompilasi).
- **Verifikasi Browser Live (`agent-browser.cmd`):** `/catalog` memuat `1239` baris (`brokenImgs: 0`), dashboard langsung terbuka di `/`, dan `/projects/new` menampilkan panel **Penentuan Media & Tabung Filter FRP** saat Hardness (`260 ppm`) & Fe (`0.8 ppm`) diisi (`0` console errors, `0` page errors).

---

## 10. Roadmap Pengembangan Tahap Selanjutnya (Sesuai Brief Plan)

Dua fitur lanjutan yang sudah dirumuskan arsitekturnya dan siap masuk tahap implementasi:

1. **Scraper Harga Mandiri (`psyb0t/stealthy-auto-browse`):**
   - Container Docker Camoufox (Firefox tanpa CDP) + Xvfb + PyAutoGUI + `noVNC` pada `127.0.0.1:8080` / `127.0.0.1:5900` dengan `AUTH_TOKEN` dan `asyncio.Lock`.
   - Terintegrasi ke `marketplace_search.py` lengkap dengan `detect_challenge` untuk *human handoff* via noVNC apabila situs target meminta login/verifikasi manusia, sambil tetap memanfaatkan `PriceCache` 14 hari & guardrail harga `< Rp 5.000`.
2. **Generator P&ID Teknis Standar ISA-5.1 Lengkap dengan Fitting:**
   - Mengembangkan `pid_symbols.py` & `pid_composer.py` bergaya CAD monokrom hitam-putih (garis vektor tajam dengan simbol pompa, vessel berarsir, rak membran tubular, katup `V-1..V-n`, Check Valve, `FCV`/`PCV`, flange, reducer, union/watermur, tee, Y-strainer, gelembung instrumen `LT`/`LC`/`PT`/`PC`/`FT`/`FC`/`AT`/`I/P`, dan tag pipa otomatis) sebagai SVG -> PNG untuk tampilan web maupun lampiran proposal.
