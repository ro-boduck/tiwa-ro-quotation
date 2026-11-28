"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Layers,
  Loader2,
  RefreshCw,
  ScrollText,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { api, formatRp } from "@/lib/api";
import { AuditLogEntry, CategoryBlock, Project } from "@/lib/types";
import { BomTableEditor } from "@/components/BomTableEditor";
import { CommercialSummary } from "@/components/CommercialSummary";
import { CoPilotSidebar } from "@/components/CoPilotSidebar";
import { PfdVisualizer } from "@/components/PfdVisualizer";

export default function ProjectWorkspacePage() {
  const params = useParams();
  const projectId = String(params?.id || "");
  const [project, setProject] = useState<Project | null>(null);
  const [categories, setCategories] = useState<CategoryBlock[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [tab, setTab] = useState<"bom" | "pfd" | "proposal" | "audit">("bom");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [feedbackBanner, setFeedbackBanner] = useState<string | null>(null);

  const loadWorkspace = () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    Promise.all([
      api.getProject(projectId),
      api.getCategories(),
      api.getAuditLogs(projectId).catch(() => []),
    ])
      .then(([p, cats, logs]) => {
        setProject(p);
        setCategories(cats);
        setAuditLogs(logs);
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : "Gagal memuat proyek");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadWorkspace();
    const onAuthChanged = () => loadWorkspace();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const handleProjectUpdated = (updated: Project, feedbackText?: string) => {
    setProject(updated);
    api.getAuditLogs(projectId).then(setAuditLogs).catch(() => undefined);
    if (feedbackText) {
      setFeedbackBanner(feedbackText);
      setTimeout(() => setFeedbackBanner(null), 3500);
    }
  };

  if (loading) {
    return (
      <div>
        <WorkspaceTopbar title="Memuat Workspace Proyek..." />
        <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12">
          <div className="tiwa-card flex items-center gap-3 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Memuat rincian BoM 16 kategori dan kalkulasi proyek...</span>
          </div>
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div>
        <WorkspaceTopbar title="Proyek Tidak Ditemukan" />
        <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12">
          <div
            role="alert"
            className="bg-[#FEE2E2] border border-[#FECACA] rounded-[12px] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-sm text-[#B91C1C]"
          >
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>Gagal memuat workspace proyek: {error || "Proyek tidak ditemukan"}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Link href="/" className="tiwa-secondary-btn">
                Kembali ke Daftar Proyek
              </Link>
              <button type="button" onClick={loadWorkspace} className="tiwa-primary-btn">
                Muat Ulang Proyek
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const s = project.summary_json;
  const proj = project.projection_params_json || {};

  return (
    <div>
      <WorkspaceTopbar
        title={project.client_name}
        leftExtra={
          <div className="hidden sm:inline-flex items-center gap-2">
            <Link
              href="/"
              className="w-9 h-9 rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] inline-flex items-center justify-center shrink-0"
              aria-label="Kembali ke Daftar Proyek"
              title="Daftar Proyek"
            >
              <ArrowLeft className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            </Link>
            <span className="mono-num text-[12px] font-medium px-2.5 py-1 rounded-[6px] bg-[#EEF2FF] text-[#3B3E95]">
              {project.proposal_no}
            </span>
          </div>
        }
        right={
          <div className="flex items-center gap-2.5">
            <div className="hidden md:inline-flex eval-tabs" role="tablist" aria-label="Tampilan Workspace Proyek">
              <button
                type="button"
                role="tab"
                aria-selected={tab === "bom"}
                onClick={() => setTab("bom")}
                className="eval-tab"
              >
                <Layers className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>BoM 16 Kategori</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "pfd"}
                onClick={() => setTab("pfd")}
                className="eval-tab"
              >
                <Workflow className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Diagram PFD</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "proposal"}
                onClick={() => setTab("proposal")}
                className="eval-tab"
              >
                <ScrollText className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Preview Proposal</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "audit"}
                onClick={() => setTab("audit")}
                className="eval-tab"
              >
                <ShieldCheck className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>
                  Audit &amp; Risiko
                  {project.consistency_report && project.consistency_report.critical_count > 0
                    ? ` (${project.consistency_report.critical_count})`
                    : ""}
                </span>
              </button>
            </div>

            <button
              type="button"
              disabled={regenerating}
              onClick={async () => {
                setRegenerating(true);
                try {
                  const updated = await api.regenerateBom(project.id);
                  handleProjectUpdated(updated, "BoM dirakit ulang sesuai aturan Decision Engine");
                } finally {
                  setRegenerating(false);
                }
              }}
              className="tiwa-secondary-btn min-h-[38px]"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${regenerating ? "animate-spin" : ""}`}
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span className="hidden sm:inline">Rakit Ulang BoM</span>
            </button>
          </div>
        }
      />

      <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12 space-y-5">
        {/* Mobile Tab Bar & Meta Strip */}
        <div className="bg-white border border-[#E2E8F0] rounded-[12px] px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="text-[13px] text-[#475569] tabular-nums flex flex-wrap items-center gap-2">
            <span className="font-semibold text-[#0F172A]">
              {project.system_type} {project.capacity_m3_day} m³/hari
            </span>
            <span>·</span>
            <span>Air Baku {project.raw_tds_ppm.toLocaleString("id-ID")} ppm TDS</span>
            <span>·</span>
            <span>UP: {project.attn_name}</span>
            <span>·</span>
            <span>{project.project_date}</span>
          </div>

          <div className="md:hidden eval-tabs" role="tablist" aria-label="Tampilan Workspace Seluler">
            <button type="button" role="tab" aria-selected={tab === "bom"} onClick={() => setTab("bom")} className="eval-tab">
              BoM
            </button>
            <button type="button" role="tab" aria-selected={tab === "pfd"} onClick={() => setTab("pfd")} className="eval-tab">
              PFD
            </button>
            <button type="button" role="tab" aria-selected={tab === "proposal"} onClick={() => setTab("proposal")} className="eval-tab">
              Proposal
            </button>
            <button type="button" role="tab" aria-selected={tab === "audit"} onClick={() => setTab("audit")} className="eval-tab">
              Audit
            </button>
          </div>
        </div>

        {feedbackBanner && (
          <div
            role="status"
            className="px-4 py-3 rounded-[12px] border border-[#86EFAC] bg-[#DCFCE7] text-[#15803D] text-[13px] font-medium flex items-center gap-2"
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" strokeWidth={2} aria-hidden="true" />
            <span>{feedbackBanner}</span>
          </div>
        )}

        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_360px] gap-6 items-start">
          <div className="flex flex-col gap-5 min-w-0">
            {tab === "bom" && (
              <>
                <CoPilotSidebar project={project} onProjectUpdated={handleProjectUpdated} />
                <BomTableEditor
                  project={project}
                  categories={categories}
                  onProjectUpdated={handleProjectUpdated}
                />
              </>
            )}

            {tab === "pfd" && (
              <PfdVisualizer project={project} onProjectUpdated={handleProjectUpdated} />
            )}

            {tab === "proposal" && (
              <section className="tiwa-card space-y-5">
                <div className="tiwa-card-head">
                  <h2 className="tiwa-card-title">
                    PROPOSAL: BIOWATER™ {project.capacity_m3_day} M3/DAY {project.system_type}{" "}
                    {project.raw_tds_ppm} PPM
                  </h2>
                  <span className="status-pill is-draft">Harga Paket Lump-Sum</span>
                </div>

                <div className="overflow-x-auto border border-[#E2E8F0] rounded-[8px]">
                  <table className="w-full text-[13.5px] text-left">
                    <thead>
                      <tr className="bg-[#F8FAFC] border-b border-[#E2E8F0] text-[12px] font-medium text-[#64748B]">
                        <th className="py-3 px-4">No</th>
                        <th className="py-3 px-4">Description</th>
                        <th className="py-3 px-4 text-right">Price</th>
                        <th className="py-3 px-4 text-center">Qty</th>
                        <th className="py-3 px-4 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      <tr>
                        <td className="py-3 px-4 tabular-nums">1</td>
                        <td className="py-3 px-4 font-semibold text-[#0F172A]">
                          BIOWATER {project.capacity_m3_day} M3/DAY {project.raw_tds_ppm} ppm{" "}
                          {project.system_type}
                        </td>
                        <td className="py-3 px-4 text-right tabular-nums">
                          {formatRp(s.ro_unit_selling_price)}
                        </td>
                        <td className="py-3 px-4 text-center">1 Lot</td>
                        <td className="py-3 px-4 text-right font-semibold tabular-nums">
                          {formatRp(s.ro_unit_selling_price)}
                        </td>
                      </tr>
                      {s.ro_installation_selling_price > 0 && (
                        <tr className="bg-[#F8FAFC]">
                          <td className="py-3 px-4 tabular-nums">2</td>
                          <td className="py-3 px-4 font-semibold text-[#0F172A]">
                            INSTALLATION COST (RO SYSTEM)
                          </td>
                          <td className="py-3 px-4 text-right tabular-nums">
                            {formatRp(s.ro_installation_selling_price)}
                          </td>
                          <td className="py-3 px-4 text-center">1 Lot</td>
                          <td className="py-3 px-4 text-right font-semibold tabular-nums">
                            {formatRp(s.ro_installation_selling_price)}
                          </td>
                        </tr>
                      )}
                      {s.include_distribution_system && (
                        <>
                          <tr>
                            <td className="py-3 px-4 tabular-nums">3</td>
                            <td className="py-3 px-4 font-semibold text-[#0F172A]">
                              DISTRIBUTION SYSTEM WITH UV &amp; CHLORINE DOSING
                            </td>
                            <td className="py-3 px-4 text-right tabular-nums">
                              {formatRp(s.dist_selling_price)}
                            </td>
                            <td className="py-3 px-4 text-center">1 Lot</td>
                            <td className="py-3 px-4 text-right font-semibold tabular-nums">
                              {formatRp(s.dist_selling_price)}
                            </td>
                          </tr>
                          {s.dist_installation_selling_price > 0 && (
                            <tr className="bg-[#F8FAFC]">
                              <td className="py-3 px-4 tabular-nums">4</td>
                              <td className="py-3 px-4 font-semibold text-[#0F172A]">
                                INSTALLATION COST (DISTRIBUTION SYSTEM)
                              </td>
                              <td className="py-3 px-4 text-right tabular-nums">
                                {formatRp(s.dist_installation_selling_price)}
                              </td>
                              <td className="py-3 px-4 text-center">1 Lot</td>
                              <td className="py-3 px-4 text-right font-semibold tabular-nums">
                                {formatRp(s.dist_installation_selling_price)}
                              </td>
                            </tr>
                          )}
                        </>
                      )}
                      <tr className="bg-[#F8FAFC] font-medium">
                        <td colSpan={4} className="py-2.5 px-4 text-right text-[#475569]">
                          Total (Excl. PPN)
                        </td>
                        <td className="py-2.5 px-4 text-right tabular-nums text-[#0F172A]">
                          {formatRp(s.subtotal_excl_ppn)}
                        </td>
                      </tr>
                      <tr className="bg-[#F8FAFC] font-medium">
                        <td colSpan={4} className="py-2.5 px-4 text-right text-[#475569]">
                          PPN 11%
                        </td>
                        <td className="py-2.5 px-4 text-right tabular-nums text-[#0F172A]">
                          {formatRp(s.ppn_11_amount)}
                        </td>
                      </tr>
                      <tr className="bg-[#EEF2FF] font-semibold">
                        <td colSpan={4} className="py-3 px-4 text-right text-[#3B3E95]">
                          Grand Total
                        </td>
                        <td className="py-3 px-4 text-right tabular-nums text-[#3B3E95]">
                          {formatRp(s.grand_total_incl_ppn)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-[13px]">
                  <div className="p-4 rounded-[8px] bg-[#F1F5F9] space-y-1.5">
                    <div className="font-semibold text-[#0F172A]">Design Basis (WAVE Summary)</div>
                    <div className="text-[#475569]">
                      Feed Flow:{" "}
                      <strong className="mono-num text-[#0F172A]">
                        {String(proj.feed_flow_m3h ?? 8)} m³/jam
                      </strong>
                    </div>
                    <div className="text-[#475569]">
                      Product Flow:{" "}
                      <strong className="mono-num text-[#0F172A]">
                        {String(proj.product_flow_m3h ?? 4)} m³/jam
                      </strong>
                    </div>
                    <div className="text-[#475569]">
                      Recovery:{" "}
                      <strong className="mono-num text-[#0F172A]">
                        {String(proj.recovery_pct ?? 50)}%
                      </strong>
                    </div>
                    <div className="text-[#475569]">
                      Permeate TDS Calc:{" "}
                      <strong className="mono-num text-[#0F172A]">
                        {String(proj.permeate_tds_ppm ?? 20)} ppm
                      </strong>
                    </div>
                    <div className="text-[#475569]">
                      Membrane:{" "}
                      <strong className="mono-num text-[#0F172A]">
                        {String(proj.membrane_qty ?? 4)}x {String(proj.membrane_model ?? "BW30 PRO-400")}
                      </strong>
                    </div>
                  </div>
                  <div className="p-4 rounded-[8px] border border-[#E2E8F0] bg-white space-y-2">
                    <div className="font-semibold text-[#0F172A]">Narasi Justifikasi Teknis Proposal</div>
                    <p className="text-[#0F172A] leading-relaxed">
                      {project.narrative_json?.advantages_summary}
                    </p>
                    <p className="text-[#475569] leading-relaxed">
                      {project.narrative_json?.treatment_justification}
                    </p>
                  </div>
                </div>
              </section>
            )}

            {tab === "audit" && (
              <section className="tiwa-card space-y-5">
                <div className="tiwa-card-head">
                  <h2 className="tiwa-card-title">Audit Konsistensi &amp; Log</h2>
                  {project.consistency_report && (
                    <span
                      className={`status-pill ${
                        project.consistency_report.overall_status === "FAIL"
                          ? "is-rejected"
                          : project.consistency_report.overall_status === "WARN"
                          ? "is-pending"
                          : "is-approved"
                      }`}
                    >
                      {project.consistency_report.overall_status}: {project.consistency_report.critical_count} Kritis,{" "}
                      {project.consistency_report.warning_count} Peringatan
                    </span>
                  )}
                </div>

                {project.consistency_report && (
                  <div className="space-y-2">
                    <h3 className="text-[13.5px] font-semibold text-[#0F172A]">
                      Pemeriksaan Konsistensi Otomatis
                    </h3>
                    <div className="space-y-2">
                      {project.consistency_report.checks.map((c, idx) => (
                        <div
                          key={`${c.code}-${idx}`}
                          className={`p-3 rounded-[8px] text-[13px] flex flex-wrap items-center justify-between gap-2 ${
                            c.severity === "CRITICAL"
                              ? "bg-[#FEE2E2] text-[#B91C1C]"
                              : c.severity === "WARNING"
                              ? "bg-[#FEF3C7] text-[#B45309]"
                              : "bg-[#DCFCE7] text-[#15803D]"
                          }`}
                        >
                          <div>
                            <span className="font-semibold mr-2">[{c.category}]</span>
                            <span className="text-[#0F172A]">{c.message}</span>
                          </div>
                          <span className="mono-num font-semibold text-[11.5px]">{c.severity}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {project.summary_json?.engineering_warnings &&
                  project.summary_json.engineering_warnings.length > 0 && (
                    <div className="p-3.5 rounded-[8px] bg-[#FEF3C7] text-[13px] text-[#0F172A] space-y-1">
                      <div className="font-semibold text-[#B45309]">Catatan Hidrolik &amp; Data Lab</div>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {project.summary_json.engineering_warnings.map((w, idx) => (
                          <li key={idx}>{w}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                <div className="space-y-2 overflow-x-auto">
                  <h3 className="text-[13.5px] font-semibold text-[#0F172A]">
                    Jejak Audit &amp; Approval ({auditLogs.length})
                  </h3>
                  {auditLogs.length === 0 ? (
                    <div className="p-4 rounded-[8px] border border-[#E2E8F0] text-[13px] text-[#64748B]">
                      Belum ada aktivitas tercatat untuk proyek ini.
                    </div>
                  ) : (
                    <table className="w-full text-[12.5px] text-left border border-[#E2E8F0] rounded-[8px] overflow-hidden">
                      <thead>
                        <tr className="bg-[#F8FAFC] border-b border-[#E2E8F0] text-[#64748B]">
                          <th className="py-2.5 px-3">Waktu</th>
                          <th className="py-2.5 px-3">Aktor (Role)</th>
                          <th className="py-2.5 px-3">Aksi</th>
                          <th className="py-2.5 px-3">Detail</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
                        {auditLogs.map((log) => (
                          <tr key={log.id}>
                            <td className="py-2 px-3 mono-num text-[12px] text-[#475569] whitespace-nowrap">
                              {log.created_at.replace("T", " ").slice(0, 19)}
                            </td>
                            <td className="py-2 px-3 font-medium text-[#0F172A]">
                              {log.actor_username} ({log.actor_role})
                            </td>
                            <td className="py-2 px-3 mono-num font-semibold text-[#3B3E95]">
                              {log.action}
                            </td>
                            <td className="py-2 px-3 mono-num text-[11.5px] text-[#64748B] break-all">
                              {JSON.stringify(log.detail_json)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </section>
            )}
          </div>

          <div className="min-w-0">
            <CommercialSummary project={project} onProjectUpdated={handleProjectUpdated} />
          </div>
        </div>
      </div>
    </div>
  );
}
