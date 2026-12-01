"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  RotateCcw,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import { Project, RagQueryResponse, RagStatsResponse } from "@/lib/types";
import { useWorkspaceShell } from "./AppShell";
import {
  BranchingReasoningChatInput,
  BranchingReasoningStatus,
  ReasoningBranch,
} from "@/components/ui/branching-reasoning-chat-input";

const QUICK_PROMPTS = [
  "Berapa batas klorin bebas & dosis SMBS untuk deklorinasi?",
  "Spesifikasi & batas tekanan maksimal membran BW30 PRO-400 + part number coupler?",
  "Kapan material pipa harus naik dari SS316L ke SS904L / 254SMO?",
  "Prosedur CIP untuk kerak kalsium karbonat, silika, dan biofouling?",
  "Batas maksimum SDI, turbidity, dan suhu operasi kontinu FilmTec™?",
];

function toReasoningBranches(res: RagQueryResponse): ReasoningBranch[] {
  const topSources = res.sources.slice(0, 3);
  if (topSources.length === 0) return [];
  const maxScore = Math.max(...topSources.map((s) => s.score), 0.001);
  return topSources.map((src, idx) => ({
    id: src.id,
    title: src.section || src.doc_title,
    meta: `Form ${src.form_no} · Hal. ${src.page_num}`,
    note: src.excerpt,
    score: Math.round(Math.min(99, Math.max(42, (src.score / maxScore) * 96))),
    chosen: idx === 0,
  }));
}

