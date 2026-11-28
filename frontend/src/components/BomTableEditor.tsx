"use client";

import { useState } from "react";
import { AlertCircle, ChevronDown, ChevronRight, Loader2, Plus, Search, Trash2 } from "lucide-react";
import { api, formatRp } from "@/lib/api";
import { CategoryBlock, Project, ProjectBomItem } from "@/lib/types";
import { MarketplaceModal } from "./MarketplaceModal";

interface Props {
  project: Project;
  categories: CategoryBlock[];
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

const STATUS_STYLE: Record<string, string> = {
  CATALOG: "text-emerald-900 bg-emerald-50 border-emerald-700",
  MARKETPLACE: "text-tiwa-brand bg-tiwa-surface border-tiwa-brand",
  STALE: "text-amber-950 bg-amber-50 border-amber-700",
  ESTIMATE: "text-tiwa-stage bg-white border-tiwa-border",
  NEEDS_MANUAL_QUOTE: "text-red-900 bg-red-100 border-red-700 font-bold",
};

export function BomTableEditor({ project, categories, onProjectUpdated }: Props) {
  const [sectionTab, setSectionTab] = useState<"RO_MAIN" | "DISTRIBUTION">("RO_MAIN");
  const [openCats, setOpenCats] = useState<Record<string, boolean>>({});
  const [marketTarget, setMarketTarget] = useState<ProjectBomItem | null>(null);
  const [addingCat, setAddingCat] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newQty, setNewQty] = useState(1);
  const [newCost, setNewCost] = useState(0);
  const [savingItemId, setSavingItemId] = useState<number | null>(null);
  const [flashedItemId, setFlashedItemId] = useState<number | null>(null);
  const [savingSection, setSavingSection] = useState(false);

  const includeDist = Boolean(project.field_notes_json?.include_distribution_system);
  const roItems = project.bom_items.filter((i) => i.section_type === "RO_MAIN");
  const distItems = project.bom_items.filter((i) => i.section_type === "DISTRIBUTION");
  const sectionItems = sectionTab === "RO_MAIN" ? roItems : distItems;
  const subtotalsMap =
    sectionTab === "RO_MAIN"
      ? project.summary_json.category_subtotals_ro
      : project.summary_json.category_subtotals_dist;

  const isOpen = (code: string) => (openCats[code] !== undefined ? openCats[code] : true);

  const handleFieldSave = async (item: ProjectBomItem, patch: Record<string, unknown>) => {
    setSavingItemId(item.id);
    try {
      const updated = await api.updateBomItem(project.id, item.id, patch);
      onProjectUpdated(updated, `Baris "${item.item_name}" diperbarui`);
      setFlashedItemId(item.id);
      setTimeout(() => setFlashedItemId(null), 700);
    } finally {
      setSavingItemId(null);
    }
  };

  const handleDelete = async (item: ProjectBomItem) => {
    setSavingItemId(item.id);
    try {
      const updated = await api.deleteBomItem(project.id, item.id);
      onProjectUpdated(updated, `Baris "${item.item_name}" dihapus`);
    } finally {
      setSavingItemId(null);
    }
  };

  const handleAddRow = async (catCode: string) => {
    if (!newName.trim()) return;
    setSavingSection(true);
    try {
      const updated = await api.addBomItem(project.id, {
        section_type: sectionTab,
        category_code: catCode,
        item_name: newName.trim(),
        qty: newQty,
        unit: "pcs",
        unit_cost: newCost,
      });
      onProjectUpdated(updated, `Komponen "${newName.trim()}" ditambahkan ke BoM`);
      setAddingCat(null);
      setNewName("");
      setNewQty(1);
      setNewCost(0);
    } finally {
      setSavingSection(false);
    }
  };

