"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, Download, FileSpreadsheet, Loader2, RefreshCw } from "lucide-react";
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
      {/* Band 1: Midnight Indigo Operational Dashboard Header */}
      <section className="bg-tiwa-stage text-white py-12 sm:py-16">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-8 flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-3xl space-y-3">
            <h1 className="yuga-statement-inner text-white">
              DASHBOARD PROYEK &amp; PENAWARAN RO
            </h1>
            <p className="text-sm sm:text-base text-tiwa-mutedDark">
              Kelola HPP 16 kategori, simulasi WAVE, dan dokumen proposal klien.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              href="/catalog"
              className="px-6 min-h-12 bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-stage border border-white/25 rounded-[90px] text-base inline-flex items-center justify-center transition-colors"
            >
              Kelola Katalog SKU
            </Link>
            <Link href="/projects/new" className="yuga-pill-inverse">
              Buat Penawaran Baru
            </Link>
          </div>
        </div>
      </section>

      {/* Band 2: Operational KPI Metrics & Saved RO Projects Table */}
      <section className="bg-white text-tiwa-stage py-12 sm:py-16">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-8 space-y-10 sm:space-y-12">
          {/* Ruled Real Operational Metrics Strip */}
          {!loading && !error && (
            <dl className="grid grid-cols-2 lg:grid-cols-4 gap-6 border-t border-tiwa-brand pt-6">
              <div>
                <dt className="text-sm text-tiwa-mutedLight">Total Proyek Tersimpan</dt>
                <dd className="text-4xl sm:text-5xl font-semibold tracking-tight text-tiwa-brand tabular-nums mt-2">
                  {projects.length}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-tiwa-mutedLight">Proposal Disetujui</dt>
                <dd className="text-4xl sm:text-5xl font-semibold tracking-tight text-tiwa-stage tabular-nums mt-2">
                  {approvedCount}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-tiwa-mutedLight">Rata-rata Gross Margin</dt>
                <dd className="text-4xl sm:text-5xl font-semibold tracking-tight text-tiwa-brand tabular-nums mt-2">
                  {avgMargin}%
                </dd>
              </div>
              <div>
                <dt className="text-sm text-tiwa-mutedLight">SKU Katalog Master</dt>
                <dd className="text-4xl sm:text-5xl font-semibold tracking-tight text-tiwa-stage tabular-nums mt-2">
                  {catalogCount}
                </dd>
              </div>
            </dl>
          )}

          {/* Explicit Loading State */}
          {loading && (
            <div className="border-t border-tiwa-brand pt-6 py-10 flex items-center gap-3 text-base text-tiwa-stage">
              <Loader2 className="w-5 h-5 animate-spin text-tiwa-brand" aria-hidden="true" />
              <span>Memuat daftar proyek RO dan katalog komponen TiWA...</span>
            </div>
          )}

          {/* Explicit Error State */}
          {!loading && error && (
            <div
              role="alert"
              className="border-t-2 border-red-700 bg-red-50 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-sm text-red-900"
            >
              <div className="flex items-center gap-2.5">
                <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>Gagal memuat data proyek: {error}</span>
              </div>
              <button
                type="button"
                onClick={loadData}
                className="yuga-pill-outline"
              >
                <RefreshCw className="w-4 h-4 mr-2" strokeWidth={1.75} aria-hidden="true" />
                <span>Muat Ulang</span>
              </button>
            </div>
          )}

          {/* Explicit Empty State */}
          {!loading && !error && projects.length === 0 && (
            <div className="border-t border-tiwa-brand pt-6 py-12 space-y-6">
              <p className="text-lg text-tiwa-stage max-w-xl">
                Belum ada proyek penawaran tersimpan di database. Mulai dengan menyusun BoM proyek RO pertama.
              </p>
              <Link href="/projects/new" className="yuga-pill">
                Buat Penawaran Pertama
              </Link>
            </div>
          )}

          {/* Ruled Project Table */}
          {!loading && !error && projects.length > 0 && (
            <div className="border-t border-tiwa-brand pt-6">
              <div className="flex items-baseline justify-between mb-4">
                <h3 className="text-2xl sm:text-[32px] leading-[30px] font-bold text-tiwa-stage">
                  Daftar Penawaran Proyek RO
                </h3>
                <span className="text-sm font-medium text-tiwa-mutedLight tabular-nums">
                  {projects.length} proyek
                </span>
              </div>

              <div className="overflow-x-auto border-t border-tiwa-brand">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-tiwa-brand bg-tiwa-surface text-left text-xs font-bold uppercase text-tiwa-stage">
                      <th className="py-3.5 px-3">Klien &amp; Nomor Proposal</th>
                      <th className="py-3.5 px-3">Spesifikasi Unit</th>
                      <th className="py-3.5 px-3 text-right">Total HPP</th>
                      <th className="py-3.5 px-3 text-right">Grand Total (PPN 11%)</th>
                      <th className="py-3.5 px-3">Status</th>
                      <th className="py-3.5 pl-4 pr-2 text-right">Tindakan</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-indigo-200">
                    {projects.map((p) => {
                      const s = p.summary_json || {};
                      return (
                        <tr key={p.id} className="hover:bg-tiwa-surface/50 transition-colors">
                          <td className="py-4 px-3">
                            <Link
                              href={`/projects/${p.id}`}
                              className="font-bold text-tiwa-brand hover:underline block text-base"
                            >
                              {p.client_name}
                            </Link>
                            <div className="text-xs text-tiwa-mutedLight mt-1">
                              <span className="font-mono text-tiwa-stage">{p.proposal_no}</span> |{" "}
                              {p.project_date}
                            </div>
                          </td>
                          <td className="py-4 px-3 tabular-nums">
                            <div className="font-bold text-tiwa-stage">
                              {p.system_type} {p.capacity_m3_day} m³/hari
                            </div>
                            <div className="text-xs text-tiwa-mutedLight">
                              {p.raw_tds_ppm} ppm TDS
                            </div>
                          </td>
                          <td className="py-4 px-3 text-right tabular-nums text-tiwa-stage">
                            {formatRp(s.total_hpp_all)}
                          </td>
                          <td className="py-4 px-3 text-right tabular-nums font-bold text-tiwa-brand text-base">
                            {formatRp(s.grand_total_incl_ppn)}
                          </td>
                          <td className="py-4 px-3">
                            <span
                              className={`inline-block px-2.5 py-1 text-xs font-bold border ${
                                p.status === "APPROVED"
                                  ? "bg-tiwa-brand text-white border-tiwa-brand"
                                  : "bg-white text-tiwa-brand border-tiwa-brand"
                              }`}
                            >
                              {p.status}
                            </span>
                          </td>
                          <td className="py-4 pl-4 pr-2 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-2">
                              <a
                                href={exportUrl(p.id, "hpp.xlsx")}
                                target="_blank"
                                rel="noreferrer"
                                aria-label={`Unduh Excel HPP ${p.client_name}`}
                                title="Unduh Excel HPP"
                                className="w-11 h-11 inline-flex items-center justify-center text-tiwa-brand bg-white hover:bg-tiwa-brand hover:text-white border border-tiwa-brand rounded-full transition-colors"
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
                                  className="w-11 h-11 inline-flex items-center justify-center text-tiwa-brand bg-white hover:bg-tiwa-brand hover:text-white border border-tiwa-brand rounded-full transition-colors"
                                >
                                  <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                                </a>
                              )}
                              <Link
                                href={`/projects/${p.id}`}
                                className="px-5 min-h-[44px] bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border-2 border-tiwa-brand rounded-[90px] text-sm font-normal inline-flex items-center transition-colors"
                              >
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
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
