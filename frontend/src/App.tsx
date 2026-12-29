import React, { useState } from "react";
import { MetricsPage } from "./pages/MetricsPage";
import { QuarantinePage } from "./pages/QuarantinePage";
import { StructuredPage } from "./pages/StructuredPage";
import { SubmitPage } from "./pages/SubmitPage";
import { TraceDetailPage } from "./pages/TraceDetailPage";

type Tab = "submit" | "structured" | "quarantine" | "metrics" | "trace";

export const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>("submit");
  const [activeRunId, setActiveRunId] = useState<string>("");

  function handleSelectRun(runId: string) {
    setActiveRunId(runId);
    setTab("trace");
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-group">
          <div className="brand-icon" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
          </div>
          <div>
            <div className="brand-title-row">
              <h1>Validation Gateway</h1>
              <span className="status-chip">Strict Guardrails</span>
            </div>
            <p className="subtitle">Incident Report Guardrails · Ordered Chain · Safety Filter · Quarantine · Metrics</p>
          </div>
        </div>
        <nav className="nav-tabs" aria-label="Primary navigation">
          <button className={tab === "submit" ? "active" : ""} onClick={() => setTab("submit")}>Submit / Validate</button>
          <button className={tab === "structured" ? "active" : ""} onClick={() => setTab("structured")}>Strict JSON</button>
          <button className={tab === "quarantine" ? "active" : ""} onClick={() => setTab("quarantine")}>Quarantine</button>
          <button className={tab === "metrics" ? "active" : ""} onClick={() => setTab("metrics")}>Metrics</button>
          <button className={tab === "trace" ? "active" : ""} onClick={() => setTab("trace")}>Trace Detail</button>
        </nav>
      </header>

      <main className="main-content">
        {tab === "submit" && <SubmitPage onSelectRun={handleSelectRun} />}
        {tab === "structured" && <StructuredPage />}
        {tab === "quarantine" && <QuarantinePage onSelectRun={handleSelectRun} />}
        {tab === "metrics" && <MetricsPage />}
        {tab === "trace" && <TraceDetailPage initialRunId={activeRunId} />}
      </main>
    </div>
  );
};

export default App;
