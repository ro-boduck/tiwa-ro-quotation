from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class LabParamsSchema(BaseModel):
    tds_ppm: float | None = None
    turbidity_ntu: float | None = None
    ph: float | None = None
    iron_ppm: float | None = None
    manganese_ppm: float | None = None
    hardness_ppm: float | None = None
    chlorine_ppm: float | None = None
    chloride_ppm: float | None = None
    silica_ppm: float | None = None
    temperature_c: float | None = None
    calcium_ppm: float | None = None
    magnesium_ppm: float | None = None
    bicarbonate_ppm: float | None = None
    sulfate_ppm: float | None = None
    coliform_cfu: float | None = None
    h2s_ppm: float | None = None
    aluminium_ppm: float | None = None
    toc_ppm: float | None = None
    oil_grease_ppm: float | None = None
    sdi: float | None = None
    color_tcu: float | None = None
    source_water_type: str | None = None  # BOREHOLE | PDAM | SURFACE | SEAWATER
    sample_source_name: str | None = None
    lab_name: str | None = None
    lab_image_path: str | None = None
    lab_image_paths: list[str] | None = None
    uploaded_filenames: list[str] | None = None


class ProjectionParamsSchema(BaseModel):
    feed_flow_m3h: float = 8.0
    product_flow_m3h: float = 4.0
    recovery_pct: float = 50.0
    feed_pressure_bar: float = 12.0
    feed_tds_ppm: float = 2000.0
    permeate_tds_ppm: float = 18.39
    membrane_brand: str = "DuPont FilmTec"
    membrane_model: str = "BW30 PRO-400"
    membrane_qty: int = 4
    pv_qty: int = 1
    elements_per_pv: int = 4
    lsi: float = 0.0
    sdsi: float = 0.0
    specific_energy_kwh_m3: float | None = None
    projection_file_path: str | None = None
    projection_file_paths: list[str] | None = None
    uploaded_filenames: list[str] | None = None


class FieldNotesSchema(BaseModel):
    power_supply: str = "3ph_380v"  # "1ph_220v" | "3ph_380v"
    is_coastal_corrosive: bool = False
    raw_tank_included: bool = False
    product_tank_included: bool = True
    product_tank_capacity_l: int = 2000
    product_tank_qty: int = 5
    include_distribution_system: bool = False
    include_rab: bool = False
    blueprint_image_path: str | None = None
    notes: str = ""


class MasterItemCreate(BaseModel):
    sku_code: str
    category_code: str
    category_name: str | None = None
    section_type: str = "RO_MAIN"
    standard_name: str
    aliases_json: list[str] = Field(default_factory=list)
    unit: str = "pcs"
    specs_json: dict[str, Any] = Field(default_factory=dict)
    unit_cost: float = 0.0
    default_shipping_cost: float = 0.0
    currency: str = "IDR"
    fx_rate_idr: float = 1.0
    price_valid_until: datetime | None = None
    price_source: str = "MANUAL"
    source_url: str | None = None
    product_image_path: str | None = None
    diagram_symbol_id: str | None = None


class MasterItemUpdate(BaseModel):
    standard_name: str | None = None
    aliases_json: list[str] | None = None
    unit: str | None = None
    specs_json: dict[str, Any] | None = None
    unit_cost: float | None = None
    default_shipping_cost: float | None = None
    currency: str | None = None
    fx_rate_idr: float | None = None
    price_valid_until: datetime | None = None
    price_source: str | None = None
    source_url: str | None = None
    product_image_path: str | None = None


class MasterItemOut(BaseModel):
    id: int
    sku_code: str
    category_code: str
    category_name: str
    section_type: str
    standard_name: str
    aliases_json: list[str]
    unit: str
    specs_json: dict[str, Any]
    unit_cost: float
    default_shipping_cost: float
    currency: str = "IDR"
    fx_rate_idr: float = 1.0
    price_valid_until: datetime | None = None
    price_source: str
    source_url: str | None
    price_updated_at: datetime
    product_image_path: str | None
    diagram_symbol_id: str | None

    model_config = {"from_attributes": True}


