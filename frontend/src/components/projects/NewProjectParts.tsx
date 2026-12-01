"use client";

import * as React from "react";
import { AlertCircle, CheckCircle2, FileUp, Loader2, X } from "lucide-react";

export type UploadStatus = "idle" | "processing" | "uploaded" | "error";

export type UploadFeedback = {
  status: UploadStatus;
  fileName: string | null;
  fileSize: number | null;
  detail: string | null;
};

export const IDLE_UPLOAD: UploadFeedback = {
  status: "idle",
  fileName: null,
  fileSize: null,
  detail: null,
};

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

export function UploadDropzone({
  inputId,
  name,
  accept,
  title,
  description,
  hint,
  feedback,
  onFileSelected,
  onClear,
}: {
  inputId: string;
  name: string;
  accept: string;
  title: string;
  description: string;
  hint: string;
  feedback: UploadFeedback;
  onFileSelected: (file: File) => void;
  onClear: () => void;
}) {
  const [dragOver, setDragOver] = React.useState(false);

  const surfaceCls =
    feedback.status === "processing"
      ? "border-[#F59E0B] bg-[#FFFDF7]"
      : feedback.status === "uploaded"
        ? "border-[#86EFAC] bg-[#F7FEF9]"
        : feedback.status === "error"
          ? "border-[#FCA5A5] bg-[#FEF2F2]"
          : dragOver
            ? "border-dashed border-[#3B3E95] bg-[#EEF2FF]/60"
            : "border-dashed border-[#768396] bg-[#F8FAFC]/70 hover:border-[#3B3E95]";

  const statusText =
    feedback.status === "processing"
      ? "Memproses"
      : feedback.status === "uploaded"
        ? "Terunggah"
        : feedback.status === "error"
          ? "Gagal"
          : null;

  const statusColor =
    feedback.status === "processing"
      ? "text-[#B45309]"
      : feedback.status === "uploaded"
        ? "text-[#15803D]"
        : "text-[#B91C1C]";

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        const file = e.dataTransfer?.files?.[0];
        if (file && feedback.status !== "processing") onFileSelected(file);
      }}
      className={`rounded-xl border px-4 py-3.5 flex flex-col justify-between gap-3 transition-colors duration-150 ${surfaceCls}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[14px] font-semibold text-[#0F172A]">{title}</div>
          <div className="text-[13px] text-[#475569] mt-0.5">{description}</div>
        </div>
        {statusText && (
          <span
            className={`inline-flex items-center gap-1 text-[13px] font-medium shrink-0 ${statusColor}`}
          >
            {feedback.status === "processing" && (
              <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
            )}
            {feedback.status === "uploaded" && (
              <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            {feedback.status === "error" && (
              <AlertCircle className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            <span>{statusText}</span>
          </span>
        )}
      </div>

      {feedback.status === "error" && feedback.detail && (
        <div role="alert" className="text-[13px] text-[#B91C1C]">
          {feedback.detail}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-2.5 border-t border-[#E2E8F0]">
        <div className="text-[13px] text-[#475569] min-w-0 truncate">
          {feedback.status === "processing" && feedback.fileName ? (
            <>
              Membaca{" "}
              <strong className="mono-num text-[#0F172A]">{feedback.fileName}</strong>
            </>
          ) : feedback.status === "uploaded" && feedback.fileName ? (
            <>
              <strong className="mono-num text-[#0F172A]">{feedback.fileName}</strong>
              {feedback.fileSize ? ` (${formatBytes(feedback.fileSize)})` : ""}
            </>
          ) : (
            hint
          )}
        </div>

        <div className="inline-flex items-center gap-1.5 shrink-0">
          {feedback.status !== "idle" && feedback.status !== "processing" && (
            <button
              type="button"
              onClick={onClear}
              aria-label={`Hapus file ${title}`}
              className="inline-flex items-center justify-center w-11 h-11 rounded-[8px] text-[#475569] hover:bg-[#FEE2E2] hover:text-[#B91C1C]"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          )}
          <label
            htmlFor={inputId}
            className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-[8px] border border-[#768396] bg-white text-[#3B3E95] text-[13px] font-semibold hover:bg-[#EEF2FF] hover:border-[#3B3E95] transition-colors duration-150 cursor-pointer"
          >
            <FileUp className="w-3.5 h-3.5" aria-hidden="true" />
            <span>
              {feedback.status === "uploaded"
                ? "Ganti"
                : feedback.status === "error"
                  ? "Coba lagi"
                  : "Pilih file"}
            </span>
          </label>
          <input
            id={inputId}
            name={name}
            type="file"
            accept={accept}
            disabled={feedback.status === "processing"}
            className="sr-only"
            onChange={(e) => {
              const picked = e.target.files?.[0] || null;
              e.currentTarget.value = "";
              if (picked) onFileSelected(picked);
            }}
          />
        </div>
      </div>
    </div>
  );
}

export function SegmentedRadioGroup<T extends string>({
  name,
  legend,
  value,
  options,
  onChange,
  columnsClass = "grid-cols-2",
}: {
  name: string;
  legend: string;
  value: T;
  options: Array<{ value: T; label: string }>;
  onChange: (val: T) => void;
  columnsClass?: string;
}) {
  return (
    <fieldset className="min-w-0">
      <legend className="block text-[13px] font-medium text-[#475569] mb-1.5">
        {legend}
      </legend>
      <div className={`tiwa-seg-group ${columnsClass}`}>
        {options.map((opt) => {
          const id = `${name}-${opt.value}`;
          return (
            <div key={opt.value} className="min-w-0">
              <input
                id={id}
                name={name}
                type="radio"
                value={opt.value}
                checked={value === opt.value}
                onChange={() => onChange(opt.value)}
                className="tiwa-seg-input sr-only"
              />
              <label htmlFor={id} className="tiwa-seg-label">
                <span className="truncate">{opt.label}</span>
              </label>
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}

export function TelemetryRail({
  systemType,
  capacityCmd,
  wettedMaterial,
  frpVelocity,
  isVelOver,
  velGaugePct,
  rawTds,
  rulesCount,
  activeModsCount,
  totalMods,
  frpMediaSummary,
  readinessPct,
  missingParams,
  extraWarnings,
  dataVerified,
  onToggleVerified,
  submitting,
  onFocusMissing,
}: {
  systemType: "BWRO" | "SWRO";
  capacityCmd: number;
  wettedMaterial: string;
  frpVelocity: number;
  isVelOver: boolean;
  velGaugePct: number;
  rawTds: number;
  rulesCount: number;
  activeModsCount: number;
  totalMods: number;
  frpMediaSummary: string;
  readinessPct: number;
  missingParams: Array<{ key: string; label: string; inputId: string }>;
  extraWarnings: string[];
  dataVerified: boolean;
  onToggleVerified: (checked: boolean) => void;
  submitting: boolean;
  onFocusMissing: (inputId: string) => void;
}) {
  const hasAlert = isVelOver || missingParams.length > 0 || extraWarnings.length > 0;

  return (
    <aside
      aria-label="Ringkasan langsung BoM"
      className="lg:self-start lg:sticky lg:top-16 lg:h-[calc(100dvh-64px)] lg:border-l border-t lg:border-t-0 border-[#E2E8F0] bg-[#F8FAFC] lg:overflow-y-auto p-5 lg:px-5 xl:px-6 lg:py-3 flex flex-col justify-between gap-2.5"
    >
      <div className="space-y-2.5">
        <div className="flex items-baseline justify-between gap-3 pb-2 border-b border-[#E2E8F0]">
          <div>
            <div className="text-[13px] font-medium text-[#475569]">
              Target kapasitas ({systemType})
            </div>
            <div className="mt-0.5 text-[24px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums leading-none">
              {capacityCmd.toLocaleString("id-ID")}{" "}
              <span className="text-[13px] font-normal text-[#475569]">m³/hari</span>
            </div>
          </div>
          <div className="text-right shrink-0">
            <div className="text-[13px] text-[#475569]">Material</div>
            <div className="text-[14px] font-semibold text-[#3B3E95] tabular-nums">
              {wettedMaterial}
            </div>
          </div>
        </div>

        <div>
          <div className="flex items-baseline justify-between gap-2 text-[13px]">
            <span className="text-[#475569]">Kecepatan FRP 2472</span>
            <span
              className={`mono-num font-semibold ${
                isVelOver ? "text-[#B91C1C]" : "text-[#0F172A]"
              }`}
            >
              {frpVelocity.toFixed(2)} m/h
            </span>
          </div>
          <div className="gauge-track" aria-hidden="true">
            <div
              className={`gauge-fill ${isVelOver ? "is-over" : ""}`}
              style={{ width: `${velGaugePct.toFixed(1)}%` }}
            />
            <div className="gauge-limit-mark" title="Batas aman 15 m/h" />
          </div>
          <div className="mt-1 flex items-center justify-end text-[13px] text-[#475569] tabular-nums">
            <span>Batas 15 m/h</span>
          </div>
        </div>

        <dl className="grid grid-cols-[1fr_auto] gap-y-1 gap-x-3 text-[13px] pt-2 border-t border-[#E2E8F0]">
          <dt className="text-[#475569]">Raw Water TDS</dt>
          <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
            {rawTds.toLocaleString("id-ID")} ppm
          </dd>
          <dt className="text-[#475569]">Aturan aktif</dt>
          <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
            {rulesCount} aturan
          </dd>
          <dt className="text-[#475569]">Modul aktif</dt>
          <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
            {activeModsCount} / {totalMods || 21}
          </dd>
          <dt className="text-[#475569]">Media FRP</dt>
          <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
            {frpMediaSummary}
          </dd>
          <dt className="text-[#475569]">Kesiapan data</dt>
          <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
            {readinessPct}%
          </dd>
        </dl>

        {hasAlert ? (
          <div
            role="alert"
            className="border-l-2 border-[#D97706] bg-[#FFFBEB] px-3 py-2 space-y-1"
          >
            <div className="text-[13px] font-semibold text-[#B45309]">
              Peringatan engineering
            </div>
            <ul className="space-y-1 text-[13px] text-[#0F172A] leading-snug">
              {isVelOver && (
                <li>
                  Kecepatan filtrasi {frpVelocity.toFixed(2)} m/h melebihi batas 15 m/h pada FRP 2472.
                </li>
              )}
              {missingParams.length > 0 && (
                <li>
                  <span>{missingParams.length} parameter lab belum terisi: </span>
                  {missingParams.map((mp, idx) => (
                    <span key={mp.key} className="whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onFocusMissing(mp.inputId)}
                        className="inline-block py-0.5 font-semibold text-[#3B3E95] underline underline-offset-2 hover:text-[#2B2E73]"
                      >
                        {mp.label}
                      </button>
                      {idx < missingParams.length - 1 ? ", " : "."}
                    </span>
                  ))}
                </li>
              )}
              {extraWarnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] px-3 py-2 text-[13px] font-medium text-[#15803D]">
            Seluruh parameter berada dalam batas aman.
          </div>
        )}
      </div>

      <div className="pt-2.5 border-t border-[#E2E8F0] space-y-2.5">
        <label htmlFor="chk-verify" className="tiwa-check-row">
          <input
            id="chk-verify"
            name="dataVerified"
            type="checkbox"
            checked={dataVerified}
            onChange={(e) => onToggleVerified(e.target.checked)}
            className="tiwa-native-check"
          />
          <span>Saya telah memverifikasi angka Uji Lab dan WAVE</span>
        </label>

        <button
          type="submit"
          disabled={submitting}
          className="tiwa-primary-btn w-full min-h-[44px]"
        >
          {submitting && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
          <span>Hitung &amp; Rakit BoM 16 Kategori</span>
        </button>
      </div>
    </aside>
  );
}
