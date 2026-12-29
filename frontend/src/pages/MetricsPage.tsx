import React, { useEffect, useState } from "react";
import { fetchMetrics, triggerBenchmark100 } from "../api/client";
import type { MetricsApiResponse, MetricsReport } from "../types/gateway";

const MetricsTable: React.FC<{ title: string; report: MetricsReport }> = ({ title, report }) => (
  <div className="card">
    <h3>{title}</h3>
    <p className="muted">{report.denominator_note}</p>
    <div className="stats-row">
      <div className="stat-box neutral"><strong>{report.summary.total_runs}</strong><span>Total Runs</span></div>
      <div className="stat-box success"><strong>{report.summary.accepted}</strong><span>Accepted</span></div>
      <div className="stat-box danger"><strong>{report.summary.rejected}</strong><span>Rejected</span></div>
      <div className="stat-box">
        <strong>{(report.summary.overall_acceptance_rate * 100).toFixed(1)}%</strong>
        <span>Acceptance Rate</span>
      </div>
      <div className="stat-box neutral">
        <strong>{report.summary.latency_ms.p95} ms</strong>
        <span>p95 Latency</span>
      </div>
    </div>
    <div className="table-wrap">
    <table className="data-table">
      <thead>
        <tr>
          <th>Validator Rule</th>
          <th>Attempted</th>
          <th>Passed</th>
          <th>Failed</th>
          <th>Skipped</th>
          <th>Pass Rate (of Attempted)</th>
        </tr>
      </thead>
      <tbody>
        {report.per_validator.map((v) => {
          const pct = v.pass_rate_of_attempted * 100;
          const barClass = pct >= 90 ? "" : pct >= 70 ? "mid" : "low";
          return (
            <tr key={v.rule_id}>
              <td><code>{v.rule_id}</code></td>
              <td>{v.attempted_runs}</td>
              <td>{v.passed}</td>
              <td>{v.failed}</td>
              <td>{v.skipped}</td>
              <td>
                <div className="rate-cell">
                  <div className="rate-bar">
                    <div className={`rate-bar-fill ${barClass}`} style={{ width: `${pct}%` }} />
                  </div>
                  <span>{pct.toFixed(1)}%</span>
                </div>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
    </div>
  </div>
);

export const MetricsPage: React.FC = () => {
  const [data, setData] = useState<MetricsApiResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [artifactPath, setArtifactPath] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      setData(await fetchMetrics());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load metrics");
    }
  }

  async function run100() {
    setRunning(true);
    setError(null);
    try {
      const res = await triggerBenchmark100();
      setArtifactPath(res.artifact_path);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark failed");
    } finally {
      setRunning(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <div>
      <div className="btn-row">
        <button type="button" className="primary" disabled={running} onClick={run100}>
          {running ? "Running 100-Case Benchmark..." : "Run Reproducible 100-Case Benchmark & Export JSON"}
        </button>
        <button type="button" onClick={load}>Refresh</button>
      </div>
      {artifactPath && <div className="alert info">Exported JSON artifact to: <code>{artifactPath}</code></div>}
      {error && <div className="alert error">{error}</div>}
      {data?.latest_benchmark_100 && (
        <MetricsTable title="100-Run Deterministic Benchmark" report={data.latest_benchmark_100} />
      )}
      {data?.live && <MetricsTable title="Live Persisted Runs" report={data.live} />}
    </div>
  );
};
