"use client";

import * as React from "react";
import {
  ArrowUp,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  FolderOpen,
  Paperclip,
  Search,
  SlidersHorizontal,
  Sparkles,
  Square,
  Wrench,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { RaisedButton } from "@/components/ui/raised-button";
import { Separator } from "@/components/ui/separator";
import { RagStatsResponse, RagThinkingLevel } from "@/lib/types";

const THINKING_OPTIONS: Array<{
  value: RagThinkingLevel;
  label: string;
  shortLabel: string;
  desc: string;
}> = [
  {
    value: "high",
    label: "High",
    shortLabel: "High",
    desc: "Analisis mendalam untuk perhitungan & spesifikasi kritis",
  },
  {
    value: "medium",
    label: "Medium",
    shortLabel: "Medium",
    desc: "Seimbang antara kedalaman teknis dan kecepatan",
  },
  {
    value: "low",
    label: "Low",
    shortLabel: "Low",
    desc: "Cepat untuk pencarian angka atau prosedur ringkas",
  },
  {
    value: "none",
    label: "Off (Fast)",
    shortLabel: "Fast",
    desc: "Tanpa reasoning tambahan, respons paling cepat",
  },
];

type OpenMenu = "none" | "upload" | "docs" | "thinking";

type RagComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop?: () => void;
  busy?: boolean;
  disabled?: boolean;
  placeholder?: string;
  docIdFilter: string;
  onDocIdFilterChange: (docId: string) => void;
  stats: RagStatsResponse | null;
  canUpload?: boolean;
  uploading?: boolean;
  onDirectUploadFiles?: (files: File[]) => void;
  onOpenDocuments?: () => void;
  thinkingLevel: RagThinkingLevel;
  onThinkingLevelChange: (level: RagThinkingLevel) => void;
  generativeUiEnabled: boolean;
  onToggleGenerativeUi: () => void;
  menuPlacement?: "up" | "down";
  contextLabel?: string;
  textareaRef?: React.RefObject<HTMLTextAreaElement | null>;
};

