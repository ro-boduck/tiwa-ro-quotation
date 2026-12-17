"use client";

import * as React from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Loader2,
  X,
} from "lucide-react";
import KubaiCloudUpload from "kubai-icons-react/icons/cloud-upload";
import KubaiFileImage from "kubai-icons-react/icons/file-image";
import KubaiFileSpreadsheet from "kubai-icons-react/icons/file-spreadsheet";
import KubaiFileText from "kubai-icons-react/icons/file-text";
import KubaiFlask from "kubai-icons-react/icons/flask";
import KubaiTrash from "kubai-icons-react/icons/trash";
import KubaiWaves from "kubai-icons-react/icons/waves";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { RaisedButton } from "@/components/ui/raised-button";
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
    return KubaiFileSpreadsheet;
  }
  if (
    lower.endsWith(".png") ||
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg")
  ) {
    return KubaiFileImage;
  }
  return KubaiFileText;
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
        data-kubai-trigger
        className={rowAccentCls}
      >
        <ItemMedia
          variant="icon"
          className={
            item.status === "error"
              ? "bg-[#FEE2E2] border-[#FCA5A5]"
              : item.status === "processing"
                ? "bg-[#FEF3C7] border-[#FDE68A]"
                : "bg-[#EEF2FF] border-[#C7D2FE]"
          }
        >
          <Icon
            size={20}
            color={
              item.status === "error"
                ? "#B91C1C"
                : item.status === "processing"
                  ? "#B45309"
                  : "#3B3E95"
            }
            trigger="parent"
          />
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
  kind = "wave",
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
  kind?: "wave" | "lab";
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
    ? "border-[#F59E0B] bg-gradient-to-b from-[#FFFDF7] to-[#FEF9EC]"
    : errorCount > 0 && uploadedCount === 0
      ? "border-[#FCA5A5] bg-gradient-to-b from-[#FFFFFF] to-[#FEF2F2]/70"
      : uploadedCount > 0
        ? "border-[#86EFAC] bg-gradient-to-b from-[#FFFFFF] to-[#F7FEF9]/80"
        : dragOver
          ? "border-[#3B3E95] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF]"
          : "border-[#9DB0C4] bg-gradient-to-b from-[#FFFFFF] to-[#F6F8FB] hover:border-[#3B3E95]";

  return (
    <section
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
      className={`rounded-[16px] border-[1.5px] border-dashed px-[22px] py-5 shadow-[inset_0_1px_0_#ffffff,0_1px_1px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.14)] transition-colors duration-150 ${surfaceCls}`}
    >
      <div
        data-kubai-trigger
        className="flex items-start justify-between gap-3 pb-4 border-b border-[#E2E8F0] shadow-[0_1px_0_#ffffff]"
      >
        <div className="flex items-center gap-3.5 min-w-0">
          <span className="size-[46px] rounded-[13px] border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#E8EDFF] shadow-[inset_0_1px_0_rgba(255,255,255,0.9),0_1px_2px_rgba(59,62,149,0.14)] inline-flex items-center justify-center shrink-0">
            {kind === "lab" ? (
              <KubaiFlask size={24} color="#3B3E95" trigger="parent" />
            ) : (
              <KubaiWaves size={24} color="#3B3E95" trigger="parent" />
            )}
          </span>
          <div className="min-w-0">
            <h3 className="m-0 text-[16px] font-bold tracking-[-0.01em] text-[#0F172A]">
              {title}
            </h3>
            <p className="mt-0.5 mb-0 text-[13.5px] text-[#64748B] leading-[1.4]">
              {description}
            </p>
          </div>
        </div>

        {(isProcessing || uploadedCount > 0 || errorCount > 0) && (
          <div className="shrink-0">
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
                <span>{uploadedCount} file</span>
              </Badge>
            ) : (
              <Badge
                role="status"
                aria-live="polite"
                variant="destructive"
                className="bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]"
              >
                <AlertCircle className="w-3 h-3" aria-hidden="true" />
                <span>{errorCount} gagal</span>
              </Badge>
            )}
          </div>
        )}
      </div>

      {isProcessing ? (
        <div className="pt-3.5">
          <Progress value={Math.max(15, progressPct)} aria-label={`Progres unggah ${title}`} />
        </div>
      ) : null}

      {totalCount > 0 ? (
        <div className="pt-3.5">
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
        </div>
      ) : null}

      <div className="flex items-center justify-between gap-4 pt-4">
        <p
          id={helpId}
          className={`text-[13px] min-w-0 truncate ${
            totalCount > 0 ? "text-[#0F172A] font-medium" : "text-[#64748B]"
          }`}
        >
          {totalCount === 0
            ? hint
            : errorCount > 0
              ? `${uploadedCount} berhasil, ${errorCount} gagal`
              : `${uploadedCount} file dipilih`}
        </p>

        <div className="inline-flex items-center gap-1.5 shrink-0">
          {totalCount > 0 && !isProcessing ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              data-kubai-trigger
              onClick={onClearAll}
              aria-label={`Hapus semua file ${title}`}
              className="min-h-[42px] h-[42px] px-2.5 text-[13px] text-[#64748B] hover:bg-[#FEE2E2] hover:text-[#B91C1C]"
            >
              <KubaiTrash size={17} color="#B91C1C" trigger="parent" />
              <span>Reset</span>
            </Button>
          ) : null}

          <label
            htmlFor={inputId}
            data-kubai-trigger
            aria-disabled={isProcessing}
            className={`inline-flex items-center justify-center gap-2 min-h-[42px] px-4 py-2 rounded-[12px] border border-[#CBD5E1] bg-gradient-to-b from-white to-[#EEF2F7] shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.12),0_4px_8px_-4px_rgba(15,23,42,0.16)] text-[#3B3E95] text-[13.5px] font-semibold transition-all duration-150 ${
              isProcessing
                ? "opacity-50 pointer-events-none"
                : "hover:from-white hover:to-[#EEF2FF] hover:border-[#3B3E95] cursor-pointer active:from-[#E9EEF5] active:to-[#F4F7FB] active:shadow-[inset_0_2px_3px_rgba(15,23,42,0.16)] active:translate-y-[0.5px]"
            }`}
          >
            <KubaiCloudUpload size={18} color="#3B3E95" trigger="parent" />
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
      </div>
    </section>
  );
}

