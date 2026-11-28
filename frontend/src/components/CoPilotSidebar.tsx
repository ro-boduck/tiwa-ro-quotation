"use client";

import { useState } from "react";
import { Check, Loader2, Send, X } from "lucide-react";
import { api } from "@/lib/api";
import { CoPilotDiffItem, Project } from "@/lib/types";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

const PRESETS = [
  "Ganti semua pompa dan valve ke SS316",
  "Tambahkan modul UV Sterilizer dan Silica Sand Filter",
  "Aktifkan Sistem Distribusi",
  "Ubah markup material ke 1.85",
];

export function CoPilotSidebar({ project, onProjectUpdated }: Props) {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [lastFeedback, setLastFeedback] = useState<string | null>(null);
  const [pendingCmd, setPendingCmd] = useState<string | null>(null);
  const [pendingDiff, setPendingDiff] = useState<CoPilotDiffItem[]>([]);

  const previewInstruction = async (text: string) => {
    const cmd = text.trim();
    if (!cmd || loading) return;
    setInput("");
    setLoading(true);
    try {
      const res = await api.runCopilot(project.id, cmd, true);
      if (res.requires_confirmation && res.diff_items && res.diff_items.length > 0) {
        setPendingCmd(cmd);
        setPendingDiff(res.diff_items);
        setLastFeedback(res.reply);
      } else {
        setPendingCmd(null);
        setPendingDiff([]);
        setLastFeedback(res.reply);
      }
    } catch (e: unknown) {
      setLastFeedback(e instanceof Error ? e.message : "Gagal memeriksa perintah");
    } finally {
      setLoading(false);
    }
  };

  const confirmApply = async () => {
    if (!pendingCmd || loading) return;
    setLoading(true);
    try {
      const res = await api.runCopilot(project.id, pendingCmd, false);
      setPendingCmd(null);
      setPendingDiff([]);
      setLastFeedback(res.reply);
      onProjectUpdated(res.project, res.reply);
    } catch (e: unknown) {
      setLastFeedback(e instanceof Error ? e.message : "Gagal menerapkan perubahan");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="border-t-2 border-tiwa-brand pt-5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-bold text-sm text-tiwa-stage">Modifikasi Cepat BoM</h3>
        {loading && (
          <span className="text-xs text-tiwa-brand font-bold inline-flex items-center gap-1.5">
            <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
            <span>Memproses...</span>
          </span>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {PRESETS.map((p) => (
          <button
            type="button"
            key={p}
            onClick={() => previewInstruction(p)}
            disabled={loading}
            className="text-xs px-3.5 min-h-10 bg-white hover:bg-tiwa-brand text-tiwa-brand hover:text-white border border-tiwa-brand rounded-[90px] font-normal transition-colors disabled:opacity-50"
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
          className="flex-1 px-3.5 min-h-11 border border-slate-300 rounded-lg text-xs text-tiwa-stage bg-white"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          aria-label="Preview perubahan Co-Pilot"
          className="px-5 min-h-11 bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border-2 border-tiwa-brand rounded-[90px] text-sm font-normal inline-flex items-center justify-center gap-1.5 transition-colors disabled:opacity-40"
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          )}
          <span>Pratinjau Diff</span>
        </button>
      </form>

      {pendingCmd && pendingDiff.length > 0 && (
        <div className="p-4 border-2 border-tiwa-brand bg-tiwa-surface space-y-2.5 text-xs">
          <div className="font-bold text-tiwa-brand">
            Konfirmasi Perubahan BoM ({pendingDiff.length} item)
          </div>
          <ul className="space-y-1 text-tiwa-stage">
            {pendingDiff.map((d, idx) => (
              <li key={idx} className="flex flex-wrap items-center justify-between gap-2 border-b border-tiwa-border/60 pb-1">
                <span className="font-semibold">{d.item_name}</span>
                <span className="font-mono text-[11px] tabular-nums">
                  {d.old_value} ke <strong>{d.new_value}</strong>
                </span>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={() => {
                setPendingCmd(null);
                setPendingDiff([]);
              }}
              className="px-3.5 min-h-9 bg-white border border-slate-400 text-tiwa-stage rounded-[90px] inline-flex items-center gap-1"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Batal</span>
            </button>
            <button
              type="button"
              onClick={confirmApply}
              disabled={loading}
              className="px-4 min-h-9 bg-tiwa-brand text-white border border-tiwa-brand rounded-[90px] font-bold inline-flex items-center gap-1"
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
          className="p-3 border border-tiwa-brand bg-tiwa-surface text-xs text-tiwa-stage font-medium animate-flash-confirm"
        >
          {lastFeedback}
        </div>
      )}
    </section>
  );
}
