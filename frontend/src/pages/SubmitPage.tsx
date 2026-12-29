import React, { useState } from "react";
import { MAX_FRONTEND_BYTES, submitValidation } from "../api/client";
import type { ValidationResponse } from "../types/gateway";

const PRESETS: Record<string, string> = {
  valid: JSON.stringify(
    {
      id: "INC-2026-0042",
      title: "Checkout API elevated 502 rate",
      description: "Observed elevated 502 errors on eu-west edge nodes during peak traffic.",
      severity: 3,
      status: "investigating",
      reporter_email: "oncall@acme.example",
      assignee_id: "usr-101",
    },
    null,
    2
  ),
  secretLeak: JSON.stringify(
    {
      id: "INC-2026-0099",
      title: "Credential exposure in logs",
      description: "Detected sk-DEMO00000000000000000001 in application stdout.",
      severity: 4,
      status: "open",
      reporter_email: "sec@acme.example",
    },
    null,
    2
  ),
  badRule: JSON.stringify(
    {
      id: "INC-2026-0100",
      title: "Invalid severity and forbidden status",
      description: "Testing business rules enforcement.",
      severity: 9,
      status: "bypassed",
      reporter_email: "ops@acme.example",
    },
    null,
    2
  ),
};

interface Props {
  onSelectRun: (runId: string) => void;
}

export const SubmitPage: React.FC<Props> = ({ onSelectRun }) => {
  const [rawJson, setRawJson] = useState<string>(PRESETS.valid);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ValidationResponse | null>(null);

  const byteCount = new TextEncoder().encode(rawJson).length;
  const bytePct = Math.min(100, (byteCount / MAX_FRONTEND_BYTES) * 100);
  const meterClass = byteCount > MAX_FRONTEND_BYTES ? "over" : bytePct > 75 ? "warn" : "";

  async function handleSubmit(useFixture = false) {
    setError(null);
    setLoading(true);
    try {
      let body: { candidate?: unknown; prompt?: string; use_fixture_provider?: boolean };
      if (useFixture) {
        body = { prompt: "Generate sample incident via local dev fixture", use_fixture_provider: true };
      } else {
        let parsed: unknown = rawJson;
        try {
          parsed = JSON.parse(rawJson);
        } catch {
          // Send raw malformed JSON string so backend schema validator quarantines it
          parsed = rawJson;
        }
        body = { candidate: parsed };
      }
      const resp = await submitValidation(body);
      setResult(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="panel-grid">
      <section className="card">
        <h2>Submit Incident Report Candidate</h2>
        <p className="muted">
          Model output is treated as untrusted input. Load a sample or paste candidate JSON below.
        </p>
        <div className="btn-row">
          <button type="button" className="ghost-preset" onClick={() => setRawJson(PRESETS.valid)}>Load Valid Sample</button>
          <button type="button" className="ghost-preset danger" onClick={() => setRawJson(PRESETS.secretLeak)}>Load Secret Leak Sample</button>
          <button type="button" className="ghost-preset warning" onClick={() => setRawJson(PRESETS.badRule)}>Load Rule Violation Sample</button>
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
          <button type="button" className="primary" disabled={loading} onClick={() => handleSubmit(false)}>
            {loading ? "Validating..." : "Run Validation Gateway"}
          </button>
          <button type="button" disabled={loading} onClick={() => handleSubmit(true)}>
            Run via Local Fixture Provider
          </button>
        </div>

        {error && <div className="alert error">{error}</div>}
      </section>

      <section className="card">
        <h2>Validation Result</h2>
        {!result ? (
          <div className="empty-state">
            <strong>Ready to validate</strong>
            Submit a candidate JSON payload to inspect pass/fail status, ordered validator outcomes, and egress decision.
          </div>
        ) : (
          <div>
            <div className={`badge ${result.status}`}>
              {result.status.toUpperCase()} {result.egress_allowed ? "· EGRESS CLEARED" : "· EGRESS BLOCKED"}
            </div>
            <dl className="kv-list">
              <dt>Run ID</dt>
              <dd>
                <button className="link-btn" onClick={() => onSelectRun(result.run_id)}>
                  {result.run_id} (View Trace)
                </button>
              </dd>
              <dt>Source Mode</dt>
              <dd>{result.source_mode}</dd>
              <dt>Timestamp</dt>
              <dd>{result.timestamp}</dd>
              <dt>Duration</dt>
              <dd>{result.total_duration_ms} ms</dd>
              {result.failing_rule_id && (
                <>
                  <dt>Failing Rule</dt>
                  <dd className="danger-text">{result.failing_rule_id}</dd>
                  <dt>Safe Reason</dt>
                  <dd>{result.safe_reason}</dd>
                  <dt>Quarantine ID</dt>
                  <dd>{result.quarantine_id ?? "N/A"}</dd>
                </>
              )}
            </dl>

            <h3>Ordered Validator Chain</h3>
            <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>Stage</th>
                  <th>Status</th>
                  <th>Duration (ms)</th>
                  <th>Safe Reason</th>
                </tr>
              </thead>
              <tbody>
                {result.outcomes.map((o) => (
                  <tr key={o.rule_id}>
                    <td><code>{o.rule_id}</code></td>
                    <td>{o.stage}</td>
                    <td><span className={`pill ${o.status}`}>{o.status}</span></td>
                    <td>{o.duration_ms}</td>
                    <td>{o.safe_reason || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>

            {result.status === "accepted" && result.validated_output && (
              <>
                <h3>Accepted Output (Cleared for Egress)</h3>
                <pre className="code-block">{JSON.stringify(result.validated_output, null, 2)}</pre>
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
