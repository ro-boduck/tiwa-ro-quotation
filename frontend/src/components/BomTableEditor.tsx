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
  CATALOG: "is-approved",
  MARKETPLACE: "is-draft",
  STALE: "is-pending",
  ESTIMATE: "is-idle",
  NEEDS_MANUAL_QUOTE: "is-rejected",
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
    <div className="space-y-4">
      {/* Section Switcher Bar */}
      <div className="bg-white border border-[#E2E8F0] rounded-[12px] px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="eval-tabs" role="tablist" aria-label="Bagian BoM Proyek">
          <button
            type="button"
            role="tab"
            aria-selected={sectionTab === "RO_MAIN"}
            onClick={() => setSectionTab("RO_MAIN")}
            className="eval-tab"
          >
            Unit RO Utama (<span className="tabular-nums">{roItems.length}</span>)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sectionTab === "DISTRIBUTION"}
            onClick={() => setSectionTab("DISTRIBUTION")}
            className="eval-tab"
          >
            Sistem Distribusi (<span className="tabular-nums">{distItems.length}</span>)
          </button>
        </div>

        <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
          {savingSection ? (
            <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />
          ) : (
            <input
              type="checkbox"
              checked={includeDist}
              onChange={toggleDistribution}
              className="w-4 h-4 accent-[#3B3E95]"
            />
          )}
          <span>Sertakan Sistem Distribusi di Quotation</span>
        </label>
      </div>

      {sectionTab === "DISTRIBUTION" && !includeDist && (
        <div className="p-4 rounded-[12px] bg-[#FEF3C7] text-[13px] text-[#0F172A] flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-[#B45309]" strokeWidth={1.75} aria-hidden="true" />
          <span>
            Sistem Distribusi sedang nonaktif dan belum dihitung ke Grand Total. Centang opsi di atas untuk mengaktifkan.
          </span>
        </div>
      )}

      {/* 16 Category Cards */}
      <div className="space-y-3">
        {categories.map((cat) => {
          const catItems = sectionItems.filter((i) => i.category_code === cat.code);
          const subtotal = subtotalsMap?.[cat.code] || 0;
          const expanded = isOpen(cat.code);

          return (
            <section
              key={cat.code}
              className="bg-white border border-[#E2E8F0] rounded-[12px] overflow-hidden"
            >
              <div className="px-4 py-2.5 border-b border-[#E2E8F0] flex items-center justify-between gap-2 bg-[#F8FAFC]/60">
                <button
                  type="button"
                  onClick={() => setOpenCats({ ...openCats, [cat.code]: !expanded })}
                  aria-expanded={expanded}
                  className="flex-1 flex items-center gap-2.5 text-left min-h-[38px]"
                >
                  {expanded ? (
                    <ChevronDown className="w-4 h-4 text-[#64748B] shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-[#64748B] shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  )}
                  <span className="mono-num text-[12px] font-semibold text-[#3B3E95] w-6">
                    {String(cat.order).padStart(2, "0")}
                  </span>
                  <span className="font-semibold text-[14px] text-[#0F172A]">{cat.name}</span>
                  <span className="text-[12px] text-[#64748B] tabular-nums">({catItems.length})</span>
                </button>

                <div className="flex items-center gap-2.5 shrink-0">
                  <span className="font-semibold text-[13.5px] text-[#0F172A] tabular-nums">
                    {formatRp(subtotal)}
                  </span>
                </div>
              </div>

              {expanded && (
                <div className="overflow-x-auto">
                  {catItems.length === 0 ? (
                    <div className="px-4 py-3 text-[12.5px] text-[#64748B]">
                      Belum ada item aktif pada blok ini.
                    </div>
                  ) : (
                    <table className="w-full text-[12px] text-left">
                      <thead>
                        <tr className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0] font-medium">
                          <th className="py-2.5 px-2.5 w-8 text-left">Aktif</th>
                          <th className="py-2.5 px-2 min-w-[130px] text-left">Nama Komponen / Jasa</th>
                          <th className="py-2.5 px-1.5 w-14 text-left">Qty</th>
                          <th className="py-2.5 px-1.5 w-10 text-left">Unit</th>
                          <th className="py-2.5 px-1.5 w-24 text-left">Harga</th>
                          <th className="py-2.5 px-1.5 w-16 text-left">Ongkir</th>
                          <th className="py-2.5 px-2 w-24 text-left whitespace-nowrap">Total</th>
                          <th className="py-2.5 px-1.5 w-20 text-left">Sumber</th>
                          <th className="py-2.5 px-2.5 w-20 text-left">Aksi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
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
                                  ? "bg-[#FEF2F2]"
                                  : !it.is_active
                                  ? "bg-[#F8FAFC] opacity-60"
                                  : "hover:bg-[#F8FAFC]"
                              }`}
                            >
                              <td className="py-2 px-2.5">
                                <input
                                  type="checkbox"
                                  aria-label={`Aktifkan ${it.item_name}`}
                                  checked={it.is_active}
                                  disabled={isRowSaving}
                                  onChange={(e) => handleFieldSave(it, { is_active: e.target.checked })}
                                  className="w-4 h-4 accent-[#3B3E95]"
                                />
                              </td>
                              <td className="py-2 px-2">
                                <div className="font-medium text-[#0F172A] leading-snug">{it.item_name}</div>
                                {(it.specs_note || it.formula_note) && (
                                  <div className="text-[11px] text-[#64748B] mt-0.5">
                                    {it.specs_note}{" "}
                                    {it.formula_note && (
                                      <code className="mono-num text-[#3B3E95] bg-[#EEF2FF] px-1 py-0.5 rounded-[4px]">
                                        {it.formula_note}
                                      </code>
                                    )}
                                  </div>
                                )}
                              </td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  min={0}
                                  step="any"
                                  aria-label={`Kuantitas ${it.item_name}`}
                                  defaultValue={it.qty}
                                  onBlur={(e) => {
                                    const v = Math.max(0, Number(e.target.value || 0));
                                    e.target.value = String(v);
                                    if (v !== it.qty) handleFieldSave(it, { qty: v });
                                  }}
                                  className="w-12 text-right px-1.5 h-8 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[6px] bg-white tabular-nums"
                                />
                              </td>
                              <td className="py-2 px-1.5 text-[#475569] whitespace-nowrap">{it.unit}</td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  min={0}
                                  aria-label={`Harga satuan ${it.item_name}`}
                                  defaultValue={it.unit_cost}
                                  onBlur={(e) => {
                                    const v = Math.max(0, Number(e.target.value || 0));
                                    e.target.value = String(v);
                                    if (v !== it.unit_cost) handleFieldSave(it, { unit_cost: v });
                                  }}
                                  className={`w-[84px] text-right px-1.5 h-8 border rounded-[6px] bg-white tabular-nums ${
                                    isZero
                                      ? "border-[#FCA5A5] text-[#B91C1C] font-semibold"
                                      : "border-[#E2E8F0] hover:border-[#CBD5E1] text-[#0F172A]"
                                  }`}
                                />
                              </td>
                              <td className="py-2 px-1.5 text-right">
                                <input
                                  type="number"
                                  min={0}
                                  aria-label={`Ongkir ${it.item_name}`}
                                  defaultValue={it.shipping_cost}
                                  onBlur={(e) => {
                                    const v = Math.max(0, Number(e.target.value || 0));
                                    e.target.value = String(v);
                                    if (v !== it.shipping_cost) handleFieldSave(it, { shipping_cost: v });
                                  }}
                                  className="w-[58px] text-right px-1.5 h-8 border border-[#E2E8F0] hover:border-[#CBD5E1] rounded-[6px] bg-white tabular-nums"
                                />
                              </td>
                              <td className="py-2 px-2 text-right font-semibold text-[#0F172A] tabular-nums whitespace-nowrap">
                                {isRowSaving ? (
                                  <Loader2 className="w-3.5 h-3.5 animate-spin inline text-[#3B3E95]" aria-hidden="true" />
                                ) : (
                                  formatRp(it.line_total)
                                )}
                              </td>
                              <td className="py-2 px-1.5">
                                <span
                                  className={`status-pill text-[10.5px] py-1 px-2 whitespace-nowrap ${
                                    STATUS_STYLE[it.price_status] || "is-idle"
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
                                    aria-label={`Cari harga ${it.item_name}`}
                                    className="w-7 h-7 bg-white text-[#3B3E95] border border-[#E2E8F0] hover:border-[#3B3E95] hover:bg-[#EEF2FF] rounded-[6px] inline-flex items-center justify-center transition-colors"
                                    title="Cari harga Tokopedia atau B2B"
                                  >
                                    <Search className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDelete(it)}
                                    aria-label={`Hapus ${it.item_name}`}
                                    className="w-7 h-7 inline-flex items-center justify-center text-[#64748B] hover:text-[#B91C1C] hover:bg-[#FEE2E2] rounded-[6px]"
                                    title="Hapus baris"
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

                  {addingCat === cat.code ? (
                    <div className="p-3.5 bg-[#F8FAFC] border-t border-[#E2E8F0] flex flex-wrap items-end gap-2.5">
                      <div className="flex-1 min-w-[200px]">
                        <label className="block text-[12px] font-medium text-[#475569] mb-1">
                          Nama Komponen / Jasa
                        </label>
                        <input
                          type="text"
                          value={newName}
                          onChange={(e) => setNewName(e.target.value)}
                          placeholder="Contoh: Double nipple SS316 1/2 inch"
                          className="tiwa-input h-9 text-[13px] bg-white"
                        />
                      </div>
                      <div className="w-20">
                        <label className="block text-[12px] font-medium text-[#475569] mb-1">Qty</label>
                        <input
                          type="number"
                          min={0}
                          step="any"
                          value={newQty}
                          onChange={(e) => setNewQty(Math.max(0, Number(e.target.value || 0)))}
                          className="tiwa-input h-9 text-[13px] bg-white tabular-nums"
                        />
                      </div>
                      <div className="w-36">
                        <label className="block text-[12px] font-medium text-[#475569] mb-1">Harga (Rp)</label>
                        <input
                          type="number"
                          min={0}
                          value={newCost}
                          onChange={(e) => setNewCost(Math.max(0, Number(e.target.value || 0)))}
                          className="tiwa-input h-9 text-[13px] bg-white tabular-nums"
                        />
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setAddingCat(null)}
                          className="tiwa-secondary-btn min-h-[36px] text-xs"
                        >
                          Batal
                        </button>
                        <button
                          type="button"
                          disabled={savingSection || !newName.trim()}
                          onClick={() => handleAddRow(cat.code)}
                          className="tiwa-primary-btn min-h-[36px] text-xs"
                        >
                          {savingSection && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />}
                          <span>Simpan Item</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="px-4 py-2.5 bg-[#FAFBFD] border-t border-[#E2E8F0] flex justify-center">
                      <button
                        type="button"
                        onClick={() => {
                          setAddingCat(cat.code);
                          setOpenCats({ ...openCats, [cat.code]: true });
                        }}
                        aria-label={`Tambah item ke ${cat.name}`}
                        className="inline-flex items-center gap-1.5 rounded-[10px] border border-dashed border-[#CBD5E1] bg-white px-4 py-1.5 text-[12.5px] font-semibold text-[#3B3E95] shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.05)] hover:border-[#3B3E95] hover:bg-[#EEF2FF] active:translate-y-[0.5px] transition-all"
                      >
                        <Plus className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
                        <span>Tambah komponen / jasa</span>
                      </button>
                    </div>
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
