"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ExternalLink, Loader2, Sparkles, X } from "lucide-react";
import { api } from "@/lib/api";
import { CoPilotDiffItem, CrawlTraceStep, Project } from "@/lib/types";
import { RaisedButton } from "@/components/ui/raised-button";
import LiquidWaveSpinner from "@/components/ui/spinner-10";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

interface SuggestionItem {
  label: string;
  command: string;
  reason?: string;
}

const FALLBACK_SUGGESTIONS: SuggestionItem[] = [
  {
    label: "Pompa dan valve ke SS316",
    command: "Semua pompa dan valve ke SS316",
  },
  {
    label: "Tambah UV dan Silica Sand Filter",
    command: "Tambahkan modul UV Sterilizer dan Silica Sand Filter",
  },
  {
    label: "Cari sensor turbidity di web",
    command: "Cari sensor turbidity 4-20mA RS485 di web dan masukkan ke BoM",
  },
  {
    label: "Markup material 1,85",
    command: "Ubah markup material ke 1.85",
  },
];

export function CoPilotSidebar({ project, onProjectUpdated }: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [refreshingSuggestions, setRefreshingSuggestions] = useState(false);
  const [suggestions, setSuggestions] = useState<SuggestionItem[]>(FALLBACK_SUGGESTIONS);
  const [suggestionSource, setSuggestionSource] = useState<string>("context");
  const [isScraping, setIsScraping] = useState(false);
  const [lastFeedback, setLastFeedback] = useState<string | null>(null);
  const [lastActions, setLastActions] = useState<string[]>([]);
  const [lastImpact, setLastImpact] = useState<{ before: number; after: number } | null>(null);
  const [lastIsError, setLastIsError] = useState(false);
  const [pendingCmd, setPendingCmd] = useState<string | null>(null);
  const [pendingDiff, setPendingDiff] = useState<CoPilotDiffItem[]>([]);
  const [pendingReasoning, setPendingReasoning] = useState<string | null>(null);
  const [pendingImpact, setPendingImpact] = useState<{ before: number; after: number } | null>(null);
  const [pendingCrawlPlanId, setPendingCrawlPlanId] = useState<string | null>(null);
  const [crawlSteps, setCrawlSteps] = useState<CrawlTraceStep[]>([]);

  const loadSuggestions = useCallback(
    async (refreshAi = false) => {
      if (refreshAi) setRefreshingSuggestions(true);
      try {
        const res = await api.getCopilotSuggestions(project.id, refreshAi);
        if (res.suggestions && res.suggestions.length > 0) {
          setSuggestions(res.suggestions.slice(0, 4));
          setSuggestionSource(res.source || "context");
        }
      } catch {
        // Keep current suggestions on transient error
      } finally {
        if (refreshAi) setRefreshingSuggestions(false);
      }
    },
    [project.id]
  );

  useEffect(() => {
    loadSuggestions(false);
  }, [loadSuggestions, project.bom_items.length, project.markup_material, project.markup_labor]);

  const previewInstruction = async (text: string) => {
    const cmd = text.trim();
    if (!cmd || loading) return;
    const looksLikeScrape = /(webscrape|scrape|crawl|camoufox|cari|carikan|di luar katalog|online|tokopedia)/i.test(cmd);
    setIsScraping(looksLikeScrape);
    setLoading(true);
    setLastIsError(false);
    try {
      const res = await api.runCopilot(project.id, cmd, true);
      setCrawlSteps(res.crawl_steps || []);
      if (res.requires_confirmation && res.diff_items && res.diff_items.length > 0) {
        setPendingCmd(cmd);
        setPendingDiff(res.diff_items);
        setPendingReasoning(res.reasoning ?? null);
        setPendingImpact(
          res.subtotal_before != null && res.subtotal_after != null
            ? { before: res.subtotal_before, after: res.subtotal_after }
            : null
        );
        setPendingCrawlPlanId(res.crawl_plan_id ?? null);
        setLastFeedback(null);
        setLastActions([]);
        setLastImpact(null);
      } else {
        setPendingCmd(null);
        setPendingDiff([]);
        setPendingReasoning(null);
        setPendingImpact(null);
        setPendingCrawlPlanId(null);
        setLastFeedback(res.reply);
        setLastActions(res.actions_applied || []);
        setLastImpact(null);
      }
    } catch (e: unknown) {
      setLastIsError(true);
      setLastActions([]);
      setLastImpact(null);
      setLastFeedback(e instanceof Error ? e.message : "Gagal memeriksa perintah");
    } finally {
      setLoading(false);
      setIsScraping(false);
    }
  };

  const confirmApply = async () => {
    if (!pendingCmd || loading) return;
    setLoading(true);
    setLastIsError(false);
    try {
      const res = await api.runCopilot(project.id, pendingCmd, false, pendingCrawlPlanId || undefined);
      setInput("");
      setPendingCmd(null);
      setPendingDiff([]);
      setPendingReasoning(null);
      setPendingImpact(null);
      setPendingCrawlPlanId(null);
      setCrawlSteps(res.crawl_steps || []);
      setLastFeedback(res.reply);
      setLastActions(res.actions_applied || []);
      setLastImpact(
        res.subtotal_before != null && res.subtotal_after != null
          ? { before: res.subtotal_before, after: res.subtotal_after }
          : null
      );
      onProjectUpdated(res.project, res.reply);
      void loadSuggestions(false);
    } catch (e: unknown) {
      setLastIsError(true);
      setLastActions([]);
      setLastImpact(null);
      setLastFeedback(e instanceof Error ? e.message : "Gagal menerapkan perubahan");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="rounded-[16px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F6F8FB] px-[22px] pt-5 pb-[22px] shadow-[inset_0_1px_0_#ffffff,0_1px_1px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.14)] space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="m-0 text-[16px] font-bold tracking-[-0.01em] text-[#0F172A]">
          Ubah BoM
        </h3>
        <div className="flex items-center gap-2">
          {loading && (
            <span className="text-xs text-[#3B3E95] font-medium inline-flex items-center gap-1.5">
              <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
              <span>Memproses...</span>
            </span>
          )}
          <button
            type="button"
            onClick={() => loadSuggestions(true)}
            disabled={loading || refreshingSuggestions}
            title="Buat saran modifikasi AI baru sesuai kondisi BoM saat ini"
            className="inline-flex items-center gap-1 rounded-full border border-[#D8E1EC] bg-white px-2.5 py-1 text-[11.5px] font-semibold text-[#3B3E95] shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.06)] hover:bg-[#EEF2FF] disabled:opacity-50"
          >
            {refreshingSuggestions ? (
              <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />
            ) : (
              <Sparkles className="w-3 h-3" aria-hidden="true" />
            )}
            <span>{suggestionSource === "ai" ? "Saran AI" : "Segarkan Saran"}</span>
          </button>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          previewInstruction(input);
        }}
        className="flex flex-col sm:flex-row gap-2.5"
      >
        <label htmlFor="copilot-command" className="sr-only">
          Perubahan BoM
        </label>
        <input
          ref={inputRef}
          id="copilot-command"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Tulis perubahan BoM"
          className="flex-1 min-w-0 rounded-[12px] border border-[#D8E1EC] bg-[#F3F6FA] px-3.5 py-2.5 text-[14px] text-[#0F172A] placeholder:text-[#94A3B8] shadow-[inset_0_2px_4px_rgba(15,23,42,0.08),0_1px_0_#ffffff] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] focus-visible:bg-white transition-colors"
        />
        <RaisedButton
          type="submit"
          disabled={loading || !input.trim()}
          aria-label="Preview perubahan BoM"
          className="min-h-[42px] rounded-[12px] px-[18px] text-[13.5px] shrink-0 disabled:text-[#94A3B8] disabled:bg-none disabled:bg-[#F1F5F9] disabled:border-[#E2E8F0] disabled:shadow-[inset_0_1px_0_#ffffff]"
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
          ) : null}
          <span>Lihat perubahan</span>
        </RaisedButton>
      </form>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2" aria-label="Saran perubahan BoM">
        {suggestions.map((s) => (
          <button
            type="button"
            key={`${s.label}-${s.command}`}
            onClick={() => {
              setInput(s.command);
              inputRef.current?.focus();
            }}
            disabled={loading}
            title={s.reason ? `${s.command} (${s.reason})` : s.command}
            className="min-w-0 px-2.5 py-2 rounded-[10px] border border-[#E2E8F0] bg-[#F1F5F9] text-[#475569] text-[13px] font-medium text-center truncate transition-colors hover:bg-[#EEF2FF] hover:text-[#3B3E95] hover:border-[#C7D2FE] active:translate-y-[0.5px] disabled:opacity-50"
          >
            {s.label}
          </button>
        ))}
      </div>

      {loading && isScraping && (
        <div className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC]">
          <LiquidWaveSpinner size="sm" />
        </div>
      )}

      {pendingCmd && pendingDiff.length > 0 && (
        <div className="p-4 rounded-[12px] border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF]/80 space-y-2.5 text-[13px] shadow-[inset_0_1px_0_rgba(255,255,255,0.9)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-[#3B3E95]">
              Pratinjau Perubahan BoM ({pendingDiff.length} item)
            </div>
            {pendingImpact && pendingImpact.before !== pendingImpact.after && (
              <span className="tabular-nums text-[12px] font-semibold text-[#0F172A] bg-white/90 px-2.5 py-0.5 rounded-full border border-[#C7D2FE]">
                Rp {pendingImpact.before.toLocaleString("id-ID")} → Rp{" "}
                {pendingImpact.after.toLocaleString("id-ID")}
              </span>
            )}
          </div>
          {pendingReasoning && (
            <p className="text-[12.5px] text-[#475569] m-0">{pendingReasoning}</p>
          )}
          <ul className="space-y-2 text-[#0F172A]">
            {pendingDiff.map((d, idx) => (
              <li
                key={idx}
                className="rounded-[9px] border border-[#DCE3F5] bg-white/85 px-3 py-2 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[13px] text-[#0F172A]">
                    {d.item_name}
                  </span>
                  {d.source_url && (
                    <a
                      href={d.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#3B3E95] hover:underline"
                    >
                      <span>Sumber Web</span>
                      <ExternalLink className="w-3 h-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
                <div className="tabular-nums text-[12.5px] text-[#64748B] flex flex-wrap items-center gap-1.5">
                  <span className="line-through">{d.old_value}</span>
                  <span aria-hidden="true">→</span>
                  <strong className="text-[#3B3E95] font-semibold">{d.new_value}</strong>
                </div>
              </li>
            ))}
          </ul>
          {crawlSteps.length > 0 && (
            <details className="text-[12px] text-[#475569] bg-white/80 rounded-[8px] p-2 border border-[#CBD5E1]">
              <summary className="cursor-pointer font-semibold text-[#3B3E95]">
                Jejak Camoufox Agent ({crawlSteps.length} langkah)
              </summary>
              <ul className="mt-1.5 space-y-1">
                {crawlSteps.map((st) => (
                  <li key={st.step}>
                    <strong>#{st.step}</strong> {st.action} ({st.status}): {st.detail}
                  </li>
                ))}
              </ul>
            </details>
          )}
          <div className="flex flex-wrap justify-end gap-2 pt-1">
            <RaisedButton
              type="button"
              variant="surface"
              size="sm"
              onClick={() => {
                setPendingCmd(null);
                setPendingDiff([]);
                setPendingReasoning(null);
                setPendingImpact(null);
                setPendingCrawlPlanId(null);
                setCrawlSteps([]);
                setLastIsError(false);
                setLastActions([]);
                setLastImpact(null);
                setLastFeedback("Pratinjau perubahan dibatalkan (tidak disimpan).");
              }}
              className="min-h-[38px] rounded-[10px]"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Batal</span>
            </RaisedButton>
            <RaisedButton
              type="button"
              size="sm"
              onClick={confirmApply}
              disabled={loading}
              className="min-h-[38px] rounded-[10px]"
            >
              <Check className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Terapkan ke BoM</span>
            </RaisedButton>
          </div>
        </div>
      )}

      {lastFeedback && !pendingCmd && (
        <div
          role="status"
          className={`p-3.5 rounded-[12px] border text-[13px] space-y-2 ${
            lastIsError
              ? "border-[#FCA5A5] bg-[#FEF2F2] text-[#B91C1C]"
              : lastActions.length > 0 && lastImpact
                ? "border-[#86EFAC] bg-[#F0FDF4]/85 text-[#0F172A]"
                : "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
          }`}
        >
          {lastActions.length > 0 && lastImpact ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#15803D]">
                  <Check className="w-4 h-4" aria-hidden="true" />
                  <span>Perubahan Diterapkan</span>
                </span>
                {lastImpact.before !== lastImpact.after && (
                  <span className="tabular-nums text-[12px] font-semibold text-[#0F172A] bg-white px-2.5 py-0.5 rounded-full border border-[#BBF7D0]">
                    Rp {lastImpact.before.toLocaleString("id-ID")} → Rp{" "}
                    {lastImpact.after.toLocaleString("id-ID")}
                  </span>
                )}
              </div>
              <ul className="space-y-1 pl-4 list-disc text-[12.5px] text-[#334155] leading-relaxed">
                {lastActions.map((act, idx) => (
                  <li key={idx}>{act}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="m-0 leading-relaxed text-[#334155]">{lastFeedback}</p>
          )}
        </div>
      )}
    </section>
  );
}
