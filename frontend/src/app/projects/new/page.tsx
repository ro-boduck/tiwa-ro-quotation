"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, CheckCircle2, FileUp, Loader2 } from "lucide-react";
import { api } from "@/lib/api";

type UploadFeedback = {
  status: "idle" | "uploading" | "success" | "error";
  fileName: string | null;
  title: string | null;
  detail: string | null;
};

const IDLE_FEEDBACK: UploadFeedback = {
  status: "idle",
  fileName: null,
  title: null,
  detail: null,
};

function renderUploadStatusCard(opts: {
  inputId: string;
  accept: string;
  title: string;
  subtitle: string;
  idleAction: string;
  feedback: UploadFeedback;
  onFileSelected: (file: File) => void;
}) {
  const { status, fileName, title: statusTitle, detail } = opts.feedback;
  const containerStyle =
    status === "uploading"
      ? "border-2 border-solid border-tiwa-brand bg-tiwa-surface"
      : status === "success"
      ? "border-2 border-solid border-emerald-700 bg-emerald-50/70"
      : status === "error"
      ? "border-2 border-solid border-red-700 bg-red-50/80"
      : "border-2 border-dashed border-tiwa-border bg-tiwa-surface/50 hover:border-tiwa-brand hover:bg-tiwa-surface";

  return (
    <label
      htmlFor={opts.inputId}
      className={`p-5 rounded-[20px] transition-colors flex flex-col justify-between gap-3 ${containerStyle}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          {status === "uploading" ? (
            <Loader2 className="w-5 h-5 text-tiwa-brand animate-spin shrink-0 mt-0.5" aria-hidden="true" />
          ) : status === "success" ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-800 shrink-0 mt-0.5" strokeWidth={2} aria-hidden="true" />
          ) : status === "error" ? (
            <AlertCircle className="w-5 h-5 text-red-800 shrink-0 mt-0.5" strokeWidth={2} aria-hidden="true" />
          ) : (
            <FileUp className="w-5 h-5 shrink-0 mt-0.5 text-tiwa-brand" strokeWidth={1.75} aria-hidden="true" />
          )}
          <div className="min-w-0">
            <div className="font-bold text-sm text-tiwa-stage">{opts.title}</div>
            <div className="text-xs text-tiwa-mutedLight mt-0.5">{opts.subtitle}</div>
          </div>
        </div>

        <span
          className={`px-2.5 py-0.5 text-[11px] font-bold border shrink-0 ${
            status === "uploading"
              ? "bg-tiwa-brand text-white border-tiwa-brand"
              : status === "success"
              ? "bg-emerald-100 text-emerald-900 border-emerald-700"
              : status === "error"
              ? "bg-red-100 text-red-900 border-red-700"
              : "bg-white text-tiwa-brand border-tiwa-brand"
          }`}
        >
          {status === "uploading"
            ? "MEMPROSES"
            : status === "success"
            ? "BERHASIL"
            : status === "error"
            ? "GAGAL"
            : "SIAP UNGGAH"}
        </span>
      </div>

      {status !== "idle" && (
        <div
          role={status === "error" ? "alert" : "status"}
          aria-live="polite"
          className={`p-3 border text-xs space-y-1 ${
            status === "uploading"
              ? "bg-white border-tiwa-brand text-tiwa-stage"
              : status === "success"
              ? "bg-white border-emerald-700 text-emerald-950"
              : "bg-white border-red-700 text-red-950"
          }`}
        >
          {statusTitle && <div className="font-bold">{statusTitle}</div>}
          {fileName && (
            <div className="font-mono text-[11px] text-tiwa-stage break-words">{fileName}</div>
          )}
          {detail && <div className="text-tiwa-mutedLight tabular-nums">{detail}</div>}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1 text-xs">
        <span className="font-bold text-tiwa-brand underline underline-offset-4">
          {status === "uploading"
            ? "Sedang membaca dokumen..."
            : status === "success"
            ? "Ganti File"
            : status === "error"
            ? "Unggah Ulang"
            : opts.idleAction}
        </span>
        <span className="text-tiwa-mutedLight font-mono">{opts.accept}</span>
      </div>

      <input
        id={opts.inputId}
        type="file"
        accept={opts.accept}
        disabled={status === "uploading"}
        className="sr-only"
        onChange={(e) => {
          const picked = e.target.files?.[0] || null;
          e.currentTarget.value = "";
          if (picked) opts.onFileSelected(picked);
        }}
      />
    </label>
  );
}

export default function NewProjectPage() {
  const router = useRouter();
  const [proposalNo, setProposalNo] = useState("BWRO 106/XI/2026");
  const [clientName, setClientName] = useState("RESORT BALI BARU");
  const [attnName, setAttnName] = useState("Chief Engineering");
  const [projectDate, setProjectDate] = useState("18 NOVEMBER 2026");
  const [systemType, setSystemType] = useState<"BWRO" | "SWRO">("BWRO");
  const [capacityCmd, setCapacityCmd] = useState<number>(96);
  const [rawTds, setRawTds] = useState<number>(2000);
  const [pricingMode, setPricingMode] = useState<"TIWA_ACTUAL" | "SDD_STANDARD">("TIWA_ACTUAL");

  const [turbidity, setTurbidity] = useState<number>(1.5);
  const [ph, setPh] = useState<number>(7.4);
  const [chlorine, setChlorine] = useState<number>(0.15);
  const [chloridePpm, setChloridePpm] = useState<number | "">("");
  const [silicaPpm, setSilicaPpm] = useState<number | "">("");
  const [sdiVal, setSdiVal] = useState<number | "">("");
  const [temperatureC, setTemperatureC] = useState<number>(28);
  const [h2sPpm, setH2sPpm] = useState<number>(0);
  const [sourceWaterType, setSourceWaterType] = useState<string>("BOREHOLE");
  const [hardness, setHardness] = useState<number>(85);
  const [ironPpm, setIronPpm] = useState<number>(0.05);
  const [manganesePpm, setManganesePpm] = useState<number>(0.02);
  const [coliform, setColiform] = useState<number>(0);
  const [dataVerified, setDataVerified] = useState<boolean>(false);

  const [feedFlow, setFeedFlow] = useState<number>(8.0);
  const [productFlow, setProductFlow] = useState<number>(4.0);
  const [recoveryPct, setRecoveryPct] = useState<number>(50.0);
  const [feedPressureBar, setFeedPressureBar] = useState<number>(12.0);
  const [permeateTds, setPermeateTds] = useState<number>(18.39);
  const [membraneModel, setMembraneModel] = useState("BW30 PRO-400");
  const [membraneQty, setMembraneQty] = useState<number>(4);
  const [pvQty, setPvQty] = useState<number>(1);
  const [elementsPerPv, setElementsPerPv] = useState<number>(4);

  const [powerSupply, setPowerSupply] = useState("3ph_380v");
  const [isCoastal, setIsCoastal] = useState(false);
  const [includeDist, setIncludeDist] = useState(true);

  const [rulePreview, setRulePreview] = useState<{
    active_modules: Record<string, boolean>;
    wetted_material: string;
    reasons: string[];
    engineering_warnings?: string[];
    missing_critical_params?: string[];
    recommended_filter_media?: {
      module_key: string;
      stage_name: string;
      vessel_spec: string;
      valve_type: string;
      media_name: string;
      estimated_qty: number;
      unit: string;
      trigger_reason: string;
    }[];
  } | null>(null);
  const [ruleLoading, setRuleLoading] = useState(true);
  const [activeModules, setActiveModules] = useState<Record<string, boolean> | null>(null);

  const [extracting, setExtracting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [labFilePath, setLabFilePath] = useState<string | null>(null);
  const [waveFeedback, setWaveFeedback] = useState<UploadFeedback>(IDLE_FEEDBACK);
  const [labFeedback, setLabFeedback] = useState<UploadFeedback>(IDLE_FEEDBACK);
  const [flashWaveSection, setFlashWaveSection] = useState(false);
  const [flashLabSection, setFlashLabSection] = useState(false);

  const triggerSectionFlash = (target: "wave" | "lab") => {
    if (target === "wave") {
      setFlashWaveSection(false);
      setTimeout(() => setFlashWaveSection(true), 10);
      setTimeout(() => setFlashWaveSection(false), 950);
    } else {
      setFlashLabSection(false);
      setTimeout(() => setFlashLabSection(true), 10);
      setTimeout(() => setFlashLabSection(false), 950);
    }
  };

  const applyWaveData = (p: Record<string, unknown>, fallbackName: string) => {
    const fFlow = Number(p.feed_flow_m3h || 8);
    const pFlow = Number(p.product_flow_m3h || 4);
    const rec = Number(p.recovery_pct || 50);
    const press = Number(p.feed_pressure_bar || 12);
    const tds = Number(p.feed_tds_ppm || 2000);
    const permTds = Number(p.permeate_tds_ppm || 20);
    const mModel = String(p.membrane_model || "BW30 PRO-400");
    const mQty = Number(p.membrane_qty || 4);
    const vessels = Number(p.pv_qty || 1);
    const elsPerPv = Number(p.elements_per_pv || 4);
    const capDay = Math.round(pFlow * 24);

    setFeedFlow(fFlow);
    setProductFlow(pFlow);
    setRecoveryPct(rec);
    setFeedPressureBar(press);
    setRawTds(tds);
    setPermeateTds(permTds);
    setMembraneModel(mModel);
    setMembraneQty(mQty);
    setPvQty(vessels);
    setElementsPerPv(elsPerPv);
    setCapacityCmd(capDay);
    triggerSectionFlash("wave");

    setWaveFeedback({
      status: "success",
      fileName: String(p.uploaded_filename || fallbackName),
      title: "Upload & Ekstraksi WAVE Berhasil",
      detail: `Membran ${mModel} (${mQty} pcs / ${vessels} PV) | Product ${pFlow} m³/jam (${capDay} m³/hari) | Recovery ${rec}% | Feed TDS ${tds} ppm`,
    });
  };

  const applyLabData = (l: Record<string, unknown>, fallbackName: string) => {
    if (l.tds_ppm != null) setRawTds(Number(l.tds_ppm));
    if (l.turbidity_ntu != null) setTurbidity(Number(l.turbidity_ntu));
    if (l.ph != null) setPh(Number(l.ph));
    if (l.chlorine_ppm != null) setChlorine(Number(l.chlorine_ppm));
    if (l.chloride_ppm != null) setChloridePpm(Number(l.chloride_ppm));
    if (l.silica_ppm != null) setSilicaPpm(Number(l.silica_ppm));
    if (l.sdi != null) setSdiVal(Number(l.sdi));
    if (l.temperature_c != null) setTemperatureC(Number(l.temperature_c));
    if (l.h2s_ppm != null) setH2sPpm(Number(l.h2s_ppm));
    if (l.source_water_type) setSourceWaterType(String(l.source_water_type));
    if (l.hardness_ppm != null) setHardness(Number(l.hardness_ppm));
    if (l.iron_ppm != null) setIronPpm(Number(l.iron_ppm));
    if (l.manganese_ppm != null) setManganesePpm(Number(l.manganese_ppm));
    if (l.coliform_cfu != null) setColiform(Number(l.coliform_cfu));
    if (l.lab_image_path) setLabFilePath(String(l.lab_image_path));
    triggerSectionFlash("lab");

    const matched = Number(l.matched_fields_count ?? 0);
    const summaryParts = [
      l.lab_name ? String(l.lab_name) : null,
      l.tds_ppm != null ? `TDS ${l.tds_ppm} ppm` : null,
      l.chloride_ppm != null ? `Cl- ${l.chloride_ppm} ppm` : null,
      l.silica_ppm != null ? `SiO2 ${l.silica_ppm} ppm` : null,
      l.turbidity_ntu != null ? `Turbidity ${l.turbidity_ntu} NTU` : null,
      l.ph != null ? `pH ${l.ph}` : null,
      l.hardness_ppm != null ? `Hardness ${l.hardness_ppm} ppm` : null,
    ].filter(Boolean);

    setLabFeedback({
      status: "success",
      fileName: String(l.uploaded_filename || fallbackName),
      title: `Upload & Ekstraksi Uji Lab Berhasil (${matched} parameter)`,
      detail: summaryParts.join(" | ") || "Parameter lab diterapkan ke formulir.",
    });
  };

  const refreshRules = async () => {
    setRuleLoading(true);
    try {
      const res = await api.evaluateRules({
        lab_params: {
          tds_ppm: rawTds,
          turbidity_ntu: turbidity,
          ph,
          chlorine_ppm: chlorine,
          chloride_ppm: chloridePpm === "" ? null : chloridePpm,
          silica_ppm: silicaPpm === "" ? null : silicaPpm,
          sdi: sdiVal === "" ? null : sdiVal,
          temperature_c: temperatureC,
          h2s_ppm: h2sPpm,
          source_water_type: sourceWaterType,
          hardness_ppm: hardness,
          iron_ppm: ironPpm,
          manganese_ppm: manganesePpm,
          coliform_cfu: coliform,
        },
        projection_params: {
          feed_tds_ppm: rawTds,
          feed_flow_m3h: feedFlow,
          recovery_pct: recoveryPct,
          system_type: systemType,
          lsi: 0,
        },
        field_notes: { is_coastal_corrosive: isCoastal, include_distribution_system: includeDist },
      });
      setRulePreview(res);
      setActiveModules(res.active_modules);
    } catch {
      // Unauthenticated before login; rule preview will re-run after login event
    } finally {
      setRuleLoading(false);
    }
  };

  useEffect(() => {
    refreshRules();
    const onAuthChanged = () => refreshRules();
    window.addEventListener("tiwa-auth-changed", onAuthChanged);
    return () => window.removeEventListener("tiwa-auth-changed", onAuthChanged);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    rawTds,
    turbidity,
    chlorine,
    chloridePpm,
    silicaPpm,
    sdiVal,
    temperatureC,
    h2sPpm,
    sourceWaterType,
    systemType,
    recoveryPct,
    hardness,
    ironPpm,
    manganesePpm,
    coliform,
    feedFlow,
    isCoastal,
    includeDist,
  ]);

  const applySampleWave = async (key: "finns" | "parewa") => {
    setExtracting(true);
    setError(null);
    const sampleName =
      key === "parewa"
        ? "SUMMARY Export Projection Parewa Catering BWRO 6 CMD 2000 ppm.pdf"
        : "SUMMARY export Projection Finns Beach Club VIP Area BWRO 96 CMD 2000 ppm.pdf";
    setWaveFeedback({
      status: "uploading",
      fileName: sampleName,
      title: "Memuat & mengekstrak sample WAVE...",
      detail: "Membaca debit, recovery, tekanan, dan konfigurasi membran",
    });
    try {
      const p = await api.extractSampleWave(key);
      applyWaveData(p, sampleName);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal memuat sample WAVE";
      setError(msg);
      setWaveFeedback({
        status: "error",
        fileName: sampleName,
        title: "Gagal Memuat Sample WAVE",
        detail: msg,
      });
    } finally {
      setExtracting(false);
    }
  };

  const applySampleLab = async () => {
    setExtracting(true);
    setError(null);
    const sampleName = "sample_lab_finns.png";
    setLabFeedback({
      status: "uploading",
      fileName: sampleName,
      title: "Mengekstrak sample Uji Lab Air...",
      detail: "Mengekstrak parameter air baku dengan Gemini 3.5 Flash Lite",
    });
    try {
      const l = await api.extractSampleLab();
      const matched = Number(l.matched_fields_count ?? 0);
      if (matched <= 0) {
        setLabFeedback({
          status: "error",
          fileName: sampleName,
          title: "Gagal Membaca Parameter Uji Lab",
          detail:
            "Tidak ada angka parameter kualitas air yang terbaca dari dokumen sample ini.",
        });
      } else {
        applyLabData(l, sampleName);
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal memuat sample Uji Lab";
      setError(msg);
      setLabFeedback({
        status: "error",
        fileName: sampleName,
        title: "Gagal Memuat Sample Uji Lab",
        detail: msg,
      });
    } finally {
      setExtracting(false);
    }
  };

  const handleFileExtract = async (projFile: File | null, labFile: File | null) => {
    if (!projFile && !labFile) return;
    setExtracting(true);
    setError(null);
    if (projFile) {
      setWaveFeedback({
        status: "uploading",
        fileName: projFile.name,
        title: "Mengunggah & mengekstrak Summary WAVE...",
        detail: "Membaca debit, recovery, tekanan, dan konfigurasi membran",
      });
    }
    if (labFile) {
      setLabFeedback({
        status: "uploading",
        fileName: labFile.name,
        title: "Mengunggah & mengekstrak Hasil Uji Lab...",
        detail: "Mengekstrak parameter air baku dengan Gemini 3.5 Flash Lite",
      });
    }
    try {
      const fd = new FormData();
      if (projFile) fd.append("projection_file", projFile);
      if (labFile) fd.append("lab_file", labFile);
      const res = await api.extractDocuments(fd);
      if (projFile) {
        const p = res.projection_params;
        const matched = Number(p?.matched_fields_count ?? 0);
        if (!p || matched <= 0) {
          const msg =
            "Tidak ditemukan parameter debit/membran/recovery pada file ini. Pastikan file adalah Summary Export DuPont WAVE (.pdf atau .xlsx).";
          setWaveFeedback({
            status: "error",
            fileName: projFile.name,
            title: "Gagal Mengenali Parameter WAVE",
            detail: msg,
          });
          setError(`${projFile.name}: ${msg}`);
        } else {
          applyWaveData(p, projFile.name);
        }
      }
      if (labFile) {
        const l = res.lab_params;
        const matched = Number(l?.matched_fields_count ?? 0);
        if (!l || matched <= 0) {
          const msg =
            "Tidak ada angka parameter kualitas air (TDS, Turbidity, pH, Hardness) yang terbaca dari file ini. Gunakan foto/PDF yang lebih jelas atau isi kolom di bawah secara manual.";
          setLabFeedback({
            status: "error",
            fileName: labFile.name,
            title: "Gagal Membaca Parameter Uji Lab",
            detail: msg,
          });
          setError(`${labFile.name}: ${msg}`);
        } else {
          applyLabData(l, labFile.name);
        }
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal mengekstrak dokumen";
      setError(msg);
      if (projFile) {
        setWaveFeedback({
          status: "error",
          fileName: projFile.name,
          title: "Upload Dokumen WAVE Gagal",
          detail: msg,
        });
      }
      if (labFile) {
        setLabFeedback({
          status: "error",
          fileName: labFile.name,
          title: "Upload Dokumen Uji Lab Gagal",
          detail: msg,
        });
      }
    } finally {
      setExtracting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createProject({
        proposal_no: proposalNo,
        client_name: clientName,
        attn_name: attnName,
        project_date: projectDate,
        system_type: systemType,
        capacity_m3_day: capacityCmd,
        raw_tds_ppm: rawTds,
        pricing_mode: pricingMode,
        lab_params_json: {
          tds_ppm: rawTds,
          turbidity_ntu: turbidity,
          ph,
          chlorine_ppm: chlorine,
          chloride_ppm: chloridePpm === "" ? null : chloridePpm,
          silica_ppm: silicaPpm === "" ? null : silicaPpm,
          sdi: sdiVal === "" ? null : sdiVal,
          temperature_c: temperatureC,
          h2s_ppm: h2sPpm,
          source_water_type: sourceWaterType,
          hardness_ppm: hardness,
          iron_ppm: ironPpm,
          manganese_ppm: manganesePpm,
          coliform_cfu: coliform,
          lab_image_path: labFilePath,
        },
        projection_params_json: {
          feed_flow_m3h: feedFlow,
          product_flow_m3h: productFlow,
          recovery_pct: recoveryPct,
          feed_pressure_bar: feedPressureBar,
          feed_tds_ppm: rawTds,
          permeate_tds_ppm: permeateTds,
          membrane_model: membraneModel,
          membrane_qty: membraneQty,
          pv_qty: pvQty,
          elements_per_pv: elementsPerPv,
        },
        field_notes_json: {
          power_supply: powerSupply,
          is_coastal_corrosive: isCoastal,
          product_tank_included: true,
          product_tank_capacity_l: 2000,
          product_tank_qty: Math.max(1, Math.ceil(capacityCmd / 20)),
          include_distribution_system: includeDist,
        },
        active_modules_json: activeModules,
        auto_generate_bom: true,
        data_verified_by_engineer: dataVerified,
      });
      router.push(`/projects/${created.id}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Gagal membuat proyek baru");
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      {/* Band 1: Midnight Indigo Stage Header */}
      <section className="bg-tiwa-stage text-white py-12 sm:py-16">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-3xl space-y-3">
            <h1 className="yuga-statement-inner text-white">
              SUSUN BOM &amp; PENAWARAN BARU
            </h1>
            <p className="text-sm sm:text-base text-tiwa-mutedDark">
              Unggah dokumen proyeksi WAVE serta hasil lab air baku untuk memilih modul proses dan material pompa secara otomatis.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            <button
              type="button"
              disabled={extracting}
              onClick={() => applySampleWave("finns")}
              className="px-4 min-h-[44px] bg-tiwa-brand text-white hover:bg-white hover:text-tiwa-brand border border-white rounded-[90px] text-xs sm:text-sm font-normal transition-colors"
            >
              Muat Sample Finns 96 CMD
            </button>
            <button
              type="button"
              disabled={extracting}
              onClick={() => applySampleWave("parewa")}
              className="px-4 min-h-[44px] bg-tiwa-brand text-white hover:bg-white hover:text-tiwa-brand border border-white rounded-[90px] text-xs sm:text-sm font-normal transition-colors"
            >
              Muat Sample Parewa 6 CMD
            </button>
            <button
              type="button"
              disabled={extracting}
              onClick={applySampleLab}
              className="px-4 min-h-[44px] bg-tiwa-brand text-white hover:bg-white hover:text-tiwa-brand border border-white rounded-[90px] text-xs sm:text-sm font-normal transition-colors"
            >
              Muat Sample Uji Lab
            </button>
          </div>
        </div>
      </section>

      {/* Band 2: Exhibition White Wizard Workbench */}
      <div className="max-w-[1440px] mx-auto px-4 sm:px-[30px] py-10 sm:py-14 space-y-10">
        {error && (
          <div role="alert" className="p-4 bg-red-50 border-2 border-red-700 text-xs sm:text-sm text-red-950 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {/* Document Upload Box */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {renderUploadStatusCard({
            inputId: "wave-upload-input",
            accept: ".pdf,.xlsx,.xlsm",
            title: "Upload Summary WAVE (.pdf / .xlsx)",
            subtitle: "Mengisi debit, recovery, tekanan & jumlah membran",
            idleAction: "Pilih File .pdf / .xlsx",
            feedback: waveFeedback,
            onFileSelected: (f) => handleFileExtract(f, null),
          })}

          {renderUploadStatusCard({
            inputId: "lab-upload-input",
            accept: ".pdf,.png,.jpg,.jpeg",
            title: "Upload Hasil Uji Lab Air (.pdf / .png / .jpg)",
            subtitle: "Ekstraksi parameter air baku dari dokumen lab",
            idleAction: "Pilih File .pdf / .png / .jpg",
            feedback: labFeedback,
            onFileSelected: (f) => handleFileExtract(null, f),
          })}
        </div>

        {/* Identity & Context */}
        <section className="border-t-2 border-tiwa-brand pt-6 space-y-4">
          <h2 className="font-bold text-tiwa-brand text-lg sm:text-xl">
            Identitas Proyek &amp; Rumus Komersial
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div>
              <label htmlFor="prop-no" className="block font-bold text-tiwa-stage mb-1">Nomor Proposal</label>
              <input id="prop-no" value={proposalNo} onChange={(e) => setProposalNo(e.target.value)} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg font-mono" required />
            </div>
            <div>
              <label htmlFor="client-name" className="block font-bold text-tiwa-stage mb-1">Nama Klien</label>
              <input id="client-name" value={clientName} onChange={(e) => setClientName(e.target.value)} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg" required />
            </div>
            <div>
              <label htmlFor="attn-name" className="block font-bold text-tiwa-stage mb-1">UP / Attn</label>
              <input id="attn-name" value={attnName} onChange={(e) => setAttnName(e.target.value)} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label htmlFor="prop-date" className="block font-bold text-tiwa-stage mb-1">Tanggal Proposal</label>
              <input id="prop-date" value={projectDate} onChange={(e) => setProjectDate(e.target.value)} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label htmlFor="sys-type" className="block font-bold text-tiwa-stage mb-1">Jenis Sistem</label>
              <select id="sys-type" value={systemType} onChange={(e) => setSystemType(e.target.value as "BWRO" | "SWRO")} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg bg-white">
                <option value="BWRO">BWRO (Brackish Water RO)</option>
                <option value="SWRO">SWRO (Sea Water RO)</option>
              </select>
            </div>
            <div>
              <label htmlFor="cap-cmd" className="block font-bold text-tiwa-stage mb-1">Target Kapasitas (m³/hari)</label>
              <input id="cap-cmd" type="number" value={capacityCmd} onChange={(e) => setCapacityCmd(Number(e.target.value || 0))} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg tabular-nums" />
            </div>
            <div>
              <label htmlFor="raw-tds" className="block font-bold text-tiwa-stage mb-1">Raw Water TDS (ppm)</label>
              <input id="raw-tds" type="number" value={rawTds} onChange={(e) => setRawTds(Number(e.target.value || 0))} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg tabular-nums" />
            </div>
            <div>
              <label htmlFor="pricing-mode" className="block font-bold text-tiwa-stage mb-1">Mode Rumus Harga</label>
              <select id="pricing-mode" value={pricingMode} onChange={(e) => setPricingMode(e.target.value as "TIWA_ACTUAL" | "SDD_STANDARD")} className="w-full px-3 py-2.5 border border-slate-300 rounded-lg bg-white">
                <option value="TIWA_ACTUAL">Aktual TiWA (Instalasi Terpisah)</option>
                <option value="SDD_STANDARD">Standar SDD (1 Paket Lump-Sum)</option>
              </select>
            </div>
          </div>
        </section>

        {/* Lab + Projection */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          <section
            className={`border-t-2 border-tiwa-brand pt-6 space-y-4 ${
              flashLabSection ? "animate-flash-confirm" : ""
            }`}
          >
            <h2 className="font-bold text-tiwa-brand text-lg">
              Parameter Air Baku (Lab)
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label htmlFor="turb-ntu" className="block font-bold text-tiwa-stage mb-1">Turbidity (NTU)</label>
                <input id="turb-ntu" type="number" step="0.1" value={turbidity} onChange={(e) => setTurbidity(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="ph-val" className="block font-bold text-tiwa-stage mb-1">pH</label>
                <input id="ph-val" type="number" step="0.1" value={ph} onChange={(e) => setPh(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="chl-ppm" className="block font-bold text-tiwa-stage mb-1">Chlorine (ppm)</label>
                <input id="chl-ppm" type="number" step="0.01" value={chlorine} onChange={(e) => setChlorine(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="hard-ppm" className="block font-bold text-tiwa-stage mb-1">Hardness CaCO3 / Kapur (ppm)</label>
                <input id="hard-ppm" type="number" value={hardness} onChange={(e) => setHardness(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="iron-ppm" className="block font-bold text-tiwa-stage mb-1">Besi / Iron Fe (ppm)</label>
                <input id="iron-ppm" type="number" step="0.01" value={ironPpm} onChange={(e) => setIronPpm(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="mn-ppm" className="block font-bold text-tiwa-stage mb-1">Mangan / Mn (ppm)</label>
                <input id="mn-ppm" type="number" step="0.01" value={manganesePpm} onChange={(e) => setManganesePpm(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="coli-cfu" className="block font-bold text-tiwa-stage mb-1">Coliform (CFU/100ml)</label>
                <input id="coli-cfu" type="number" value={coliform} onChange={(e) => setColiform(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="cl-ion" className="block font-bold text-tiwa-stage mb-1">Chloride Cl- (ppm)</label>
                <input id="cl-ion" type="number" placeholder="Opsional" value={chloridePpm} onChange={(e) => setChloridePpm(e.target.value === "" ? "" : Number(e.target.value))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="silica-ion" className="block font-bold text-tiwa-stage mb-1">Silica SiO2 (ppm)</label>
                <input id="silica-ion" type="number" step="0.1" placeholder="Opsional" value={silicaPpm} onChange={(e) => setSilicaPpm(e.target.value === "" ? "" : Number(e.target.value))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="sdi-val" className="block font-bold text-tiwa-stage mb-1">SDI (15 min)</label>
                <input id="sdi-val" type="number" step="0.1" placeholder="Opsional" value={sdiVal} onChange={(e) => setSdiVal(e.target.value === "" ? "" : Number(e.target.value))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="temp-c" className="block font-bold text-tiwa-stage mb-1">Temperatur (C)</label>
                <input id="temp-c" type="number" value={temperatureC} onChange={(e) => setTemperatureC(Number(e.target.value || 25))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="h2s-ppm" className="block font-bold text-tiwa-stage mb-1">H2S (ppm)</label>
                <input id="h2s-ppm" type="number" step="0.01" value={h2sPpm} onChange={(e) => setH2sPpm(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="src-water" className="block font-bold text-tiwa-stage mb-1">Sumber Air</label>
                <select id="src-water" value={sourceWaterType} onChange={(e) => setSourceWaterType(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white">
                  <option value="BOREHOLE">Sumur Bor (Borehole)</option>
                  <option value="PDAM">Air Kota (PDAM)</option>
                  <option value="SURFACE">Air Permukaan / Sungai</option>
                  <option value="SEAWATER">Air Laut (Seawater)</option>
                </select>
              </div>
              <div>
                <label htmlFor="pwr-sup" className="block font-bold text-tiwa-stage mb-1">Sumber Listrik</label>
                <select id="pwr-sup" value={powerSupply} onChange={(e) => setPowerSupply(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white">
                  <option value="3ph_380v">3-Phase 380V</option>
                  <option value="1ph_220v">1-Phase 220V</option>
                </select>
              </div>
            </div>
            <div className="flex flex-wrap gap-5 pt-2 text-xs text-tiwa-stage">
              <label className="flex items-center gap-2 font-medium">
                <input type="checkbox" checked={isCoastal} onChange={(e) => setIsCoastal(e.target.checked)} className="w-4 h-4 accent-[#393691]" />
                <span>Area Pesisir / Korosif (Wajib SS316)</span>
              </label>
              <label className="flex items-center gap-2 font-medium">
                <input type="checkbox" checked={includeDist} onChange={(e) => setIncludeDist(e.target.checked)} className="w-4 h-4 accent-[#393691]" />
                <span>Sertakan Sistem Distribusi (UV + Chlorine)</span>
              </label>
            </div>
          </section>

          <section
            className={`border-t-2 border-tiwa-brand pt-6 space-y-4 ${
              flashWaveSection ? "animate-flash-confirm" : ""
            }`}
          >
            <h2 className="font-bold text-tiwa-brand text-lg">
              Parameter Projection WAVE
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label htmlFor="feed-flow" className="block font-bold text-tiwa-stage mb-1">Feed Flow (m³/jam)</label>
                <input id="feed-flow" type="number" step="0.1" value={feedFlow} onChange={(e) => setFeedFlow(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="prod-flow" className="block font-bold text-tiwa-stage mb-1">Product Flow (m³/jam)</label>
                <input id="prod-flow" type="number" step="0.1" value={productFlow} onChange={(e) => setProductFlow(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="rec-pct" className="block font-bold text-tiwa-stage mb-1">Recovery (%)</label>
                <input id="rec-pct" type="number" step="0.1" value={recoveryPct} onChange={(e) => setRecoveryPct(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="feed-press" className="block font-bold text-tiwa-stage mb-1">Feed Pressure (bar)</label>
                <input id="feed-press" type="number" step="0.1" value={feedPressureBar} onChange={(e) => setFeedPressureBar(Number(e.target.value || 0))} className="w-full px-3 py-2 border border-slate-300 rounded-lg tabular-nums" />
              </div>
              <div>
                <label htmlFor="mem-model" className="block font-bold text-tiwa-stage mb-1">Model Membran</label>
                <input id="mem-model" value={membraneModel} onChange={(e) => setMembraneModel(e.target.value)} className="w-full px-3 py-2 border border-slate-300 rounded-lg" />
              </div>
              <div>
                <label htmlFor="mem-qty" className="block font-bold text-tiwa-stage mb-1">Jumlah Membran &amp; Vessel</label>
                <div className="flex gap-1.5">
                  <input id="mem-qty" type="number" value={membraneQty} onChange={(e) => setMembraneQty(Number(e.target.value || 1))} className="w-1/2 px-2 py-2 border border-slate-300 rounded-lg tabular-nums" title="Total Membran" />
                  <input aria-label="Jumlah Pressure Vessel" type="number" value={pvQty} onChange={(e) => setPvQty(Number(e.target.value || 1))} className="w-1/2 px-2 py-2 border border-slate-300 rounded-lg tabular-nums" title="Jumlah Vessel" />
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* Decision Engine Live Preview (Tile Indigo Stage) */}
        <section className="bg-tiwa-tile text-white p-6 rounded-[24px] space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-bold text-white text-base">
              Evaluasi Aturan Proses
            </h3>
            {ruleLoading ? (
              <span className="text-xs text-white inline-flex items-center gap-1.5">
                <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                <span>Mengevaluasi parameter air...</span>
              </span>
            ) : (
              rulePreview && (
                <span className="px-3 py-1 bg-tiwa-tint text-tiwa-stage rounded-[90px] text-xs font-extrabold">
                  Material Basah: {rulePreview.wetted_material}
                </span>
              )
            )}
          </div>

          {rulePreview && (
            <>
              <ul className="text-xs text-tiwa-mutedDark space-y-1 list-disc pl-5">
                {rulePreview.reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>

              {rulePreview.recommended_filter_media && rulePreview.recommended_filter_media.length > 0 && (
                <div className="border-t border-white/20 pt-4 space-y-2.5">
                  <div className="text-xs font-bold uppercase tracking-wider text-tiwa-tint">
                    Penentuan Media &amp; Tabung Filter FRP (Otomatis dari Lab)
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {rulePreview.recommended_filter_media.map((fm) => (
                      <div
                        key={fm.module_key}
                        className="bg-tiwa-stage border border-white/20 rounded-xl p-3.5 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-white">{fm.stage_name}</span>
                          <span className="px-2 py-0.5 bg-tiwa-tint text-tiwa-stage rounded text-[11px] font-bold tabular-nums shrink-0">
                            {fm.estimated_qty} {fm.unit}
                          </span>
                        </div>
                        <div className="text-tiwa-tint font-medium">{fm.media_name}</div>
                        <div className="text-tiwa-mutedDark tabular-nums">
                          Tabung: {fm.vessel_spec} | Valve: {fm.valve_type}
                        </div>
                        <div className="text-[11px] text-white/80">Dasar: {fm.trigger_reason}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {rulePreview.engineering_warnings && rulePreview.engineering_warnings.length > 0 && (
                <div className="p-3 bg-amber-950/60 border border-amber-400 rounded-xl text-xs space-y-1 text-amber-100">
                  <div className="font-bold text-amber-300">Peringatan Engineering &amp; Kelengkapan Lab</div>
                  <ul className="list-disc pl-4 space-y-0.5">
                    {rulePreview.engineering_warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {activeModules && (
                <div className="flex flex-wrap gap-2 pt-2">
                  {Object.entries(activeModules).map(([k, val]) => (
                    <button
                      type="button"
                      key={k}
                      aria-pressed={val}
                      onClick={() => setActiveModules({ ...activeModules, [k]: !val })}
                      className={`px-3.5 min-h-[38px] rounded-[90px] text-xs border transition-colors ${
                        val
                          ? "bg-white text-tiwa-brand border-white font-bold"
                          : "bg-tiwa-stage text-white border-white/40 font-normal hover:border-white"
                      }`}
                    >
                      {val ? "Aktif: " : ""}{k}
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </section>

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2 border-t border-tiwa-border">
          <label className="flex items-center gap-2 text-xs font-medium text-tiwa-stage">
            <input
              type="checkbox"
              checked={dataVerified}
              onChange={(e) => setDataVerified(e.target.checked)}
              className="w-4 h-4 accent-[#393691]"
            />
            <span>Saya telah memverifikasi seluruh angka ekstraksi Uji Lab &amp; WAVE sebelum pembuatan BoM</span>
          </label>
          <button
            type="submit"
            disabled={submitting}
            className="yuga-pill gap-2 shrink-0"
          >
            {submitting && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            <span>Hitung &amp; Rakit BoM 16 Kategori</span>
          </button>
        </div>
      </div>
    </form>
  );
}
