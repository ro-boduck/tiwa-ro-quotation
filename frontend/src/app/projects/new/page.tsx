"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, Loader2 } from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { api } from "@/lib/api";

type UploadStatus = "idle" | "processing" | "uploaded" | "error";

type UploadFeedback = {
  status: UploadStatus;
  fileName: string | null;
  fileSize: number | null;
  detail: string | null;
};

const IDLE_UPLOAD: UploadFeedback = {
  status: "idle",
  fileName: null,
  fileSize: null,
  detail: null,
};

const MODULE_STAGES = [
  {
    id: "pretreatment",
    name: "Pre-Treatment",
    items: [
      { id: "sand_filter", label: "Sand Filter" },
      { id: "carbon_filter", label: "Carbon Filter" },
      { id: "sbs_dechlorination", label: "SBS Dechlorination" },
      { id: "manganese_filter", label: "Manganese Filter" },
      { id: "h2s_aeration", label: "H2S Aeration" },
      { id: "coagulant_dosing", label: "Coagulant Dosing" },
      { id: "oxidant_dosing", label: "Oxidant Dosing" },
      { id: "softener_filter", label: "Softener Filter" },
      { id: "chlorine_dosing_pre", label: "Pre-Chlorine Dosing" },
    ],
  },
  {
    id: "membrane",
    name: "Membrane & RO",
    items: [
      { id: "cartridge_filter", label: "Cartridge Filter" },
      { id: "antiscalant_dosing", label: "Antiscalant Dosing" },
      { id: "ro_skid", label: "RO Skid" },
      { id: "cip_system", label: "CIP System" },
      { id: "uf_system", label: "UF System" },
    ],
  },
  {
    id: "posttreatment",
    name: "Post-Treatment",
    items: [
      { id: "product_tank", label: "Product Tank" },
      { id: "distribution_pump", label: "Distribution Pump" },
      { id: "uv_sterilizer", label: "UV Sterilizer" },
      { id: "post_chlorine_dosing", label: "Post-Chlorine Dosing" },
      { id: "pressure_tank", label: "Pressure Tank" },
      { id: "ozone_generator", label: "Ozone Generator" },
      { id: "remineral_dosing", label: "Remineral Dosing" },
    ],
  },
];

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

