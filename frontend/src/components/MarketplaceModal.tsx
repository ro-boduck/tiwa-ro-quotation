"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, Loader2, Search, X } from "lucide-react";
import { api, formatRp } from "@/lib/api";
import { MarketplaceSearchResponse, ProjectBomItem } from "@/lib/types";

interface Props {
  bomItem: ProjectBomItem;
  onClose: () => void;
  onApplied: () => void;
}

export function MarketplaceModal({ bomItem, onClose, onApplied }: Props) {
  const [query, setQuery] = useState(bomItem.item_name);
  const [relaxQuery, setRelaxQuery] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<MarketplaceSearchResponse | null>(null);
  const [shippingCost, setShippingCost] = useState<number>(bomItem.shipping_cost || 0);
  const [saveCatalog, setSaveCatalog] = useState(false);
  const [manualPrice, setManualPrice] = useState<string>(
    bomItem.unit_cost > 0 ? String(bomItem.unit_cost) : ""
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const runSearch = async (relax = relaxQuery) => {
    setLoading(true);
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
      className="fixed inset-0 bg-tiwa-stage/80 z-50 flex items-center justify-center p-4"
    >
      <div className="bg-white border-2 border-tiwa-brand rounded-[24px] max-w-3xl w-full max-h-[90vh] flex flex-col overflow-hidden">
        <div className="px-6 py-4 bg-tiwa-brand text-white flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h3 id="marketplace-modal-title" className="font-bold text-base">
              Pencarian Harga Komponen &amp; Eskalasi
            </h3>
            <p className="text-xs text-tiwa-mutedBrand truncate">{bomItem.item_name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup dialog pencarian harga"
            className="w-10 h-10 inline-flex items-center justify-center rounded-full border border-white/40 hover:bg-white hover:text-tiwa-brand text-white transition-colors"
          >
            <X className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5 text-tiwa-stage">
          <div className="flex flex-col sm:flex-row gap-2">
            <label htmlFor="market-search-input" className="sr-only">
              Kata kunci komponen
            </label>
            <input
              id="market-search-input"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="flex-1 px-3.5 min-h-11 border border-slate-300 rounded-lg text-sm"
              placeholder="Contoh: CNP CDMF SS316"
            />
            <button
              type="button"
              onClick={() => runSearch(false)}
              disabled={loading}
              className="yuga-pill gap-1.5"
            >
              {loading ? (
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
              className="px-4 min-h-[46px] bg-white border border-tiwa-brand text-tiwa-brand hover:bg-tiwa-brand hover:text-white rounded-[90px] text-xs font-medium transition-colors"
            >
              Perluas B2B
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-tiwa-surface p-3.5 border border-tiwa-brand text-sm">
            <div>
              <label htmlFor="shipping-cost-input" className="block text-xs font-bold text-tiwa-stage mb-1">
                Estimasi Ongkir per Satuan (Rp)
              </label>
              <input
                id="shipping-cost-input"
                type="number"
                value={shippingCost}
                onChange={(e) => setShippingCost(Number(e.target.value || 0))}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm tabular-nums bg-white"
              />
            </div>
            <div className="flex items-center gap-2 pt-2 sm:pt-5">
              <input
                id="saveCat"
                type="checkbox"
                checked={saveCatalog}
                onChange={(e) => setSaveCatalog(e.target.checked)}
                className="w-4 h-4 accent-[#393691]"
              />
              <label htmlFor="saveCat" className="text-xs text-tiwa-stage font-medium">
                Simpan harga &amp; URL ke Master Katalog (Opsional, khusus Engineer/Director)
              </label>
            </div>
          </div>

          <div className="p-3 bg-amber-50 border border-amber-700 text-amber-950 text-xs">
            Harga marketplace bersifat referensi pasar indikatif, bukan kuotasi resmi supplier. Gunakan Kuotasi Tertulis Supplier untuk item bernilai tinggi.
          </div>

          {error && (
            <div role="alert" className="p-3 bg-red-50 border-2 border-red-700 text-red-950 text-xs">
              {error}
            </div>
          )}

          {loading && !result && (
            <div className="py-6 text-center text-xs text-tiwa-stage flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-tiwa-brand" aria-hidden="true" />
              <span>Mencari kandidat harga dari katalog dan marketplace...</span>
            </div>
          )}

          {result && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-tiwa-mutedLight">
                <span>
                  Kueri: <code className="font-mono bg-tiwa-surface text-tiwa-brand px-1.5 py-0.5 rounded">{result.query_used}</code>
                </span>
                <span className="tabular-nums font-semibold text-tiwa-stage">
                  Tier {result.tier_used} ({result.from_cache ? "Cache 14 Hari" : "Live"})
                </span>
              </div>

              <div className="space-y-2.5">
                {result.candidates.map((cand, idx) => (
                  <div
                    key={idx}
                    className={`p-3.5 border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      cand.is_anomaly ? "border-2 border-red-700 bg-red-50/70" : "border-tiwa-brand bg-white"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="font-bold text-sm text-tiwa-stage">{cand.title}</div>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-tiwa-mutedLight">
                        <span>Toko: {cand.store_name}</span>
                        <span>Lokasi: {cand.location}</span>
                        {cand.decision_confidence != null && (
                          <span className="px-2 py-0.5 bg-tiwa-brand text-white font-semibold tabular-nums">
                            Decision 1: {(cand.decision_confidence * 100).toFixed(0)}% valid
                          </span>
                        )}
                        <a
                          href={cand.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-tiwa-brand hover:underline inline-flex items-center gap-1 font-bold"
                        >
                          <span>Buka Tautan</span>
                          <ExternalLink className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                        </a>
                      </div>
                      {cand.is_anomaly && cand.anomaly_reason && (
                        <div className="text-xs text-red-900 flex items-center gap-1.5 font-bold">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                          <span>{cand.anomaly_reason}</span>
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <div className="text-right">
                        <div className="font-semibold text-tiwa-brand tabular-nums">
                          {cand.price > 0 ? formatRp(cand.price) : "Cek Browser"}
                        </div>
                        <div className="text-[11px] text-tiwa-mutedLight">per {bomItem.unit}</div>
                      </div>
                      {cand.price > 0 && (
                        <button
                          type="button"
                          onClick={() => handleApply(cand.price, cand.url, "MARKETPLACE")}
                          className="px-4 min-h-[40px] bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border-2 border-tiwa-brand rounded-[90px] text-xs font-medium inline-flex items-center gap-1 transition-colors"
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
                <div className="pt-3 border-t border-tiwa-brand space-y-2">
                  <h4 className="text-xs font-bold text-tiwa-stage">
                    Substitusi Setara (Or Equal) dari Master Database
                  </h4>
                  <div className="grid grid-cols-1 gap-2">
                    {result.or_equal_substitutes.map((sub) => (
                      <div
                        key={sub.id}
                        className="p-2.5 bg-tiwa-surface border border-tiwa-brand flex items-center justify-between gap-2 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-tiwa-stage">{sub.standard_name}</div>
                          <div className="text-tiwa-mutedLight font-mono">{sub.sku_code}</div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="font-bold tabular-nums text-tiwa-brand">{formatRp(sub.unit_cost)}</span>
                          <button
                            type="button"
                            onClick={() => handleApply(sub.unit_cost, sub.source_url, "CATALOG")}
                            className="px-3.5 min-h-[36px] bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border border-tiwa-brand rounded-[90px] text-xs font-medium transition-colors"
                          >
                            Pakai Setara
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="pt-3 border-t border-tiwa-brand flex flex-col sm:flex-row items-stretch sm:items-end justify-between gap-3">
                <div className="flex-1">
                  <label htmlFor="manual-est-price" className="block text-xs font-bold text-tiwa-stage mb-1">
                    Input Harga Manual / Lot Estimasi [ESTIMASI] (Rp)
                  </label>
                  <input
                    id="manual-est-price"
                    type="number"
                    value={manualPrice}
                    onChange={(e) => setManualPrice(e.target.value)}
                    placeholder="Contoh: 1500000"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm tabular-nums"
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
                    className="px-4 min-h-[42px] bg-tiwa-brand hover:bg-white text-white hover:text-tiwa-brand border-2 border-tiwa-brand rounded-[90px] text-xs font-medium transition-colors"
                  >
                    Simpan [ESTIMASI]
                  </button>
                  <button
                    type="button"
                    onClick={() => handleApply(0, null, "NEEDS_MANUAL_QUOTE")}
                    className="px-3.5 min-h-[42px] bg-red-50 text-red-900 border border-red-700 rounded-[90px] text-xs font-bold hover:bg-red-100"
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
