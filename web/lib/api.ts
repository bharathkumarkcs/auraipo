import { readStoredApiBaseUrl } from "./runtime-settings";
import { formatRouteError } from "./upload-validation";
import type { SnapshotItem } from "./market-freshness";

export { formatRouteError };

export interface ApiExceptionItem {
  category: string;
  code: string;
  ref: string;
}

export interface ApiMeta {
  engine_version: string;
  rule_version: string;
  model_id: string | null;
  prompt_version: string | null;
  mode: string;
  run_id: string;
}

export interface ApiEnvelope<T> {
  status: "OK" | "ERROR" | string;
  result: T;
  evidence: unknown[];
  exceptions: ApiExceptionItem[];
  meta: ApiMeta;
}

export interface RawSeededUser {
  id: string;
  display_name?: string;
  name?: string;
  role_set?: string[];
  role?: string;
  active: boolean;
}

export interface SeededUser {
  id: string;
  name: string;
  role: string;
  roleSet: string[];
  active: boolean;
}

export function normalizeSeededUser(raw: RawSeededUser): SeededUser {
  const roleSet =
    Array.isArray(raw.role_set) && raw.role_set.length > 0
      ? raw.role_set.map(String)
      : raw.role
        ? [raw.role]
        : ["UNKNOWN"];
  return {
    id: raw.id,
    name: raw.display_name ?? raw.name ?? raw.id,
    role: roleSet[0],
    roleSet,
    active: Boolean(raw.active),
  };
}

export interface HealthzResult {
  service: string;
  healthy: boolean;
}

export interface ReadyzCheck {
  ok: boolean;
  dialect?: string;
  mode?: string;
  current_revision?: string | null;
  head_revision?: string | null;
  table_count?: number;
  missing_tables?: string[];
  path?: string;
  error?: string;
}

export interface ReadyzResult {
  ready: boolean;
  checks: {
    database: ReadyzCheck;
    migrations: ReadyzCheck;
    artifacts: ReadyzCheck;
  };
}

export interface MetricsResult {
  uptime_seconds: number;
  http: {
    requests_total: number;
    errors_total: number;
    latency_ms: {
      count: number;
      sum: number;
      avg: number;
      max: number;
    };
    by_route: Array<{
      method: string;
      path: string;
      status_code: number;
      count: number;
    }>;
  };
  queue: {
    pending: number;
    processing: number;
    done: number;
    failed: number;
    depth: number;
  };
  jobs: {
    by_stage: Record<string, { count: number; duration_ms_sum: number }>;
  };
  ocr: {
    pages_total: number;
    duration_ms_total: number;
    pages_per_minute: number;
  };
  ai: {
    calls_total: number;
    failovers_total: number;
    cache_hits_total: number;
    cache_misses_total: number;
    cache_hit_pct: number;
    latency_ms_sum: number;
  };
  gates: {
    counts: Record<string, number>;
  };
}

export interface AuditEventItem {
  id: string;
  deal_id: string;
  seq: number;
  actor_id: string;
  actor_kind: string;
  action: string;
  ref_type: string;
  ref_id: string;
  reason: string;
  created_at: string;
  prev_hash: string;
  hash: string;
}

export interface AuditVerifyResult {
  deal_id: string;
  valid: boolean;
  count: number;
  broken_seq?: number | null;
}

export interface AdminConfigItem {
  key: string;
  value: unknown;
  source: string;
  type: string;
  description?: string;
}

export interface ConflictDecisionResult {
  decision_id: string;
  conflict_id: string;
  chosen_candidate_id: string;
  retained_candidate_ids: string[];
  reason: string;
  decided_by: string;
}

export interface PageBoxItem {
  label: string;
  page_index: number;
  box: {
    x0: string;
    y0: string;
    x1: string;
    y1: string;
  };
}

export interface PageBoxesResponse {
  page_index: number;
  items: PageBoxItem[];
}

