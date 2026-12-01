"use client";

import "./catalog.css";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Package,
  Plus,
  Search,
  Upload,
  X,
} from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import {
  CatalogImportModal,
  PriceSourceOption,
} from "@/components/catalog/CatalogImportModal";
import { CatalogImportReview } from "@/components/catalog/CatalogImportReview";
import { api, formatRp } from "@/lib/api";
import {
  CatalogImportConfirmResponse,
  CatalogImportPreviewResponse,
  CategoryBlock,
  MasterItem,
} from "@/lib/types";

type SortOption = "default" | "name_asc" | "cost_desc" | "cost_asc";

const SelectedContent = "selectedcontent" as unknown as React.ElementType;

const PRICE_SOURCE_LABELS: Record<string, string> = {
  HISTORICAL_HPP: "Historis HPP",
  SUPPLIER_PRICELIST: "Pricelist supplier",
  SUPPLIER_WRITTEN_QUOTE: "Penawaran tertulis",
  MANUAL: "Input manual",
  TOKOPEDIA: "Marketplace",
};

function formatPriceSource(raw?: string | null): string {
  if (!raw) return "Belum ada data";
  if (PRICE_SOURCE_LABELS[raw]) return PRICE_SOURCE_LABELS[raw];
  return raw
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function getPageNumbers(current: number, total: number): (number | "...")[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const pages: (number | "...")[] = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);
  if (start > 2) pages.push("...");
  for (let p = start; p <= end; p++) pages.push(p);
  if (end < total - 1) pages.push("...");
  pages.push(total);
  return pages;
}

