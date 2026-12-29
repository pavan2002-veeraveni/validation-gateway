# Full Stack Validation Gateway — Workflow & System Architecture

## System Architecture

```mermaid
flowchart LR
  U[React + TypeScript SPA] -->|HTTP/HTTPS JSON| API[FastAPI Backend]
  API --> B[Budget & Request Guard]
  B --> P[Provider Adapter or Supplied Candidate]
  P --> V[Ordered Validation Service]
  V -->|pass| E[Egress Policy Gate]
  E --> DB[(PostgreSQL / SQLite)]
  V -->|fail| Q[Quarantine Service + quarantine/]
  Q --> DB
  API --> T[Redacted Traces & Metrics]
  T --> DB
  API --> U
```

## Validation Pipeline Flow

```text
Browser form / candidate JSON
        |
        v
Frontend input checks + 16 KB byte limit
        |
        v
FastAPI request schema + X-Correlation-ID middleware
        |
        v
Budget gate (hard bytes + estimated tokens) -- over limit --> safe rejection + trace
        |
        v
Provider adapter (optional) -> per-call timeout / capped exponential backoff / step cap
  (Skipped and logged as skipped for user-supplied candidate JSON)
        |
        v
Untrusted candidate output
        |
        v
Ordered validator chain (stops at first failure, records executed + skipped)
  1. schema_and_types
  2. rule_severity_range (1..5 integer, rejects bool)
  3. rule_status_policy (allowed set; rejects deleted/bypassed/auto_closed/ignored)
  4. rule_assignee_exists (referential check against known users)
  5. rule_reporter_email_valid (format + forbidden domains)
  6. safety_no_secrets (configurable credential regexes)
  7. safety_no_pii_egress (phone/SSN/email in free-text fields)
  8. egress_policy_gate (final egress policy + defense-in-depth boundary)
        | pass                         | first failure
        v                              v
Egress boundary + persist run    Redact + Quarantine (DB + quarantine/*.json)
        |                              |
        v                              v
Return validated output          Return safe failure + quarantine_id (validated_output=null)
        |
        v
Metrics + structured redacted JSON trace for both outcomes
```

## Validation Errors vs. Infrastructure Failures

- **Validation errors** (`status: "rejected"`, `error_category: "validation_*_error"`): Deterministic failures in schema, business rules, safety, or egress policy. Never retried. Quarantined with redacted payload.
- **Guardrail budget errors** (`status: "rejected"`, `error_category: "budget_exceeded"`): Input exceeds byte or estimated token cap before provider/chain execution.
- **Infrastructure failures** (`status: "infrastructure_error"`, `error_category: "provider_timeout"` or `"provider_retries_exhausted"`): Transient provider errors/timeouts retried with capped exponential backoff + jitter; never returned as accepted output.

## Operational & Deployment Notes

- **Migrations:** Run `alembic upgrade head` inside `backend/` before starting Uvicorn in staging/production.
- **Startup order:** Database -> Alembic migrations -> FastAPI backend -> Frontend static build / reverse proxy.
- **Health checks:** `GET /api/health` runs `SELECT 1` against the configured database and reports `ok` or `degraded`.
- **Retention & Backup:** Quarantine records carry `expires_at` (`QUARANTINE_RETENTION_DAYS`, default 14). Periodically invoke `purge_expired_quarantine()` / `purge_expired_quarantine_files()`. Back up PostgreSQL daily; never store raw credentials in DB or logs.
- **Security & Limitations:**
  - Regex-based PII/secret detection is a fast first-line guardrail, not a complete DLP engine.
  - Quarantine routes use optional `X-Quarantine-Token` local isolation; in production, place behind OAuth2/OIDC RBAC.