function UploadDropzone({
  inputId,
  accept,
  title,
  description,
  hint,
  feedback,
  onFileSelected,
  onClear,
}: {
  inputId: string;
  accept: string;
  title: string;
  description: string;
  hint: string;
  feedback: UploadFeedback;
  onFileSelected: (file: File) => void;
  onClear: () => void;
}) {
  const [dragOver, setDragOver] = useState(false);

  const zoneClasses =
    feedback.status === "processing"
      ? "border-[1.5px] border-solid border-[#F59E0B] bg-[#FFFDF7]"
      : feedback.status === "uploaded"
      ? "border-[1.5px] border-solid border-[#86EFAC] bg-[#F7FEF9]"
      : feedback.status === "error"
      ? "border-[1.5px] border-solid border-[#FCA5A5] bg-[#FEF2F2]"
      : dragOver
      ? "border-[1.5px] border-dashed border-[#3B3E95] bg-[#EEF2FF]"
      : "border-[1.5px] border-dashed border-[#CBD5E1] bg-white hover:border-[#4F6BED]";

  const pillClass =
    feedback.status === "processing"
      ? "is-pending"
      : feedback.status === "uploaded"
      ? "is-approved"
      : feedback.status === "error"
      ? "is-rejected"
      : "is-idle";

  const pillText =
    feedback.status === "processing"
      ? "Memproses..."
      : feedback.status === "uploaded"
      ? "Terunggah"
      : feedback.status === "error"
      ? "Gagal"
      : "Belum diunggah";

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        const file = e.dataTransfer?.files?.[0];
        if (file && feedback.status !== "processing") onFileSelected(file);
      }}
      className={`rounded-[12px] px-5 py-[18px] flex flex-col justify-between gap-3.5 transition-colors ${zoneClasses}`}
    >
      <div className="flex items-start justify-between gap-2.5">
        <div>
          <div className="text-[14px] font-semibold text-[#0F172A]">{title}</div>
          <div className="text-[12.5px] text-[#475569] mt-0.5">{description}</div>
        </div>
        <span className={`status-pill ${pillClass}`}>{pillText}</span>
      </div>

      {feedback.status === "error" && feedback.detail && (
        <div role="alert" className="text-[12px] text-[#B91C1C]">
          {feedback.detail}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-3 border-t border-[#E2E8F0]">
        <div className="text-[12px] text-[#475569] min-w-0 truncate">
          {feedback.status === "processing" && feedback.fileName ? (
            <>
              Membaca <strong className="mono-num text-[#0F172A]">{feedback.fileName}</strong>
            </>
          ) : feedback.status === "uploaded" && feedback.fileName ? (
            <>
              <strong className="mono-num text-[#0F172A]">{feedback.fileName}</strong>
              {feedback.fileSize ? ` (${formatBytes(feedback.fileSize)})` : ""}
            </>
          ) : (
            hint
          )}
        </div>

        <div className="inline-flex items-center gap-1.5 shrink-0">
          {feedback.status !== "idle" && feedback.status !== "processing" && (
            <button
              type="button"
              onClick={onClear}
              className="min-h-[34px] px-2 rounded-[8px] text-[12.5px] font-medium text-[#B91C1C] hover:bg-[#FEE2E2]"
            >
              Hapus
            </button>
          )}
          <label
            htmlFor={inputId}
            className="inline-flex items-center justify-center min-h-[34px] px-3 rounded-[8px] border border-[#CBD5E1] bg-white text-[#3B3E95] text-[12.5px] font-semibold hover:bg-[#EEF2FF] hover:border-[#3B3E95] transition-colors"
          >
            {feedback.status === "uploaded"
              ? "Ganti File"
              : feedback.status === "error"
              ? "Coba Lagi"
              : "Pilih File"}
          </label>
          <input
            id={inputId}
            type="file"
            accept={accept}
            disabled={feedback.status === "processing"}
            className="sr-only"
            onChange={(e) => {
              const picked = e.target.files?.[0] || null;
              e.currentTarget.value = "";
              if (picked) onFileSelected(picked);
            }}
          />
        </div>
      </div>
    </div>
  );
}

export default function NewProjectPage() {
  const router = useRouter();
  const [presetKey, setPresetKey] = useState("finns");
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

  const [evalTab, setEvalTab] = useState<"rules" | "frp" | "modules">("rules");
  const [moduleFilter, setModuleFilter] = useState<"all" | "active" | "inactive">("all");
  const [extracting, setExtracting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [labFilePath, setLabFilePath] = useState<string | null>(null);
  const [waveFeedback, setWaveFeedback] = useState<UploadFeedback>(IDLE_UPLOAD);
  const [labFeedback, setLabFeedback] = useState<UploadFeedback>(IDLE_UPLOAD);
  const [flashWaveSection, setFlashWaveSection] = useState(false);
  const [flashLabSection, setFlashLabSection] = useState(false);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 2800);
  };

  const triggerSectionFlash = (target: "wave" | "lab") => {
    if (target === "wave") {
      setFlashWaveSection(false);
      setTimeout(() => setFlashWaveSection(true), 10);
      setTimeout(() => setFlashWaveSection(false), 900);
    } else {
      setFlashLabSection(false);
      setTimeout(() => setFlashLabSection(true), 10);
      setTimeout(() => setFlashLabSection(false), 900);
    }
  };

  const applyWaveData = (p: Record<string, unknown>, fallbackName: string, fileSize: number | null = null) => {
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

    const fileName = String(p.uploaded_filename || fallbackName);
    setWaveFeedback({
      status: "uploaded",
      fileName,
      fileSize,
      detail: `Membran ${mModel} (${mQty} pcs / ${vessels} PV)`,
    });
    showToast(`Sample / dokumen WAVE diterapkan (${capDay} m³/hari)`);
  };

  const applyLabData = (l: Record<string, unknown>, fallbackName: string, fileSize: number | null = null) => {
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

    const fileName = String(l.uploaded_filename || fallbackName);
    setLabFeedback({
      status: "uploaded",
      fileName,
      fileSize,
      detail: `${Number(l.matched_fields_count ?? 0)} parameter terisi`,
    });
    showToast(`Data Uji Lab diterapkan dari ${fileName}`);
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
      // Re-evaluates after login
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
      status: "processing",
      fileName: sampleName,
      fileSize: null,
      detail: "Membaca debit, recovery, dan membran...",
    });
    try {
      const p = await api.extractSampleWave(key);
      applyWaveData(p, sampleName);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal memuat sample WAVE";
      setError(msg);
      setWaveFeedback({ status: "error", fileName: sampleName, fileSize: null, detail: msg });
    } finally {
      setExtracting(false);
    }
  };

  const applySampleLab = async () => {
    setExtracting(true);
    setError(null);
    const sampleName = "sample_lab_finns.png";
    setLabFeedback({
      status: "processing",
      fileName: sampleName,
      fileSize: null,
      detail: "Mengekstrak parameter air baku...",
    });
    try {
      const l = await api.extractSampleLab();
      if (Number(l.matched_fields_count ?? 0) <= 0) {
        setLabFeedback({
          status: "error",
          fileName: sampleName,
          fileSize: null,
          detail: "Tidak ada angka parameter kualitas air yang terbaca.",
        });
      } else {
        applyLabData(l, sampleName);
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal memuat sample Uji Lab";
      setError(msg);
      setLabFeedback({ status: "error", fileName: sampleName, fileSize: null, detail: msg });
    } finally {
      setExtracting(false);
    }
  };

  const handlePresetChange = (val: string) => {
    setPresetKey(val);
    if (val === "finns") applySampleWave("finns");
    else if (val === "parewa") applySampleWave("parewa");
    else if (val === "lab") applySampleLab();
  };

  const handleFileExtract = async (projFile: File | null, labFile: File | null) => {
    if (!projFile && !labFile) return;
    setExtracting(true);
    setError(null);
    if (projFile) {
      setWaveFeedback({
        status: "processing",
        fileName: projFile.name,
        fileSize: projFile.size,
        detail: "Mengekstrak parameter WAVE...",
      });
    }
    if (labFile) {
      setLabFeedback({
        status: "processing",
        fileName: labFile.name,
        fileSize: labFile.size,
        detail: "Mengekstrak parameter lab air...",
      });
    }
    try {
      const fd = new FormData();
      if (projFile) fd.append("projection_file", projFile);
      if (labFile) fd.append("lab_file", labFile);
      const res = await api.extractDocuments(fd);
      if (projFile) {
        const p = res.projection_params;
        if (!p || Number(p.matched_fields_count ?? 0) <= 0) {
          const msg = "Tidak ditemukan parameter DuPont WAVE (.pdf / .xlsx) di file ini.";
          setWaveFeedback({ status: "error", fileName: projFile.name, fileSize: projFile.size, detail: msg });
          setError(`${projFile.name}: ${msg}`);
        } else {
          applyWaveData(p, projFile.name, projFile.size);
        }
      }
      if (labFile) {
        const l = res.lab_params;
        if (!l || Number(l.matched_fields_count ?? 0) <= 0) {
          const msg = "Tidak ada parameter kualitas air yang terbaca; isi manual di bawah.";
          setLabFeedback({ status: "error", fileName: labFile.name, fileSize: labFile.size, detail: msg });
          setError(`${labFile.name}: ${msg}`);
        } else {
          applyLabData(l, labFile.name, labFile.size);
        }
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal mengekstrak dokumen";
      setError(msg);
      if (projFile) {
        setWaveFeedback({ status: "error", fileName: projFile.name, fileSize: projFile.size, detail: msg });
      }
      if (labFile) {
        setLabFeedback({ status: "error", fileName: labFile.name, fileSize: labFile.size, detail: msg });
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

  // Live engineering telemetry matching guide layout
  const missingParams = useMemo(() => {
    const miss: string[] = [];
    if (chloridePpm === "") miss.push("Chloride");
    if (silicaPpm === "") miss.push("Silica");
    if (sdiVal === "") miss.push("SDI");
    return miss;
  }, [chloridePpm, silicaPpm, sdiVal]);

  const safeFeedFlow = Math.max(0.1, Number(feedFlow || 0));
  const frpVelocity = safeFeedFlow / 0.29186;
  const frpEbct = (0.25 / safeFeedFlow) * 60;
  const isVelOver = frpVelocity > 15;
  const velGaugePct = Math.min(100, (frpVelocity / 30) * 100);

  const readinessPct = useMemo(() => {
    const done = [
      Boolean(proposalNo.trim() && clientName.trim()),
      feedFlow > 0 && productFlow > 0,
      missingParams.length === 0,
      dataVerified,
    ].filter(Boolean).length;
    return Math.round((done / 4) * 100);
  }, [proposalNo, clientName, feedFlow, productFlow, missingParams.length, dataVerified]);

  const wettedMaterial =
    rulePreview?.wetted_material ||
    (isCoastal || rawTds >= 3000 || (chloridePpm !== "" && Number(chloridePpm) > 500)
      ? "SS316"
      : "SS304");

  const structuredRules = useMemo(() => {
    const rows: { param: string; value: string; note?: string; action: string }[] = [];
    if (turbidity > 1.0) {
      rows.push({
        param: "Turbidity",
        value: `${turbidity} NTU`,
        note: "Batas > 1.0 NTU",
        action: "Silica Sand Filter diaktifkan",
      });
    }
    if (chlorine > 0.1 || turbidity >= 1.0) {
      rows.push({
        param: "Klorin, Organik & Warna",
        value: `> 0.1 ppm`,
        note: "Organik / warna terdeteksi",
        action: "Activated Carbon Filter (Haycarb) diaktifkan sebelum Softener/RO",
      });
    }
    if (chlorine > 0.1) {
      rows.push({
        param: "Free Chlorine",
        value: `${chlorine} ppm`,
        note: "Batas > 0.1 ppm",
        action: "SBS (Sodium Bisulfite) Dechlorination Dosing ditambahkan",
      });
    }
    if (hardness > 50 || rawTds >= 1000) {
      rows.push({
        param: "Hardness / LSI / TDS",
        value: "Potensi scaling",
        note: `Hardness ${hardness} ppm`,
        action: "Antiscalant Dosing diaktifkan",
      });
    }
    if (ironPpm > 0.3 || manganesePpm > 0.1) {
      rows.push({
        param: "Besi / Mangan",
        value: `Fe ${ironPpm} / Mn ${manganesePpm} ppm`,
        note: "Di atas ambang membran",
        action: "Manganese Filter diaktifkan",
      });
    }
    if (includeDist) {
      rows.push({
        param: "Sistem Distribusi",
        value: "Aktif",
        action: "Pompa Jockey SS316, UV Sterilizer, Post-Chlorine, dan Pressure Tank diaktifkan",
      });
    }
    rows.push({
      param: "TDS & Klorida",
      value: `${rawTds} ppm`,
      note: wettedMaterial === "SS316" ? "Korosif / TDS tinggi" : "< 3000 ppm, klorida aman",
      action:
        wettedMaterial === "SS316"
          ? "Pompa utama & komponen basah menggunakan SS316"
          : "Pompa utama menggunakan SS304 (Permeate tetap SS316)",
    });
    return rows;
  }, [turbidity, chlorine, hardness, rawTds, ironPpm, manganesePpm, includeDist, wettedMaterial]);

  const moduleEntries = Object.entries(activeModules || {});
  const totalMods = moduleEntries.length;
  const activeModsCount = moduleEntries.filter(([, v]) => v).length;
  const inactiveModsCount = totalMods - activeModsCount;

  const frpMediaSummary = useMemo(() => {
    const list = rulePreview?.recommended_filter_media || [];
    if (list.length === 0) return "-";
    return list
      .slice(0, 2)
      .map((m) => `${m.estimated_qty} ${m.stage_name.split(" ")[0]}`)
      .join(" · ");
  }, [rulePreview]);

  return (
    <form onSubmit={handleSubmit} noValidate>
      <WorkspaceTopbar
        title="Susun BoM & Penawaran Baru"
        right={
          <div className="flex items-center gap-2">
            {extracting && <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />}
            <select
              id="preset-select"
              aria-label="Muat sample proyek"
              value={presetKey}
              disabled={extracting}
              onChange={(e) => handlePresetChange(e.target.value)}
              className="h-[38px] px-3 rounded-[8px] border border-[#E2E8F0] hover:border-[#CBD5E1] bg-white text-[13px] font-medium text-[#0F172A]"
            >
              <option value="finns">Sample: Finns 96 CMD</option>
              <option value="parewa">Sample: Parewa 6 CMD</option>
              <option value="lab">Sample: Uji Lab Lengkap</option>
            </select>
          </div>
        }
      />

      <div className="max-w-[1320px] mx-auto px-5 md:px-8 pt-6 pb-12 grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_360px] gap-6 items-start">
        {/* LEFT COLUMN: LINEAR FORM -> EVALUATION DETAILS */}
        <div className="flex flex-col gap-5 min-w-0">
          {error && (
            <div
              role="alert"
              className="p-4 rounded-[12px] bg-[#FEE2E2] border border-[#FECACA] text-[13px] text-[#B91C1C] flex items-center gap-2"
            >
              <AlertCircle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {/* 1. UPLOAD DOKUMEN */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4" aria-label="Unggah dokumen proyek">
            <UploadDropzone
              inputId="wave-upload-input"
              accept=".pdf,.xlsx,.xlsm"
              title="Summary WAVE"
              description="Isi debit, recovery, tekanan & membran otomatis"
              hint="Tarik file .pdf / .xlsx ke sini"
              feedback={waveFeedback}
              onFileSelected={(f) => handleFileExtract(f, null)}
              onClear={() => setWaveFeedback(IDLE_UPLOAD)}
            />
            <UploadDropzone
              inputId="lab-upload-input"
              accept=".pdf,.png,.jpg,.jpeg"
              title="Hasil Uji Lab Air"
              description="Ekstrak parameter kimia air baku otomatis"
              hint="Tarik file .pdf / .png / .jpg ke sini"
              feedback={labFeedback}
              onFileSelected={(f) => handleFileExtract(null, f)}
              onClear={() => setLabFeedback(IDLE_UPLOAD)}
            />
          </div>

          {/* 2. IDENTITAS PROYEK */}
          <section className="tiwa-card space-y-5" id="sec-identitas">
            <div className="tiwa-card-head">
              <h2 className="tiwa-card-title">Identitas Proyek &amp; Rumus Komersial</h2>
              <span className="text-[12.5px] text-[#475569]">Data penawaran</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="prop-no" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Nomor Proposal
                </label>
                <input
                  id="prop-no"
                  value={proposalNo}
                  onChange={(e) => setProposalNo(e.target.value)}
                  className="tiwa-input mono-num text-[13px]"
                  required
                />
              </div>
              <div>
                <label htmlFor="client-name" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Nama Klien
                </label>
                <input
                  id="client-name"
                  value={clientName}
                  onChange={(e) => setClientName(e.target.value)}
                  className="tiwa-input"
                  required
                />
              </div>
              <div>
                <label htmlFor="attn-name" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  UP / Attn
                </label>
                <input
                  id="attn-name"
                  value={attnName}
                  onChange={(e) => setAttnName(e.target.value)}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="prop-date" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Tanggal Proposal
                </label>
                <input
                  id="prop-date"
                  value={projectDate}
                  onChange={(e) => setProjectDate(e.target.value)}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="sys-type" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Jenis Sistem
                </label>
                <select
                  id="sys-type"
                  value={systemType}
                  onChange={(e) => setSystemType(e.target.value as "BWRO" | "SWRO")}
                  className="tiwa-input"
                >
                  <option value="BWRO">BWRO (Brackish Water RO)</option>
                  <option value="SWRO">SWRO (Sea Water RO)</option>
                </select>
              </div>
              <div>
                <label htmlFor="pricing-mode" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Mode Rumus Harga
                </label>
                <select
                  id="pricing-mode"
                  value={pricingMode}
                  onChange={(e) => setPricingMode(e.target.value as "TIWA_ACTUAL" | "SDD_STANDARD")}
                  className="tiwa-input"
                >
                  <option value="TIWA_ACTUAL">Aktual TiWA (Instalasi Terpisah)</option>
                  <option value="SDD_STANDARD">Standar SDD (1 Paket Lump-Sum)</option>
                </select>
              </div>
              <div>
                <label htmlFor="cap-cmd" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Target Kapasitas (m³/hari)
                </label>
                <input
                  id="cap-cmd"
                  type="number"
                  value={capacityCmd}
                  onChange={(e) => setCapacityCmd(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="raw-tds" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Raw Water TDS (ppm)
                </label>
                <input
                  id="raw-tds"
                  type="number"
                  value={rawTds}
                  onChange={(e) => setRawTds(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
            </div>
          </section>

          {/* 3. PARAMETER AIR BAKU (LAB) */}
          <section
            id="sec-lab"
            className={`tiwa-card space-y-5 ${flashLabSection ? "animate-flash-confirm" : ""}`}
          >
            <div className="tiwa-card-head">
              <h2 className="tiwa-card-title">Parameter Air Baku (Lab)</h2>
              <span className={`status-pill ${missingParams.length > 0 ? "is-pending" : "is-approved"}`}>
                {missingParams.length > 0 ? `${missingParams.length} belum terisi` : "Lengkap"}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="turb-ntu" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Turbidity (NTU)
                </label>
                <input
                  id="turb-ntu"
                  type="number"
                  step="0.1"
                  value={turbidity}
                  onChange={(e) => setTurbidity(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="chl-ppm" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Chlorine (ppm)
                </label>
                <input
                  id="chl-ppm"
                  type="number"
                  step="0.01"
                  value={chlorine}
                  onChange={(e) => setChlorine(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="hard-ppm" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Hardness CaCO3 (ppm)
                </label>
                <input
                  id="hard-ppm"
                  type="number"
                  value={hardness}
                  onChange={(e) => setHardness(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="cl-ion" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Chloride Cl- (ppm)
                </label>
                <input
                  id="cl-ion"
                  type="number"
                  placeholder="Belum terisi"
                  value={chloridePpm}
                  onChange={(e) => setChloridePpm(e.target.value === "" ? "" : Number(e.target.value))}
                  className={`tiwa-input ${chloridePpm === "" ? "is-missing" : ""}`}
                />
              </div>
              <div>
                <label htmlFor="silica-ion" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Silica SiO2 (ppm)
                </label>
                <input
                  id="silica-ion"
                  type="number"
                  step="0.1"
                  placeholder="Belum terisi"
                  value={silicaPpm}
                  onChange={(e) => setSilicaPpm(e.target.value === "" ? "" : Number(e.target.value))}
                  className={`tiwa-input ${silicaPpm === "" ? "is-missing" : ""}`}
                />
              </div>
              <div>
                <label htmlFor="sdi-val" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  SDI (15 min)
                </label>
                <input
                  id="sdi-val"
                  type="number"
                  step="0.1"
                  placeholder="Belum terisi"
                  value={sdiVal}
                  onChange={(e) => setSdiVal(e.target.value === "" ? "" : Number(e.target.value))}
                  className={`tiwa-input ${sdiVal === "" ? "is-missing" : ""}`}
                />
              </div>
            </div>

            <details className="border-t border-[#E2E8F0] pt-3.5">
              <summary className="text-[13px] font-medium text-[#3B3E95] select-none list-none">
                Parameter lab tambahan (pH, Fe, Mn, Coliform, Suhu, H2S)
              </summary>
              <div className="mt-3.5 grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label htmlFor="ph-val" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    pH
                  </label>
                  <input
                    id="ph-val"
                    type="number"
                    step="0.1"
                    value={ph}
                    onChange={(e) => setPh(Number(e.target.value || 0))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="iron-ppm" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Besi / Fe (ppm)
                  </label>
                  <input
                    id="iron-ppm"
                    type="number"
                    step="0.01"
                    value={ironPpm}
                    onChange={(e) => setIronPpm(Number(e.target.value || 0))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="mn-ppm" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Mangan / Mn (ppm)
                  </label>
                  <input
                    id="mn-ppm"
                    type="number"
                    step="0.01"
                    value={manganesePpm}
                    onChange={(e) => setManganesePpm(Number(e.target.value || 0))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="coli-cfu" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Coliform (CFU/100ml)
                  </label>
                  <input
                    id="coli-cfu"
                    type="number"
                    value={coliform}
                    onChange={(e) => setColiform(Number(e.target.value || 0))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="temp-c" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    Temperatur (°C)
                  </label>
                  <input
                    id="temp-c"
                    type="number"
                    value={temperatureC}
                    onChange={(e) => setTemperatureC(Number(e.target.value || 25))}
                    className="tiwa-input"
                  />
                </div>
                <div>
                  <label htmlFor="h2s-ppm" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                    H2S (ppm)
                  </label>
                  <input
                    id="h2s-ppm"
                    type="number"
                    step="0.01"
                    value={h2sPpm}
                    onChange={(e) => setH2sPpm(Number(e.target.value || 0))}
                    className="tiwa-input"
                  />
                </div>
              </div>
            </details>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="src-water" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Sumber Air
                </label>
                <select
                  id="src-water"
                  value={sourceWaterType}
                  onChange={(e) => setSourceWaterType(e.target.value)}
                  className="tiwa-input"
                >
                  <option value="BOREHOLE">Sumur Bor (Borehole)</option>
                  <option value="PDAM">Air Kota (PDAM)</option>
                  <option value="SURFACE">Air Permukaan / Sungai</option>
                  <option value="SEAWATER">Air Laut (Seawater)</option>
                </select>
              </div>
              <div>
                <label htmlFor="pwr-sup" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Sumber Listrik
                </label>
                <select
                  id="pwr-sup"
                  value={powerSupply}
                  onChange={(e) => setPowerSupply(e.target.value)}
                  className="tiwa-input"
                >
                  <option value="3ph_380v">3-Phase 380V</option>
                  <option value="1ph_220v">1-Phase 220V</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap gap-5 pt-3.5 border-t border-[#E2E8F0]">
              <label className="inline-flex items-start gap-2 text-[13px] font-medium text-[#0F172A]">
                <input
                  id="chk-coastal"
                  type="checkbox"
                  checked={isCoastal}
                  onChange={(e) => setIsCoastal(e.target.checked)}
                  className="w-4 h-4 mt-0.5 accent-[#3B3E95] shrink-0"
                />
                <span>Area Pesisir / Korosif (Wajib SS316)</span>
              </label>
              <label className="inline-flex items-start gap-2 text-[13px] font-medium text-[#0F172A]">
                <input
                  id="chk-dist"
                  type="checkbox"
                  checked={includeDist}
                  onChange={(e) => setIncludeDist(e.target.checked)}
                  className="w-4 h-4 mt-0.5 accent-[#3B3E95] shrink-0"
                />
                <span>Sertakan Sistem Distribusi (UV + Chlorine)</span>
              </label>
            </div>
          </section>

          {/* 4. PARAMETER PROJECTION WAVE */}
          <section
            id="sec-wave"
            className={`tiwa-card space-y-5 ${flashWaveSection ? "animate-flash-confirm" : ""}`}
          >
            <div className="tiwa-card-head">
              <h2 className="tiwa-card-title">Parameter Projection WAVE</h2>
              <span className="text-[12.5px] text-[#475569]">Hidraulik &amp; membran</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="feed-flow" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Feed Flow (m³/jam)
                </label>
                <input
                  id="feed-flow"
                  type="number"
                  step="0.1"
                  value={feedFlow}
                  onChange={(e) => setFeedFlow(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="prod-flow" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Product Flow (m³/jam)
                </label>
                <input
                  id="prod-flow"
                  type="number"
                  step="0.1"
                  value={productFlow}
                  onChange={(e) => setProductFlow(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="rec-pct" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Recovery (%)
                </label>
                <input
                  id="rec-pct"
                  type="number"
                  step="0.1"
                  value={recoveryPct}
                  onChange={(e) => setRecoveryPct(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="feed-press" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Feed Pressure (bar)
                </label>
                <input
                  id="feed-press"
                  type="number"
                  step="0.1"
                  value={feedPressureBar}
                  onChange={(e) => setFeedPressureBar(Number(e.target.value || 0))}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="mem-model" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Model Membran
                </label>
                <input
                  id="mem-model"
                  value={membraneModel}
                  onChange={(e) => setMembraneModel(e.target.value)}
                  className="tiwa-input"
                />
              </div>
              <div>
                <label htmlFor="mem-qty" className="block text-[12.5px] font-medium text-[#475569] mb-1">
                  Membran &amp; Vessel
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    id="mem-qty"
                    type="number"
                    title="Total Membran"
                    value={membraneQty}
                    onChange={(e) => setMembraneQty(Number(e.target.value || 1))}
                    className="tiwa-input"
                  />
                  <input
                    id="vessel-qty"
                    aria-label="Jumlah Pressure Vessel"
                    type="number"
                    title="Jumlah Vessel"
                    value={pvQty}
                    onChange={(e) => setPvQty(Number(e.target.value || 1))}
                    className="tiwa-input"
                  />
                </div>
              </div>
            </div>
          </section>

          {/* 5. DETAIL EVALUASI PROSES */}
          <section className="tiwa-card space-y-5" id="sec-evaluasi">
            <div className="tiwa-card-head">
              <div className="flex items-center gap-2.5">
                <h2 className="tiwa-card-title">Detail Evaluasi Proses</h2>
                {ruleLoading && <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />}
              </div>
              <div className="eval-tabs" role="tablist" aria-label="Detail evaluasi">
                <button
                  type="button"
                  role="tab"
                  aria-selected={evalTab === "rules"}
                  onClick={() => setEvalTab("rules")}
                  className="eval-tab"
                >
                  Aturan Proses
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={evalTab === "frp"}
                  onClick={() => setEvalTab("frp")}
                  className="eval-tab"
                >
                  Media &amp; FRP
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={evalTab === "modules"}
                  onClick={() => setEvalTab("modules")}
                  className="eval-tab"
                >
                  Status Modul
                </button>
              </div>
            </div>

            {/* Tab 1: Aturan Proses */}
            {evalTab === "rules" && (
              <div className="w-full overflow-x-auto">
                <table className="w-full border-collapse text-left text-[13.5px]">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] text-[12px] font-medium text-[#64748B]">
                      <th scope="col" className="pb-2.5 pr-4">Parameter</th>
                      <th scope="col" className="pb-2.5 pr-4">Kondisi Terukur</th>
                      <th scope="col" className="pb-2.5">Tindakan Sistem</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {structuredRules.map((r, idx) => (
                      <tr key={idx}>
                        <td className="py-3 pr-4 font-medium text-[#0F172A] align-top">{r.param}</td>
                        <td className="py-3 pr-4 align-top">
                          <span className="mono-num text-[12.5px] text-[#0F172A]">{r.value}</span>
                          {r.note && (
                            <span className="block text-[12px] text-[#64748B] mt-0.5">{r.note}</span>
                          )}
                        </td>
                        <td className="py-3 text-[#475569] align-top">{r.action}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Tab 2: Media & FRP */}
            {evalTab === "frp" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {rulePreview?.recommended_filter_media && rulePreview.recommended_filter_media.length > 0 ? (
                  rulePreview.recommended_filter_media.map((fm) => (
                    <article
                      key={fm.module_key}
                      className="bg-[#F1F5F9] rounded-[8px] px-[18px] py-4 flex flex-col gap-3"
                    >
                      <div className="flex items-start justify-between gap-3 pb-2.5 border-b border-[#E2E8F0]">
                        <div>
                          <h3 className="text-[14px] font-semibold text-[#0F172A]">{fm.stage_name}</h3>
                          <p className="text-[12.5px] text-[#475569] mt-0.5">{fm.media_name}</p>
                        </div>
                        <span className="status-pill is-draft">
                          {fm.estimated_qty} {fm.unit}
                        </span>
                      </div>
                      <dl className="grid grid-cols-[84px_1fr] gap-y-1.5 gap-x-2.5 text-[13px]">
                        <dt className="text-[#475569]">Tabung</dt>
                        <dd className="text-[#0F172A] mono-num">{fm.vessel_spec}</dd>
                        <dt className="text-[#475569]">Hidraulik</dt>
                        <dd>
                          {fm.module_key === "sand_filter" ? (
                            isVelOver ? (
                              <span className="inline-block px-2 py-0.5 rounded-[6px] bg-[#FEE2E2] text-[#B91C1C] mono-num text-[12px] font-semibold">
                                {frpVelocity.toFixed(2)} m/h (batas 15 m/h)
                              </span>
                            ) : (
                              <span className="mono-num text-[#0F172A]">
                                {frpVelocity.toFixed(2)} m/h (aman &le; 15 m/h)
                              </span>
                            )
                          ) : (
                            <span className="mono-num text-[#0F172A]">EBCT {frpEbct.toFixed(1)} min</span>
                          )}
                        </dd>
                        <dt className="text-[#475569]">Valve</dt>
                        <dd className="text-[#0F172A]">{fm.valve_type}</dd>
                        <dt className="text-[#475569]">Dasar</dt>
                        <dd className="text-[#475569]">{fm.trigger_reason}</dd>
                      </dl>
                    </article>
                  ))
                ) : (
                  <p className="text-[13px] text-[#64748B]">Belum ada media filter FRP yang diaktifkan.</p>
                )}
              </div>
            )}

            {/* Tab 3: Status Modul */}
            {evalTab === "modules" && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 mb-3.5">
                  <div className="eval-tabs" role="group" aria-label="Filter status modul">
                    <button
                      type="button"
                      aria-selected={moduleFilter === "all"}
                      onClick={() => setModuleFilter("all")}
                      className="eval-tab"
                    >
                      Semua ({totalMods})
                    </button>
                    <button
                      type="button"
                      aria-selected={moduleFilter === "active"}
                      onClick={() => setModuleFilter("active")}
                      className="eval-tab"
                    >
                      Aktif ({activeModsCount})
                    </button>
                    <button
                      type="button"
                      aria-selected={moduleFilter === "inactive"}
                      onClick={() => setModuleFilter("inactive")}
                      className="eval-tab"
                    >
                      Nonaktif ({inactiveModsCount})
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      refreshRules();
                      showToast("Status modul dikembalikan ke hasil otomatis.");
                    }}
                    className="px-2 py-1.5 rounded-[6px] text-[12.5px] font-medium text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                  >
                    Kembalikan default
                  </button>
                </div>

                {activeModules && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {MODULE_STAGES.map((stage) => {
                      const stageItems = stage.items.filter((m) => m.id in activeModules);
                      const activeCount = stageItems.filter((m) => Boolean(activeModules[m.id])).length;
                      const visible = stageItems.filter((m) => {
                        const isAct = Boolean(activeModules[m.id]);
                        if (moduleFilter === "active" && !isAct) return false;
                        if (moduleFilter === "inactive" && isAct) return false;
                        return true;
                      });

                      return (
                        <div key={stage.id} className="flex flex-col gap-2">
                          <div className="flex items-center justify-between text-[12.5px] font-semibold text-[#475569] pb-1.5 border-b border-[#E2E8F0]">
                            <span>{stage.name}</span>
                            <span className="mono-num">
                              {activeCount}/{stageItems.length}
                            </span>
                          </div>
                          {visible.length === 0 ? (
                            <p className="text-[12.5px] text-[#64748B]">Tidak ada modul.</p>
                          ) : (
                            <ul className="flex flex-col gap-1.5">
                              {visible.map((m) => {
                                const isAct = Boolean(activeModules[m.id]);
                                return (
                                  <li key={m.id}>
                                    <button
                                      type="button"
                                      aria-pressed={isAct}
                                      onClick={() => {
                                        const next = !isAct;
                                        setActiveModules({ ...activeModules, [m.id]: next });
                                        showToast(`${m.label}: ${next ? "Aktif" : "Nonaktif"}`);
                                      }}
                                      className={`w-full flex items-center justify-between gap-2 min-h-[38px] px-3 rounded-[8px] text-[13px] text-left border transition-colors ${
                                        isAct
                                          ? "bg-[#EEF2FF] text-[#3B3E95] border-transparent font-medium"
                                          : "bg-white text-[#475569] border-[#E2E8F0] hover:border-[#CBD5E1] hover:text-[#0F172A]"
                                      }`}
                                    >
                                      <span>{m.label}</span>
                                      <span className="text-[11.5px]">{isAct ? "Aktif" : "Nonaktif"}</span>
                                    </button>
                                  </li>
                                );
                              })}
                            </ul>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </section>
        </div>

        {/* RIGHT STICKY COLUMN: LIVE SUMMARY & SINGLE PRIMARY SUBMIT CTA */}
        <aside className="xl:sticky xl:top-[88px] flex flex-col gap-4" aria-label="Ringkasan langsung BoM">
          <div className="bg-white border border-[#E2E8F0] rounded-[12px] p-5 flex flex-col gap-[18px]">
            <div className="flex items-baseline justify-between gap-2">
              <div>
                <div className="text-[12.5px] text-[#475569]">
                  Target Kapasitas · {systemType}
                </div>
                <div className="text-[26px] font-semibold tracking-[-0.025em] text-[#0F172A] tabular-nums">
                  {capacityCmd.toLocaleString("id-ID")}{" "}
                  <span className="text-[14px] font-normal text-[#475569]">m³/hari</span>
                </div>
              </div>
              <span className="status-pill is-draft">{wettedMaterial}</span>
            </div>

            <div>
              <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
                <span className="text-[#475569]">Kecepatan FRP 2472</span>
                <span
                  className={`mono-num font-medium ${
                    isVelOver ? "text-[#B91C1C]" : "text-[#0F172A]"
                  }`}
                >
                  {frpVelocity.toFixed(2)} m/h
                </span>
              </div>
              <div className="gauge-track" aria-hidden="true">
                <div
                  className={`gauge-fill ${isVelOver ? "is-over" : ""}`}
                  style={{ width: `${velGaugePct.toFixed(1)}%` }}
                />
                <div className="gauge-limit-mark" title="Batas aman 15 m/h" />
              </div>
            </div>

            <dl className="grid grid-cols-[1fr_auto] gap-y-2.5 gap-x-3 text-[13px] pt-3.5 border-t border-[#E2E8F0]">
              <dt className="text-[#475569]">Raw Water TDS</dt>
              <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
                {rawTds.toLocaleString("id-ID")} ppm
              </dd>
              <dt className="text-[#475569]">Aturan Terpenuhi</dt>
              <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
                {structuredRules.length} aturan
              </dd>
              <dt className="text-[#475569]">Modul Aktif</dt>
              <dd className="font-semibold text-[#0F172A] text-right tabular-nums">
                {activeModsCount} / {totalMods || 21}
              </dd>
              <dt className="text-[#475569]">Media FRP</dt>
              <dd className="font-semibold text-[#0F172A] text-right tabular-nums">{frpMediaSummary}</dd>
              <dt className="text-[#475569]">Kesiapan BoM</dt>
              <dd className="font-semibold text-[#0F172A] text-right tabular-nums">{readinessPct}%</dd>
            </dl>

            {isVelOver || missingParams.length > 0 || (rulePreview?.engineering_warnings?.length ?? 0) > 0 ? (
              <div className="bg-[#FEF3C7] rounded-[8px] px-3.5 py-3 flex flex-col gap-2" role="alert">
                <div className="text-[12.5px] font-semibold text-[#B45309]">Peringatan Engineering</div>
                <ul className="flex flex-col gap-1.5 text-[12.5px] text-[#0F172A] leading-[1.45]">
                  {isVelOver && (
                    <li>
                      Kecepatan filtrasi {frpVelocity.toFixed(2)} m/h melebihi batas 15 m/h pada FRP 2472.
                    </li>
                  )}
                  {missingParams.length > 0 && (
                    <li>
                      <div>{missingParams.length} parameter lab belum terisi:</div>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {missingParams.map((p) => (
                          <span
                            key={p}
                            className="px-2 py-0.5 rounded-[6px] bg-white text-[11.5px] font-medium text-[#B45309]"
                          >
                            {p}
                          </span>
                        ))}
                      </div>
                    </li>
                  )}
                  {rulePreview?.engineering_warnings
                    ?.filter(
                      (w) =>
                        !w.toLowerCase().includes("belum terisi") &&
                        !w.toLowerCase().includes("kecepatan filtrasi")
                    )
                    .slice(0, 2)
                    .map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                </ul>
              </div>
            ) : (
              <div className="bg-[#DCFCE7] text-[#15803D] rounded-[8px] px-3.5 py-2.5 text-[12.5px] font-medium">
                Seluruh parameter berada dalam batas aman.
              </div>
            )}

            <label className="inline-flex items-start gap-2 text-[13px] font-medium text-[#0F172A]">
              <input
                id="chk-verify"
                type="checkbox"
                checked={dataVerified}
                onChange={(e) => setDataVerified(e.target.checked)}
                className="w-4 h-4 mt-0.5 accent-[#3B3E95] shrink-0"
              />
              <span>Saya telah memverifikasi angka Uji Lab &amp; WAVE</span>
            </label>

            <button type="submit" disabled={submitting} className="tiwa-primary-btn w-full min-h-[44px]">
              {submitting && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
              <span>Hitung &amp; Rakit BoM 16 Kategori</span>
            </button>
          </div>
        </aside>
      </div>

      {toastMsg && (
        <div
          role="status"
          aria-live="polite"
          className="fixed right-6 bottom-6 z-[60] bg-[#0F172A] text-white text-[13px] font-medium px-4 py-2.5 rounded-[8px]"
        >
          {toastMsg}
        </div>
      )}
    </form>
  );
}
