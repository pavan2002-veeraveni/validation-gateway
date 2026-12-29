import React, { useEffect, useState } from "react";
import {
  MAX_FRONTEND_BYTES,
  fetchStructuredSchema,
  validateStructuredJson,
} from "../api/client";
import type {
  StructuredSchemaResponse,
  StructuredValidateResponse,
} from "../types/gateway";

const PRESETS: Record<string, string> = {
  valid: JSON.stringify(
    {
      id: "INC-2026-0501",
      title: "Checkout latency anomaly",
      description: "Elevated p95 latency on eu-west worker pool.",
      severity: 3,
      status: "investigating",
      reporter_email: "oncall@acme.example",
      assignee_id: "usr-101",
    },
    null,
    2
  ),
  strCoercion: JSON.stringify(
    {
      id: "INC-2026-0502",
      title: "Stringified severity coercion",
      description: "Testing strict rejection of string '5' for integer field.",
      severity: "5",
      status: "open",
      reporter_email: "ops@acme.example",
      assignee_id: null,
    },
    null,
    2
  ),
  floatCoercion: JSON.stringify(
    {
      id: "INC-2026-0503",
      title: "Float severity coercion",
      description: "Testing strict rejection of float 3.0 for integer field.",
      severity: 3.0,
      status: "open",
      reporter_email: "ops@acme.example",
      assignee_id: null,
    },
    null,
    2
  ),
  boolCoercion: JSON.stringify(
    {
      id: "INC-2026-0504",
      title: "Boolean severity coercion",
      description: "Testing strict rejection of boolean true for integer field.",
      severity: true,
      status: "open",
      reporter_email: "ops@acme.example",
      assignee_id: null,
    },
    null,
    2
  ),
  extraKey: JSON.stringify(
    {
      id: "INC-2026-0505",
      title: "Unexpected field test",
      description: "Testing additionalProperties: false enforcement.",
      severity: 2,
      status: "open",
      reporter_email: "ops@acme.example",
      assignee_id: null,
      rogue_field: "blocked",
    },
    null,
    2
  ),
};

export const StructuredPage: React.FC = () => {
  const [rawJson, setRawJson] = useState<string>(PRESETS.strCoercion);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StructuredValidateResponse | null>(null);
  const [schema, setSchema] = useState<StructuredSchemaResponse | null>(null);
  const [showSchema, setShowSchema] = useState(true);

  const byteCount = new TextEncoder().encode(rawJson).length;
  const bytePct = Math.min(100, (byteCount / MAX_FRONTEND_BYTES) * 100);
  const meterClass = byteCount > MAX_FRONTEND_BYTES ? "over" : bytePct > 75 ? "warn" : "";

  useEffect(() => {
    void fetchStructuredSchema()
      .then(setSchema)
      .catch(() => setSchema(null));
  }, []);

  async function handleValidate() {
    setError(null);
    setLoading(true);
    try {
      let candidate: unknown = rawJson;
      try {
        candidate = JSON.parse(rawJson);
      } catch {
        // Send raw malformed string so backend strict parser rejects & quarantines it
        candidate = rawJson;
      }
      setResult(await validateStructuredJson(candidate));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Strict validation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <div className="panel-grid">
        <section className="card">
          <h2>Strict JSON Output Validator (Topic 9)</h2>
          <p className="muted">
            Validates directly against Pydantic <code>StrictIncidentReport</code> (<code>strict=True</code>,{" "}
            <code>extra=&quot;forbid&quot;</code>). Rejects silent type coercions such as <code>&quot;5&quot;</code> vs{" "}
            <code>5</code>, <code>3.0</code>, and <code>true</code>.
          </p>

          <div className="btn-row">
            <button type="button" className="ghost-preset" onClick={() => setRawJson(PRESETS.valid)}>
              Valid Strict JSON
            </button>
            <button type="button" className="ghost-preset warning" onClick={() => setRawJson(PRESETS.strCoercion)}>
              Str Coercion (&quot;5&quot;)
            </button>
            <button type="button" className="ghost-preset warning" onClick={() => setRawJson(PRESETS.floatCoercion)}>
              Float (3.0)
            </button>
            <button type="button" className="ghost-preset danger" onClick={() => setRawJson(PRESETS.boolCoercion)}>
              Bool (true)
            </button>
            <button type="button" className="ghost-preset danger" onClick={() => setRawJson(PRESETS.extraKey)}>
              Extra Key
            </button>
          </div>

          <textarea
            className="json-editor"
            rows={13}
            value={rawJson}
            onChange={(e) => setRawJson(e.target.value)}
          />
          <div className="meta-row">
            <span>
              Payload size: <strong>{byteCount.toLocaleString()}</strong> / {MAX_FRONTEND_BYTES.toLocaleString()} bytes
            </span>
            <div className="budget-meter" aria-label="Payload byte budget usage">
              <div className={`budget-meter-fill ${meterClass}`} style={{ width: `${bytePct}%` }} />
            </div>
          </div>

          <div className="btn-row">
            <button type="button" className="primary" disabled={loading} onClick={handleValidate}>
              {loading ? "Checking Strict Schema..." : "Validate Strict JSON"}
            </button>
          </div>

          {error && <div className="alert error">{error}</div>}
        </section>

        <section className="card">
          <h2>Strict Validation Result</h2>
          {!result ? (
            <div className="empty-state">
              <strong>No strict validation run yet</strong>
              Click &quot;Validate Strict JSON&quot; to inspect schema compliance, silent coercion rejections, and quarantine isolation.
            </div>
          ) : (
            <div>
              <div className={`badge ${result.status}`}>
                {result.status.toUpperCase()} · {result.strict_schema ? "STRICT JSON SCHEMA" : "NON-STRICT"}
              </div>
              <dl className="kv-list">
                <dt>Correlation ID</dt>
                <dd><code>{result.correlation_id}</code></dd>
                {result.safe_reason && (
                  <>
                    <dt>Safe Reason</dt>
                    <dd className="danger-text">{result.safe_reason}</dd>
                  </>
                )}
                {result.quarantine_id && (
                  <>
                    <dt>Quarantine ID</dt>
                    <dd><code>{result.quarantine_id}</code></dd>
                  </>
                )}
              </dl>

              {result.coercion_violations.length > 0 && (
                <>
                  <h3>Silent Type Coercions Rejected</h3>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Field</th>
                          <th>Expected</th>
                          <th>Actual</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.coercion_violations.map((v, i) => (
                          <tr key={`${v.field}-${i}`}>
                            <td><code>{v.field}</code></td>
                            <td><span className="pill pass">{v.expected_type}</span></td>
                            <td><span className="pill fail">{v.actual_type}</span></td>
                            <td>{v.reason}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}

              {result.status === "accepted" && result.validated_output && (
                <>
                  <h3>Validated Output (Zero Coercion)</h3>
                  <pre className="code-block">{JSON.stringify(result.validated_output, null, 2)}</pre>
                </>
              )}
            </div>
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Single Source of Truth — Derived <code>response_format</code></h2>
            <p className="muted">
              Live output from <code>GET /api/structured/schema</code> (<code>type: &quot;json_schema&quot;</code>,{" "}
              <code>strict: true</code>, <code>additionalProperties: false</code>).
            </p>
          </div>
          <button type="button" onClick={() => setShowSchema((s) => !s)}>
            {showSchema ? "Hide Schema" : "Show Schema"}
          </button>
        </div>
        {showSchema && schema && (
          <pre className="code-block">{JSON.stringify(schema, null, 2)}</pre>
        )}
      </section>
    </div>
  );
};
