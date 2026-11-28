"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Plus,
  Search,
} from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { api, formatRp } from "@/lib/api";
import { CategoryBlock, MasterItem } from "@/lib/types";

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
  const [showAllCats, setShowAllCats] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [newSku, setNewSku] = useState("");
  const [newName, setNewName] = useState("");
  const [newCat, setNewCat] = useState("09_MEMBRANE_HOUSING");
  const [newCost, setNewCost] = useState(0);
  const [savingId, setSavingId] = useState<number | null>(null);
  const [flashedId, setFlashedId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async (query = q) => {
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

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const it of allItems) {
      counts[it.category_code] = (counts[it.category_code] || 0) + 1;
    }
    return counts;
  }, [allItems]);

  const sortedCategories = useMemo(
    () => [...categories].sort((a, b) => a.order - b.order),
    [categories]
  );

  const categoriesByCount = useMemo(() => {
    const base = q.trim()
      ? sortedCategories.filter((c) => (categoryCounts[c.code] || 0) > 0 || c.code === catFilter)
      : sortedCategories;
    return [...base].sort(
      (a, b) => (categoryCounts[b.code] || 0) - (categoryCounts[a.code] || 0) || a.order - b.order
    );
  }, [sortedCategories, categoryCounts, q, catFilter]);

  const topCategories = useMemo(() => {
    const top4 = categoriesByCount.slice(0, 4);
    if (catFilter && !top4.some((c) => c.code === catFilter)) {
      const selected = sortedCategories.find((c) => c.code === catFilter);
      if (selected) return [...top4.slice(0, 3), selected];
    }
    return top4;
  }, [categoriesByCount, catFilter, sortedCategories]);

  const visibleCategoryTiles = showAllCats ? sortedCategories : topCategories;
  const hiddenCategoryCount = Math.max(0, categoriesByCount.length - topCategories.length);

  const filteredItems = useMemo(() => {
    if (!catFilter) return allItems;
    return allItems.filter((it) => it.category_code === catFilter);
  }, [allItems, catFilter]);

  const totalItems = filteredItems.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(page, totalPages);

  const paginatedItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filteredItems.slice(start, start + pageSize);
  }, [filteredItems, safePage, pageSize]);

  const startIdx = totalItems === 0 ? 0 : (safePage - 1) * pageSize + 1;
  const endIdx = Math.min(safePage * pageSize, totalItems);
  const pageNumbers = useMemo(() => getPageNumbers(safePage, totalPages), [safePage, totalPages]);

  const resetFilters = () => {
    setCatFilter("");
    setPageSize(25);
    setPage(1);
    if (q) {
      setQ("");
      load("");
    }
  };

  const handlePriceUpdate = async (item: MasterItem, unitCost: number) => {
    setSavingId(item.id);
    try {
      const updated = await api.updateCatalogItem(item.id, { unit_cost: unitCost });
      setAllItems((prev) => prev.map((x) => (x.id === item.id ? updated : x)));
      setFlashedId(item.id);
      setFeedback(`Harga modal "${item.standard_name}" diperbarui`);
      setTimeout(() => setFlashedId(null), 700);
      setTimeout(() => setFeedback(null), 3000);
    } finally {
      setSavingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSku.trim() || !newName.trim()) return;
    await api.createCatalogItem({
      sku_code: newSku.trim(),
      category_code: newCat,
      standard_name: newName.trim(),
      unit_cost: newCost,
    });
    setShowAdd(false);
    setNewSku("");
    setNewName("");
    setNewCost(0);
    setFeedback("SKU baru berhasil ditambahkan ke katalog");
    setTimeout(() => setFeedback(null), 3000);
    load(q);
  };

  return (
    <div>
      <WorkspaceTopbar
        title="Katalog Harga Modal Komponen"
        right={
          <button
            type="button"
            onClick={() => setShowAdd(!showAdd)}
            className="tiwa-primary-btn min-h-[38px]"
          >
            <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
            <span>Tambah SKU Baru</span>
          </button>
        }
      />

      <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12 space-y-5">
        {feedback && (
          <div
            role="status"
            className="px-4 py-3 rounded-[12px] border border-[#86EFAC] bg-[#DCFCE7] text-[#15803D] text-[13px] font-medium flex items-center gap-2"
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" strokeWidth={2} aria-hidden="true" />
            <span>{feedback}</span>
          </div>
        )}

        {showAdd && (
          <form
            onSubmit={handleCreate}
            className="tiwa-card grid grid-cols-1 sm:grid-cols-5 gap-3"
          >
            <div>
              <label htmlFor="new-sku" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                SKU Code
              </label>
              <input
                id="new-sku"
                value={newSku}
                onChange={(e) => setNewSku(e.target.value)}
                placeholder="TIWA-VALVE-01"
                className="tiwa-input mono-num text-[13px]"
                required
              />
            </div>
            <div>
              <label htmlFor="new-cat" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                Kategori
              </label>
              <select
                id="new-cat"
                value={newCat}
                onChange={(e) => setNewCat(e.target.value)}
                className="tiwa-input"
              >
                {sortedCategories.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="new-name" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                Nama Komponen Standar
              </label>
              <input
                id="new-name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Ball Valve SS316 1 inch"
                className="tiwa-input"
                required
              />
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label htmlFor="new-cost" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Harga Modal
                </label>
                <input
                  id="new-cost"
                  type="number"
                  value={newCost}
                  onChange={(e) => setNewCost(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <button type="submit" className="tiwa-primary-btn min-h-[40px] shrink-0">
                Simpan
              </button>
            </div>
          </form>
        )}

        {/* Filter & Category Explorer Card */}
        <section className="tiwa-card space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#0F172A]">Katalog komponen</h2>
              <p className="text-[12.5px] text-[#64748B] mt-0.5 tabular-nums">
                {loading
                  ? "Memuat daftar komponen..."
                  : totalItems > 0
                  ? `Menampilkan ${startIdx} sampai ${endIdx} dari ${totalItems.toLocaleString("id-ID")} komponen`
                  : "Menampilkan 0 dari 0 komponen"}
              </p>
            </div>

            <div className="flex items-center gap-3">
              <label htmlFor="catalog-page-size" className="sr-only">
                Item per halaman
              </label>
              <select
                id="catalog-page-size"
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="h-[38px] px-3 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[13px] font-medium text-[#0F172A] bg-white tabular-nums"
              >
                <option value={20}>20 / hal</option>
                <option value={25}>25 / hal</option>
                <option value={50}>50 / hal</option>
                <option value={100}>100 / hal</option>
              </select>

              <button
                type="button"
                onClick={resetFilters}
                className="px-2 py-1.5 rounded-[6px] text-[12.5px] font-medium text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
              >
                Reset filter
              </button>
            </div>
          </div>

          {/* Search & Category Select Row */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              load(q);
            }}
            className="grid grid-cols-1 lg:grid-cols-3 gap-3"
          >
            <div className="lg:col-span-2 relative">
              <label htmlFor="catalog-search" className="sr-only">
                Cari komponen atau SKU
              </label>
              <Search
                className="w-4 h-4 text-[#94A3B8] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <input
                id="catalog-search"
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Cari komponen atau SKU"
                className="w-full h-10 pl-10 pr-4 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] text-[13.5px] bg-white text-[#0F172A] placeholder:text-[#94A3B8]"
              />
            </div>

            <div>
              <label htmlFor="catalog-category-select" className="sr-only">
                Pilih kategori komponen
              </label>
              <select
                id="catalog-category-select"
                value={catFilter}
                onChange={(e) => {
                  setCatFilter(e.target.value);
                  setPage(1);
                }}
                className="tiwa-input"
              >
                <option value="">Semua kategori</option>
                {sortedCategories.map((c) => (
                  <option key={c.code} value={c.code}>
                    {String(c.order).padStart(2, "0")} {c.name} ({categoryCounts[c.code] || 0})
                  </option>
                ))}
              </select>
            </div>
          </form>

          {/* 3-Column Category Cards Grid */}
          {!loading && sortedCategories.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
              <button
                type="button"
                aria-pressed={catFilter === ""}
                onClick={() => {
                  setCatFilter("");
                  setPage(1);
                }}
                className={`px-3.5 min-h-[40px] rounded-[8px] border text-[13px] flex items-center justify-between gap-2 transition-colors ${
                  catFilter === ""
                    ? "bg-[#3B3E95] text-white border-[#3B3E95] font-semibold"
                    : "bg-white text-[#0F172A] border-[#E2E8F0] hover:border-[#CBD5E1] font-medium"
                }`}
              >
                <span>Semua kategori</span>
                {catFilter !== "" && (
                  <span className="px-2 py-0.5 rounded-[6px] bg-[#EEF2FF] text-[#3B3E95] mono-num text-[11.5px] font-semibold">
                    {allItems.length}
                  </span>
                )}
              </button>

              {visibleCategoryTiles.map((c) => {
                const count = categoryCounts[c.code] || 0;
                const active = catFilter === c.code;
                return (
                  <button
                    type="button"
                    key={c.code}
                    aria-pressed={active}
                    onClick={() => {
                      setCatFilter(c.code);
                      setPage(1);
                    }}
                    title={`${c.name} (${count})`}
                    className={`px-3.5 min-h-[40px] rounded-[8px] border text-[13px] flex items-center justify-between gap-2 transition-colors text-left ${
                      active
                        ? "bg-[#3B3E95] text-white border-[#3B3E95] font-semibold"
                        : "bg-white text-[#0F172A] border-[#E2E8F0] hover:border-[#CBD5E1] font-medium"
                    }`}
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <span
                        className={`mono-num text-[11.5px] shrink-0 ${
                          active ? "text-[#C7D2FE]" : "text-[#64748B]"
                        }`}
                      >
                        {String(c.order).padStart(2, "0")}
                      </span>
                      <span className="truncate">{c.name}</span>
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-[6px] mono-num text-[11.5px] font-semibold shrink-0 ${
                        active ? "bg-white/20 text-white" : "bg-[#EEF2FF] text-[#3B3E95]"
                      }`}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}

              {hiddenCategoryCount > 0 || showAllCats ? (
                <button
                  type="button"
                  onClick={() => setShowAllCats((prev) => !prev)}
                  className="px-3.5 min-h-[40px] rounded-[8px] border border-dashed border-[#CBD5E1] bg-white text-[13px] font-semibold text-[#3B3E95] hover:border-[#3B3E95] hover:bg-[#EEF2FF]/60 flex items-center justify-center transition-colors"
                >
                  {showAllCats ? "Ringkas kategori" : `+${hiddenCategoryCount} kategori lain`}
                </button>
              ) : null}
            </div>
          )}
        </section>

        {/* Loading / Error / Empty */}
        {loading && (
          <div className="tiwa-card py-12 flex items-center justify-center gap-2.5 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Memuat SKU katalog master...</span>
          </div>
        )}

        {!loading && error && (
          <div
            role="alert"
            className="bg-[#FEE2E2] border border-[#FECACA] rounded-[12px] p-5 flex items-center justify-between text-sm text-[#B91C1C]"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
              <span>{error}</span>
            </div>
            <button type="button" onClick={() => load()} className="tiwa-secondary-btn">
              Muat Ulang Katalog
            </button>
          </div>
        )}

        {!loading && !error && totalItems === 0 && (
          <div className="tiwa-card py-12 text-center text-sm text-[#475569]">
            {q.trim()
              ? `Tidak ada SKU yang cocok dengan pencarian "${q}".`
              : "Belum ada SKU di kategori ini."}{" "}
            Ubah filter kategori, kata kunci, atau tambah SKU baru.
          </div>
        )}

        {/* Table + Bottom Pagination Card */}
        {!loading && !error && totalItems > 0 && (
          <section className="bg-white border border-[#E2E8F0] rounded-[12px] overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-[13.5px] text-left">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[12px] font-medium text-[#64748B]">
                    <th className="py-3 px-6 w-16">Foto</th>
                    <th className="py-3 px-4">SKU &amp; Nama Standar</th>
                    <th className="py-3 px-4">Kategori</th>
                    <th className="py-3 px-4">Sumber Harga</th>
                    <th className="py-3 px-6 text-right w-48">Harga Modal (Rp)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {paginatedItems.map((it) => (
                    <tr
                      key={it.id}
                      className={
                        flashedId === it.id ? "animate-flash-confirm" : "hover:bg-[#F8FAFC] transition-colors"
                      }
                    >
                      <td className="py-3 px-6">
                        {it.product_image_path ? (
                          <img
                            src={it.product_image_path}
                            alt={it.standard_name}
                            width={40}
                            height={40}
                            className="w-10 h-10 object-contain rounded-[8px] border border-[#E2E8F0] bg-white"
                          />
                        ) : (
                          <div className="w-10 h-10 rounded-[8px] bg-[#F1F5F9] border border-[#E2E8F0]" />
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-[#0F172A]">{it.standard_name}</div>
                        <div className="text-[12px] text-[#64748B] mt-0.5">
                          <span className="mono-num text-[#3B3E95]">{it.sku_code}</span> · {it.unit}
                          {it.aliases_json?.length > 0 && ` · Alias: ${it.aliases_json.join(", ")}`}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-[#475569] text-[13px]">{it.category_name}</td>
                      <td className="py-3 px-4">
                        <span className="status-pill is-draft text-[11px]">{it.price_source}</span>
                      </td>
                      <td className="py-3 px-6 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {savingId === it.id && (
                            <Loader2 className="w-3.5 h-3.5 animate-spin text-[#3B3E95]" aria-hidden="true" />
                          )}
                          <input
                            key={`${it.id}-${it.unit_cost}`}
                            type="number"
                            aria-label={`Harga modal ${it.standard_name}`}
                            defaultValue={it.unit_cost}
                            onBlur={(e) => {
                              const v = Number(e.target.value || 0);
                              if (v !== it.unit_cost) handlePriceUpdate(it, v);
                            }}
                            className="w-32 text-right px-2.5 h-9 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[8px] tabular-nums font-semibold text-[#0F172A] bg-white"
                          />
                        </div>
                        <div className="text-[11.5px] text-[#64748B] mt-0.5 tabular-nums">
                          {formatRp(it.unit_cost)}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <nav
                aria-label="Navigasi halaman katalog"
                className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 border-t border-[#E2E8F0] bg-white text-[13px]"
              >
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="tiwa-secondary-btn min-h-[38px]"
                >
                  <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                  <span>Sebelumnya</span>
                </button>

                <div className="flex flex-wrap items-center gap-1.5">
                  {pageNumbers.map((pn, idx) =>
                    pn === "..." ? (
                      <span key={`dots-${idx}`} className="px-2 text-[#64748B]">
                        ...
                      </span>
                    ) : (
                      <button
                        type="button"
                        key={pn}
                        aria-current={safePage === pn ? "page" : undefined}
                        onClick={() => setPage(pn)}
                        className={`min-w-[38px] min-h-[38px] px-2.5 rounded-[8px] border tabular-nums transition-colors ${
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
                  className="tiwa-secondary-btn min-h-[38px]"
                >
                  <span>Berikutnya</span>
                  <ChevronRight className="w-4 h-4" aria-hidden="true" />
                </button>
              </nav>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
