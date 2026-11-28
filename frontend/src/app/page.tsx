"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, Download, FileSpreadsheet, Loader2, Plus, RefreshCw } from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { api, exportUrl, formatRp } from "@/lib/api";
import { Project } from "@/lib/types";

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [catalogCount, setCatalogCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = () => {
    setLoading(true);
    setError(null);
    Promise.all([api.getProjects(), api.getCatalogItems()])
      .then(([pList, cList]) => {
        setProjects(pList);
        setCatalogCount(cList.length);
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : "Gagal memuat data proyek");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
    const onAuthChanged = () => loadData();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
  }, []);

  const approvedCount = projects.filter((p) => p.status === "APPROVED").length;
  const avgMargin =
    projects.length > 0
      ? (
          projects.reduce((acc, p) => acc + (p.summary_json?.gross_margin_pct || 0), 0) /
          projects.length
        ).toFixed(1)
      : "0.0";

  return (
    <div>
      <WorkspaceTopbar
        title="Daftar Proyek & Penawaran RO"
        right={
          <>
            <Link href="/catalog" className="tiwa-secondary-btn">
              Katalog SKU
            </Link>
            <Link href="/projects/new" className="tiwa-primary-btn">
              <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
              <span>Buat Penawaran Baru</span>
            </Link>
          </>
        }
      />

      <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12 space-y-5">
        {/* KPI Strip */}
        {!loading && !error && (
          <dl className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-[#E2E8F0] rounded-[12px] p-5">
              <dt className="text-[12.5px] font-medium text-[#64748B]">Total Proyek Tersimpan</dt>
              <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums mt-1.5">
                {projects.length}
              </dd>
            </div>
            <div className="bg-white border border-[#E2E8F0] rounded-[12px] p-5">
              <dt className="text-[12.5px] font-medium text-[#64748B]">Proposal Disetujui</dt>
              <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#15803D] tabular-nums mt-1.5">
                {approvedCount}
              </dd>
            </div>
            <div className="bg-white border border-[#E2E8F0] rounded-[12px] p-5">
              <dt className="text-[12.5px] font-medium text-[#64748B]">Rata-rata Gross Margin</dt>
              <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#3B3E95] tabular-nums mt-1.5">
                {avgMargin}%
              </dd>
            </div>
            <div className="bg-white border border-[#E2E8F0] rounded-[12px] p-5">
              <dt className="text-[12.5px] font-medium text-[#64748B]">SKU Katalog Master</dt>
              <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums mt-1.5">
                {catalogCount.toLocaleString("id-ID")}
              </dd>
            </div>
          </dl>
        )}

        {/* Loading State */}
        {loading && (
          <div className="tiwa-card flex items-center gap-3 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Memuat daftar proyek RO dan katalog komponen TiWA...</span>
          </div>
        )}

        {/* Error State */}
        {!loading && error && (
          <div
            role="alert"
            className="bg-[#FEE2E2] border border-[#FECACA] rounded-[12px] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-sm text-[#B91C1C]"
          >
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>Gagal memuat data proyek: {error}</span>
            </div>
            <button type="button" onClick={loadData} className="tiwa-secondary-btn">
              <RefreshCw className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Muat Ulang</span>
            </button>
          </div>
        )}

        {/* Empty State */}
        {!loading && !error && projects.length === 0 && (
          <div className="tiwa-card space-y-4">
            <p className="text-sm text-[#475569] max-w-xl">
              Belum ada proyek penawaran tersimpan di database. Mulai dengan menyusun BoM proyek RO pertama.
            </p>
            <div>
              <Link href="/projects/new" className="tiwa-primary-btn">
                Buat Penawaran Pertama
              </Link>
            </div>
          </div>
        )}

        {/* Saved Projects Table Card */}
        {!loading && !error && projects.length > 0 && (
          <section className="bg-white border border-[#E2E8F0] rounded-[12px] overflow-hidden">
            <div className="px-6 py-4 border-b border-[#E2E8F0] flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[15px] font-semibold text-[#0F172A]">Daftar Penawaran Proyek RO</h2>
              <span className="text-[12.5px] text-[#64748B] tabular-nums">
                {projects.length} proyek
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-[13.5px] text-left">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[12px] font-medium text-[#64748B]">
                    <th className="py-3 px-6">Klien &amp; Nomor Proposal</th>
                    <th className="py-3 px-4">Spesifikasi Unit</th>
                    <th className="py-3 px-4 text-right">Total HPP</th>
                    <th className="py-3 px-4 text-right">Grand Total (PPN 11%)</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-6 text-right">Tindakan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {projects.map((p) => {
                    const s = p.summary_json || {};
                    const statusClass =
                      p.status === "APPROVED"
                        ? "is-approved"
                        : p.status === "READY"
                        ? "is-pending"
                        : "is-draft";
                    return (
                      <tr key={p.id} className="hover:bg-[#F8FAFC] transition-colors">
                        <td className="py-3.5 px-6">
                          <Link
                            href={`/projects/${p.id}`}
                            className="font-semibold text-[#3B3E95] hover:underline block"
                          >
                            {p.client_name}
                          </Link>
                          <div className="text-[12px] text-[#64748B] mt-0.5 flex flex-wrap items-center gap-1.5">
                            <span className="mono-num text-[#0F172A]">{p.proposal_no}</span>
                            <span>·</span>
                            <span>{p.project_date}</span>
                          </div>
                        </td>
                        <td className="py-3.5 px-4 tabular-nums">
                          <div className="font-medium text-[#0F172A]">
                            {p.system_type} {p.capacity_m3_day} m³/hari
                          </div>
                          <div className="text-[12px] text-[#64748B]">
                            {p.raw_tds_ppm.toLocaleString("id-ID")} ppm TDS
                          </div>
                        </td>
                        <td className="py-3.5 px-4 text-right tabular-nums text-[#475569]">
                          {formatRp(s.total_hpp_all)}
                        </td>
                        <td className="py-3.5 px-4 text-right tabular-nums font-semibold text-[#0F172A]">
                          {formatRp(s.grand_total_incl_ppn)}
                        </td>
                        <td className="py-3.5 px-4">
                          <span className={`status-pill ${statusClass}`}>{p.status}</span>
                        </td>
                        <td className="py-3.5 px-6 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-2">
                            <a
                              href={exportUrl(p.id, "hpp.xlsx")}
                              target="_blank"
                              rel="noreferrer"
                              aria-label={`Unduh Excel HPP ${p.client_name}`}
                              title="Unduh Excel HPP"
                              className="w-9 h-9 inline-flex items-center justify-center rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] transition-colors"
                            >
                              <FileSpreadsheet className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                            </a>
                            {!s.pdf_export_locked && (
                              <a
                                href={exportUrl(p.id, "proposal.pdf")}
                                target="_blank"
                                rel="noreferrer"
                                aria-label={`Unduh Proposal PDF ${p.client_name}`}
                                title="Unduh Proposal PDF"
                                className="w-9 h-9 inline-flex items-center justify-center rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] transition-colors"
                              >
                                <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                              </a>
                            )}
                            <Link href={`/projects/${p.id}`} className="tiwa-primary-btn min-h-[36px] px-3.5 text-xs">
                              Buka BoM
                            </Link>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
