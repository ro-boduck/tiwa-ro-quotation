"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, KeyRound, Loader2, Save } from "lucide-react";
import { api } from "@/lib/api";
import { SettingsData } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [llmProvider, setLlmProvider] = useState("gemini");
  const [geminiModel, setGeminiModel] = useState("gemini-3.5-flash-lite");
  const [geminiDecisionModel, setGeminiDecisionModel] = useState("gemini-decision-1");
  const [geminiKey, setGeminiKey] = useState("__KEEP__");
  const [openaiKey, setOpenaiKey] = useState("__KEEP__");
  const [serperKey, setSerperKey] = useState("__KEEP__");
  const [markupMat, setMarkupMat] = useState(1.8);
  const [markupLab, setMarkupLab] = useState(2.0);
  const [requireApproval, setRequireApproval] = useState(false);
  const [thresholdIdr, setThresholdIdr] = useState(1500000000);
  const [quoteValidityDays, setQuoteValidityDays] = useState(30);
  const [minMarginPct, setMinMarginPct] = useState(25);
  const [allowExternalPii, setAllowExternalPii] = useState(false);
  const [savedMsg, setSavedMsg] = useState(false);

  const loadSettings = () => {
    setLoading(true);
    setError(null);
    api
      .getSettings()
      .then((s) => {
        setSettings(s);
        setLlmProvider(s.llm_provider);
        setGeminiModel(s.gemini_model || "gemini-3.5-flash-lite");
        setGeminiDecisionModel(s.gemini_decision_model || "gemini-decision-1");
        setMarkupMat(s.default_markup_material);
        setMarkupLab(s.default_markup_labor);
        setRequireApproval(s.require_director_approval);
        setThresholdIdr(s.approval_threshold_idr);
        setQuoteValidityDays(s.quote_validity_days ?? 30);
        setMinMarginPct(s.min_gross_margin_pct ?? 25);
        setAllowExternalPii(Boolean(s.allow_external_llm_client_pii));
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Gagal memuat pengaturan"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadSettings();
    const onAuthChanged = () => loadSettings();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateSettings({
        llm_provider: llmProvider,
        gemini_model: geminiModel,
        gemini_decision_model: geminiDecisionModel,
        gemini_api_key: geminiKey,
        openai_api_key: openaiKey,
        serper_api_key: serperKey,
        default_markup_material: markupMat,
        default_markup_labor: markupLab,
        require_director_approval: requireApproval,
        approval_threshold_idr: thresholdIdr,
        quote_validity_days: quoteValidityDays,
        min_gross_margin_pct: minMarginPct,
        allow_external_llm_client_pii: allowExternalPii,
      });
      setSettings(updated);
      setGeminiKey("__KEEP__");
      setOpenaiKey("__KEEP__");
      setSerperKey("__KEEP__");
      setSavedMsg(true);
      setTimeout(() => setSavedMsg(false), 3500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal menyimpan konfigurasi");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] py-16">
        <div className="border-t-2 border-tiwa-brand py-12 flex items-center gap-2.5 text-sm text-tiwa-stage">
          <Loader2 className="w-5 h-5 animate-spin text-tiwa-brand" aria-hidden="true" />
          <span>Memuat konfigurasi API dan parameter markup...</span>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={handleSave}>
      {/* Band 1: Midnight Indigo Stage Header */}
      <section className="bg-tiwa-stage text-white py-12 sm:py-16">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] space-y-3">
          <h1 className="yuga-statement-inner text-white max-w-4xl">
            API &amp; KONFIGURASI SISTEM
          </h1>
          <p className="text-sm sm:text-base text-tiwa-mutedDark max-w-2xl">
            Atur kredensial Google AI Studio, Serper Tokopedia Search, serta parameter markup &amp; gerbang persetujuan Direktur.
          </p>
        </div>
      </section>

      {/* Band 2: Exhibition White Settings Panels */}
      <section className="bg-white text-tiwa-stage py-10 sm:py-14">
        <div className="max-w-[1035px] mx-auto px-4 sm:px-[30px] space-y-10">
          {error && (
            <div role="alert" className="p-4 bg-red-50 border-2 border-red-700 text-xs sm:text-sm text-red-950 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          <div className="border-t-2 border-tiwa-brand pt-6 space-y-4 text-sm">
            <h2 className="font-bold text-tiwa-brand text-lg">
              Kredensial AI &amp; Pencarian Harga
            </h2>

            <div>
              <label htmlFor="llm-prov" className="block text-xs font-bold text-tiwa-stage mb-1">
                Provider LLM Utama
              </label>
              <select
                id="llm-prov"
                value={llmProvider}
                onChange={(e) => setLlmProvider(e.target.value)}
                className="w-full px-3 min-h-[44px] border border-slate-300 rounded-lg bg-white"
              >
                <option value="gemini">Google AI Studio (Gemini 3.5 Flash Lite + Gemini Decision 1)</option>
                <option value="openai">OpenAI (gpt-4o)</option>
              </select>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="gem-model" className="block text-xs font-bold text-tiwa-stage mb-1">
                  Model Multimodal &amp; Narasi
                </label>
                <input
                  id="gem-model"
                  type="text"
                  value={geminiModel}
                  onChange={(e) => setGeminiModel(e.target.value)}
                  className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg bg-tiwa-surface font-mono text-xs"
                />
              </div>
              <div>
                <label htmlFor="gem-dec-model" className="block text-xs font-bold text-tiwa-stage mb-1">
                  Model Decision Engine
                </label>
                <input
                  id="gem-dec-model"
                  type="text"
                  value={geminiDecisionModel}
                  onChange={(e) => setGeminiDecisionModel(e.target.value)}
                  className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg bg-tiwa-surface font-mono text-xs"
                />
              </div>
            </div>

            <div>
              <label htmlFor="gem-key" className="block text-xs font-bold text-tiwa-stage mb-1">
                Gemini API Key{" "}
                {settings?.has_gemini_api_key && (
                  <span className="font-mono text-tiwa-mutedLight">
                    (Tersimpan: {settings.gemini_api_key_masked})
                  </span>
                )}
              </label>
              <input
                id="gem-key"
                type="password"
                value={geminiKey === "__KEEP__" ? "" : geminiKey}
                onChange={(e) => setGeminiKey(e.target.value || "__KEEP__")}
                placeholder={settings?.has_gemini_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan AIza... atau AQ..."}
                className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg"
              />
            </div>

            <div>
              <label htmlFor="oai-key" className="block text-xs font-bold text-tiwa-stage mb-1">
                OpenAI API Key{" "}
                {settings?.has_openai_api_key && (
                  <span className="font-mono text-tiwa-mutedLight">
                    (Tersimpan: {settings.openai_api_key_masked})
                  </span>
                )}
              </label>
              <input
                id="oai-key"
                type="password"
                value={openaiKey === "__KEEP__" ? "" : openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value || "__KEEP__")}
                placeholder={settings?.has_openai_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan sk-..."}
                className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg"
              />
            </div>

            <div>
              <label htmlFor="serp-key" className="block text-xs font-bold text-tiwa-stage mb-1">
                Serper.dev Search API Key{" "}
                {settings?.has_serper_api_key && (
                  <span className="font-mono text-tiwa-mutedLight">
                    (Tersimpan: {settings.serper_api_key_masked})
                  </span>
                )}
              </label>
              <input
                id="serp-key"
                type="password"
                value={serperKey === "__KEEP__" ? "" : serperKey}
                onChange={(e) => setSerperKey(e.target.value || "__KEEP__")}
                placeholder={settings?.has_serper_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan Serper API Key untuk live Tokopedia search"}
                className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg"
              />
            </div>
          </div>

          <div className="border-t-2 border-tiwa-brand pt-6 space-y-4 text-sm">
            <h2 className="font-bold text-tiwa-brand text-lg">
              Default Markup &amp; Gerbang Persetujuan Direktur
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="def-mat" className="block text-xs font-bold text-tiwa-stage mb-1">Default Markup Material</label>
                <input id="def-mat" type="number" step="0.05" value={markupMat} onChange={(e) => setMarkupMat(Number(e.target.value || 1.8))} className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="def-lab" className="block text-xs font-bold text-tiwa-stage mb-1">Default Markup Tenaga Kerja</label>
                <input id="def-lab" type="number" step="0.05" value={markupLab} onChange={(e) => setMarkupLab(Number(e.target.value || 2.0))} className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg tabular-nums" />
              </div>
            </div>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2">
              <label className="flex items-center gap-2 text-xs font-medium text-tiwa-stage">
                <input type="checkbox" checked={requireApproval} onChange={(e) => setRequireApproval(e.target.checked)} className="w-4 h-4 accent-[#393691]" />
                <span>Wajibkan Persetujuan Direktur di atas nilai proyek (Rp)</span>
              </label>
              <input aria-label="Ambang batas persetujuan Direktur dalam Rupiah" type="number" value={thresholdIdr} onChange={(e) => setThresholdIdr(Number(e.target.value || 0))} className="w-full sm:w-52 px-3 min-h-[42px] border border-slate-300 rounded-lg text-xs tabular-nums" />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
              <div>
                <label htmlFor="valid-days" className="block text-xs font-bold text-tiwa-stage mb-1">Masa Berlaku Penawaran (Hari)</label>
                <input id="valid-days" type="number" min={1} max={180} value={quoteValidityDays} onChange={(e) => setQuoteValidityDays(Number(e.target.value || 30))} className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="min-margin" className="block text-xs font-bold text-tiwa-stage mb-1">Minimum Gross Margin (%)</label>
                <input id="min-margin" type="number" step="0.5" min={0} max={90} value={minMarginPct} onChange={(e) => setMinMarginPct(Number(e.target.value || 25))} className="w-full px-3 min-h-[42px] border border-slate-300 rounded-lg tabular-nums" />
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs font-medium text-tiwa-stage pt-1">
              <input type="checkbox" checked={allowExternalPii} onChange={(e) => setAllowExternalPii(e.target.checked)} className="w-4 h-4 accent-[#393691]" />
              <span>Izinkan pengiriman identitas klien (PII) ke provider LLM eksternal (nonaktifkan untuk anonimisasi)</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
            {savedMsg && (
              <span
                role="status"
                className="text-xs font-bold text-tiwa-brand bg-white border-2 border-tiwa-brand px-3.5 py-2.5 flex items-center gap-1.5 animate-flash-confirm"
              >
                <CheckCircle2 className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
                <span>Konfigurasi tersimpan</span>
              </span>
            )}
            <button type="submit" disabled={saving} className="yuga-pill gap-2">
              {saving ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Save className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>Simpan Konfigurasi</span>
            </button>
          </div>
        </div>
      </section>
    </form>
  );
}
