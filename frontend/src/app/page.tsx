"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FolderOpen,
  Layers,
  Loader2,
  Package,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { useWorkspaceShell, WorkspaceTopbar } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { RaisedButton } from "@/components/ui/raised-button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, exportUrl, formatRp } from "@/lib/api";
import { Project } from "@/lib/types";

export default function DashboardPage() {
  const { user } = useWorkspaceShell();
  const [projects, setProjects] = useState<Project[]>([]);
  const [catalogCount, setCatalogCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);

  const canDeleteDraft = !user || user.role !== "SALES";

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

  useEffect(() => {
    if (!deleteTarget) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !deleting) {
        setDeleteTarget(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [deleteTarget, deleting]);

  const handleConfirmDeleteDraft = async () => {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    setDeleteErr(null);
    const target = deleteTarget;
    try {
      await api.deleteProject(target.id);
      setProjects((prev) => prev.filter((item) => item.id !== target.id));
      setDeleteTarget(null);
      setActionMsg(`Draft "${target.client_name}" (${target.proposal_no}) berhasil dihapus.`);
      window.setTimeout(() => setActionMsg(null), 4000);
    } catch (e: unknown) {
      setDeleteErr(e instanceof Error ? e.message : "Gagal menghapus draft proyek.");
    } finally {
      setDeleting(false);
    }
  };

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
            <RaisedButton asChild variant="surface" size="sm">
              <Link href="/catalog">Katalog SKU</Link>
            </RaisedButton>
            <RaisedButton asChild size="sm">
              <Link href="/projects/new">
                <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
                <span>Buat Penawaran Baru</span>
              </Link>
            </RaisedButton>
          </>
        }
      />

      <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12 space-y-5">
        {/* KPI Strip (ObsidianUI Cards + Minimal Skeuomorphism) */}
        {!loading && !error ? (
          <dl className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Total Proyek Tersimpan</dt>
                <CardAction>
                  <span className="size-8 rounded-[9px] bg-[#EEF2FF] border border-[#C7D2FE] shadow-[inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center text-[#3B3E95]">
                    <Layers className="w-4 h-4" aria-hidden="true" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums">
                  {projects.length}
                </dd>
              </CardContent>
            </Card>

            <Card className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Proposal Disetujui</dt>
                <CardAction>
                  <span className="size-8 rounded-[9px] bg-[#DCFCE7] border border-[#86EFAC] shadow-[inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center text-[#15803D]">
                    <ShieldCheck className="w-4 h-4" aria-hidden="true" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#15803D] tabular-nums">
                  {approvedCount}
                </dd>
              </CardContent>
            </Card>

            <Card className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Rata-rata Gross Margin</dt>
                <CardAction>
                  <span className="size-8 rounded-[9px] bg-[#EEF2FF] border border-[#C7D2FE] shadow-[inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center text-[#3B3E95]">
                    <TrendingUp className="w-4 h-4" aria-hidden="true" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#3B3E95] tabular-nums">
                  {avgMargin}%
                </dd>
              </CardContent>
            </Card>

            <Card className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">SKU Katalog Master</dt>
                <CardAction>
                  <span className="size-8 rounded-[9px] bg-[#F1F5F9] border border-[#CBD5E1] shadow-[inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center text-[#475569]">
                    <Package className="w-4 h-4" aria-hidden="true" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums">
                  {catalogCount.toLocaleString("id-ID")}
                </dd>
              </CardContent>
            </Card>
          </dl>
        ) : null}

        {/* Action Feedback */}
        {actionMsg ? (
          <Alert variant="success" role="status">
            <CheckCircle2 className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
            <AlertDescription className="font-medium">{actionMsg}</AlertDescription>
          </Alert>
        ) : null}

        {/* Loading State (ObsidianUI Skeleton) */}
        {loading ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {[0, 1, 2, 3].map((k) => (
                <Card key={k} className="p-5 gap-3">
                  <Skeleton className="h-4 w-28" />
                  <Skeleton className="h-8 w-20" />
                </Card>
              ))}
            </div>
            <Card className="p-5 gap-3">
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </Card>
          </div>
        ) : null}

        {/* Error State */}
        {!loading && error ? (
          <Alert variant="destructive" className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>Gagal memuat data proyek: {error}</span>
            </div>
            <RaisedButton type="button" variant="surface" size="sm" onClick={loadData}>
              <RefreshCw className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Muat Ulang</span>
            </RaisedButton>
          </Alert>
        ) : null}

        {/* Empty State (ObsidianUI Empty) */}
        {!loading && !error && projects.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <FolderOpen className="w-5 h-5" aria-hidden="true" />
              </EmptyMedia>
              <EmptyTitle>Belum ada proyek penawaran</EmptyTitle>
              <EmptyDescription>
                Mulai dengan menyusun BoM proyek RO pertama dari dokumen WAVE atau hasil uji lab air.
              </EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <RaisedButton asChild>
                <Link href="/projects/new">
                  <Plus className="w-4 h-4" aria-hidden="true" />
                  <span>Buat Penawaran Pertama</span>
                </Link>
              </RaisedButton>
            </EmptyContent>
          </Empty>
        ) : null}

        {/* Saved Projects Table Card (ObsidianUI Card + Table + Badge) */}
        {!loading && !error && projects.length > 0 ? (
          <Card className="py-0 gap-0 overflow-hidden">
            <CardHeader className="px-6 py-4 border-b border-[#E2E8F0] flex flex-row items-center justify-between gap-2">
              <CardTitle className="text-[15px] text-[#0F172A]">Daftar Penawaran Proyek RO</CardTitle>
              <Badge variant="secondary" className="tabular-nums">
                {projects.length} proyek
              </Badge>
            </CardHeader>

            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="px-6">Klien &amp; Nomor Proposal</TableHead>
                  <TableHead>Spesifikasi Unit</TableHead>
                  <TableHead className="text-right">Total HPP</TableHead>
                  <TableHead className="text-right">Grand Total (PPN 11%)</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="px-6 text-right">Tindakan</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {projects.map((p) => {
                  const s = p.summary_json || {};
                  const badgeCls =
                    p.status === "APPROVED"
                      ? "bg-gradient-to-b from-[#ECFDF5] to-[#DCFCE7] text-[#15803D] border-[#86EFAC]"
                      : p.status === "READY"
                        ? "bg-gradient-to-b from-[#FFFBEB] to-[#FEF3C7] text-[#B45309] border-[#FDE68A]"
                        : "bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] text-[#3B3E95] border-[#C7D2FE]";
                  return (
                    <TableRow key={p.id}>
                      <TableCell className="py-3.5 px-6">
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
                      </TableCell>
                      <TableCell className="py-3.5 tabular-nums">
                        <div className="font-medium text-[#0F172A]">
                          {p.system_type} {p.capacity_m3_day} m³/hari
                        </div>
                        <div className="text-[12px] text-[#64748B]">
                          {p.raw_tds_ppm.toLocaleString("id-ID")} ppm TDS
                        </div>
                      </TableCell>
                      <TableCell className="py-3.5 text-right tabular-nums text-[#475569]">
                        {formatRp(s.total_hpp_all)}
                      </TableCell>
                      <TableCell className="py-3.5 text-right tabular-nums font-semibold text-[#0F172A]">
                        {formatRp(s.grand_total_incl_ppn)}
                      </TableCell>
                      <TableCell className="py-3.5">
                        <Badge variant="outline" className={badgeCls}>
                          {p.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="py-3.5 px-6 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-2">
                          <Button asChild variant="outline" size="icon" className="rounded-[9px]">
                            <a
                              href={exportUrl(p.id, "hpp.xlsx")}
                              target="_blank"
                              rel="noreferrer"
                              aria-label={`Unduh Excel HPP ${p.client_name}`}
                              title="Unduh Excel HPP"
                            >
                              <FileSpreadsheet className="w-4 h-4 text-[#475569]" strokeWidth={1.75} aria-hidden="true" />
                            </a>
                          </Button>
                          {!s.pdf_export_locked ? (
                            <Button asChild variant="outline" size="icon" className="rounded-[9px]">
                              <a
                                href={exportUrl(p.id, "proposal.pdf")}
                                target="_blank"
                                rel="noreferrer"
                                aria-label={`Unduh Proposal PDF ${p.client_name}`}
                                title="Unduh Proposal PDF"
                              >
                                <Download className="w-4 h-4 text-[#475569]" strokeWidth={1.75} aria-hidden="true" />
                              </a>
                            </Button>
                          ) : null}
                          <RaisedButton asChild size="sm">
                            <Link href={`/projects/${p.id}`}>Buka BoM</Link>
                          </RaisedButton>
                          {canDeleteDraft && p.status === "DRAFT" ? (
                            <Button
                              type="button"
                              variant="outline"
                              size="icon"
                              onClick={() => {
                                setDeleteErr(null);
                                setDeleteTarget(p);
                              }}
                              aria-label={`Hapus draft ${p.client_name}`}
                              title="Hapus draft proyek"
                              className="rounded-[9px] text-[#64748B] hover:border-[#FCA5A5] hover:bg-[#FEE2E2] hover:text-[#B91C1C]"
                            >
                              <Trash2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                            </Button>
                          ) : (
                            canDeleteDraft ? <span className="w-9 h-9 shrink-0" aria-hidden="true" /> : null
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </Card>
        ) : null}
      </div>

      {/* Delete Draft Confirmation Modal (ObsidianUI Card + RaisedButton) */}
      {deleteTarget ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-draft-title"
          onClick={(e) => {
            if (e.target === e.currentTarget && !deleting) {
              setDeleteTarget(null);
            }
          }}
          className="fixed inset-0 z-[70] bg-[#0F172A]/45 backdrop-blur-[2px] flex items-center justify-center p-5"
        >
          <Card className="w-full max-w-[460px] py-5 shadow-[0_20px_48px_-12px_rgba(15,23,42,0.28)]">
            <CardHeader className="px-6 pb-0">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-[15px] text-[#0F172A]">
                  <h2 id="delete-draft-title">Hapus Draft Proyek</h2>
                </CardTitle>
                <Button
                  type="button"
                  variant="outline"
                  size="icon-sm"
                  disabled={deleting}
                  onClick={() => setDeleteTarget(null)}
                  aria-label="Tutup konfirmasi hapus"
                  className="rounded-[8px]"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                </Button>
              </div>
            </CardHeader>

            <div className="px-6">
              <Separator />
            </div>

            <CardContent className="px-6 space-y-3 text-[14px] text-[#475569] leading-relaxed">
              <p>
                Hapus draft{" "}
                <strong className="font-semibold text-[#0F172A]">
                  {deleteTarget.client_name}
                </strong>{" "}
                (<span className="mono-num text-[#0F172A]">{deleteTarget.proposal_no}</span>)?
              </p>
              <p className="text-[13px] text-[#64748B]">
                Tindakan ini menghapus draft beserta seluruh item BoM di dalamnya secara permanen.
              </p>
              {deleteErr ? (
                <Alert variant="destructive">
                  <AlertDescription>{deleteErr}</AlertDescription>
                </Alert>
              ) : null}
            </CardContent>

            <CardFooter className="px-6 pt-2 justify-end gap-2.5 border-t border-[#E2E8F0]">
              <RaisedButton
                type="button"
                variant="surface"
                size="sm"
                disabled={deleting}
                onClick={() => setDeleteTarget(null)}
              >
                Batal
              </RaisedButton>
              <RaisedButton
                type="button"
                variant="destructive"
                size="sm"
                disabled={deleting}
                onClick={handleConfirmDeleteDraft}
              >
                {deleting ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : null}
                <span>{deleting ? "Menghapus..." : "Hapus Draft"}</span>
              </RaisedButton>
            </CardFooter>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