class ProjectBomItemCreate(BaseModel):
    item_id: int | None = None
    section_type: Literal["RO_MAIN", "DISTRIBUTION"] = "RO_MAIN"
    category_code: str
    category_name: str | None = None
    subgroup: str = ""
    item_name: str = Field(..., min_length=1, max_length=400)
    specs_note: str = ""
    qty: float = Field(1.0, ge=0.0, le=100_000.0)
    unit: str = "pcs"
    unit_cost: float = Field(0.0, ge=0.0, le=100_000_000_000.0)
    shipping_cost: float = Field(0.0, ge=0.0, le=10_000_000_000.0)
    power_kw: float = Field(0.0, ge=0.0, le=100_000.0)
    formula_note: str = ""
    price_status: str = "CATALOG"
    source_url: str | None = None
    is_active: bool = True


class ProjectBomItemUpdate(BaseModel):
    item_name: str | None = Field(None, min_length=1, max_length=400)
    specs_note: str | None = None
    qty: float | None = Field(None, ge=0.0, le=100_000.0)
    unit: str | None = None
    unit_cost: float | None = Field(None, ge=0.0, le=100_000_000_000.0)
    shipping_cost: float | None = Field(None, ge=0.0, le=10_000_000_000.0)
    power_kw: float | None = Field(None, ge=0.0, le=100_000.0)
    price_status: str | None = None
    source_url: str | None = None
    is_active: bool | None = None


