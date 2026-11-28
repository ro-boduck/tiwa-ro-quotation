"use client";

import { useState } from "react";
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Lock,
  ShieldAlert,
} from "lucide-react";
import { api, exportUrl, formatRp } from "@/lib/api";
import { Project } from "@/lib/types";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

export function CommercialSummary({ project, onProjectUpdated }: Props) {
  const s = project.summary_json;
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const handleModeChange = async (mode: "TIWA_ACTUAL" | "SDD_STANDARD") => {
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.updateProject(project.id, { pricing_mode: mode });
      onProjectUpdated(updated, `Mode rumus harga diubah ke ${mode}`);
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Gagal mengubah mode");
    } finally {
      setSaving(false);
    }
  };

  const handleMarkupSave = async (mat: number, lab: number, ppn: boolean) => {
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.updateProject(project.id, {
        markup_material: mat,
        markup_labor: lab,
        include_ppn: ppn,
      });
      onProjectUpdated(updated, "Parameter markup & PPN diperbarui");
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Gagal memperbarui markup");
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.approveProject(project.id);
      onProjectUpdated(updated, "Status proyek ditandai APPROVED");
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Approval ditolak");
    } finally {
      setSaving(false);
    }
  };

  return (
    <aside className="bg-white border-2 border-tiwa-brand p-5 space-y-5 sticky top-6">
      <div className="flex items-start justify-between gap-2 border-b border-tiwa-brand pb-3">
        <h2 className="font-bold text-tiwa-stage text-base">Ringkasan HPP &amp; Penawaran</h2>
        <span
          className={`px-2.5 py-1 text-xs font-bold border ${
            project.status === "APPROVED"
              ? "bg-tiwa-brand text-white border-tiwa-brand"
              : "bg-white text-tiwa-brand border-tiwa-brand"
          }`}
        >
          {project.status}
        </span>
      </div>

      {/* Pricing Formula Selector */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-tiwa-stage">Mode Rumus Komersial</span>
          {saving && <Loader2 className="w-3.5 h-3.5 animate-spin text-tiwa-brand" aria-hidden="true" />}
        </div>
        <div className="grid grid-cols-2 gap-1 bg-white border border-tiwa-brand p-1 rounded-[90px]">
          <button
            type="button"
            disabled={saving}
            onClick={() => handleModeChange("TIWA_ACTUAL")}
            className={`min-h-[38px] px-2 rounded-[90px] text-xs transition-colors ${
              project.pricing_mode === "TIWA_ACTUAL"
                ? "bg-tiwa-brand text-white font-bold"
                : "text-tiwa-stage font-normal hover:bg-tiwa-surface"
            }`}
          >
            Aktual TiWA
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleModeChange("SDD_STANDARD")}
            className={`min-h-[38px] px-2 rounded-[90px] text-xs transition-colors ${
              project.pricing_mode === "SDD_STANDARD"
                ? "bg-tiwa-brand text-white font-bold"
                : "text-tiwa-stage font-normal hover:bg-tiwa-surface"
            }`}
          >
            Standar SDD
          </button>
        </div>
      </div>

      {/* Markups */}
      <div className="grid grid-cols-2 gap-3 text-xs">
        <div>
          <label htmlFor="markup-mat" className="block font-bold text-tiwa-stage mb-1">
            Markup Material (x)
          </label>
          <input
            id="markup-mat"
            type="number"
            step="0.05"
            defaultValue={project.markup_material}
            onBlur={(e) =>
              handleMarkupSave(Number(e.target.value || 1.8), project.markup_labor, project.include_ppn)
            }
            className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums font-bold text-tiwa-stage"
          />
        </div>
        <div>
          <label htmlFor="markup-lab" className="block font-bold text-tiwa-stage mb-1">
            Markup Labor (x)
          </label>
          <input
            id="markup-lab"
            type="number"
            step="0.05"
            defaultValue={project.markup_labor}
            disabled={project.pricing_mode === "TIWA_ACTUAL"}
            onBlur={(e) =>
              handleMarkupSave(project.markup_material, Number(e.target.value || 2.0), project.include_ppn)
            }
            className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums font-bold text-tiwa-stage disabled:bg-tiwa-surface disabled:text-tiwa-mutedLight"
          />
        </div>
      </div>

      {/* Ruled Internal HPP Breakdown */}
      <div className="border-t border-tiwa-brand pt-4 space-y-2 text-xs">
        <div className="font-bold text-tiwa-stage">Rincian Modal Internal (HPP)</div>
        <div className="flex justify-between">
          <span className="text-tiwa-mutedLight">Modal Material RO</span>
          <span className="font-semibold text-tiwa-stage tabular-nums">{formatRp(s.ro_material_hpp)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-tiwa-mutedLight">Tenaga Kerja (Workshop + Lap.)</span>
          <span className="font-semibold text-tiwa-stage tabular-nums">{formatRp(s.ro_labor_total)}</span>
        </div>
        {s.include_distribution_system && (
          <div className="flex justify-between">
            <span className="text-tiwa-mutedLight">HPP Sistem Distribusi</span>
            <span className="font-semibold text-tiwa-stage tabular-nums">{formatRp(s.dist_total_hpp)}</span>
          </div>
        )}
        <div className="flex justify-between pt-2 border-t border-tiwa-brand font-semibold text-tiwa-brand">
          <span>Total HPP Proyek</span>
          <span className="tabular-nums">{formatRp(s.total_hpp_all)}</span>
        </div>
      </div>

      {/* Inverted Midnight Indigo Commercial Lump-Sum Quotation */}
      <div className="bg-tiwa-stage text-white rounded-[20px] p-5 space-y-2.5 text-xs">
        <div className="text-tiwa-tint font-bold">Harga Paket Klien (Lump-Sum)</div>
        <div className="flex justify-between">
          <span className="text-tiwa-mutedDark">Unit Mesin RO</span>
          <span className="font-semibold tabular-nums">{formatRp(s.ro_unit_selling_price)}</span>
        </div>
        {s.ro_installation_selling_price > 0 && (
          <div className="flex justify-between">
            <span className="text-tiwa-mutedDark">Installation Cost RO</span>
            <span className="font-semibold tabular-nums">
              {formatRp(s.ro_installation_selling_price)}
            </span>
          </div>
        )}
        {s.include_distribution_system && (
          <>
            <div className="flex justify-between">
              <span className="text-tiwa-mutedDark">Distribution System + UV</span>
              <span className="font-semibold tabular-nums">{formatRp(s.dist_selling_price)}</span>
            </div>
            {s.dist_installation_selling_price > 0 && (
              <div className="flex justify-between">
                <span className="text-tiwa-mutedDark">Installation Cost Distribusi</span>
                <span className="font-semibold tabular-nums">
                  {formatRp(s.dist_installation_selling_price)}
                </span>
              </div>
            )}
          </>
        )}
        <div className="flex justify-between pt-2 border-t border-white/25">
          <span className="text-tiwa-mutedDark">Total Sebelum PPN</span>
          <span className="font-bold tabular-nums">{formatRp(s.subtotal_excl_ppn)}</span>
        </div>
        <div className="flex justify-between items-center">
          <label className="flex items-center gap-2 text-white">
            <input
              type="checkbox"
              checked={project.include_ppn}
              onChange={(e) =>
                handleMarkupSave(project.markup_material, project.markup_labor, e.target.checked)
              }
              className="w-4 h-4 accent-[#393691]"
            />
            <span>PPN 11%</span>
          </label>
          <span className="font-semibold tabular-nums">{formatRp(s.ppn_11_amount)}</span>
        </div>
        <div className="pt-3 border-t border-white/25">
          <div className="text-[11px] text-white font-bold uppercase">Grand Total Penawaran</div>
          <div className="text-2xl font-semibold text-tiwa-tint tabular-nums tracking-tight mt-0.5">
            {formatRp(s.grand_total_incl_ppn)}
          </div>
          <div className="text-xs text-white font-semibold mt-1 tabular-nums">
            Gross Margin: {formatRp(s.gross_margin_idr)} ({s.gross_margin_pct}%)
          </div>
        </div>
      </div>

      {/* Electrical Load */}
      <div className="flex items-center justify-between px-3.5 py-2.5 border border-tiwa-brand text-xs">
        <span className="text-tiwa-stage font-bold">Kebutuhan Daya Listrik</span>
        <div className="font-bold text-tiwa-brand tabular-nums">
          RO {s.ro_main_pump_kw} kW{" "}
          {s.include_distribution_system ? `+ Dist ${s.dist_power_kw} kW` : ""}
        </div>
      </div>

      {/* Zero-Price Guardrail Alert */}
      {s.pdf_export_locked && (
        <div className="p-3.5 bg-red-50 border-2 border-red-700 text-xs text-red-950 space-y-1">
          <div className="font-bold flex items-center gap-1.5">
            <ShieldAlert className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>Zero-Price Guardrail Aktif</span>
          </div>
          <p>
            Masih ada <strong className="tabular-nums">{s.unpriced_active_items_count}</strong> item aktif bernilai Rp 0. Lengkapi harga untuk membuka kunci ekspor PDF Proposal Final.
          </p>
        </div>
      )}

      {/* Risk, Validity & Specific Energy Summary */}
      <div className="space-y-1.5 text-xs border-t border-tiwa-border pt-3">
        <div className="flex items-center justify-between">
          <span className="text-tiwa-mutedLight">Risk Tier / Status</span>
          <span className="font-bold text-tiwa-stage tabular-nums">
            {s.risk_tier || project.risk_tier || "MEDIUM"} | {(s.valid_until || project.valid_until || "").slice(0, 10) || "30 Hari"}
          </span>
        </div>
        {s.sec_kwh_m3 != null && (
          <div className="flex items-center justify-between">
            <span className="text-tiwa-mutedLight">Specific Energy (SEC)</span>
            <span className="font-bold text-tiwa-brand tabular-nums">{s.sec_kwh_m3} kWh/m3</span>
          </div>
        )}
        {project.approved_by && (
          <div className="flex items-center justify-between">
            <span className="text-tiwa-mutedLight">Disetujui Oleh</span>
            <span className="font-bold text-emerald-800">{project.approved_by}</span>
          </div>
        )}
      </div>

      {actionError && (
        <div role="alert" className="p-3 bg-red-50 border border-red-700 text-xs text-red-900">
          {actionError}
        </div>
      )}

      {/* Exports & Approval */}
      <div className="space-y-2.5 pt-1">
        {s.pdf_export_locked ? (
          <button
            type="button"
            disabled
            className="w-full min-h-[51px] px-5 bg-tiwa-surface text-tiwa-mutedLight border border-tiwa-border rounded-[90px] text-xs font-bold flex items-center justify-center gap-2"
          >
            <Lock className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Ekspor PDF Final Terkunci (Harga Rp 0)</span>
          </button>
        ) : (
          <a
            href={exportUrl(project.id, "proposal.pdf")}
            target="_blank"
            rel="noreferrer"
            className="yuga-pill w-full gap-2"
          >
            <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Unduh Proposal Klien (.pdf)</span>
          </a>
        )}

        <div className="grid grid-cols-2 gap-2">
          <a
            href={exportUrl(project.id, "hpp.xlsx")}
            target="_blank"
            rel="noreferrer"
            className="min-h-[44px] px-3 bg-white hover:bg-tiwa-brand text-tiwa-brand hover:text-white border border-tiwa-brand rounded-[90px] text-xs font-medium flex items-center justify-center gap-1.5 transition-colors"
          >
            <FileSpreadsheet className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Excel HPP</span>
          </a>

          <a
            href={exportUrl(project.id, "proposal.docx")}
            target="_blank"
            rel="noreferrer"
            className="min-h-[44px] px-3 bg-white hover:bg-tiwa-brand text-tiwa-brand hover:text-white border border-tiwa-brand rounded-[90px] text-xs font-medium flex items-center justify-center gap-1.5 transition-colors"
          >
            <FileText className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Word (.docx)</span>
          </a>
        </div>

        {project.status !== "APPROVED" && (
          <button
            type="button"
            onClick={handleApprove}
            disabled={saving || s.pdf_export_locked}
            className="w-full min-h-[44px] px-4 bg-white border border-tiwa-brand text-tiwa-brand hover:bg-tiwa-brand hover:text-white rounded-[90px] text-xs font-bold flex items-center justify-center gap-1.5 transition-colors disabled:opacity-40"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
            <span>Approve Proyek (Director / Admin)</span>
          </button>
        )}
      </div>
    </aside>
  );
}