export function SegmentedRadioGroup<T extends string>({
  name,
  legend,
  value,
  options,
  onChange,
  columnsClass = "grid-cols-2",
  orientation = "horizontal",
}: {
  name: string;
  legend: string;
  value: T;
  options: Array<{ value: T; label: string }>;
  onChange: (val: T) => void;
  columnsClass?: string;
  orientation?: "horizontal" | "vertical";
}) {
  const isVertical = orientation === "vertical";
  return (
    <fieldset className="min-w-0">
      <legend className="block text-[13px] font-medium text-[#475569] mb-1.5">
        {legend}
      </legend>
      <div className={`tiwa-seg-group ${isVertical ? "is-vertical" : columnsClass}`}>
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
                {isVertical && <span className="tiwa-seg-radio" aria-hidden="true" />}
                <span className={isVertical ? "leading-snug" : "truncate"}>{opt.label}</span>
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
  frpMediaItems = [],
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
  frpMediaItems?: Array<{ label: string; qty: number }>;
  readinessPct: number;
  missingParams: Array<{ key: string; label: string; inputId: string }>;
  extraWarnings: string[];
  dataVerified: boolean;
  onToggleVerified: (checked: boolean) => void;
  submitting: boolean;
  onFocusMissing: (inputId: string) => void;
}) {
  const hasAlert = isVelOver || missingParams.length > 0 || extraWarnings.length > 0;
  const okPct = Math.min(50, Math.max(0, velGaugePct));
  const overPct = isVelOver ? Math.max(0, Math.min(50, velGaugePct - 50)) : 0;
  const okMask = `linear-gradient(90deg, #000 calc(100% - 2px), transparent 0) 0 0 / calc(100% / ${Math.max(0.1, (30 * okPct) / 100).toFixed(4)}) 100% repeat-x`;
  const overMask = `linear-gradient(90deg, #000 calc(100% - 2px), transparent 0) 0 0 / calc(100% / ${Math.max(0.1, (30 * overPct) / 100).toFixed(4)}) 100% repeat-x`;
  const velFormatted = frpVelocity.toLocaleString("id-ID", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const velDelta = frpVelocity - 15;
  const velDeltaLabel = `${velDelta >= 0 ? "+" : ""}${velDelta.toLocaleString("id-ID", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
  const mediaColors = ["#3B3E95", "#A5B4FC", "#4F6BED"];

  return (
    <aside
      aria-label="Ringkasan langsung BoM"
      className="scrollbar-none xl:self-start xl:sticky xl:top-16 xl:h-[calc(100dvh-64px)] xl:border-l border-t xl:border-t-0 border-[#D8E1EC] bg-gradient-to-b from-[#F4F7FB] to-[#ECF1F7] xl:overflow-y-auto p-5 xl:px-5 xl:py-4 flex flex-col justify-between gap-3"
    >
      <div className="space-y-3">
        <article className="spec-card">
          <header className="spec-top">
            <div>
              <div className="spec-lbl">Kapasitas target {systemType}</div>
              <div className="spec-cap">
                {capacityCmd.toLocaleString("id-ID")}
                <small>m³/hari</small>
              </div>
            </div>
            <div className="spec-mat">
              Material<b>{wettedMaterial}</b>
            </div>
          </header>

          <section
            className={`spec-band ${isVelOver ? "is-warn" : ""}`}
            aria-label={
              isVelOver
                ? "Kecepatan FRP melewati batas"
                : "Kecepatan FRP dalam batas aman"
            }
          >
            <div className="spec-band-head">
              <span className="spec-lbl">Kecepatan di FRP 2472</span>
              <span className="spec-vel">
                {velFormatted}
                <small>m/h</small>
              </span>
            </div>
            <div
              className="spec-gauge"
              role="img"
              aria-label={`Kecepatan ${velFormatted} m/h pada skala 0 sampai 30, batas aman 15`}
            >
              {okPct > 0 && (
                <div
                  className="spec-gauge-ok"
                  style={{
                    width: `${okPct.toFixed(2)}%`,
                    WebkitMask: okMask,
                    mask: okMask,
                  }}
                />
              )}
              {overPct > 0 && (
                <div
                  className="spec-gauge-over"
                  style={{
                    width: `${overPct.toFixed(2)}%`,
                    WebkitMask: overMask,
                    mask: overMask,
                  }}
                />
              )}
              <div className="spec-gauge-limit" title="Batas aman 15 m/h" />
            </div>
            <div className="spec-under">
              <span className="spec-under-lim">Batas aman 15</span>
              <span className="spec-under-del">{velDeltaLabel}</span>
            </div>
          </section>

          <dl className="spec-dl">
            <div className="spec-row">
              <dt>TDS air baku</dt>
              <dd>
                {rawTds.toLocaleString("id-ID")} <small>ppm</small>
              </dd>
            </div>
            <div className="spec-row">
              <dt>Rule aktif</dt>
              <dd>{rulesCount}</dd>
            </div>
            {frpMediaItems.length > 0 ? (
              <div className="spec-row is-col">
                <dt>Media FRP</dt>
                <div
                  className="spec-seg"
                  role="img"
                  aria-label={frpMediaItems
                    .map((item) => `${item.qty} ${item.label.toLowerCase()}`)
                    .join(" dan ")}
                >
                  {frpMediaItems.map((item, idx) => {
                    const segMask = `linear-gradient(90deg, #000 calc(100% - 2px), transparent 0) 0 0 / calc(100% / ${Math.max(1, item.qty)}) 100% repeat-x`;
                    return (
                      <i
                        key={item.label}
                        className={idx === 0 ? "a" : "b"}
                        style={{
                          flex: item.qty,
                          WebkitMask: segMask,
                          mask: segMask,
                        }}
                      />
                    );
                  })}
                </div>
                <div className="spec-key">
                  {frpMediaItems.map((item, idx) => (
                    <span key={item.label}>
                      <s
                        style={{
                          background: mediaColors[idx % mediaColors.length],
                        }}
                      />
                      <b>{item.qty}</b> {item.label}
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              <div className="spec-row">
                <dt>Media FRP</dt>
                <dd>{frpMediaSummary}</dd>
              </div>
            )}
            <div className="spec-row">
              <dt>Modul terpakai</dt>
              <dd>
                {activeModsCount} / {totalMods || 21}
              </dd>
            </div>
            <div className="spec-row is-col">
              <div className="flex items-center justify-between gap-3">
                <dt>Data terisi</dt>
                <dd>{readinessPct}%</dd>
              </div>
              <div
                className="spec-bar"
                role="progressbar"
                aria-label="Data terisi"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={readinessPct}
              >
                <i style={{ width: `${Math.max(0, Math.min(100, readinessPct))}%` }} />
              </div>
            </div>
          </dl>
        </article>

        {hasAlert ? (
          <div
            role="alert"
            className="flex gap-2.5 rounded-[12px] border border-[#EBD9A8] bg-gradient-to-b from-[#FBF0D4] to-[#FDF6E4] px-4 py-3 text-[13.5px] leading-[1.45] text-[#5F4610] shadow-[inset_0_2px_4px_rgba(120,85,10,0.10),0_1px_0_#ffffff]"
          >
            <AlertCircle
              className="w-[18px] h-[18px] shrink-0 mt-0.5 text-[#B07A12]"
              aria-hidden="true"
            />
            <div className="min-w-0">
              <b className="block font-bold text-[#7A5410]">Perlu dicek</b>
              {missingParams.length > 0 ? (
                <p className="m-0">
                  {missingParams.map((mp, idx) => (
                    <span key={mp.key} className="whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onFocusMissing(mp.inputId)}
                        className="font-semibold text-[#3B3E95] underline underline-offset-2 hover:text-[#2B2E73]"
                      >
                        {mp.label}
                      </button>
                      {idx < missingParams.length - 2
                        ? ", "
                        : idx === missingParams.length - 2
                          ? ", dan "
                          : " "}
                    </span>
                  ))}
                  belum terisi.
                </p>
              ) : null}
              {extraWarnings.map((w, idx) => (
                <p key={idx} className="m-0 mt-1">
                  {w}
                </p>
              ))}
              {missingParams.length === 0 &&
              extraWarnings.length === 0 &&
              isVelOver ? (
                <p className="m-0">
                  Kecepatan filtrasi {velFormatted} m/h melebihi batas 15 m/h pada FRP 2472.
                </p>
              ) : null}
            </div>
          </div>
        ) : (
          <Alert variant="success" role="status">
            <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
            <AlertDescription className="font-medium">
              Seluruh parameter berada dalam batas aman.
            </AlertDescription>
          </Alert>
        )}
      </div>

      <div className="rounded-[14px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F6F8FB] p-4 shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.16)]">
        <label
          htmlFor="chk-verify"
          className="flex items-center gap-2.5 text-[13.5px] font-medium text-[#0F172A] leading-snug cursor-pointer select-none"
        >
          <input
            id="chk-verify"
            type="checkbox"
            name="dataVerified"
            checked={dataVerified}
            onChange={(e) => onToggleVerified(e.target.checked)}
            className="sr-only peer"
          />
          <span
            aria-hidden="true"
            className="size-5 shrink-0 rounded-[6px] border border-[#CBD5E1] bg-[#F1F5F9] shadow-[inset_0_2px_3px_rgba(15,23,42,0.16),0_1px_0_#ffffff] grid place-items-center transition-all peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[#4F6BED] peer-checked:bg-gradient-to-b peer-checked:from-[#4F6BED] peer-checked:to-[#3B3E95] peer-checked:border-[#2B2E73] peer-checked:shadow-[inset_0_1px_0_rgba(255,255,255,0.35)] [&>svg]:opacity-0 peer-checked:[&>svg]:opacity-100"
          >
            <Check className="w-3 h-3 text-white transition-opacity" strokeWidth={3.5} />
          </span>
          <span>Angka uji lab dan WAVE sudah saya cek</span>
        </label>

        <RaisedButton
          type="submit"
          size="lg"
          disabled={submitting || !dataVerified}
          className="w-full mt-3.5 rounded-[12px] text-[14.5px] disabled:text-[#94A3B8] disabled:bg-none disabled:bg-[#F1F5F9] disabled:border-[#E2E8F0] disabled:shadow-[inset_0_1px_0_#ffffff]"
        >
          {submitting ? (
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
          ) : null}
          <span>{submitting ? "Menghitung BoM..." : "Hitung BoM"}</span>
        </RaisedButton>
      </div>
    </aside>
  );
}