export interface ApiResponse<T> {
  httpStatus: number;
  requestId: string | null;
  envelope: ApiEnvelope<T> | null;
  rawJson: unknown;
  errorMessage: string | null;
}

function extractHttpError(parsed: unknown, status: number): string {
  if (parsed && typeof parsed === "object") {
    const rec = parsed as Record<string, unknown>;
    if (Array.isArray(rec.exceptions) && rec.exceptions.length > 0) {
      const first = rec.exceptions[0] as Record<string, unknown>;
      const code = typeof first.code === "string" ? first.code : `HTTP ${status}`;
      const res = rec.result as Record<string, unknown> | undefined;
      const msg = res && typeof res.message === "string" ? res.message : null;
      return msg ? `${code}: ${msg}` : code;
    }
    if (typeof rec.detail === "string") {
      return `HTTP ${status}: ${rec.detail}`;
    }
    if (rec.detail && typeof rec.detail === "object") {
      const d = rec.detail as Record<string, unknown>;
      const code = typeof d.code === "string" ? d.code : `HTTP ${status}`;
      const msg = typeof d.message === "string" ? d.message : null;
      return msg ? `${code}: ${msg}` : code;
    }
  }
  return `HTTP ${status}`;
}

/**
 * One session check per page load, before any other call. In open desk mode the server answers the
 * first call without a session by starting a private guest workspace and setting its cookie; if
 * several screens called at once, each would start its own guest. Waiting here keeps one per browser.
 */
const sessionChecks = new Map<string, Promise<void>>();
const SESSION_PATHS = new Set(["/api/v1/auth/me", "/api/v1/auth/login", "/api/v1/auth/logout"]);

export function ensureSession(baseUrl: string): Promise<void> {
  let check = sessionChecks.get(baseUrl);
  if (!check) {
    check = fetch(`${baseUrl}/api/v1/auth/me`, { credentials: "include", cache: "no-store", headers: { Accept: "application/json" } })
      .then(() => undefined)
      .catch(() => undefined);
    sessionChecks.set(baseUrl, check);
  }
  return check;
}

async function beforeCall(baseUrl: string, path: string): Promise<void> {
  if (!SESSION_PATHS.has(path.split("?")[0])) await ensureSession(baseUrl);
}

