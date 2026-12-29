import React, { useEffect, useState } from "react";
import { fetchValidationDetail } from "../api/client";
import type { ValidationDetail } from "../types/gateway";

interface Props {
  initialRunId: string;
}

export const TraceDetailPage: React.FC<Props> = ({ initialRunId }) => {
  const [runId, setRunId] = useState(initialRunId);
  const [detail, setDetail] = useState<ValidationDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(id: string) {
    if (!id.trim()) return;
    setLoading(true);
    setError(null);
    try {
      setDetail(await fetchValidationDetail(id.trim()));
    } catch (err) {
      setDetail(null);
      setError(err instanceof Error ? err.message : "Could not load trace");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setRunId(initialRunId);
    if (initialRunId) void load(initialRunId);
  }, [initialRunId]);

  return (
    <section className="card">
      <h2>Structured Trace &amp; Audit Log Detail</h2>
      <div className="btn-row">
        <input
          type="text"
          placeholder="Enter run_id (e.g. run-...)"
          value={runId}
          onChange={(e) => setRunId(e.target.value)}
        />
        <button type="button" className="primary" onClick={() => load(runId)}>
          Inspect Run
        </button>
      </div>
      {error && <div className="alert error">{error}</div>}
      {loading && <p className="muted">Loading trace...</p>}
      {detail && (
        <div>
          <div className="summary-strip">
            <span><strong>Status:</strong> <span className={`pill ${detail.status}`}>{detail.status}</span></span>
            <span className="sep">|</span>
            <span><strong>Correlation ID:</strong> <code>{detail.correlation_id}</code></span>
            <span className="sep">|</span>
            <span><strong>Source:</strong> {detail.source_mode}</span>
          </div>
          <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Stage</th>
                <th>Provider</th>
                <th>Attempt</th>
                <th>Outcome</th>
                <th>Duration (ms)</th>
                <th>Redacted Details</th>
              </tr>
            </thead>
            <tbody>
              {detail.traces.map((t, idx) => (
                <tr key={idx}>
                  <td>{t.timestamp}</td>
                  <td><code>{t.stage}</code></td>
                  <td>{t.provider_label ?? "—"}</td>
                  <td>{t.attempt ?? "—"}</td>
                  <td><span className={`pill ${t.outcome}`}>{t.outcome}</span></td>
                  <td>{t.duration_ms}</td>
                  <td><pre className="inline-json">{JSON.stringify(t.details)}</pre></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      )}
    </section>
  );
};
