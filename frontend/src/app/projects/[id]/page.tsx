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
      <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] py-16">
        <div className="border-t-2 border-tiwa-brand py-12 flex items-center gap-3 text-base text-tiwa-stage">
          <Loader2 className="w-5 h-5 animate-spin text-tiwa-brand" aria-hidden="true" />
          <span>Memuat rincian BoM 16 kategori dan kalkulasi proyek...</span>
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] py-16">
        <div
          role="alert"
          className="border-2 border-red-700 bg-red-50 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-sm text-red-950"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>Gagal memuat workspace proyek: {error || "Proyek tidak ditemukan"}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Link href="/" className="yuga-pill-outline">
              Kembali ke Daftar Proyek
            </Link>
            <button type="button" onClick={loadWorkspace} className="yuga-pill">
              Muat Ulang Proyek
            </button>
          </div>
        </div>
      </div>
    );
  }

  const s = project.summary_json;
  const proj = project.projection_params_json || {};

  return (
    <div>
      {/* Band 1: Midnight Indigo Stage Header */}
      <section className="bg-tiwa-stage text-white py-10 sm:py-14">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="space-y-3 min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm text-white">
              <Link
                href="/"
                className="inline-flex items-center gap-1.5 font-normal py-1 yuga-link-fade"
              >
                <ArrowLeft className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                <span>Daftar Proyek</span>
              </Link>
              <span className="text-tiwa-mutedDark">/</span>
              <span className="font-mono font-bold text-tiwa-tint">{project.proposal_no}</span>
            </div>

            <h1 className="yuga-statement-inner text-white break-words">
              {project.client_name}
            </h1>

            <div className="text-sm text-tiwa-mutedDark tabular-nums">
              <span className="font-bold text-white">
                {project.system_type} {project.capacity_m3_day} m³/hari
              </span>
              {" • "}
              <span>Air Baku {project.raw_tds_ppm} ppm TDS</span>
              {" • "}
              <span>UP: {project.attn_name}</span>
              {" • "}
              <span>{project.project_date}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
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
              className="yuga-pill-inverse gap-2"
            >
              <RefreshCw
                className={`w-4 h-4 ${regenerating ? "animate-spin" : ""}`}
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Rakit Ulang BoM</span>
            </button>

            <div
              role="tablist"
              aria-label="Tampilan Workspace Proyek"
              className="flex flex-wrap bg-tiwa-tile p-1 rounded-[90px] border border-white/25"
            >
              <button
                type="button"
                role="tab"
                aria-selected={tab === "bom"}
                onClick={() => setTab("bom")}
                className={`px-4 min-h-[42px] rounded-[90px] text-xs sm:text-sm inline-flex items-center gap-1.5 transition-colors ${
                  tab === "bom"
                    ? "bg-white text-tiwa-brand font-bold"
                    : "text-white font-normal hover:opacity-75"
                }`}
              >
                <Layers className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                <span>BoM 16 Kategori</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "pfd"}
                onClick={() => setTab("pfd")}
                className={`px-4 min-h-[42px] rounded-[90px] text-xs sm:text-sm inline-flex items-center gap-1.5 transition-colors ${
                  tab === "pfd"
                    ? "bg-white text-tiwa-brand font-bold"
                    : "text-white font-normal hover:opacity-75"
                }`}
              >
                <Workflow className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                <span>Diagram PFD</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "proposal"}
                onClick={() => setTab("proposal")}
                className={`px-4 min-h-[42px] rounded-[90px] text-xs sm:text-sm inline-flex items-center gap-1.5 transition-colors ${
                  tab === "proposal"
                    ? "bg-white text-tiwa-brand font-bold"
                    : "text-white font-normal hover:opacity-75"
                }`}
              >
                <ScrollText className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                <span>Preview Proposal</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "audit"}
                onClick={() => setTab("audit")}
                className={`px-4 min-h-[42px] rounded-[90px] text-xs sm:text-sm inline-flex items-center gap-1.5 transition-colors ${
                  tab === "audit"
                    ? "bg-white text-tiwa-brand font-bold"
                    : "text-white font-normal hover:opacity-75"
                }`}
              >
                <ShieldCheck className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                <span>
                  Audit &amp; Risiko
                  {project.consistency_report && project.consistency_report.critical_count > 0
                    ? ` (${project.consistency_report.critical_count})`
                    : ""}
                </span>
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Band 2: Exhibition White Engineering Workbench */}
      <section className="bg-white text-tiwa-stage py-10 sm:py-12">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] space-y-6">
          {feedbackBanner && (
            <div
              role="status"
              className="px-4 py-3 border-2 border-tiwa-brand bg-white text-tiwa-stage text-xs sm:text-sm font-bold flex items-center gap-2 animate-flash-confirm"
            >
              <CheckCircle2 className="w-4 h-4 shrink-0 text-tiwa-brand" strokeWidth={2} aria-hidden="true" />
              <span>{feedbackBanner}</span>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            <div className="lg:col-span-8 space-y-8 min-w-0">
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
                <div className="border-t-2 border-tiwa-brand pt-6 space-y-6">
                  <div className="border-b border-tiwa-brand pb-4">
                    <h2 className="text-xl sm:text-2xl font-semibold text-tiwa-brand tracking-tight uppercase">
                      PROPOSAL : BIOWATER™ {project.capacity_m3_day} M3/DAY {project.system_type}{" "}
                      {project.raw_tds_ppm} PPM
                    </h2>
                  </div>

                  <div className="space-y-3 overflow-x-auto">
                    <h3 className="text-sm font-bold text-tiwa-stage">
                      Tabel Quotation Klien (Harga Paket Lump-Sum)
                    </h3>
                    <table className="w-full text-xs border border-tiwa-brand">
                      <thead className="bg-tiwa-brand text-white">
                        <tr>
                          <th className="py-3 px-3 text-left">No</th>
                          <th className="py-3 px-3 text-left">Description</th>
                          <th className="py-3 px-3 text-right">Price</th>
                          <th className="py-3 px-3 text-center">Qty</th>
                          <th className="py-3 px-3 text-right">Total</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-indigo-200">
                        <tr className="bg-white">
                          <td className="py-3 px-3 tabular-nums">1</td>
                          <td className="py-3 px-3 font-bold text-tiwa-stage">
                            BIOWATER {project.capacity_m3_day} M3/DAY {project.raw_tds_ppm} ppm{" "}
                            {project.system_type}
                          </td>
                          <td className="py-3 px-3 text-right tabular-nums">
                            {formatRp(s.ro_unit_selling_price)}
                          </td>
                          <td className="py-3 px-3 text-center">1 Lot</td>
                          <td className="py-3 px-3 text-right font-bold tabular-nums">
                            {formatRp(s.ro_unit_selling_price)}
                          </td>
                        </tr>
                        {s.ro_installation_selling_price > 0 && (
                          <tr className="bg-tiwa-surface/50">
                            <td className="py-3 px-3 tabular-nums">2</td>
                            <td className="py-3 px-3 font-bold text-tiwa-stage">
                              INSTALLATION COST (RO SYSTEM)
                            </td>
                            <td className="py-3 px-3 text-right tabular-nums">
                              {formatRp(s.ro_installation_selling_price)}
                            </td>
                            <td className="py-3 px-3 text-center">1 Lot</td>
                            <td className="py-3 px-3 text-right font-bold tabular-nums">
                              {formatRp(s.ro_installation_selling_price)}
                            </td>
                          </tr>
                        )}
                        {s.include_distribution_system && (
                          <>
                            <tr className="bg-white">
                              <td className="py-3 px-3 tabular-nums">3</td>
                              <td className="py-3 px-3 font-bold text-tiwa-stage">
                                DISTRIBUTION SYSTEM WITH UV &amp; CHLORINE DOSING
                              </td>
                              <td className="py-3 px-3 text-right tabular-nums">
                                {formatRp(s.dist_selling_price)}
                              </td>
                              <td className="py-3 px-3 text-center">1 Lot</td>
                              <td className="py-3 px-3 text-right font-bold tabular-nums">
                                {formatRp(s.dist_selling_price)}
                              </td>
                            </tr>
                            {s.dist_installation_selling_price > 0 && (
                              <tr className="bg-tiwa-surface/50">
                                <td className="py-3 px-3 tabular-nums">4</td>
                                <td className="py-3 px-3 font-bold text-tiwa-stage">
                                  INSTALLATION COST (DISTRIBUTION SYSTEM)
                                </td>
                                <td className="py-3 px-3 text-right tabular-nums">
                                  {formatRp(s.dist_installation_selling_price)}
                                </td>
                                <td className="py-3 px-3 text-center">1 Lot</td>
                                <td className="py-3 px-3 text-right font-bold tabular-nums">
                                  {formatRp(s.dist_installation_selling_price)}
                                </td>
                              </tr>
                            )}
                          </>
                        )}
                        <tr className="bg-tiwa-surface font-bold">
                          <td colSpan={4} className="py-2.5 px-3 text-right text-tiwa-stage">
                            Total (Excl. PPN)
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-tiwa-stage">
                            {formatRp(s.subtotal_excl_ppn)}
                          </td>
                        </tr>
                        <tr className="bg-tiwa-surface font-bold">
                          <td colSpan={4} className="py-2.5 px-3 text-right text-tiwa-stage">
                            PPN 11%
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-tiwa-stage">
                            {formatRp(s.ppn_11_amount)}
                          </td>
                        </tr>
                        <tr className="bg-tiwa-stage text-white font-semibold text-sm">
                          <td colSpan={4} className="py-3 px-3 text-right">
                            Grand Total
                          </td>
                          <td className="py-3 px-3 text-right tabular-nums text-tiwa-tint">
                            {formatRp(s.grand_total_incl_ppn)}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs pt-2">
                    <div className="p-4 border border-tiwa-brand bg-white space-y-1.5">
                      <div className="font-bold text-sm text-tiwa-brand">Design Basis (WAVE Summary)</div>
                      <div>
                        Feed Flow:{" "}
                        <strong className="tabular-nums">
                          {String(proj.feed_flow_m3h ?? 8)} m³/jam
                        </strong>
                      </div>
                      <div>
                        Product Flow:{" "}
                        <strong className="tabular-nums">
                          {String(proj.product_flow_m3h ?? 4)} m³/jam
                        </strong>
                      </div>
                      <div>
                        Recovery:{" "}
                        <strong className="tabular-nums">{String(proj.recovery_pct ?? 50)}%</strong>
                      </div>
                      <div>
                        Permeate TDS Calc:{" "}
                        <strong className="tabular-nums">
                          {String(proj.permeate_tds_ppm ?? 20)} ppm
                        </strong>
                      </div>
                      <div>
                        Membrane:{" "}
                        <strong className="tabular-nums">
                          {String(proj.membrane_qty ?? 4)}x{" "}
                          {String(proj.membrane_model ?? "BW30 PRO-400")}
                        </strong>
                      </div>
                    </div>
                    <div className="p-4 border border-tiwa-brand bg-tiwa-surface/60 space-y-2">
                      <div className="font-bold text-sm text-tiwa-brand">
                        Narasi Justifikasi Teknis Proposal
                      </div>
                      <p className="text-tiwa-stage leading-relaxed">
                        {project.narrative_json?.advantages_summary}
                      </p>
                      <p className="text-tiwa-mutedLight leading-relaxed">
                        {project.narrative_json?.treatment_justification}
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {tab === "audit" && (
                <div className="border-t-2 border-tiwa-brand pt-6 space-y-6">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-tiwa-brand pb-4">
                    <h2 className="text-xl font-semibold text-tiwa-brand tracking-tight uppercase">
                      Audit Konsistensi &amp; Log
                    </h2>
                    {project.consistency_report && (
                      <span
                        className={`px-3 py-1 rounded-[90px] text-xs font-semibold border ${
                          project.consistency_report.overall_status === "FAIL"
                            ? "bg-red-100 text-red-900 border-red-700"
                            : project.consistency_report.overall_status === "WARN"
                            ? "bg-amber-100 text-amber-900 border-amber-700"
                            : "bg-emerald-100 text-emerald-900 border-emerald-700"
                        }`}
                      >
                        {project.consistency_report.overall_status}: {project.consistency_report.critical_count} Kritis,{" "}
                        {project.consistency_report.warning_count} Peringatan
                      </span>
                    )}
                  </div>

                  {project.consistency_report && (
                    <div className="space-y-2">
                      <h3 className="text-sm font-bold text-tiwa-stage">Pemeriksaan Konsistensi Otomatis</h3>
                      <div className="space-y-2">
                        {project.consistency_report.checks.map((c, idx) => (
                          <div
                            key={`${c.code}-${idx}`}
                            className={`p-3 border text-xs flex flex-wrap items-center justify-between gap-2 ${
                              c.severity === "CRITICAL"
                                ? "bg-red-50 border-red-700 text-red-950"
                                : c.severity === "WARNING"
                                ? "bg-amber-50 border-amber-700 text-amber-950"
                                : "bg-emerald-50 border-emerald-700 text-emerald-950"
                            }`}
                          >
                            <div>
                              <span className="font-bold mr-2">[{c.category}]</span>
                              <span>{c.message}</span>
                            </div>
                            <span className="font-mono font-bold text-[11px]">{c.severity}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {project.summary_json?.engineering_warnings && project.summary_json.engineering_warnings.length > 0 && (
                    <div className="p-4 border border-amber-700 bg-amber-50 text-xs text-amber-950 space-y-1">
                      <div className="font-bold">Catatan Hidrolik &amp; Data Lab:</div>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {project.summary_json.engineering_warnings.map((w, idx) => (
                          <li key={idx}>{w}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="space-y-2 overflow-x-auto">
                    <h3 className="text-sm font-bold text-tiwa-stage">Jejak Audit &amp; Approval ({auditLogs.length})</h3>
                    {auditLogs.length === 0 ? (
                      <div className="p-4 border border-tiwa-border text-xs text-tiwa-mutedLight">
                        Belum ada aktivitas tercatat untuk proyek ini.
                      </div>
                    ) : (
                      <table className="w-full text-xs border border-tiwa-brand">
                        <thead>
                          <tr className="bg-tiwa-stage text-white">
                            <th className="py-2 px-3 text-left">Waktu</th>
                            <th className="py-2 px-3 text-left">Aktor (Role)</th>
                            <th className="py-2 px-3 text-left">Aksi</th>
                            <th className="py-2 px-3 text-left">Detail</th>
                          </tr>
                        </thead>
                        <tbody>
                          {auditLogs.map((log) => (
                            <tr key={log.id} className="border-t border-tiwa-border bg-white">
                              <td className="py-2 px-3 font-mono text-[11px] tabular-nums whitespace-nowrap">
                                {log.created_at.replace("T", " ").slice(0, 19)}
                              </td>
                              <td className="py-2 px-3 font-medium">
                                {log.actor_username} ({log.actor_role})
                              </td>
                              <td className="py-2 px-3 font-mono font-bold text-tiwa-brand">{log.action}</td>
                              <td className="py-2 px-3 font-mono text-[11px] text-tiwa-mutedLight break-all">
                                {JSON.stringify(log.detail_json)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="lg:col-span-4 min-w-0">
              <CommercialSummary project={project} onProjectUpdated={handleProjectUpdated} />
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
