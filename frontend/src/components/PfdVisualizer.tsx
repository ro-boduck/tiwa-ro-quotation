"use client";

import DOMPurify from "dompurify";
import { useEffect, useState } from "react";
import { Download, FileCode2, Loader2, RefreshCw } from "lucide-react";
import { api, downloadExport, getAuthToken } from "@/lib/api";
import { Project } from "@/lib/types";

interface Props {
  project: Project;
  onProjectUpdated: (p: Project, feedbackText?: string) => void;
}

const MODULE_LABELS: { key: string; label: string }[] = [
  { key: "h2s_aeration", label: "H2S Aerator" },
  { key: "coagulant_dosing", label: "PAC Coagulant" },
  { key: "oxidant_dosing", label: "Oxidant Dosing" },
  { key: "sand_filter", label: "Silica Sand Filter" },
  { key: "manganese_filter", label: "Manganese Filter" },
  { key: "carbon_filter", label: "Activated Carbon Filter" },
  { key: "sbs_dechlorination", label: "SBS Dechlorination" },
  { key: "softener_filter", label: "Water Softener (Resin)" },
  { key: "uf_system", label: "Ultrafiltration (UF)" },
  { key: "antiscalant_dosing", label: "Antiscalant Dosing" },
  { key: "cip_system", label: "CIP Cleaning System" },
  { key: "ozone_generator", label: "Ozone Generator" },
  { key: "product_tank", label: "RO Product Tank" },
  { key: "distribution_pump", label: "Distribution Pumps" },
  { key: "uv_sterilizer", label: "UV Sterilizer" },
  { key: "post_chlorine_dosing", label: "Post-Chlorine Dosing" },
];

export function PfdVisualizer({ project, onProjectUpdated }: Props) {
  const [svgMarkup, setSvgMarkup] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [togglingKey, setTogglingKey] = useState<string | null>(null);

  const loadSvg = async () => {
    setLoading(true);
    setError(null);
    try {
      const token = getAuthToken();
      const res = await fetch(`/api/projects/${project.id}/export/pfd.svg?t=${Date.now()}`, {
        cache: "no-store",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      setSvgMarkup(await res.text());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal memuat diagram PFD");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSvg();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    project.id,
    project.updated_at,
    JSON.stringify(project.active_modules_json),
    Boolean(project.field_notes_json?.include_distribution_system),
  ]);

  const toggleModule = async (key: string, label: string) => {
    setTogglingKey(key);
    try {
      const nextActive = !project.active_modules_json?.[key];
      const nextMods = {
        ...project.active_modules_json,
        [key]: nextActive,
      };
      const updated = await api.updateProject(project.id, {
        active_modules_json: nextMods,
      });
      onProjectUpdated(updated, `${label} ${nextActive ? "diaktifkan" : "dinonaktifkan"} di PFD`);
    } finally {
      setTogglingKey(null);
    }
  };

  return (
    <div className="space-y-5">
      <section className="tiwa-card space-y-4">
        <div className="tiwa-card-head">
          <h3 className="tiwa-card-title">Sakelar Blok P&amp;ID / PFD</h3>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadSvg}
              disabled={loading}
              className="tiwa-secondary-btn min-h-[38px]"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Muat Ulang</span>
            </button>
            <button
              type="button"
              onClick={() => downloadExport(project.id, "pfd.drawio").catch((e) => setError(e instanceof Error ? e.message : "Gagal mengunduh .drawio"))}
              className="tiwa-secondary-btn min-h-[38px]"
            >
              <FileCode2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Unduh .drawio</span>
            </button>
            <button
              type="button"
              onClick={() => downloadExport(project.id, "pfd.png").catch((e) => setError(e instanceof Error ? e.message : "Gagal mengunduh PNG"))}
              className="tiwa-primary-btn min-h-[38px]"
            >
              <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Unduh PNG</span>
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {MODULE_LABELS.map((m) => {
            const active = Boolean(project.active_modules_json?.[m.key]);
            const isToggling = togglingKey === m.key;
            return (
              <button
                type="button"
                key={m.key}
                aria-pressed={active}
                disabled={isToggling}
                onClick={() => toggleModule(m.key, m.label)}
                className={`px-3 min-h-[36px] rounded-[8px] text-[12.5px] border transition-colors inline-flex items-center gap-1.5 ${
                  active
                    ? "bg-[#EEF2FF] text-[#3B3E95] border-transparent font-semibold"
                    : "bg-white text-[#475569] border-[#E2E8F0] hover:border-[#CBD5E1] font-medium"
                }`}
              >
                {isToggling && <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />}
                <span>{m.label}</span>
                <span className="text-[11px] opacity-80">{active ? "Aktif" : "Nonaktif"}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="tiwa-card p-4 overflow-x-auto">
        {loading && !svgMarkup ? (
          <div className="h-64 flex items-center justify-center gap-2 text-sm text-[#475569]">
            <Loader2 className="w-5 h-5 animate-spin text-[#3B3E95]" aria-hidden="true" />
            <span>Merakit skematik PFD...</span>
          </div>
        ) : error ? (
          <div className="h-40 flex flex-col items-center justify-center gap-3 text-sm text-[#B91C1C]">
            <span>Gagal memuat diagram PFD: {error}</span>
            <button type="button" onClick={loadSvg} className="tiwa-secondary-btn">
              Muat Ulang Diagram
            </button>
          </div>
        ) : (
          <div
            className="min-w-[820px]"
            dangerouslySetInnerHTML={{
              __html: DOMPurify.sanitize(svgMarkup, { USE_PROFILES: { svg: true } }),
            }}
          />
        )}
      </section>
    </div>
  );
}
