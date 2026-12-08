"use client";

import { useState } from "react";
import { Check, ExternalLink, Loader2, Send, X } from "lucide-react";
import { api } from "@/lib/api";
import { CoPilotDiffItem, CrawlTraceStep, Project } from "@/lib/types";
import LiquidWaveSpinner from "@/components/ui/spinner-10";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

const PRESETS = [
  "Ganti semua pompa dan valve ke SS316",
  "Tambahkan modul UV Sterilizer dan Silica Sand Filter",
  "Cari di web inline turbidity sensor 4-20mA RS485 di luar katalog dan masukkan ke BoM",
  "Ubah markup material ke 1.85",
];

export function CoPilotSidebar({ project, onProjectUpdated }: Props) {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [isScraping, setIsScraping] = useState(false);
  const [lastFeedback, setLastFeedback] = useState<string | null>(null);
  const [pendingCmd, setPendingCmd] = useState<string | null>(null);
  const [pendingDiff, setPendingDiff] = useState<CoPilotDiffItem[]>([]);
  const [pendingCrawlPlanId, setPendingCrawlPlanId] = useState<string | null>(null);
  const [crawlSteps, setCrawlSteps] = useState<CrawlTraceStep[]>([]);

  const previewInstruction = async (text: string) => {
    const cmd = text.trim();
    if (!cmd || loading) return;
    const looksLikeScrape = /(webscrape|scrape|crawl|camoufox|cari|carikan|di luar katalog|online|tokopedia)/i.test(cmd);
    setInput("");
    setIsScraping(looksLikeScrape);
    setLoading(true);
    try {
      const res = await api.runCopilot(project.id, cmd, true);
      setCrawlSteps(res.crawl_steps || []);
      if (res.requires_confirmation && res.diff_items && res.diff_items.length > 0) {
        setPendingCmd(cmd);
        setPendingDiff(res.diff_items);
        setPendingCrawlPlanId(res.crawl_plan_id ?? null);
        setLastFeedback(res.reply);
      } else {
        setPendingCmd(null);
        setPendingDiff([]);
        setPendingCrawlPlanId(null);
        setLastFeedback(res.reply);
      }
    } catch (e: unknown) {
      setLastFeedback(e instanceof Error ? e.message : "Gagal memeriksa perintah");
    } finally {
      setLoading(false);
      setIsScraping(false);
    }
  };

  const confirmApply = async () => {
    if (!pendingCmd || loading) return;
    setLoading(true);
    try {
      const res = await api.runCopilot(project.id, pendingCmd, false, pendingCrawlPlanId || undefined);
      setPendingCmd(null);
      setPendingDiff([]);
      setPendingCrawlPlanId(null);
      setCrawlSteps(res.crawl_steps || []);
      setLastFeedback(res.reply);
      onProjectUpdated(res.project, res.reply);
    } catch (e: unknown) {
      setLastFeedback(e instanceof Error ? e.message : "Gagal menerapkan perubahan");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="tiwa-card space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="tiwa-card-title">Modifikasi Cepat BoM</h3>
        {loading && (
          <span className="text-xs text-[#3B3E95] font-medium inline-flex items-center gap-1.5">
            <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
            <span>Memproses...</span>
          </span>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5">
        {PRESETS.map((p) => (
          <button
            type="button"
            key={p}
            onClick={() => previewInstruction(p)}
            disabled={loading}
            className="text-[12px] px-3 py-1.5 rounded-full bg-[#F1F5F9] text-[#475569] hover:bg-[#EEF2FF] hover:text-[#3B3E95] font-medium transition-colors disabled:opacity-50"
          >
            {p}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          previewInstruction(input);
        }}
        className="flex flex-col sm:flex-row gap-2"
      >
        <label htmlFor="copilot-command" className="sr-only">
          Perintah modifikasi BoM
        </label>
        <input
          id="copilot-command"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Contoh: Ganti HPP ke SS316"
          className="tiwa-input flex-1"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          aria-label="Preview perubahan Co-Pilot"
          className="tiwa-primary-btn min-h-[40px] shrink-0"
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          )}
          <span>Pratinjau Diff</span>
        </button>
      </form>

      {loading && isScraping && (
        <div className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC]">
          <LiquidWaveSpinner size="sm" />
        </div>
      )}

      {pendingCmd && pendingDiff.length > 0 && (
        <div className="p-4 rounded-[8px] border border-[#CBD5E1] bg-[#EEF2FF]/60 space-y-2.5 text-[13px]">
          <div className="font-semibold text-[#3B3E95]">
            Konfirmasi Perubahan BoM ({pendingDiff.length} item)
          </div>
          <ul className="space-y-1 text-[#0F172A]">
            {pendingDiff.map((d, idx) => (
              <li
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-1.5"
              >
                <div className="min-w-0">
                  <span className="font-medium block">{d.item_name}</span>
                  {d.source_url && (
                    <a
                      href={d.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11.5px] text-[#3B3E95] hover:underline"
                    >
                      <span>Sumber Web Camoufox</span>
                      <ExternalLink className="w-3 h-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
                <span className="mono-num text-[12px] text-[#475569]">
                  {d.old_value} -&gt; <strong className="text-[#0F172A]">{d.new_value}</strong>
                </span>
              </li>
            ))}
          </ul>
          {crawlSteps.length > 0 && (
            <details className="text-[12px] text-[#475569] bg-white/80 rounded-[6px] p-2 border border-[#CBD5E1]">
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
            <button
              type="button"
              onClick={() => {
                setPendingCmd(null);
                setPendingDiff([]);
                setPendingCrawlPlanId(null);
                setCrawlSteps([]);
              }}
              className="tiwa-secondary-btn min-h-[36px]"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Batal</span>
            </button>
            <button
              type="button"
              onClick={confirmApply}
              disabled={loading}
              className="tiwa-primary-btn min-h-[36px]"
            >
              <Check className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Terapkan ke BoM</span>
            </button>
          </div>
        </div>
      )}

      {lastFeedback && !pendingCmd && (
        <div
          role="status"
          className="p-3 rounded-[8px] bg-[#F1F5F9] text-[12.5px] text-[#0F172A] font-medium"
        >
          {lastFeedback}
        </div>
      )}
    </section>
  );
}