class ProjectBomItemOut(BaseModel):
    id: int
    project_id: int
    item_id: int | None
    section_type: str
    category_code: str
    category_name: str
    subgroup: str
    sort_order: int
    item_name: str
    specs_note: str
    qty: float
    unit: str
    unit_cost: float
    shipping_cost: float
    power_kw: float
    formula_note: str
    price_status: str
    source_url: str | None
    is_active: bool
    line_total: float = 0.0

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    proposal_no: str
    client_name: str
    attn_name: str = "Management"
    project_date: str = ""
    system_type: Literal["BWRO", "SWRO"] = "BWRO"
    capacity_m3_day: float = Field(96.0, gt=0.0, le=1_000_000.0)
    raw_tds_ppm: float = Field(2000.0, ge=0.0, le=200_000.0)
    lab_params_json: dict[str, Any] = Field(default_factory=dict)
    projection_params_json: dict[str, Any] = Field(default_factory=dict)
    field_notes_json: dict[str, Any] = Field(default_factory=dict)
    active_modules_json: dict[str, Any] | None = None
    pricing_mode: Literal["TIWA_ACTUAL", "SDD_STANDARD"] = "TIWA_ACTUAL"
    markup_material: float = Field(1.8, gt=0.0, le=50.0)
    markup_labor: float = Field(2.0, gt=0.0, le=50.0)
    include_ppn: bool = True
    auto_generate_bom: bool = True
    data_verified_by_engineer: bool = False

    @field_validator("projection_params_json")
    @classmethod
    def _validate_projection_params(cls, v: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(v, dict):
            return v
        for key in ("feed_flow_m3h", "product_flow_m3h"):
            if v.get(key) is not None and float(v[key]) < 0:
                raise ValueError(f"{key} tidak boleh negatif.")
        rec = v.get("recovery_pct")
        if rec is not None and (float(rec) <= 0 or float(rec) > 100):
            raise ValueError("recovery_pct harus di antara 0 dan 100%.")
        return v


class ProjectUpdate(BaseModel):
    proposal_no: str | None = None
    client_name: str | None = None
    attn_name: str | None = None
    project_date: str | None = None
    system_type: Literal["BWRO", "SWRO"] | None = None
    capacity_m3_day: float | None = Field(None, gt=0.0, le=1_000_000.0)
    raw_tds_ppm: float | None = Field(None, ge=0.0, le=200_000.0)
    lab_params_json: dict[str, Any] | None = None
    projection_params_json: dict[str, Any] | None = None
    field_notes_json: dict[str, Any] | None = None
    active_modules_json: dict[str, Any] | None = None
    pricing_mode: Literal["TIWA_ACTUAL", "SDD_STANDARD"] | None = None
    markup_material: float | None = Field(None, gt=0.0, le=50.0)
    markup_labor: float | None = Field(None, gt=0.0, le=50.0)
    include_ppn: bool | None = None
    narrative_json: dict[str, Any] | None = None
    status: Literal["DRAFT", "READY", "APPROVED"] | None = None
    data_verified_by_engineer: bool | None = None

    @field_validator("projection_params_json")
    @classmethod
    def _validate_projection_params(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(v, dict):
            return v
        for key in ("feed_flow_m3h", "product_flow_m3h"):
            if v.get(key) is not None and float(v[key]) < 0:
                raise ValueError(f"{key} tidak boleh negatif.")
        rec = v.get("recovery_pct")
        if rec is not None and (float(rec) <= 0 or float(rec) > 100):
            raise ValueError("recovery_pct harus di antara 0 dan 100%.")
        return v
    valid_until: datetime | None = None


class ProjectOut(BaseModel):
    id: int
    proposal_no: str
    client_name: str
    attn_name: str
    project_date: str
    system_type: str
    capacity_m3_day: float
    raw_tds_ppm: float
    lab_params_json: dict[str, Any]
    projection_params_json: dict[str, Any]
    field_notes_json: dict[str, Any]
    active_modules_json: dict[str, Any]
    pricing_mode: str
    markup_material: float
    markup_labor: float
    include_ppn: bool
    summary_json: dict[str, Any]
    narrative_json: dict[str, Any]
    status: str
    valid_until: datetime | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    risk_tier: str = "MEDIUM"
    data_verified_by_engineer: bool = False
    is_reference: bool
    created_at: datetime
    updated_at: datetime
    bom_items: list[ProjectBomItemOut] = Field(default_factory=list)
    consistency_report: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class ProjectListOut(BaseModel):
    id: int
    proposal_no: str
    client_name: str
    attn_name: str
    project_date: str
    system_type: str
    capacity_m3_day: float
    raw_tds_ppm: float
    pricing_mode: str
    summary_json: dict[str, Any]
    status: str
    valid_until: datetime | None = None
    approved_by: str | None = None
    risk_tier: str = "MEDIUM"
    data_verified_by_engineer: bool = False
    is_reference: bool
    updated_at: datetime

    model_config = {"from_attributes": True}


class CrawlTraceStep(BaseModel):
    step: int
    action: str
    target: str
    status: str
    detail: str = ""


class MarketplaceCandidate(BaseModel):
    title: str
    price: float
    store_name: str
    location: str
    url: str
    source_domain: str = "tokopedia.com"
    is_anomaly: bool = False
    anomaly_reason: str | None = None
    tier: int = 1
    decision_confidence: float | None = None
    relevance_score: float = 0.0
    is_reference_only: bool = True
    specs_summary: str | None = None
    source_method: str = "SERPER"


class MarketplaceSearchRequest(BaseModel):
    query: str
    bom_item_id: int | None = None
    material: str | None = None
    size: str | None = None
    relax_query: bool = False


class MarketplaceCrawlRequest(BaseModel):
    query: str
    bom_item_id: int | None = None
    specs_context: str | None = None
    source_preference: Literal["auto", "marketplace", "general"] = "auto"
    max_steps: int | None = None


class MarketplaceSearchResponse(BaseModel):
    query_used: str
    tier_used: int
    from_cache: bool
    candidates: list[MarketplaceCandidate]
    or_equal_substitutes: list[MasterItemOut] = Field(default_factory=list)
    crawl_steps: list[CrawlTraceStep] = Field(default_factory=list)
    agent_summary: str | None = None
    blocked_domains: list[str] = Field(default_factory=list)


class CrawlSessionStartResponse(BaseModel):
    session_id: str
    status: str


class CrawlSessionStateResponse(BaseModel):
    session_id: str
    status: str
    query: str
    current_url: str | None = None
    page_title: str | None = None
    step_num: int = 0
    max_steps: int = 6
    steps: list[CrawlTraceStep] = Field(default_factory=list)
    frame_seq: int = 0
    latest_frame_b64: str | None = None
    cursor: dict[str, Any] | None = None
    result: MarketplaceSearchResponse | None = None
    error: str | None = None


class ApplyPriceCandidateRequest(BaseModel):
    bom_item_id: int
    unit_cost: float
    shipping_cost: float = 0.0
    source_url: str | None = None
    price_status: Literal["MARKETPLACE", "CATALOG", "ESTIMATE", "NEEDS_MANUAL_QUOTE"] = "MARKETPLACE"
    save_to_master_catalog: bool = False
    custom_name: str | None = None


class CoPilotRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=1000)
    dry_run: bool = False
    crawl_plan_id: str | None = None
    allow_webscrape: bool = True

    @field_validator("instruction")
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Instruksi tidak boleh kosong.")
        return s


class CoPilotSuggestionItem(BaseModel):
    label: str
    command: str
    reason: str = ""


class CoPilotSuggestionsResponse(BaseModel):
    suggestions: list[CoPilotSuggestionItem] = Field(default_factory=list)
    source: str = "context"


class CoPilotResponse(BaseModel):
    reply: str
    actions_applied: list[str]
    diff_items: list[dict[str, Any]] = Field(default_factory=list)
    requires_confirmation: bool = False
    crawl_plan_id: str | None = None
    crawl_steps: list[CrawlTraceStep] = Field(default_factory=list)
    web_candidates: list[MarketplaceCandidate] = Field(default_factory=list)
    subtotal_before: float | None = None
    subtotal_after: float | None = None
    reasoning: str | None = None
    project: ProjectOut


class SettingsUpdate(BaseModel):
    llm_provider: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    gemini_decision_model: str | None = None
    openai_api_key: str | None = None
    openai_model: str | None = None
    serper_api_key: str | None = None
    openrouter_api_key: str | None = None
    rag_main_model: str | None = None
    quotation_llm_model: str | None = None
    deepseek_reasoning_effort: str | None = None
    rag_decider_model: str | None = None
    rag_embed_model: str | None = None
    rag_enable_reranker: bool | None = None
    default_markup_material: float | None = None
    default_markup_labor: float | None = None
    ppn_rate: float | None = None
    approval_threshold_idr: float | None = None
    require_director_approval: bool | None = None
    quote_validity_days: int | None = None
    min_gross_margin_pct: float | None = None
    price_max_age_days: int | None = None
    allow_external_llm_client_pii: bool | None = None
    camoufox_enabled: bool | None = None
    camoufox_max_steps: int | None = None
    camoufox_timeout_seconds: int | None = None
    camoufox_headless: bool | None = None
    camoufox_block_images: bool | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserCreateRequest(BaseModel):
    username: str
    full_name: str
    role: Literal["ENGINEER", "SALES", "DIRECTOR", "ADMIN", "DEVELOPER"] = "ENGINEER"
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class AuditLogOut(BaseModel):
    id: int
    project_id: int | None
    actor_username: str
    actor_role: str
    action: str
    detail_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class RagDocumentMeta(BaseModel):
    doc_id: str
    doc_title: str
    form_no: str
    revision: str = ""
    total_pages: int = 0
    chunk_count: int = 0
    source_type: str = "builtin"


class RagSourceChunk(BaseModel):
    id: str
    doc_id: str
    doc_title: str
    form_no: str
    revision: str = ""
    page_num: int
    chapter: str = ""
    section: str = ""
    score: float = 0.0
    excerpt: str = ""
    content: str = ""


class RagStatsResponse(BaseModel):
    total_documents: int
    total_chunks: int
    documents: list[RagDocumentMeta] = Field(default_factory=list)
    embed_quota_remaining_rpd: int | None = None
    embed_quota_limit_rpd: int = 900


class RagUploadJobResponse(BaseModel):
    job_id: str
    status: str
    doc_id: str
    doc_title: str
    form_no: str
    revision: str = ""
    total_pages: int = 0
    chunk_count: int = 0
    source_type: str = "custom"


class RagUploadStatusResponse(BaseModel):
    job_id: str
    doc_id: str | None = None
    filename: str
    status: str
    total_chunks: int = 0
    embedded_chunks: int = 0
    error_message: str | None = None
    updated_at: str | None = None


class RagDeleteResponse(BaseModel):
    deleted: bool
    doc_id: str


class RagQueryRequest(BaseModel):
    query: str
    project_id: int | None = None
    doc_id: str | None = None
    top_k: int = 5
    reasoning_effort: str | None = None
    enable_generative_ui: bool = True


class RagQueryResponse(BaseModel):
    query: str
    mode: str
    answer: str
    key_takeaways: list[str] = Field(default_factory=list)
    sources: list[RagSourceChunk] = Field(default_factory=list)
    total_indexed_chunks: int = 0
    ui_widgets: list[dict[str, Any]] = Field(default_factory=list)
    reasoning_effort_used: str | None = None


class CatalogImportCandidate(BaseModel):
    row_id: str
    selected: bool = True
    sku_code: str
    category_code: str
    category_name: str
    standard_name: str
    unit: str = "pcs"
    unit_cost: float = 0.0
    default_shipping_cost: float = 0.0
    aliases_json: list[str] = Field(default_factory=list)
    match_status: Literal["NEW", "UPDATE_BY_SKU", "UPDATE_BY_NAME"] = "NEW"
    matched_item_id: int | None = None
    existing_name: str | None = None
    existing_sku: str | None = None
    existing_unit_cost: float | None = None
    confidence: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    source_ref: str = ""
    raw_excerpt: str = ""
    warnings: list[str] = Field(default_factory=list)


class CatalogImportPreviewResponse(BaseModel):
    file_name: str
    file_type: str
    extractor_mode: str
    ocr_used: bool = False
    total_detected: int = 0
    new_count: int = 0
    update_count: int = 0
    warning_count: int = 0
    notices: list[str] = Field(default_factory=list)
    items: list[CatalogImportCandidate] = Field(default_factory=list)


class CatalogImportCommitItem(BaseModel):
    sku_code: str
    category_code: str
    standard_name: str
    unit: str = "pcs"
    unit_cost: float = 0.0
    default_shipping_cost: float = 0.0
    aliases_json: list[str] = Field(default_factory=list)
    matched_item_id: int | None = None


class CatalogImportConfirmRequest(BaseModel):
    file_name: str
    price_source: Literal["SUPPLIER_PRICELIST", "SUPPLIER_WRITTEN_QUOTE", "MANUAL"] = "SUPPLIER_PRICELIST"
    conflict_mode: Literal["upsert", "skip_existing"] = "upsert"
    ocr_used: bool = False
    items: list[CatalogImportCommitItem] = Field(default_factory=list)


class CatalogImportConfirmResponse(BaseModel):
    created_count: int = 0
    updated_count: int = 0
    skipped_count: int = 0
    total_committed: int = 0
    file_name: str
    items: list[MasterItemOut] = Field(default_factory=list)


class ProjectBriefParseRequest(BaseModel):
    notes: str = Field(..., min_length=3, max_length=4000)
    current_system_type: Literal["BWRO", "SWRO"] = "BWRO"
    current_capacity_m3_day: float = 96.0


class ProjectBriefParseResponse(BaseModel):
    system_type: Literal["BWRO", "SWRO"] | None = None
    capacity_m3_day: float | None = None
    raw_tds_ppm: float | None = None
    source_water_type: Literal["BOREHOLE", "PDAM", "SURFACE", "SEAWATER"] | None = None
    power_supply: Literal["1ph_220v", "3ph_380v"] | None = None
    is_coastal_corrosive: bool | None = None
    include_distribution_system: bool | None = None
    client_name: str | None = None
    recommended_modules: dict[str, bool] = Field(default_factory=dict)
    applied_points: list[str] = Field(default_factory=list)
    extractor_mode: str = "DETERMINISTIC_BRIEF"
