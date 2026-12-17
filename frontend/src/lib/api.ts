import {
  AuditLogEntry,
  AuthUser,
  CatalogImportConfirmResponse,
  CatalogImportPreviewResponse,
  CategoryBlock,
  ConsistencyReport,
  CoPilotDiffItem,
  CrawlTraceStep,
  CrawlLiveEvent,
  CrawlSessionStartResponse,
  CrawlSessionState,
  ExtractDocumentsResponse,
  MarketplaceSearchResponse,
  MasterItem,
  Project,
  ProjectBriefParseResponse,
  RagDeleteResponse,
  RagQueryResponse,
  RagSourceChunk,
  RagStatsResponse,
  RagUploadJobResponse,
  RagUploadStatusResponse,
  SettingsData,
} from "./types";

const TOKEN_STORAGE_KEY = "tiwa_access_token";

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function exportUrl(projectId: number, pathSuffix: string): string {
  const token = getAuthToken();
  const base = `/api/projects/${projectId}/export/${pathSuffix}`;
  return token ? `${base}?token=${encodeURIComponent(token)}` : base;
}

export async function downloadExport(
  projectId: number,
  pathSuffix: string,
  query?: Record<string, string>
): Promise<void> {
  const qs = query && Object.keys(query).length > 0 ? `?${new URLSearchParams(query).toString()}` : "";
  const url = `/api/projects/${projectId}/export/${pathSuffix}${qs}`;
  const token = getAuthToken();
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: "no-store",
  });
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event("tiwa-auth-required"));
    }
    let msg = `HTTP ${res.status}`;
    try {
      const j = await res.json();
      msg = j.detail || msg;
    } catch {
      // ignore non-json body
    }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = blobUrl;
  const disp = res.headers.get("content-disposition") || "";
  const match = /filename="?([^";]+)"?/i.exec(disp);
  a.download = match?.[1] || pathSuffix;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 10000);
}

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const res = await fetch(url, {
    ...options,
    headers: {
      ...(options?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event("tiwa-auth-required"));
    }
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || JSON.stringify(err);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json();
}

export function formatRp(val: number | undefined | null): string {
  const num = Math.round(Number(val || 0));
  return "Rp " + num.toLocaleString("id-ID");
}

export const api = {
  login: (username: string, password: string) =>
    req<{ access_token: string; token_type: string; user: AuthUser }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  me: () => req<AuthUser>("/api/auth/me"),
  getCategories: () => req<CategoryBlock[]>("/api/catalog/categories"),
  getCatalogItems: (q = "", categoryCode = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (categoryCode) params.set("category_code", categoryCode);
    return req<MasterItem[]>(`/api/catalog/items?${params.toString()}`);
  },
  updateCatalogItem: (id: number, payload: Partial<MasterItem>) =>
    req<MasterItem>(`/api/catalog/items/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  createCatalogItem: (payload: Record<string, unknown>) =>
    req<MasterItem>("/api/catalog/items", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  previewCatalogImport: (formData: FormData) =>
    req<CatalogImportPreviewResponse>("/api/catalog/import/preview", {
      method: "POST",
      body: formData,
    }),
  confirmCatalogImport: (payload: {
    file_name: string;
    price_source: "SUPPLIER_PRICELIST" | "SUPPLIER_WRITTEN_QUOTE" | "MANUAL";
    conflict_mode: "upsert" | "skip_existing";
    ocr_used: boolean;
    items: Array<{
      sku_code: string;
      category_code: string;
      standard_name: string;
      unit: string;
      unit_cost: number;
      default_shipping_cost: number;
      aliases_json: string[];
      matched_item_id: number | null;
    }>;
  }) =>
    req<CatalogImportConfirmResponse>("/api/catalog/import/confirm", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getProjects: () => req<Project[]>("/api/projects"),
  getProject: (id: number | string) => req<Project>(`/api/projects/${id}`),
  getConsistency: (id: number | string) => req<ConsistencyReport>(`/api/projects/${id}/consistency`),
  getAuditLogs: (id: number | string) => req<AuditLogEntry[]>(`/api/projects/${id}/audit-logs`),
  createProject: (payload: Record<string, unknown>) =>
    req<Project>("/api/projects", { method: "POST", body: JSON.stringify(payload) }),
  updateProject: (id: number, payload: Record<string, unknown>) =>
    req<Project>(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteProject: (id: number) =>
    req<{ status: string }>(`/api/projects/${id}`, { method: "DELETE" }),
  extractDocuments: (formData: FormData) =>
    req<ExtractDocumentsResponse>("/api/projects/extract-documents", {
      method: "POST",
      body: formData,
    }),
  extractSampleWave: (sampleKey: "finns" | "parewa") =>
    req<Record<string, unknown>>(`/api/projects/sample-wave/${sampleKey}`),
  extractSampleLab: () => req<Record<string, unknown>>("/api/projects/sample-lab"),
  evaluateRules: (payload: Record<string, unknown>) =>
    req<{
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
    }>("/api/projects/evaluate-rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  parseProjectBrief: (payload: {
    notes: string;
    current_system_type?: "BWRO" | "SWRO";
    current_capacity_m3_day?: number;
  }) =>
    req<ProjectBriefParseResponse>("/api/projects/parse-brief", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addBomItem: (projectId: number, payload: Record<string, unknown>) =>
    req<Project>(`/api/projects/${projectId}/bom`, { method: "POST", body: JSON.stringify(payload) }),
  updateBomItem: (projectId: number, bomId: number, payload: Record<string, unknown>) =>
    req<Project>(`/api/projects/${projectId}/bom/${bomId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteBomItem: (projectId: number, bomId: number) =>
    req<Project>(`/api/projects/${projectId}/bom/${bomId}`, { method: "DELETE" }),
  regenerateBom: (projectId: number) =>
    req<Project>(`/api/projects/${projectId}/regenerate-bom`, { method: "POST" }),
  getCopilotSuggestions: (projectId: number, refreshAi = false) =>
    req<{
      suggestions: Array<{ label: string; command: string; reason?: string }>;
      source: string;
    }>(
      `/api/projects/${projectId}/copilot/suggestions${refreshAi ? "?refresh_ai=true" : ""}`
    ),
  runCopilot: (projectId: number, instruction: string, dryRun = false, crawlPlanId?: string) =>
    req<{
      reply: string;
      actions_applied: string[];
      diff_items?: CoPilotDiffItem[];
      requires_confirmation?: boolean;
      crawl_plan_id?: string | null;
      crawl_steps?: CrawlTraceStep[];
      web_candidates?: MarketplaceSearchResponse["candidates"];
      subtotal_before?: number | null;
      subtotal_after?: number | null;
      reasoning?: string | null;
      project: Project;
    }>(`/api/projects/${projectId}/copilot`, {
      method: "POST",
      body: JSON.stringify({
        instruction,
        dry_run: dryRun,
        ...(crawlPlanId ? { crawl_plan_id: crawlPlanId } : {}),
      }),
    }),
  approveProject: (projectId: number) =>
    req<Project>(`/api/projects/${projectId}/approve`, { method: "POST" }),
  searchMarketplace: (payload: {
    query: string;
    bom_item_id?: number;
    material?: string;
    size?: string;
    relax_query?: boolean;
  }) =>
    req<MarketplaceSearchResponse>("/api/pricing/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  crawlMarketplace: (payload: {
    query: string;
    bom_item_id?: number;
    specs_context?: string;
    source_preference?: "auto" | "marketplace" | "general";
    max_steps?: number;
  }) =>
    req<MarketplaceSearchResponse>("/api/pricing/crawl", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startCamoufoxCrawl: (payload: {
    query: string;
    bom_item_id?: number;
    specs_context?: string;
    source_preference?: "auto" | "marketplace" | "general";
    max_steps?: number;
  }) =>
    req<CrawlSessionStartResponse>("/api/pricing/crawl/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCrawlSession: (sessionId: string) =>
    req<CrawlSessionState>(`/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}`),
  pauseCrawlSession: (sessionId: string) =>
    req<{ status: string }>(`/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/pause`, {
      method: "POST",
    }),
  resumeCrawlSession: (sessionId: string) =>
    req<{ status: string }>(`/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/resume`, {
      method: "POST",
    }),
  stopCrawlSession: (sessionId: string) =>
    req<{ status: string }>(`/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/stop`, {
      method: "POST",
    }),
  fetchEphemeralToken: async (): Promise<string> => {
    const data = await req<{ token: string; expires_in: number }>("/api/auth/ephemeral-token", {
      method: "POST",
    });
    return data.token;
  },
  crawlMjpegUrl: (sessionId: string, ephemeralToken: string): string => {
    const base = `/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/mjpeg`;
    return `${base}?token=${encodeURIComponent(ephemeralToken)}`;
  },
  streamCrawlSession: async (
    sessionId: string,
    onEvent: (ev: CrawlLiveEvent) => void,
    signal?: AbortSignal
  ): Promise<void> => {
    const token = getAuthToken();
    let terminalReached = false;

    const handleParsed = (evName: string, rawData: string) => {
      if (!rawData) return;
      try {
        const data = JSON.parse(rawData);
        if (evName === "complete" || evName === "error") {
          terminalReached = true;
        }
        onEvent({ event: evName, data } as CrawlLiveEvent);
      } catch {
        // ignore malformed SSE chunk
      }
    };

    try {
      const res = await fetch(`/api/pricing/crawl/sessions/${encodeURIComponent(sessionId)}/stream`, {
        headers: {
          Accept: "text/event-stream",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        cache: "no-store",
        signal,
      });
      if (!res.ok) {
        if (res.status === 401 && typeof window !== "undefined") {
          window.dispatchEvent(new Event("tiwa-auth-required"));
        }
        throw new Error(`HTTP ${res.status}`);
      }
      if (res.body) {
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split(/\r?\n\r?\n/);
          buffer = blocks.pop() || "";
          for (const block of blocks) {
            if (!block.trim() || block.startsWith(":")) continue;
            let evName = "message";
            const dataLines: string[] = [];
            for (const line of block.split(/\r?\n/)) {
              if (line.startsWith("event:")) {
                evName = line.slice(6).trim();
              } else if (line.startsWith("data:")) {
                dataLines.push(line.slice(5).trimStart());
              }
            }
            if (dataLines.length > 0) {
              handleParsed(evName, dataLines.join("\n"));
            }
          }
          if (terminalReached) break;
        }
      }
    } catch (err) {
      if (signal?.aborted) return;
      // Fall through to polling fallback if SSE failed before completion
      if (err instanceof Error && err.message === "HTTP 401") throw err;
    }

    // Automatic polling fallback if SSE closed early or was buffered
    while (!terminalReached && !signal?.aborted) {
      await new Promise((r) => setTimeout(r, 250));
      if (signal?.aborted) break;
      const snap = await api.getCrawlSession(sessionId);
      onEvent({ event: "snapshot", data: snap });
      if (snap.status === "completed") {
        onEvent({ event: "complete", data: { status: "completed", result: snap.result } });
        terminalReached = true;
      } else if (snap.status === "error" || snap.status === "stopped") {
        onEvent({
          event: "error",
          data: { status: snap.status, error: snap.error || "Sesi dihentikan." },
        });
        terminalReached = true;
      }
    }
  },
  applyCandidate: (payload: Record<string, unknown>) =>
    req<{ status: string; summary: Project["summary_json"] }>("/api/pricing/apply-candidate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSettings: () => req<SettingsData>("/api/settings"),
  updateSettings: (payload: Record<string, unknown>) =>
    req<SettingsData>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
  ragStats: () => req<RagStatsResponse>("/api/knowledge/stats"),
  ragSearch: (query: string, topK = 5, docId?: string) => {
    const sp = new URLSearchParams({ q: query, top_k: String(topK) });
    if (docId) sp.set("doc_id", docId);
    return req<RagSourceChunk[]>(`/api/knowledge/search?${sp.toString()}`);
  },
  ragQuery: (payload: {
    query: string;
    project_id?: number;
    doc_id?: string;
    top_k?: number;
    reasoning_effort?: string;
    enable_generative_ui?: boolean;
  }) =>
    req<RagQueryResponse>("/api/knowledge/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  ragUpload: async (file: File, docTitle?: string, formNo?: string): Promise<RagUploadJobResponse> => {
    const fd = new FormData();
    fd.append("file", file);
    if (docTitle) fd.append("doc_title", docTitle);
    if (formNo) fd.append("form_no", formNo);
    const token = getAuthToken();
    const res = await fetch("/api/knowledge/upload", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: fd,
    });
    if (!res.ok) {
      if (res.status === 401 && typeof window !== "undefined") {
        window.dispatchEvent(new Event("tiwa-auth-required"));
      }
      let msg = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        msg = j.detail || msg;
      } catch {
        // ignore parse error
      }
      throw new Error(msg);
    }
    return (await res.json()) as RagUploadJobResponse;
  },
  ragUploadStatus: (jobId: string) =>
    req<RagUploadStatusResponse>(`/api/knowledge/upload/${encodeURIComponent(jobId)}`),
  ragDelete: (docId: string) =>
    req<RagDeleteResponse>(`/api/knowledge/${encodeURIComponent(docId)}`, {
      method: "DELETE",
    }),
};
