"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Languages,
  Loader2,
  Lock,
  ShieldAlert,
} from "lucide-react";
import { api, downloadExport, formatRp, getAuthToken } from "@/lib/api";
import { Project } from "@/lib/types";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

export function CommercialSummary({ project, onProjectUpdated }: Props) {
  const s = project.summary_json;
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [userRole, setUserRole] = useState<string | null>(null);
  const [proposalLang, setProposalLang] = useState<"id" | "en">("id");
  const includeRab = Boolean(project.field_notes_json?.include_rab ?? s.include_rab ?? false);

  useEffect(() => {
    try {
      const tok = getAuthToken();
      if (!tok) return;
      const parts = tok.split(".");
      if (parts.length >= 2) {
        const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
        if (payload?.role) setUserRole(String(payload.role));
      }
    } catch {
      // ignore token parse errors
    }
  }, []);

  const canApprove = !userRole || ["DIRECTOR", "ADMIN"].includes(userRole);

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

  const handleToggleRab = async (next: boolean) => {
    if (next === includeRab) return;
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.updateProject(project.id, {
        field_notes_json: {
          ...(project.field_notes_json || {}),
          include_rab: next,
        },
      });
      onProjectUpdated(
        updated,
        next
          ? "Lampiran RAB Detail Satuan diaktifkan untuk ekspor proposal"
          : "Mode 1 Paket (Tanpa RAB) diaktifkan untuk ekspor proposal"
      );
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Gagal mengubah opsi RAB");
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

  const statusClass =
    project.status === "APPROVED"
      ? "is-approved"
      : project.status === "READY"
      ? "is-pending"
      : "is-draft";

  return (
    <aside className="bg-white border border-[#E2E8F0] rounded-[12px] p-5 space-y-5 xl:sticky xl:top-[88px]">
      <div className="flex items-center justify-between gap-2 pb-3.5 border-b border-[#E2E8F0]">
        <h2 className="text-[15px] font-semibold text-[#0F172A]">Ringkasan HPP &amp; Penawaran</h2>
        <span className={`status-pill ${statusClass}`}>{project.status}</span>
      </div>

      {/* Pricing Formula Selector */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[12.5px] font-medium text-[#475569]">Mode Rumus Komersial</span>
          {saving && <Loader2 className="w-3.5 h-3.5 animate-spin text-[#3B3E95]" aria-hidden="true" />}
        </div>
        <div className="grid grid-cols-2 eval-tabs w-full">
          <button
            type="button"
            disabled={saving}
            aria-selected={project.pricing_mode === "TIWA_ACTUAL"}
            onClick={() => handleModeChange("TIWA_ACTUAL")}
            className="eval-tab justify-center"
          >
            Aktual TiWA
          </button>
          <button
            type="button"
            disabled={saving}
            aria-selected={project.pricing_mode === "SDD_STANDARD"}
            onClick={() => handleModeChange("SDD_STANDARD")}
            className="eval-tab justify-center"
          >
            Standar SDD
          </button>
        </div>
      </div>

      {/* Markups */}
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="markup-mat" className="block text-[12px] font-medium text-[#475569] mb-1">
            Markup Material (x)
          </label>
          <input
            key={`mat-${project.markup_material}`}
            id="markup-mat"
            type="number"
            min={0.01}
            max={50}
            step="0.05"
            defaultValue={Number(Number(project.markup_material).toFixed(2))}
            onBlur={(e) => {
              const val = Math.max(0.01, Math.min(50, Number(e.target.value || 1.8)));
              e.target.value = String(val);
              handleMarkupSave(val, project.markup_labor, project.include_ppn);
            }}
            className="tiwa-input font-semibold"
          />
        </div>
        <div>
          <label htmlFor="markup-lab" className="block text-[12px] font-medium text-[#475569] mb-1">
            Markup Labor (x)
          </label>
          <input
            key={`lab-${project.markup_labor}`}
            id="markup-lab"
            type="number"
            min={0.01}
            max={50}
            step="0.05"
            defaultValue={Number(Number(project.markup_labor).toFixed(2))}
            disabled={project.pricing_mode === "TIWA_ACTUAL"}
            onBlur={(e) => {
              const val = Math.max(0.01, Math.min(50, Number(e.target.value || 2.0)));
              e.target.value = String(val);
              handleMarkupSave(project.markup_material, val, project.include_ppn);
            }}
            className="tiwa-input font-semibold disabled:bg-[#F1F5F9] disabled:text-[#64748B]"
          />
        </div>
      </div>

      {/* Internal HPP Breakdown */}
      <dl className="grid grid-cols-[1fr_auto] gap-y-2 gap-x-3 text-[13px] pt-3.5 border-t border-[#E2E8F0]">
        <dt className="text-[#475569]">Modal Material RO</dt>
        <dd className="font-semibold text-[#0F172A] text-right tabular-nums">{formatRp(s.ro_material_hpp)}</dd>
        <dt className="text-[#475569]">Tenaga Kerja</dt>
        <dd className="font-semibold text-[#0F172A] text-right tabular-nums">{formatRp(s.ro_labor_total)}</dd>
        {s.include_distribution_system && (
          <>
            <dt className="text-[#475569]">HPP Sistem Distribusi</dt>
            <dd className="font-semibold text-[#0F172A] text-right tabular-nums">{formatRp(s.dist_total_hpp)}</dd>
          </>
        )}
        <dt className="font-semibold text-[#0F172A] pt-2 border-t border-[#E2E8F0]">Total HPP Proyek</dt>
        <dd className="font-semibold text-[#3B3E95] text-right tabular-nums pt-2 border-t border-[#E2E8F0]">
          {formatRp(s.total_hpp_all)}
        </dd>
      </dl>

      {/* Lump-Sum Commercial Quotation Block */}
      <div className="bg-[#F1F5F9] rounded-[10px] p-4 space-y-2.5 text-[13px]">
        <div className="text-[#3B3E95] font-semibold">Harga Paket Klien (Lump-Sum)</div>
        <div className="flex justify-between">
          <span className="text-[#475569]">Unit Mesin RO</span>
          <span className="font-semibold text-[#0F172A] tabular-nums">{formatRp(s.ro_unit_selling_price)}</span>
        </div>
        {s.ro_installation_selling_price > 0 && (
          <div className="flex justify-between">
            <span className="text-[#475569]">Installation Cost RO</span>
            <span className="font-semibold text-[#0F172A] tabular-nums">
              {formatRp(s.ro_installation_selling_price)}
            </span>
          </div>
        )}
        {s.include_distribution_system && (
          <>
            <div className="flex justify-between">
              <span className="text-[#475569]">Distribution System + UV</span>
              <span className="font-semibold text-[#0F172A] tabular-nums">{formatRp(s.dist_selling_price)}</span>
            </div>
            {s.dist_installation_selling_price > 0 && (
              <div className="flex justify-between">
                <span className="text-[#475569]">Installation Distribusi</span>
                <span className="font-semibold text-[#0F172A] tabular-nums">
                  {formatRp(s.dist_installation_selling_price)}
                </span>
              </div>
            )}
          </>
        )}
        <div className="flex justify-between pt-2 border-t border-[#CBD5E1]">
          <span className="text-[#475569]">Total Sebelum PPN</span>
          <span className="font-semibold text-[#0F172A] tabular-nums">{formatRp(s.subtotal_excl_ppn)}</span>
        </div>
        <div className="flex justify-between items-center">
          <label className="inline-flex items-center gap-2 text-[#0F172A]">
            <input
              type="checkbox"
              checked={project.include_ppn}
              onChange={(e) =>
                handleMarkupSave(project.markup_material, project.markup_labor, e.target.checked)
              }
              className="w-4 h-4 accent-[#3B3E95]"
            />
            <span>PPN 11%</span>
          </label>
          <span className="font-semibold text-[#0F172A] tabular-nums">{formatRp(s.ppn_11_amount)}</span>
        </div>
        <div className="pt-2.5 border-t border-[#CBD5E1]">
          <div className="text-[11.5px] font-medium text-[#64748B]">Grand Total Penawaran</div>
          <div className="text-[24px] font-semibold text-[#3B3E95] tabular-nums tracking-[-0.02em] mt-0.5">
            {formatRp(s.grand_total_incl_ppn)}
          </div>
          <div className="text-[12.5px] text-[#15803D] font-semibold mt-0.5 tabular-nums">
            Gross Margin: {formatRp(s.gross_margin_idr)} ({s.gross_margin_pct}%)
          </div>
        </div>
      </div>

      {/* Electrical & Meta */}
      <dl className="grid grid-cols-[1fr_auto] gap-y-2 gap-x-3 text-[12.5px] pt-3 border-t border-[#E2E8F0]">
        <dt className="text-[#475569]">Daya Listrik</dt>
        <dd className="mono-num font-semibold text-[#0F172A] text-right">
          RO {s.ro_main_pump_kw} kW{s.include_distribution_system ? ` + Dist ${s.dist_power_kw} kW` : ""}
        </dd>
        <dt className="text-[#475569]">Risk Tier / Berlaku</dt>
        <dd className="mono-num font-medium text-[#0F172A] text-right">
          {s.risk_tier || project.risk_tier || "MEDIUM"} · {(s.valid_until || project.valid_until || "").slice(0, 10) || "30 Hari"}
        </dd>
        {s.sec_kwh_m3 != null && (
          <>
            <dt className="text-[#475569]">Specific Energy (SEC)</dt>
            <dd className="mono-num font-semibold text-[#3B3E95] text-right">{s.sec_kwh_m3} kWh/m3</dd>
          </>
        )}
        {project.approved_by && (
          <>
            <dt className="text-[#475569]">Disetujui Oleh</dt>
            <dd className="font-semibold text-[#15803D] text-right">{project.approved_by}</dd>
          </>
        )}
      </dl>

      {s.pdf_export_locked && (
        <div className="p-3 rounded-[8px] bg-[#FEE2E2] text-[12.5px] text-[#B91C1C] space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <ShieldAlert className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>Zero-Price Guardrail Aktif</span>
          </div>
          <p className="text-[#0F172A]">
            Masih ada <strong className="tabular-nums">{s.unpriced_active_items_count}</strong> item aktif bernilai Rp 0. Lengkapi harga untuk membuka ekspor PDF Proposal.
          </p>
        </div>
      )}

      {actionError && (
        <div role="alert" className="p-3 rounded-[8px] bg-[#FEE2E2] text-[12.5px] text-[#B91C1C]">
          {actionError}
        </div>
      )}

      {/* Exports & Approval */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-[#64748B]">
            <FileText className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Lampiran RAB</span>
          </span>
          <div
            role="group"
            aria-label="Opsi lampiran RAB di proposal"
            className="eval-tabs shrink-0"
          >
            {[
              { value: false, label: "Tanpa RAB" },
              { value: true, label: "Pakai RAB" },
            ].map((opt) => (
              <button
                key={String(opt.value)}
                type="button"
                disabled={saving}
                aria-selected={includeRab === opt.value}
                onClick={() => handleToggleRab(opt.value)}
                className="eval-tab px-2.5 py-1 text-[11.5px] font-semibold"
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-[#64748B]">
            <Languages className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Bahasa Proposal</span>
          </span>
          <div
            role="group"
            aria-label="Bahasa dokumen proposal"
            className="eval-tabs shrink-0"
          >
            {(["id", "en"] as const).map((code) => (
              <button
                key={code}
                type="button"
                aria-selected={proposalLang === code}
                onClick={() => setProposalLang(code)}
                className="eval-tab px-2.5 py-1 text-[11.5px] font-semibold uppercase tabular-nums"
              >
                {code}
              </button>
            ))}
          </div>
        </div>

        {s.pdf_export_locked ? (
          <button type="button" disabled className="tiwa-secondary-btn w-full min-h-[44px]">
            <Lock className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Ekspor PDF Terkunci (Harga Rp 0)</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => {
              setActionError(null);
              downloadExport(project.id, "proposal.pdf", {
                lang: proposalLang,
                include_rab: includeRab ? "true" : "false",
              }).catch((e) =>
                setActionError(e instanceof Error ? e.message : "Gagal mengunduh PDF")
              );
            }}
            className="tiwa-primary-btn w-full min-h-[44px]"
          >
            <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Unduh Proposal Klien (.pdf)</span>
          </button>
        )}

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => {
              setActionError(null);
              downloadExport(project.id, "hpp.xlsx").catch((e) =>
                setActionError(e instanceof Error ? e.message : "Gagal mengunduh Excel")
              );
            }}
            className="tiwa-secondary-btn"
          >
            <FileSpreadsheet className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Excel HPP</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setActionError(null);
              downloadExport(project.id, "proposal.docx", {
                lang: proposalLang,
                include_rab: includeRab ? "true" : "false",
              }).catch((e) =>
                setActionError(e instanceof Error ? e.message : "Gagal mengunduh Word")
              );
            }}
            className="tiwa-secondary-btn"
          >
            <FileText className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Word (.docx)</span>
          </button>
        </div>

        {project.status !== "APPROVED" && (
          <button
            type="button"
            onClick={handleApprove}
            disabled={saving || s.pdf_export_locked || !canApprove}
            title={!canApprove ? "Khusus role Director / Admin" : undefined}
            className="tiwa-secondary-btn w-full text-[#3B3E95] border-[#3B3E95]/40 hover:bg-[#EEF2FF] disabled:opacity-50"
          >
            {saving ? (
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            )}
            <span>Approve Proyek (Director / Admin)</span>
          </button>
        )}
      </div>
    </aside>
  );
}
