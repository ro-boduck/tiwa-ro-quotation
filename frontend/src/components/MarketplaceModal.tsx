"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Bot, CheckCircle2, ExternalLink, Loader2, Search, X } from "lucide-react";
import { api, formatRp } from "@/lib/api";
import { CrawlSessionStatus, CrawlTraceStep, MarketplaceSearchResponse, ProjectBomItem } from "@/lib/types";
import { LiveBrowserFrame, LiveBrowserView } from "@/components/LiveBrowserView";

interface Props {
  bomItem: ProjectBomItem;
  onClose: () => void;
  onApplied: () => void;
}

export function MarketplaceModal({ bomItem, onClose, onApplied }: Props) {
  const [query, setQuery] = useState(bomItem.item_name);
  const [relaxQuery, setRelaxQuery] = useState(false);
  const [loading, setLoading] = useState(false);
  const [crawling, setCrawling] = useState(false);
  const [result, setResult] = useState<MarketplaceSearchResponse | null>(null);
  const [shippingCost, setShippingCost] = useState<number>(bomItem.shipping_cost || 0);
  const [saveCatalog, setSaveCatalog] = useState(false);
  const [manualPrice, setManualPrice] = useState<string>(
    bomItem.unit_cost > 0 ? String(bomItem.unit_cost) : ""
  );
  const [error, setError] = useState<string | null>(null);
  const [liveSessionId, setLiveSessionId] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<CrawlSessionStatus | string>("queued");
  const [liveUrl, setLiveUrl] = useState<string | null>(null);
  const [liveTitle, setLiveTitle] = useState<string | null>(null);
  const [liveStepNum, setLiveStepNum] = useState<number>(0);
  const [liveMaxSteps, setLiveMaxSteps] = useState<number>(6);
  const [liveFrames, setLiveFrames] = useState<LiveBrowserFrame[]>([]);
  const [liveSteps, setLiveSteps] = useState<CrawlTraceStep[]>([]);
  const [controlBusy, setControlBusy] = useState<boolean>(false);
  const streamAbortRef = useRef<AbortController | null>(null);
  const frameIdRef = useRef<number>(0);

  const appendLiveFrame = (frameB64: string, url: string | null, title: string | null, stepNum: number) => {
    setLiveFrames((prev) => {
      const last = prev[prev.length - 1];
      if (last && last.frameB64 === frameB64) return prev;
      frameIdRef.current += 1;
      const next = [...prev, { id: frameIdRef.current, frameB64, url, title, stepNum }];
      return next.length > 20 ? next.slice(next.length - 20) : next;
    });
  };

  const handleClose = () => {
    streamAbortRef.current?.abort();
    if (liveSessionId && crawling) {
      api.stopCrawlSession(liveSessionId).catch(() => {});
    }
    onClose();
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") handleClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveSessionId, crawling]);

  useEffect(() => {
    return () => {
      streamAbortRef.current?.abort();
    };
  }, []);

  const runSearch = async (relax = relaxQuery) => {
    setLoading(true);
    setCrawling(false);
    setError(null);
    try {
      const data = await api.searchMarketplace({
        query,
        bom_item_id: bomItem.id,
        relax_query: relax,
      });
      setResult(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal mencari harga komponen");
    } finally {
      setLoading(false);
    }
  };

  const runCamoufoxCrawl = async () => {
    streamAbortRef.current?.abort();
    const ac = new AbortController();
    streamAbortRef.current = ac;

    setLoading(true);
    setCrawling(true);
    setError(null);
    setLiveSessionId(null);
    setLiveStatus("queued");
    setLiveUrl(null);
    setLiveTitle(null);
    setLiveStepNum(0);
    setLiveMaxSteps(6);
    setLiveFrames([]);
    setLiveSteps([]);

    try {
      const started = await api.startCamoufoxCrawl({
        query,
        bom_item_id: bomItem.id,
        specs_context: bomItem.specs_note || bomItem.category_name,
        source_preference: "auto",
      });
      setLiveSessionId(started.session_id);
      setLiveStatus(started.status);

      await api.streamCrawlSession(
        started.session_id,
        (ev) => {
          if (ev.event === "snapshot") {
            const s = ev.data;
            setLiveStatus(s.status);
            setLiveUrl(s.current_url);
            setLiveTitle(s.page_title);
            setLiveStepNum(s.step_num);
            setLiveMaxSteps(s.max_steps);
            if (s.latest_frame_b64) appendLiveFrame(s.latest_frame_b64, s.current_url, s.page_title, s.step_num);
            if (s.steps) setLiveSteps(s.steps);
            if (s.result) setResult(s.result);
          } else if (ev.event === "status") {
            setLiveStatus(ev.data.status);
            if (ev.data.current_url !== undefined) setLiveUrl(ev.data.current_url ?? null);
            if (ev.data.page_title !== undefined) setLiveTitle(ev.data.page_title ?? null);
            if (ev.data.step_num !== undefined) setLiveStepNum(ev.data.step_num);
            if (ev.data.max_steps !== undefined) setLiveMaxSteps(ev.data.max_steps);
          } else if (ev.event === "frame") {
            if (ev.data.frame_b64) {
              appendLiveFrame(
                ev.data.frame_b64,
                ev.data.current_url ?? null,
                ev.data.page_title ?? null,
                liveStepNum
              );
            }
            if (ev.data.current_url) setLiveUrl(ev.data.current_url);
            if (ev.data.page_title) setLiveTitle(ev.data.page_title);
          } else if (ev.event === "step") {
            if (ev.data.step_num !== undefined) setLiveStepNum(ev.data.step_num);
            if (ev.data.current_url) setLiveUrl(ev.data.current_url);
            if (ev.data.page_title) setLiveTitle(ev.data.page_title);
            setLiveSteps((prev) => {
              const exists = prev.some((p) => p.step === ev.data.step.step && p.action === ev.data.step.action);
              return exists ? prev : [...prev, ev.data.step];
            });
          } else if (ev.event === "complete") {
            setLiveStatus("completed");
            if (ev.data.result) setResult(ev.data.result);
          } else if (ev.event === "error") {
            setLiveStatus(ev.data.status || "error");
            if (ev.data.status !== "stopped") {
              setError(ev.data.error || "Gagal menjalankan AI Webscrape Camoufox");
            }
          }
        },
        ac.signal
      );
    } catch (e: unknown) {
      if (!ac.signal.aborted) {
        setError(e instanceof Error ? e.message : "Gagal menjalankan AI Webscrape Camoufox");
      }
    } finally {
      setLoading(false);
      setCrawling(false);
    }
  };

  const handlePauseLive = async () => {
    if (!liveSessionId) return;
    setControlBusy(true);
    try {
      await api.pauseCrawlSession(liveSessionId);
    } finally {
      setControlBusy(false);
    }
  };

  const handleResumeLive = async () => {
    if (!liveSessionId) return;
    setControlBusy(true);
    try {
      await api.resumeCrawlSession(liveSessionId);
    } finally {
      setControlBusy(false);
    }
  };

  const handleStopLive = async () => {
    if (!liveSessionId) return;
    setControlBusy(true);
    try {
      await api.stopCrawlSession(liveSessionId);
    } finally {
      setControlBusy(false);
    }
  };

  useEffect(() => {
    runSearch(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleApply = async (
    unitCost: number,
    sourceUrl: string | null,
    status: "MARKETPLACE" | "CATALOG" | "ESTIMATE" | "NEEDS_MANUAL_QUOTE",
    customName?: string
  ) => {
    setLoading(true);
    try {
      await api.applyCandidate({
        bom_item_id: bomItem.id,
        unit_cost: unitCost,
        shipping_cost: shippingCost,
        source_url: sourceUrl,
        price_status: status,
        save_to_master_catalog: saveCatalog,
        custom_name: customName,
      });
      onApplied();
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal menerapkan harga");
      setLoading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="marketplace-modal-title"
      className="fixed inset-0 bg-[#0F172A]/40 z-[70] flex items-center justify-center p-5"
    >
      <div
        className={`bg-white border border-[#E2E8F0] rounded-[12px] w-full max-h-[90vh] flex flex-col overflow-hidden text-[#0F172A] transition-all ${
          crawling || liveFrames.length > 0 ? "max-w-4xl" : "max-w-3xl"
        }`}
      >
        <div className="px-6 py-4 bg-white border-b border-[#E2E8F0] flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h3 id="marketplace-modal-title" className="font-semibold text-[15px] text-[#0F172A]">
              Pencarian Harga Komponen &amp; Eskalasi
            </h3>
            <p className="text-[12.5px] text-[#64748B] truncate">{bomItem.item_name}</p>
          </div>
          <button
            type="button"
            onClick={handleClose}
            aria-label="Tutup dialog pencarian harga"
            className="w-9 h-9 inline-flex items-center justify-center rounded-[8px] border border-[#E2E8F0] hover:bg-[#F1F5F9] text-[#475569] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          <div className="flex flex-col sm:flex-row gap-2">
            <label htmlFor="market-search-input" className="sr-only">
              Kata kunci komponen
            </label>
            <input
              id="market-search-input"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="tiwa-input flex-1"
              placeholder="Contoh: CNP CDMF SS316"
            />
            <button
              type="button"
              onClick={runCamoufoxCrawl}
              disabled={loading || !query.trim()}
              className="tiwa-primary-btn min-h-[40px]"
            >
              {crawling ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Bot className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>AI Webscrape (Camoufox)</span>
            </button>
            <button
              type="button"
              onClick={() => runSearch(false)}
              disabled={loading}
              className="tiwa-secondary-btn min-h-[40px]"
            >
              {loading && !crawling ? (
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              ) : (
                <Search className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>Cari Tokopedia</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setRelaxQuery(true);
                runSearch(true);
              }}
              disabled={loading}
              className="tiwa-secondary-btn min-h-[40px]"
            >
              Perluas B2B
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-[#F1F5F9] p-4 rounded-[8px]">
            <div>
              <label htmlFor="shipping-cost-input" className="block text-[12px] font-medium text-[#475569] mb-1">
                Estimasi Ongkir per Satuan (Rp)
              </label>
              <input
                id="shipping-cost-input"
                type="number"
                value={shippingCost}
                onChange={(e) => setShippingCost(Number(e.target.value || 0))}
                className="tiwa-input"
              />
            </div>
            <div className="flex items-center gap-2 pt-2 sm:pt-5">
              <input
                id="saveCat"
                type="checkbox"
                checked={saveCatalog}
                onChange={(e) => setSaveCatalog(e.target.checked)}
                className="w-4 h-4 accent-[#3B3E95]"
              />
              <label htmlFor="saveCat" className="text-[12.5px] text-[#0F172A] font-medium">
                Simpan harga &amp; URL ke Master Katalog (Opsional)
              </label>
            </div>
          </div>

          <div className="p-3 rounded-[8px] bg-[#FEF3C7] text-[#B45309] text-[12.5px] font-medium">
            Harga marketplace bersifat referensi pasar indikatif, bukan kuotasi resmi supplier. Gunakan Kuotasi Tertulis Supplier untuk item bernilai tinggi.
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-[8px] bg-[#FEE2E2] text-[#B91C1C] text-[12.5px]">
              {error}
            </div>
          )}

          {loading && crawling && (
            <LiveBrowserView
              status={liveStatus}
              currentUrl={liveUrl}
              pageTitle={liveTitle}
              stepNum={liveStepNum}
              maxSteps={liveMaxSteps}
              frames={liveFrames}
              steps={liveSteps}
              onPause={handlePauseLive}
              onResume={handleResumeLive}
              onStop={handleStopLive}
              controlBusy={controlBusy}
            />
          )}

          {!crawling && liveFrames.length > 0 && (
            <details className="rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[12px]">
              <summary className="cursor-pointer font-semibold text-[#0F172A]">
                Remote browser ({liveFrames.length} frame · {liveUrl || "Camoufox"})
              </summary>
              <div className="mt-2.5">
                <LiveBrowserView
                  status={liveStatus}
                  currentUrl={liveUrl}
                  pageTitle={liveTitle}
                  stepNum={liveStepNum}
                  maxSteps={liveMaxSteps}
                  frames={liveFrames}
                  steps={liveSteps}
                />
              </div>
            </details>
          )}

          {loading && !crawling && (
            <div className="py-5 text-center text-[13px] text-[#475569] flex items-center justify-center gap-2 bg-[#F8FAFC] rounded-[8px] border border-[#E2E8F0]">
              <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />
              <span>Mencari kandidat harga dari katalog dan marketplace...</span>
            </div>
          )}

          {result && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#64748B]">
                <span>
                  Kueri:{" "}
                  <code className="mono-num bg-[#EEF2FF] text-[#3B3E95] px-2 py-0.5 rounded-[4px]">
                    {result.query_used}
                  </code>
                </span>
                <span className="tabular-nums font-semibold text-[#0F172A]">
                  Tier {result.tier_used} ({result.from_cache ? "Cache 14 Hari" : "Live"})
                </span>
              </div>

              {result.agent_summary && (
                <div className="p-3 rounded-[8px] bg-[#EEF2FF] text-[#1E3A8A] text-[12.5px] font-medium">
                  {result.agent_summary}
                </div>
              )}

              {result.crawl_steps && result.crawl_steps.length > 0 && (
                <details className="rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[12px]">
                  <summary className="cursor-pointer font-semibold text-[#0F172A]">
                    Jejak Navigasi Camoufox LLM ({result.crawl_steps.length} langkah)
                  </summary>
                  <ul className="mt-2 space-y-1 text-[#475569]">
                    {result.crawl_steps.map((st) => (
                      <li key={st.step} className="flex flex-wrap gap-1.5">
                        <span className="mono-num font-semibold text-[#3B3E95]">#{st.step}</span>
                        <span className="font-medium text-[#0F172A]">{st.action}</span>
                        <span className="truncate max-w-[280px] text-[#64748B]">({st.target})</span>
                        <span>— {st.status}: {st.detail}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}

              <div className="space-y-2.5">
                {result.candidates.map((cand, idx) => (
                  <div
                    key={idx}
                    className={`p-3.5 rounded-[8px] border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      cand.is_anomaly ? "border-[#FCA5A5] bg-[#FEF2F2]" : "border-[#E2E8F0] bg-white"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-[13.5px] text-[#0F172A]">{cand.title}</span>
                        {cand.source_method === "CAMOUFOX_LLM" && (
                          <span className="status-pill is-approved text-[10.5px] py-0.5 px-2">
                            CAMOUFOX AI
                          </span>
                        )}
                      </div>
                      {cand.specs_summary && (
                        <div className="text-[12px] text-[#475569]">{cand.specs_summary}</div>
                      )}
                      <div className="flex flex-wrap items-center gap-3 text-[12px] text-[#64748B]">
                        <span>Toko: {cand.store_name}</span>
                        <span>Lokasi: {cand.location}</span>
                        {cand.decision_confidence != null && (
                          <span className="status-pill is-draft text-[11px] py-1 px-2">
                            Decision 1: {(cand.decision_confidence * 100).toFixed(0)}% valid
                          </span>
                        )}
                        <a
                          href={cand.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[#3B3E95] hover:underline inline-flex items-center gap-1 font-medium"
                        >
                          <span>Buka Tautan</span>
                          <ExternalLink className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                        </a>
                      </div>
                      {cand.is_anomaly && cand.anomaly_reason && (
                        <div className="text-[12px] text-[#B91C1C] flex items-center gap-1.5 font-medium">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                          <span>{cand.anomaly_reason}</span>
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <div className="text-right">
                        <div className="font-semibold text-[#3B3E95] tabular-nums">
                          {cand.price > 0 ? formatRp(cand.price) : "Cek Browser"}
                        </div>
                        <div className="text-[11.5px] text-[#64748B]">per {bomItem.unit}</div>
                      </div>
                      {cand.price > 0 && (
                        <button
                          type="button"
                          onClick={() => handleApply(cand.price, cand.url, "MARKETPLACE")}
                          className="tiwa-primary-btn min-h-[36px] text-xs"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                          <span>Pilih</span>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              {result.or_equal_substitutes.length > 0 && (
                <div className="pt-3.5 border-t border-[#E2E8F0] space-y-2">
                  <h4 className="text-[12.5px] font-semibold text-[#0F172A]">
                    Substitusi Setara (Or Equal) dari Master Database
                  </h4>
                  <div className="grid grid-cols-1 gap-2">
                    {result.or_equal_substitutes.map((sub) => (
                      <div
                        key={sub.id}
                        className="p-3 rounded-[8px] bg-[#F1F5F9] flex items-center justify-between gap-2 text-[13px]"
                      >
                        <div>
                          <div className="font-medium text-[#0F172A]">{sub.standard_name}</div>
                          <div className="text-[#64748B] mono-num text-[12px]">{sub.sku_code}</div>
                        </div>
                        <div className="flex items-center gap-2.5 shrink-0">
                          <span className="font-semibold tabular-nums text-[#3B3E95]">{formatRp(sub.unit_cost)}</span>
                          <button
                            type="button"
                            onClick={() => handleApply(sub.unit_cost, sub.source_url, "CATALOG")}
                            className="tiwa-primary-btn min-h-[34px] text-xs"
                          >
                            Pakai Setara
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="pt-3.5 border-t border-[#E2E8F0] flex flex-col sm:flex-row items-stretch sm:items-end justify-between gap-3">
                <div className="flex-1">
                  <label htmlFor="manual-est-price" className="block text-[12px] font-medium text-[#475569] mb-1">
                    Input Harga Manual / Lot Estimasi [ESTIMASI] (Rp)
                  </label>
                  <input
                    id="manual-est-price"
                    type="number"
                    value={manualPrice}
                    onChange={(e) => setManualPrice(e.target.value)}
                    placeholder="Contoh: 1500000"
                    className="tiwa-input"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      const val = Number(manualPrice || 0);
                      if (val > 0) {
                        const estName = bomItem.item_name.includes("[ESTIMASI]")
                          ? bomItem.item_name
                          : `${bomItem.item_name} [ESTIMASI]`;
                        handleApply(val, null, "ESTIMATE", estName);
                      }
                    }}
                    className="tiwa-primary-btn min-h-[40px]"
                  >
                    Simpan [ESTIMASI]
                  </button>
                  <button
                    type="button"
                    onClick={() => handleApply(0, null, "NEEDS_MANUAL_QUOTE")}
                    className="min-h-[40px] px-3.5 rounded-[8px] bg-[#FEE2E2] text-[#B91C1C] hover:bg-[#FECACA] text-[12.5px] font-semibold transition-colors"
                  >
                    Tandai Rp 0 (Manual Quote)
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
