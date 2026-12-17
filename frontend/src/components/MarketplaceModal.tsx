"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Bot,
  ExternalLink,
  Loader2,
  Monitor,
  RotateCcw,
  Search,
  X,
} from "lucide-react";
import { api, formatRp } from "@/lib/api";
import {
  CrawlCursorState,
  CrawlSessionStatus,
  CrawlTraceStep,
  MarketplaceSearchResponse,
  ProjectBomItem,
} from "@/lib/types";
import { LiveBrowserFrame, LiveBrowserView } from "@/components/LiveBrowserView";

interface Props {
  bomItem: ProjectBomItem;
  onClose: () => void;
  onApplied: () => void;
}

type SourceMode = "marketplace" | "b2b";

type SelectionState =
  | { kind: "market"; index: number }
  | { kind: "master"; id: number }
  | { kind: "manual_est" }
  | { kind: "manual_quote" }
  | null;

export function MarketplaceModal({ bomItem, onClose, onApplied }: Props) {
  const [query, setQuery] = useState(bomItem.item_name);
  const [sourceMode, setSourceMode] = useState<SourceMode>("marketplace");
  const [loading, setLoading] = useState(false);
  const [crawling, setCrawling] = useState(false);
  const [streamOpen, setStreamOpen] = useState(false);
  const [result, setResult] = useState<MarketplaceSearchResponse | null>(null);
  const [shippingCost, setShippingCost] = useState<number>(bomItem.shipping_cost || 0);
  const [saveCatalog, setSaveCatalog] = useState(false);
  const [manualPrice, setManualPrice] = useState<string>(
    bomItem.unit_cost > 0 ? String(Math.round(bomItem.unit_cost)) : ""
  );
  const [selection, setSelection] = useState<SelectionState>(null);
  const [error, setError] = useState<string | null>(null);

  const [liveSessionId, setLiveSessionId] = useState<string | null>(null);
  const [liveMjpegToken, setLiveMjpegToken] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<CrawlSessionStatus | string>("idle");
  const [liveUrl, setLiveUrl] = useState<string | null>(null);
  const [liveTitle, setLiveTitle] = useState<string | null>(null);
  const [liveStepNum, setLiveStepNum] = useState<number>(0);
  const [liveMaxSteps, setLiveMaxSteps] = useState<number>(6);
  const [liveFrames, setLiveFrames] = useState<LiveBrowserFrame[]>([]);
  const [liveSteps, setLiveSteps] = useState<CrawlTraceStep[]>([]);
  const [liveCursor, setLiveCursor] = useState<CrawlCursorState | null>(null);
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

  const pickDefaultSelection = (data: MarketplaceSearchResponse) => {
    const firstValidMarketIdx = data.candidates.findIndex((c) => c.price > 0 && !c.is_anomaly);
    if (firstValidMarketIdx >= 0) {
      setSelection({ kind: "market", index: firstValidMarketIdx });
      return;
    }
    const anyPricedMarketIdx = data.candidates.findIndex((c) => c.price > 0);
    if (anyPricedMarketIdx >= 0) {
      setSelection({ kind: "market", index: anyPricedMarketIdx });
      return;
    }
    if (data.or_equal_substitutes.length > 0) {
      setSelection({ kind: "master", id: data.or_equal_substitutes[0].id });
      return;
    }
    if (bomItem.unit_cost > 0) {
      setSelection({ kind: "manual_est" });
      return;
    }
    setSelection(null);
  };

  const runSearch = async (mode: SourceMode = sourceMode) => {
    setLoading(true);
    setCrawling(false);
    setError(null);
    try {
      const data = await api.searchMarketplace({
        query,
        bom_item_id: bomItem.id,
        relax_query: mode === "b2b",
      });
      setResult(data);
      pickDefaultSelection(data);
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

    setStreamOpen(true);
    setLoading(true);
    setCrawling(true);
    setError(null);
    setLiveSessionId(null);
    setLiveMjpegToken(null);
    setLiveStatus("queued");
    setLiveUrl(null);
    setLiveTitle(null);
    setLiveStepNum(0);
    setLiveMaxSteps(6);
    setLiveFrames([]);
    setLiveSteps([]);
    setLiveCursor(null);

    try {
      const [started, ephemTok] = await Promise.all([
        api.startCamoufoxCrawl({
          query,
          bom_item_id: bomItem.id,
          specs_context: bomItem.specs_note || bomItem.category_name,
          source_preference: sourceMode === "marketplace" ? "marketplace" : "auto",
        }),
        api.fetchEphemeralToken().catch(() => null),
      ]);
      setLiveSessionId(started.session_id);
      setLiveMjpegToken(ephemTok);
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
            if (s.cursor !== undefined) setLiveCursor(s.cursor ?? null);
            if (s.result) {
              setResult(s.result);
              pickDefaultSelection(s.result);
            }
          } else if (ev.event === "cursor") {
            setLiveCursor(ev.data);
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
            if (ev.data.result) {
              setResult(ev.data.result);
              pickDefaultSelection(ev.data.result);
            }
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

  useEffect(() => {
    runSearch("marketplace");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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

  const handleReset = () => {
    streamAbortRef.current?.abort();
    if (liveSessionId && crawling) {
      api.stopCrawlSession(liveSessionId).catch(() => {});
    }
    setQuery(bomItem.item_name);
    setSourceMode("marketplace");
    setShippingCost(bomItem.shipping_cost || 0);
    setSaveCatalog(false);
    setManualPrice(bomItem.unit_cost > 0 ? String(Math.round(bomItem.unit_cost)) : "");
    setError(null);
    runSearch("marketplace");
  };

  const selectedSummary = useMemo(() => {
    const ship = Math.max(0, Number(shippingCost || 0));
    if (!selection) return null;
    if (selection.kind === "market" && result?.candidates[selection.index]) {
      const cand = result.candidates[selection.index];
      return {
        label: `${cand.store_name || "Marketplace"}: ${cand.title}`,
        unitCost: cand.price,
        total: cand.price + ship,
        sourceUrl: cand.url,
        status: "MARKETPLACE" as const,
        customName: undefined,
        valid: cand.price > 0,
      };
    }
    if (selection.kind === "master" && result) {
      const sub = result.or_equal_substitutes.find((s) => s.id === selection.id);
      if (sub) {
        return {
          label: `Master Database: ${sub.standard_name}`,
          unitCost: sub.unit_cost,
          total: sub.unit_cost + ship,
          sourceUrl: sub.source_url,
          status: "CATALOG" as const,
          customName: undefined,
          valid: sub.unit_cost > 0,
        };
      }
    }
    if (selection.kind === "manual_est") {
      const val = Math.max(0, Number(manualPrice || 0));
      const estName = bomItem.item_name.includes("[ESTIMASI]")
        ? bomItem.item_name
        : `${bomItem.item_name} [ESTIMASI]`;
      return {
        label: `Estimasi Manual: ${bomItem.item_name}`,
        unitCost: val,
        total: val + ship,
        sourceUrl: null,
        status: "ESTIMATE" as const,
        customName: estName,
        valid: val > 0,
      };
    }
    if (selection.kind === "manual_quote") {
      return {
        label: "Manual Quote (Menunggu Kuotasi Supplier)",
        unitCost: 0,
        total: 0,
        sourceUrl: null,
        status: "NEEDS_MANUAL_QUOTE" as const,
        customName: undefined,
        valid: true,
      };
    }
    return null;
  }, [selection, result, shippingCost, manualPrice, bomItem.item_name]);

  const handleApplyFinal = async () => {
    if (!selectedSummary || !selectedSummary.valid) return;
    setLoading(true);
    setError(null);
    try {
      await api.applyCandidate({
        bom_item_id: bomItem.id,
        unit_cost: selectedSummary.unitCost,
        shipping_cost: selectedSummary.status === "NEEDS_MANUAL_QUOTE" ? 0 : Math.max(0, Number(shippingCost || 0)),
        source_url: selectedSummary.sourceUrl,
        price_status: selectedSummary.status,
        save_to_master_catalog: saveCatalog,
        custom_name: selectedSummary.customName,
      });
      onApplied();
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal menerapkan harga");
      setLoading(false);
    }
  };

  const ship = Math.max(0, Number(shippingCost || 0));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="marketplace-modal-title"
      className="fixed inset-0 bg-[#0F172A]/45 z-[70] flex items-center justify-center p-3 sm:p-5"
    >
      <div
        className={`w-full bg-white border border-[#E2E8F0] rounded-[12px] max-h-[92vh] flex flex-col overflow-hidden text-[#0F172A] shadow-[0_18px_44px_-20px_rgba(15,23,42,0.22),0_2px_6px_rgba(15,23,42,0.06)] transition-[max-width] duration-150 ${
          streamOpen ? "max-w-[1280px]" : "max-w-[920px]"
        }`}
      >
        {/* Header */}
        <header className="px-6 py-4 bg-white border-b border-[#E2E8F0] flex items-center justify-between gap-4 shrink-0">
          <div className="min-w-0">
            <h3
              id="marketplace-modal-title"
              className="font-display text-[19px] font-bold tracking-[-0.02em] text-[#0F172A] leading-tight"
            >
              Pencarian Harga Komponen
            </h3>
            <p className="text-[12.5px] text-[#64748B] truncate mt-0.5">{bomItem.item_name}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setStreamOpen((v) => !v)}
              aria-expanded={streamOpen}
              className={`h-[34px] px-3 rounded-[6px] border text-[13px] font-semibold inline-flex items-center gap-2 transition-colors ${
                streamOpen
                  ? "bg-[#EEF2FF] border-[#3B3E95] text-[#3B3E95]"
                  : "bg-white border-[#CBD5E1] text-[#0F172A] hover:bg-[#E9EEF5] hover:border-[#768396]"
              }`}
            >
              <Monitor className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              <span>{streamOpen ? "Tutup Proses Browser" : "Lihat Proses Browser"}</span>
            </button>
            <button
              type="button"
              onClick={handleReset}
              title="Reset"
              aria-label="Reset pencarian"
              className="w-[34px] h-[34px] rounded-[6px] border border-[#CBD5E1] bg-white text-[#475569] hover:bg-[#E9EEF5] hover:border-[#768396] hover:text-[#0F172A] inline-flex items-center justify-center transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={handleClose}
              aria-label="Tutup dialog pencarian harga"
              className="w-[34px] h-[34px] rounded-[6px] border border-[#CBD5E1] bg-white text-[#475569] hover:bg-[#E9EEF5] hover:border-[#768396] hover:text-[#0F172A] inline-flex items-center justify-center transition-colors"
            >
              <X className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            </button>
          </div>
        </header>

        {/* Command Bar */}
        <section className="px-6 py-4 bg-[#F1F5F9] border-b border-[#E2E8F0] flex flex-col gap-3 shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              runSearch(sourceMode);
            }}
            className="flex items-center gap-2 flex-wrap"
          >
            <div className="relative flex-1 min-w-[240px] flex items-center">
              <Search
                className="w-4 h-4 text-[#64748B] absolute left-3 pointer-events-none"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <input
                id="market-search-input"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ketik nama komponen atau ukuran..."
                aria-label="Nama komponen"
                className="w-full h-[38px] pl-9 pr-3 rounded-[6px] border border-[#CBD5E1] bg-white text-[14px] text-[#0F172A] hover:border-[#768396] focus:outline-none focus:border-[#3B3E95] focus:ring-[3px] focus:ring-[#4F6BED]/20 transition-all"
              />
            </div>

            <div
              className="inline-flex bg-[#E2E8F0] p-[3px] rounded-[6px] h-[38px] items-center"
              role="group"
              aria-label="Sumber pencarian"
            >
              <button
                type="button"
                onClick={() => {
                  setSourceMode("marketplace");
                  runSearch("marketplace");
                }}
                className={`h-8 px-3 rounded-[4px] text-[13px] font-semibold transition-all ${
                  sourceMode === "marketplace"
                    ? "bg-white text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.08)]"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                Marketplace
              </button>
              <button
                type="button"
                onClick={() => {
                  setSourceMode("b2b");
                  runSearch("b2b");
                }}
                className={`h-8 px-3 rounded-[4px] text-[13px] font-semibold transition-all ${
                  sourceMode === "b2b"
                    ? "bg-white text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.08)]"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                Supplier B2B
              </button>
            </div>

            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="h-[38px] px-4 rounded-[6px] bg-white border border-[#CBD5E1] hover:bg-[#E9EEF5] hover:border-[#768396] text-[#0F172A] text-[13px] font-semibold inline-flex items-center gap-1.5 disabled:opacity-55 transition-colors"
            >
              {loading && !crawling ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#3B3E95]" aria-hidden="true" />
              ) : (
                <Search className="w-3.5 h-3.5 text-[#475569]" aria-hidden="true" />
              )}
              <span>Cari Harga</span>
            </button>

            <button
              type="button"
              onClick={runCamoufoxCrawl}
              disabled={loading || !query.trim()}
              className="h-[38px] px-4 rounded-[6px] bg-[#3B3E95] hover:bg-[#2B2E73] text-white text-[13px] font-semibold inline-flex items-center gap-1.5 disabled:opacity-55 transition-colors"
            >
              {crawling ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Bot className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>AI Webscrape</span>
            </button>
          </form>

          <div className="flex items-center justify-between flex-wrap gap-3">
            <div className="flex items-center gap-2">
              <label htmlFor="shipping-cost-input" className="text-[13px] font-medium text-[#475569]">
                Ongkir / {bomItem.unit}
              </label>
              <div className="inline-flex items-center border border-[#CBD5E1] rounded-[6px] bg-white overflow-hidden h-[34px] focus-within:border-[#3B3E95] focus-within:ring-[3px] focus-within:ring-[#4F6BED]/20">
                <span className="px-2.5 text-[13px] font-semibold text-[#64748B] bg-[#F1F5F9] border-r border-[#E2E8F0] h-full inline-flex items-center">
                  Rp
                </span>
                <input
                  id="shipping-cost-input"
                  type="number"
                  min={0}
                  value={shippingCost}
                  onChange={(e) => setShippingCost(Number(e.target.value || 0))}
                  className="w-[118px] h-full border-0 px-2.5 mono-num text-[13px] font-semibold text-[#0F172A] text-right bg-transparent focus:outline-none"
                />
              </div>
            </div>

            <label htmlFor="saveCat" className="inline-flex items-center gap-2 text-[13px] text-[#475569] cursor-pointer select-none">
              <input
                id="saveCat"
                type="checkbox"
                checked={saveCatalog}
                onChange={(e) => setSaveCatalog(e.target.checked)}
                className="w-4 h-4 accent-[#3B3E95] cursor-pointer"
              />
              <span>Simpan ke Master Katalog</span>
            </label>
          </div>
        </section>

        {/* Workspace Grid */}
        <div
          className={`flex-1 overflow-y-auto grid ${
            streamOpen ? "grid-cols-1 lg:grid-cols-[minmax(0,1.35fr)_minmax(380px,1fr)]" : "grid-cols-1"
          }`}
        >
          {/* Left: Procurement Pricing Decision Column */}
          <div
            className={`px-6 py-5 flex flex-col gap-5 min-w-0 ${
              streamOpen ? "lg:border-r lg:border-[#E2E8F0] border-b lg:border-b-0 border-[#E2E8F0]" : ""
            }`}
          >
            <div
              role="note"
              className="flex items-start gap-2 px-4 py-3 rounded-[6px] bg-[#FEF3C7] border border-[#FCD34D] text-[#B45309] text-[13px] leading-snug"
            >
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={2} aria-hidden="true" />
              <span>
                Harga marketplace hanya referensi indikatif. Gunakan kuotasi tertulis supplier untuk item bernilai tinggi.
              </span>
            </div>

            {error && (
              <div
                role="alert"
                className="px-4 py-3 rounded-[6px] bg-[#FEE2E2] border border-[#FCA5A5] text-[#B91C1C] text-[13px]"
              >
                {error}
              </div>
            )}

            {result?.agent_summary && (
              <div className="px-4 py-2.5 rounded-[6px] bg-[#EEF2FF] border border-[#C7D2FE] text-[#3B3E95] text-[13px] font-medium">
                {result.agent_summary}
              </div>
            )}

            {/* Hasil Pasar */}
            <section aria-labelledby="market-heading">
              <div className="flex items-baseline justify-between gap-3 mb-2">
                <h2 id="market-heading" className="font-display text-[14px] font-bold tracking-[-0.01em] text-[#0F172A]">
                  Hasil Pasar
                </h2>
                <span className="text-[12.5px] text-[#64748B]">
                  {result ? `Tier ${result.tier_used} (${result.from_cache ? "Cache" : "Live"})` : sourceMode === "marketplace" ? "Tokopedia" : "Supplier B2B"}
                </span>
              </div>

              <div className="border border-[#E2E8F0] rounded-[8px] bg-white overflow-hidden">
                {loading && !result ? (
                  <div className="px-4 py-6 text-center text-[13px] text-[#64748B] flex items-center justify-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />
                    <span>Mencari kandidat harga dari katalog dan marketplace...</span>
                  </div>
                ) : !result || result.candidates.length === 0 ? (
                  <div className="px-4 py-5 text-[13px] text-[#64748B]">
                    Belum ada kandidat pasar. Coba ubah kueri atau jalankan{" "}
                    <strong className="text-[#0F172A]">AI Webscrape</strong>.
                  </div>
                ) : (
                  result.candidates.map((cand, idx) => {
                    const isSelected = selection?.kind === "market" && selection.index === idx;
                    const landed = cand.price + ship;
                    return (
                      <div
                        key={idx}
                        role="radio"
                        aria-checked={isSelected}
                        tabIndex={0}
                        onClick={() => cand.price > 0 && setSelection({ kind: "market", index: idx })}
                        onKeyDown={(e) => {
                          if ((e.key === "Enter" || e.key === " ") && cand.price > 0) {
                            e.preventDefault();
                            setSelection({ kind: "market", index: idx });
                          }
                        }}
                        className={`grid grid-cols-[20px_minmax(0,1fr)_auto] gap-3 items-center px-4 py-3 border-b last:border-b-0 border-[#E2E8F0] transition-colors ${
                          cand.price > 0 ? "cursor-pointer" : "opacity-75"
                        } ${
                          isSelected
                            ? "bg-[#EEF2FF]"
                            : cand.is_anomaly
                              ? "bg-[#FFFAFA] hover:bg-[#F1F5F9]"
                              : "hover:bg-[#F1F5F9]"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className={`w-[18px] h-[18px] rounded-full border-2 inline-flex items-center justify-center transition-colors ${
                            isSelected
                              ? "border-[#3B3E95] bg-[#3B3E95]"
                              : "border-[#768396] bg-white"
                          }`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full bg-white transition-opacity ${
                              isSelected ? "opacity-100" : "opacity-0"
                            }`}
                          />
                        </span>

                        <div className="min-w-0">
                          <div className="flex items-baseline flex-wrap gap-2">
                            <span className="text-[14px] font-semibold text-[#0F172A] leading-snug">
                              {cand.title}
                            </span>
                            {cand.source_method === "CAMOUFOX_LLM" && (
                              <span className="text-[11.5px] font-semibold text-[#15803D]">Camoufox AI</span>
                            )}
                            {cand.decision_confidence != null && (
                              <span className="text-[11.5px] font-semibold text-[#3B3E95]">
                                {(cand.decision_confidence * 100).toFixed(0)}% valid
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 flex items-center flex-wrap gap-3 text-[12.5px] text-[#64748B]">
                            <span>{cand.store_name}</span>
                            <span>{cand.location}</span>
                            {cand.url && (
                              <a
                                href={cand.url}
                                target="_blank"
                                rel="noreferrer"
                                onClick={(e) => e.stopPropagation()}
                                className="text-[#3B3E95] font-semibold hover:underline inline-flex items-center gap-1"
                              >
                                <span>Buka</span>
                                <ExternalLink className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                              </a>
                            )}
                          </div>
                          {cand.is_anomaly && cand.anomaly_reason && (
                            <div className="mt-1 inline-flex items-center gap-1.5 text-[12.5px] font-semibold text-[#B91C1C]">
                              <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
                              <span>{cand.anomaly_reason}</span>
                            </div>
                          )}
                        </div>

                        <div className="text-right shrink-0">
                          <div className="mono-num text-[14px] font-bold text-[#0F172A]">
                            {cand.price > 0 ? formatRp(cand.price) : "Cek Browser"}
                          </div>
                          {cand.price > 0 && (
                            <div className="mono-num text-[12px] text-[#64748B]">
                              Landed {formatRp(landed)}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </section>

            {/* Master Database */}
            {result && result.or_equal_substitutes.length > 0 && (
              <section aria-labelledby="master-heading">
                <div className="flex items-baseline justify-between gap-3 mb-2">
                  <h2 id="master-heading" className="font-display text-[14px] font-bold tracking-[-0.01em] text-[#0F172A]">
                    Master Database
                  </h2>
                </div>
                <div className="border border-[#E2E8F0] rounded-[8px] bg-white overflow-hidden">
                  {result.or_equal_substitutes.map((sub) => {
                    const isSelected = selection?.kind === "master" && selection.id === sub.id;
                    return (
                      <div
                        key={sub.id}
                        role="radio"
                        aria-checked={isSelected}
                        tabIndex={0}
                        onClick={() => setSelection({ kind: "master", id: sub.id })}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelection({ kind: "master", id: sub.id });
                          }
                        }}
                        className={`grid grid-cols-[20px_minmax(0,1fr)_auto] gap-3 items-center px-4 py-3 border-b last:border-b-0 border-[#E2E8F0] cursor-pointer transition-colors ${
                          isSelected ? "bg-[#EEF2FF]" : "hover:bg-[#F1F5F9]"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className={`w-[18px] h-[18px] rounded-full border-2 inline-flex items-center justify-center transition-colors ${
                            isSelected ? "border-[#3B3E95] bg-[#3B3E95]" : "border-[#768396] bg-white"
                          }`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full bg-white transition-opacity ${
                              isSelected ? "opacity-100" : "opacity-0"
                            }`}
                          />
                        </span>
                        <div className="min-w-0">
                          <div className="text-[14px] font-semibold text-[#0F172A] leading-snug">
                            {sub.standard_name}
                          </div>
                          <div className="mt-0.5 mono-num text-[12.5px] text-[#64748B] truncate">
                            {sub.sku_code}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div className="mono-num text-[14px] font-bold text-[#0F172A]">
                            {formatRp(sub.unit_cost)}
                          </div>
                          <div className="mono-num text-[12px] text-[#64748B]">
                            Landed {formatRp(sub.unit_cost + ship)}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Harga Manual */}
            <section aria-labelledby="manual-heading">
              <div className="flex items-baseline justify-between gap-3 mb-2">
                <h2 id="manual-heading" className="font-display text-[14px] font-bold tracking-[-0.01em] text-[#0F172A]">
                  Harga Manual
                </h2>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] gap-3">
                <div
                  role="radio"
                  aria-checked={selection?.kind === "manual_est"}
                  tabIndex={0}
                  onClick={() => setSelection({ kind: "manual_est" })}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSelection({ kind: "manual_est" });
                    }
                  }}
                  className={`px-4 py-3 rounded-[8px] border flex items-center justify-between gap-3 cursor-pointer transition-colors ${
                    selection?.kind === "manual_est"
                      ? "bg-[#EEF2FF] border-[#3B3E95]"
                      : "bg-white border-[#E2E8F0] hover:bg-[#F1F5F9]"
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span
                      aria-hidden="true"
                      className={`w-[18px] h-[18px] rounded-full border-2 inline-flex items-center justify-center shrink-0 ${
                        selection?.kind === "manual_est"
                          ? "border-[#3B3E95] bg-[#3B3E95]"
                          : "border-[#768396] bg-white"
                      }`}
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full bg-white ${
                          selection?.kind === "manual_est" ? "opacity-100" : "opacity-0"
                        }`}
                      />
                    </span>
                    <span className="text-[14px] font-semibold text-[#0F172A]">Input Estimasi</span>
                  </div>
                  <div
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelection({ kind: "manual_est" });
                    }}
                    className="inline-flex items-center border border-[#CBD5E1] rounded-[6px] bg-white overflow-hidden h-[34px] focus-within:border-[#3B3E95] focus-within:ring-[3px] focus-within:ring-[#4F6BED]/20"
                  >
                    <span className="px-2.5 text-[13px] font-semibold text-[#64748B] bg-[#F1F5F9] border-r border-[#E2E8F0] h-full inline-flex items-center">
                      Rp
                    </span>
                    <input
                      id="manual-est-price"
                      type="number"
                      min={0}
                      value={manualPrice}
                      onFocus={() => setSelection({ kind: "manual_est" })}
                      onChange={(e) => {
                        setManualPrice(e.target.value);
                        setSelection({ kind: "manual_est" });
                      }}
                      placeholder="1500000"
                      aria-label="Nominal estimasi manual dalam Rupiah"
                      className="w-[116px] h-full border-0 px-2.5 mono-num text-[13px] font-semibold text-[#0F172A] text-right bg-transparent focus:outline-none"
                    />
                  </div>
                </div>

                <div
                  role="radio"
                  aria-checked={selection?.kind === "manual_quote"}
                  tabIndex={0}
                  onClick={() => setSelection({ kind: "manual_quote" })}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSelection({ kind: "manual_quote" });
                    }
                  }}
                  className={`px-4 py-3 rounded-[8px] border flex items-center gap-3 cursor-pointer transition-colors ${
                    selection?.kind === "manual_quote"
                      ? "bg-[#FEE2E2] border-[#FCA5A5]"
                      : "bg-white border-[#E2E8F0] hover:bg-[#F1F5F9]"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`w-[18px] h-[18px] rounded-full border-2 inline-flex items-center justify-center shrink-0 ${
                      selection?.kind === "manual_quote"
                        ? "border-[#B91C1C] bg-[#B91C1C]"
                        : "border-[#768396] bg-white"
                    }`}
                  >
                    <span
                      className={`w-1.5 h-1.5 rounded-full bg-white ${
                        selection?.kind === "manual_quote" ? "opacity-100" : "opacity-0"
                      }`}
                    />
                  </span>
                  <span className="text-[14px] font-semibold text-[#B91C1C]">Manual Quote (Rp 0)</span>
                </div>
              </div>
            </section>
          </div>

          {/* Right: Collapsible Live Browser & Scrape Log Drawer */}
          {streamOpen && (
            <aside
              aria-label="Live Browser dan Scrape Log"
              className="px-6 py-5 bg-[#F1F5F9] flex flex-col gap-4 min-w-0"
            >
              <LiveBrowserView
                status={liveStatus}
                currentUrl={liveUrl}
                pageTitle={liveTitle}
                stepNum={liveStepNum}
                maxSteps={liveMaxSteps}
                frames={liveFrames}
                steps={liveSteps}
                cursor={liveCursor}
                mjpegUrl={liveSessionId && liveMjpegToken ? api.crawlMjpegUrl(liveSessionId, liveMjpegToken) : null}
                onPause={handlePauseLive}
                onResume={handleResumeLive}
                onStop={handleStopLive}
                controlBusy={controlBusy}
              />
            </aside>
          )}
        </div>

        {/* Sticky Bottom Action Bar */}
        <footer className="px-6 py-4 bg-white border-t border-[#E2E8F0] flex items-center justify-between gap-4 flex-wrap shrink-0">
          <div className="flex items-center gap-6 flex-wrap min-w-0">
            <div className="flex flex-col min-w-0">
              <span className="text-[12px] text-[#64748B]">Terpilih</span>
              <span className="text-[13.5px] font-semibold text-[#0F172A] truncate max-w-[440px]">
                {selectedSummary ? selectedSummary.label : "Belum ada pilihan"}
              </span>
            </div>
            <div className="flex flex-col">
              <span className="text-[12px] text-[#64748B]">Total</span>
              <span className="mono-num text-[16px] font-bold text-[#3B3E95]">
                {selectedSummary ? `${formatRp(selectedSummary.total)} / ${bomItem.unit}` : "—"}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={handleApplyFinal}
            disabled={loading || !selectedSummary || !selectedSummary.valid}
            className="h-[38px] px-5 rounded-[6px] bg-[#3B3E95] hover:bg-[#2B2E73] text-white text-[13.5px] font-semibold disabled:opacity-50 transition-colors"
          >
            Terapkan Harga
          </button>
        </footer>
      </div>
    </div>
  );
}
