"use client";

import { useEffect, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  Search,
  Sparkles,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import { Project, RagQueryResponse, RagStatsResponse } from "@/lib/types";
import { useWorkspaceShell } from "./AppShell";

const QUICK_PROMPTS = [
  "Berapa batas klorin bebas & dosis SMBS untuk deklorinasi?",
  "Spesifikasi & batas tekanan maksimal membran BW30 PRO-400 + part number coupler?",
  "Kapan material pipa harus naik dari SS316L ke SS904L / 254SMO?",
  "Prosedur CIP untuk kerak kalsium karbonat, silika, dan biofouling?",
  "Batas maksimum SDI, turbidity, dan suhu operasi kontinu FilmTec™?",
];

export function RagAssistantPanel({ project }: { project?: Project | null }) {
  const { user } = useWorkspaceShell();
  const [stats, setStats] = useState<RagStatsResponse | null>(null);
  const [query, setQuery] = useState(
    project
      ? `Apa batas operasi membran dan risiko pretreatment yang harus diperhatikan untuk proyek ${project.proposal_no}?`
      : QUICK_PROMPTS[0]
  );
  const [docIdFilter, setDocIdFilter] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RagQueryResponse | null>(null);
  const [expandedChunkIds, setExpandedChunkIds] = useState<Record<string, boolean>>({});
  const [uploading, setUploading] = useState(false);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const loadStats = () => {
    api
      .ragStats()
      .then(setStats)
      .catch(() => undefined);
  };

  useEffect(() => {
    loadStats();
    const onAuthChanged = () => loadStats();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
  }, []);

  const runQuery = async (customQuery?: string) => {
    const q = (customQuery ?? query).trim();
    if (!q) return;
    if (customQuery) setQuery(customQuery);
    setLoading(true);
    setError(null);
    try {
      const res = await api.ragQuery({
        query: q,
        project_id: project?.id,
        doc_id: docIdFilter || undefined,
        top_k: 5,
      });
      setResult(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal menjalankan query RAG");
    } finally {
      setLoading(false);
    }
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
      <section className="tiwa-card space-y-4">
        <div className="tiwa-card-head">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-8 h-8 rounded-[8px] bg-[#EEF2FF] text-[#3B3E95] inline-flex items-center justify-center shrink-0">
              <BookOpen className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <h2 className="tiwa-card-title">
                Asisten Teknis DuPont FilmTec™ (RAG)
              </h2>
              <p className="text-[12.5px] text-[#64748B]">
                Penelusuran &amp; sitasi langsung dari Manual Teknis FilmTec™ (45-D01504-en) dan PDS BW30 PRO-400 (45-D03742-en).
              </p>
            </div>
          </div>
          {stats && (
            <span className="status-pill is-approved shrink-0">
              {stats.total_documents} Dokumen · {stats.total_chunks} Chunk Terindeks
            </span>
          )}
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

        {/* Query Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runQuery();
          }}
          className="space-y-3"
        >
          <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_220px_auto] gap-2.5">
            <div className="relative">
              <Search
                className="w-4 h-4 text-[#64748B] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tanya standar desain FilmTec™, batas klorin, dosis SMBS, CIP scaling, atau dimensi BW30 PRO-400..."
                className="tiwa-input pl-9"
              />
            </div>
            <select
              value={docIdFilter}
              onChange={(e) => setDocIdFilter(e.target.value)}
              aria-label="Filter dokumen RAG"
              className="tiwa-input"
            >
              <option value="">Semua Dokumen ({stats?.total_documents ?? 2})</option>
              {stats?.documents.map((d) => (
                <option key={d.doc_id} value={d.doc_id}>
                  Form {d.form_no} ({d.chunk_count})
                </option>
              ))}
            </select>
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="tiwa-primary-btn shrink-0"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Sparkles className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>{loading ? "Mencari..." : "Tanya Manual (RAG)"}</span>
            </button>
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
        </form>

        {error && (
          <div
            role="alert"
            className="px-3.5 py-2.5 rounded-[8px] border border-[#FECACA] bg-[#FEE2E2] text-[#B91C1C] text-[13px]"
          >
            {error}
          </div>
        )}
      </section>

      {/* Answer + Grounded Source Citations */}
      {result && (
        <section className="tiwa-card space-y-4">
          <div className="tiwa-card-head">
            <h3 className="tiwa-card-title">Jawaban Terverifikasi Manual</h3>
            <span className="status-pill is-approved">
              {result.mode === "LLM_RAG" ? "Sintesis Gemini + Sitasi Manual" : "Ekstraktif Manual Terindeks"}
            </span>
          </div>

          <div className="p-4 rounded-[10px] bg-[#F8FAFC] border border-[#E2E8F0] text-[13.5px] leading-relaxed text-[#0F172A] whitespace-pre-line">
            {result.answer}
          </div>

          {result.key_takeaways.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[12px] font-semibold uppercase tracking-[0.04em] text-[#64748B]">
                Poin Rujukan Utama
              </div>
              <ul className="list-disc pl-5 space-y-1 text-[13px] text-[#334155]">
                {result.key_takeaways.map((tk, i) => (
                  <li key={i}>{tk}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-2.5">
            <div className="text-[12px] font-semibold uppercase tracking-[0.04em] text-[#64748B]">
              Sumber Kutipan Manual ({result.sources.length})
            </div>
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
                      <div className="flex items-center gap-2 min-w-0">
                        <FileText className="w-4 h-4 text-[#3B3E95] shrink-0" aria-hidden="true" />
                        <span className="text-[13px] font-semibold text-[#0F172A]">
                          #{idx + 1} · {src.section}
                        </span>
                      </div>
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
              <h3 className="tiwa-card-title">Tambah Dokumen Teknis / Datasheet (PDF)</h3>
              <p className="text-[12.5px] text-[#64748B]">
                Unggah PDS membran lain, manual pompa Grundfos/CNP, atau standar teknis proyek ke indeks RAG lokal.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_auto] gap-2.5 items-center">
            <input
              type="text"
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
              placeholder="Judul dokumen opsional (mis. FilmTec SW30HRLE-400 PDS)"
              className="tiwa-input"
            />
            <label className="tiwa-secondary-btn cursor-pointer justify-center">
              {uploading ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Upload className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>{uploading ? "Mengindeks PDF..." : "Unggah PDF ke RAG"}</span>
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