export async function fetchApi<T>(
  path: string,
  options: {
    actingUser?: string;
    method?: string;
    baseUrl?: string;
    body?: unknown;
    idempotencyKey?: string;
  } = {},
): Promise<ApiResponse<T>> {
  const baseUrl = options.baseUrl ?? readStoredApiBaseUrl();
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (options.actingUser) {
    headers["X-Acting-User"] = options.actingUser;
  }
  if (options.idempotencyKey) {
    headers["Idempotency-Key"] = options.idempotencyKey;
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  try {
    await beforeCall(baseUrl, path);
    const res = await fetch(`${baseUrl}${path}`, {
      method: options.method ?? (options.body !== undefined ? "POST" : "GET"),
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      credentials: "include",
      cache: "no-store",
    });
    const requestId = res.headers.get("X-Request-ID");
    const text = await res.text();
    let parsed: unknown = null;
    try {
      parsed = JSON.parse(text);
    } catch {
      return {
        httpStatus: res.status,
        requestId,
        envelope: null,
        rawJson: null,
        errorMessage: `Unexpected non-JSON response (HTTP ${res.status})`,
      };
    }
    const envelope =
      parsed && typeof parsed === "object" && "result" in (parsed as Record<string, unknown>)
        ? (parsed as ApiEnvelope<T>)
        : null;
    return {
      httpStatus: res.status,
      requestId,
      envelope,
      rawJson: parsed,
      errorMessage: res.ok ? null : extractHttpError(parsed, res.status),
    };
  } catch (err) {
    return {
      httpStatus: 0,
      requestId: null,
      envelope: null,
      rawJson: null,
      errorMessage:
        err instanceof Error ? err.message : "Network error contacting P1 API",
    };
  }
}

export async function fetchBinaryAsset(
  path: string,
  options: { actingUser?: string; baseUrl?: string } = {},
): Promise<{
  httpStatus: number;
  blob: Blob | null;
  errorMessage: string | null;
}> {
  const baseUrl = options.baseUrl ?? readStoredApiBaseUrl();
  const headers: Record<string, string> = {};
  if (options.actingUser) {
    headers["X-Acting-User"] = options.actingUser;
  }
  try {
    await beforeCall(baseUrl, path);
    const res = await fetch(`${baseUrl}${path}`, {
      method: "GET",
      headers,
      credentials: "include",
      cache: "no-store",
    });
    if (!res.ok) {
      const text = await res.text();
      try {
        const parsed = JSON.parse(text);
        return {
          httpStatus: res.status,
          blob: null,
          errorMessage: extractHttpError(parsed, res.status),
        };
      } catch {
        return {
          httpStatus: res.status,
          blob: null,
          errorMessage: `HTTP ${res.status}`,
        };
      }
    }
    const blob = await res.blob();
    return { httpStatus: res.status, blob, errorMessage: null };
  } catch (err) {
    return {
      httpStatus: 0,
      blob: null,
      errorMessage: err instanceof Error ? err.message : "Network error fetching asset",
    };
  }
}

export async function fetchMetricsPrometheus(baseUrl?: string): Promise<{
  httpStatus: number;
  text: string;
  error: string | null;
}> {
  const activeBase = baseUrl ?? readStoredApiBaseUrl();
  try {
    const res = await fetch(`${activeBase}/metrics?format=prometheus`, {
      headers: { Accept: "text/plain" },
      credentials: "include",
      cache: "no-store",
    });
    const text = await res.text();
    return {
      httpStatus: res.status,
      text,
      error: res.ok ? null : `HTTP ${res.status}`,
    };
  } catch (err) {
    return {
      httpStatus: 0,
      text: "",
      error: err instanceof Error ? err.message : "Network error",
    };
  }
}

export interface DealRecord {
  deal_id: string;
  name: string;
  issuer: string;
  board: "MAINBOARD" | "SME" | string;
  state: string;
  policy_pack_id?: string | null;
  template_id?: string | null;
  issue_open?: string | null;
  issue_close?: string | null;
  created_by?: string;
  created_at?: string;
}

export interface DealUpdatePayload {
  board?: "MAINBOARD" | "SME";
  policy_pack_id?: string | null;
  template_id?: string | null;
}

export interface DealCreatePayload {
  name: string;
  issuer: string;
  board: "MAINBOARD" | "SME";
  issue_open?: string | null;
  issue_close?: string | null;
}

export interface VaultDocumentRecord {
  doc_id?: string;
  document_id?: string;
  deal_id: string;
  filename: string;
  doc_type: string;
  tier?: number;
  version?: string | number;
  confidentiality: string;
  sha256: string;
  size_bytes?: number;
  page_count: number;
  uploaded_by?: string;
  licence_note?: string;
  registered_at?: string;
  duplicate?: boolean;
}

export interface ExtractJobResult {
  job_id: string;
  deal_id: string | null;
  event_type?: string;
  handler?: string;
  status: string;
  attempts?: number;
  progress_pct?: number;
  error_message?: string | null;
  updated_at?: string;
  summary?: Record<string, unknown> | null;
}

export interface CandidateRecord {
  candidate_id: string;
  field_key: string;
  period_key: string;
  reader: string;
  value?: string | null;
  value_decimal?: string | null;
  value_text?: string | null;
  unit?: string | null;
  unit_canonical?: string | null;
  basis?: string | null;
  source_document_id: string;
  page?: number;
  pdf_page_index?: number;
  bbox?: unknown;
  confidence?: string;
  validation_status?: string;
}

export interface EvidenceTreeFieldItem {
  field_key: string;
  period_key: string;
  candidate_count: number;
  hidden_by_confidentiality: number;
  state: "OPEN" | "ACCEPTED" | "NOT_AVAILABLE" | string;
  accepted: {
    accepted_value_id: string;
    version: number;
    candidate_id: string | null;
    not_available: boolean;
    reason: string | null;
    accepted_by: string;
  } | null;
}

export interface EvidenceTreeGroup {
  group: string;
  fields: EvidenceTreeFieldItem[];
}

export interface CalculationRunPayload {
  price_basis: "floor" | "cap" | "final";
  period_key?: string;
  ebitda_definition?: "EXCL_OTHER_INCOME" | "INCL_OTHER_INCOME";
  formulas?: string[];
}

export interface MetricRunItem {
  metric_id: string;
  formula_id: string;
  formula_version?: string;
  period_key?: string;
  status: string;
  value?: string | null;
  unit?: string | null;
  blocked_reason?: string | null;
}

export interface PolicyPackItem {
  pack_id: string;
  name: string;
  board: string;
  version: string;
  status: string;
  approved_by?: string | null;
  sha256?: string;
}

export interface ComplianceRunResult {
  compliance_run_id?: string;
  /** Stored runs (read back later) name their id run_id; null when a deal has no run yet. */
  run_id?: string | null;
  pack_id?: string;
  overall_verdict?: string;
  results?: Array<{
    rule_key: string;
    verdict: string;
    clause_ref?: string;
    /** Decimal strings from the policy engine; null when the input is missing. */
    threshold?: string | null;
    actual?: string | null;
    reason_code?: string;
    reason?: string;
  }>;
}

export interface ReadinessResult {
  deal_id: string;
  can_export_final: boolean;
  open_gates: string[];
  draft_watermark?: string;
  gates?: Record<string, string>;
}

export interface OutputBuildResult {
  deal_id: string;
  kind: string;
  built_from_state_hash?: string;
  cross_check_status?: string;
  can_export_final?: boolean;
  open_gates?: string[];
  builds?: Record<string, { output_id: string; kind: string; version: number; sha256?: string }>;
  output_id?: string;
  version?: number;
  sha256?: string;
}

export async function fetchMultipart<T>(
  path: string,
  formData: FormData,
  options: { actingUser?: string; baseUrl?: string; idempotencyKey?: string } = {},
): Promise<ApiResponse<T>> {
  const baseUrl = options.baseUrl ?? readStoredApiBaseUrl();
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (options.actingUser) {
    headers["X-Acting-User"] = options.actingUser;
  }
  if (options.idempotencyKey) {
    headers["Idempotency-Key"] = options.idempotencyKey;
  }
  try {
    await beforeCall(baseUrl, path);
    const res = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers,
      body: formData,
      credentials: "include",
      cache: "no-store",
    });
    const requestId = res.headers.get("X-Request-ID");
    const text = await res.text();
    let parsed: unknown = null;
    try {
      parsed = JSON.parse(text);
    } catch {
      return {
        httpStatus: res.status,
        requestId,
        envelope: null,
        rawJson: null,
        errorMessage: `Unexpected non-JSON response (HTTP ${res.status})`,
      };
    }
    const envelope =
      parsed && typeof parsed === "object" && "result" in (parsed as Record<string, unknown>)
        ? (parsed as ApiEnvelope<T>)
        : null;
    return {
      httpStatus: res.status,
      requestId,
      envelope,
      rawJson: parsed,
      errorMessage: res.ok ? null : extractHttpError(parsed, res.status),
    };
  } catch (err) {
    return {
      httpStatus: 0,
      requestId: null,
      envelope: null,
      rawJson: null,
      errorMessage: err instanceof Error ? err.message : "Network error contacting API",
    };
  }
}

