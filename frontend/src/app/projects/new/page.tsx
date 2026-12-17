"use client";

import "./new-project.css";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, CheckCircle2, Database, Loader2 } from "lucide-react";
import { WorkspaceTopbar } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { RaisedButton } from "@/components/ui/raised-button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api, getAuthToken } from "@/lib/api";
import {
  SegmentedRadioGroup,
  TelemetryRail,
  UploadDropzone,
  type UploadedFileItem,
} from "@/components/projects/NewProjectParts";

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

export default function NewProjectPage() {
  const router = useRouter();
  const propNoRef = useRef<HTMLInputElement | null>(null);
  const clientNameRef = useRef<HTMLInputElement | null>(null);

  const [proposalNo, setProposalNo] = useState("BWRO 106/XI/2026");
  const [clientName, setClientName] = useState("RESORT BALI BARU");
  const [attnName, setAttnName] = useState("Chief Engineering");
  const [projectDate, setProjectDate] = useState("18 NOVEMBER 2026");
  const [systemType, setSystemType] = useState<"BWRO" | "SWRO">("BWRO");
  const [capacityCmd, setCapacityCmd] = useState<number>(96);
  const [rawTds, setRawTds] = useState<number>(2000);
  const [pricingMode, setPricingMode] = useState<"TIWA_ACTUAL" | "SDD_STANDARD">(
    "TIWA_ACTUAL"
  );

  // Validation errors triggered on blur / submit (never while actively typing)
  const [fieldErrors, setFieldErrors] = useState<{
    proposalNo?: string;
    clientName?: string;
  }>({});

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
  const [extraLabParams, setExtraLabParams] = useState<
    Array<{
      key: string;
      label: string;
      value: string;
      unit: string;
      limit: string;
      status?: string | null;
      autoDetected?: boolean;
    }>
  >([]);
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

  const [powerSupply, setPowerSupply] = useState("3ph_380v_1ph_220v");
  const [isCoastal, setIsCoastal] = useState(false);
  const [includeDist, setIncludeDist] = useState(true);
  const [includeRab, setIncludeRab] = useState<"NO" | "YES">("NO");
  const [projectNotes, setProjectNotes] = useState("");
  const [parsingBrief, setParsingBrief] = useState(false);
  const [briefApplied, setBriefApplied] = useState<string[]>([]);
  const [briefErr, setBriefErr] = useState<string | null>(null);
  const briefOverridesRef = useRef<Record<string, boolean>>({});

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
  const [ruleError, setRuleError] = useState<string | null>(null);
  const [activeModules, setActiveModules] = useState<Record<
    string,
    boolean
  > | null>(null);

  const [evalTab, setEvalTab] = useState<"rules" | "frp" | "modules">("rules");
  const [moduleFilter, setModuleFilter] = useState<
    "all" | "active" | "inactive"
  >("all");
  const [extracting, setExtracting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [labFilePath, setLabFilePath] = useState<string | null>(null);
  const [labFilePaths, setLabFilePaths] = useState<string[]>([]);
  const [waveFiles, setWaveFiles] = useState<UploadedFileItem[]>([]);
  const [activeWaveFileId, setActiveWaveFileId] = useState<string | null>(null);
  const [labFiles, setLabFiles] = useState<UploadedFileItem[]>([]);
  const labFilesRef = useRef<UploadedFileItem[]>([]);
  const [flashWaveSection, setFlashWaveSection] = useState(false);
  const [flashLabSection, setFlashLabSection] = useState(false);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg(null), 2800);
  };

  const triggerSectionFlash = (target: "wave" | "lab") => {
    if (target === "wave") {
      setFlashWaveSection(false);
      window.setTimeout(() => setFlashWaveSection(true), 10);
      window.setTimeout(() => setFlashWaveSection(false), 900);
    } else {
      setFlashLabSection(false);
      window.setTimeout(() => setFlashLabSection(true), 10);
      window.setTimeout(() => setFlashLabSection(false), 900);
    }
  };

  const applyWaveParams = (
    p: Record<string, unknown>,
    labelName: string
  ) => {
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
    showToast(`Data WAVE diterapkan dari ${labelName} (${capDay} m³/hari)`);
  };

  const cleanNum = (val: unknown, dec = 4) => Number(Number(val).toFixed(dec));

  const STANDARD_FORM_LAB_KEYS = new Set([
    "tds_ppm",
    "turbidity_ntu",
    "ph",
    "chlorine_ppm",
    "chloride_ppm",
    "silica_ppm",
    "sdi",
    "temperature_c",
    "h2s_ppm",
    "source_water_type",
    "hardness_ppm",
    "iron_ppm",
    "manganese_ppm",
    "coliform_cfu",
    "sample_source_name",
    "lab_name",
    "extractor_mode",
    "source_quotes",
    "lab_image_path",
    "lab_image_paths",
    "uploaded_filename",
    "uploaded_filenames",
    "matched_fields_count",
    "extra_parameters",
  ]);

  const KNOWN_EXTRA_LAB_META: Record<string, { label: string; unit: string }> = {
    calcium_ppm: { label: "Kalsium (Ca)", unit: "mg/L" },
    magnesium_ppm: { label: "Magnesium (Mg)", unit: "mg/L" },
    bicarbonate_ppm: { label: "Bikarbonat (HCO3)", unit: "mg/L" },
    sulfate_ppm: { label: "Sulfat (SO4)", unit: "mg/L" },
    aluminium_ppm: { label: "Aluminium (Al)", unit: "mg/L" },
    toc_ppm: { label: "TOC / Zat Organik", unit: "mg/L" },
    oil_grease_ppm: { label: "Oil & Grease", unit: "mg/L" },
    color_tcu: { label: "Warna (Color)", unit: "TCU" },
  };

  const applyLabParams = (
    l: Record<string, unknown>,
    labelName: string
  ) => {
    if (l.tds_ppm != null) setRawTds(cleanNum(l.tds_ppm, 2));
    if (l.turbidity_ntu != null) setTurbidity(cleanNum(l.turbidity_ntu, 3));
    if (l.ph != null) setPh(cleanNum(l.ph, 2));
    if (l.chlorine_ppm != null) setChlorine(cleanNum(l.chlorine_ppm, 3));
    if (l.chloride_ppm != null) setChloridePpm(cleanNum(l.chloride_ppm, 2));
    if (l.silica_ppm != null) setSilicaPpm(cleanNum(l.silica_ppm, 2));
    if (l.sdi != null) setSdiVal(cleanNum(l.sdi, 2));
    if (l.temperature_c != null) setTemperatureC(cleanNum(l.temperature_c, 1));
    if (l.h2s_ppm != null) setH2sPpm(cleanNum(l.h2s_ppm, 3));
    if (l.source_water_type) setSourceWaterType(String(l.source_water_type));
    if (l.hardness_ppm != null) setHardness(cleanNum(l.hardness_ppm, 2));
    if (l.iron_ppm != null) setIronPpm(cleanNum(l.iron_ppm, 3));
    if (l.manganese_ppm != null) setManganesePpm(cleanNum(l.manganese_ppm, 3));
    if (l.coliform_cfu != null) setColiform(cleanNum(l.coliform_cfu, 1));
    if (l.lab_image_path) setLabFilePath(String(l.lab_image_path));

    const detectedExtras: Array<{
      key: string;
      label: string;
      value: string;
      unit: string;
      limit: string;
      status?: string | null;
      autoDetected?: boolean;
    }> = [];

    // Append known non-grid keys (e.g. calcium_ppm, sulfate_ppm, color_tcu) if detected
    for (const [k, meta] of Object.entries(KNOWN_EXTRA_LAB_META)) {
      if (l[k] != null && String(l[k]).trim() !== "") {
        detectedExtras.push({
          key: k,
          label: meta.label,
          value: String(l[k]),
          unit: meta.unit,
          limit: "",
          autoDetected: true,
        });
      }
    }

    // Append dynamic extra_parameters returned by extractor
    if (Array.isArray(l.extra_parameters)) {
      for (const raw of l.extra_parameters) {
        if (!raw || typeof raw !== "object") continue;
        const item = raw as Record<string, unknown>;
        const label = String(item.label || item.name || item.key || "").trim();
        const val = item.value;
        if (!label || val == null || String(val).trim() === "") continue;
        const key = String(item.key || label.toLowerCase().replace(/[^a-z0-9]+/g, "_"));
        detectedExtras.push({
          key,
          label,
          value: String(val),
          unit: String(item.unit || "-"),
          limit: item.limit != null ? String(item.limit) : "",
          status: item.status != null ? String(item.status) : null,
          autoDetected: true,
        });
      }
    }

    // Also catch any unexpected scalar keys from lab JSON not in STANDARD_FORM_LAB_KEYS
    for (const [k, v] of Object.entries(l)) {
      if (STANDARD_FORM_LAB_KEYS.has(k) || k in KNOWN_EXTRA_LAB_META) continue;
      if (v == null || typeof v === "object" || String(v).trim() === "") continue;
      detectedExtras.push({
        key: k,
        label: k.replace(/_/g, " ").toUpperCase(),
        value: String(v),
        unit: "-",
        limit: "",
        autoDetected: true,
      });
    }

    if (detectedExtras.length > 0) {
      setExtraLabParams((prev) => {
        const mergedMap = new Map(prev.map((p) => [p.key, p]));
        for (const item of detectedExtras) {
          mergedMap.set(item.key, item);
        }
        return Array.from(mergedMap.values());
      });
    }

    triggerSectionFlash("lab");
    showToast(
      detectedExtras.length > 0
        ? `Data Uji Lab diterapkan dari ${labelName} (+${detectedExtras.length} parameter tambahan)`
        : `Data Uji Lab diterapkan dari ${labelName}`
    );
  };

  const buildExtraLabPayload = () => {
    const knownOverrides: Record<string, number> = {};
    const extraList: Array<{
      key: string;
      label: string;
      value: number | string;
      unit: string;
      limit: string | null;
      status: string | null;
    }> = [];
    for (const item of extraLabParams) {
      const label = item.label.trim();
      const rawVal = item.value.trim();
      if (!label || !rawVal) continue;
      const num = Number(rawVal.replace(",", "."));
      const val: number | string = !Number.isNaN(num) && /^-?[\d.,]+$/.test(rawVal) ? num : rawVal;
      if (item.key in KNOWN_EXTRA_LAB_META && typeof val === "number") {
        knownOverrides[item.key] = val;
      } else {
        extraList.push({
          key: item.key || label.toLowerCase().replace(/[^a-z0-9]+/g, "_"),
          label,
          value: val,
          unit: item.unit.trim() || "-",
          limit: item.limit.trim() || null,
          status: item.status ?? null,
        });
      }
    }
    return { knownOverrides, extraList };
  };

  const mergeAndApplyLabItems = (items: UploadedFileItem[]) => {
    const valid = items.filter(
      (it) => it.status === "uploaded" && it.parsed
    );
    if (valid.length === 0) {
      setLabFilePath(null);
      setLabFilePaths([]);
      return;
    }
    const merged: Record<string, unknown> = {};
    const paths: string[] = [];
    const mergedExtras: unknown[] = [];
    for (const item of valid) {
      const src = item.parsed || {};
      if (item.filePath) paths.push(item.filePath);
      if (Array.isArray(src.extra_parameters)) {
        mergedExtras.push(...src.extra_parameters);
      }
      for (const [k, v] of Object.entries(src)) {
        if (v !== null && v !== undefined && k !== "source_quotes" && k !== "extra_parameters") {
          merged[k] = v;
        }
      }
    }
    if (mergedExtras.length > 0) merged.extra_parameters = mergedExtras;
    if (paths.length > 0) merged.lab_image_path = paths[0];
    setLabFilePaths(paths);
    setLabFilePath(paths[0] || null);
    const label =
      valid.length === 1
        ? valid[0].fileName
        : `${valid.length} file Uji Lab`;
    applyLabParams(merged, label);
  };

  const refreshRules = async () => {
    if (!getAuthToken()) return;
    setRuleLoading(true);
    try {
      const { knownOverrides, extraList } = buildExtraLabPayload();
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
          ...knownOverrides,
          ...(extraList.length > 0 ? { extra_parameters: extraList } : {}),
        },
        projection_params: {
          feed_tds_ppm: rawTds,
          feed_flow_m3h: feedFlow,
          recovery_pct: recoveryPct,
          system_type: systemType,
          lsi: 0,
        },
        field_notes: {
          is_coastal_corrosive: isCoastal,
          include_distribution_system: includeDist,
        },
      });
      setRulePreview(res);
      setActiveModules({ ...res.active_modules, ...briefOverridesRef.current });
      setRuleError(null);
    } catch (e: unknown) {
      const msg =
        e instanceof Error ? e.message : "Gagal memuat evaluasi aturan sistem.";
      if (
        !msg.toLowerCase().includes("401") &&
        !msg.toLowerCase().includes("token") &&
        !msg.toLowerCase().includes("login")
      ) {
        setRuleError(msg);
      }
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

  const makeUploadId = (prefix: string) =>
    `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

  const formatWaveDetail = (p: Record<string, unknown>) => {
    const mModel = String(p.membrane_model || "BW30 PRO-400");
    const mQty = Number(p.membrane_qty || 4);
    const vessels = Number(p.pv_qty || 1);
    const capDay = Math.round(Number(p.product_flow_m3h || 4) * 24);
    return `Membran ${mModel} (${mQty} pcs / ${vessels} PV · ${capDay} m³/hari)`;
  };

  const applySampleWave = async (key: "finns" | "parewa") => {
    setExtracting(true);
    setError(null);
    const sampleName =
      key === "parewa"
        ? "SUMMARY Export Projection Parewa Catering BWRO 6 CMD 2000 ppm.pdf"
        : "SUMMARY export Projection Finns Beach Club VIP Area BWRO 96 CMD 2000 ppm.pdf";
    const tempId = makeUploadId("sample-wave");
    setWaveFiles([
      {
        id: tempId,
        fileName: sampleName,
        fileSize: null,
        status: "processing",
        detail: "Membaca debit, recovery, dan membran...",
      },
    ]);
    try {
      const p = await api.extractSampleWave(key);
      const fileName = String(p.uploaded_filename || sampleName);
      setWaveFiles([
        {
          id: tempId,
          fileName,
          fileSize: null,
          status: "uploaded",
          detail: formatWaveDetail(p),
          filePath: p.projection_file_path
            ? String(p.projection_file_path)
            : null,
          matchedFieldsCount: Number(p.matched_fields_count ?? 0),
          parsed: p,
        },
      ]);
      setActiveWaveFileId(tempId);
      applyWaveParams(p, fileName);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Gagal memuat sample WAVE";
      setError(msg);
      setWaveFiles([
        {
          id: tempId,
          fileName: sampleName,
          fileSize: null,
          status: "error",
          detail: msg,
        },
      ]);
    } finally {
      setExtracting(false);
    }
  };

  const applySampleLab = async () => {
    setExtracting(true);
    setError(null);
    const sampleName = "sample_lab_finns.png";
    const tempId = makeUploadId("sample-lab");
    const processingSample: UploadedFileItem[] = [
      {
        id: tempId,
        fileName: sampleName,
        fileSize: null,
        status: "processing",
        detail: "Mengekstrak parameter air baku...",
      },
    ];
    labFilesRef.current = processingSample;
    setLabFiles(processingSample);
    try {
      const l = await api.extractSampleLab();
      const matched = Number(l.matched_fields_count ?? 0);
      if (matched <= 0) {
        const errList: UploadedFileItem[] = [
          {
            id: tempId,
            fileName: sampleName,
            fileSize: null,
            status: "error",
            detail: "Tidak ada angka parameter kualitas air yang terbaca.",
          },
        ];
        labFilesRef.current = errList;
        setLabFiles(errList);
      } else {
        const nextItems: UploadedFileItem[] = [
          {
            id: tempId,
            fileName: String(l.uploaded_filename || sampleName),
            fileSize: null,
            status: "uploaded",
            detail: `${matched} parameter terisi`,
            filePath: l.lab_image_path ? String(l.lab_image_path) : "/media/sample_lab_finns.png",
            matchedFieldsCount: matched,
            parsed: l,
          },
        ];
        labFilesRef.current = nextItems;
        setLabFiles(nextItems);
        mergeAndApplyLabItems(nextItems);
      }
    } catch (e: unknown) {
      const msg =
        e instanceof Error ? e.message : "Gagal memuat sample Uji Lab";
      setError(msg);
      const errList: UploadedFileItem[] = [
        {
          id: tempId,
          fileName: sampleName,
          fileSize: null,
          status: "error",
          detail: msg,
        },
      ];
      labFilesRef.current = errList;
      setLabFiles(errList);
    } finally {
      setExtracting(false);
    }
  };

  const handleLoadSampleData = async () => {
    await applySampleWave("finns");
    await applySampleLab();
    setClientName((prev) =>
      !prev.trim() || prev.trim() === "RESORT BALI BARU"
        ? "FINNS BEACH CLUB VIP AREA"
        : prev
    );
    setChloridePpm((prev) => (prev === "" ? 120 : prev));
    setSilicaPpm((prev) => (prev === "" ? 18 : prev));
    setSdiVal((prev) => (prev === "" ? 2.5 : prev));
  };

  const mapBatchResponse = (
    batch: Array<{ id: string; file: File }>,
    results: Array<{
      uploaded_filename?: string;
      file_size?: number;
      projection_file_path?: string | null;
      lab_image_path?: string | null;
      matched_fields_count?: number;
      status?: "uploaded" | "error";
      error?: string | null;
      params?: Record<string, unknown> | null;
    }>,
    fallbackSingle: Record<string, unknown> | null,
    pathField: "projection_file_path" | "lab_image_path",
    defaultErr: string,
    formatDetail: (params: Record<string, unknown>, count: number) => string
  ) => {
    const normalized =
      results.length > 0
        ? results
        : fallbackSingle
          ? [
              {
                uploaded_filename: String(
                  fallbackSingle.uploaded_filename || batch[0].file.name
                ),
                file_size: batch[0].file.size,
                [pathField]: fallbackSingle[pathField]
                  ? String(fallbackSingle[pathField])
                  : null,
                matched_fields_count: Number(
                  fallbackSingle.matched_fields_count ?? 0
                ),
                status:
                  Number(fallbackSingle.matched_fields_count ?? 0) > 0
                    ? ("uploaded" as const)
                    : ("error" as const),
                error:
                  Number(fallbackSingle.matched_fields_count ?? 0) > 0
                    ? null
                    : defaultErr,
                params: fallbackSingle,
              },
            ]
          : [];

    const byId = new Map<string, UploadedFileItem>();
    let latestValid: UploadedFileItem | null = null;
    batch.forEach(({ id, file }, idx) => {
      const r = normalized[idx];
      const parsed = r?.params || null;
      const count = Number(r?.matched_fields_count ?? 0);
      const ok = Boolean(r && r.status === "uploaded" && parsed && count > 0);
      const item: UploadedFileItem =
        ok && parsed
          ? {
              id,
              fileName: r.uploaded_filename || file.name,
              fileSize: r.file_size ?? file.size,
              status: "uploaded",
              detail: formatDetail(parsed, count),
              filePath: r[pathField] ? String(r[pathField]) : null,
              matchedFieldsCount: count,
              parsed,
            }
          : {
              id,
              fileName: file.name,
              fileSize: file.size,
              status: "error",
              detail: r?.error || defaultErr,
            };
      byId.set(id, item);
      if (item.status === "uploaded") latestValid = item;
    });
    return { byId, latestValid };
  };

  const handleFilesExtract = async (
    projPicked: File[],
    labPicked: File[]
  ) => {
    if (projPicked.length === 0 && labPicked.length === 0) return;
    setExtracting(true);
    setError(null);

    const projBatch = projPicked.map((f) => ({
      id: makeUploadId("wave"),
      file: f,
    }));
    const labBatch = labPicked.map((f) => ({
      id: makeUploadId("lab"),
      file: f,
    }));

    if (projBatch.length > 0) {
      setWaveFiles((prev) => [
        ...prev,
        ...projBatch.map(({ id, file }) => ({
          id,
          fileName: file.name,
          fileSize: file.size,
          status: "processing" as const,
          detail: "Mengekstrak parameter WAVE...",
        })),
      ]);
    }
    if (labBatch.length > 0) {
      const queuedLabs: UploadedFileItem[] = [
        ...labFilesRef.current,
        ...labBatch.map(({ id, file }) => ({
          id,
          fileName: file.name,
          fileSize: file.size,
          status: "processing" as const,
          detail: "Mengekstrak parameter lab air...",
        })),
      ];
      labFilesRef.current = queuedLabs;
      setLabFiles(queuedLabs);
    }

    try {
      const fd = new FormData();
      for (const { file } of projBatch) {
        fd.append("projection_files", file);
      }
      for (const { file } of labBatch) {
        fd.append("lab_files", file);
      }
      const res = await api.extractDocuments(fd);

      if (projBatch.length > 0) {
        const { byId, latestValid } = mapBatchResponse(
          projBatch,
          res.projection_files || [],
          res.projection_params,
          "projection_file_path",
          "Tidak ditemukan parameter DuPont WAVE (.pdf / .xlsx) di file ini.",
          (p) => formatWaveDetail(p)
        );
        setWaveFiles((prev) => prev.map((it) => byId.get(it.id) || it));
        if (latestValid) {
          const pickedValid = latestValid as UploadedFileItem;
          setActiveWaveFileId(pickedValid.id);
          if (pickedValid.parsed) {
            applyWaveParams(pickedValid.parsed, pickedValid.fileName);
          }
        } else {
          setError(
            "Tidak ada file Summary WAVE yang berhasil diekstrak dari batch ini."
          );
        }
      }

      if (labBatch.length > 0) {
        const { byId, latestValid } = mapBatchResponse(
          labBatch,
          res.lab_files || [],
          res.lab_params,
          "lab_image_path",
          "Tidak ada parameter kualitas air yang terbaca; isi manual di bawah.",
          (_l, count) => `${count} parameter terisi`
        );
        const nextLabItems = labFilesRef.current.map(
          (it) => byId.get(it.id) || it
        );
        labFilesRef.current = nextLabItems;
        setLabFiles(nextLabItems);
        if (latestValid) {
          mergeAndApplyLabItems(nextLabItems);
        } else {
          setError(
            "Tidak ada parameter kualitas air yang terbaca dari file Uji Lab."
          );
        }
      }
    } catch (e: unknown) {
      const msg =
        e instanceof Error ? e.message : "Gagal mengekstrak dokumen";
      setError(msg);
      if (projBatch.length > 0) {
        const failedIds = new Set(projBatch.map((b) => b.id));
        setWaveFiles((prev) =>
          prev.map((it) =>
            failedIds.has(it.id)
              ? { ...it, status: "error", detail: msg }
              : it
          )
        );
      }
      if (labBatch.length > 0) {
        const failedIds = new Set(labBatch.map((b) => b.id));
        const nextErrLabs = labFilesRef.current.map((it) =>
          failedIds.has(it.id)
            ? { ...it, status: "error" as const, detail: msg }
            : it
        );
        labFilesRef.current = nextErrLabs;
        setLabFiles(nextErrLabs);
      }
    } finally {
      setExtracting(false);
    }
  };

  const handleSelectActiveWave = (id: string) => {
    const target = waveFiles.find(
      (it) => it.id === id && it.status === "uploaded" && it.parsed
    );
    if (!target || !target.parsed) return;
    setActiveWaveFileId(target.id);
    applyWaveParams(target.parsed, target.fileName);
  };

  const handleRemoveWaveFile = (id: string) => {
    const remaining = waveFiles.filter((it) => it.id !== id);
    setWaveFiles(remaining);
    if (activeWaveFileId === id) {
      const fallback = [...remaining]
        .reverse()
        .find((it) => it.status === "uploaded" && it.parsed);
      if (fallback && fallback.parsed) {
        setActiveWaveFileId(fallback.id);
        applyWaveParams(fallback.parsed, fallback.fileName);
      } else {
        setActiveWaveFileId(null);
      }
    }
  };

  const handleRemoveLabFile = (id: string) => {
    const remaining = labFilesRef.current.filter((it) => it.id !== id);
    labFilesRef.current = remaining;
    setLabFiles(remaining);
    mergeAndApplyLabItems(remaining);
  };

  const handleAnalyzeBrief = async () => {
    const trimmed = projectNotes.trim();
    if (trimmed.length < 3 || parsingBrief) return;
    setParsingBrief(true);
    setBriefErr(null);
    try {
      const res = await api.parseProjectBrief({
        notes: trimmed,
        current_system_type: systemType,
        current_capacity_m3_day: capacityCmd,
      });
      if (res.client_name) {
        setClientName(res.client_name);
        setFieldErrors((prev) => ({ ...prev, clientName: undefined }));
      }
      if (res.system_type) setSystemType(res.system_type);
      if (res.capacity_m3_day != null) {
        setCapacityCmd(res.capacity_m3_day);
        const pFlow = Number((res.capacity_m3_day / 24).toFixed(2));
        setProductFlow(pFlow);
        if (recoveryPct > 0) {
          setFeedFlow(Number((pFlow / (recoveryPct / 100)).toFixed(2)));
        }
      }
      if (res.raw_tds_ppm != null) setRawTds(res.raw_tds_ppm);
      if (res.source_water_type) setSourceWaterType(res.source_water_type);
      if (res.power_supply) setPowerSupply(res.power_supply);
      if (res.is_coastal_corrosive !== null) {
        setIsCoastal(res.is_coastal_corrosive);
      }
      if (res.include_distribution_system !== null) {
        setIncludeDist(res.include_distribution_system);
      }
      const modOverrides = res.recommended_modules || {};
      if (Object.keys(modOverrides).length > 0) {
        briefOverridesRef.current = {
          ...briefOverridesRef.current,
          ...modOverrides,
        };
        setActiveModules((prev) => ({ ...(prev || {}), ...modOverrides }));
      }
      setBriefApplied(res.applied_points || []);
      if (res.applied_points && res.applied_points.length > 0) {
        showToast(`${res.applied_points.length} parameter diterapkan dari catatan`);
      } else {
        setBriefErr("Tidak ada parameter teknis yang terdeteksi dari catatan tersebut.");
      }
    } catch (e: unknown) {
      setBriefErr(
        e instanceof Error
          ? e.message
          : "Gagal memproses catatan proyek dengan LLM"
      );
    } finally {
      setParsingBrief(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors: { proposalNo?: string; clientName?: string } = {};
    if (!proposalNo.trim()) {
      nextErrors.proposalNo = "Nomor proposal wajib diisi.";
    }
    if (!clientName.trim()) {
      nextErrors.clientName = "Nama klien wajib diisi.";
    }
    if (nextErrors.proposalNo || nextErrors.clientName) {
      setFieldErrors(nextErrors);
      if (nextErrors.proposalNo) propNoRef.current?.focus();
      else if (nextErrors.clientName) clientNameRef.current?.focus();
      return;
    }
    if (feedFlow <= 0 || productFlow <= 0 || recoveryPct <= 0 || recoveryPct > 100) {
      setError("Feed Flow & Product Flow harus > 0, dan Recovery harus antara 1% hingga 100%.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const { knownOverrides, extraList } = buildExtraLabPayload();
      const created = await api.createProject({
        proposal_no: proposalNo.trim(),
        client_name: clientName.trim(),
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
          ...knownOverrides,
          ...(extraList.length > 0 ? { extra_parameters: extraList } : {}),
          lab_image_path: labFilePath,
          lab_image_paths: labFilePaths,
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
          projection_file_paths: waveFiles
            .filter((it) => it.status === "uploaded" && it.filePath)
            .map((it) => String(it.filePath)),
        },
        field_notes_json: {
          power_supply: powerSupply,
          is_coastal_corrosive: isCoastal,
          product_tank_included: true,
          product_tank_capacity_l: 2000,
          product_tank_qty: Math.max(1, Math.ceil(capacityCmd / 20)),
          include_distribution_system: includeDist,
          include_rab: includeRab === "YES",
          notes: projectNotes.trim(),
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

  const missingParams = useMemo(() => {
    const miss: Array<{ key: string; label: string; inputId: string }> = [];
    if (chloridePpm === "")
      miss.push({ key: "cl", label: "Chloride", inputId: "cl-ion" });
    if (silicaPpm === "")
      miss.push({ key: "si", label: "Silica", inputId: "silica-ion" });
    if (sdiVal === "")
      miss.push({ key: "sdi", label: "SDI", inputId: "sdi-val" });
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
  }, [
    proposalNo,
    clientName,
    feedFlow,
    productFlow,
    missingParams.length,
    dataVerified,
  ]);

  const wettedMaterial =
    rulePreview?.wetted_material ||
    (isCoastal ||
    rawTds >= 3000 ||
    (chloridePpm !== "" && Number(chloridePpm) > 500)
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
        value: "> 0.1 ppm",
        note: "Organik atau warna terdeteksi",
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
        action:
          "Pompa Jockey SS316, UV Sterilizer, Post-Chlorine, dan Pressure Tank diaktifkan",
      });
    }
    rows.push({
      param: "TDS & Klorida",
      value: `${rawTds} ppm`,
      note:
        wettedMaterial === "SS316"
          ? "Korosif / TDS tinggi"
          : "< 3000 ppm, klorida aman",
      action:
        wettedMaterial === "SS316"
          ? "Pompa utama & komponen basah menggunakan SS316"
          : "Pompa utama menggunakan SS304 (Permeate tetap SS316)",
    });
    return rows;
  }, [
    turbidity,
    chlorine,
    hardness,
    rawTds,
    ironPpm,
    manganesePpm,
    includeDist,
    wettedMaterial,
  ]);

  const moduleEntries = Object.entries(activeModules || {});
  const totalMods = moduleEntries.length;
  const activeModsCount = moduleEntries.filter(([, v]) => v).length;
  const inactiveModsCount = totalMods - activeModsCount;

  const frpMediaItems = useMemo(() => {
    const list = rulePreview?.recommended_filter_media || [];
    return list.slice(0, 2).map((m) => ({
      label: m.stage_name.split(" ")[0],
      qty: Number(m.estimated_qty || 0),
    })).filter((m) => m.qty > 0);
  }, [rulePreview]);

  const frpMediaSummary = useMemo(() => {
    if (frpMediaItems.length === 0) return "Tidak ada";
    return frpMediaItems.map((m) => `${m.qty} ${m.label}`).join(" · ");
  }, [frpMediaItems]);

  const extraWarnings = useMemo(() => {
    return (
      rulePreview?.engineering_warnings?.filter(
        (w) =>
          !w.toLowerCase().includes("belum terisi") &&
          !w.toLowerCase().includes("kecepatan filtrasi")
      ).slice(0, 2) || []
    );
  }, [rulePreview]);

  const focusMissingInput = (inputId: string) => {
    const el = document.getElementById(inputId) as HTMLInputElement | null;
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.focus();
  };

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      aria-labelledby="new-project-form-heading"
      className="min-h-screen flex flex-col bg-[#FFFFFF]"
    >
      <WorkspaceTopbar
        title="Buat Penawaran"
        right={
          <div className="flex items-center gap-2">
            {extracting && (
              <Loader2
                className="w-4 h-4 animate-spin text-[#3B3E95]"
                aria-hidden="true"
              />
            )}
            <RaisedButton
              type="button"
              variant="surface"
              size="sm"
              disabled={extracting}
              onClick={handleLoadSampleData}
              data-testid="sample-data-btn"
              className="gap-1.5"
            >
              <Database
                className="w-3.5 h-3.5 text-[#3B3E95]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>{extracting ? "Memuat Sample..." : "Sample Data"}</span>
            </RaisedButton>
          </div>
        }
      />

      <div className="flex-1 grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_380px]">
        {/* LEFT PANE: RULED ARCHITECTURAL SECTIONS (ZERO FLOATING CARD CAGES) */}
        <div className="px-5 md:px-10 py-6 space-y-8 min-w-0">
          {error ? (
            <Alert variant="destructive">
              <AlertCircle className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              <AlertDescription className="font-medium">{error}</AlertDescription>
            </Alert>
          ) : null}

          {/* 1. IMPOR DOKUMEN */}
          <section aria-labelledby="sec-upload-title" className="space-y-3">
            <h2
              id="sec-upload-title"
              className="text-[15px] font-semibold text-[#0F172A]"
            >
              Impor Dokumen Engineering
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <UploadDropzone
                inputId="wave-upload-input"
                name="projectionFile"
                accept=".pdf,.xlsx,.xlsm"
                kind="wave"
                title="Summary WAVE"
                description="Debit, recovery, tekanan, dan membran"
                hint="PDF, XLSX, XLSM"
                items={waveFiles}
                activeItemId={activeWaveFileId}
                allowSelectActive
                onFilesSelected={(files) => handleFilesExtract(files, [])}
                onSelectActive={handleSelectActiveWave}
                onRemoveItem={handleRemoveWaveFile}
                onClearAll={() => {
                  setWaveFiles([]);
                  setActiveWaveFileId(null);
                }}
              />
              <UploadDropzone
                inputId="lab-upload-input"
                name="labFile"
                accept=".pdf,.png,.jpg,.jpeg"
                kind="lab"
                title="Hasil Uji Lab Air"
                description="TDS, turbidity, klorin, pH, besi, dan mangan"
                hint="PDF, PNG, JPG"
                items={labFiles}
                onFilesSelected={(files) => handleFilesExtract([], files)}
                onRemoveItem={handleRemoveLabFile}
                onClearAll={() => {
                  labFilesRef.current = [];
                  setLabFiles([]);
                  setLabFilePath(null);
                  setLabFilePaths([]);
                }}
              />
            </div>
          </section>

          {/* 1B. CATATAN KLIEN & KONDISI LAPANGAN (OPSIONAL) */}
          <section
            aria-labelledby="project-notes-label"
            className="pt-7 border-t border-[#E2E8F0]"
          >
            <div className="rounded-[16px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F6F8FB] px-[22px] pt-5 pb-[22px] shadow-[inset_0_1px_0_#ffffff,0_1px_1px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.14)]">
              <div className="flex items-baseline justify-between gap-3">
                <label
                  id="project-notes-label"
                  htmlFor="project-notes-input"
                  className="text-[16px] font-bold tracking-[-0.01em] text-[#0F172A]"
                >
                  Catatan lapangan
                </label>
                <span className="text-[13px] text-[#64748B]">Opsional</span>
              </div>
              <p className="mt-1 mb-3.5 text-[13.5px] text-[#64748B] leading-[1.4]">
                AI akan membaca catatan untuk melengkapi parameter dan narasi proposal.
              </p>

              <Textarea
                id="project-notes-input"
                name="projectNotes"
                rows={4}
                value={projectNotes}
                onChange={(e) => {
                  setProjectNotes(e.target.value);
                  if (briefErr) setBriefErr(null);
                }}
                placeholder="Contoh: resort pesisir, BWRO 50 m³/hari, listrik 1 phase 220V, air sumur bor agak keruh, perlu UV dan tangki distribusi."
                className="min-h-[120px] resize-y rounded-[12px] border-[#D8E1EC] bg-[#F3F6FA] px-3.5 py-3 text-[14px] leading-[1.5] text-[#0F172A] placeholder:text-[#94A3B8] shadow-[inset_0_2px_4px_rgba(15,23,42,0.08),0_1px_0_#ffffff] focus-visible:ring-[#4F6BED] focus-visible:bg-white"
              />

              <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  {briefErr ? (
                    <p role="alert" className="text-[13px] text-[#B91C1C]">
                      {briefErr}
                    </p>
                  ) : briefApplied.length > 0 ? (
                    <p className="text-[13px] text-[#15803D]">
                      Diterapkan: {briefApplied.join(" · ")}
                    </p>
                  ) : null}
                </div>

                <RaisedButton
                  type="button"
                  variant="surface"
                  onClick={handleAnalyzeBrief}
                  disabled={parsingBrief || projectNotes.trim().length < 3}
                  className="ml-auto min-h-[42px] rounded-[12px] px-[18px] text-[13.5px]"
                >
                  {parsingBrief ? (
                    <Loader2 className="w-4 h-4 animate-spin text-[#3B3E95]" aria-hidden="true" />
                  ) : null}
                  <span>
                    {parsingBrief ? "Menganalisis..." : "Isi parameter"}
                  </span>
                </RaisedButton>
              </div>
            </div>
          </section>

          {/* 2. IDENTITAS PROYEK & KONFIGURASI SISTEM */}
          <section id="sec-identitas" className="pt-7 border-t border-[#E2E8F0]">
            <fieldset className="space-y-5 min-w-0">
              <legend
                id="new-project-form-heading"
                className="text-[15px] font-semibold text-[#0F172A]"
              >
                Identitas Proyek &amp; Konfigurasi Sistem
              </legend>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label
                  htmlFor="prop-no"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Nomor proposal <span aria-hidden="true">*</span>
                </label>
                <input
                  ref={propNoRef}
                  id="prop-no"
                  name="proposalNo"
                  value={proposalNo}
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  enterKeyHint="next"
                  aria-invalid={fieldErrors.proposalNo ? "true" : undefined}
                  aria-describedby={
                    fieldErrors.proposalNo ? "prop-no-err" : undefined
                  }
                  onChange={(e) => {
                    setProposalNo(e.target.value);
                    if (fieldErrors.proposalNo && e.target.value.trim()) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        proposalNo: undefined,
                      }));
                    }
                  }}
                  onBlur={() => {
                    if (!proposalNo.trim()) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        proposalNo: "Nomor proposal wajib diisi.",
                      }));
                    }
                  }}
                  className="tiwa-input mono-num text-[14px]"
                  required
                />
                {fieldErrors.proposalNo && (
                  <p id="prop-no-err" className="mt-1 text-[13px] text-[#B91C1C]">
                    {fieldErrors.proposalNo}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="client-name"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Nama klien <span aria-hidden="true">*</span>
                </label>
                <input
                  ref={clientNameRef}
                  id="client-name"
                  name="clientName"
                  value={clientName}
                  enterKeyHint="next"
                  aria-invalid={fieldErrors.clientName ? "true" : undefined}
                  aria-describedby={
                    fieldErrors.clientName ? "client-name-err" : undefined
                  }
                  onChange={(e) => {
                    setClientName(e.target.value);
                    if (fieldErrors.clientName && e.target.value.trim()) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        clientName: undefined,
                      }));
                    }
                  }}
                  onBlur={() => {
                    if (!clientName.trim()) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        clientName: "Nama klien wajib diisi.",
                      }));
                    }
                  }}
                  className="tiwa-input text-[14px]"
                  required
                />
                {fieldErrors.clientName && (
                  <p
                    id="client-name-err"
                    className="mt-1 text-[13px] text-[#B91C1C]"
                  >
                    {fieldErrors.clientName}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="attn-name"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  UP / Attn
                </label>
                <input
                  id="attn-name"
                  name="attnName"
                  value={attnName}
                  enterKeyHint="next"
                  onChange={(e) => setAttnName(e.target.value)}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div>
                <label
                  htmlFor="prop-date"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Tanggal proposal
                </label>
                <input
                  id="prop-date"
                  name="projectDate"
                  value={projectDate}
                  enterKeyHint="next"
                  onChange={(e) => setProjectDate(e.target.value)}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <SegmentedRadioGroup
                name="systemType"
                legend="Jenis sistem"
                value={systemType}
                onChange={setSystemType}
                options={[
                  { value: "BWRO", label: "BWRO (Air Payau)" },
                  { value: "SWRO", label: "SWRO (Air Laut)" },
                ]}
              />

              <SegmentedRadioGroup
                name="pricingMode"
                legend="Mode rumus harga"
                value={pricingMode}
                onChange={setPricingMode}
                options={[
                  { value: "TIWA_ACTUAL", label: "Aktual TiWA" },
                  { value: "SDD_STANDARD", label: "Standar SDD" },
                ]}
              />

              <div>
                <label
                  htmlFor="cap-cmd"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Target kapasitas (m³/hari)
                </label>
                <input
                  id="cap-cmd"
                  name="capacityCmd"
                  type="number"
                  min={0}
                  value={capacityCmd}
                  onChange={(e) =>
                    setCapacityCmd(Number(e.target.value || 0))
                  }
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div>
                <label
                  htmlFor="raw-tds"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Raw Water TDS (ppm)
                </label>
                <input
                  id="raw-tds"
                  name="rawTds"
                  type="number"
                  min={0}
                  value={rawTds}
                  onChange={(e) => setRawTds(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div className="sm:col-span-2 space-y-1.5">
                <SegmentedRadioGroup
                  name="includeRab"
                  legend="Lampiran RAB di Proposal"
                  value={includeRab}
                  onChange={setIncludeRab}
                  options={[
                    { value: "NO", label: "Tanpa RAB (1 Paket)" },
                    { value: "YES", label: "Pakai RAB Detail Satuan" },
                  ]}
                />
                <p className="text-[12px] text-[#64748B]">
                  {includeRab === "NO"
                    ? "Hanya menampilkan harga lump-sum 1 paket di Quotation agar harga satuan komponen tidak terbuka ke klien."
                    : "Menyertakan halaman RAB Detail Spesifikasi beserta rincian harga satuan setiap item di proposal PDF/Word."}
                </p>
              </div>
            </div>
            </fieldset>
          </section>

          {/* 3. PARAMETER AIR BAKU (LAB) */}
          <section
            id="sec-lab"
            className={`pt-7 border-t border-[#E2E8F0] ${
              flashLabSection ? "animate-flash-confirm rounded-lg" : ""
            }`}
          >
            <fieldset className="space-y-5 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <legend className="text-[15px] font-semibold text-[#0F172A]">
                  Kualitas Air Baku &amp; Kondisi Lapangan
                </legend>
                {missingParams.length > 0 ? (
                  <Badge
                    role="status"
                    aria-live="polite"
                    variant="secondary"
                    className="gap-1.5 rounded-full border border-[#F59E0B]/60 bg-gradient-to-b from-[#FEF3C7] to-[#FDE68A]/75 px-3 py-1 text-[12.5px] font-semibold text-[#92400E] shadow-[inset_0_1px_0_rgba(255,255,255,0.8),0_1px_2px_rgba(180,83,9,0.12)]"
                  >
                    <AlertCircle className="w-3.5 h-3.5 text-[#D97706]" aria-hidden="true" />
                    <span>{missingParams.length} parameter kritis belum terisi</span>
                  </Badge>
                ) : (
                  <Badge
                    role="status"
                    aria-live="polite"
                    variant="secondary"
                    className="gap-1.5 rounded-full border border-[#86EFAC] bg-gradient-to-b from-[#F0FDF4] to-[#DCFCE7] px-3 py-1 text-[12.5px] font-semibold text-[#15803D] shadow-[inset_0_1px_0_rgba(255,255,255,0.8)]"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#16A34A]" aria-hidden="true" />
                    <span>Parameter kritis lengkap</span>
                  </Badge>
                )}
              </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label
                  htmlFor="turb-ntu"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Turbidity (NTU)
                </label>
                <input
                  id="turb-ntu"
                  name="turbidity"
                  type="number"
                  min={0}
                  step="0.1"
                  value={turbidity}
                  onChange={(e) => setTurbidity(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div>
                <label
                  htmlFor="chl-ppm"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Chlorine (ppm)
                </label>
                <input
                  id="chl-ppm"
                  name="chlorine"
                  type="number"
                  min={0}
                  step="0.01"
                  value={chlorine}
                  onChange={(e) => setChlorine(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div>
                <label
                  htmlFor="hard-ppm"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Hardness CaCO3 (ppm)
                </label>
                <input
                  id="hard-ppm"
                  name="hardness"
                  type="number"
                  min={0}
                  value={hardness}
                  onChange={(e) => setHardness(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>

              <div>
                <label
                  htmlFor="cl-ion"
                  className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
                >
                  Chloride Cl- (ppm)
                  <span className="text-[#DC2626] font-bold ml-0.5" aria-hidden="true">*</span>
                </label>
                <input
                  id="cl-ion"
                  name="chloridePpm"
                  type="number"
                  min={0}
                  required
                  aria-required="true"
                  value={chloridePpm}
                  onChange={(e) =>
                    setChloridePpm(
                      e.target.value === "" ? "" : Number(e.target.value)
                    )
                  }
                  className={`tiwa-input text-[14px] ${
                    chloridePpm === ""
                      ? "is-missing !border-[#F59E0B] !bg-[#FFFBEB]/70"
                      : ""
                  }`}
                />
              </div>

              <div>
                <label
                  htmlFor="silica-ion"
                  className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
                >
                  Silica SiO2 (ppm)
                  <span className="text-[#DC2626] font-bold ml-0.5" aria-hidden="true">*</span>
                </label>
                <input
                  id="silica-ion"
                  name="silicaPpm"
                  type="number"
                  min={0}
                  step="0.1"
                  required
                  aria-required="true"
                  value={silicaPpm}
                  onChange={(e) =>
                    setSilicaPpm(
                      e.target.value === "" ? "" : Number(e.target.value)
                    )
                  }
                  className={`tiwa-input text-[14px] ${
                    silicaPpm === ""
                      ? "is-missing !border-[#F59E0B] !bg-[#FFFBEB]/70"
                      : ""
                  }`}
                />
              </div>

              <div>
                <label
                  htmlFor="sdi-val"
                  className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
                >
                  SDI (15 min)
                  <span className="text-[#DC2626] font-bold ml-0.5" aria-hidden="true">*</span>
                </label>
                <input
                  id="sdi-val"
                  name="sdiVal"
                  type="number"
                  min={0}
                  step="0.1"
                  required
                  aria-required="true"
                  value={sdiVal}
                  onChange={(e) =>
                    setSdiVal(
                      e.target.value === "" ? "" : Number(e.target.value)
                    )
                  }
                  className={`tiwa-input text-[14px] ${
                    sdiVal === ""
                      ? "is-missing !border-[#F59E0B] !bg-[#FFFBEB]/70"
                      : ""
                  }`}
                />
              </div>

              <div>
                <label
                  htmlFor="ph-val"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  pH
                </label>
                <input
                  id="ph-val"
                  name="ph"
                  type="number"
                  min={0}
                  max={14}
                  step="0.1"
                  value={ph}
                  onChange={(e) => setPh(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="iron-ppm"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Besi / Fe (ppm)
                </label>
                <input
                  id="iron-ppm"
                  name="ironPpm"
                  type="number"
                  step="0.01"
                  value={ironPpm}
                  onChange={(e) => setIronPpm(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="mn-ppm"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Mangan / Mn (ppm)
                </label>
                <input
                  id="mn-ppm"
                  name="manganesePpm"
                  type="number"
                  step="0.01"
                  value={manganesePpm}
                  onChange={(e) =>
                    setManganesePpm(Number(e.target.value || 0))
                  }
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="coli-cfu"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Coliform (CFU/100ml)
                </label>
                <input
                  id="coli-cfu"
                  name="coliform"
                  type="number"
                  value={coliform}
                  onChange={(e) => setColiform(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="temp-c"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Temperatur (°C)
                </label>
                <input
                  id="temp-c"
                  name="temperatureC"
                  type="number"
                  value={temperatureC}
                  onChange={(e) =>
                    setTemperatureC(Number(e.target.value || 25))
                  }
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="h2s-ppm"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  H2S (ppm)
                </label>
                <input
                  id="h2s-ppm"
                  name="h2sPpm"
                  type="number"
                  step="0.01"
                  value={h2sPpm}
                  onChange={(e) => setH2sPpm(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
            </div>

            <div className="rounded-lg border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-[13px] font-semibold text-[#1E293B]">
                    Parameter Lab Tambahan
                  </p>
                  <p className="text-[12px] text-[#64748B]">
                    Otomatis ditambahkan jika hasil uji lab memuat parameter di luar form standar (mis. Arsen, Nitrat, Sulfat, DHL).
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setExtraLabParams((prev) => [
                      ...prev,
                      {
                        key: `custom_${Date.now()}_${prev.length + 1}`,
                        label: "",
                        value: "",
                        unit: "mg/L",
                        limit: "",
                        autoDetected: false,
                      },
                    ])
                  }
                  className="px-3 py-1.5 text-[12px] font-medium rounded-md border border-[#CBD5E1] bg-white text-[#0F172A] hover:bg-[#F1F5F9]"
                >
                  + Tambah Parameter
                </button>
              </div>

              {extraLabParams.length > 0 && (
                <div className="space-y-2 pt-1">
                  {extraLabParams.map((item, idx) => (
                    <div
                      key={item.key}
                      className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end bg-white p-2.5 rounded-md border border-[#E2E8F0]"
                    >
                      <div className="sm:col-span-4">
                        <label className="block text-[11px] font-medium text-[#64748B] mb-1">
                          Nama Parameter {item.autoDetected ? "(Terdeteksi Lab)" : ""}
                        </label>
                        <input
                          type="text"
                          value={item.label}
                          placeholder="mis. Arsenic (As)"
                          onChange={(e) =>
                            setExtraLabParams((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, label: e.target.value } : p
                              )
                            )
                          }
                          className="tiwa-input text-[13px]"
                        />
                      </div>
                      <div className="sm:col-span-3">
                        <label className="block text-[11px] font-medium text-[#64748B] mb-1">
                          Hasil Uji
                        </label>
                        <input
                          type="text"
                          value={item.value}
                          placeholder="0.05"
                          onChange={(e) =>
                            setExtraLabParams((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, value: e.target.value } : p
                              )
                            )
                          }
                          className="tiwa-input text-[13px]"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className="block text-[11px] font-medium text-[#64748B] mb-1">
                          Satuan
                        </label>
                        <input
                          type="text"
                          value={item.unit}
                          placeholder="mg/L"
                          onChange={(e) =>
                            setExtraLabParams((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, unit: e.target.value } : p
                              )
                            )
                          }
                          className="tiwa-input text-[13px]"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className="block text-[11px] font-medium text-[#64748B] mb-1">
                          Baku Mutu
                        </label>
                        <input
                          type="text"
                          value={item.limit}
                          placeholder="0.01"
                          onChange={(e) =>
                            setExtraLabParams((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, limit: e.target.value } : p
                              )
                            )
                          }
                          className="tiwa-input text-[13px]"
                        />
                      </div>
                      <div className="sm:col-span-1 flex justify-end">
                        <button
                          type="button"
                          onClick={() =>
                            setExtraLabParams((prev) =>
                              prev.filter((_, i) => i !== idx)
                            )
                          }
                          className="px-2.5 py-2 text-[12px] text-[#DC2626] hover:bg-[#FEF2F2] rounded-md"
                          title="Hapus parameter"
                        >
                          Hapus
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <SegmentedRadioGroup
                name="sourceWaterType"
                legend="Sumber air baku"
                value={sourceWaterType}
                onChange={setSourceWaterType}
                orientation="vertical"
                options={[
                  { value: "BOREHOLE", label: "Sumur Bor" },
                  { value: "PDAM", label: "PDAM" },
                  { value: "SURFACE", label: "Sungai" },
                  { value: "SEAWATER", label: "Air Laut" },
                ]}
              />

              <SegmentedRadioGroup
                name="powerSupply"
                legend="Sumber listrik"
                value={powerSupply}
                onChange={setPowerSupply}
                orientation="vertical"
                options={[
                  { value: "3ph_380v_1ph_220v", label: "3-Phase + 1-Phase" },
                  { value: "3ph_380v", label: "3-Phase 380V" },
                  { value: "1ph_220v", label: "1-Phase 220V" },
                ]}
              />
            </div>

            <div className="flex flex-wrap gap-6 pt-1">
              <label htmlFor="chk-coastal" className="tiwa-check-row">
                <input
                  id="chk-coastal"
                  name="isCoastal"
                  type="checkbox"
                  checked={isCoastal}
                  onChange={(e) => setIsCoastal(e.target.checked)}
                  className="tiwa-native-check"
                />
                <span>Area pesisir / korosif (Wajib SS316)</span>
              </label>
              <label htmlFor="chk-dist" className="tiwa-check-row">
                <input
                  id="chk-dist"
                  name="includeDist"
                  type="checkbox"
                  checked={includeDist}
                  onChange={(e) => setIncludeDist(e.target.checked)}
                  className="tiwa-native-check"
                />
                <span>Sertakan sistem distribusi (UV &amp; Chlorine)</span>
              </label>
            </div>
            </fieldset>
          </section>

          {/* 4. PARAMETER PROJECTION WAVE */}
          <section
            id="sec-wave"
            className={`pt-7 border-t border-[#E2E8F0] ${
              flashWaveSection ? "animate-flash-confirm rounded-lg" : ""
            }`}
          >
            <fieldset className="space-y-5 min-w-0">
              <legend className="text-[15px] font-semibold text-[#0F172A]">
                Parameter Hidraulik &amp; Membran (WAVE)
              </legend>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label
                  htmlFor="feed-flow"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Feed Flow (m³/jam)
                </label>
                <input
                  id="feed-flow"
                  name="feedFlow"
                  type="number"
                  min={0.01}
                  step="0.1"
                  value={feedFlow}
                  onChange={(e) => setFeedFlow(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="prod-flow"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Product Flow (m³/jam)
                </label>
                <input
                  id="prod-flow"
                  name="productFlow"
                  type="number"
                  min={0.01}
                  step="0.1"
                  value={productFlow}
                  onChange={(e) => setProductFlow(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="rec-pct"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Recovery (%)
                </label>
                <input
                  id="rec-pct"
                  name="recoveryPct"
                  type="number"
                  min={1}
                  max={100}
                  step="0.1"
                  value={recoveryPct}
                  onChange={(e) => setRecoveryPct(Number(e.target.value || 0))}
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="feed-press"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Feed Pressure (bar)
                </label>
                <input
                  id="feed-press"
                  name="feedPressureBar"
                  type="number"
                  min={0}
                  step="0.1"
                  value={feedPressureBar}
                  onChange={(e) =>
                    setFeedPressureBar(Number(e.target.value || 0))
                  }
                  className="tiwa-input text-[14px]"
                />
              </div>
              <div>
                <label
                  htmlFor="mem-model"
                  className="block text-[13px] font-medium text-[#475569] mb-1.5"
                >
                  Model membran
                </label>
                <input
                  id="mem-model"
                  name="membraneModel"
                  value={membraneModel}
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  onChange={(e) => setMembraneModel(e.target.value)}
                  className="tiwa-input mono-num text-[14px]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label
                    htmlFor="mem-qty"
                    className="block text-[13px] font-medium text-[#475569] mb-1.5"
                  >
                    Jml. membran
                  </label>
                  <input
                    id="mem-qty"
                    name="membraneQty"
                    type="number"
                    min={1}
                    value={membraneQty}
                    onChange={(e) =>
                      setMembraneQty(Number(e.target.value || 1))
                    }
                    className="tiwa-input text-[14px]"
                  />
                </div>
                <div>
                  <label
                    htmlFor="vessel-qty"
                    className="block text-[13px] font-medium text-[#475569] mb-1.5"
                  >
                    Jml. vessel
                  </label>
                  <input
                    id="vessel-qty"
                    name="pvQty"
                    type="number"
                    min={1}
                    value={pvQty}
                    onChange={(e) => setPvQty(Number(e.target.value || 1))}
                    className="tiwa-input text-[14px]"
                  />
                </div>
              </div>
            </div>
            </fieldset>
          </section>

          {/* 5. DETAIL EVALUASI PROSES */}
          <section
            id="sec-evaluasi"
            aria-labelledby="sec-evaluasi-title"
            className="pt-7 border-t border-[#E2E8F0] space-y-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <h2
                  id="sec-evaluasi-title"
                  className="text-[15px] font-semibold text-[#0F172A]"
                >
                  Evaluasi Proses &amp; Modul
                </h2>
                {ruleLoading && (
                  <span
                    role="status"
                    className="inline-flex items-center gap-1.5 text-[13px] text-[#475569]"
                  >
                    <Loader2
                      className="w-4 h-4 animate-spin text-[#3B3E95]"
                      aria-hidden="true"
                    />
                    <span>Memperbarui...</span>
                  </span>
                )}
              </div>
              <Tabs
                value={evalTab}
                onValueChange={(val) =>
                  setEvalTab(val as "rules" | "frp" | "modules")
                }
              >
                <TabsList aria-label="Detail evaluasi">
                  <TabsTrigger id="tab-rules" value="rules">
                    Aturan proses
                  </TabsTrigger>
                  <TabsTrigger id="tab-frp" value="frp">
                    Media &amp; FRP
                  </TabsTrigger>
                  <TabsTrigger id="tab-modules" value="modules">
                    Status modul
                  </TabsTrigger>
                </TabsList>
              </Tabs>
            </div>

            {ruleError && (
              <div
                role="alert"
                className="border-l-2 border-[#DC2626] bg-[#FEF2F2] px-4 py-3 text-[13px] text-[#B91C1C] flex flex-wrap items-center justify-between gap-3"
              >
                <span>{ruleError}</span>
                <button
                  type="button"
                  onClick={refreshRules}
                  className="min-h-[44px] px-3 rounded-[8px] border border-[#FCA5A5] bg-white font-semibold text-[#B91C1C] hover:bg-[#FEE2E2]"
                >
                  Muat ulang evaluasi
                </button>
              </div>
            )}

            {evalTab === "rules" && (
              <div
                id="panel-rules"
                role="tabpanel"
                aria-labelledby="tab-rules"
                className="w-full overflow-x-auto rounded-[14px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#FAFBFD] shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.14)]"
              >
                <table className="w-full border-collapse text-left text-[14px]">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-gradient-to-b from-[#F8FAFC] to-[#F1F5F9] shadow-[0_1px_0_#ffffff] text-[12.5px] font-semibold text-[#475569]">
                      <th scope="col" className="py-2.5 pl-4 pr-4">
                        Parameter
                      </th>
                      <th scope="col" className="py-2.5 pr-4">
                        Kondisi terukur
                      </th>
                      <th scope="col" className="py-2.5 pr-4">
                        Tindakan sistem
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {structuredRules.map((r, idx) => (
                      <tr
                        key={idx}
                        className="border-b border-[#E2E8F0] shadow-[0_1px_0_#ffffff] last:border-b-0 last:shadow-none"
                      >
                        <td className="py-3 pl-4 pr-4 font-semibold text-[#0F172A] align-top">
                          {r.param}
                        </td>
                        <td className="py-3 pr-4 align-top">
                          <span className="tabular-nums font-medium text-[13px] text-[#0F172A]">
                            {r.value}
                          </span>
                          {r.note && (
                            <span className="block text-[12.5px] text-[#64748B] mt-0.5">
                              {r.note}
                            </span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-[13.5px] text-[#475569] align-top">
                          {r.action}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {evalTab === "frp" && (
              <div
                id="panel-frp"
                role="tabpanel"
                aria-labelledby="tab-frp"
                className="grid grid-cols-1 sm:grid-cols-2 gap-4"
              >
                {rulePreview?.recommended_filter_media &&
                rulePreview.recommended_filter_media.length > 0 ? (
                  rulePreview.recommended_filter_media.map((fm) => (
                    <article
                      key={fm.module_key}
                      className="rounded-[14px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F6F8FB] px-[18px] py-4 flex flex-col gap-3 shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.05),0_10px_24px_-10px_rgba(15,23,42,0.16)]"
                    >
                      <div className="flex items-start justify-between gap-3 pb-3 border-b border-[#E2E8F0] shadow-[0_1px_0_#ffffff]">
                        <div>
                          <h3 className="text-[14px] font-bold tracking-[-0.01em] text-[#0F172A]">
                            {fm.stage_name}
                          </h3>
                          <p className="text-[13px] text-[#64748B] mt-0.5">
                            {fm.media_name}
                          </p>
                        </div>
                        <span className="inline-flex items-center rounded-full border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] px-2.5 py-0.5 text-[12.5px] font-semibold text-[#3B3E95] shadow-[inset_0_1px_0_rgba(255,255,255,0.9)] tabular-nums shrink-0">
                          {fm.estimated_qty} {fm.unit}
                        </span>
                      </div>
                      <dl className="grid grid-cols-[84px_1fr] gap-y-2 gap-x-2.5 text-[13px]">
                        <dt className="text-[#64748B]">Tabung</dt>
                        <dd className="text-[#0F172A] tabular-nums font-medium">
                          {fm.vessel_spec}
                        </dd>
                        <dt className="text-[#64748B]">Hidraulik</dt>
                        <dd>
                          {fm.module_key === "sand_filter" ? (
                            <span
                              className={`tabular-nums font-semibold ${
                                isVelOver
                                  ? "text-[#B91C1C]"
                                  : "text-[#0F172A]"
                              }`}
                            >
                              {frpVelocity.toFixed(2)} m/h (
                              {isVelOver ? "melebihi 15 m/h" : "aman <= 15 m/h"}
                              )
                            </span>
                          ) : (
                            <span className="tabular-nums font-medium text-[#0F172A]">
                              EBCT {frpEbct.toFixed(1)} min
                            </span>
                          )}
                        </dd>
                        <dt className="text-[#64748B]">Valve</dt>
                        <dd className="text-[#0F172A]">{fm.valve_type}</dd>
                        <dt className="text-[#64748B]">Dasar</dt>
                        <dd className="text-[#475569]">{fm.trigger_reason}</dd>
                      </dl>
                    </article>
                  ))
                ) : ruleLoading ? (
                  <p role="status" className="text-[13px] text-[#475569]">
                    Memuat rekomendasi media filter FRP...
                  </p>
                ) : (
                  <p className="text-[13px] text-[#475569]">
                    Belum ada media filter FRP yang diaktifkan berdasarkan parameter saat ini.
                  </p>
                )}
              </div>
            )}

            {evalTab === "modules" && (
              <div
                id="panel-modules"
                role="tabpanel"
                aria-labelledby="tab-modules"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                  <div
                    className="inline-flex items-center gap-1 p-1 rounded-[11px] bg-[#E9EEF5] border border-[#D4DCE7] shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.09),0_1px_0_rgba(255,255,255,0.85)]"
                    role="group"
                    aria-label="Filter status modul"
                  >
                    <button
                      type="button"
                      aria-pressed={moduleFilter === "all"}
                      onClick={() => setModuleFilter("all")}
                      className={`min-h-[38px] px-3.5 rounded-[8px] border text-[13px] transition-all duration-150 ${
                        moduleFilter === "all"
                          ? "bg-gradient-to-b from-white to-[#F8FAFC] border-[#D8E1EC] text-[#3B3E95] font-semibold shadow-[0_1px_2px_rgba(15,23,42,0.08),inset_0_1px_0_#ffffff]"
                          : "border-transparent text-[#475569] hover:text-[#0F172A]"
                      }`}
                    >
                      Semua ({totalMods})
                    </button>
                    <button
                      type="button"
                      aria-pressed={moduleFilter === "active"}
                      onClick={() => setModuleFilter("active")}
                      className={`min-h-[38px] px-3.5 rounded-[8px] border text-[13px] transition-all duration-150 ${
                        moduleFilter === "active"
                          ? "bg-gradient-to-b from-white to-[#F8FAFC] border-[#D8E1EC] text-[#3B3E95] font-semibold shadow-[0_1px_2px_rgba(15,23,42,0.08),inset_0_1px_0_#ffffff]"
                          : "border-transparent text-[#475569] hover:text-[#0F172A]"
                      }`}
                    >
                      Aktif ({activeModsCount})
                    </button>
                    <button
                      type="button"
                      aria-pressed={moduleFilter === "inactive"}
                      onClick={() => setModuleFilter("inactive")}
                      className={`min-h-[38px] px-3.5 rounded-[8px] border text-[13px] transition-all duration-150 ${
                        moduleFilter === "inactive"
                          ? "bg-gradient-to-b from-white to-[#F8FAFC] border-[#D8E1EC] text-[#3B3E95] font-semibold shadow-[0_1px_2px_rgba(15,23,42,0.08),inset_0_1px_0_#ffffff]"
                          : "border-transparent text-[#475569] hover:text-[#0F172A]"
                      }`}
                    >
                      Nonaktif ({inactiveModsCount})
                    </button>
                  </div>
                  <RaisedButton
                    type="button"
                    variant="surface"
                    size="sm"
                    onClick={() => {
                      briefOverridesRef.current = {};
                      refreshRules();
                      showToast("Status modul dikembalikan ke hasil otomatis.");
                    }}
                    className="min-h-[42px] rounded-[11px] px-3.5 text-[13px]"
                  >
                    Kembalikan default
                  </RaisedButton>
                </div>

                {activeModules ? (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                    {MODULE_STAGES.map((stage) => {
                      const stageItems = stage.items.filter(
                        (m) => m.id in activeModules
                      );
                      const activeCount = stageItems.filter((m) =>
                        Boolean(activeModules[m.id])
                      ).length;
                      const visible = stageItems.filter((m) => {
                        const isAct = Boolean(activeModules[m.id]);
                        if (moduleFilter === "active" && !isAct) return false;
                        if (moduleFilter === "inactive" && isAct) return false;
                        return true;
                      });

                      return (
                        <div key={stage.id} className="flex flex-col gap-2">
                          <div className="flex items-center justify-between text-[13px] font-semibold text-[#0F172A] pb-1.5 border-b border-[#E2E8F0] shadow-[0_1px_0_#ffffff]">
                            <span>{stage.name}</span>
                            <span className="tabular-nums text-[#64748B]">
                              {activeCount}/{stageItems.length}
                            </span>
                          </div>
                          {visible.length === 0 ? (
                            <p className="text-[13px] text-[#475569]">
                              Tidak ada modul yang sesuai filter.
                            </p>
                          ) : (
                            <ul className="flex flex-col gap-2">
                              {visible.map((m) => {
                                const isAct = Boolean(activeModules[m.id]);
                                return (
                                  <li key={m.id}>
                                    <button
                                      type="button"
                                      aria-pressed={isAct}
                                      onClick={() => {
                                        const next = !isAct;
                                        briefOverridesRef.current[m.id] = next;
                                        setActiveModules({
                                          ...activeModules,
                                          [m.id]: next,
                                        });
                                        showToast(
                                          `${m.label}: ${
                                            next ? "Aktif" : "Nonaktif"
                                          }`
                                        );
                                      }}
                                      className={`w-full flex items-center justify-between gap-2 min-h-[44px] px-3 rounded-[10px] border text-[13px] text-left transition-all duration-150 active:translate-y-[0.5px] ${
                                        isAct
                                          ? "border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#E8EDFF] text-[#3B3E95] font-semibold shadow-[inset_0_1px_0_rgba(255,255,255,0.9),0_1px_2px_rgba(59,62,149,0.12)]"
                                          : "border-[#E2E8F0] bg-gradient-to-b from-[#FAFBFD] to-[#F1F5F9] text-[#475569] shadow-[inset_0_1px_0_rgba(255,255,255,0.85)] hover:border-[#CBD5E1] hover:text-[#0F172A]"
                                      }`}
                                    >
                                      <span>{m.label}</span>
                                      <span className="inline-flex items-center gap-1.5 text-[12.5px] shrink-0">
                                        <span
                                          aria-hidden="true"
                                          className={`size-2 rounded-full ${
                                            isAct
                                              ? "bg-[#3B3E95] shadow-[0_0_0_2px_rgba(79,107,237,0.2)]"
                                              : "bg-[#CBD5E1]"
                                          }`}
                                        />
                                        <span>{isAct ? "Aktif" : "Nonaktif"}</span>
                                      </span>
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
                ) : ruleLoading ? (
                  <p role="status" className="text-[13px] text-[#475569]">
                    Memuat status modul proses...
                  </p>
                ) : (
                  <p className="text-[13px] text-[#475569]">
                    Data modul belum tersedia.
                  </p>
                )}
              </div>
            )}
          </section>
        </div>

        {/* RIGHT PANE: PINNED ARCHITECTURAL SUMMARY & CTA */}
        <TelemetryRail
          systemType={systemType}
          capacityCmd={capacityCmd}
          wettedMaterial={wettedMaterial}
          frpVelocity={frpVelocity}
          isVelOver={isVelOver}
          velGaugePct={velGaugePct}
          rawTds={rawTds}
          rulesCount={structuredRules.length}
          activeModsCount={activeModsCount}
          totalMods={totalMods}
          frpMediaSummary={frpMediaSummary}
          frpMediaItems={frpMediaItems}
          readinessPct={readinessPct}
          missingParams={missingParams}
          extraWarnings={extraWarnings}
          dataVerified={dataVerified}
          onToggleVerified={setDataVerified}
          submitting={submitting}
          onFocusMissing={focusMissingInput}
        />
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
