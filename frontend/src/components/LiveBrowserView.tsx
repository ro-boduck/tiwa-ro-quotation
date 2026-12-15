"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Lock, Maximize2, Pause, Play, Square, X } from "lucide-react";
import { CrawlCursorState, CrawlSessionStatus, CrawlTraceStep } from "@/lib/types";
import LiquidWaveSpinner from "@/components/ui/spinner-10";

export interface LiveBrowserFrame {
  id: number;
  frameB64: string;
  url: string | null;
  title: string | null;
  stepNum: number;
}

interface LiveBrowserViewProps {
  status: CrawlSessionStatus | string;
  currentUrl: string | null;
  pageTitle: string | null;
  stepNum: number;
  maxSteps: number;
  frames: LiveBrowserFrame[];
  steps: CrawlTraceStep[];
  cursor?: CrawlCursorState | null;
  mjpegUrl?: string | null;
  onPause?: () => void;
  onResume?: () => void;
  onStop?: () => void;
  controlBusy?: boolean;
}

const STATE_LABEL: Record<string, string> = {
  idle: "Siap",
  queued: "Antrian",
  running: "Live",
  paused: "Dijeda",
  completed: "Selesai",
  stopped: "Dihentikan",
  error: "Error",
};

export function LiveBrowserView({
  status,
  currentUrl,
  pageTitle,
  stepNum,
  maxSteps,
  frames,
  steps,
  cursor,
  mjpegUrl,
  onPause,
  onResume,
  onStop,
  controlBusy = false,
}: LiveBrowserViewProps) {
  const [expanded, setExpanded] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [focusedStep, setFocusedStep] = useState<number | null>(null);
  const [decodedFrameB64, setDecodedFrameB64] = useState<string | null>(null);
  const [mjpegFailed, setMjpegFailed] = useState(false);

  const isActive = status === "queued" || status === "running" || status === "paused";
  const latestIdx = frames.length > 0 ? frames.length - 1 : -1;
  const activeIdx = selectedIdx === null ? latestIdx : Math.min(selectedIdx, latestIdx);
  const activeFrame = activeIdx >= 0 ? frames[activeIdx] : null;
  const isViewingLatest = selectedIdx === null || activeIdx === latestIdx;
  const useMjpeg = Boolean(mjpegUrl && !mjpegFailed && status === "running" && isViewingLatest);

  useEffect(() => {
    setMjpegFailed(false);
  }, [mjpegUrl]);

  useEffect(() => {
    const targetB64 = activeFrame?.frameB64 ?? null;
    if (!targetB64) {
      setDecodedFrameB64(null);
      return;
    }
    let cancelled = false;
    const img = new Image();
    img.src = `data:image/jpeg;base64,${targetB64}`;
    const commit = () => {
      if (!cancelled) setDecodedFrameB64(targetB64);
    };
    if (typeof img.decode === "function") {
      img.decode().then(commit).catch(commit);
    } else {
      img.onload = commit;
      img.onerror = commit;
    }
    return () => {
      cancelled = true;
    };
  }, [activeFrame?.frameB64]);

  const displayUrl = activeFrame?.url || currentUrl || "Menunggu sesi browser Camoufox...";
  const displayTitle = activeFrame?.title || pageTitle || "Live Browser";
  const latestStep = steps.length > 0 ? steps[steps.length - 1] : null;
  const stateText = STATE_LABEL[status] || "Siap";

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setExpanded(false);
      } else if (e.key === "ArrowLeft" && activeIdx > 0) {
        setSelectedIdx(activeIdx - 1);
      } else if (e.key === "ArrowRight" && activeIdx < latestIdx) {
        const next = activeIdx + 1;
        setSelectedIdx(next >= latestIdx ? null : next);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [expanded, activeIdx, latestIdx]);

  const handlePrev = () => {
    if (activeIdx <= 0) return;
    setSelectedIdx(activeIdx - 1);
  };

  const handleNext = () => {
    if (activeIdx >= latestIdx) return;
    const next = activeIdx + 1;
    setSelectedIdx(next >= latestIdx ? null : next);
  };

  const visibleFrameB64 = decodedFrameB64 || activeFrame?.frameB64 || null;
  const hasViewportImage = useMjpeg || Boolean(visibleFrameB64);

  const renderViewport = (isModal = false) => (
    <div className="relative w-full aspect-video bg-[#0F172A] overflow-hidden flex items-center justify-center">
      {useMjpeg ? (
        <img
          src={mjpegUrl || ""}
          alt={displayTitle}
          onError={() => setMjpegFailed(true)}
          className="w-full h-full object-contain bg-white select-none"
        />
      ) : visibleFrameB64 ? (
        <img
          src={`data:image/jpeg;base64,${visibleFrameB64}`}
          alt={displayTitle}
          className={`w-full h-full object-contain bg-white select-none transition-opacity duration-150 ${
            status === "paused" ? "opacity-45" : "opacity-100"
          }`}
        />
      ) : isActive ? (
        <div className="w-full h-full bg-[#F8FAFC] flex flex-col items-center justify-center p-4">
          <LiquidWaveSpinner size="md" />
        </div>
      ) : (
        <div className="w-full h-full bg-[#0F172A] flex flex-col items-center justify-center p-6 text-center text-[#94A3B8] text-[13px]">
          Klik <span className="text-[#F8FAFC] font-semibold mx-1">AI Webscrape</span> untuk melihat proses browser secara langsung.
        </div>
      )}

      {status === "paused" && activeFrame && (
        <div className="absolute inset-0 bg-[#0F172A]/60 flex items-center justify-center text-white text-[13px] font-semibold">
          Sesi browser dijeda — klik Lanjut untuk meneruskan
        </div>
      )}

      {isActive && hasViewportImage && cursor && (
        <div
          aria-hidden="true"
          style={{ left: `${cursor.x_pct}%`, top: `${cursor.y_pct}%` }}
          className="absolute z-20 pointer-events-none transition-[left,top] duration-300 ease-out select-none"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            className="-translate-x-1 -translate-y-1 drop-shadow-[0_2px_4px_rgba(15,23,42,0.35)]"
            fill="#0EA5E9"
            stroke="#0284C7"
            strokeWidth="1.5"
            strokeLinejoin="round"
          >
            <path d="M4 3l7.2 17.5 2.4-6.4 6.4-2.4L4 3z" />
          </svg>
          <div className="ml-3 -mt-0.5 px-3 py-1.5 rounded-[14px] rounded-tl-[4px] bg-[#E0F2FE]/95 border border-[#BAE6FD] shadow-[0_6px_18px_rgba(15,23,42,0.18)] backdrop-blur-sm max-w-[220px]">
            <div className="text-[10.5px] font-medium text-[#0284C7] leading-tight">@Camoufox</div>
            <div className="text-[11.5px] font-semibold text-[#0369A1] leading-snug truncate">
              {cursor.label}
            </div>
          </div>
        </div>
      )}

      {frames.length > 1 && (
        <>
          <button
            type="button"
            onClick={handlePrev}
            disabled={activeIdx <= 0}
            aria-label="Frame sebelumnya"
            className="absolute left-2.5 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-[#0F172A]/75 hover:bg-[#0F172A]/95 text-white flex items-center justify-center border border-white/15 disabled:opacity-25 transition-all"
          >
            <ChevronLeft className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={handleNext}
            disabled={activeIdx >= latestIdx}
            aria-label="Frame berikutnya"
            className="absolute right-2.5 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-[#0F172A]/75 hover:bg-[#0F172A]/95 text-white flex items-center justify-center border border-white/15 disabled:opacity-25 transition-all"
          >
            <ChevronRight className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
          </button>
        </>
      )}

      {!isModal && frames.length > 1 && (
        <div className="absolute bottom-2 left-1/2 -translate-x-1/2 px-2 py-0.5 rounded-full bg-[#0F172A]/75 text-[#F8FAFC] mono-num text-[10.5px] border border-white/15">
          {activeIdx + 1} / {frames.length}
        </div>
      )}
    </div>
  );

  return (
    <div className="flex flex-col gap-4">
      <div>
        <div className="flex items-baseline justify-between gap-3 mb-2">
          <h2 className="font-display text-[14px] font-bold tracking-[-0.01em] text-[#0F172A]">
            Live Browser
          </h2>
          {status === "running" && (
            <span className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold text-[#15803D]">
              <span className="w-1.5 h-1.5 rounded-full bg-[#16A34A] animate-pulse" aria-hidden="true" />
              Streaming
            </span>
          )}
        </div>

        <div className="border border-[#334155] rounded-[8px] bg-[#0F172A] overflow-hidden flex flex-col">
          {/* Stream Toolbar */}
          <div className="px-3 py-2 bg-[#1E293B] border-b border-[#334155] flex items-center justify-between gap-2">
            <div
              className="flex-1 min-w-0 flex items-center gap-2 px-2 py-1 rounded-[4px] bg-[#0F172A] border border-[#334155] text-[#94A3B8] text-[12px]"
              title={displayUrl}
            >
              <Lock className="w-3 h-3 shrink-0" strokeWidth={2} aria-hidden="true" />
              <span className="truncate mono-num text-[11.5px] text-[#F8FAFC]">{displayUrl}</span>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              {isActive && (
                <>
                  {status === "paused" ? (
                    <button
                      type="button"
                      onClick={onResume}
                      disabled={controlBusy || !onResume}
                      className="h-7 px-2 rounded-[4px] border border-[#334155] bg-[#3B3E95] text-white text-[12px] font-medium inline-flex items-center gap-1 disabled:opacity-50"
                    >
                      <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                      <span>Lanjut</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={onPause}
                      disabled={controlBusy || !onPause || status === "queued"}
                      className="h-7 px-2 rounded-[4px] border border-[#334155] hover:bg-[#29364A] text-[#F8FAFC] text-[12px] font-medium inline-flex items-center gap-1 disabled:opacity-50"
                    >
                      <Pause className="w-3 h-3" aria-hidden="true" />
                      <span>Jeda</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={onStop}
                    disabled={controlBusy || !onStop}
                    className="h-7 px-2 rounded-[4px] border border-[#7F1D1D] bg-[#991B1B]/40 hover:bg-[#991B1B]/70 text-[#FECACA] text-[12px] font-medium inline-flex items-center gap-1 disabled:opacity-50"
                  >
                    <Square className="w-2.5 h-2.5 fill-current" aria-hidden="true" />
                    <span>Stop</span>
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => setExpanded(true)}
                disabled={!activeFrame}
                className="h-7 px-2 rounded-[4px] border border-[#334155] hover:bg-[#29364A] text-[#F8FAFC] text-[12px] font-medium inline-flex items-center gap-1 disabled:opacity-40"
                title="Perbesar tampilan browser"
              >
                <Maximize2 className="w-3 h-3" aria-hidden="true" />
                <span>Perbesar</span>
              </button>
            </div>
          </div>

          {renderViewport(false)}

          {/* Stream Status Bar */}
          <div className="px-3 py-2 bg-[#1E293B] border-t border-[#334155] flex items-center justify-between gap-2 text-[12px] text-[#94A3B8]">
            <span className="truncate text-[#F8FAFC] font-medium">
              {latestStep
                ? `Langkah ${Math.min(stepNum || latestStep.step, maxSteps)}/${maxSteps}: ${latestStep.action}`
                : isActive
                  ? `Langkah ${Math.min(stepNum, maxSteps)}/${maxSteps}: Memproses...`
                  : "Siap menjalankan Camoufox"}
            </span>
            <span className="mono-num text-[11.5px] shrink-0">{stateText}</span>
          </div>
        </div>
      </div>

      {/* Scrape Log Panel */}
      <div className="bg-white border border-[#E2E8F0] rounded-[8px] overflow-hidden">
        <div className="px-3 py-2 border-b border-[#E2E8F0] text-[13px] font-semibold text-[#0F172A] flex items-center justify-between">
          <span>Scrape Log</span>
          {steps.length > 0 && (
            <span className="mono-num text-[11.5px] text-[#64748B] font-normal">{steps.length} langkah</span>
          )}
        </div>
        {steps.length === 0 ? (
          <div className="px-3 py-4 text-[12.5px] text-[#64748B]">
            Belum ada langkah navigasi.
          </div>
        ) : (
          <ol className="divide-y divide-[#F1F5F9] max-h-60 overflow-y-auto">
            {steps.map((st, idx) => {
              const isFocused = focusedStep === st.step || (focusedStep === null && idx === steps.length - 1);
              return (
                <li
                  key={`${st.step}-${st.action}`}
                  onClick={() => setFocusedStep(st.step)}
                  className={`px-3 py-2 grid grid-cols-[20px_minmax(0,1fr)_auto] gap-2 items-start cursor-pointer transition-colors ${
                    isFocused ? "bg-[#EEF2FF]" : "hover:bg-[#EEF2FF]/60"
                  }`}
                >
                  <span
                    className={`w-5 h-5 rounded-full text-[11.5px] font-semibold inline-flex items-center justify-center mono-num ${
                      isFocused ? "bg-[#3B3E95] text-white" : "bg-[#F1F5F9] text-[#475569]"
                    }`}
                  >
                    {st.step}
                  </span>
                  <div className="min-w-0">
                    <div className="text-[12.5px] font-semibold text-[#0F172A] truncate">
                      {st.action}
                      {st.target ? <span className="font-normal text-[#64748B]"> ({st.target})</span> : null}
                    </div>
                    <div className="text-[12px] text-[#64748B] mt-0.5">{st.detail}</div>
                  </div>
                  <span
                    className={`px-1.5 py-0.5 rounded text-[10px] font-semibold mono-num shrink-0 ${
                      st.status === "OK" || st.status === "DONE"
                        ? "bg-[#DCFCE7] text-[#15803D]"
                        : st.status === "BLOCKED_BY_ANTIBOT"
                          ? "bg-[#FEF3C7] text-[#B45309]"
                          : "bg-[#FEE2E2] text-[#B91C1C]"
                    }`}
                  >
                    {st.status}
                  </span>
                </li>
              );
            })}
          </ol>
        )}
      </div>

      {/* Expanded Fullscreen Stream Modal */}
      {expanded && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Tampilan penuh Live Browser"
          className="fixed inset-0 z-[95] bg-[#0F172A]/80 flex items-center justify-center p-4 sm:p-6"
        >
          <div className="w-full max-w-[960px] rounded-[12px] overflow-hidden border border-[#334155] bg-[#0F172A] shadow-2xl">
            <div className="px-3 py-2 bg-[#1E293B] border-b border-[#334155] flex items-center justify-between gap-2">
              <div className="flex-1 min-w-0 flex items-center gap-2 px-2 py-1 rounded-[4px] bg-[#0F172A] border border-[#334155] text-[#94A3B8] text-[12px]">
                <Lock className="w-3 h-3 shrink-0" strokeWidth={2} aria-hidden="true" />
                <span className="truncate mono-num text-[12px] text-[#F8FAFC]">{displayUrl}</span>
              </div>
              <button
                type="button"
                onClick={() => setExpanded(false)}
                className="h-7 px-2.5 rounded-[4px] border border-[#334155] hover:bg-[#29364A] text-[#F8FAFC] text-[12px] font-medium inline-flex items-center gap-1"
              >
                <X className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Tutup</span>
              </button>
            </div>
            {renderViewport(true)}
            <div className="px-3 py-2 bg-[#1E293B] border-t border-[#334155] flex items-center justify-between gap-2 text-[12px] text-[#94A3B8]">
              <span className="truncate text-[#F8FAFC] font-medium">
                {latestStep ? `Langkah ${latestStep.step}/${maxSteps}: ${latestStep.detail}` : displayTitle}
              </span>
              <span className="mono-num text-[11.5px]">Live Browser</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
