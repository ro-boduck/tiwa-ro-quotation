"use client";

import * as React from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileImage,
  FileSpreadsheet,
  FileText,
  FileUp,
  Loader2,
  Trash2,
  X,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemGroup,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";

export type UploadStatus = "idle" | "processing" | "uploaded" | "error";

export type UploadFeedback = {
  status: UploadStatus;
  fileName: string | null;
  fileSize: number | null;
  detail: string | null;
};

export type UploadedFileItem = {
  id: string;
  fileName: string;
  fileSize: number | null;
  status: Exclude<UploadStatus, "idle">;
  detail: string | null;
  filePath?: string | null;
  matchedFieldsCount?: number;
  parsed?: Record<string, unknown> | null;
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

function getFileIcon(fileName: string) {
  const lower = fileName.toLowerCase();
  if (lower.endsWith(".xlsx") || lower.endsWith(".xlsm")) {
    return FileSpreadsheet;
  }
  if (
    lower.endsWith(".png") ||
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg")
  ) {
    return FileImage;
  }
  return FileText;
}

const UploadFileRow = React.memo(function UploadFileRow({
  item,
  isActive,
  allowSelectActive,
  reducedMotion,
  onSelectActive,
  onRemove,
}: {
  item: UploadedFileItem;
  isActive: boolean;
  allowSelectActive: boolean;
  reducedMotion: boolean;
  onSelectActive?: (id: string) => void;
  onRemove: (id: string) => void;
}) {
  const Icon = getFileIcon(item.fileName);

  const rowAccentCls =
    item.status === "processing"
      ? "border-[#FDE68A] bg-[#FFFDF7]"
      : item.status === "error"
        ? "border-[#FCA5A5] bg-[#FEF2F2]"
        : isActive
          ? "border-[#3B3E95]/40 bg-[#EEF2FF]/45"
          : "border-[#E2E8F0] bg-white";

  return (
    <motion.div
      layout={!reducedMotion}
      initial={reducedMotion ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={reducedMotion ? undefined : { opacity: 0, y: -4 }}
      transition={{ duration: 0.18 }}
    >
      <Item
        role="listitem"
        variant="outline"
        size="sm"
        className={rowAccentCls}
      >
        <ItemMedia
          variant="icon"
          className={
            item.status === "error"
              ? "bg-[#FEE2E2] border-[#FCA5A5] text-[#B91C1C]"
              : item.status === "processing"
                ? "bg-[#FEF3C7] border-[#FDE68A] text-[#B45309]"
                : "bg-[#EEF2FF] border-[#C7D2FE] text-[#3B3E95]"
          }
        >
          <Icon className="w-4 h-4" aria-hidden="true" />
        </ItemMedia>

        <ItemContent>
          <ItemTitle className="justify-between">
            <span className="mono-num truncate text-[13px] font-semibold text-[#0F172A]">
              {item.fileName}
            </span>
            {item.fileSize ? (
              <span className="shrink-0 text-[11px] font-normal text-[#64748B] tabular-nums">
                {formatBytes(item.fileSize)}
              </span>
            ) : null}
          </ItemTitle>

          <ItemDescription
            className={
              item.status === "error"
                ? "text-[#B91C1C]"
                : item.status === "processing"
                  ? "text-[#B45309]"
                  : "text-[#475569]"
            }
          >
            {item.detail ||
              (item.status === "processing"
                ? "Sedang mengekstrak parameter..."
                : "Terunggah")}
          </ItemDescription>
        </ItemContent>

        <ItemActions>
          {item.status === "processing" ? (
            <Badge
              variant="secondary"
              className="bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]"
            >
              <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />
              <span>Proses</span>
            </Badge>
          ) : item.status === "error" ? (
            <Badge
              variant="destructive"
              className="bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]"
            >
              <AlertCircle className="w-3 h-3" aria-hidden="true" />
              <span>Gagal</span>
            </Badge>
          ) : allowSelectActive && onSelectActive ? (
            <Button
              type="button"
              variant={isActive ? "default" : "outline"}
              size="sm"
              aria-pressed={isActive}
              onClick={() => onSelectActive(item.id)}
              className={
                isActive
                  ? "min-h-[36px] h-9 px-2.5 text-[12px] bg-[#3B3E95] text-white"
                  : "min-h-[36px] h-9 px-2.5 text-[12px] border-[#CBD5E1] text-[#3B3E95] hover:bg-[#EEF2FF]"
              }
            >
              {isActive ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Aktif</span>
                </>
              ) : (
                <span>Pakai</span>
              )}
            </Button>
          ) : (
            <Badge
              variant="secondary"
              className="bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]"
            >
              <CheckCircle2 className="w-3 h-3" aria-hidden="true" />
              <span>Siap</span>
            </Badge>
          )}

          {item.status !== "processing" ? (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={() => onRemove(item.id)}
              aria-label={`Hapus file ${item.fileName}`}
              className="min-w-[44px] min-h-[44px] w-11 h-11 rounded-[8px] text-[#475569] hover:bg-[#FEE2E2] hover:text-[#B91C1C]"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </Button>
          ) : null}
        </ItemActions>
      </Item>
    </motion.div>
  );
});

export function UploadDropzone({
  inputId,
  name,
  accept,
  title,
  description,
  hint,
  items,
  activeItemId,
  allowSelectActive = false,
  onFilesSelected,
  onSelectActive,
  onRemoveItem,
  onClearAll,
}: {
  inputId: string;
  name: string;
  accept: string;
  title: string;
  description: string;
  hint: string;
  items: UploadedFileItem[];
  activeItemId?: string | null;
  allowSelectActive?: boolean;
  onFilesSelected: (files: File[]) => void;
  onSelectActive?: (id: string) => void;
  onRemoveItem: (id: string) => void;
  onClearAll: () => void;
}) {
  const [dragOver, setDragOver] = React.useState(false);
  const reducedMotion = Boolean(useReducedMotion());
  const helpId = `${inputId}-hint`;

  const totalCount = items.length;
  const processingCount = items.filter((it) => it.status === "processing").length;
  const uploadedCount = items.filter((it) => it.status === "uploaded").length;
  const errorCount = items.filter((it) => it.status === "error").length;
  const isProcessing = processingCount > 0;
  const completedCount = uploadedCount + errorCount;
  const progressPct =
    totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  const surfaceCls = isProcessing
    ? "border-[#F59E0B] bg-[#FFFDF7]"
    : errorCount > 0 && uploadedCount === 0
      ? "border-[#FCA5A5] bg-[#FEF2F2]/60"
      : uploadedCount > 0
        ? "border-[#86EFAC] bg-[#F7FEF9]/80"
        : dragOver
          ? "border-dashed border-[#3B3E95] bg-[#EEF2FF]/65"
          : "border-dashed border-[#768396] bg-[#F8FAFC]/70 hover:border-[#3B3E95]";

  return (
    <Card
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        const dropped = Array.from(e.dataTransfer?.files || []);
        if (dropped.length > 0 && !isProcessing) {
          onFilesSelected(dropped);
        }
      }}
      className={`gap-3 py-3.5 shadow-none transition-colors duration-150 ${surfaceCls}`}
    >
      <CardHeader className="px-4 gap-1">
        <CardTitle className="text-[14px] text-[#0F172A]">{title}</CardTitle>
        <CardDescription className="text-[13px] text-[#475569]">
          {description}
        </CardDescription>

        <CardAction>
          {isProcessing ? (
            <Badge
              role="status"
              aria-live="polite"
              variant="secondary"
              className="bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]"
            >
              <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />
              <span>Memproses {processingCount} file</span>
            </Badge>
          ) : uploadedCount > 0 ? (
            <Badge
              role="status"
              aria-live="polite"
              variant="secondary"
              className="bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]"
            >
              <CheckCircle2 className="w-3 h-3" aria-hidden="true" />
              <span>{uploadedCount} file terunggah</span>
            </Badge>
          ) : errorCount > 0 ? (
            <Badge
              role="status"
              aria-live="polite"
              variant="destructive"
              className="bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]"
            >
              <AlertCircle className="w-3 h-3" aria-hidden="true" />
              <span>{errorCount} gagal</span>
            </Badge>
          ) : (
            <Badge
              variant="outline"
              className="border-[#CBD5E1] text-[#475569] bg-white"
            >
              <span>Multi-file</span>
            </Badge>
          )}
        </CardAction>
      </CardHeader>

      {isProcessing ? (
        <CardContent className="px-4">
          <Progress value={Math.max(15, progressPct)} aria-label={`Progres unggah ${title}`} />
        </CardContent>
      ) : null}

      {totalCount > 0 ? (
        <CardContent className="px-4">
          <ItemGroup aria-label={`Daftar file ${title}`}>
            <AnimatePresence initial={false}>
              {items.map((item) => (
                <UploadFileRow
                  key={item.id}
                  item={item}
                  isActive={Boolean(activeItemId && activeItemId === item.id)}
                  allowSelectActive={allowSelectActive && uploadedCount > 1}
                  reducedMotion={reducedMotion}
                  onSelectActive={onSelectActive}
                  onRemove={onRemoveItem}
                />
              ))}
            </AnimatePresence>
          </ItemGroup>
        </CardContent>
      ) : null}

      <div className="px-4">
        <Separator className="bg-[#E2E8F0]" />
      </div>

      <CardFooter className="px-4 justify-between gap-2 pt-0.5">
        <p id={helpId} className="text-[13px] text-[#475569] min-w-0 truncate">
          {totalCount === 0
            ? `${hint} · Bisa pilih / seret banyak file`
            : `${uploadedCount} berhasil${errorCount > 0 ? `, ${errorCount} gagal` : ""} · Seret atau tambah file lagi`}
        </p>

        <div className="inline-flex items-center gap-1.5 shrink-0">
          {totalCount > 0 && !isProcessing ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onClearAll}
              aria-label={`Hapus semua file ${title}`}
              className="min-h-[44px] h-11 px-2.5 text-[13px] text-[#475569] hover:bg-[#FEE2E2] hover:text-[#B91C1C]"
            >
              <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Reset</span>
            </Button>
          ) : null}

          <label
            htmlFor={inputId}
            aria-disabled={isProcessing}
            className={`inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-[8px] border border-[#768396] bg-white text-[#3B3E95] text-[13px] font-semibold transition-colors duration-150 ${
              isProcessing
                ? "opacity-50 pointer-events-none"
                : "hover:bg-[#EEF2FF] hover:border-[#3B3E95] cursor-pointer"
            }`}
          >
            <FileUp className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{totalCount > 0 ? "Tambah file" : "Pilih file"}</span>
          </label>
          <input
            id={inputId}
            name={name}
            type="file"
            multiple
            accept={accept}
            aria-describedby={helpId}
            disabled={isProcessing}
            className="sr-only"
            onChange={(e) => {
              const picked = Array.from(e.target.files || []);
              e.currentTarget.value = "";
              if (picked.length > 0) onFilesSelected(picked);
            }}
          />
        </div>
      </CardFooter>
    </Card>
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
      className="xl:self-start xl:sticky xl:top-16 xl:h-[calc(100dvh-64px)] xl:border-l border-t xl:border-t-0 border-[#E2E8F0] bg-[#F8FAFC] xl:overflow-y-auto p-5 xl:px-6 xl:py-3 flex flex-col justify-between gap-2.5"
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
