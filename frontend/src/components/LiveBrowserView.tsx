"use client";

import { useEffect, useRef } from "react";
import { Globe, Pause, Play, Square } from "lucide-react";
import { CrawlSessionStatus, CrawlTraceStep } from "@/lib/types";
import LiquidWaveSpinner from "@/components/ui/spinner-10";

interface LiveBrowserViewProps {
  status: CrawlSessionStatus | string;
  currentUrl: string | null;
  pageTitle: string | null;
  stepNum: number;
  maxSteps: number;
  frameB64: string | null;
  steps: CrawlTraceStep[];
  onPause?: () => void;
  onResume?: () => void;
  onStop?: () => void;
  controlBusy?: boolean;
}

const STATUS_BADGE: Record<string, { label: string; cls: string; pulse?: boolean }> = {
  queued: { label: "ANTRIAN", cls: "bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]" },
  running: { label: "LIVE", cls: "bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]", pulse: true },
  paused: { label: "JEDA", cls: "bg-[#FEF3C7] text-[#B45309] border-[#FCD34D]" },
  completed: { label: "SELESAI", cls: "bg-[#EEF2FF] text-[#3B3E95] border-[#C7D2FE]" },
  stopped: { label: "DIHENTIKAN", cls: "bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]" },
  error: { label: "ERROR", cls: "bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]" },
};

export function LiveBrowserView({
  status,
  currentUrl,
  pageTitle,
  stepNum,
  maxSteps,
  frameB64,
  steps,
  onPause,
  onResume,
  onStop,
  controlBusy = false,
}: LiveBrowserViewProps) {
  const timelineEndRef = useRef<HTMLDivElement | null>(null);
  const badge = STATUS_BADGE[status] || STATUS_BADGE.running;
  const isActive = status === "queued" || status === "running" || status === "paused";

  useEffect(() => {
    timelineEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [steps.length]);

  return (
    <div className="rounded-[10px] border border-[#CBD5E1] bg-white overflow-hidden shadow-sm">
      {/* Browser Chrome Header */}
      <div className="px-3 py-2 bg-[#F8FAFC] border-b border-[#E2E8F0] flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10.5px] font-semibold border ${badge.cls}`}
        >
          {badge.pulse && (
            <span className="w-1.5 h-1.5 rounded-full bg-[#16A34A] animate-pulse" aria-hidden="true" />
          )}
          <span>{badge.label}</span>
        </span>

        <div
          className="flex-1 min-w-[180px] flex items-center gap-2 px-2.5 py-1 rounded-[6px] bg-white border border-[#E2E8F0] text-[11.5px] text-[#475569]"
          title={pageTitle ? `${pageTitle} — ${currentUrl || ""}` : currentUrl || ""}
        >
          <Globe className="w-3.5 h-3.5 text-[#64748B] shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="truncate font-mono text-[11px] text-[#0F172A]">
            {currentUrl || "Menyiapkan sesi browser Camoufox..."}
          </span>
        </div>

        <span className="mono-num text-[11.5px] font-semibold text-[#3B3E95] px-2 py-0.5 rounded bg-[#EEF2FF]">
          Langkah {Math.min(stepNum, maxSteps)}/{maxSteps}
        </span>

        {isActive && (
          <div className="flex items-center gap-1.5">
            {status === "paused" ? (
              <button
                type="button"
                onClick={onResume}
                disabled={controlBusy || !onResume}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[6px] border border-[#CBD5E1] bg-white hover:bg-[#F1F5F9] text-[11.5px] font-semibold text-[#0F172A] disabled:opacity-50"
              >
                <Play className="w-3 h-3 text-[#15803D]" strokeWidth={2} aria-hidden="true" />
                <span>Lanjut</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onPause}
                disabled={controlBusy || !onPause || status === "queued"}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[6px] border border-[#CBD5E1] bg-white hover:bg-[#F1F5F9] text-[11.5px] font-semibold text-[#0F172A] disabled:opacity-50"
              >
                <Pause className="w-3 h-3 text-[#B45309]" strokeWidth={2} aria-hidden="true" />
                <span>Jeda</span>
              </button>
            )}
            <button
              type="button"
              onClick={onStop}
              disabled={controlBusy || !onStop}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[6px] border border-[#FCA5A5] bg-[#FEF2F2] hover:bg-[#FEE2E2] text-[11.5px] font-semibold text-[#B91C1C] disabled:opacity-50"
            >
              <Square className="w-3 h-3 fill-current" aria-hidden="true" />
              <span>Stop</span>
            </button>
          </div>
        )}
      </div>

      {/* Viewport Pane */}
      <div className="relative aspect-video w-full bg-[#0F172A] flex items-center justify-center overflow-hidden">
        {frameB64 ? (
          <img
            src={`data:image/jpeg;base64,${frameB64}`}
            alt={pageTitle ? `Live view: ${pageTitle}` : "Live browser session Camoufox"}
            className="w-full h-full object-contain bg-white"
          />
        ) : (
          <div className="w-full h-full bg-[#F8FAFC] flex flex-col items-center justify-center p-4">
            <LiquidWaveSpinner size="md" />
          </div>
        )}
      </div>

      {/* Live Step Timeline */}
      {steps.length > 0 && (
        <div className="border-t border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 max-h-32 overflow-y-auto space-y-1 text-[11.5px]">
          {steps.map((st) => (
            <div key={`${st.step}-${st.action}`} className="flex flex-wrap items-baseline gap-1.5 text-[#475569]">
              <span className="mono-num font-semibold text-[#3B3E95]">#{st.step}</span>
              <span className="font-semibold text-[#0F172A]">{st.action}</span>
              {st.target && (
                <span className="truncate max-w-[240px] text-[#64748B]">({st.target})</span>
              )}
              <span
                className={`px-1.5 py-0.2 rounded text-[10px] font-semibold ${
                  st.status === "OK" || st.status === "DONE"
                    ? "bg-[#DCFCE7] text-[#15803D]"
                    : st.status === "BLOCKED_BY_ANTIBOT"
                      ? "bg-[#FEF3C7] text-[#B45309]"
                      : "bg-[#FEE2E2] text-[#B91C1C]"
                }`}
              >
                {st.status}
              </span>
              <span className="text-[#475569]">{st.detail}</span>
            </div>
          ))}
          <div ref={timelineEndRef} />
        </div>
      )}
    </div>
  );
}
