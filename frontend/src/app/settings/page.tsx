"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, LockKeyhole, Save } from "lucide-react";
import { useWorkspaceShell, WorkspaceTopbar } from "@/components/AppShell";
import { api } from "@/lib/api";
import { SettingsData } from "@/lib/types";

export default function SettingsPage() {
  const { user, authReady, openLoginModal } = useWorkspaceShell();
  const isDeveloper = user?.role === "DEVELOPER";
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [llmProvider, setLlmProvider] = useState("openrouter");
  const [geminiModel, setGeminiModel] = useState("gemini-3.5-flash-lite");
  const [geminiDecisionModel, setGeminiDecisionModel] = useState("gemini-decision-1");
  const [geminiKey, setGeminiKey] = useState("__KEEP__");
  const [openaiKey, setOpenaiKey] = useState("__KEEP__");
  const [serperKey, setSerperKey] = useState("__KEEP__");
  const [openrouterKey, setOpenrouterKey] = useState("__KEEP__");
  const [ragMainModel, setRagMainModel] = useState("deepseek/deepseek-v4.1-flash");
  const [quotationLlmModel, setQuotationLlmModel] = useState("deepseek/deepseek-v4.1-flash");
  const [deepseekReasoningEffort, setDeepseekReasoningEffort] = useState("high");
  const [ragDeciderModel, setRagDeciderModel] = useState("perplexity/pplx-decider-v1.3:free");
  const [ragEmbedModel, setRagEmbedModel] = useState("gemini-embedding-2");
  const [ragEnableReranker, setRagEnableReranker] = useState(false);
  const [markupMat, setMarkupMat] = useState(1.8);
  const [markupLab, setMarkupLab] = useState(2.0);
  const [requireApproval, setRequireApproval] = useState(false);
  const [thresholdIdr, setThresholdIdr] = useState(1500000000);
  const [quoteValidityDays, setQuoteValidityDays] = useState(30);
  const [minMarginPct, setMinMarginPct] = useState(25);
  const [allowExternalPii, setAllowExternalPii] = useState(false);
  const [camoufoxEnabled, setCamoufoxEnabled] = useState(true);
  const [camoufoxMaxSteps, setCamoufoxMaxSteps] = useState(6);
  const [camoufoxTimeout, setCamoufoxTimeout] = useState(75);
  const [camoufoxBlockImages, setCamoufoxBlockImages] = useState(true);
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
        setRagMainModel(s.rag_main_model || "deepseek/deepseek-v4.1-flash");
        setQuotationLlmModel(s.quotation_llm_model || "deepseek/deepseek-v4.1-flash");
        setDeepseekReasoningEffort(s.deepseek_reasoning_effort || "high");
        setRagDeciderModel(s.rag_decider_model || "perplexity/pplx-decider-v1.3:free");
        setRagEmbedModel(s.rag_embed_model || "gemini-embedding-2");
        setRagEnableReranker(Boolean(s.rag_enable_reranker));
        setMarkupMat(s.default_markup_material);
        setMarkupLab(s.default_markup_labor);
        setRequireApproval(s.require_director_approval);
        setThresholdIdr(s.approval_threshold_idr);
        setQuoteValidityDays(s.quote_validity_days ?? 30);
        setMinMarginPct(s.min_gross_margin_pct ?? 25);
        setAllowExternalPii(Boolean(s.allow_external_llm_client_pii));
        setCamoufoxEnabled(s.camoufox_enabled ?? true);
        setCamoufoxMaxSteps(s.camoufox_max_steps ?? 6);
        setCamoufoxTimeout(s.camoufox_timeout_seconds ?? 75);
        setCamoufoxBlockImages(s.camoufox_block_images ?? true);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Gagal memuat pengaturan"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!authReady) return;
    if (!isDeveloper) {
      setSettings(null);
      setLoading(false);
      return;
    }
    loadSettings();
  }, [authReady, isDeveloper]);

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
        openrouter_api_key: openrouterKey,
        rag_main_model: ragMainModel,
        quotation_llm_model: quotationLlmModel,
        deepseek_reasoning_effort: deepseekReasoningEffort,
        rag_decider_model: ragDeciderModel,
        rag_embed_model: ragEmbedModel,
        rag_enable_reranker: ragEnableReranker,
        default_markup_material: markupMat,
        default_markup_labor: markupLab,
        require_director_approval: requireApproval,
        approval_threshold_idr: thresholdIdr,
        quote_validity_days: quoteValidityDays,
        min_gross_margin_pct: minMarginPct,
        allow_external_llm_client_pii: allowExternalPii,
        camoufox_enabled: camoufoxEnabled,
        camoufox_max_steps: camoufoxMaxSteps,
        camoufox_timeout_seconds: camoufoxTimeout,
        camoufox_block_images: camoufoxBlockImages,
      });
      setSettings(updated);
      setGeminiKey("__KEEP__");
      setOpenaiKey("__KEEP__");
      setSerperKey("__KEEP__");
      setOpenrouterKey("__KEEP__");
      setSavedMsg(true);
      setTimeout(() => setSavedMsg(false), 3500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal menyimpan konfigurasi");
    } finally {
      setSaving(false);
    }
  };

  if (!authReady) {
    return (
      <>
        <WorkspaceTopbar title="API & Konfigurasi Sistem" />
        <div className="max-w-[960px] mx-auto px-5 md:px-8 pt-6 pb-12">
          <div className="tiwa-card flex items-center gap-2.5 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Memverifikasi hak akses...</span>
          </div>
        </div>
      </>
    );
  }

  if (!isDeveloper) {
    return (
      <>
        <WorkspaceTopbar title="Akses Terbatas" />
        <div className="max-w-[640px] mx-auto px-5 md:px-8 pt-10 pb-12">
          <section className="tiwa-card space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-[10px] bg-[#FEF2F2] text-[#B91C1C] inline-flex items-center justify-center shrink-0">
                <LockKeyhole className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <h2 className="text-[16px] font-semibold text-[#0F172A]">
                  Halaman Khusus Akun Developer
                </h2>
                <p className="text-[13.5px] text-[#475569] leading-relaxed">
                  Menu API &amp; Konfigurasi disembunyikan dan dibatasi hanya untuk akun dengan role Developer.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2.5 pt-2">
              <Link href="/" className="tiwa-secondary-btn">
                Kembali ke Daftar Proyek
              </Link>
              <button type="button" onClick={openLoginModal} className="tiwa-primary-btn">
                {user ? "Ganti ke Akun Developer" : "Login Akun Developer"}
              </button>
            </div>
          </section>
        </div>
      </>
    );
  }

  return (
    <form onSubmit={handleSave}>
      <WorkspaceTopbar
        title="API & Konfigurasi Sistem"
        right={
          <div className="flex items-center gap-2.5">
            {savedMsg && (
              <span role="status" className="status-pill is-approved">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
                <span>Tersimpan</span>
              </span>
            )}
            <button type="submit" disabled={saving || loading} className="tiwa-primary-btn min-h-[38px]">
              {saving ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Save className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>Simpan Konfigurasi</span>
            </button>
          </div>
        }
      />

      <div className="max-w-[960px] mx-auto px-5 md:px-8 pt-6 pb-12 space-y-5">
        {loading ? (
          <div className="tiwa-card flex items-center gap-2.5 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Memuat konfigurasi API dan parameter markup...</span>
          </div>
        ) : (
          <>
            {error && (
              <div
                role="alert"
                className="p-4 rounded-[12px] bg-[#FEE2E2] border border-[#FECACA] text-[13px] text-[#B91C1C] flex items-center gap-2"
              >
                <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            {/* Card 1: AI & Search Keys */}
            <section className="tiwa-card space-y-5">
              <div className="tiwa-card-head">
                <h2 className="tiwa-card-title">Kredensial AI &amp; Pencarian Harga</h2>
                <span className="text-[12.5px] text-[#64748B]">Google AI Studio, OpenRouter &amp; Serper.dev</span>
              </div>

              <div className="space-y-4">
                <div>
                  <label htmlFor="llm-prov" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Provider LLM Utama
                  </label>
                  <select
                    id="llm-prov"
                    value={llmProvider}
                    onChange={(e) => setLlmProvider(e.target.value)}
                    className="tiwa-input"
                  >
                    <option value="openrouter">OpenRouter (DeepSeek V4.1 · Thinking High)</option>
                    <option value="gemini">Google AI Studio (Gemini 3.5 Flash Lite + Gemini Decision 1)</option>
                    <option value="openai">OpenAI (gpt-4o)</option>
                  </select>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="gem-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                      Model Multimodal &amp; Narasi
                    </label>
                    <input
                      id="gem-model"
                      type="text"
                      value={geminiModel}
                      onChange={(e) => setGeminiModel(e.target.value)}
                      className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                    />
                  </div>
                  <div>
                    <label htmlFor="gem-dec-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                      Model Decision Engine
                    </label>
                    <input
                      id="gem-dec-model"
                      type="text"
                      value={geminiDecisionModel}
                      onChange={(e) => setGeminiDecisionModel(e.target.value)}
                      className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="gem-key" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Gemini API Key
                  </label>
                  <input
                    id="gem-key"
                    type="password"
                    value={geminiKey === "__KEEP__" ? "" : geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value || "__KEEP__")}
                    placeholder={settings?.has_gemini_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan AIza... atau AQ..."}
                    className="tiwa-input"
                  />
                </div>

                <div>
                  <label htmlFor="oai-key" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    OpenAI API Key
                  </label>
                  <input
                    id="oai-key"
                    type="password"
                    value={openaiKey === "__KEEP__" ? "" : openaiKey}
                    onChange={(e) => setOpenaiKey(e.target.value || "__KEEP__")}
                    placeholder={settings?.has_openai_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan sk-..."}
                    className="tiwa-input"
                  />
                </div>

                <div>
                  <label htmlFor="serp-key" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Serper.dev Search API Key
                  </label>
                  <input
                    id="serp-key"
                    type="password"
                    value={serperKey === "__KEEP__" ? "" : serperKey}
                    onChange={(e) => setSerperKey(e.target.value || "__KEEP__")}
                    placeholder={settings?.has_serper_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan Serper API Key untuk live Tokopedia search"}
                    className="tiwa-input"
                  />
                </div>

                <div>
                  <label htmlFor="or-key" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    OpenRouter API Key
                  </label>
                  <input
                    id="or-key"
                    type="password"
                    value={openrouterKey === "__KEEP__" ? "" : openrouterKey}
                    onChange={(e) => setOpenrouterKey(e.target.value || "__KEEP__")}
                    placeholder={settings?.has_openrouter_api_key ? "Biarkan kosong jika tidak ingin mengubah" : "Masukkan sk-or-v1-..."}
                    className="tiwa-input"
                  />
                </div>

                <div className="pt-4 border-t border-[#E2E8F0] space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label htmlFor="quotation-llm-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                        Model LLM Penawaran (DeepSeek)
                      </label>
                      <input
                        id="quotation-llm-model"
                        type="text"
                        value={quotationLlmModel}
                        onChange={(e) => setQuotationLlmModel(e.target.value)}
                        className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                      />
                    </div>
                    <div>
                      <label htmlFor="deepseek-reasoning-effort" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                        Level Thinking DeepSeek (RAG &amp; Penawaran)
                      </label>
                      <select
                        id="deepseek-reasoning-effort"
                        value={deepseekReasoningEffort}
                        onChange={(e) => setDeepseekReasoningEffort(e.target.value)}
                        className="tiwa-input"
                      >
                        <option value="high">High (Penalaran Mendalam)</option>
                        <option value="medium">Medium (Seimbang)</option>
                        <option value="low">Low (Ringan &amp; Cepat)</option>
                        <option value="minimal">Minimal</option>
                        <option value="none">Nonaktif (Tanpa Thinking)</option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div>
                      <label htmlFor="rag-main-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                        Model Utama RAG v2
                      </label>
                      <input
                        id="rag-main-model"
                        type="text"
                        value={ragMainModel}
                        onChange={(e) => setRagMainModel(e.target.value)}
                        className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                      />
                    </div>
                    <div>
                      <label htmlFor="rag-decider-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                        Model Decider RAG v2
                      </label>
                      <input
                        id="rag-decider-model"
                        type="text"
                        value={ragDeciderModel}
                        onChange={(e) => setRagDeciderModel(e.target.value)}
                        className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                      />
                    </div>
                    <div>
                      <label htmlFor="rag-embed-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                        Model Embedding RAG v2
                      </label>
                      <input
                        id="rag-embed-model"
                        type="text"
                        value={ragEmbedModel}
                        onChange={(e) => setRagEmbedModel(e.target.value)}
                        className="tiwa-input mono-num text-[13px] bg-[#F8FAFC]"
                      />
                    </div>
                  </div>

                  <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
                    <input
                      type="checkbox"
                      checked={ragEnableReranker}
                      onChange={(e) => setRagEnableReranker(e.target.checked)}
                      className="w-4 h-4 accent-[#3B3E95]"
                    />
                    <span>Aktifkan Cross-Encoder Reranker lokal untuk RAG v2</span>
                  </label>
                </div>
              </div>
            </section>

            {/* Card 2: Markup & Approval Gate */}
            <section className="tiwa-card space-y-5">
              <div className="tiwa-card-head">
                <h2 className="tiwa-card-title">Default Markup &amp; Gerbang Persetujuan Direktur</h2>
                <span className="text-[12.5px] text-[#64748B]">Aturan komersial &amp; kepatuhan</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="def-mat" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Default Markup Material
                  </label>
                  <input
                    id="def-mat"
                    type="number"
                    step="0.05"
                    value={markupMat}
                    onChange={(e) => setMarkupMat(Number(e.target.value || 1.8))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="def-lab" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Default Markup Tenaga Kerja
                  </label>
                  <input
                    id="def-lab"
                    type="number"
                    step="0.05"
                    value={markupLab}
                    onChange={(e) => setMarkupLab(Number(e.target.value || 2.0))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="valid-days" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Masa Berlaku Penawaran (Hari)
                  </label>
                  <input
                    id="valid-days"
                    type="number"
                    min={1}
                    max={180}
                    value={quoteValidityDays}
                    onChange={(e) => setQuoteValidityDays(Number(e.target.value || 30))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="min-margin" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Minimum Gross Margin (%)
                  </label>
                  <input
                    id="min-margin"
                    type="number"
                    step="0.5"
                    min={0}
                    max={90}
                    value={minMarginPct}
                    onChange={(e) => setMinMarginPct(Number(e.target.value || 25))}
                    className="tiwa-input"
                  />
                </div>
              </div>

              <div className="pt-3 border-t border-[#E2E8F0] space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
                    <input
                      type="checkbox"
                      checked={requireApproval}
                      onChange={(e) => setRequireApproval(e.target.checked)}
                      className="w-4 h-4 accent-[#3B3E95]"
                    />
                    <span>Wajibkan Persetujuan Direktur di atas nilai proyek (Rp)</span>
                  </label>
                  <input
                    aria-label="Ambang batas persetujuan Direktur dalam Rupiah"
                    type="number"
                    value={thresholdIdr}
                    onChange={(e) => setThresholdIdr(Number(e.target.value || 0))}
                    className="tiwa-input sm:w-52"
                  />
                </div>

                <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
                  <input
                    type="checkbox"
                    checked={allowExternalPii}
                    onChange={(e) => setAllowExternalPii(e.target.checked)}
                    className="w-4 h-4 accent-[#3B3E95]"
                  />
                  <span>Izinkan pengiriman identitas klien (PII) ke provider LLM eksternal (nonaktifkan untuk anonimisasi)</span>
                </label>
              </div>
            </section>

            {/* Card 3: Camoufox Webscrape Agent */}
            <section className="tiwa-card space-y-5">
              <div className="tiwa-card-head">
                <h2 className="tiwa-card-title">Camoufox Webscrape Agent (LLM Controller)</h2>
                <span className="text-[12.5px] text-[#64748B]">Stealth browser untuk pencarian komponen non-katalog</span>
              </div>

              <div className="flex flex-wrap gap-6">
                <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
                  <input
                    type="checkbox"
                    checked={camoufoxEnabled}
                    onChange={(e) => setCamoufoxEnabled(e.target.checked)}
                    className="w-4 h-4 accent-[#3B3E95]"
                  />
                  <span>Aktifkan AI Webscrape Camoufox</span>
                </label>
                <label className="inline-flex items-center gap-2 text-[13px] font-medium text-[#0F172A]">
                  <input
                    type="checkbox"
                    checked={camoufoxBlockImages}
                    onChange={(e) => setCamoufoxBlockImages(e.target.checked)}
                    className="w-4 h-4 accent-[#3B3E95]"
                  />
                  <span>Blokir gambar saat crawl (Hemat RAM &amp; lebih cepat)</span>
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="camoufox-max-steps" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Maksimum Langkah Navigasi LLM per Crawl
                  </label>
                  <input
                    id="camoufox-max-steps"
                    type="number"
                    min={2}
                    max={10}
                    value={camoufoxMaxSteps}
                    onChange={(e) => setCamoufoxMaxSteps(Number(e.target.value || 6))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="camoufox-timeout" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Batas Timeout Sesi Crawl (Detik)
                  </label>
                  <input
                    id="camoufox-timeout"
                    type="number"
                    min={15}
                    max={180}
                    value={camoufoxTimeout}
                    onChange={(e) => setCamoufoxTimeout(Number(e.target.value || 75))}
                    className="tiwa-input"
                  />
                </div>
              </div>
            </section>
          </>
        )}
      </div>
    </form>
  );
}
