# TiWA BIOWATER™ — Otomasi Penawaran & BoM Sistem Reverse Osmosis

Aplikasi Web Internal untuk **PT Tirtamakmur Wisesa Abadi (TiWA)** yang mengotomatisasi perakitan BoM 16 kategori, kalkulasi HPP/Lump-Sum, pencarian harga marketplace, diagram PFD, dan ekspor Proposal `BIOWATER™` (`.xlsx`, `.docx`, `.pdf`).

## Cara Menjalankan Secara Lokal (Windows)

### 1. Backend (FastAPI + SQLite/PostgreSQL)
```powershell
cd backend
py -3.11 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
*(Database SQLite `backend/data/tiwa_ro.db` beserta 263 SKU katalog dan 3 proyek historis TiWA terisi otomatis pada start pertama).*

### 2. Frontend (Next.js)
```powershell
cd frontend
npm.cmd run dev
```
Buka `http://localhost:3000`.

## Pengujian Otomatis
```powershell
cd backend
py -3.11 -m pytest tests -v
```
