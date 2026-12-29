"use client";

import { createRequestId } from "@/lib/utils";

// Same-origin relative API base path ONLY.
// Never bake a host or port (such as a dev loopback URL) into client code.
const API_BASE = "/api";

export interface MeResponse {
  user_id: string;
  display_name: string;
  role: "user" | "admin";
  balance: number;
  reserved_balance: number;
  job_credit_cost: number;
}

export interface JobRecord {
  id: string;
  user_id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "abandoned";
  description: string;
  credit_cost: number;
  attempt_count: number;
  output_url: string | null;
  error_code: string | null;
  error_message: string | null;
  request_id: string;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface GenerateResponse {
  job_id: string;
  status: JobRecord["status"];
  credit_cost: number;
  idempotent_replay: boolean;
  request_id: string;
}

export interface CreditLedgerEntry {
  id: string;
  job_id: string | null;
  entry_type: "grant" | "reserve" | "capture" | "release" | "refund";
  amount: number;
  reason: string;
  created_at: string | null;
}

export interface CreditsResponse {
  balance: number;
  reserved_balance: number;
  ledger: CreditLedgerEntry[];
}

export interface DemoCatalogItem {
  slug: string;
  title: string;
  category: string;
  summary: string;
}

export interface AuditEventItem {
  id: string;
  actor_id: string | null;
  actor_role: string;
  action: string;
  target_type: string;
  target_id: string;
  request_id: string;
  metadata: Record<string, unknown>;
  created_at: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly requestId: string;

  constructor(message: string, status: number, requestId: string) {
    super(message);
    this.status = status;
    this.requestId = requestId;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
  } catch {
    // Fallback to generic status message without leaking raw server payloads
  }
  return `Request failed (${response.status})`;
}

async function requestJson<T>(
  path: string,
  options: {
    method?: "GET" | "POST";
    token?: string | null;
    body?: BodyInit;
    headers?: Record<string, string>;
  } = {},
): Promise<T> {
  const requestId = createRequestId();
  const headers: Record<string, string> = {
    "X-Request-ID": requestId,
    ...(options.headers ?? {}),
  };
  if (options.token) {
    headers["Authorization"] = `Bearer ${options.token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body,
    cache: "no-store",
  });

  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), response.status, requestId);
  }
  return (await response.json()) as T;
}

export function fetchMe(token: string): Promise<MeResponse> {
  return requestJson<MeResponse>("/me", { token });
}

export function fetchJobs(token: string, limit = 20): Promise<{ items: JobRecord[] }> {
  return requestJson<{ items: JobRecord[] }>(`/jobs?limit=${limit}`, { token });
}

export function fetchJob(token: string, jobId: string): Promise<JobRecord> {
  return requestJson<JobRecord>(`/jobs/${encodeURIComponent(jobId)}`, { token });
}

export function submitGenerateJob(
  token: string,
  params: {
    file: File;
    description: string;
    idempotencyKey: string;
    turnstileToken?: string;
  },
): Promise<GenerateResponse> {
  const form = new FormData();
  form.append("image", params.file);
  form.append("description", params.description);
  if (params.turnstileToken) {
    form.append("turnstile_token", params.turnstileToken);
  }

  return requestJson<GenerateResponse>("/generate", {
    method: "POST",
    token,
    body: form,
    headers: {
      "Idempotency-Key": params.idempotencyKey,
    },
  });
}

export function fetchCredits(token: string): Promise<CreditsResponse> {
  return requestJson<CreditsResponse>("/credits?limit=50", { token });
}

export function fetchDemoCatalog(limit = 12): Promise<{ fictional_notice: string; items: DemoCatalogItem[] }> {
  return requestJson(`/demo/catalog?limit=${limit}`);
}

export function fetchAuditEvents(token: string): Promise<{ items: AuditEventItem[] }> {
  return requestJson<{ items: AuditEventItem[] }>("/admin/audit?limit=50", { token });
}

export function triggerReconcile(
  token: string,
  dryRun: boolean,
): Promise<{ dry_run: boolean; actions: Record<string, unknown>[] }> {
  return requestJson(`/admin/reconcile?dry_run=${dryRun ? "true" : "false"}`, {
    method: "POST",
    token,
  });
}