export function RagAssistantPanel({ project }: { project?: Project | null }) {
  const { user } = useWorkspaceShell();
  const defaultQuery = project
    ? `Apa batas operasi membran dan risiko pretreatment yang harus diperhatikan untuk proyek ${project.proposal_no}?`
    : QUICK_PROMPTS[0];

  const [stats, setStats] = useState<RagStatsResponse | null>(null);
  const [query, setQuery] = useState(defaultQuery);
  const [docIdFilter, setDocIdFilter] = useState<string>("");
  const [status, setStatus] = useState<BranchingReasoningStatus>("idle");
  const [activePrompt, setActivePrompt] = useState<string>("");
  const [branches, setBranches] = useState<ReasoningBranch[]>([]);
  const [streamedAnswer, setStreamedAnswer] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RagQueryResponse | null>(null);
  const [expandedChunkIds, setExpandedChunkIds] = useState<Record<string, boolean>>({});
  const [uploading, setUploading] = useState(false);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [reducedMotion, setReducedMotion] = useState(true);

  const runIdRef = useRef(0);
  const timersRef = useRef<number[]>([]);

  const clearTimers = () => {
    timersRef.current.forEach((timer) => window.clearTimeout(timer));
    timersRef.current = [];
  };

  const loadStats = () => {
    api
      .ragStats()
      .then(setStats)
      .catch(() => undefined);
  };

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    loadStats();
    const onAuthChanged = () => loadStats();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => {
      window.removeEventListener("tiwa-auth-changed", onAuthChanged);
      clearTimers();
    };
  }, []);

  const schedule = (ms: number, fn: () => void) => {
    timersRef.current.push(window.setTimeout(fn, ms));
  };

  const runQuery = async (customQuery?: string) => {
    const q = (customQuery ?? query).trim();
    if (!q) return;

    const currentRunId = ++runIdRef.current;
    clearTimers();

    setQuery("");
    setActivePrompt(q);
    setBranches([]);
    setStreamedAnswer("");
    setResult(null);
    setError(null);
    setStatus("branching");

    try {
      const res = await api.ragQuery({
        query: q,
        project_id: project?.id,
        doc_id: docIdFilter || undefined,
        top_k: 5,
      });

      if (runIdRef.current !== currentRunId) return;

      const mappedBranches = toReasoningBranches(res);
      setResult(res);

      if (reducedMotion || mappedBranches.length === 0) {
        setBranches(mappedBranches);
        setStreamedAnswer(res.answer);
        setStatus("done");
        return;
      }

      setBranches(mappedBranches.map((b) => ({ ...b, score: 0, chosen: false })));
      schedule(80, () => {
        if (runIdRef.current !== currentRunId) return;
        setBranches(mappedBranches.map((b) => ({ ...b, chosen: false })));
      });
      schedule(540, () => {
        if (runIdRef.current !== currentRunId) return;
        setStatus("choosing");
        setBranches(mappedBranches);
      });

      const totalSteps = 12;
      for (let step = 1; step <= totalSteps; step++) {
        schedule(880 + (step - 1) * 55, () => {
          if (runIdRef.current !== currentRunId) return;
          setStatus("answering");
          setStreamedAnswer(
            res.answer.slice(0, Math.ceil((res.answer.length * step) / totalSteps))
          );
        });
      }

      schedule(880 + totalSteps * 55, () => {
        if (runIdRef.current !== currentRunId) return;
        setStreamedAnswer(res.answer);
        setStatus("done");
      });
    } catch (e: unknown) {
      if (runIdRef.current !== currentRunId) return;
      setStatus("idle");
      setQuery(q);
      setError(e instanceof Error ? e.message : "Gagal menjalankan query RAG");
    }
  };

  const handleStop = () => {
    runIdRef.current += 1;
    clearTimers();
    if (result) {
      setBranches(toReasoningBranches(result));
      setStreamedAnswer(result.answer);
      setStatus("done");
      return;
    }
    setStatus("done");
    setQuery((prev) => prev || activePrompt);
    setStreamedAnswer("Penelusuran manual dihentikan sebelum jawaban selesai.");
  };

  const handleReset = () => {
    runIdRef.current += 1;
    clearTimers();
    setStatus("idle");
    setActivePrompt("");
    setBranches([]);
    setStreamedAnswer("");
    setResult(null);
    setError(null);
    setQuery(defaultQuery);
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    setError(null);
    try {
      const meta = await api.ragUpload(file, uploadTitle.trim() || undefined);
      setUploadTitle("");
      setUploadMsg(
        `Berhasil mengindeks "${meta.doc_title}" (${meta.total_pages} halaman → ${meta.chunk_count} chunk).`
      );
      loadStats();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Gagal mengunggah PDF RAG");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const toggleChunk = (id: string) => {
    setExpandedChunkIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const canUpload =
    user?.role === "ENGINEER" || user?.role === "DIRECTOR" || user?.role === "ADMIN";

  return (
    <div className="space-y-5">
      {/* Corpus Overview Card */}
      <section className="tiwa-card p-5 space-y-3.5">
        <div
          className={`tiwa-card-head ${
            !stats?.documents?.length ? "border-b-0 pb-0" : ""
          }`}
        >
          <div className="min-w-0">
            <h2 className="tiwa-card-title">Asisten teknis DuPont FilmTec™</h2>
            <p className="text-[12.5px] text-[#64748B]">
              Sumber: Manual 45-D01504-en dan PDS BW30 PRO-400 (45-D03742-en).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <label htmlFor="rag-doc-filter" className="sr-only">
              Filter dokumen RAG
            </label>
            <select
              id="rag-doc-filter"
              value={docIdFilter}
              onChange={(e) => setDocIdFilter(e.target.value)}
              aria-label="Filter dokumen RAG"
              className="tiwa-input w-auto min-w-[190px] h-9 text-[12.5px]"
            >
              <option value="">Semua Dokumen ({stats?.total_documents ?? 2})</option>
              {stats?.documents.map((d) => (
                <option key={d.doc_id} value={d.doc_id}>
                  Form {d.form_no} ({d.chunk_count})
                </option>
              ))}
            </select>
            {stats && (
              <span className="status-pill is-approved shrink-0">
                {stats.total_documents} Dokumen · {stats.total_chunks} Chunk Terindeks
              </span>
            )}
          </div>
        </div>

        {stats && stats.documents.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {stats.documents.map((doc) => (
              <div
                key={doc.doc_id}
                className="p-3 rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] flex items-start justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="text-[13px] font-semibold text-[#0F172A] truncate">
                    {doc.doc_title}
                  </div>
                  <div className="text-[12px] text-[#64748B] mono-num mt-0.5">
                    Form {doc.form_no} · {doc.revision || "PDS"} · {doc.total_pages} hal
                  </div>
                </div>
                <span className="status-pill is-draft shrink-0">{doc.chunk_count} chunk</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Branching Reasoning RAG Stage */}
      <section className="space-y-3">
        {status !== "idle" && (
          <div className="flex flex-wrap items-center justify-end gap-2 px-1">
            {result && status === "done" && (
              <span className="status-pill is-approved">
                {result.mode === "LLM_RAG"
                  ? "Sintesis Gemini"
                  : "Kutipan langsung"}
              </span>
            )}
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11.5px] font-medium text-[#475569] hover:bg-[#EEF2FF] hover:text-[#3B3E95] transition-colors"
            >
              <RotateCcw className="size-3" aria-hidden="true" />
              Reset
            </button>
          </div>
        )}

        <div className="h-[440px] sm:h-[468px]">
          <BranchingReasoningChatInput
            status={status}
            prompt={activePrompt}
            branches={branches}
            answer={streamedAnswer}
            value={query}
            onValueChange={setQuery}
            onSubmit={runQuery}
            onStop={handleStop}
            emptyTitle="Cari batas desain dan spesifikasi FilmTec™"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {QUICK_PROMPTS.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => runQuery(preset)}
              className="text-[12px] px-2.5 py-1.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[#475569] hover:border-[#3B3E95] hover:text-[#3B3E95] hover:bg-[#EEF2FF] transition-colors text-left"
            >
              {preset}
            </button>
          ))}
        </div>

        {error && (
          <div
            role="alert"
            className="px-3.5 py-2.5 rounded-[8px] border border-[#FECACA] bg-[#FEE2E2] text-[#B91C1C] text-[13px]"
          >
            {error}
          </div>
        )}
      </section>

      {/* Detailed Grounded Source Citations */}
      {result && status === "done" && (
        <section className="tiwa-card space-y-4">
          <div className="tiwa-card-head">
            <h3 className="tiwa-card-title">Sumber kutipan</h3>
            <span className="status-pill is-draft">
              {result.sources.length} kutipan
            </span>
          </div>

          {result.key_takeaways.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[12px] font-semibold uppercase tracking-[0.04em] text-[#64748B]">
                Poin utama
              </div>
              <ul className="list-disc pl-5 space-y-1 text-[13px] text-[#334155]">
                {result.key_takeaways.map((tk, i) => (
                  <li key={i}>{tk}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-2.5">
            {result.sources.length === 0 ? (
              <div className="p-3.5 rounded-[8px] border border-[#E2E8F0] text-[13px] text-[#64748B]">
                Tidak ada kutipan manual yang cocok untuk query ini.
              </div>
            ) : (
              result.sources.map((src, idx) => {
                const expanded = !!expandedChunkIds[src.id];
                return (
                  <div
                    key={src.id}
                    className="p-3.5 rounded-[10px] border border-[#E2E8F0] bg-white space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[13px] font-semibold text-[#0F172A] min-w-0">
                        #{idx + 1} · {src.section}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="status-pill is-draft">
                          Form {src.form_no} · Hal. {src.page_num}
                        </span>
                        <span className="mono-num text-[11.5px] text-[#64748B]">
                          Skor {src.score.toFixed(2)}
                        </span>
                      </div>
                    </div>
                    <p className="text-[12.5px] text-[#475569] leading-relaxed whitespace-pre-line">
                      {expanded ? src.content : src.excerpt}
                    </p>
                    <button
                      type="button"
                      onClick={() => toggleChunk(src.id)}
                      className="inline-flex items-center gap-1 text-[12px] font-medium text-[#3B3E95] hover:underline"
                    >
                      {expanded ? (
                        <>
                          <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Ringkas kutipan</span>
                        </>
                      ) : (
                        <>
                          <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Lihat teks halaman lengkap</span>
                        </>
                      )}
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </section>
      )}

      {/* Upload Additional Technical Manual PDF */}
      {canUpload && (
        <section className="tiwa-card space-y-3">
          <div className="tiwa-card-head">
            <div>
              <h3 className="tiwa-card-title">Tambah dokumen PDF</h3>
              <p className="text-[12.5px] text-[#64748B]">
                Unggah PDS membran atau manual pompa untuk diindeks.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_auto] gap-2.5 items-center">
            <div>
              <label htmlFor="rag-upload-title" className="sr-only">
                Judul dokumen opsional
              </label>
              <input
                id="rag-upload-title"
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="Judul dokumen opsional (mis. FilmTec SW30HRLE-400 PDS)"
                className="tiwa-input"
              />
            </div>
            <label className="tiwa-secondary-btn cursor-pointer justify-center">
              {uploading ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Upload className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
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
          {uploadMsg && (
            <div className="px-3.5 py-2.5 rounded-[8px] border border-[#86EFAC] bg-[#DCFCE7] text-[#15803D] text-[12.5px]">
              {uploadMsg}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