export function listDeals(actingUser: string) {
  return fetchApi<{ items: DealRecord[]; limit?: number; offset?: number }>("/api/v1/deals", {
    actingUser,
  });
}

export function createDeal(actingUser: string, payload: DealCreatePayload, idempotencyKey?: string) {
  return fetchApi<DealRecord>("/api/v1/deals", {
    actingUser,
    method: "POST",
    body: payload,
    idempotencyKey,
  });
}

export function getDeal(actingUser: string, dealId: string) {
  return fetchApi<DealRecord>(`/api/v1/deals/${encodeURIComponent(dealId)}`, { actingUser });
}

export interface SnapshotPayload {
  source_name: string;
  source_url: string;
  captured_at?: string | null;
  caveat: string;
}

export function listDealSnapshots(actingUser: string, dealId: string) {
  return fetchApi<{ items: SnapshotItem[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/snapshots`,
    { actingUser },
  );
}

export function recordDealSnapshot(actingUser: string, dealId: string, payload: SnapshotPayload) {
  return fetchApi<SnapshotItem>(`/api/v1/deals/${encodeURIComponent(dealId)}/snapshots`, {
    actingUser,
    method: "POST",
    body: payload,
  });
}

export function updateDeal(actingUser: string, dealId: string, payload: DealUpdatePayload) {
  return fetchApi<DealRecord>(`/api/v1/deals/${encodeURIComponent(dealId)}`, {
    actingUser,
    method: "PATCH",
    body: payload,
  });
}

export function uploadDealDocument(
  actingUser: string,
  dealId: string,
  file: File,
  fields: { docType?: string; confidentiality?: string; licenceNote?: string } = {},
  idempotencyKey?: string,
) {
  const form = new FormData();
  form.append("file", file);
  if (fields.docType) {
    form.append("doc_type", fields.docType);
  }
  if (fields.confidentiality) {
    form.append("confidentiality", fields.confidentiality);
  }
  if (fields.licenceNote !== undefined) {
    form.append("licence_note", fields.licenceNote);
  }
  return fetchMultipart<VaultDocumentRecord>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/documents`,
    form,
    { actingUser, idempotencyKey },
  );
}

export function listDealDocuments(actingUser: string, dealId: string) {
  return fetchApi<{ items: VaultDocumentRecord[]; limit?: number; offset?: number }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/documents`,
    { actingUser },
  );
}

export function extractDocument(actingUser: string, docId: string, idempotencyKey?: string) {
  return fetchApi<ExtractJobResult>(
    `/api/v1/documents/${encodeURIComponent(docId)}/extract`,
    { actingUser, method: "POST", idempotencyKey },
  );
}

export function getDocumentExtraction(actingUser: string, docId: string) {
  return fetchApi<ExtractJobResult>(
    `/api/v1/documents/${encodeURIComponent(docId)}/extraction`,
    { actingUser },
  );
}

export function getDealCandidates(actingUser: string, dealId: string, documentId?: string) {
  const q = documentId ? `?document_id=${encodeURIComponent(documentId)}` : "";
  return fetchApi<{ items: CandidateRecord[]; total: number }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/candidates${q}`,
    { actingUser },
  );
}

