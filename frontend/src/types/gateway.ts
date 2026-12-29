export interface ValidatorOutcome {
  rule_id: string;
  stage: string;
  status: "pass" | "fail" | "skipped";
  ok: boolean;
  safe_reason: string;
  duration_ms: number;
}

export interface ValidationResponse {
  run_id: string;
  correlation_id: string;
  status: "accepted" | "rejected" | "infrastructure_error";
  source_mode: string;
  timestamp: string;
  egress_allowed: boolean;
  validated_output: Record<string, unknown> | null;
  egress_receipt: Record<string, unknown> | null;
  failing_rule_id: string | null;
  safe_reason: string;
  error_category: string | null;
  quarantine_id: string | null;
  outcomes: ValidatorOutcome[];
  total_duration_ms: number;
}

export interface TraceEvent {
  timestamp: string;
  correlation_id: string;
  run_id: string | null;
  stage: string;
  provider_label: string | null;
  attempt: number | null;
  duration_ms: number;
  outcome: string;
  error_category: string | null;
  details: Record<string, unknown>;
}

export interface ValidationDetail extends ValidationResponse {
  traces: TraceEvent[];
}

export interface QuarantineRecord {
  quarantine_id: string;
  run_id: string;
  correlation_id: string;
  timestamp: string;
  expires_at: string | null;
  failing_rule_id: string;
  safe_reason: string;
  redacted_payload: unknown;
  quarantine_file: string | null;
}

export interface QuarantineListResponse {
  access_mode_notice: string;
  items: QuarantineRecord[];
  limit: number;
  offset: number;
}

export interface PerValidatorMetric {
  rule_id: string;
  attempted_runs: number;
  passed: number;
  failed: number;
  skipped: number;
  pass_rate_of_attempted: number;
}

export interface MetricsReport {
  generated_at: string;
  dataset_label: string;
  denominator_note: string;
  summary: {
    total_runs: number;
    accepted: number;
    rejected: number;
    infrastructure_errors: number;
    overall_acceptance_rate: number;
    latency_ms: { p50: number; p95: number; p99: number };
  };
  per_validator: PerValidatorMetric[];
}

export interface MetricsApiResponse {
  live: MetricsReport;
  latest_benchmark_100: MetricsReport | null;
}

export interface CoercionViolation {
  field: string;
  expected_type: string;
  actual_type: string;
  raw_value_preview: string;
  reason: string;
}

export interface StructuredValidateResponse {
  correlation_id: string;
  status: "accepted" | "rejected";
  strict_schema: boolean;
  validated_output: Record<string, unknown> | null;
  coercion_violations: CoercionViolation[];
  safe_reason: string;
  quarantine_id: string | null;
}

export interface StructuredSchemaResponse {
  type: "json_schema";
  json_schema: {
    name: string;
    strict: boolean;
    schema: Record<string, unknown>;
  };
}