export default function CatalogPage() {
  const [allItems, setAllItems] = useState<MasterItem[]>([]);
  const [categories, setCategories] = useState<CategoryBlock[]>([]);
  const [q, setQ] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("default");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add SKU light-dismiss native dialog state
  const addDialogRef = useRef<HTMLDialogElement | null>(null);
  const [newSku, setNewSku] = useState("");
  const [newName, setNewName] = useState("");
  const [newCat, setNewCat] = useState("09_MEMBRANE_HOUSING");
  const [newCost, setNewCost] = useState(0);
  const [creating, setCreating] = useState(false);
  const [createErr, setCreateErr] = useState<string | null>(null);

  const [savingId, setSavingId] = useState<number | null>(null);
  const [flashedId, setFlashedId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [supportsBaseSelect, setSupportsBaseSelect] = useState(false);

  // Bulk document import + review phase state
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importPreview, setImportPreview] = useState<CatalogImportPreviewResponse | null>(null);
  const [importPriceSource, setImportPriceSource] =
    useState<PriceSourceOption>("SUPPLIER_PRICELIST");

  useEffect(() => {
    setSupportsBaseSelect(
      typeof CSS !== "undefined" &&
        typeof CSS.supports === "function" &&
        CSS.supports("appearance", "base-select")
    );
  }, []);

  const load = async (query = "") => {
    setLoading(true);
    setError(null);
    try {
      const [resItems, resCats] = await Promise.all([
        api.getCatalogItems(query, ""),
        categories.length ? Promise.resolve(categories) : api.getCategories(),
      ]);
      setAllItems(resItems);
      if (!categories.length) setCategories(resCats);
      setPage(1);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal memuat katalog master");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load("");
    const onAuthChanged = () => load("");
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Mandatory fallback for browsers without native closedBy support on <dialog>
  useEffect(() => {
    const dialog = addDialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;

    const handleBackdropClick = (event: MouseEvent) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) dialog.close();
    };

    dialog.addEventListener("click", handleBackdropClick);
    return () => dialog.removeEventListener("click", handleBackdropClick);
  }, []);

  const openAddDialog = () => {
    setCreateErr(null);
    addDialogRef.current?.showModal();
  };

  const closeAddDialog = () => {
    addDialogRef.current?.close();
  };

  const sortedCategories = useMemo(
    () => [...categories].sort((a, b) => a.order - b.order),
    [categories]
  );

  const filteredItems = useMemo(() => {
    const queryLower = q.trim().toLowerCase();
    const list = allItems.filter((it) => {
      if (catFilter && it.category_code !== catFilter) return false;
      if (!queryLower) return true;
      return (
        it.standard_name.toLowerCase().includes(queryLower) ||
        it.sku_code.toLowerCase().includes(queryLower) ||
        it.category_name.toLowerCase().includes(queryLower) ||
        (it.aliases_json || []).some((a) => a.toLowerCase().includes(queryLower))
      );
    });

    if (sortBy === "name_asc") {
      return [...list].sort((a, b) =>
        a.standard_name.localeCompare(b.standard_name, "id-ID")
      );
    }
    if (sortBy === "cost_desc") {
      return [...list].sort((a, b) => b.unit_cost - a.unit_cost);
    }
    if (sortBy === "cost_asc") {
      return [...list].sort((a, b) => a.unit_cost - b.unit_cost);
    }
    return list;
  }, [allItems, catFilter, q, sortBy]);

  const totalItems = filteredItems.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(page, totalPages);

  const paginatedItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filteredItems.slice(start, start + pageSize);
  }, [filteredItems, safePage, pageSize]);

  const startIdx = totalItems === 0 ? 0 : (safePage - 1) * pageSize + 1;
  const endIdx = Math.min(safePage * pageSize, totalItems);
  const pageNumbers = useMemo(
    () => getPageNumbers(safePage, totalPages),
    [safePage, totalPages]
  );

  const hasActiveFilter = Boolean(q.trim() || catFilter || sortBy !== "default");

  const resetFilters = () => {
    setQ("");
    setCatFilter("");
    setSortBy("default");
    setPage(1);
  };

  const handlePriceUpdate = async (item: MasterItem, unitCost: number) => {
    if (!Number.isFinite(unitCost) || unitCost < 0) return;
    setSavingId(item.id);
    setActionErr(null);
    try {
      const updated = await api.updateCatalogItem(item.id, { unit_cost: unitCost });
      setAllItems((prev) => prev.map((x) => (x.id === item.id ? updated : x)));
      setFlashedId(item.id);
      setFeedback(`Harga modal "${item.standard_name}" diperbarui`);
      window.setTimeout(() => setFlashedId(null), 700);
      window.setTimeout(() => setFeedback(null), 3000);
    } catch (e: unknown) {
      setActionErr(
        e instanceof Error ? e.message : "Gagal memperbarui harga modal."
      );
    } finally {
      setSavingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSku.trim() || !newName.trim() || creating) return;
    setCreating(true);
    setCreateErr(null);
    try {
      await api.createCatalogItem({
        sku_code: newSku.trim(),
        category_code: newCat,
        standard_name: newName.trim(),
        unit_cost: newCost,
      });
      closeAddDialog();
      setNewSku("");
      setNewName("");
      setNewCost(0);
      setFeedback("SKU baru berhasil ditambahkan ke katalog");
      window.setTimeout(() => setFeedback(null), 3000);
      await load("");
    } catch (err: unknown) {
      setCreateErr(
        err instanceof Error ? err.message : "Gagal menambahkan SKU baru."
      );
    } finally {
      setCreating(false);
    }
  };

  const handleImportCommitted = async (res: CatalogImportConfirmResponse) => {
    setImportPreview(null);
    const parts: string[] = [];
    if (res.created_count > 0) parts.push(`${res.created_count} item baru ditambahkan`);
    if (res.updated_count > 0) parts.push(`${res.updated_count} item diperbarui`);
    if (res.skipped_count > 0) parts.push(`${res.skipped_count} dilewati`);
    setFeedback(
      `Impor "${res.file_name}" selesai: ${parts.join(", ") || `${res.total_committed} item diproses`}`
    );
    window.setTimeout(() => setFeedback(null), 5000);
    await load("");
  };

  if (importPreview) {
    return (
      <>
        <CatalogImportReview
          preview={importPreview}
          initialPriceSource={importPriceSource}
          categories={sortedCategories}
          onCancel={() => setImportPreview(null)}
          onReupload={() => setImportModalOpen(true)}
          onCommitted={handleImportCommitted}
        />
        <CatalogImportModal
          open={importModalOpen}
          categories={sortedCategories}
          onClose={() => setImportModalOpen(false)}
          onExtracted={(preview, src) => {
            setImportModalOpen(false);
            setImportPriceSource(src);
            setImportPreview(preview);
          }}
        />
      </>
    );
  }

  return (
    <div className="flex flex-col h-[100dvh] bg-[#FFFFFF]">
      <WorkspaceTopbar
        title="Katalog Komponen"
        right={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setImportModalOpen(true)}
              className="tiwa-secondary-btn min-h-[38px] px-3 sm:px-4"
            >
              <Upload className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <span>
                Impor<span className="hidden sm:inline"> Dokumen</span>
              </span>
            </button>
            <button
              type="button"
              onClick={openAddDialog}
              className="tiwa-primary-btn min-h-[38px] px-3 sm:px-4"
            >
              <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
              <span>
                Tambah<span className="hidden sm:inline"> SKU</span>
              </span>
            </button>
          </div>
        }
      />

      {/* Unified Full-Bleed Filter & Search Toolbar */}
      <div className="border-b border-[#E2E8F0] px-5 md:px-8 py-3.5 bg-[#FFFFFF] shrink-0 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center gap-3">
          <div className="relative flex-1 min-w-0">
            <label htmlFor="catalog-search" className="sr-only">
              Cari nama komponen, SKU, atau alias
            </label>
            <Search
              className="w-4 h-4 text-[#64748B] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <input
              id="catalog-search"
              type="text"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Cari komponen, SKU, atau alias"
              className="w-full h-10 pl-10 pr-9 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[14px] bg-white text-[#0F172A] placeholder:text-[#64748B]"
            />
            {q && (
              <button
                type="button"
                onClick={() => {
                  setQ("");
                  setPage(1);
                }}
                aria-label="Bersihkan pencarian"
                className="w-7 h-7 rounded-md text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] absolute right-1.5 top-1/2 -translate-y-1/2 inline-flex items-center justify-center"
              >
                <X className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto lg:shrink-0 min-w-0">
            <div className="relative w-full sm:w-auto min-w-0">
              <label htmlFor="catalog-category-select" className="sr-only">
                Filter kategori komponen
              </label>
              <select
                id="catalog-category-select"
                name="category"
                value={catFilter}
                onChange={(e) => {
                  setCatFilter(e.target.value);
                  setPage(1);
                }}
                className="tiwa-select w-full sm:w-[260px] h-10 appearance-none pl-3.5 pr-9 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[13px] font-medium text-[#0F172A] bg-white"
              >
                {supportsBaseSelect && (
                  <button type="button" className="tiwa-select-btn">
                    <SelectedContent className="tiwa-select-value" />
                  </button>
                )}
                <option value="">Semua kategori</option>
                {sortedCategories.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
              <ChevronDown
                className="tiwa-select-fallback-icon w-4 h-4 text-[#64748B] pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                strokeWidth={1.75}
                aria-hidden="true"
              />
            </div>

            <div className="relative flex-1 sm:flex-none min-w-0">
              <label htmlFor="catalog-sort" className="sr-only">
                Urutkan komponen
              </label>
              <select
                id="catalog-sort"
                name="sort"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as SortOption);
                  setPage(1);
                }}
                className="tiwa-select w-full sm:w-[168px] h-10 appearance-none pl-3.5 pr-9 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[13px] font-medium text-[#0F172A] bg-white"
              >
                <option value="default">Urutan bawaan</option>
                <option value="name_asc">Nama A ke Z</option>
                <option value="cost_desc">Harga tertinggi</option>
                <option value="cost_asc">Harga terendah</option>
              </select>
              <ChevronDown
                className="tiwa-select-fallback-icon w-4 h-4 text-[#64748B] pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                strokeWidth={1.75}
                aria-hidden="true"
              />
            </div>

            <button
              type="button"
              onClick={resetFilters}
              disabled={!hasActiveFilter}
              aria-hidden={!hasActiveFilter || undefined}
              tabIndex={hasActiveFilter ? 0 : -1}
              className={`h-10 px-3 rounded-[8px] text-[13px] font-medium text-[#3B3E95] hover:bg-[#EEF2FF] transition-colors duration-150 ${
                hasActiveFilter
                  ? "inline-flex items-center"
                  : "hidden lg:inline-flex lg:items-center lg:invisible lg:pointer-events-none"
              }`}
            >
              Reset
            </button>
          </div>
        </div>

        {(feedback || actionErr) && (
          <div className="space-y-2">
            {feedback && (
              <div
                role="status"
                className="px-3.5 py-2.5 rounded-[8px] border border-[#86EFAC] bg-[#DCFCE7] text-[#15803D] text-[13px] font-medium flex items-center gap-2"
              >
                <CheckCircle2 className="w-4 h-4 shrink-0" strokeWidth={2} aria-hidden="true" />
                <span>{feedback}</span>
              </div>
            )}
            {actionErr && (
              <div
                role="alert"
                className="px-3.5 py-2.5 rounded-[8px] border border-[#FECACA] bg-[#FEE2E2] text-[#B91C1C] text-[13px] font-medium flex items-center justify-between gap-2"
              >
                <span className="flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>{actionErr}</span>
                </span>
                <button
                  type="button"
                  onClick={() => setActionErr(null)}
                  className="text-[13px] font-semibold underline"
                >
                  Tutup
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Main Content Area: Full-Bleed Table */}
      {loading && (
        <div className="flex-1 flex items-center justify-center gap-2.5 text-[14px] text-[#475569] px-6">
          <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
          <span>Memuat daftar komponen katalog master...</span>
        </div>
      )}

      {!loading && error && (
        <div className="flex-1 flex items-center justify-center p-6">
          <div
            role="alert"
            className="max-w-[520px] w-full bg-[#FEE2E2] border border-[#FECACA] rounded-[12px] p-5 flex flex-wrap items-center justify-between gap-3 text-[14px] text-[#B91C1C]"
          >
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>{error}</span>
            </div>
            <button type="button" onClick={() => load("")} className="tiwa-secondary-btn">
              Muat Ulang
            </button>
          </div>
        </div>
      )}

      {!loading && !error && totalItems === 0 && (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <p className="text-[15px] font-semibold text-[#0F172A]">
            {q.trim()
              ? `Tidak ada SKU untuk "${q}"`
              : "Belum ada SKU di kategori ini"}
          </p>
          <p className="mt-1.5 max-w-[44ch] text-[14px] text-[#475569]">
            Ubah pencarian, pilih kategori lain, atau tambah SKU.
          </p>
          {hasActiveFilter && (
            <button
              type="button"
              onClick={resetFilters}
              className="mt-4 tiwa-secondary-btn"
            >
              Tampilkan Semua Komponen
            </button>
          )}
        </div>
      )}

      {!loading && !error && totalItems > 0 && (
        <>
          <div
            tabIndex={0}
            role="region"
            aria-label="Daftar SKU komponen katalog master"
            className="catalog-table-wrap bg-[#FFFFFF]"
          >
            <table className="catalog-table">
              <colgroup>
                <col />
                <col className="w-[240px] xl:w-[280px]" />
                <col className="w-[160px]" />
                <col className="w-[205px]" />
              </colgroup>
              <thead>
                <tr>
                  <th className="py-3 pl-5 md:pl-8 pr-4">Komponen &amp; SKU</th>
                  <th className="py-3 px-4">Kategori</th>
                  <th className="py-3 px-4">Sumber Harga</th>
                  <th className="py-3 pl-4 pr-5 md:pr-8 text-right">
                    Harga Modal (Rp)
                  </th>
                </tr>
              </thead>
              <tbody>
                {paginatedItems.map((it) => {
                  const metaTitle = `${it.sku_code} · ${it.unit}${
                    it.aliases_json?.length
                      ? ` · Alias: ${it.aliases_json.join(", ")}`
                      : ""
                  }`;
                  return (
                  <tr
                    key={it.id}
                    className={`catalog-row ${
                      flashedId === it.id
                        ? "animate-flash-confirm"
                        : "hover:bg-[#F8FAFC]"
                    }`}
                  >
                    <td className="catalog-cell-item py-3.5 pl-5 md:pl-8 pr-4">
                      <div className="flex items-start gap-3.5 min-w-0">
                        {it.product_image_path ? (
                          <img
                            src={it.product_image_path}
                            alt={it.standard_name}
                            width={44}
                            height={44}
                            className="w-11 h-11 object-contain rounded-[8px] border border-[#E2E8F0] bg-white shrink-0"
                          />
                        ) : (
                          <div className="w-11 h-11 rounded-[8px] bg-[#F8FAFC] border border-[#E2E8F0] flex items-center justify-center shrink-0">
                            <Package
                              className="w-4 h-4 text-[#94A3B8]"
                              strokeWidth={1.75}
                              aria-hidden="true"
                            />
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <div
                            title={it.standard_name}
                            className="text-[14px] font-semibold text-[#0F172A] leading-snug line-clamp-2 [overflow-wrap:anywhere]"
                          >
                            {it.standard_name}
                          </div>
                          <div
                            title={metaTitle}
                            className="mt-1 text-[13px] text-[#475569] truncate"
                          >
                            <span className="mono-num text-[#3B3E95]">
                              {it.sku_code}
                            </span>{" "}
                            · {it.unit}
                            {it.aliases_json?.length > 0 &&
                              ` · Alias: ${it.aliases_json.join(", ")}`}
                          </div>
                        </div>
                      </div>
                    </td>

                    <td
                      data-label="Kategori"
                      className="py-3.5 px-4 text-[13px] text-[#475569]"
                    >
                      <span title={it.category_name} className="line-clamp-2">
                        {it.category_name}
                      </span>
                    </td>

                    <td
                      data-label="Sumber Harga"
                      className="py-3.5 px-4 text-[13px] text-[#475569] whitespace-nowrap"
                    >
                      {formatPriceSource(it.price_source)}
                    </td>

                    <td
                      data-label="Harga Modal"
                      className="py-3.5 pl-4 pr-5 md:pr-8 text-right"
                    >
                      <div className="inline-flex flex-col items-end gap-1">
                        <div className="inline-flex items-center gap-1.5">
                          <span className="w-4 h-4 inline-flex items-center justify-center shrink-0">
                            {savingId === it.id && (
                              <Loader2
                                className="w-3.5 h-3.5 animate-spin text-[#3B3E95]"
                                aria-hidden="true"
                              />
                            )}
                          </span>
                          <input
                            key={`${it.id}-${it.unit_cost}`}
                            type="number"
                            min={0}
                            aria-label={`Harga modal ${it.standard_name}`}
                            defaultValue={it.unit_cost}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") {
                                e.currentTarget.blur();
                              } else if (e.key === "Escape") {
                                e.currentTarget.value = String(it.unit_cost);
                                e.currentTarget.blur();
                              }
                            }}
                            onBlur={(e) => {
                              const v = Number(e.target.value || 0);
                              if (v !== it.unit_cost) handlePriceUpdate(it, v);
                            }}
                            className="w-36 text-right px-2.5 h-9 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[14px] tabular-nums font-semibold text-[#0F172A] bg-white"
                          />
                        </div>
                        <span className="text-[13px] text-[#64748B] tabular-nums">
                          {formatRp(it.unit_cost)}
                        </span>
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pinned Bottom Summary & Pagination */}
          <div className="border-t border-[#E2E8F0] bg-[#FFFFFF] px-5 md:px-8 py-3 shrink-0 flex flex-wrap items-center justify-between gap-3 text-[13px]">
            <div className="flex items-center gap-3 text-[#475569] tabular-nums">
              <span>
                Menampilkan{" "}
                <strong className="font-semibold text-[#0F172A]">
                  {startIdx} sampai {endIdx}
                </strong>{" "}
                dari {totalItems.toLocaleString("id-ID")} komponen
              </span>

              <label htmlFor="catalog-page-size" className="sr-only">
                Item per halaman
              </label>
              <div className="relative">
                <select
                  id="catalog-page-size"
                  name="pageSize"
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="tiwa-select tiwa-select--sm w-[104px] h-8 appearance-none pl-2.5 pr-8 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[6px] text-[13px] font-medium text-[#0F172A] bg-white tabular-nums"
                >
                  <option value={20}>20 / hal</option>
                  <option value={25}>25 / hal</option>
                  <option value={50}>50 / hal</option>
                  <option value={100}>100 / hal</option>
                </select>
                <ChevronDown
                  className="tiwa-select-fallback-icon w-3.5 h-3.5 text-[#64748B] pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              </div>
            </div>

            {totalPages > 1 && (
              <nav
                aria-label="Navigasi halaman katalog"
                className="flex flex-wrap items-center gap-1.5"
              >
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 h-8 px-2.5 rounded-[6px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0F172A] hover:bg-[#F8FAFC] disabled:opacity-40"
                >
                  <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                  <span className="hidden sm:inline">Sebelumnya</span>
                </button>

                <div className="flex flex-wrap items-center gap-1">
                  {pageNumbers.map((pn, idx) =>
                    pn === "..." ? (
                      <span key={`dots-${idx}`} className="px-1.5 text-[#64748B]">
                        ...
                      </span>
                    ) : (
                      <button
                        type="button"
                        key={pn}
                        aria-current={safePage === pn ? "page" : undefined}
                        onClick={() => setPage(pn)}
                        className={`min-w-[32px] h-8 px-2 rounded-[6px] border text-[13px] tabular-nums transition-colors duration-150 ${
                          safePage === pn
                            ? "bg-[#3B3E95] text-white border-[#3B3E95] font-semibold"
                            : "bg-white text-[#475569] border-[#E2E8F0] hover:border-[#CBD5E1] hover:text-[#0F172A]"
                        }`}
                      >
                        {pn}
                      </button>
                    )
                  )}
                </div>

                <button
                  type="button"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="inline-flex items-center gap-1 h-8 px-2.5 rounded-[6px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0F172A] hover:bg-[#F8FAFC] disabled:opacity-40"
                >
                  <span className="hidden sm:inline">Berikutnya</span>
                  <ChevronRight className="w-4 h-4" aria-hidden="true" />
                </button>
              </nav>
            )}
          </div>
        </>
      )}

      {/* Light-Dismiss Native Modal for Adding SKU */}
      <dialog
        ref={addDialogRef}
        {...({ closedby: "any" } as Record<string, string>)}
        aria-labelledby="add-sku-dialog-title"
        className="catalog-dialog"
      >
        <form onSubmit={handleCreate} className="p-6 space-y-5">
          <div className="flex items-center justify-between gap-3 pb-3 border-b border-[#E2E8F0]">
            <h2
              id="add-sku-dialog-title"
              className="text-[15px] font-semibold text-[#0F172A]"
            >
              Tambah Komponen ke Katalog
            </h2>
            <button
              type="button"
              onClick={closeAddDialog}
              aria-label="Tutup modal tambah SKU"
              className="w-8 h-8 rounded-[8px] border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9] inline-flex items-center justify-center"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>

          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label
                  htmlFor="new-sku"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Kode SKU
                </label>
                <input
                  id="new-sku"
                  value={newSku}
                  onChange={(e) => setNewSku(e.target.value)}
                  placeholder="TIWA-VALVE-01"
                  className="tiwa-input mono-num text-[14px]"
                  required
                />
              </div>

              <div>
                <label
                  htmlFor="new-cost"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Harga Modal (Rp)
                </label>
                <input
                  id="new-cost"
                  type="number"
                  min={0}
                  value={newCost}
                  onChange={(e) => setNewCost(Number(e.target.value || 0))}
                  className="tiwa-input tabular-nums text-[14px]"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="new-cat"
                className="block text-[13px] font-medium text-[#475569] mb-1.5"
              >
                Kategori
              </label>
              <div className="relative">
                <select
                  id="new-cat"
                  name="newCategory"
                  value={newCat}
                  onChange={(e) => setNewCat(e.target.value)}
                  className="tiwa-input tiwa-select appearance-none pr-9 text-[14px]"
                >
                  {supportsBaseSelect && (
                    <button type="button" className="tiwa-select-btn">
                      <SelectedContent className="tiwa-select-value" />
                    </button>
                  )}
                  {sortedCategories.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="tiwa-select-fallback-icon w-4 h-4 text-[#64748B] pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="new-name"
                className="block text-[13px] font-medium text-[#475569] mb-1.5"
              >
                Nama Komponen Standar
              </label>
              <input
                id="new-name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Ball Valve SS316 1 inch"
                className="tiwa-input text-[14px]"
                required
              />
            </div>

            {createErr && (
              <div
                role="alert"
                className="p-3 rounded-[8px] bg-[#FEE2E2] text-[#B91C1C] text-[13px] font-medium"
              >
                {createErr}
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-[#E2E8F0]">
            <button
              type="button"
              onClick={closeAddDialog}
              className="tiwa-secondary-btn min-h-[38px]"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={creating}
              className="tiwa-primary-btn min-h-[38px]"
            >
              {creating ? "Menyimpan..." : "Simpan SKU"}
            </button>
          </div>
        </form>
      </dialog>

      <CatalogImportModal
        open={importModalOpen}
        categories={sortedCategories}
        onClose={() => setImportModalOpen(false)}
        onExtracted={(preview, src) => {
          setImportModalOpen(false);
          setImportPriceSource(src);
          setImportPreview(preview);
        }}
      />
    </div>
  );
}