export function getEvidenceFieldTree(actingUser: string, dealId: string) {
  return fetchApi<{ deal_id: string; groups: EvidenceTreeGroup[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/fields`,
    { actingUser },
  );
}

export function getFieldCandidates(
  actingUser: string,
  dealId: string,
  fieldKey: string,
  periodKey?: string,
) {
  const q = periodKey ? `?period_key=${encodeURIComponent(periodKey)}` : "";
  return fetchApi<{
    field_key: string;
    candidates: CandidateRecord[];
    hidden_by_confidentiality: number;
  }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/fields/${encodeURIComponent(fieldKey)}/candidates${q}`,
    { actingUser },
  );
}

export interface FieldLineageVersion {
  accepted_value_id: string;
  version: number;
  period_key: string;
  candidate_id: string | null;
  supersedes_id: string | null;
  not_available: boolean;
  value: string | null;
  unit: string | null;
  reader: string | null;
  source_document_id: string | null;
  pdf_page_index: number | null;
  printed_page_label: string | null;
  table_id: string | null;
  cell_id: string | null;
  accepted_by: string;
  accepted_at: string;
  reason: string | null;
}

export interface FieldLineageResult {
  deal_id: string;
  field_key: string;
  versions: FieldLineageVersion[];
}

export function getFieldLineage(
  actingUser: string,
  dealId: string,
  fieldKey: string,
  periodKey?: string,
) {
  const params = new URLSearchParams({ deal: dealId });
  if (periodKey) {
    params.set("period", periodKey);
  }
  return fetchApi<FieldLineageResult>(
    `/api/v1/fields/${encodeURIComponent(fieldKey)}/lineage?${params.toString()}`,
    { actingUser },
  );
}

export function acceptEvidenceCandidate(
  actingUser: string,
  dealId: string,
  fieldKey: string,
  body: { candidate_id: string; period_key: string; reason?: string },
) {
  return fetchApi<Record<string, unknown>>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/fields/${encodeURIComponent(fieldKey)}/accept`,
    { actingUser, method: "POST", body },
  );
}

export interface AcceptAgreedResult {
  accepted: number;
  left_for_review: number;
  left_by_reason: Record<string, number>;
}

/** Accepts, as this person, every fact whose readings agree and that nothing flags. */
export function acceptAllAgreedFacts(actingUser: string, dealId: string) {
  return fetchApi<AcceptAgreedResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/accept-agreed`,
    { actingUser, method: "POST" },
  );
}

