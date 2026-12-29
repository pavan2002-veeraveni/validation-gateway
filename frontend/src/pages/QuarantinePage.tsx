import React, { useEffect, useState } from "react";
import { fetchQuarantineList } from "../api/client";
import type { QuarantineRecord } from "../types/gateway";

interface Props {
  onSelectRun: (runId: string) => void;
}

export const QuarantinePage: React.FC<Props> = ({ onSelectRun }) => {
  const [items, setItems] = useState<QuarantineRecord[]>([]);
  const [notice, setNotice] = useState<string>("");
  const [selected, setSelected] = useState<QuarantineRecord | null>(null);
  const [token, setToken] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  async function load(accessToken?: string) {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchQuarantineList(accessToken);
      setItems(data.items);
      setNotice(data.access_mode_notice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load quarantine");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <section className="card">
      <h2>Quarantine (Redacted Failed Outputs)</h2>
      {notice && <div className="alert info">{notice}</div>}
      <div className="btn-row">
        <input
          type="password"
          placeholder="Optional X-Quarantine-Token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
        <button type="button" onClick={() => load(token || undefined)}>Refresh</button>
      </div>
      {error && <div className="alert error">{error}</div>}
      {loading ? (
        <p className="muted">Loading quarantine records...</p>
      ) : items.length === 0 ? (
        <div className="empty-state">
          <strong>Quarantine is clean</strong>
          No quarantined records yet. Submit an invalid or unsafe payload to inspect its redacted snapshot here.
        </div>
      ) : (
        <div className="panel-grid">
          <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Quarantine ID</th>
                <th>Failing Rule</th>
                <th>Safe Reason</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr
                  key={item.quarantine_id}
                  onClick={() => setSelected(item)}
                  className={`clickable${selected?.quarantine_id === item.quarantine_id ? " selected-row" : ""}`}
                >
                  <td><code>{item.quarantine_id}</code></td>
                  <td><span className="pill fail">{item.failing_rule_id}</span></td>
                  <td>{item.safe_reason}</td>
                  <td>{item.timestamp}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <div>
            <h3>Selected Quarantine Detail</h3>
            {!selected ? (
              <div className="empty-state">
                <strong>No record selected</strong>
                Click a row on the left to inspect its redacted payload metadata.
              </div>
            ) : (
              <div>
                <dl className="kv-list" style={{ marginBottom: "0.75rem" }}>
                  <dt>Run ID</dt>
                  <dd>
                    <button className="link-btn" onClick={() => onSelectRun(selected.run_id)}>
                      {selected.run_id}
                    </button>
                  </dd>
                  <dt>Expires At</dt>
                  <dd>{selected.expires_at ?? "N/A"}</dd>
                </dl>
                <pre className="code-block">{JSON.stringify(selected.redacted_payload, null, 2)}</pre>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
};
