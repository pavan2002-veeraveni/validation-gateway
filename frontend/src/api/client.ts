import type {
  MetricsApiResponse,
  MetricsReport,
  QuarantineListResponse,
  QuarantineRecord,
  StructuredSchemaResponse,
  StructuredValidateResponse,
  ValidationDetail,
  ValidationResponse,
} from "../types/gateway";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.PROD ? "" : "http://localhost:8000");
export const MAX_FRONTEND_BYTES = 16384;

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || err.safe_reason || message;
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export async function submitValidation(payload: {
  candidate?: unknown;
  prompt?: string;
  use_fixture_provider?: boolean;
}): Promise<ValidationResponse> {
  const serialized = JSON.stringify(payload);
  const byteSize = new TextEncoder().encode(serialized).length;
  if (byteSize > MAX_FRONTEND_BYTES) {
    throw new Error(
      `Client-side size guard: request (${byteSize} bytes) exceeds ${MAX_FRONTEND_BYTES} byte limit.`
    );
  }
  const res = await fetch(`${API_BASE}/api/validations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: serialized,
  });
  return handleResponse<ValidationResponse>(res);
}

export async function fetchValidationDetail(runId: string): Promise<ValidationDetail> {
  const res = await fetch(`${API_BASE}/api/validations/${encodeURIComponent(runId)}`);
  return handleResponse<ValidationDetail>(res);
}

export async function fetchQuarantineList(token?: string): Promise<QuarantineListResponse> {
  const headers: Record<string, string> = {};
  if (token) headers["X-Quarantine-Token"] = token;
  const res = await fetch(`${API_BASE}/api/quarantine`, { headers });
  return handleResponse<QuarantineListResponse>(res);
}

export async function fetchQuarantineDetail(id: string, token?: string): Promise<QuarantineRecord> {
  const headers: Record<string, string> = {};
  if (token) headers["X-Quarantine-Token"] = token;
  const res = await fetch(`${API_BASE}/api/quarantine/${encodeURIComponent(id)}`, { headers });
  return handleResponse<QuarantineRecord>(res);
}

export async function fetchMetrics(): Promise<MetricsApiResponse> {
  const res = await fetch(`${API_BASE}/api/metrics`);
  return handleResponse<MetricsApiResponse>(res);
}

export async function triggerBenchmark100(): Promise<{ artifact_path: string; metrics: MetricsReport }> {
  const res = await fetch(`${API_BASE}/api/metrics/run`, { method: "POST" });
  return handleResponse<{ artifact_path: string; metrics: MetricsReport }>(res);
}

export async function fetchStructuredSchema(): Promise<StructuredSchemaResponse> {
  const res = await fetch(`${API_BASE}/api/structured/schema`);
  return handleResponse<StructuredSchemaResponse>(res);
}

export async function validateStructuredJson(
  candidate: unknown
): Promise<StructuredValidateResponse> {
  const serialized = JSON.stringify({ candidate });
  const byteSize = new TextEncoder().encode(serialized).length;
  if (byteSize > MAX_FRONTEND_BYTES) {
    throw new Error(
      `Client-side size guard: request (${byteSize} bytes) exceeds ${MAX_FRONTEND_BYTES} byte limit.`
    );
  }
  const res = await fetch(`${API_BASE}/api/structured/validate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: serialized,
  });
  return handleResponse<StructuredValidateResponse>(res);
}