export function correctEvidenceValue(
  actingUser: string,
  dealId: string,
  fieldKey: string,
  body: { value: string; unit: string; period_key: string; reason: string; from_candidate_id?: string },
) {
  return fetchApi<Record<string, unknown>>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/fields/${encodeURIComponent(fieldKey)}/correct`,
    { actingUser, method: "POST", body },
  );
}

export function markEvidenceNotAvailable(
  actingUser: string,
  dealId: string,
  fieldKey: string,
  body: { period_key: string; reason: string },
) {
  return fetchApi<Record<string, unknown>>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/evidence/fields/${encodeURIComponent(fieldKey)}/not-available`,
    { actingUser, method: "POST", body },
  );
}

export function runDealCalculations(
  actingUser: string,
  dealId: string,
  body: CalculationRunPayload,
) {
  return fetchApi<{ items?: MetricRunItem[]; runs?: MetricRunItem[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/calculations/run`,
    { actingUser, method: "POST", body },
  );
}

export function getDealMetrics(actingUser: string, dealId: string) {
  return fetchApi<{ items: MetricRunItem[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/metrics`,
    { actingUser },
  );
}

export function listPolicyPacks(actingUser: string) {
  return fetchApi<{ items: PolicyPackItem[] }>("/api/v1/policy-packs", { actingUser });
}

export function runDealCompliance(
  actingUser: string,
  dealId: string,
  body: { policy_pack_id?: string | null; has_allotment?: boolean } = {},
) {
  return fetchApi<ComplianceRunResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/compliance/run`,
    { actingUser, method: "POST", body },
  );
}

/** Read one earlier compliance run (read-only; used by Home to show the last result without re-running). */
export function getComplianceRun(actingUser: string, runId: string) {
  return fetchApi<ComplianceRunResult>(`/api/v1/compliance-runs/${encodeURIComponent(runId)}`, {
    actingUser,
  });
}

/** The deal's most recent stored check run; run_id is null when no checks have run yet. */
export function getLatestComplianceRun(actingUser: string, dealId: string) {
  return fetchApi<ComplianceRunResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/compliance-runs/latest`,
    { actingUser },
  );
}

export interface BankFigureItem {
  key: string;
  label: string;
  unit: "PERCENT";
  value: string | null;
}

