"use client";

import * as React from "react";
import { ArrowUp, Paperclip, SlidersHorizontal, Square } from "lucide-react";
import { RagStatsResponse } from "@/lib/types";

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
  onOpenDocuments?: () => void;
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
  onOpenDocuments,
  contextLabel = "DeepSeek V4.1",
  textareaRef,
}: RagComposerProps) {
  const inputId = React.useId();
  const filterId = React.useId();

  return (
    <form
      data-composer
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy && value.trim()) onSubmit();
      }}
      className="w-full rounded-2xl border border-[#CBD5E1] bg-white px-4 pt-3.5 pb-3 shadow-sm transition-colors duration-150 focus-within:border-[#4F6BED] focus-within:ring-[3px] focus-within:ring-[#EEF2FF]"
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

      <div className="mt-2.5 flex items-center justify-between gap-3">
        <div className="flex items-center gap-1.5 min-w-0">
          {canUpload && onOpenDocuments && (
            <button
              type="button"
              onClick={onOpenDocuments}
              aria-label="Kelola atau unggah dokumen PDF"
              title="Unggah atau kelola PDF manual"
              className="inline-flex size-8 items-center justify-center rounded-lg text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150 shrink-0"
            >
              <Paperclip className="size-4" strokeWidth={1.75} aria-hidden="true" />
            </button>
          )}

          <div className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[13px] text-[#475569] hover:bg-[#F1F5F9] focus-within:bg-[#F1F5F9] min-w-0">
            <SlidersHorizontal
              className="size-3.5 text-[#64748B] shrink-0"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <label htmlFor={filterId} className="sr-only">
              Filter dokumen sumber
            </label>
            <select
              id={filterId}
              value={docIdFilter}
              onChange={(event) => onDocIdFilterChange(event.target.value)}
              className="max-w-[150px] sm:max-w-[220px] truncate border-0 bg-transparent pr-1 text-[13px] font-medium text-[#334155] outline-none focus-visible:shadow-none focus-visible:[box-shadow:none]"
            >
              <option value="">
                Semua dokumen ({stats?.total_documents ?? 2})
              </option>
              {stats?.documents.map((doc) => (
                <option key={doc.doc_id} value={doc.doc_id}>
                  Form {doc.form_no} ({doc.chunk_count})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <span className="hidden sm:inline text-[13px] text-[#64748B]">
            {contextLabel}
          </span>
          <button
            type={busy ? "button" : "submit"}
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
            className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-[#3B3E95] text-white hover:bg-[#2B2E73] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] focus-visible:ring-offset-2 disabled:bg-[#E2E8F0] disabled:text-[#94A3B8] transition-colors duration-150"
          >
            {busy ? (
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            ) : (
              <ArrowUp className="size-4" strokeWidth={2} aria-hidden="true" />
            )}
          </button>
        </div>
      </div>
    </form>
  );
}
