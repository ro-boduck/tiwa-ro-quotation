"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, FileSpreadsheet, FileText, Loader2, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import { CatalogImportPreviewResponse, CategoryBlock } from "@/lib/types";

export type PriceSourceOption = "SUPPLIER_PRICELIST" | "SUPPLIER_WRITTEN_QUOTE" | "MANUAL";

export function CatalogImportModal({
  open,
  categories,
  onClose,
  onExtracted,
}: {
  open: boolean;
  categories: CategoryBlock[];
  onClose: () => void;
  onExtracted: (
    preview: CatalogImportPreviewResponse,
    priceSource: PriceSourceOption
  ) => void;
}) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [defaultCat, setDefaultCat] = useState("");
  const [priceSource, setPriceSource] = useState<PriceSourceOption>("SUPPLIER_PRICELIST");
  const [ocrMode, setOcrMode] = useState<"auto" | "force_ocr">("auto");
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setError(null);
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  // Light-dismiss backdrop fallback for engines without closedBy
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const onCancel = (e: Event) => {
      if (extracting) {
        e.preventDefault();
        return;
      }
      onClose();
    };
    const onClick = (e: MouseEvent) => {
      if (extracting || e.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        rect.top <= e.clientY &&
        e.clientY <= rect.top + rect.height &&
        rect.left <= e.clientX &&
        e.clientX <= rect.left + rect.width;
      if (!inside) onClose();
    };
    dialog.addEventListener("cancel", onCancel);
    dialog.addEventListener("click", onClick);
    return () => {
      dialog.removeEventListener("cancel", onCancel);
      dialog.removeEventListener("click", onClick);
    };
  }, [extracting, onClose]);

  const handlePickFile = (picked: File | null) => {
    if (!picked) return;
    const ext = picked.name.split(".").pop()?.toLowerCase() || "";
    if (!["pdf", "xlsx", "xlsm", "docx"].includes(ext)) {
      setError("Format file tidak didukung. Gunakan PDF, XLSX/XLSM, atau DOCX.");
      return;
    }
    if (picked.size > 20 * 1024 * 1024) {
      setError("Ukuran file melebihi batas 20 MB.");
      return;
    }
    setError(null);
    setFile(picked);
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || extracting) return;
    setExtracting(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("default_category_code", defaultCat);
      fd.append("ocr_mode", ocrMode);
      const preview = await api.previewCatalogImport(fd);
      setFile(null);
      onExtracted(preview, priceSource);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Gagal mengekstrak dokumen katalog."
      );
    } finally {
      setExtracting(false);
    }
  };

  const fileExt = file?.name.split(".").pop()?.toLowerCase();

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: extracting ? "none" : "any" } as Record<string, string>)}
      aria-labelledby="import-catalog-dialog-title"
      className="catalog-dialog catalog-import-dialog"
    >
      <form onSubmit={handleAnalyze} className="p-6 space-y-5">
        <div className="flex items-center justify-between gap-3 pb-3 border-b border-[#E2E8F0]">
          <h2
            id="import-catalog-dialog-title"
            className="text-[15px] font-semibold text-[#0F172A]"
          >
            Impor Katalog Dokumen &amp; OCR
          </h2>
          <button
            type="button"
            disabled={extracting}
            onClick={onClose}
            aria-label="Tutup modal impor katalog"
            className="w-8 h-8 rounded-[8px] border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9] inline-flex items-center justify-center disabled:opacity-40"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>

        <p className="text-[14px] text-[#475569] leading-relaxed">
          Unggah daftar harga atau penawaran dalam PDF (termasuk hasil scan OCR), Excel, atau Word. Seluruh hasil akan masuk ke tahap review sebelum disimpan ke database.
        </p>

        {/* Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!extracting) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (!extracting) handlePickFile(e.dataTransfer.files?.[0] || null);
          }}
          className={`import-dropzone rounded-[12px] border border-dashed px-5 py-6 text-center transition-colors duration-150 ${
            dragging
              ? "border-[#3B3E95] bg-[#EEF2FF]/70"
              : file
                ? "border-[#CBD5E1] bg-[#F8FAFC]"
                : "border-[#CBD5E1] bg-[#FFFFFF] hover:border-[#3B3E95]/60 hover:bg-[#F8FAFC]/60"
          }`}
        >
          <input
            ref={inputRef}
            id="catalog-import-file"
            type="file"
            accept=".pdf,.xlsx,.xlsm,.docx"
            disabled={extracting}
            className="sr-only"
            onChange={(e) => {
              handlePickFile(e.target.files?.[0] || null);
              e.currentTarget.value = "";
            }}
          />

          {file ? (
            <div className="flex flex-col sm:flex-row items-center justify-between gap-3 text-left">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-10 h-10 rounded-[8px] bg-[#EEF2FF] text-[#3B3E95] flex items-center justify-center shrink-0">
                  {fileExt === "xlsx" || fileExt === "xlsm" ? (
                    <FileSpreadsheet className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
                  ) : (
                    <FileText className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
                  )}
                </div>
                <div className="min-w-0">
                  <div className="text-[14px] font-semibold text-[#0F172A] truncate">
                    {file.name}
                  </div>
                  <div className="text-[13px] text-[#64748B] tabular-nums">
                    {(file.size / 1024).toFixed(file.size > 1024 * 100 ? 0 : 1)} KB · Siap dianalisis
                  </div>
                </div>
              </div>
              <label
                htmlFor="catalog-import-file"
                className="tiwa-secondary-btn min-h-[34px] text-[13px] shrink-0"
              >
                Ganti file
              </label>
            </div>
          ) : (
            <label
              htmlFor="catalog-import-file"
              className="flex flex-col items-center gap-2 cursor-pointer"
            >
              <span className="w-10 h-10 rounded-[10px] bg-[#F1F5F9] text-[#3B3E95] inline-flex items-center justify-center">
                <Upload className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              </span>
              <span className="text-[14px] font-semibold text-[#0F172A]">
                Pilih atau jatuhkan dokumen katalog
              </span>
              <span className="text-[13px] text-[#64748B]">
                .pdf, .xlsx, .xlsm, .docx · Maksimal 20 MB
              </span>
            </label>
          )}
        </div>

        {/* Options */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label
              htmlFor="import-default-cat"
              className="block text-[13px] font-medium text-[#475569] mb-1.5"
            >
              Kategori default
            </label>
            <select
              id="import-default-cat"
              value={defaultCat}
              disabled={extracting}
              onChange={(e) => setDefaultCat(e.target.value)}
              className="tiwa-input text-[13px]"
            >
              <option value="">Deteksi otomatis per item</option>
              {categories.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="import-price-source"
              className="block text-[13px] font-medium text-[#475569] mb-1.5"
            >
              Sumber harga
            </label>
            <select
              id="import-price-source"
              value={priceSource}
              disabled={extracting}
              onChange={(e) => setPriceSource(e.target.value as PriceSourceOption)}
              className="tiwa-input text-[13px]"
            >
              <option value="SUPPLIER_PRICELIST">Pricelist supplier</option>
              <option value="SUPPLIER_WRITTEN_QUOTE">Penawaran tertulis</option>
              <option value="MANUAL">Input manual</option>
            </select>
          </div>
        </div>

        {/* Extraction Mode Segmented Toggle */}
        <fieldset className="min-w-0">
          <legend className="block text-[13px] font-medium text-[#475569] mb-1.5">
            Mode pembacaan dokumen PDF &amp; gambar
          </legend>
          <div className="import-seg-group grid grid-cols-2 gap-1.5 p-1 rounded-[10px] bg-[#F1F5F9] border border-[#E2E8F0]">
            <div>
              <input
                id="ocr-mode-auto"
                name="ocrMode"
                type="radio"
                value="auto"
                checked={ocrMode === "auto"}
                disabled={extracting}
                onChange={() => setOcrMode("auto")}
                className="sr-only import-seg-input"
              />
              <label htmlFor="ocr-mode-auto" className="import-seg-label">
                Otomatis (Teks &amp; OCR)
              </label>
            </div>
            <div>
              <input
                id="ocr-mode-force"
                name="ocrMode"
                type="radio"
                value="force_ocr"
                checked={ocrMode === "force_ocr"}
                disabled={extracting}
                onChange={() => setOcrMode("force_ocr")}
                className="sr-only import-seg-input"
              />
              <label htmlFor="ocr-mode-force" className="import-seg-label">
                Paksa OCR Vision PDF
              </label>
            </div>
          </div>
        </fieldset>

        {error && (
          <div
            role="alert"
            className="p-3 rounded-[8px] bg-[#FEE2E2] text-[#B91C1C] text-[13px] font-medium flex items-start gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-[#E2E8F0]">
          <button
            type="button"
            disabled={extracting}
            onClick={onClose}
            className="tiwa-secondary-btn min-h-[38px]"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={!file || extracting}
            className="tiwa-primary-btn min-h-[38px]"
          >
            {extracting && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            <span>{extracting ? "Mengekstrak..." : "Analisis & Review"}</span>
          </button>
        </div>
      </form>
    </dialog>
  );
}