export interface BankFiguresResult {
  as_on_date: string | null;
  snapshot_id: string | null;
  entered_by: string | null;
  entered_at: string | null;
  figures: BankFigureItem[];
  audit_seq?: number;
}

/** The bank's own figures the public regulation checks need, as last entered by a person. */
export function getBankFigures(actingUser: string, dealId: string) {
  return fetchApi<BankFiguresResult>(`/api/v1/deals/${encodeURIComponent(dealId)}/bank-figures`, {
    actingUser,
  });
}

/** Save the bank's own figures as a new dated record (a person only; written to the audit trail). */
export function saveBankFigures(
  actingUser: string,
  dealId: string,
  body: { as_on_date: string; figures: Record<string, string>; note: string },
) {
  return fetchApi<BankFiguresResult>(`/api/v1/deals/${encodeURIComponent(dealId)}/bank-figures`, {
    actingUser,
    method: "PUT",
    body,
  });
}

export function getDealReadiness(actingUser: string, dealId: string) {
  return fetchApi<ReadinessResult>(`/api/v1/deals/${encodeURIComponent(dealId)}/readiness`, {
    actingUser,
  });
}

/** The latest built draft of each file kind for a deal (ids and versions only). */
export function listLatestDealOutputs(actingUser: string, dealId: string) {
  return fetchApi<Pick<OutputBuildResult, "deal_id" | "builds">>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/outputs`,
    { actingUser },
  );
}

export function buildDealOutput(
  actingUser: string,
  dealId: string,
  kind: "excel" | "note_docx" | "note_pdf" | "exceptions" | "audit" | "all",
  body: { price_basis?: "floor" | "cap" | "final"; mandatory_fields?: string[] } = {},
  idempotencyKey?: string,
) {
  return fetchApi<OutputBuildResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/outputs/${encodeURIComponent(kind)}`,
    { actingUser, method: "POST", body, idempotencyKey },
  );
}

export function getOutputMetadata(actingUser: string, outputId: string) {
  return fetchApi<OutputBuildResult>(`/api/v1/outputs/${encodeURIComponent(outputId)}`, {
    actingUser,
  });
}

export interface AuthSessionResult {
  user: RawSeededUser;
  expires_at?: string;
}

export interface ConflictListItem {
  id: string;
  field_key: string;
  kind: string;
  status: string;
  candidate_ids: string[];
}

export interface ExceptionListItem {
  id: string;
  category: string;
  severity: string;
  ref_type: string | null;
  ref_id: string | null;
  status: string;
  owner: string | null;
  opened_at: string;
  resolved_at: string | null;
}

export interface ExceptionResolutionResult {
  exception_id: string;
  status: string;
  resolution: string;
  resolved_by: string;
  resolved_at: string;
}

export interface DealVersionItem {
  version: string;
  state: string;
  created_at: string;
  actor_id: string;
  reason: string | null;
  hash: string;
}

export interface DealTransitionResult {
  from: string;
  to: string;
  version: string;
  audit_seq: number;
}

export interface DealReplayResult {
  deal_id: string;
  as_of: string;
  state: string;
  version: string | null;
  audit_seq: number;
  fields?: Record<string, unknown>;
  verdicts?: Record<string, unknown>;
}

export interface DealDiffResult {
  a: string;
  b: string;
  changes: Record<string, [unknown, unknown]>;
}

