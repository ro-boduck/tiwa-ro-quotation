export interface CategoryBlock {
  code: string;
  name: string;
  order: number;
  is_labor: boolean;
}

export interface MasterItem {
  id: number;
  sku_code: string;
  category_code: string;
  category_name: string;
  section_type: string;
  standard_name: string;
  aliases_json: string[];
  unit: string;
  specs_json: Record<string, unknown>;
  unit_cost: number;
  default_shipping_cost: number;
  price_source: string;
  source_url: string | null;
  price_updated_at: string;
  product_image_path: string | null;
  diagram_symbol_id: string | null;
}

export interface ProjectBomItem {
  id: number;
  project_id: number;
  item_id: number | null;
  section_type: "RO_MAIN" | "DISTRIBUTION";
  category_code: string;
  category_name: string;
  subgroup: string;
  sort_order: number;
  item_name: string;
  specs_note: string;
  qty: number;
  unit: string;
  unit_cost: number;
  shipping_cost: number;
  power_kw: number;
  formula_note: string;
  price_status: "CATALOG" | "MARKETPLACE" | "STALE" | "ESTIMATE" | "NEEDS_MANUAL_QUOTE";
  source_url: string | null;
  is_active: boolean;
  line_total: number;
}

export interface ProjectSummary {
  pricing_mode: "TIWA_ACTUAL" | "SDD_STANDARD";
  include_distribution_system: boolean;
  include_rab?: boolean;
  category_subtotals_ro: Record<string, number>;
  category_subtotals_dist: Record<string, number>;
  ro_material_hpp: number;
  ro_labor_workshop: number;
  ro_labor_field: number;
  ro_labor_total: number;
  ro_total_hpp: number;
  ro_unit_selling_price: number;
  ro_installation_selling_price: number;
  ro_total_selling: number;
  dist_material_hpp: number;
  dist_labor_workshop: number;
  dist_labor_field: number;
  dist_labor_total: number;
  dist_total_hpp: number;
  dist_selling_price: number;
  dist_installation_selling_price: number;
  dist_total_selling: number;
  total_hpp_all: number;
  subtotal_excl_ppn: number;
  ppn_11_amount: number;
  grand_total_incl_ppn: number;
  gross_margin_idr: number;
  gross_margin_pct: number;
  ro_main_pump_kw: number;
  ro_power_kw: number;
  dist_power_kw: number;
  total_power_kw: number;
  unpriced_active_items_count: number;
  unpriced_active_items: { id: number; item_name: string; category_code: string }[];
  stale_items_count: number;
  sec_kwh_m3?: number;
  estimate_items_count?: number;
  valid_until?: string;
  is_expired?: boolean;
  risk_tier?: string;
  risk_reasons?: string[];
  engineering_warnings?: string[];
  missing_critical_params?: string[];
  pdf_export_locked: boolean;
}

export interface ExtractedFileResult {
  uploaded_filename: string;
  file_size?: number;
  projection_file_path?: string | null;
  lab_image_path?: string | null;
  matched_fields_count: number;
  status: "uploaded" | "error";
  error?: string | null;
  params?: Record<string, unknown> | null;
}

export interface ExtractDocumentsResponse {
  projection_params: Record<string, unknown> | null;
  lab_params: Record<string, unknown> | null;
  projection_files?: ExtractedFileResult[];
  lab_files?: ExtractedFileResult[];
}

export interface Project {
  id: number;
  proposal_no: string;
  client_name: string;
  attn_name: string;
  project_date: string;
  system_type: "BWRO" | "SWRO";
  capacity_m3_day: number;
  raw_tds_ppm: number;
  lab_params_json: Record<string, unknown>;
  projection_params_json: Record<string, unknown>;
  field_notes_json: Record<string, unknown>;
  active_modules_json: Record<string, boolean>;
  pricing_mode: "TIWA_ACTUAL" | "SDD_STANDARD";
  markup_material: number;
  markup_labor: number;
  include_ppn: boolean;
  summary_json: ProjectSummary;
  narrative_json: Record<string, string>;
  status: "DRAFT" | "READY" | "APPROVED";
  valid_until?: string | null;
  approved_by?: string | null;
  approved_at?: string | null;
  risk_tier?: "LOW" | "MEDIUM" | "HIGH" | string;
  data_verified_by_engineer?: boolean;
  is_reference: boolean;
  created_at: string;
  updated_at: string;
  bom_items: ProjectBomItem[];
  consistency_report?: ConsistencyReport | null;
}

