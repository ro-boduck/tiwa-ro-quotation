"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import KubaiDownload from "kubai-icons-react/icons/download";
import KubaiFileSpreadsheet from "kubai-icons-react/icons/file-spreadsheet";
import KubaiFolderOpen from "kubai-icons-react/icons/folder-open";
import KubaiLayers from "kubai-icons-react/icons/layers";
import KubaiPackage from "kubai-icons-react/icons/package";
import KubaiShieldCheck from "kubai-icons-react/icons/shield-check";
import KubaiTrash from "kubai-icons-react/icons/trash";
import KubaiTrendingUp from "kubai-icons-react/icons/trending-up";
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

      <div className="max-w-[1360px] mx-auto px-4 md:px-6 pt-6 pb-12 space-y-5">
        {/* KPI Strip (ObsidianUI Cards + Kubai Layered Animated Icons) */}
        {!loading && !error ? (
          <dl className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card data-kubai-trigger className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Total Proyek Tersimpan</dt>
                <CardAction>
                  <span className="size-12 rounded-[12px] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] border border-[#C7D2FE] shadow-[0_1.5px_3px_rgba(59,62,149,0.1),inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center">
                    <KubaiLayers size={30} color="#3B3E95" trigger="parent" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums">
                  {projects.length}
                </dd>
              </CardContent>
            </Card>

            <Card data-kubai-trigger className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Proposal Disetujui</dt>
                <CardAction>
                  <span className="size-12 rounded-[12px] bg-gradient-to-b from-[#F0FDF4] to-[#DCFCE7] border border-[#86EFAC] shadow-[0_1.5px_3px_rgba(21,128,61,0.1),inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center">
                    <KubaiShieldCheck size={30} color="#15803D" trigger="parent" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#15803D] tabular-nums">
                  {approvedCount}
                </dd>
              </CardContent>
            </Card>

            <Card data-kubai-trigger className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">Rata-rata Gross Margin</dt>
                <CardAction>
                  <span className="size-12 rounded-[12px] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] border border-[#C7D2FE] shadow-[0_1.5px_3px_rgba(59,62,149,0.1),inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center">
                    <KubaiTrendingUp size={30} color="#3B3E95" trigger="parent" />
                  </span>
                </CardAction>
              </CardHeader>
              <CardContent className="px-5">
                <dd className="text-[26px] font-semibold tracking-[-0.025em] text-[#3B3E95] tabular-nums">
                  {avgMargin}%
                </dd>
              </CardContent>
            </Card>

            <Card data-kubai-trigger className="py-4 gap-1.5">
              <CardHeader className="px-5 pb-0">
                <dt className="text-[12.5px] font-medium text-[#64748B]">SKU Katalog Master</dt>
                <CardAction>
                  <span className="size-12 rounded-[12px] bg-gradient-to-b from-[#F8FAFC] to-[#EDF2F7] border border-[#CBD5E1] shadow-[0_1.5px_3px_rgba(15,23,42,0.06),inset_0_1px_0_#FFFFFF] inline-flex items-center justify-center">
                    <KubaiPackage size={30} color="#475569" trigger="parent" />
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

        {/* Empty State (ObsidianUI Empty + Kubai FolderOpen) */}
        {!loading && !error && projects.length === 0 ? (
          <Empty data-kubai-trigger>
            <EmptyHeader>
              <EmptyMedia variant="icon" className="size-12">
                <KubaiFolderOpen size={26} color="#3B3E95" trigger="parent" />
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
                  <TableHead className="px-4 text-left">Klien &amp; Nomor Proposal</TableHead>
                  <TableHead className="px-2.5 text-left">Spesifikasi Unit</TableHead>
                  <TableHead className="px-2.5 text-left">Total HPP</TableHead>
                  <TableHead className="px-2.5 text-left">Grand Total (PPN 11%)</TableHead>
                  <TableHead className="px-2.5 text-left">Status</TableHead>
                  <TableHead className="pl-2 pr-3 text-left">Tindakan</TableHead>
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
                      <TableCell className="py-3.5 px-4 text-[13px]">
                        <Link
                          href={`/projects/${p.id}`}
                          className="font-semibold text-[#3B3E95] hover:underline block"
                        >
                          {p.client_name}
                        </Link>
                        <div className="text-[11.5px] text-[#64748B] mt-0.5 flex flex-wrap items-center gap-1">
                          <span className="mono-num text-[#0F172A]">{p.proposal_no}</span>
                          <span>·</span>
                          <span>{p.project_date}</span>
                        </div>
                      </TableCell>
                      <TableCell className="py-3.5 px-2.5 text-[13px] tabular-nums whitespace-nowrap">
                        <div className="font-medium text-[#0F172A]">
                          {p.system_type} {p.capacity_m3_day} m³/hari
                        </div>
                        <div className="text-[11.5px] text-[#64748B]">
                          {p.raw_tds_ppm.toLocaleString("id-ID")} ppm TDS
                        </div>
                      </TableCell>
                      <TableCell className="py-3.5 px-2.5 text-[13px] text-left tabular-nums text-[#475569] whitespace-nowrap">
                        {formatRp(s.total_hpp_all)}
                      </TableCell>
                      <TableCell className="py-3.5 px-2.5 text-[13px] text-left tabular-nums font-semibold text-[#0F172A] whitespace-nowrap">
                        {formatRp(s.grand_total_incl_ppn)}
                      </TableCell>
                      <TableCell className="py-3.5 px-2.5 text-left">
                        <Badge variant="outline" className={badgeCls}>
                          {p.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="py-3.5 pl-2 pr-3 text-left whitespace-nowrap">
                        <div className="inline-flex items-center justify-start gap-1">
                          <Button
                            asChild
                            variant="outline"
                            size="sm"
                            data-kubai-trigger
                            className="h-9 w-[68px] px-2 gap-1 rounded-[9px] text-[12px] font-medium text-[#15803D]"
                          >
                            <a
                              href={exportUrl(p.id, "hpp.xlsx")}
                              target="_blank"
                              rel="noreferrer"
                              aria-label={`Unduh Excel HPP ${p.client_name}`}
                              title="Unduh Excel HPP"
                            >
                              <KubaiFileSpreadsheet size={20} color="#15803D" trigger="parent" />
                              <span>HPP</span>
                            </a>
                          </Button>
                          {!s.pdf_export_locked ? (
                            <Button
                              asChild
                              variant="outline"
                              size="sm"
                              data-kubai-trigger
                              className="h-9 w-[64px] px-2 gap-1 rounded-[9px] text-[12px] font-medium text-[#3B3E95]"
                            >
                              <a
                                href={exportUrl(p.id, "proposal.pdf")}
                                target="_blank"
                                rel="noreferrer"
                                aria-label={`Unduh Proposal PDF ${p.client_name}`}
                                title="Unduh Proposal PDF"
                              >
                                <KubaiDownload size={20} color="#3B3E95" trigger="parent" />
                                <span>PDF</span>
                              </a>
                            </Button>
                          ) : (
                            <span className="w-[64px] h-9 shrink-0" aria-hidden="true" />
                          )}
                          <RaisedButton asChild size="sm" className="w-[82px] px-2.5 text-[12px]">
                            <Link href={`/projects/${p.id}`}>Buka BoM</Link>
                          </RaisedButton>
                          {canDeleteDraft && p.status === "DRAFT" ? (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              data-kubai-trigger
                              onClick={() => {
                                setDeleteErr(null);
                                setDeleteTarget(p);
                              }}
                              aria-label={`Hapus draft ${p.client_name}`}
                              title="Hapus draft proyek"
                              className="h-9 w-[76px] px-2 gap-1 rounded-[9px] text-[12px] font-medium text-[#B91C1C] hover:border-[#FCA5A5] hover:bg-[#FEE2E2]"
                            >
                              <KubaiTrash size={20} color="#B91C1C" trigger="parent" />
                              <span>Hapus</span>
                            </Button>
                          ) : (
                            canDeleteDraft ? <span className="w-[76px] h-9 shrink-0" aria-hidden="true" /> : null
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
