"use client";

import { useMemo, useState } from "react";
import { AlertCircle, ArrowLeft, Check, Loader2, Trash2, Upload } from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { api, formatRp } from "@/lib/api";
import {
  CatalogImportCandidate,
  CatalogImportConfirmResponse,
  CatalogImportPreviewResponse,
  CategoryBlock,
} from "@/lib/types";
import { PriceSourceOption } from "./CatalogImportModal";

type ReviewFilter = "all" | "new" | "update" | "warnings";

const EXTRACTOR_LABELS: Record<string, string> = {
  MULTIMODAL_OCR: "OCR Vision Multimodal",
  LLM_TABLE: "AI Table Parser",
  LLM_PDF_TEXT: "AI PDF Text Extractor",
  LLM_DOCX: "AI Word Extractor",
  DETERMINISTIC_XLSX: "Parser Excel Terstruktur",
  DETERMINISTIC_DOCX: "Parser Tabel Word",
  DETERMINISTIC_PDF: "Parser Tabel PDF",
  OCR_UNAVAILABLE: "OCR belum aktif",
};

export function CatalogImportReview({
  preview,
  initialPriceSource,
  categories,
  onCancel,
  onReupload,
  onCommitted,
}: {
  preview: CatalogImportPreviewResponse;
  initialPriceSource: PriceSourceOption;
  categories: CategoryBlock[];
  onCancel: () => void;
  onReupload: () => void;
  onCommitted: (result: CatalogImportConfirmResponse) => void;
}) {
  const [rows, setRows] = useState<CatalogImportCandidate[]>(preview.items);
  const [filter, setFilter] = useState<ReviewFilter>("all");
  const [conflictMode, setConflictMode] = useState<"upsert" | "skip_existing">("upsert");
  const [priceSource, setPriceSource] = useState<PriceSourceOption>(initialPriceSource);
  const [bulkCat, setBulkCat] = useState(categories[0]?.code || "09_MEMBRANE_HOUSING");
  const [committing, setCommitting] = useState(false);
  const [commitErr, setCommitErr] = useState<string | null>(null);

  const counts = useMemo(() => {
    const newCount = rows.filter((r) => r.match_status === "NEW").length;
    const updateCount = rows.filter((r) => r.match_status !== "NEW").length;
    const warningCount = rows.filter((r) => r.warnings.length > 0 || r.unit_cost <= 0).length;
    const selectedRows = rows.filter((r) => r.selected && r.standard_name.trim().length >= 2);
    const selectedNew = selectedRows.filter((r) => r.match_status === "NEW").length;
    const selectedUpdate = selectedRows.filter((r) => r.match_status !== "NEW").length;
    return {
      total: rows.length,
      newCount,
      updateCount,
      warningCount,
      selectedRows,
      selectedNew,
      selectedUpdate,
    };
  }, [rows]);

  const visibleRows = useMemo(() => {
    if (filter === "new") return rows.filter((r) => r.match_status === "NEW");
    if (filter === "update") return rows.filter((r) => r.match_status !== "NEW");
    if (filter === "warnings") return rows.filter((r) => r.warnings.length > 0 || r.unit_cost <= 0);
    return rows;
  }, [rows, filter]);

  const allVisibleSelected =
    visibleRows.length > 0 && visibleRows.every((r) => r.selected);

  const updateRow = (rowId: string, patch: Partial<CatalogImportCandidate>) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.row_id !== rowId) return r;
        const next = { ...r, ...patch };
        if ("unit_cost" in patch) {
          next.warnings = next.warnings.filter((w) => w !== "Harga Rp 0");
          if (next.unit_cost <= 0) {
            next.warnings = ["Harga Rp 0", ...next.warnings];
          }
        }
        return next;
      })
    );
  };

  const removeRow = (rowId: string) => {
    setRows((prev) => prev.filter((r) => r.row_id !== rowId));
  };

  const toggleAllVisible = (checked: boolean) => {
    const visibleIds = new Set(visibleRows.map((r) => r.row_id));
    setRows((prev) =>
      prev.map((r) => (visibleIds.has(r.row_id) ? { ...r, selected: checked } : r))
    );
  };

  const applyBulkCategory = () => {
    const selectedIds = new Set(counts.selectedRows.map((r) => r.row_id));
    if (!selectedIds.size) return;
    const catName = categories.find((c) => c.code === bulkCat)?.name || bulkCat;
    setRows((prev) =>
      prev.map((r) =>
        selectedIds.has(r.row_id)
          ? {
              ...r,
              category_code: bulkCat,
              category_name: catName,
              warnings: r.warnings.filter((w) => w !== "Kategori default, periksa ulang"),
            }
          : r
      )
    );
  };

  const handleConfirm = async () => {
    if (!counts.selectedRows.length || committing) return;
    setCommitting(true);
    setCommitErr(null);
    try {
      const result = await api.confirmCatalogImport({
        file_name: preview.file_name,
        price_source: priceSource,
        conflict_mode: conflictMode,
        ocr_used: preview.ocr_used,
        items: counts.selectedRows.map((r) => ({
          sku_code: r.sku_code.trim(),
          category_code: r.category_code,
          standard_name: r.standard_name.trim(),
          unit: r.unit.trim() || "pcs",
          unit_cost: Math.max(0, Number(r.unit_cost || 0)),
          default_shipping_cost: Math.max(0, Number(r.default_shipping_cost || 0)),
          aliases_json: r.aliases_json || [],
          matched_item_id: r.matched_item_id,
        })),
      });
      onCommitted(result);
    } catch (err: unknown) {
      setCommitErr(
        err instanceof Error ? err.message : "Gagal menyimpan hasil impor ke database."
      );
    } finally {
      setCommitting(false);
    }
  };

  const extractorLabel = EXTRACTOR_LABELS[preview.extractor_mode] || preview.extractor_mode;

  return (
    <div className="flex flex-col min-h-[100dvh] lg:h-[100dvh] bg-[#FFFFFF]">
      <WorkspaceTopbar
        title="Review Impor Katalog"
        leftExtra={
          <button
            type="button"
            onClick={onCancel}
            disabled={committing}
            aria-label="Kembali ke daftar katalog"
            className="w-[36px] h-[36px] rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F8FAFC] hover:text-[#0F172A] inline-flex items-center justify-center shrink-0"
          >
            <ArrowLeft className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        }
        right={
          <button
            type="button"
            onClick={onReupload}
            disabled={committing}
            className="tiwa-secondary-btn min-h-[38px] px-3 sm:px-4"
          >
            <Upload className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>
              Unggah<span className="hidden sm:inline"> Ulang</span>
            </span>
          </button>
        }
      />

      {/* Review Summary & Controls Toolbar */}
      <div className="border-b border-[#E2E8F0] px-5 md:px-8 py-4 bg-[#FFFFFF] shrink-0 space-y-3.5">
        <div className="flex flex-col lg:flex-row lg:items-baseline lg:justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold text-[#0F172A] truncate">
              {preview.file_name}
            </h2>
            <p className="mt-0.5 text-[13px] text-[#475569] tabular-nums">
              {preview.file_type} · {extractorLabel}
              {" · "}
              <strong className="font-semibold text-[#0F172A]">
                {counts.total} terdeteksi
              </strong>
              {" · "}
              {counts.newCount} baru · {counts.updateCount} update harga
              {counts.warningCount > 0 && (
                <>
                  {" · "}
                  <span className="font-semibold text-[#B45309]">
                    {counts.warningCount} perlu dicek
                  </span>
                </>
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <label htmlFor="review-price-source" className="sr-only">
              Sumber harga impor
            </label>
            <select
              id="review-price-source"
              value={priceSource}
              onChange={(e) => setPriceSource(e.target.value as PriceSourceOption)}
              className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0F172A]"
            >
              <option value="SUPPLIER_PRICELIST">Pricelist supplier</option>
              <option value="SUPPLIER_WRITTEN_QUOTE">Penawaran tertulis</option>
              <option value="MANUAL">Input manual</option>
            </select>

            <label htmlFor="review-conflict-mode" className="sr-only">
              Kebijakan SKU yang sudah ada
            </label>
            <select
              id="review-conflict-mode"
              value={conflictMode}
              onChange={(e) =>
                setConflictMode(e.target.value as "upsert" | "skip_existing")
              }
              className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0F172A]"
            >
              <option value="upsert">Update item yang cocok</option>
              <option value="skip_existing">Lewati yang sudah ada</option>
            </select>
          </div>
        </div>

        {/* Controls row: Tab filter & bulk category assignment */}
        <div className="flex flex-col xl:flex-row xl:items-center xl:justify-between gap-3">
          <div
            role="tablist"
            aria-label="Filter hasil review impor"
            className="inline-flex flex-wrap items-center gap-1 p-1 rounded-[10px] bg-[#F1F5F9] border border-[#E2E8F0] self-start"
          >
            {(
              [
                { id: "all", label: `Semua (${counts.total})` },
                { id: "new", label: `Baru (${counts.newCount})` },
                { id: "update", label: `Update (${counts.updateCount})` },
                { id: "warnings", label: `Perlu Cek (${counts.warningCount})` },
              ] as const
            ).map((tab) => {
              const active = filter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setFilter(tab.id)}
                  className={`h-8 px-3 rounded-[7px] text-[13px] tabular-nums transition-colors duration-150 ${
                    active
                      ? "bg-white text-[#3B3E95] font-semibold shadow-sm"
                      : "text-[#475569] font-medium hover:text-[#0F172A]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <label htmlFor="bulk-cat-select" className="text-[13px] text-[#475569] shrink-0">
              Ubah kategori terpilih:
            </label>
            <select
              id="bulk-cat-select"
              value={bulkCat}
              onChange={(e) => setBulkCat(e.target.value)}
              className="h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px] text-[#0F172A] max-w-[260px] min-w-0"
            >
              {categories.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={applyBulkCategory}
              disabled={counts.selectedRows.length === 0}
              className="tiwa-secondary-btn min-h-[36px] text-[13px] disabled:opacity-40"
            >
              Terapkan
            </button>
          </div>
        </div>

        {preview.notices.length > 0 && (
          <div
            role={preview.total_detected === 0 ? "alert" : "status"}
            className={`px-3.5 py-2.5 rounded-[8px] border text-[13px] ${
              preview.total_detected === 0
                ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
            }`}
          >
            {preview.notices.join(" · ")}
          </div>
        )}

        {commitErr && (
          <div
            role="alert"
            className="px-3.5 py-2.5 rounded-[8px] border border-[#FECACA] bg-[#FEE2E2] text-[#B91C1C] text-[13px] font-medium flex items-center gap-2"
          >
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{commitErr}</span>
          </div>
        )}
      </div>

      {/* Review Table */}
      {visibleRows.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <p className="text-[15px] font-semibold text-[#0F172A]">
            {rows.length === 0
              ? "Tidak ada item hasil ekstraksi"
              : "Tidak ada baris pada filter ini"}
          </p>
          <p className="mt-1.5 max-w-[46ch] text-[14px] text-[#475569]">
            {rows.length === 0
              ? "Coba mode Paksa OCR Vision atau periksa kembali format kolom pada dokumen Anda."
              : "Pilih tab filter lain untuk melihat item hasil ekstraksi."}
          </p>
          {rows.length === 0 ? (
            <button
              type="button"
              onClick={onReupload}
              className="mt-4 tiwa-secondary-btn"
            >
              Unggah File Lain
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setFilter("all")}
              className="mt-4 tiwa-secondary-btn"
            >
              Tampilkan Semua Item
            </button>
          )}
        </div>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-label="Tabel review item hasil impor katalog"
          className="catalog-table-wrap review-table-wrap bg-[#FFFFFF]"
        >
          <table className="catalog-table review-table">
            <colgroup>
              <col className="w-[48px]" />
              <col />
              <col className="w-[240px]" />
              <col className="w-[96px]" />
              <col className="w-[205px]" />
              <col className="w-[56px]" />
            </colgroup>
            <thead>
              <tr>
                <th className="py-3 pl-5 md:pl-8 pr-2">
                  <input
                    type="checkbox"
                    aria-label="Pilih semua item di tampilan ini"
                    checked={allVisibleSelected}
                    onChange={(e) => toggleAllVisible(e.target.checked)}
                    className="w-4 h-4 accent-[#3B3E95]"
                  />
                </th>
                <th className="py-3 px-3">Komponen, SKU &amp; Status</th>
                <th className="py-3 px-3">Kategori</th>
                <th className="py-3 px-3">Satuan</th>
                <th className="py-3 px-3 text-right">Harga Modal (Rp)</th>
                <th className="py-3 pl-2 pr-5 md:pr-8 text-right">Hapus</th>
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row) => {
                const isUpdate = row.match_status !== "NEW";
                const priceDiff =
                  isUpdate && row.existing_unit_cost !== null
                    ? row.unit_cost - row.existing_unit_cost
                    : null;

                return (
                  <tr
                    key={row.row_id}
                    className={`catalog-row ${
                      row.selected ? "bg-white hover:bg-[#F8FAFC]" : "bg-[#F8FAFC]/60 opacity-65"
                    }`}
                  >
                    <td className="py-3 pl-5 md:pl-8 pr-2 align-top">
                      <input
                        type="checkbox"
                        aria-label={`Pilih ${row.standard_name}`}
                        checked={row.selected}
                        onChange={(e) =>
                          updateRow(row.row_id, { selected: e.target.checked })
                        }
                        className="w-4 h-4 mt-2.5 accent-[#3B3E95]"
                      />
                    </td>

                    <td className="catalog-cell-item py-3 px-3 align-top">
                      <div className="space-y-1.5 min-w-0">
                        <input
                          type="text"
                          value={row.standard_name}
                          aria-label={`Nama komponen ${row.sku_code}`}
                          onChange={(e) =>
                            updateRow(row.row_id, { standard_name: e.target.value })
                          }
                          className="w-full h-9 px-2.5 rounded-[7px] border border-[#E2E8F0] hover:border-[#CBD5E1] bg-white text-[14px] font-semibold text-[#0F172A]"
                        />

                        <div className="flex flex-wrap items-center gap-2 text-[13px]">
                          <input
                            type="text"
                            value={row.sku_code}
                            aria-label={`Kode SKU untuk ${row.standard_name}`}
                            onChange={(e) =>
                              updateRow(row.row_id, { sku_code: e.target.value })
                            }
                            className="w-40 h-7 px-2 rounded-[6px] border border-[#E2E8F0] bg-[#F8FAFC] mono-num text-[13px] text-[#3B3E95]"
                          />

                          <span
                            className={`font-medium ${
                              isUpdate ? "text-[#3B3E95]" : "text-[#15803D]"
                            }`}
                          >
                            {isUpdate
                              ? row.match_status === "UPDATE_BY_SKU"
                                ? "Update (cocok SKU)"
                                : "Update (cocok nama)"
                              : "Item baru"}
                          </span>

                          {row.source_ref && (
                            <span
                              title={row.raw_excerpt || row.source_ref}
                              className="text-[#64748B] truncate max-w-[260px]"
                            >
                              {row.source_ref}
                            </span>
                          )}
                        </div>

                        {row.warnings.length > 0 && (
                          <div className="text-[13px] font-medium text-[#B45309]">
                            Perlu cek: {row.warnings.join(" · ")}
                          </div>
                        )}
                      </div>
                    </td>

                    <td data-label="Kategori" className="py-3 px-3 align-top">
                      <select
                        value={row.category_code}
                        aria-label={`Kategori untuk ${row.standard_name}`}
                        onChange={(e) => {
                          const code = e.target.value;
                          const name =
                            categories.find((c) => c.code === code)?.name || code;
                          updateRow(row.row_id, {
                            category_code: code,
                            category_name: name,
                            warnings: row.warnings.filter(
                              (w) => w !== "Kategori default, periksa ulang"
                            ),
                          });
                        }}
                        className="w-full h-9 px-2.5 rounded-[7px] border border-[#E2E8F0] bg-white text-[13px] text-[#0F172A]"
                      >
                        {categories.map((c) => (
                          <option key={c.code} value={c.code}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    </td>

                    <td data-label="Satuan" className="py-3 px-3 align-top">
                      <input
                        type="text"
                        value={row.unit}
                        aria-label={`Satuan untuk ${row.standard_name}`}
                        onChange={(e) => updateRow(row.row_id, { unit: e.target.value })}
                        className="w-20 h-9 px-2.5 rounded-[7px] border border-[#E2E8F0] bg-white text-[13px] text-[#0F172A]"
                      />
                    </td>

                    <td data-label="Harga Modal" className="py-3 px-3 align-top text-right">
                      <div className="inline-flex flex-col items-end gap-1">
                        <input
                          type="number"
                          min={0}
                          value={row.unit_cost}
                          aria-label={`Harga modal ${row.standard_name}`}
                          onChange={(e) =>
                            updateRow(row.row_id, {
                              unit_cost: Math.max(0, Number(e.target.value || 0)),
                            })
                          }
                          className="w-40 h-9 px-2.5 text-right rounded-[7px] border border-[#E2E8F0] bg-white text-[14px] font-semibold tabular-nums text-[#0F172A]"
                        />
                        <div className="text-[13px] text-[#64748B] tabular-nums">
                          {formatRp(row.unit_cost)}
                          {priceDiff !== null && row.existing_unit_cost !== null && (
                            <span className="block text-[13px] text-[#475569]">
                              Lama: {formatRp(row.existing_unit_cost)}
                            </span>
                          )}
                        </div>
                      </div>
                    </td>

                    <td data-label="Hapus" className="py-3 pl-2 pr-5 md:pr-8 align-top text-right">
                      <button
                        type="button"
                        onClick={() => removeRow(row.row_id)}
                        aria-label={`Hapus baris ${row.standard_name}`}
                        title="Hapus dari daftar review"
                        className="w-9 h-9 rounded-[7px] text-[#64748B] hover:bg-[#FEE2E2] hover:text-[#B91C1C] inline-flex items-center justify-center"
                      >
                        <Trash2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Pinned Confirmation Footer */}
      <div className="sticky bottom-0 z-20 border-t border-[#E2E8F0] bg-[#F8FAFC] px-5 md:px-8 py-3.5 shrink-0 flex flex-wrap items-center justify-between gap-3">
        <div className="text-[13px] text-[#475569] tabular-nums">
          <strong className="font-semibold text-[#0F172A]">
            {counts.selectedRows.length} item dipilih
          </strong>{" "}
          ({counts.selectedNew} baru,{" "}
          {conflictMode === "skip_existing"
            ? `${counts.selectedUpdate} dilewati`
            : `${counts.selectedUpdate} diperbarui`}
          )
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            disabled={committing}
            onClick={onCancel}
            className="tiwa-secondary-btn min-h-[40px]"
          >
            Batal
          </button>
          <button
            type="button"
            disabled={counts.selectedRows.length === 0 || committing}
            onClick={handleConfirm}
            className="tiwa-primary-btn min-h-[40px]"
          >
            {committing ? (
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
            ) : (
              <Check className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
            )}
            <span>
              {committing
                ? "Menyimpan ke Database..."
                : `Konfirmasi Masuk Database (${counts.selectedRows.length})`}
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}
