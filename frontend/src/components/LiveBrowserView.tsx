"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Globe,
  Lock,
  Monitor,
  Pause,
  Play,
  Radio,
  RotateCw,
  Square,
  X,
} from "lucide-react";
import { CrawlSessionStatus, CrawlTraceStep } from "@/lib/types";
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
  onPause?: () => void;
  onResume?: () => void;
  onStop?: () => void;
  controlBusy?: boolean;
}

export function LiveBrowserView({
  status,
  currentUrl,
  pageTitle,
  stepNum,
  maxSteps,
  frames,
  steps,
  onPause,
  onResume,
  onStop,
  controlBusy = false,
}: LiveBrowserViewProps) {
  const [expanded, setExpanded] = useState(false);
  // null means pinned to latest live frame
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);

  const isActive = status === "queued" || status === "running" || status === "paused";
  const latestIdx = frames.length > 0 ? frames.length - 1 : -1;
  const activeIdx = selectedIdx === null ? latestIdx : Math.min(selectedIdx, latestIdx);
  const activeFrame = activeIdx >= 0 ? frames[activeIdx] : null;
  const isViewingLatest = selectedIdx === null || activeIdx === latestIdx;

  const displayUrl = activeFrame?.url || currentUrl;
  const displayTitle = activeFrame?.title || pageTitle || "Camoufox Remote Browser";
  const latestStep = steps.length > 0 ? steps[steps.length - 1] : null;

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

  const handleViewLive = () => {
    setSelectedIdx(null);
    if (!expanded) setExpanded(true);
  };

  // Pagination dots (show at most 8 dots corresponding to the most recent frames)
  const dotWindowStart = Math.max(0, frames.length - 8);
  const visibleDotFrames = frames.slice(dotWindowStart);

  const showCenterPill = !expanded || !isViewingLatest;

  const theaterContent = (
    <div
      className={
        expanded
          ? "fixed inset-0 z-[90] bg-[#1E1F20] text-[#E3E3E3] flex flex-col justify-between p-4 sm:p-6"
          : "rounded-[14px] bg-[#1E1F20] text-[#E3E3E3] flex flex-col justify-between p-4 sm:p-5 shadow-xl"
      }
    >
      {/* Top Bar */}
      <div className="flex items-center justify-between gap-3 mb-3.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <Monitor className="w-[18px] h-[18px] text-[#E3E3E3] shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="text-[14.5px] font-medium tracking-[-0.01em] text-[#E3E3E3]">
            Remote browser
          </span>
          {status === "running" && (
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 text-[10.5px] font-medium border border-emerald-400/25">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" aria-hidden="true" />
              Live · {Math.min(stepNum, maxSteps)}/{maxSteps}
            </span>
          )}
          {status === "paused" && (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 text-[10.5px] font-medium border border-amber-400/25">
              Paused · {Math.min(stepNum, maxSteps)}/{maxSteps}
            </span>
          )}
          {status === "completed" && (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-white/10 text-[#C4C7C5] text-[10.5px] font-medium">
              Completed
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {isActive && (
            <>
              {status === "paused" ? (
                <button
                  type="button"
                  onClick={onResume}
                  disabled={controlBusy || !onResume}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-white/10 hover:bg-white/15 text-[11.5px] font-medium text-[#E3E3E3] transition-colors disabled:opacity-40"
                >
                  <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                  <span>Resume</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={onPause}
                  disabled={controlBusy || !onPause || status === "queued"}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-white/10 hover:bg-white/15 text-[11.5px] font-medium text-[#E3E3E3] transition-colors disabled:opacity-40"
                >
                  <Pause className="w-3 h-3" aria-hidden="true" />
                  <span>Pause</span>
                </button>
              )}
              <button
                type="button"
                onClick={onStop}
                disabled={controlBusy || !onStop}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-red-500/20 hover:bg-red-500/30 text-[11.5px] font-medium text-red-200 transition-colors disabled:opacity-40"
              >
                <Square className="w-2.5 h-2.5 fill-current" aria-hidden="true" />
                <span>Stop</span>
              </button>
            </>
          )}
          {expanded && (
            <button
              type="button"
              onClick={() => setExpanded(false)}
              aria-label="Tutup tampilan penuh remote browser"
              className="w-8 h-8 inline-flex items-center justify-center rounded-full text-[#C4C7C5] hover:text-white hover:bg-white/10 transition-colors ml-1"
            >
              <X className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Centered Rounded Browser Window */}
      <div
        className={`mx-auto w-full flex-1 flex items-center justify-center ${
          expanded ? "max-w-[920px]" : "max-w-[760px]"
        }`}
      >
        <div className="w-full rounded-[14px] overflow-hidden bg-white shadow-[0_20px_60px_rgba(0,0,0,0.55)] border border-white/10 flex flex-col">
          {/* Simulated Browser Tab Strip */}
          <div className="h-8 bg-[#DDE2EA] px-2.5 pt-1.5 flex items-end justify-between select-none">
            <div className="flex items-center gap-1.5 bg-white rounded-t-[8px] px-3 h-full max-w-[260px] text-[11px] text-[#202124] shadow-[0_-1px_3px_rgba(0,0,0,0.06)]">
              <Globe className="w-3 h-3 text-[#3B3E95] shrink-0" strokeWidth={2} aria-hidden="true" />
              <span className="truncate font-medium">{displayTitle}</span>
            </div>
            <div className="flex items-center gap-2.5 pb-1.5 pr-1 text-[11px] text-[#5F6368]" aria-hidden="true">
              <span>—</span>
              <span>□</span>
              <span>×</span>
            </div>
          </div>

          {/* Simulated Browser Address Bar */}
          <div className="h-9 bg-white border-b border-[#E5E7EB] px-2.5 flex items-center gap-2">
            <div className="flex items-center gap-1.5 text-[#5F6368]" aria-hidden="true">
              <ArrowLeft className="w-3.5 h-3.5 opacity-60" />
              <ArrowRight className="w-3.5 h-3.5 opacity-40" />
              <RotateCw className={`w-3.5 h-3.5 ${status === "running" ? "animate-spin text-[#3B3E95]" : "opacity-60"}`} />
            </div>
            <div
              className="flex-1 min-w-0 bg-[#F1F3F4] rounded-full px-3 py-1 flex items-center gap-1.5 text-[11.5px] text-[#3C4043]"
              title={displayUrl || ""}
            >
              <Lock className="w-3 h-3 text-[#5F6368] shrink-0" strokeWidth={2} aria-hidden="true" />
              <span className="truncate">
                {displayUrl ? displayUrl.replace(/^https?:\/\//, "") : "Menyiapkan sesi browser Camoufox..."}
              </span>
            </div>
          </div>

          {/* Viewport Canvas + Carousel & View Live Pill */}
          <div className="relative aspect-[16/10] w-full bg-[#F8FAFC] flex items-center justify-center overflow-hidden">
            {activeFrame ? (
              <img
                src={`data:image/jpeg;base64,${activeFrame.frameB64}`}
                alt={displayTitle}
                className="w-full h-full object-contain bg-white select-none"
              />
            ) : (
              <div className="w-full h-full flex flex-col items-center justify-center p-4 bg-[#F8FAFC]">
                <LiquidWaveSpinner size="md" />
              </div>
            )}

            {/* Left / Right Frame Carousel Arrows */}
            {frames.length > 1 && (
              <>
                <button
                  type="button"
                  onClick={handlePrev}
                  disabled={activeIdx <= 0}
                  aria-label="Frame sebelumnya"
                  className="absolute left-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-[#1E1F20]/75 hover:bg-[#1E1F20]/90 text-white backdrop-blur-sm flex items-center justify-center transition-all disabled:opacity-25 disabled:cursor-not-allowed shadow-md"
                >
                  <ChevronLeft className="w-5 h-5" strokeWidth={2} aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={handleNext}
                  disabled={activeIdx >= latestIdx}
                  aria-label="Frame berikutnya"
                  className="absolute right-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-[#1E1F20]/75 hover:bg-[#1E1F20]/90 text-white backdrop-blur-sm flex items-center justify-center transition-all disabled:opacity-25 disabled:cursor-not-allowed shadow-md"
                >
                  <ChevronRight className="w-5 h-5" strokeWidth={2} aria-hidden="true" />
                </button>
              </>
            )}

            {/* Center Floating "View Live" Pill */}
            {activeFrame && showCenterPill && (
              <button
                type="button"
                onClick={handleViewLive}
                className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#1E1F20]/85 hover:bg-[#1E1F20] text-white text-[13.5px] font-medium backdrop-blur-md shadow-[0_8px_24px_rgba(0,0,0,0.4)] border border-white/10 transition-all"
              >
                <Radio className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
                <span>View Live</span>
              </button>
            )}

            {/* Bottom Pagination Dots */}
            {visibleDotFrames.length > 1 && (
              <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/75 backdrop-blur-sm shadow-sm">
                {visibleDotFrames.map((f, idx) => {
                  const realIdx = dotWindowStart + idx;
                  const isCurrent = realIdx === activeIdx;
                  return (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setSelectedIdx(realIdx === latestIdx ? null : realIdx)}
                      aria-label={`Lihat frame ${realIdx + 1}`}
                      className={`h-1.5 rounded-full transition-all ${
                        isCurrent ? "w-5 bg-[#1E1F20]" : "w-1.5 bg-[#5F6368]/50 hover:bg-[#5F6368]"
                      }`}
                    />
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Bottom Caption */}
      <div className="mt-3.5 text-center text-[12.5px] text-[#9AA0A6] truncate px-2">
        {latestStep ? (
          <span>
            Step {latestStep.step}/{maxSteps} · <span className="text-[#E3E3E3]">{latestStep.action}</span> —{" "}
            {latestStep.detail}
          </span>
        ) : (
          <span>
            Camoufox AI uses a remote browser to search marketplace prices. Change it anytime in Settings.
          </span>
        )}
      </div>
    </div>
  );

  return theaterContent;
}