  const toggleDistribution = async () => {
    setSavingSection(true);
    try {
      const updated = await api.updateProject(project.id, {
        field_notes_json: {
          ...project.field_notes_json,
          include_distribution_system: !includeDist,
        },
      });
      onProjectUpdated(
        updated,
        !includeDist
          ? "Sistem Distribusi diaktifkan dalam perhitungan penawaran"
          : "Sistem Distribusi dinonaktifkan dari perhitungan penawaran"
      );
    } finally {
      setSavingSection(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Ruled Section Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t-2 border-tiwa-brand pt-5">
        <div
          role="tablist"
          aria-label="Bagian BoM Proyek"
          className="inline-flex flex-wrap items-center gap-1 border border-tiwa-brand p-1 rounded-[90px] bg-white"
        >
          <button
            type="button"
            role="tab"
            aria-selected={sectionTab === "RO_MAIN"}
            onClick={() => setSectionTab("RO_MAIN")}
            className={`px-4 min-h-[40px] rounded-[90px] text-xs sm:text-sm transition-colors ${
              sectionTab === "RO_MAIN"
                ? "bg-tiwa-brand text-white font-bold"
                : "text-tiwa-stage font-normal hover:bg-tiwa-surface"
            }`}
          >
            Unit RO Utama (<span className="tabular-nums">{roItems.length}</span>)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sectionTab === "DISTRIBUTION"}
            onClick={() => setSectionTab("DISTRIBUTION")}
            className={`px-4 min-h-[40px] rounded-[90px] text-xs sm:text-sm transition-colors ${
              sectionTab === "DISTRIBUTION"
                ? "bg-tiwa-brand text-white font-bold"
                : "text-tiwa-stage font-normal hover:bg-tiwa-surface"
            }`}
          >
            Sistem Distribusi (<span className="tabular-nums">{distItems.length}</span>)
          </button>
        </div>

        <label className="flex items-center gap-2 text-xs font-semibold text-tiwa-stage px-3.5 min-h-[44px] border border-tiwa-brand rounded-lg bg-white">
          {savingSection ? (
            <Loader2 className="w-4 h-4 animate-spin text-tiwa-brand" aria-hidden="true" />
          ) : (
            <input
              type="checkbox"
              checked={includeDist}
              onChange={toggleDistribution}
              className="w-4 h-4 accent-[#393691]"
            />
          )}
          <span>Sertakan Sistem Distribusi di Quotation</span>
        </label>
      </div>

      {sectionTab === "DISTRIBUTION" && !includeDist && (
        <div className="p-4 border-2 border-tiwa-brand bg-tiwa-surface text-xs text-tiwa-stage flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-tiwa-brand" strokeWidth={1.75} aria-hidden="true" />
          <span>
            Sistem Distribusi sedang nonaktif dan belum dihitung ke Grand Total. Centang opsi di atas untuk mengaktifkan.
          </span>
        </div>
      )}

      {/* 16 Category Ruled Accordions */}
      <div className="space-y-4">
        {categories.map((cat) => {
          const catItems = sectionItems.filter((i) => i.category_code === cat.code);
          const subtotal = subtotalsMap?.[cat.code] || 0;
          const expanded = isOpen(cat.code);

          return (
            <section
              key={cat.code}
              className="bg-white border-t-2 border-tiwa-brand pt-1"
            >
              <div className="px-2 py-2.5 border-b border-tiwa-brand flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setOpenCats({ ...openCats, [cat.code]: !expanded })}
                  aria-expanded={expanded}
                  className="flex-1 flex items-center gap-2.5 text-left min-h-[44px]"
                >
                  {expanded ? (
                    <ChevronDown className="w-4 h-4 text-tiwa-brand shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-tiwa-brand shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  )}
                  <span className="font-mono text-xs font-bold text-tiwa-brand tabular-nums w-6">
                    {String(cat.order).padStart(2, "0")}
                  </span>
                  <span className="font-bold text-sm text-tiwa-stage">{cat.name}</span>
                  <span className="text-xs text-tiwa-mutedLight tabular-nums">({catItems.length})</span>
                </button>

                <div className="flex items-center gap-3 shrink-0">
                  <span className="font-bold text-sm text-tiwa-brand tabular-nums">
                    {formatRp(subtotal)}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setAddingCat(addingCat === cat.code ? null : cat.code);
                      setOpenCats({ ...openCats, [cat.code]: true });
                    }}
                    aria-label={`Tambah item ke ${cat.name}`}
                    className="w-10 h-10 inline-flex items-center justify-center text-tiwa-brand hover:bg-tiwa-brand hover:text-white rounded-full border border-tiwa-brand bg-white transition-colors"
                  >
                    <Plus className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                  </button>
                </div>
              </div>

              {expanded && (
                <div className="overflow-x-auto">
                  {addingCat === cat.code && (
                    <div className="p-3 bg-tiwa-surface border-b border-tiwa-brand flex flex-wrap items-end gap-2">
                      <div className="flex-1 min-w-[200px]">
                        <label className="block text-[11px] font-bold text-tiwa-stage mb-1">
                          Nama Komponen / Jasa
                        </label>
                        <input
                          type="text"
                          value={newName}
                          onChange={(e) => setNewName(e.target.value)}
                          placeholder="Contoh: Dable niple SS316 1/2 inch"
                          className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg bg-white"
                        />
                      </div>
                      <div className="w-20">
                        <label className="block text-[11px] font-bold text-tiwa-stage mb-1">Qty</label>
                        <input
                          type="number"
                          value={newQty}
                          onChange={(e) => setNewQty(Number(e.target.value || 1))}
                          className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg bg-white tabular-nums"
                        />
                      </div>
                      <div className="w-32">
                        <label className="block text-[11px] font-bold text-tiwa-stage mb-1">Harga (Rp)</label>
                        <input
                          type="number"
                          value={newCost}
                          onChange={(e) => setNewCost(Number(e.target.value || 0))}
                          className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg bg-white tabular-nums"
                        />
                      </div>
                      <button
                        type="button"
                        disabled={savingSection}
                        onClick={() => handleAddRow(cat.code)}
                        className="px-4 min-h-[38px] bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border border-tiwa-brand rounded-[90px] text-xs font-bold inline-flex items-center gap-1.5 transition-colors"
                      >
                        {savingSection && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />}
                        <span>Simpan Item</span>
                      </button>
                    </div>
                  )}

                  {catItems.length === 0 ? (
                    <div className="px-3 py-3 text-xs text-tiwa-mutedLight flex items-center justify-between border-b border-indigo-200">
                      <span>Belum ada item aktif pada blok ini.</span>
                      <button
                        type="button"
                        onClick={() => setAddingCat(cat.code)}
                        className="text-tiwa-brand hover:underline font-bold"
                      >
                        Tambah komponen
                      </button>
                    </div>
                  ) : (
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="bg-tiwa-surface text-tiwa-stage border-b border-tiwa-brand text-left font-bold">
                          <th className="py-2.5 px-2.5 w-10">Aktif</th>
                          <th className="py-2.5 px-2.5 min-w-[170px]">Nama Komponen / Jasa</th>
                          <th className="py-2.5 px-1.5 w-16 text-right">Qty</th>
                          <th className="py-2.5 px-1.5 w-11">Unit</th>
                          <th className="py-2.5 px-1.5 w-28 text-right">Harga Satuan</th>
                          <th className="py-2.5 px-1.5 w-20 text-right">Ongkir</th>
                          <th className="py-2.5 px-2 w-28 text-right whitespace-nowrap">Total</th>
                          <th className="py-2.5 px-1.5 w-20">Sumber</th>
                          <th className="py-2.5 px-2.5 w-24 text-right">Aksi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-indigo-200">
                        {catItems.map((it) => {
                          const isZero =
                            it.is_active &&
                            it.qty > 0 &&
                            (it.unit_cost <= 0 || it.price_status === "NEEDS_MANUAL_QUOTE");
                          const isRowSaving = savingItemId === it.id;
                          const isFlashed = flashedItemId === it.id;

                          return (
                            <tr
                              key={it.id}
                              className={`${
                                isFlashed
                                  ? "animate-flash-confirm"
                                  : isZero
                                  ? "bg-red-50/90"
                                  : !it.is_active
                                  ? "bg-tiwa-surface/40 opacity-65"
                                  : "hover:bg-tiwa-surface/50"
                              }`}
                            >
                              <td className="py-2 px-2.5">
                                <input
                                  type="checkbox"
                                  aria-label={`Aktifkan ${it.item_name}`}
                                  checked={it.is_active}
                                  disabled={isRowSaving}
                                  onChange={(e) => handleFieldSave(it, { is_active: e.target.checked })}
                                  className="w-4 h-4 accent-[#393691]"
                                />
                              </td>
                              <td className="py-2 px-2.5">
                                <div className="font-semibold text-tiwa-stage">{it.item_name}</div>
                                {(it.specs_note || it.formula_note) && (
                                  <div className="text-[11px] text-tiwa-mutedLight mt-0.5">
                                    {it.specs_note}{" "}
                                    {it.formula_note && (
                                      <code className="font-mono text-tiwa-brand bg-tiwa-surface border border-indigo-200 px-1 rounded">
                                        {it.formula_note}
                                      </code>
                                    )}
                                  </div>
                                )}
                              </td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  aria-label={`Kuantitas ${it.item_name}`}
                                  defaultValue={it.qty}
                                  onBlur={(e) => {
                                    const v = Number(e.target.value || 0);
                                    if (v !== it.qty) handleFieldSave(it, { qty: v });
                                  }}
                                  className="w-14 text-right px-1.5 py-1.5 border border-slate-300 rounded-lg bg-white tabular-nums"
                                />
                              </td>
                              <td className="py-2 px-1.5 text-tiwa-stage whitespace-nowrap">{it.unit}</td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  aria-label={`Harga satuan ${it.item_name}`}
                                  defaultValue={it.unit_cost}
                                  onBlur={(e) => {
                                    const v = Number(e.target.value || 0);
                                    if (v !== it.unit_cost) handleFieldSave(it, { unit_cost: v });
                                  }}
                                  className={`w-24 text-right px-2 py-1.5 border rounded-lg bg-white tabular-nums ${
                                    isZero
                                      ? "border-red-700 text-red-900 font-bold"
                                      : "border-slate-300 text-tiwa-stage"
                                  }`}
                                />
                              </td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  aria-label={`Ongkir ${it.item_name}`}
                                  defaultValue={it.shipping_cost}
                                  onBlur={(e) => {
                                    const v = Number(e.target.value || 0);
                                    if (v !== it.shipping_cost) handleFieldSave(it, { shipping_cost: v });
                                  }}
                                  className="w-[70px] text-right px-1.5 py-1.5 border border-slate-300 rounded-lg bg-white tabular-nums"
                                />
                              </td>
                              <td className="py-2 px-2 text-right font-bold text-tiwa-stage tabular-nums whitespace-nowrap">
                                {isRowSaving ? (
                                  <Loader2 className="w-3.5 h-3.5 animate-spin inline text-tiwa-brand" aria-hidden="true" />
                                ) : (
                                  formatRp(it.line_total)
                                )}
                              </td>
                              <td className="py-2 px-1.5">
                                <span
                                  className={`inline-block px-1.5 py-0.5 rounded text-[11px] border whitespace-nowrap ${
                                    STATUS_STYLE[it.price_status] || "bg-tiwa-surface text-tiwa-stage border-tiwa-border"
                                  }`}
                                >
                                  {it.price_status}
                                </span>
                              </td>
                              <td className="py-2 px-2.5 text-right whitespace-nowrap">
                                <div className="inline-flex items-center gap-1">
                                  <button
                                    type="button"
                                    onClick={() => setMarketTarget(it)}
                                    className="px-2 min-h-[34px] bg-white text-tiwa-brand border border-tiwa-brand rounded-[90px] hover:bg-tiwa-brand hover:text-white inline-flex items-center gap-1 font-medium transition-colors"
                                    title="Cari harga Tokopedia atau B2B"
                                  >
                                    <Search className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                                    <span>Cari</span>
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDelete(it)}
                                    aria-label={`Hapus ${it.item_name}`}
                                    className="w-8 h-8 inline-flex items-center justify-center text-tiwa-stage hover:text-red-700 hover:bg-red-50 rounded-full"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                                  </button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
            </section>
          );
        })}
      </div>

      {marketTarget && (
        <MarketplaceModal
          bomItem={marketTarget}
          onClose={() => setMarketTarget(null)}
          onApplied={async () => {
            const fresh = await api.getProject(project.id);
            onProjectUpdated(fresh, `Harga "${marketTarget.item_name}" diterapkan`);
          }}
        />
      )}
    </div>
  );
}