export interface MetricLineageResult {
  metric_id: string;
  formula_id?: string;
  formula_version?: string;
  inputs?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface DealReviewResult {
  review_id?: string;
  deal_id: string;
  role: string;
  decision: string;
  comment: string;
}

export interface SystemAlertsResult {
  healthy: boolean;
  alerts: Array<{
    code?: string;
    severity?: string;
    message?: string;
    metric?: string;
    value?: unknown;
    threshold?: unknown;
  }>;
  summary?: Record<string, unknown>;
}

export function loginUser(userId: string, password: string) {
  return fetchApi<AuthSessionResult>("/api/v1/auth/login", {
    method: "POST",
    body: { user_id: userId, password },
  });
}

export function logoutUser(actingUser?: string) {
  return fetchApi<{ logged_out: boolean }>("/api/v1/auth/logout", {
    method: "POST",
    actingUser,
  });
}

export function getCurrentUser() {
  return fetchApi<AuthSessionResult>("/api/v1/auth/me");
}

export function listDealConflicts(actingUser: string, dealId: string) {
  return fetchApi<{ items: ConflictListItem[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/conflicts`,
    { actingUser },
  );
}

export function decideConflict(
  actingUser: string,
  conflictId: string,
  body: { chosen_candidate_id: string; reason: string; version?: number },
) {
  return fetchApi<ConflictDecisionResult>(
    `/api/v1/conflicts/${encodeURIComponent(conflictId)}/decision`,
    { actingUser, method: "POST", body },
  );
}

export function listDealExceptions(
  actingUser: string,
  dealId: string,
  params: { limit?: number; cursor?: number; sort?: "opened_at" | "-opened_at" | "severity" } = {},
) {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.cursor !== undefined) qs.set("cursor", String(params.cursor));
  if (params.sort) qs.set("sort", params.sort);
  const q = qs.toString() ? `?${qs.toString()}` : "";
  return fetchApi<{ items: ExceptionListItem[]; next_cursor: number | null }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/exceptions${q}`,
    { actingUser },
  );
}

export function resolveDealException(
  actingUser: string,
  exceptionId: string,
  body: { resolution: string; reason: string },
) {
  return fetchApi<ExceptionResolutionResult>(
    `/api/v1/exceptions/${encodeURIComponent(exceptionId)}/resolution`,
    { actingUser, method: "POST", body },
  );
}

export function replayDealAsOf(actingUser: string, dealId: string, asOfIso: string) {
  return fetchApi<DealReplayResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/replay?as_of=${encodeURIComponent(asOfIso)}`,
    { actingUser, method: "POST" },
  );
}

export function transitionDeal(
  actingUser: string,
  dealId: string,
  body: { action: "submit_maker" | "sign_checker" | "approve" | "reject"; comment?: string },
) {
  return fetchApi<DealTransitionResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/transition`,
    { actingUser, method: "POST", body },
  );
}

export function listDealVersions(actingUser: string, dealId: string) {
  return fetchApi<{ items: DealVersionItem[] }>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/versions`,
    { actingUser },
  );
}

export function diffDealVersions(actingUser: string, dealId: string, a: string, b: string) {
  return fetchApi<DealDiffResult>(
    `/api/v1/deals/${encodeURIComponent(dealId)}/diff?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`,
    { actingUser },
  );
}

export function getMetricLineage(actingUser: string, metricId: string) {
  return fetchApi<MetricLineageResult>(
    `/api/v1/metrics/${encodeURIComponent(metricId)}/lineage`,
    { actingUser },
  );
}

export function recordDealReview(
  actingUser: string,
  dealId: string,
  body: { role: "MAKER" | "CHECKER" | "APPROVER"; decision?: "APPROVED" | "REJECTED"; comment: string },
) {
  return fetchApi<DealReviewResult>(`/api/v1/deals/${encodeURIComponent(dealId)}/reviews`, {
    actingUser,
    method: "POST",
    body,
  });
}

export function downloadOutputAsset(actingUser: string, outputId: string, finalExport = false) {
  // The route treats a missing value as a final export, so a draft must say final=false.
  const q = finalExport ? "?final=true" : "?final=false";
  return fetchBinaryAsset(
    `/api/v1/outputs/${encodeURIComponent(outputId)}/download${q}`,
    { actingUser },
  );
}

export function getSystemAlerts(actingUser?: string) {
  return fetchApi<SystemAlertsResult>("/alerts", { actingUser });
}
