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
      {/* Band 1: Midnight Indigo Stage Header */}
      <section className="bg-tiwa-stage text-white py-12 sm:py-16">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-8 flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-3xl space-y-3">
            <h1 className="yuga-statement-inner text-white">
              KATALOG HARGA MODAL KOMPONEN
            </h1>
            <p className="text-sm sm:text-base text-tiwa-mutedDark">
              Pricelist supplier 2026 dan harga historis komponen RO TiWA.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowAdd(!showAdd)}
            className="yuga-pill-inverse gap-2 shrink-0"
          >
            <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
            <span>Tambah SKU Baru</span>
          </button>
        </div>
      </section>

      {/* Band 2: Soft Indigo-Neutral Canvas with White Rounded Explorer Cards */}
      <section className="bg-[#f6f6fb] text-tiwa-stage py-10 sm:py-12">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-8 space-y-6">
          {feedback && (
            <div
              role="status"
              className="px-4 py-3 rounded-xl border border-tiwa-brand bg-white text-tiwa-stage text-xs sm:text-sm font-semibold flex items-center gap-2 animate-flash-confirm"
            >
              <CheckCircle2 className="w-4 h-4 shrink-0 text-tiwa-brand" strokeWidth={2} aria-hidden="true" />
              <span>{feedback}</span>
            </div>
          )}

          {showAdd && (
            <form
              onSubmit={handleCreate}
              className="p-6 rounded-2xl border border-slate-200 bg-white grid grid-cols-1 sm:grid-cols-5 gap-3 text-xs"
            >
              <div>
                <label htmlFor="new-sku" className="block font-semibold text-tiwa-stage mb-1">SKU Code</label>
                <input id="new-sku" value={newSku} onChange={(e) => setNewSku(e.target.value)} placeholder="TIWA-VALVE-01" className="w-full px-3 py-2 border border-slate-300 rounded-xl font-mono bg-white" required />
              </div>
              <div>
                <label htmlFor="new-cat" className="block font-semibold text-tiwa-stage mb-1">Kategori</label>
                <select id="new-cat" value={newCat} onChange={(e) => setNewCat(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-xl bg-white">
                  {sortedCategories.map((c) => (
                    <option key={c.code} value={c.code}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="new-name" className="block font-semibold text-tiwa-stage mb-1">Nama Komponen Standar</label>
                <input id="new-name" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Ball Valve SS316 1 inch" className="w-full px-3 py-2 border border-slate-300 rounded-xl bg-white" required />
              </div>
              <div className="flex items-end gap-2">
                <div className="flex-1">
                  <label htmlFor="new-cost" className="block font-semibold text-tiwa-stage mb-1">Harga Modal</label>
                  <input id="new-cost" type="number" value={newCost} onChange={(e) => setNewCost(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-xl tabular-nums bg-white" />
                </div>
                <button type="submit" className="px-4 min-h-10 bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border border-tiwa-brand rounded-xl font-semibold transition-colors">
                  Simpan SKU
                </button>
              </div>
            </form>
          )}

          {/* Reference Filter & Category Selector Card */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-5">
            {/* Header Row: Title + Range Count + Page Size + Reset Filter */}
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-tiwa-stage">Katalog komponen</h2>
                <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
                  {loading
                    ? "Memuat daftar komponen..."
                    : totalItems > 0
                    ? `Menampilkan ${startIdx} sampai ${endIdx} dari ${totalItems.toLocaleString("id-ID")} komponen`
                    : "Menampilkan 0 dari 0 komponen"}
                </p>
              </div>

              <div className="flex items-center gap-4">
                <label htmlFor="catalog-page-size" className="sr-only">Item per halaman</label>
                <select
                  id="catalog-page-size"
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="px-3.5 min-h-10 border border-slate-300 rounded-xl text-xs font-medium text-tiwa-stage bg-white tabular-nums"
                >
                  <option value={20}>20 / hal</option>
                  <option value={25}>25 / hal</option>
                  <option value={50}>50 / hal</option>
                  <option value={100}>100 / hal</option>
                </select>

                <button
                  type="button"
                  onClick={resetFilters}
                  className="text-xs font-medium text-slate-500 hover:text-tiwa-brand transition-colors"
                >
                  Reset filter
                </button>
              </div>
            </div>

            {/* Search Input (2 cols) + Category Select (1 col) */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="md:col-span-2 relative">
                <label htmlFor="catalog-search" className="sr-only">Cari komponen atau SKU</label>
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" strokeWidth={1.75} aria-hidden="true" />
                <input
                  id="catalog-search"
                  type="text"
                  value={q}
                  onChange={(e) => {
                    const val = e.target.value;
                    setQ(val);
                    load(val);
                  }}
                  placeholder="Cari komponen atau SKU"
                  className="w-full pl-10 pr-3.5 min-h-11 border border-slate-300 rounded-xl text-sm text-tiwa-stage bg-white"
                />
              </div>

              <div>
                <label htmlFor="catalog-cat-filter" className="sr-only">Pilih kategori komponen</label>
                <select
                  id="catalog-cat-filter"
                  value={catFilter}
                  onChange={(e) => {
                    setCatFilter(e.target.value);
                    setPage(1);
                  }}
                  className="w-full px-3.5 min-h-11 border border-slate-300 rounded-xl text-sm font-medium text-tiwa-stage bg-white"
                >
                  <option value="">Semua kategori</option>
                  {sortedCategories.map((c) => (
                    <option key={c.code} value={c.code}>
                      {String(c.order).padStart(2, "0")} {c.name} ({categoryCounts[c.code] || 0})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* 3-Column Category Grid */}
            {!loading && sortedCategories.length > 0 && (
              <div aria-label="Pilih kategori komponen" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                <button
                  type="button"
                  aria-pressed={catFilter === ""}
                  onClick={() => {
                    setCatFilter("");
                    setPage(1);
                  }}
                  className={`px-4 min-h-11 rounded-xl border text-xs font-semibold flex items-center justify-between transition-colors ${
                    catFilter === ""
                      ? "bg-tiwa-brand text-white border-tiwa-brand"
                      : "bg-white text-tiwa-stage border-slate-300 hover:border-tiwa-brand"
                  }`}
                >
                  <span>Semua kategori</span>
                  {catFilter !== "" && (
                    <span className="px-2 py-0.5 rounded-md bg-tiwa-surface text-tiwa-brand text-[11px] font-semibold tabular-nums">
                      {allItems.length}
                    </span>
                  )}
                </button>

                {visibleCategoryTiles.map((c) => {
                  const count = categoryCounts[c.code] || 0;
                  const active = catFilter === c.code;
                  if (q.trim() && count === 0 && !active) return null;
                  return (
                    <button
                      type="button"
                      key={c.code}
                      title={c.name}
                      aria-pressed={active}
                      onClick={() => {
                        setCatFilter(c.code);
                        setPage(1);
                      }}
                      className={`px-3.5 min-h-11 rounded-xl border text-xs flex items-center justify-between gap-2 transition-colors ${
                        active
                          ? "bg-tiwa-brand text-white border-tiwa-brand font-semibold"
                          : "bg-white text-tiwa-stage border-slate-300 hover:border-tiwa-brand font-medium"
                      }`}
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span
                          className={`font-mono text-[11px] tabular-nums shrink-0 ${
                            active ? "text-tiwa-tint" : "text-slate-400"
                          }`}
                        >
                          {String(c.order).padStart(2, "0")}
                        </span>
                        <span className="truncate">{c.name}</span>
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-md text-[11px] font-semibold tabular-nums shrink-0 ${
                          active ? "bg-white/20 text-white" : "bg-tiwa-surface text-tiwa-brand"
                        }`}
                      >
                        {count}
                      </span>
                    </button>
                  );
                })}

                {(!showAllCats && hiddenCategoryCount > 0) || showAllCats ? (
                  <button
                    type="button"
                    onClick={() => setShowAllCats((prev) => !prev)}
                    className="px-3.5 min-h-11 rounded-xl border border-dashed border-slate-300 bg-white text-xs font-semibold text-tiwa-brand hover:border-tiwa-brand hover:bg-tiwa-surface/40 flex items-center justify-center transition-colors"
                  >
                    {showAllCats ? "Ringkas kategori" : `+${hiddenCategoryCount} kategori lain`}
                  </button>
                ) : null}
              </div>
            )}
          </div>

          {loading && (
            <div className="bg-white border border-slate-200 rounded-2xl py-12 flex items-center justify-center gap-2.5 text-sm text-tiwa-stage">
              <Loader2 className="w-5 h-5 animate-spin text-tiwa-brand" aria-hidden="true" />
              <span>Memuat SKU katalog master...</span>
            </div>
          )}

          {!loading && error && (
            <div role="alert" className="bg-red-50 border border-red-700 rounded-2xl p-6 flex items-center justify-between text-sm text-red-950">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
                <span>{error}</span>
              </div>
              <button type="button" onClick={() => load()} className="yuga-pill-outline">
                Muat Ulang Katalog
              </button>
            </div>
          )}

          {!loading && !error && totalItems === 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl py-12 text-center text-sm text-tiwa-stage">
              {q.trim()
                ? `Tidak ada SKU yang cocok dengan pencarian "${q}".`
                : "Belum ada SKU di kategori ini."}{" "}
              Ubah filter kategori, kata kunci, atau tambah SKU baru.
            </div>
          )}

          {!loading && !error && totalItems > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="border-b border-slate-200 bg-tiwa-surface text-tiwa-stage text-left font-semibold">
                    <tr>
                      <th className="py-3 px-4 w-14">Foto</th>
                      <th className="py-3 px-3">SKU &amp; Nama Standar</th>
                      <th className="py-3 px-3">Kategori</th>
                      <th className="py-3 px-3">Sumber Harga</th>
                      <th className="py-3 px-4 text-right w-44">Harga Modal (Rp)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {paginatedItems.map((it) => (
                      <tr
                        key={it.id}
                        className={
                          flashedId === it.id ? "animate-flash-confirm" : "hover:bg-tiwa-surface/40"
                        }
                      >
                        <td className="py-3 px-4">
                          {it.product_image_path ? (
                            <img
                              src={it.product_image_path}
                              alt={it.standard_name}
                              width={40}
                              height={40}
                              className="w-10 h-10 object-contain rounded-lg border border-slate-200 bg-white"
                            />
                          ) : (
                            <div className="w-10 h-10 rounded-lg bg-tiwa-surface border border-slate-200" />
                          )}
                        </td>
                        <td className="py-3 px-3">
                          <div className="font-semibold text-tiwa-stage text-sm">{it.standard_name}</div>
                          <div className="text-xs text-tiwa-mutedLight mt-0.5">
                            <span className="font-mono text-tiwa-brand">{it.sku_code}</span> | {it.unit}
                            {it.aliases_json?.length > 0 && ` | Alias: ${it.aliases_json.join(", ")}`}
                          </div>
                        </td>
                        <td className="py-3 px-3 text-tiwa-stage">{it.category_name}</td>
                        <td className="py-3 px-3">
                          <span className="inline-flex items-center px-2.5 py-0.5 rounded-md bg-tiwa-surface text-tiwa-brand font-medium">
                            {it.price_source}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {savingId === it.id && (
                              <Loader2 className="w-3.5 h-3.5 animate-spin text-tiwa-brand" aria-hidden="true" />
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
                              className="w-32 text-right px-2.5 py-1.5 border border-slate-300 rounded-lg tabular-nums font-semibold text-tiwa-stage bg-white"
                            />
                          </div>
                          <div className="text-xs text-tiwa-mutedLight mt-0.5 tabular-nums">
                            {formatRp(it.unit_cost)}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Bottom Numbered Pagination Bar */}
              {totalPages > 1 && (
                <nav
                  aria-label="Navigasi halaman katalog"
                  className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 border-t border-slate-200 bg-white text-xs"
                >
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-4 min-h-10 rounded-xl border border-slate-300 text-tiwa-stage bg-white hover:border-tiwa-brand hover:text-tiwa-brand inline-flex items-center gap-1.5 font-medium transition-colors disabled:opacity-40"
                  >
                    <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                    <span>Sebelumnya</span>
                  </button>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {pageNumbers.map((pn, idx) =>
                      pn === "..." ? (
                        <span key={`dots-${idx}`} className="px-2 text-tiwa-mutedLight">
                          ...
                        </span>
                      ) : (
                        <button
                          type="button"
                          key={pn}
                          aria-current={safePage === pn ? "page" : undefined}
                          onClick={() => setPage(pn)}
                          className={`min-w-10 min-h-10 px-3 rounded-xl border tabular-nums transition-colors ${
                            safePage === pn
                              ? "bg-tiwa-brand text-white border-tiwa-brand font-semibold"
                              : "bg-white text-tiwa-stage border-slate-300 hover:border-tiwa-brand"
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
                    className="px-4 min-h-10 rounded-xl border border-slate-300 text-tiwa-stage bg-white hover:border-tiwa-brand hover:text-tiwa-brand inline-flex items-center gap-1.5 font-medium transition-colors disabled:opacity-40"
                  >
                    <span>Berikutnya</span>
                    <ChevronRight className="w-4 h-4" aria-hidden="true" />
                  </button>
                </nav>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