export function RagComposer({
  value,
  onChange,
  onSubmit,
  onStop,
  busy = false,
  disabled = false,
  placeholder = "Tanya standar operasi, dosis kimia, atau batas membran FilmTec™...",
  docIdFilter,
  onDocIdFilterChange,
  stats,
  canUpload = false,
  uploading = false,
  onDirectUploadFiles,
  onOpenDocuments,
  thinkingLevel,
  onThinkingLevelChange,
  generativeUiEnabled,
  onToggleGenerativeUi,
  menuPlacement = "up",
  textareaRef,
}: RagComposerProps) {
  const inputId = React.useId();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const composerRootRef = React.useRef<HTMLFormElement | null>(null);
  const [openMenu, setOpenMenu] = React.useState<OpenMenu>("none");
  const reducedMotion = Boolean(useReducedMotion());

  React.useEffect(() => {
    if (openMenu === "none") return;
    const handleOutside = (event: MouseEvent) => {
      if (
        composerRootRef.current &&
        !composerRootRef.current.contains(event.target as Node)
      ) {
        setOpenMenu("none");
      }
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpenMenu("none");
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [openMenu]);

  const activeDoc = React.useMemo(
    () => stats?.documents.find((d) => d.doc_id === docIdFilter) || null,
    [stats, docIdFilter]
  );

  const activeDocLabel = activeDoc
    ? `Form ${activeDoc.form_no} (${activeDoc.chunk_count})`
    : `Semua dokumen (${stats?.total_documents ?? 2})`;

  const activeThinking =
    THINKING_OPTIONS.find((opt) => opt.value === thinkingLevel) ||
    THINKING_OPTIONS[0];

  const popAnim = reducedMotion
    ? {}
    : {
        initial: { opacity: 0, y: menuPlacement === "up" ? 6 : -6, scale: 0.97 },
        animate: { opacity: 1, y: 0, scale: 1 },
        exit: { opacity: 0, y: menuPlacement === "up" ? 4 : -4, scale: 0.97 },
        transition: { duration: 0.14, ease: [0.22, 1, 0.36, 1] as const },
      };

  const menuVerticalCls =
    menuPlacement === "down" ? "top-full mt-2.5" : "bottom-full mb-2.5";

  const applyQuickPrompt = (text: string) => {
    setOpenMenu("none");
    onChange(text);
    textareaRef?.current?.focus();
  };

  return (
    <form
      ref={composerRootRef}
      data-composer
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy && value.trim()) onSubmit();
      }}
      className="relative w-full rounded-2xl border border-[#CBD5E1] bg-gradient-to-b from-white to-[#FAFBFD] px-4 pt-3.5 pb-3 shadow-[0_2px_6px_rgba(15,23,42,0.06),0_10px_24px_-10px_rgba(15,23,42,0.1),inset_0_1px_0_rgba(255,255,255,0.95)] transition-[border-color,box-shadow] duration-150 focus-within:border-[#4F6BED] focus-within:ring-[3px] focus-within:ring-[#EEF2FF]"
    >
      <label htmlFor={inputId} className="sr-only">
        Pertanyaan teknis DuPont FilmTec
      </label>
      <textarea
        ref={textareaRef}
        id={inputId}
        value={value}
        placeholder={placeholder}
        disabled={disabled}
        rows={2}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (
            event.key === "Enter" &&
            !event.shiftKey &&
            !event.nativeEvent.isComposing &&
            event.keyCode !== 229
          ) {
            event.preventDefault();
            if (!busy && value.trim()) onSubmit();
          }
        }}
        className="block min-h-[48px] max-h-[160px] w-full resize-none border-0 bg-transparent p-0 text-[14px] leading-relaxed text-[#0F172A] outline-none placeholder:text-[#94A3B8] focus-visible:shadow-none focus-visible:[box-shadow:none] disabled:opacity-45"
      />

      {/* Hidden direct PDF uploader triggered from floating attachment menu */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,application/pdf"
        multiple
        className="sr-only"
        onChange={(e) => {
          const picked = Array.from(e.target.files || []);
          e.currentTarget.value = "";
          if (picked.length > 0 && onDirectUploadFiles) {
            onDirectUploadFiles(picked);
          }
        }}
      />

      <div className="mt-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          {/* Floating Attachment & Tools Menu Trigger (matches uploaded reference UI) */}
          <div className="relative shrink-0">
            <button
              type="button"
              aria-haspopup="menu"
              aria-expanded={openMenu === "upload"}
              aria-label="Menu unggah file dan alat RAG"
              title="Unggah file & alat RAG"
              onClick={() =>
                setOpenMenu((prev) => (prev === "upload" ? "none" : "upload"))
              }
              className={`inline-flex size-9 items-center justify-center rounded-[10px] border text-[#334155] transition-[transform,box-shadow,background-color,border-color] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] hover:-translate-y-[0.5px] active:translate-y-[1px] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] ${
                openMenu === "upload"
                  ? "border-[#C7D2FE] bg-[#EEF2FF] text-[#3B3E95] shadow-[inset_0_1.5px_2.5px_rgba(59,62,149,0.12)]"
                  : "border-[#D8E1EC] bg-gradient-to-b from-white to-[#F3F6FA] shadow-[0_1px_2px_rgba(15,23,42,0.06),inset_0_1px_0_#FFFFFF] hover:border-[#94A3B8]"
              }`}
            >
              <Paperclip className="size-4" strokeWidth={1.85} aria-hidden="true" />
            </button>

            <AnimatePresence>
              {openMenu === "upload" ? (
                <motion.div
                  role="menu"
                  aria-label="Menu unggah dan alat"
                  {...popAnim}
                  className={`absolute ${menuVerticalCls} left-0 z-40 w-[256px] rounded-[18px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F8FAFC] p-2 shadow-[0_16px_38px_-10px_rgba(15,23,42,0.22),0_4px_12px_-2px_rgba(15,23,42,0.08),inset_0_1px_0_rgba(255,255,255,0.95)]`}
                >
                  <div className="space-y-0.5">
                    {canUpload ? (
                      <button
                        type="button"
                        role="menuitem"
                        disabled={uploading}
                        onClick={() => {
                          setOpenMenu("none");
                          fileInputRef.current?.click();
                        }}
                        className="flex w-full items-center gap-3 rounded-[11px] px-3 py-2.5 text-left text-[13.5px] font-medium text-[#0F172A] transition-[background-color,transform] duration-120 hover:bg-[#EEF2FF]/75 hover:text-[#3B3E95] active:scale-[0.985] disabled:opacity-50"
                      >
                        <Paperclip className="size-4 text-[#475569] shrink-0" strokeWidth={1.8} aria-hidden="true" />
                        <span className="flex-1 truncate">
                          {uploading ? "Mengunggah PDF..." : "Upload PDF files"}
                        </span>
                      </button>
                    ) : null}

                    {onOpenDocuments ? (
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setOpenMenu("none");
                          onOpenDocuments();
                        }}
                        className="flex w-full items-center gap-3 rounded-[11px] px-3 py-2.5 text-left text-[13.5px] font-medium text-[#0F172A] transition-[background-color,transform] duration-120 hover:bg-[#EEF2FF]/75 hover:text-[#3B3E95] active:scale-[0.985]"
                      >
                        <FolderOpen className="size-4 text-[#475569] shrink-0" strokeWidth={1.8} aria-hidden="true" />
                        <span className="flex-1 truncate">
                          Dokumen terindeks ({stats?.total_documents ?? 2})
                        </span>
                        <ChevronRight className="size-4 text-[#94A3B8] shrink-0" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>

                  <Separator className="my-1.5 bg-[#E2E8F0]" />

                  <div className="space-y-0.5">
                    <button
                      type="button"
                      role="menuitemcheckbox"
                      aria-checked={generativeUiEnabled}
                      onClick={() => {
                        onToggleGenerativeUi();
                        setOpenMenu("none");
                      }}
                      className="flex w-full items-center gap-3 rounded-[11px] px-3 py-2.5 text-left text-[13.5px] font-medium text-[#0F172A] transition-[background-color,transform] duration-120 hover:bg-[#EEF2FF]/75 hover:text-[#3B3E95] active:scale-[0.985]"
                    >
                      <Sparkles
                        className={`size-4 shrink-0 ${generativeUiEnabled ? "text-[#3B3E95]" : "text-[#475569]"}`}
                        strokeWidth={1.8}
                        aria-hidden="true"
                      />
                      <span className="flex-1 truncate">Generative UI</span>
                      {generativeUiEnabled ? (
                        <Badge variant="default" className="px-2 py-0 text-[10.5px]">
                          Aktif
                        </Badge>
                      ) : (
                        <span className="text-[11px] text-[#94A3B8]">Off</span>
                      )}
                    </button>

                    <button
                      type="button"
                      role="menuitem"
                      onClick={() =>
                        applyQuickPrompt(
                          "Berapa batas klorin bebas & dosis SMBS untuk deklorinasi membran FilmTec?"
                        )
                      }
                      className="flex w-full items-center gap-3 rounded-[11px] px-3 py-2.5 text-left text-[13.5px] font-medium text-[#0F172A] transition-[background-color,transform] duration-120 hover:bg-[#EEF2FF]/75 hover:text-[#3B3E95] active:scale-[0.985]"
                    >
                      <Search className="size-4 text-[#475569] shrink-0" strokeWidth={1.8} aria-hidden="true" />
                      <span className="flex-1 truncate">Cek batas operasi &amp; dosis</span>
                    </button>

                    <button
                      type="button"
                      role="menuitem"
                      onClick={() =>
                        applyQuickPrompt(
                          "Prosedur CIP untuk kerak kalsium karbonat, silika, dan biofouling serta batas maksimum SDI?"
                        )
                      }
                      className="flex w-full items-center gap-3 rounded-[11px] px-3 py-2.5 text-left text-[13.5px] font-medium text-[#0F172A] transition-[background-color,transform] duration-120 hover:bg-[#EEF2FF]/75 hover:text-[#3B3E95] active:scale-[0.985]"
                    >
                      <Wrench className="size-4 text-[#475569] shrink-0" strokeWidth={1.8} aria-hidden="true" />
                      <span className="flex-1 truncate">Prosedur CIP &amp; kalkulator</span>
                      <ChevronRight className="size-4 text-[#94A3B8] shrink-0" aria-hidden="true" />
                    </button>
                  </div>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>

          {/* Custom ObsidianUI Document Filter Dropdown (replaces native <select>) */}
          <div className="relative min-w-0">
            <button
              type="button"
              aria-haspopup="listbox"
              aria-expanded={openMenu === "docs"}
              aria-label="Filter dokumen sumber"
              onClick={() =>
                setOpenMenu((prev) => (prev === "docs" ? "none" : "docs"))
              }
              className={`inline-flex h-9 max-w-[190px] sm:max-w-[260px] items-center gap-2 rounded-[10px] border px-2.5 text-[13px] font-medium transition-[transform,box-shadow,background-color,border-color] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] hover:-translate-y-[0.5px] active:translate-y-[1px] active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] ${
                openMenu === "docs" || docIdFilter
                  ? "border-[#C7D2FE] bg-gradient-to-b from-white to-[#EEF2FF] text-[#3B3E95] shadow-[0_1px_2px_rgba(59,62,149,0.12),inset_0_1px_0_#FFFFFF]"
                  : "border-[#D8E1EC] bg-gradient-to-b from-white to-[#F3F6FA] text-[#334155] shadow-[0_1px_2px_rgba(15,23,42,0.06),inset_0_1px_0_#FFFFFF] hover:border-[#94A3B8]"
              }`}
            >
              <SlidersHorizontal
                className="size-3.5 shrink-0 opacity-80"
                strokeWidth={1.85}
                aria-hidden="true"
              />
              <span className="truncate">{activeDocLabel}</span>
              <ChevronDown
                className={`size-3.5 shrink-0 opacity-70 transition-transform duration-150 ${
                  openMenu === "docs" ? "rotate-180" : ""
                }`}
                aria-hidden="true"
              />
            </button>

            <AnimatePresence>
              {openMenu === "docs" ? (
                <motion.div
                  role="listbox"
                  aria-label="Pilih dokumen sumber"
                  {...popAnim}
                  className={`thin-scrollbar absolute ${menuVerticalCls} left-0 z-40 w-[290px] max-h-[280px] overflow-y-auto rounded-[16px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F8FAFC] p-1.5 shadow-[0_16px_38px_-10px_rgba(15,23,42,0.22),0_4px_12px_-2px_rgba(15,23,42,0.08),inset_0_1px_0_rgba(255,255,255,0.95)]`}
                >
                  <button
                    type="button"
                    role="option"
                    aria-selected={docIdFilter === ""}
                    onClick={() => {
                      onDocIdFilterChange("");
                      setOpenMenu("none");
                    }}
                    className={`flex w-full items-center justify-between gap-2 rounded-[10px] px-3 py-2 text-left text-[13px] transition-colors ${
                      docIdFilter === ""
                        ? "bg-[#EEF2FF] text-[#3B3E95] font-semibold"
                        : "text-[#0F172A] hover:bg-[#F1F5F9]"
                    }`}
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <FolderOpen className="size-3.5 shrink-0" aria-hidden="true" />
                      <span className="truncate">
                        Semua dokumen ({stats?.total_documents ?? 2})
                      </span>
                    </span>
                    {docIdFilter === "" ? (
                      <Check className="size-3.5 shrink-0 text-[#3B3E95]" aria-hidden="true" />
                    ) : null}
                  </button>

                  {stats?.documents.length ? (
                    <Separator className="my-1 bg-[#E2E8F0]" />
                  ) : null}

                  {stats?.documents.map((doc) => {
                    const selected = docIdFilter === doc.doc_id;
                    return (
                      <button
                        key={doc.doc_id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        onClick={() => {
                          onDocIdFilterChange(doc.doc_id);
                          setOpenMenu("none");
                        }}
                        className={`flex w-full items-center justify-between gap-2 rounded-[10px] px-3 py-2 text-left text-[13px] transition-colors ${
                          selected
                            ? "bg-[#EEF2FF] text-[#3B3E95] font-semibold"
                            : "text-[#0F172A] hover:bg-[#F1F5F9]"
                        }`}
                      >
                        <span className="flex items-center gap-2 min-w-0">
                          <FileText className="size-3.5 shrink-0 opacity-75" aria-hidden="true" />
                          <span className="truncate">Form {doc.form_no}</span>
                        </span>
                        <span className="inline-flex items-center gap-1.5 shrink-0">
                          <Badge variant="secondary" className="px-1.5 py-0 text-[11px] tabular-nums">
                            {doc.chunk_count}
                          </Badge>
                          {selected ? (
                            <Check className="size-3.5 text-[#3B3E95]" aria-hidden="true" />
                          ) : null}
                        </span>
                      </button>
                    );
                  })}
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>
        </div>

        {/* Right Side: Thinking Level Config Dropdown + Tactile Send Button */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="relative">
            <button
              type="button"
              aria-haspopup="listbox"
              aria-expanded={openMenu === "thinking"}
              aria-label="Konfigurasi Thinking Level"
              onClick={() =>
                setOpenMenu((prev) =>
                  prev === "thinking" ? "none" : "thinking"
                )
              }
              className={`inline-flex h-9 items-center gap-1.5 rounded-[10px] border px-2.5 text-[12.5px] font-medium transition-[transform,box-shadow,background-color,border-color] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] hover:-translate-y-[0.5px] active:translate-y-[1px] active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] ${
                openMenu === "thinking"
                  ? "border-[#C7D2FE] bg-gradient-to-b from-white to-[#EEF2FF] text-[#3B3E95] shadow-[inset_0_1.5px_2.5px_rgba(59,62,149,0.12)]"
                  : "border-[#D8E1EC] bg-gradient-to-b from-white to-[#F3F6FA] text-[#334155] shadow-[0_1px_2px_rgba(15,23,42,0.06),inset_0_1px_0_#FFFFFF] hover:border-[#94A3B8]"
              }`}
            >
              <Brain
                className="size-3.5 text-[#3B3E95] shrink-0"
                strokeWidth={1.85}
                aria-hidden="true"
              />
              <span className="hidden sm:inline text-[#64748B]">Thinking:</span>
              <span className="font-semibold text-[#0F172A]">
                {activeThinking.shortLabel}
              </span>
              <ChevronDown
                className={`size-3.5 text-[#64748B] transition-transform duration-150 ${
                  openMenu === "thinking" ? "rotate-180" : ""
                }`}
                aria-hidden="true"
              />
            </button>

            <AnimatePresence>
              {openMenu === "thinking" ? (
                <motion.div
                  role="listbox"
                  aria-label="Pilih Thinking Level"
                  {...popAnim}
                  className={`absolute ${menuVerticalCls} right-0 z-40 w-[264px] rounded-[16px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F8FAFC] p-1.5 shadow-[0_16px_38px_-10px_rgba(15,23,42,0.22),0_4px_12px_-2px_rgba(15,23,42,0.08),inset_0_1px_0_rgba(255,255,255,0.95)]`}
                >
                  <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                    Thinking Level Config
                  </div>
                  {THINKING_OPTIONS.map((opt) => {
                    const selected = opt.value === thinkingLevel;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        onClick={() => {
                          onThinkingLevelChange(opt.value);
                          setOpenMenu("none");
                        }}
                        className={`flex w-full items-start justify-between gap-2 rounded-[10px] px-3 py-1.5 text-left transition-colors ${
                          selected
                            ? "bg-[#EEF2FF] text-[#3B3E95]"
                            : "text-[#0F172A] hover:bg-[#F1F5F9]"
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="text-[13px] font-semibold leading-tight">
                            {opt.label}
                          </div>
                          <div className="mt-0.5 text-[11.5px] text-[#64748B] leading-snug">
                            {opt.desc}
                          </div>
                        </div>
                        {selected ? (
                          <Check className="size-4 shrink-0 text-[#3B3E95] mt-0.5" aria-hidden="true" />
                        ) : null}
                      </button>
                    );
                  })}
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>

          <RaisedButton
            type={busy ? "button" : "submit"}
            size="icon"
            data-action={busy ? "stop" : "send"}
            aria-label={busy ? "Hentikan pencarian" : "Kirim pertanyaan"}
            disabled={disabled || (busy ? !onStop : !value.trim())}
            onClick={
              busy
                ? (event) => {
                    event.preventDefault();
                    onStop?.();
                  }
                : undefined
            }
            className="rounded-full before:rounded-full"
          >
            {busy ? (
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            ) : (
              <ArrowUp className="size-4" strokeWidth={2.2} aria-hidden="true" />
            )}
          </RaisedButton>
        </div>
      </div>
    </form>
  );
}
