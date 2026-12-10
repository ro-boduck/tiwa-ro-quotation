"use client";

import * as React from "react";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  FileText,
  FolderOpen,
  GitFork,
  Loader2,
  Pencil,
  Plus,
  RotateCcw,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  Project,
  RagDocumentMeta,
  RagQueryResponse,
  RagSourceChunk,
  RagStatsResponse,
  RagThinkingLevel,
  RagUiWidget,
  RagUploadStatusResponse,
} from "@/lib/types";
import { useWorkspaceShell } from "./AppShell";
import { TiwaEmblem } from "./YugaGraphics";
import { ReasoningBranch } from "@/components/ui/branching-reasoning-chat-input";
import { RagComposer } from "@/components/rag/rag-composer";
import { RagGenerativeWidgets } from "@/components/rag/rag-generative-ui";
import {
  RagMarkdownContent,
  formatIeeeReference,
  normalizeLegacyCitationsToIeee,
} from "@/components/rag/rag-markdown";

type TurnStatus = "branching" | "choosing" | "answering" | "done" | "error";

type RagChatTurn = {
  id: string;
  prompt: string;
  status: TurnStatus;
  branches: ReasoningBranch[];
  answer: string;
  mode: string;
  keyTakeaways: string[];
  sources: RagSourceChunk[];
  uiWidgets?: RagUiWidget[];
  error?: string | null;
};

const QUICK_PILLS: Array<{
  label: string;
  prompt: string;
}> = [
  {
    label: "Batas Klorin & SMBS",
    prompt: "Berapa batas klorin bebas & dosis SMBS untuk deklorinasi?",
  },
  {
    label: "Spesifikasi BW30",
    prompt:
      "Spesifikasi & batas tekanan maksimal membran BW30 PRO-400 + part number coupler?",
  },
  {
    label: "Material SS904L",
    prompt: "Kapan material pipa harus naik dari SS316L ke SS904L / 254SMO?",
  },
  {
    label: "Prosedur CIP & SDI",
    prompt:
      "Prosedur CIP untuk kerak kalsium karbonat, silika, dan biofouling serta batas maksimum SDI?",
  },
];

function getRelativeRelevance(
  score: number,
  maxScore: number,
  index: number
): { pct: number; label: string } {
  const safeMax = Math.max(maxScore, 0.0001);
  const rawPct = (Math.max(0, score) / safeMax) * 96;
  const pct = Math.round(Math.min(99, Math.max(15, rawPct)));
  const label =
    index === 0
      ? "Rujukan utama"
      : pct >= 75
        ? "Sangat relevan"
        : pct >= 50
          ? "Relevan"
          : "Referensi pendukung";
  return { pct, label };
}

function toReasoningBranches(res: RagQueryResponse): ReasoningBranch[] {
  const topSources = res.sources.slice(0, 3);
  if (topSources.length === 0) return [];
  const maxScore = Math.max(...res.sources.map((s) => s.score), 0.0001);
  return topSources.map((src, idx) => ({
    id: src.id,
    title: src.section || src.doc_title,
    meta: `[${idx + 1}] Form ${src.form_no}, p. ${src.page_num}`,
    note: src.excerpt,
    score: getRelativeRelevance(src.score, maxScore, idx).pct,
    chosen: idx === 0,
  }));
}

function legacyCopyText(text: string): boolean {
  const prevFocus = document.activeElement as HTMLElement | null;
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
  document.body.append(ta);
  ta.select();
  try {
    return document.execCommand("copy");
  } finally {
    ta.remove();
    prevFocus?.focus({ preventScroll: true });
  }
}

function CopyActionButton({
  text,
  label,
  className = "",
}: {
  text: string;
  label: string;
  className?: string;
}) {
  const [status, setStatus] = React.useState<"idle" | "copied" | "failed">(
    "idle"
  );
  const [announcement, setAnnouncement] = React.useState("");
  const timerRef = React.useRef<number | null>(null);
  const lastMsgRef = React.useRef("");

  React.useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  const handleCopy = async () => {
    if (!text.trim()) return;
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    let ok = false;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      ok = legacyCopyText(text);
    }

    let msg = ok ? "Tersalin" : "Gagal menyalin";
    if (msg === lastMsgRef.current) msg += "\u00A0";
    lastMsgRef.current = msg;

    setStatus(ok ? "copied" : "failed");
    setAnnouncement(msg);
    timerRef.current = window.setTimeout(() => {
      setStatus("idle");
      setAnnouncement("");
    }, 2000);
  };

  return (
    <span className="inline-flex items-center gap-1.5">
      <button
        type="button"
        onClick={handleCopy}
        aria-label={label}
        title={label}
        className={`inline-flex min-w-[28px] min-h-[28px] items-center justify-center rounded-md px-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150 ${className}`}
      >
        {status === "copied" ? (
          <Check className="size-3.5 text-[#15803D]" aria-hidden="true" />
        ) : (
          <Copy className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
        )}
      </button>
      <span
        role="status"
        className={`text-[13px] font-medium transition-opacity duration-150 ${
          status === "copied"
            ? "opacity-100 text-[#15803D]"
            : status === "failed"
              ? "opacity-100 text-[#B91C1C]"
              : "opacity-0"
        }`}
      >
        {announcement}
      </span>
    </span>
  );
}