export interface ConsistencyCheck {
  code: string;
  category: string;
  severity: "CRITICAL" | "WARNING" | "PASS";
  message: string;
  field: string;
}

export interface ConsistencyReport {
  overall_status: "PASS" | "WARN" | "FAIL";
  critical_count: number;
  warning_count: number;
  passed_count: number;
  checks: ConsistencyCheck[];
}

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  role: "ENGINEER" | "SALES" | "DIRECTOR" | "ADMIN" | "DEVELOPER" | string;
  is_active: boolean;
  created_at: string;
}

export interface CoPilotDiffItem {
  action: string;
  item_name: string;
  old_value: string;
  new_value: string;
  source_url?: string | null;
}

export interface CrawlTraceStep {
  step: number;
  action: string;
  target: string;
  status: string;
  detail: string;
}

export interface AuditLogEntry {
  id: number;
  project_id: number | null;
  actor_username: string;
  actor_role: string;
  action: string;
  detail_json: Record<string, unknown>;
  created_at: string;
}

export interface MarketplaceCandidate {
  title: string;
  price: number;
  store_name: string;
  location: string;
  url: string;
  source_domain: string;
  is_anomaly: boolean;
  anomaly_reason: string | null;
  tier: number;
  decision_confidence?: number | null;
  relevance_score?: number;
  is_reference_only?: boolean;
  specs_summary?: string | null;
  source_method?: string;
}

export interface MarketplaceSearchResponse {
  query_used: string;
  tier_used: number;
  from_cache: boolean;
  candidates: MarketplaceCandidate[];
  or_equal_substitutes: MasterItem[];
  crawl_steps?: CrawlTraceStep[];
  agent_summary?: string | null;
  blocked_domains?: string[];
}

export type CrawlSessionStatus =
  | "queued"
  | "running"
  | "paused"
  | "completed"
  | "error"
  | "stopped";

export interface CrawlSessionStartResponse {
  session_id: string;
  status: CrawlSessionStatus | string;
}

export interface CrawlCursorState {
  x_pct: number;
  y_pct: number;
  label: string;
  action?: string;
}

export interface CrawlSessionState {
  session_id: string;
  status: CrawlSessionStatus | string;
  query: string;
  current_url: string | null;
  page_title: string | null;
  step_num: number;
  max_steps: number;
  steps: CrawlTraceStep[];
  frame_seq: number;
  latest_frame_b64: string | null;
  cursor?: CrawlCursorState | null;
  result: MarketplaceSearchResponse | null;
  error: string | null;
}

export type CrawlLiveEvent =
  | { event: "snapshot"; data: CrawlSessionState }
  | {
      event: "status";
      data: {
        status: CrawlSessionStatus | string;
        current_url?: string | null;
        page_title?: string | null;
        step_num?: number;
        max_steps?: number;
      };
    }
  | {
      event: "frame";
      data: {
        frame_seq: number;
        frame_b64: string | null;
        current_url?: string | null;
        page_title?: string | null;
      };
    }
  | {
      event: "step";
      data: {
        step: CrawlTraceStep;
        step_num?: number;
        max_steps?: number;
        current_url?: string | null;
        page_title?: string | null;
      };
    }
  | {
      event: "cursor";
      data: CrawlCursorState;
    }
  | {
      event: "complete";
      data: {
        status: "completed";
        result: MarketplaceSearchResponse | null;
      };
    }
  | {
      event: "error";
      data: {
        status: string;
        error: string;
      };
    };

export interface SettingsData {
  llm_provider: string;
  gemini_model: string;
  gemini_decision_model: string;
  openai_model: string;
  rag_main_model?: string;
  quotation_llm_model?: string;
  deepseek_reasoning_effort?: string;
  rag_decider_model?: string;
  rag_embed_model?: string;
  rag_enable_reranker?: boolean;
  has_gemini_api_key: boolean;
  has_openai_api_key: boolean;
  has_serper_api_key: boolean;
  has_openrouter_api_key?: boolean;
  gemini_api_key_masked: string;
  openai_api_key_masked: string;
  serper_api_key_masked: string;
  openrouter_api_key_masked?: string;
  default_markup_material: number;
  default_markup_labor: number;
  ppn_rate: number;
  approval_threshold_idr: number;
  require_director_approval: boolean;
  quote_validity_days: number;
  min_gross_margin_pct: number;
  price_max_age_days: number;
  allow_external_llm_client_pii: boolean;
  camoufox_enabled?: boolean;
  camoufox_max_steps?: number;
  camoufox_timeout_seconds?: number;
  camoufox_headless?: boolean;
  camoufox_block_images?: boolean;
}