export function RagAssistantPanel({ project }: { project?: Project | null }) {
  const { user } = useWorkspaceShell();
  const storageKey = `tiwa-rag-session:${project?.id ?? "global"}`;

  const [stats, setStats] = React.useState<RagStatsResponse | null>(null);
  const [turns, setTurns] = React.useState<RagChatTurn[]>([]);
  const [hydrated, setHydrated] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [docIdFilter, setDocIdFilter] = React.useState<string>("");
  const [thinkingLevel, setThinkingLevel] =
    React.useState<RagThinkingLevel>("high");
  const [generativeUiEnabled, setGenerativeUiEnabled] =
    React.useState<boolean>(true);
  const [showDocsDrawer, setShowDocsDrawer] = React.useState(false);

  const [expandedBranches, setExpandedBranches] = React.useState<
    Record<string, boolean>
  >({});
  const [expandedRefs, setExpandedRefs] = React.useState<
    Record<string, boolean>
  >({});
  const [expandedChunks, setExpandedChunks] = React.useState<
    Record<string, boolean>
  >({});
  const [highlightedRefKey, setHighlightedRefKey] = React.useState<
    string | null
  >(null);

  const [uploading, setUploading] = React.useState(false);
  const [uploadTitle, setUploadTitle] = React.useState("");
  const [uploadMsg, setUploadMsg] = React.useState<string | null>(null);
  const [uploadErr, setUploadErr] = React.useState<string | null>(null);
  const [uploadJob, setUploadJob] =
    React.useState<RagUploadStatusResponse | null>(null);
  const [deletingDocId, setDeletingDocId] = React.useState<string | null>(null);
  const [reducedMotion, setReducedMotion] = React.useState(true);

  const activeRunRef = React.useRef<{ id: number; turnId: string } | null>(
    null
  );
  const runSeqRef = React.useRef(0);
  const timersRef = React.useRef<number[]>([]);
  const pollTimerRef = React.useRef<number | null>(null);
  const pollRunIdRef = React.useRef(0);
  const isMountedRef = React.useRef(true);
  const composerRef = React.useRef<HTMLTextAreaElement | null>(null);
  const transcriptEndRef = React.useRef<HTMLDivElement | null>(null);

  const clearTimers = () => {
    timersRef.current.forEach((t) => window.clearTimeout(t));
    timersRef.current = [];
  };

  const clearPollTimer = () => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  const loadStats = React.useCallback(() => {
    api
      .ragStats()
      .then((data) => {
        if (isMountedRef.current) setStats(data);
      })
      .catch(() => undefined);
  }, []);

  // Hydrate session chat history from sessionStorage
  React.useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          const restored: RagChatTurn[] = parsed.map((t: RagChatTurn) => {
            if (
              t.status === "branching" ||
              t.status === "choosing" ||
              t.status === "answering"
            ) {
              return {
                ...t,
                status: t.answer ? "done" : "error",
                error: t.answer
                  ? null
                  : "Sesi terhenti sebelum jawaban selesai.",
              };
            }
            return t;
          });
          setTurns(restored);
        }
      }
    } catch {
      // Ignore storage errors
    } finally {
      setHydrated(true);
    }
  }, [storageKey]);

  // Persist session chat history on every turn update
  React.useEffect(() => {
    if (!hydrated) return;
    try {
      window.sessionStorage.setItem(storageKey, JSON.stringify(turns));
    } catch {
      // Ignore quota errors
    }
  }, [turns, hydrated, storageKey]);

  React.useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  React.useEffect(() => {
    isMountedRef.current = true;
    loadStats();
    const onAuthChanged = () => loadStats();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => {
      isMountedRef.current = false;
      window.removeEventListener("tiwa-auth-changed", onAuthChanged);
      clearTimers();
      clearPollTimer();
    };
  }, [loadStats]);

  // Auto-scroll to latest message when a turn is added or finishes
  const lastTurn = turns[turns.length - 1];
  const lastTurnStatus = lastTurn?.status;
  React.useEffect(() => {
    if (turns.length === 0) return;
    transcriptEndRef.current?.scrollIntoView({
      behavior: reducedMotion ? "auto" : "smooth",
      block: "end",
    });
  }, [turns.length, lastTurnStatus, reducedMotion]);

  const busy = turns.some(
    (t) =>
      t.status === "branching" ||
      t.status === "choosing" ||
      t.status === "answering"
  );

  const updateTurn = (
    turnId: string,
    updater: (prev: RagChatTurn) => RagChatTurn
  ) => {
    setTurns((prev) => prev.map((t) => (t.id === turnId ? updater(t) : t)));
  };

  const schedule = (ms: number, fn: () => void) => {
    timersRef.current.push(window.setTimeout(fn, ms));
  };

  const runQuery = async (customQuery?: string) => {
    const q = (customQuery ?? query).trim();
    if (!q || busy) return;

    const currentRunId = ++runSeqRef.current;
    const turnId = `turn-${Date.now()}-${currentRunId}`;
    activeRunRef.current = { id: currentRunId, turnId };
    clearTimers();

    if (customQuery === undefined) {
      setQuery("");
    }

    const newTurn: RagChatTurn = {
      id: turnId,
      prompt: q,
      status: "branching",
      branches: [],
      answer: "",
      mode: "",
      keyTakeaways: [],
      sources: [],
      error: null,
    };
    setTurns((prev) => [...prev, newTurn]);

    try {
      const res = await api.ragQuery({
        query: q,
        project_id: project?.id,
        doc_id: docIdFilter || undefined,
        top_k: 5,
        reasoning_effort: thinkingLevel,
        enable_generative_ui: generativeUiEnabled,
      });

      if (activeRunRef.current?.id !== currentRunId || !isMountedRef.current) {
        return;
      }

      const mappedBranches = toReasoningBranches(res);
      const normalizedAnswer = normalizeLegacyCitationsToIeee(
        res.answer,
        res.sources
      );
      const widgets = Array.isArray(res.ui_widgets) ? res.ui_widgets : [];

      if (reducedMotion || mappedBranches.length === 0) {
        updateTurn(turnId, (t) => ({
          ...t,
          status: "done",
          branches: mappedBranches,
          answer: normalizedAnswer,
          mode: res.mode,
          keyTakeaways: res.key_takeaways,
          sources: res.sources,
          uiWidgets: widgets,
        }));
        activeRunRef.current = null;
        return;
      }

      updateTurn(turnId, (t) => ({
        ...t,
        branches: mappedBranches.map((b) => ({ ...b, chosen: false })),
        mode: res.mode,
        keyTakeaways: res.key_takeaways,
        sources: res.sources,
        uiWidgets: widgets,
      }));

      schedule(260, () => {
        if (activeRunRef.current?.id !== currentRunId) return;
        updateTurn(turnId, (t) => ({
          ...t,
          status: "choosing",
          branches: mappedBranches,
        }));
      });

      schedule(520, () => {
        if (activeRunRef.current?.id !== currentRunId) return;
        updateTurn(turnId, (t) => ({
          ...t,
          status: "done",
          answer: normalizedAnswer,
        }));
        activeRunRef.current = null;
      });
    } catch (e: unknown) {
      if (activeRunRef.current?.id !== currentRunId || !isMountedRef.current) {
        return;
      }
      const errMsg =
        e instanceof Error ? e.message : "Gagal menjalankan query RAG";
      updateTurn(turnId, (t) => ({
        ...t,
        status: "error",
        error: errMsg,
      }));
      activeRunRef.current = null;
    }
  };

  const handleStop = () => {
    const active = activeRunRef.current;
    runSeqRef.current += 1;
    activeRunRef.current = null;
    clearTimers();
    if (!active) return;
    updateTurn(active.turnId, (t) => {
      if (t.answer) return { ...t, status: "done" };
      return {
        ...t,
        status: "error",
        error: "Penelusuran dihentikan sebelum jawaban selesai.",
      };
    });
  };

  const handleClearSession = () => {
    runSeqRef.current += 1;
    activeRunRef.current = null;
    clearTimers();
    setTurns([]);
    setExpandedBranches({});
    setExpandedRefs({});
    setExpandedChunks({});
    try {
      window.sessionStorage.removeItem(storageKey);
    } catch {
      // Ignore
    }
  };

  const handleCitationClick = (turnId: string, sourceIndex: number) => {
    setExpandedRefs((prev) => ({ ...prev, [turnId]: true }));
    const turn = turns.find((t) => t.id === turnId);
    const src = turn?.sources[sourceIndex - 1];
    if (src) {
      const chunkKey = `${turnId}:${src.id}`;
      setExpandedChunks((prev) => ({ ...prev, [chunkKey]: true }));
      setHighlightedRefKey(chunkKey);
      window.setTimeout(() => {
        const el = document.getElementById(`ref-${turnId}-${sourceIndex}`);
        el?.scrollIntoView({
          behavior: reducedMotion ? "auto" : "smooth",
          block: "nearest",
        });
      }, 60);
      window.setTimeout(() => {
        setHighlightedRefKey((curr) => (curr === chunkKey ? null : curr));
      }, 1800);
    }
  };

  const startUploadPolling = (jobId: string, docTitle: string) => {
    const pollId = ++pollRunIdRef.current;
    clearPollTimer();

    const pollOnce = async () => {
      if (pollRunIdRef.current !== pollId || !isMountedRef.current) return;
      try {
        const st = await api.ragUploadStatus(jobId);
        if (pollRunIdRef.current !== pollId || !isMountedRef.current) return;
        setUploadJob(st);
        if (st.status === "ready") {
          setUploadMsg(
            `Berhasil mengindeks "${docTitle}" (${st.embedded_chunks}/${st.total_chunks} bagian ter-embed).`
          );
          loadStats();
          return;
        }
        if (st.status === "failed") {
          setUploadErr(st.error_message || "Gagal memproses embedding PDF.");
          loadStats();
          return;
        }
        pollTimerRef.current = window.setTimeout(pollOnce, 1500);
      } catch {
        // Non-fatal polling stop; chunks are already searchable via FTS5
      }
    };

    pollTimerRef.current = window.setTimeout(pollOnce, 1200);
  };

  const uploadPdfList = async (files: File[]) => {
    if (files.length === 0) return;
    setUploading(true);
    setUploadMsg(null);
    setUploadErr(null);
    setUploadJob(null);
    setShowDocsDrawer(true);
    clearPollTimer();
    try {
      let lastMeta: Awaited<ReturnType<typeof api.ragUpload>> | null = null;
      let lastFileName = files[0].name;
      for (const file of files) {
        lastFileName = file.name;
        lastMeta = await api.ragUpload(
          file,
          files.length === 1 ? uploadTitle.trim() || undefined : undefined
        );
      }
      setUploadTitle("");
      if (lastMeta) {
        setUploadMsg(
          files.length === 1
            ? `Berhasil mengindeks "${lastMeta.doc_title}" (${lastMeta.total_pages} halaman, ${lastMeta.chunk_count} bagian).`
            : `Berhasil mengunggah ${files.length} dokumen PDF ke basis pengetahuan RAG.`
        );
        loadStats();
        if (lastMeta.job_id && lastMeta.status && lastMeta.status !== "ready") {
          setUploadJob({
            job_id: lastMeta.job_id,
            doc_id: lastMeta.doc_id,
            filename: lastFileName,
            status: lastMeta.status,
            total_chunks: lastMeta.chunk_count,
            embedded_chunks: 0,
            error_message: null,
            updated_at: null,
          });
          startUploadPolling(lastMeta.job_id, lastMeta.doc_title);
        }
      }
    } catch (err: unknown) {
      setUploadErr(
        err instanceof Error ? err.message : "Gagal mengunggah PDF RAG"
      );
    } finally {
      setUploading(false);
    }
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = "";
    if (picked.length === 0) return;
    await uploadPdfList(picked);
  };

  const handleDeleteDoc = async (doc: RagDocumentMeta) => {
    if (deletingDocId) return;
    setDeletingDocId(doc.doc_id);
    setUploadErr(null);
    setUploadMsg(null);
    try {
      await api.ragDelete(doc.doc_id);
      if (docIdFilter === doc.doc_id) setDocIdFilter("");
      setUploadMsg(`Dokumen "${doc.doc_title}" dihapus dari indeks.`);
      loadStats();
    } catch (err: unknown) {
      setUploadErr(
        err instanceof Error ? err.message : "Gagal menghapus dokumen."
      );
    } finally {
      setDeletingDocId(null);
    }
  };

  const canUpload =
    user?.role === "ENGINEER" ||
    user?.role === "DIRECTOR" ||
    user?.role === "ADMIN" ||
    user?.role === "DEVELOPER";

  const contextLabel = project
    ? `Proyek ${project.proposal_no}`
    : "DeepSeek V4.1";

  return (
    <div
      className={`flex flex-col bg-[#FFFFFF] overflow-hidden ${
        project
          ? "rounded-2xl border border-[#E2E8F0] h-[700px] min-h-[560px]"
          : "flex-1 min-h-0 w-full"
      }`}
    >
      {/* Top Utility Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] px-5 md:px-8 py-3 shrink-0 bg-[#FFFFFF]">
        <div className="flex items-center gap-2 text-[13px] text-[#475569] tabular-nums min-w-0">
          <span className="font-medium text-[#0F172A] truncate">
            {stats
              ? `${stats.total_documents} dokumen · ${stats.total_chunks} bagian`
              : "DuPont FilmTec™"}
          </span>
          {stats?.embed_quota_remaining_rpd !== undefined &&
            stats?.embed_quota_remaining_rpd !== null && (
              <span className="hidden sm:inline text-[#64748B]">
                · Sisa {stats.embed_quota_remaining_rpd}/
                {stats.embed_quota_limit_rpd ?? 900} RPD
              </span>
            )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setShowDocsDrawer((v) => !v)}
            aria-expanded={showDocsDrawer}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-[13px] font-medium transition-colors duration-150 ${
              showDocsDrawer
                ? "border-[#3B3E95] bg-[#EEF2FF] text-[#3B3E95]"
                : "border-[#E2E8F0] bg-white text-[#334155] hover:bg-[#F8FAFC]"
            }`}
          >
            <FolderOpen className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Dokumen ({stats?.total_documents ?? 2})</span>
          </button>

          {turns.length > 0 && (
            <button
              type="button"
              onClick={handleClearSession}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-[13px] font-medium text-[#334155] hover:border-[#3B3E95] hover:text-[#3B3E95] transition-colors duration-150"
            >
              <Plus className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
              <span>Percakapan baru</span>
            </button>
          )}
        </div>
      </div>

      {/* Collapsible Corpus & PDF Upload Drawer */}
      {showDocsDrawer && (
        <div className="border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 sm:px-6 py-4 space-y-3.5 shrink-0 max-h-[300px] overflow-y-auto">
          <div className="flex items-center justify-between gap-3">
            <span className="text-[13px] font-semibold text-[#0F172A]">
              Daftar Dokumen Terindeks
            </span>
            <button
              type="button"
              onClick={() => setShowDocsDrawer(false)}
              className="text-[13px] font-medium text-[#64748B] hover:text-[#0F172A]"
            >
              Tutup
            </button>
          </div>

          {stats && stats.documents.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {stats.documents.map((doc) => {
                const isCustom = doc.source_type === "custom";
                const isDeleting = deletingDocId === doc.doc_id;
                return (
                  <div
                    key={doc.doc_id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="text-[13.5px] font-semibold text-[#0F172A] truncate">
                        {doc.doc_title}
                      </div>
                      <div className="text-[13px] text-[#64748B] tabular-nums">
                        Form {doc.form_no} · {doc.total_pages} hal ·{" "}
                        {doc.chunk_count} bagian
                      </div>
                    </div>
                    {isCustom && canUpload && (
                      <button
                        type="button"
                        onClick={() => handleDeleteDoc(doc)}
                        disabled={isDeleting}
                        aria-label={`Hapus dokumen ${doc.doc_title}`}
                        title={`Hapus ${doc.doc_title}`}
                        className="inline-flex size-8 items-center justify-center rounded-lg border border-[#E2E8F0] text-[#64748B] hover:border-[#FECACA] hover:bg-[#FEE2E2] hover:text-[#B91C1C] disabled:opacity-40 transition-colors duration-150 shrink-0"
                      >
                        {isDeleting ? (
                          <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                          <Trash2 className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
                        )}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-[13px] text-[#475569]">
              Data dokumen belum termuat dari backend RAG. Silakan muat ulang atau periksa koneksi layanan API.
            </p>
          )}

          {canUpload && (
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
              <label htmlFor="rag-upload-title" className="sr-only">
                Judul dokumen PDF opsional
              </label>
              <input
                id="rag-upload-title"
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="Judul dokumen opsional (mis. FilmTec SW30HRLE-400 PDS)"
                className="tiwa-input flex-1 bg-white"
              />
              <label className="tiwa-secondary-btn cursor-pointer justify-center shrink-0">
                {uploading ? (
                  <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Upload className="size-4" strokeWidth={1.75} aria-hidden="true" />
                )}
                <span>{uploading ? "Mengindeks..." : "Unggah PDF"}</span>
                <input
                  type="file"
                  accept=".pdf"
                  disabled={uploading}
                  onChange={handleUploadPdf}
                  className="sr-only"
                />
              </label>
            </div>
          )}

          {uploadJob && uploadJob.status !== "ready" && (
            <div
              role="status"
              className="flex items-center gap-2 text-[13px] text-[#3B3E95]"
            >
              <Loader2 className="size-3.5 animate-spin shrink-0" aria-hidden="true" />
              <span>
                Status embedding: {uploadJob.status} ({uploadJob.embedded_chunks}/
                {uploadJob.total_chunks} bagian)
              </span>
            </div>
          )}
          {uploadMsg && (
            <div className="text-[13px] font-medium text-[#15803D]">
              {uploadMsg}
            </div>
          )}
          {uploadErr && (
            <div role="alert" className="text-[13px] font-medium text-[#B91C1C]">
              {uploadErr}
            </div>
          )}
        </div>
      )}

      {/* Main Content Area: Centered Welcome vs Multi-Turn Conversation */}
      {turns.length === 0 ? (
        <div className="scrollbar-none flex-1 overflow-y-auto px-4 sm:px-8 py-8 flex flex-col items-center justify-center">
          <div className="w-full max-w-[740px] flex flex-col items-center text-center">
            <h2 className="text-[26px] sm:text-[32px] font-semibold tracking-[-0.025em] text-[#3B3E95]">
              Asisten Teknis DuPont FilmTec™
            </h2>
            <p className="mt-2.5 max-w-[50ch] text-[14px] leading-relaxed text-[#475569]">
              Tanyakan batas operasi membran, dosis kimia, prosedur CIP, atau dimensi elemen RO.
            </p>

            <div className="w-full mt-7 text-left">
              <RagComposer
                textareaRef={composerRef}
                value={query}
                onChange={setQuery}
                onSubmit={() => runQuery()}
                onStop={handleStop}
                busy={busy}
                docIdFilter={docIdFilter}
                onDocIdFilterChange={setDocIdFilter}
                stats={stats}
                canUpload={canUpload}
                uploading={uploading}
                onDirectUploadFiles={uploadPdfList}
                onOpenDocuments={() => setShowDocsDrawer(true)}
                thinkingLevel={thinkingLevel}
                onThinkingLevelChange={setThinkingLevel}
                generativeUiEnabled={generativeUiEnabled}
                onToggleGenerativeUi={() =>
                  setGenerativeUiEnabled((prev) => !prev)
                }
                menuPlacement="down"
                contextLabel={contextLabel}
              />
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
              {QUICK_PILLS.map((pill) => (
                <button
                  key={pill.label}
                  type="button"
                  onClick={() => runQuery(pill.prompt)}
                  className="inline-flex items-center rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 text-[13px] font-medium text-[#334155] hover:border-[#3B3E95] hover:bg-[#EEF2FF] hover:text-[#3B3E95] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150"
                >
                  <span>{pill.label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* Scrollable Session Conversation Thread */}
          <div
            role="region"
            aria-label="Riwayat percakapan asisten teknis"
            className="flex-1 min-h-0 overflow-y-auto px-4 sm:px-6 py-6"
          >
            <div className="mx-auto w-full max-w-[780px] space-y-8">
              {turns.map((turn) => {
                const branchOpen = Boolean(expandedBranches[turn.id]);
                const refsOpen = Boolean(expandedRefs[turn.id]);
                const topBranch = turn.branches[0];
                const isLoadingTurn =
                  turn.status === "branching" || turn.status === "choosing";
                const ieeeListText = turn.sources
                  .map((src, i) => formatIeeeReference(src, i + 1))
                  .join("\n");
                const fullCopyPayload = turn.answer
                  ? `${normalizeLegacyCitationsToIeee(turn.answer, turn.sources)}${
                      ieeeListText ? `\n\nReferensi (IEEE):\n${ieeeListText}` : ""
                    }`
                  : "";

                return (
                  <article key={turn.id} className="space-y-4">
                    {/* User Prompt Bubble */}
                    <div className="flex flex-col items-end gap-1">
                      <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-[#EEF2FF] px-4 py-2.5 text-[14px] leading-relaxed text-[#0F172A] [overflow-wrap:anywhere]">
                        {turn.prompt}
                      </div>
                      <div className="flex items-center gap-1 pr-1">
                        <CopyActionButton
                          text={turn.prompt}
                          label="Salin pertanyaan"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            setQuery(turn.prompt);
                            composerRef.current?.focus();
                          }}
                          aria-label="Edit ulang pertanyaan di kolom input"
                          title="Gunakan ulang pertanyaan"
                          className="inline-flex min-w-[28px] min-h-[28px] items-center justify-center rounded-md px-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150"
                        >
                          <Pencil className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
                        </button>
                      </div>
                    </div>

                    {/* Assistant Response */}
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex size-6 items-center justify-center rounded-md bg-[#3B3E95] text-white shrink-0">
                          <TiwaEmblem className="size-3.5 text-white" />
                        </span>
                        <span className="text-[14px] font-semibold text-[#0F172A]">
                          TiWA Engineering Assistant
                        </span>
                        {turn.mode && (
                          <span className="text-[13px] text-[#64748B]">
                            ·{" "}
                            {turn.mode === "LLM_RAG"
                              ? "DeepSeek V4.1 · Sitasi IEEE"
                              : "Ringkasan ekstraktif · Sitasi IEEE"}
                          </span>
                        )}
                      </div>

                      {/* Loading / Branching Trace */}
                      {isLoadingTurn && (
                        <div className="space-y-3 pl-8">
                          <div className="flex items-center gap-2 text-[13.5px] text-[#475569]">
                            <Loader2
                              className="size-4 animate-spin text-[#3B3E95] shrink-0"
                              aria-hidden="true"
                            />
                            <span>
                              {turn.branches.length > 0
                                ? `Membandingkan ${turn.branches.length} rujukan manual...`
                                : "Menelusuri indeks manual FilmTec™..."}
                            </span>
                          </div>
                          {turn.branches.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                              {turn.branches.map((b, idx) => {
                                const selected = Boolean(
                                  b.chosen && turn.status === "choosing"
                                );
                                return (
                                  <div
                                    key={b.id}
                                    className={`rounded-xl border p-3 transition-colors duration-150 ${
                                      selected
                                        ? "border-[#3B3E95] bg-[#3B3E95] text-white"
                                        : "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
                                    }`}
                                  >
                                    <div
                                      className={`text-[12px] font-medium tabular-nums ${
                                        selected
                                          ? "text-[#EEF2FF]"
                                          : "text-[#64748B]"
                                      }`}
                                    >
                                      {b.meta || `Rujukan [${idx + 1}]`}
                                    </div>
                                    <div className="mt-1 line-clamp-2 text-[13px] font-semibold leading-snug">
                                      {b.title}
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Completed Answer Body */}
                      {turn.status === "done" && (
                        <div className="space-y-4 pl-0 sm:pl-8">
                          {/* Compact Branching Relevance Strip */}
                          {turn.branches.length > 0 && (
                            <div>
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedBranches((prev) => ({
                                    ...prev,
                                    [turn.id]: !branchOpen,
                                  }))
                                }
                                aria-expanded={branchOpen}
                                className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 -ml-2 text-left text-[13px] text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150"
                              >
                                <GitFork
                                  className="size-3.5 text-[#3B3E95]"
                                  aria-hidden="true"
                                />
                                <span>
                                  {turn.branches.length} rujukan ditinjau
                                  {topBranch
                                    ? ` · Utama: ${topBranch.title}`
                                    : ""}
                                </span>
                                {branchOpen ? (
                                  <ChevronUp className="size-3.5" aria-hidden="true" />
                                ) : (
                                  <ChevronDown className="size-3.5" aria-hidden="true" />
                                )}
                              </button>

                              {branchOpen && (
                                <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                                  {turn.branches.map((b, idx) => (
                                    <button
                                      key={b.id}
                                      type="button"
                                      onClick={() =>
                                        handleCitationClick(turn.id, idx + 1)
                                      }
                                      className={`rounded-xl border p-3 text-left transition-colors duration-150 ${
                                        b.chosen
                                          ? "border-[#3B3E95] bg-[#3B3E95] text-white"
                                          : "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A] hover:border-[#3B3E95]"
                                      }`}
                                    >
                                      <div
                                        className={`flex items-center justify-between text-[12px] font-medium tabular-nums ${
                                          b.chosen
                                            ? "text-[#EEF2FF]"
                                            : "text-[#64748B]"
                                        }`}
                                      >
                                        <span className="truncate">
                                          {b.meta || `[${idx + 1}]`}
                                        </span>
                                        {typeof b.score === "number" && (
                                          <span>{b.score}%</span>
                                        )}
                                      </div>
                                      <div className="mt-1 line-clamp-2 text-[13px] font-semibold leading-snug">
                                        {b.title}
                                      </div>
                                      <div
                                        className={`mt-1 line-clamp-2 text-[12.5px] leading-snug ${
                                          b.chosen
                                            ? "text-[#EEF2FF]/90"
                                            : "text-[#475569]"
                                        }`}
                                      >
                                        {b.note}
                                      </div>
                                    </button>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}

                          {/* Formatted Markdown Answer + Clickable IEEE Citations */}
                          <RagMarkdownContent
                            content={turn.answer}
                            sources={turn.sources}
                            onCitationClick={(idx) =>
                              handleCitationClick(turn.id, idx)
                            }
                          />

                          {/* Generative UI Interactive Widgets */}
                          <RagGenerativeWidgets widgets={turn.uiWidgets} />

                          {/* Key Takeaways */}
                          {turn.keyTakeaways.length > 0 && (
                            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3 space-y-1.5 max-w-[65ch]">
                              <div className="text-[13px] font-semibold text-[#0F172A]">
                                Poin utama
                              </div>
                              <ul className="list-disc pl-5 space-y-1 text-[13.5px] leading-relaxed text-[#334155]">
                                {turn.keyTakeaways.map((tk, i) => (
                                  <li key={i}>
                                    {normalizeLegacyCitationsToIeee(
                                      tk,
                                      turn.sources
                                    )}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {/* IEEE Bibliography */}
                          {turn.sources.length > 0 && (
                            <div className="border-t border-[#E2E8F0] pt-3 max-w-[65ch]">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedRefs((prev) => ({
                                    ...prev,
                                    [turn.id]: !refsOpen,
                                  }))
                                }
                                aria-expanded={refsOpen}
                                className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[#3B3E95] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] rounded"
                              >
                                <FileText className="size-3.5" aria-hidden="true" />
                                <span>
                                  Referensi IEEE ({turn.sources.length})
                                </span>
                                {refsOpen ? (
                                  <ChevronUp className="size-3.5" aria-hidden="true" />
                                ) : (
                                  <ChevronDown className="size-3.5" aria-hidden="true" />
                                )}
                              </button>

                              {refsOpen && (
                                <ol className="mt-2.5 space-y-2.5">
                                  {(() => {
                                    const maxScore = Math.max(
                                      ...turn.sources.map((s) => s.score),
                                      0.0001
                                    );
                                    return turn.sources.map((src, idx) => {
                                      const chunkKey = `${turn.id}:${src.id}`;
                                      const chunkExpanded = Boolean(
                                        expandedChunks[chunkKey]
                                      );
                                      const isHighlighted =
                                        highlightedRefKey === chunkKey;
                                      const rel = getRelativeRelevance(
                                        src.score,
                                        maxScore,
                                        idx
                                      );
                                      return (
                                        <li
                                          key={src.id}
                                          id={`ref-${turn.id}-${idx + 1}`}
                                          className={`rounded-xl border px-3.5 py-2.5 text-[13px] leading-relaxed transition-colors duration-150 ${
                                            isHighlighted
                                              ? "border-[#3B3E95] bg-[#EEF2FF]/50"
                                              : "border-[#E2E8F0] bg-white"
                                          }`}
                                        >
                                          <div className="text-[#0F172A]">
                                            {formatIeeeReference(src, idx + 1)}
                                          </div>
                                          <div className="mt-1.5 flex items-center justify-between gap-2">
                                            <span
                                              title={`Skor gabungan kata kunci & semantik (RRF): ${src.score.toFixed(3)}`}
                                              className="text-[13px] text-[#64748B] tabular-nums"
                                            >
                                              {rel.label} · Kecocokan {rel.pct}%
                                            </span>
                                            <button
                                              type="button"
                                              onClick={() =>
                                                setExpandedChunks((prev) => ({
                                                  ...prev,
                                                  [chunkKey]: !chunkExpanded,
                                                }))
                                              }
                                              className="text-[13px] font-medium text-[#3B3E95] hover:underline"
                                            >
                                              {chunkExpanded
                                                ? "Tutup kutipan"
                                                : "Lihat kutipan"}
                                            </button>
                                          </div>
                                          {chunkExpanded && (
                                            <pre className="mt-2 whitespace-pre-wrap border-l-2 border-[#CBD5E1] pl-3 py-0.5 font-sans text-[13px] leading-relaxed text-[#334155]">
                                              {src.content}
                                            </pre>
                                          )}
                                        </li>
                                      );
                                    });
                                  })()}
                                </ol>
                              )}
                            </div>
                          )}

                          {/* Assistant Action Bar */}
                          <div className="flex items-center gap-1 pt-0.5">
                            <CopyActionButton
                              text={fullCopyPayload}
                              label="Salin jawaban dan referensi IEEE"
                            />
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => runQuery(turn.prompt)}
                              aria-label="Jawab ulang pertanyaan ini"
                              title="Buat ulang jawaban"
                              className="inline-flex min-w-[28px] min-h-[28px] items-center justify-center rounded-md px-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] disabled:opacity-40 transition-colors duration-150"
                            >
                              <RotateCcw
                                className="size-3.5"
                                strokeWidth={1.75}
                                aria-hidden="true"
                              />
                            </button>
                          </div>
                        </div>
                      )}

                      {/* Error Message */}
                      {turn.status === "error" && (
                        <div className="pl-0 sm:pl-8 space-y-2">
                          <div
                            role="alert"
                            className="rounded-xl border border-[#FECACA] bg-[#FEE2E2] px-4 py-3 text-[13.5px] text-[#B91C1C]"
                          >
                            {turn.error || "Gagal memproses pertanyaan."}
                          </div>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => runQuery(turn.prompt)}
                            className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#3B3E95] hover:underline"
                          >
                            <RotateCcw className="size-3.5" aria-hidden="true" />
                            <span>Coba lagi</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </article>
                );
              })}
              <div ref={transcriptEndRef} />
            </div>
          </div>

          {/* Pinned Bottom Composer */}
          <div className="border-t border-[#F1F5F9] bg-[#FFFFFF] px-5 md:px-8 py-4 shrink-0">
            <div className="mx-auto w-full max-w-[780px]">
              <RagComposer
                textareaRef={composerRef}
                value={query}
                onChange={setQuery}
                onSubmit={() => runQuery()}
                onStop={handleStop}
                busy={busy}
                docIdFilter={docIdFilter}
                onDocIdFilterChange={setDocIdFilter}
                stats={stats}
                canUpload={canUpload}
                uploading={uploading}
                onDirectUploadFiles={uploadPdfList}
                onOpenDocuments={() => setShowDocsDrawer((v) => !v)}
                thinkingLevel={thinkingLevel}
                onThinkingLevelChange={setThinkingLevel}
                generativeUiEnabled={generativeUiEnabled}
                onToggleGenerativeUi={() =>
                  setGenerativeUiEnabled((prev) => !prev)
                }
                contextLabel={contextLabel}
                placeholder="Tanya pertanyaan lanjutan atau ketik topik baru..."
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