export interface RagDocumentMeta {
  doc_id: string;
  doc_title: string;
  form_no: string;
  revision: string;
  total_pages: number;
  chunk_count: number;
  source_type?: "builtin" | "custom" | string;
}

export interface RagSourceChunk {
  id: string;
  doc_id: string;
  doc_title: string;
  form_no: string;
  revision: string;
  page_num: number;
  chapter: string;
  section: string;
  score: number;
  excerpt: string;
  content: string;
}

export interface RagStatsResponse {
  total_documents: number;
  total_chunks: number;
  documents: RagDocumentMeta[];
  embed_quota_remaining_rpd?: number | null;
  embed_quota_limit_rpd?: number;
}

export interface RagUploadJobResponse {
  job_id: string;
  status: "queued" | "parsing" | "embedding" | "ready" | "failed" | string;
  doc_id: string;
  doc_title: string;
  form_no: string;
  revision: string;
  total_pages: number;
  chunk_count: number;
  source_type: string;
}

export interface RagUploadStatusResponse {
  job_id: string;
  doc_id: string | null;
  filename: string;
  status: "queued" | "parsing" | "embedding" | "ready" | "failed" | string;
  total_chunks: number;
  embedded_chunks: number;
  error_message: string | null;
  updated_at: string | null;
}

export interface RagDeleteResponse {
  deleted: boolean;
  doc_id: string;
}

export type RagThinkingLevel = "high" | "medium" | "low" | "none";

export type RagUiWidget =
  | {
      type: "spec_cards";
      title: string;
      items: Array<{
        label: string;
        value: string;
        unit?: string;
        status?: "normal" | "warning" | "critical";
        note?: string;
      }>;
    }
  | {
      type: "comparison_table";
      title: string;
      columns: string[];
      rows: string[][];
    }
  | {
      type: "checklist";
      title: string;
      steps: Array<{
        title: string;
        detail?: string;
        badge?: string;
      }>;
    }
  | {
      type: "bar_chart";
      title: string;
      unit?: string;
      items: Array<{
        label: string;
        value: number;
        max?: number;
        note?: string;
      }>;
    }
  | {
      type: "calculator";
      title: string;
      formula_type: "smbs_dosing" | "flux_lmh" | "recovery_pct" | "cip_tank";
      formula_label?: string;
      defaults?: Record<string, number>;
      note?: string;
    }
  | {
      type: "callout";
      variant?: "info" | "warning" | "danger";
      title: string;
      body: string;
    };

export interface RagQueryResponse {
  query: string;
  mode: "LLM_RAG" | "EXTRACTIVE_RAG" | string;
  answer: string;
  key_takeaways: string[];
  sources: RagSourceChunk[];
  total_indexed_chunks: number;
  ui_widgets?: RagUiWidget[];
  reasoning_effort_used?: string | null;
}

export interface CatalogImportCandidate {
  row_id: string;
  selected: boolean;
  sku_code: string;
  category_code: string;
  category_name: string;
  standard_name: string;
  unit: string;
  unit_cost: number;
  default_shipping_cost: number;
  aliases_json: string[];
  match_status: "NEW" | "UPDATE_BY_SKU" | "UPDATE_BY_NAME";
  matched_item_id: number | null;
  existing_name: string | null;
  existing_sku: string | null;
  existing_unit_cost: number | null;
  confidence: "HIGH" | "MEDIUM" | "LOW";
  source_ref: string;
  raw_excerpt: string;
  warnings: string[];
}

export interface CatalogImportPreviewResponse {
  file_name: string;
  file_type: string;
  extractor_mode: string;
  ocr_used: boolean;
  total_detected: number;
  new_count: number;
  update_count: number;
  warning_count: number;
  notices: string[];
  items: CatalogImportCandidate[];
}

export interface CatalogImportConfirmResponse {
  created_count: number;
  updated_count: number;
  skipped_count: number;
  total_committed: number;
  file_name: string;
  items: MasterItem[];
}

export interface ProjectBriefParseResponse {
  system_type: "BWRO" | "SWRO" | null;
  capacity_m3_day: number | null;
  raw_tds_ppm: number | null;
  source_water_type: "BOREHOLE" | "PDAM" | "SURFACE" | "SEAWATER" | null;
  power_supply: "1ph_220v" | "3ph_380v" | "3ph_380v_1ph_220v" | null;
  is_coastal_corrosive: boolean | null;
  include_distribution_system: boolean | null;
  client_name: string | null;
  recommended_modules: Record<string, boolean>;
  applied_points: string[];
  extractor_mode: string;
}
