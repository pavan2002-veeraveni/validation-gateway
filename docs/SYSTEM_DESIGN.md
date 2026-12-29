# System Design

## 1. High-Level Architecture

The **Validation Gateway** is a full-stack reference application that treats every LLM or client-supplied payload as **untrusted input**. No candidate output can reach callers or downstream egress boundaries without passing strict schema validation, coercion detection, domain rules, safety/secret filtering, and policy checks.

```mermaid
flowchart LR
    U["React + TypeScript SPA"] -->|"HTTP/HTTPS JSON (same-origin /api)"| API["FastAPI Backend"]
    API --> MW["X-Correlation-ID & Safe Error Middleware"]
    MW --> BG["Budget Guard (Bytes & Est. Tokens)"]

    BG -->|"Topic 10 Path"| P["Provider Adapter / User Candidate"]
    P --> VC["8-Stage Ordered Validator Chain"]
    VC -->|"Pass"| EG["Egress Policy Gate"]
    VC -->|"Fail (stop-on-first)"| Q["Redacted Quarantine (DB + JSON file)"]

    BG -->|"Topic 9 Path"| SR["Strict JSON Schema & Repair Loop"]
    SR -->|"response_format json_schema (strict: true)"| LLM["OpenAI-Compat / Fixture Caller"]
    LLM --> CG["Silent Type Coercion Guard"]
    CG -->|"Fail (<= 3 attempts)"| SR
    CG -->|"Exhausted / Secret"| Q
    CG -->|"Pass + Safety OK"| OUT["Validated Typed Output"]

    EG --> DB[("SQLite / PostgreSQL")]
    Q --> DB
    API --> TR["Structured JSON Traces & Metrics"]
    TR --> DB
```

---

## 2. Sequence Diagrams

### 2.1 Topic 10 — Ordered Validation Gateway Flow (`POST /api/validations`)

```mermaid
sequenceDiagram
    participant C as Client / React UI
    participant A as FastAPI Route
    participant G as ValidationGatewayService
    participant V as ValidationChain
    participant Q as Quarantine FS + DB

    C->>A: POST /api/validations (candidate or prompt)
    A->>G: process(candidate, prompt, provider, correlation_id)
    G->>G: StepLimiter + check_input_budget()
    alt Over byte or token budget
        G-->>C: rejected (error_category: budget_exceeded)
    else Within budget
        opt Provider configured
            G->>G: execute_with_retry(timeout, backoff + jitter)
        end
        G->>V: Run 8 ordered validators (stop at first failure)
        alt All 8 pass
            V-->>G: ChainResult(passed=True, egress_allowed=True)
            G->>Q: Persist validation_run, outcomes, traces
            G-->>C: 200 accepted + validated_output + egress_receipt
        else Any validator fails
            V-->>G: ChainResult(passed=False, remaining=skipped)
            G->>Q: Redact payload, persist DB record + quarantine/*.json
            G-->>C: 200 rejected + safe_reason + quarantine_id (validated_output=null)
        end
    end
```

### 2.2 Topic 9 — Strict Structured Output & 3-Attempt Repair Loop

```mermaid
sequenceDiagram
    participant Caller as Caller / Agent Loop
    participant R as extract_with_repair()
    participant S as StrictIncidentReport Schema
    participant M as Model (strict json_schema)
    participant CG as Coercion & Safety Guards
    participant Q as Quarantine FS

    Caller->>R: text, max_attempts=3
    R->>S: build_response_format(strict=True)
    R->>R: check_input_budget(text)
    loop attempt 1..3 (StepLimiter)
        R->>M: call(messages, response_format) w/ timeout & backoff
        M-->>R: raw JSON string
        R->>CG: validate_strict_no_coercion(raw)
        alt Valid strict types + safety_no_secrets pass
            CG-->>R: StrictIncidentReport instance
            R-->>Caller: RepairResult(succeeded=True, validated_output=dict)
        else Parse / coercion / schema / secret failure
            CG-->>R: CoercionViolation[] + error_summary (logged as JSON)
            R->>R: Append redacted assistant output + error feedback to messages
        end
    end
    R->>Q: Write redacted quarantine record
    R-->>Caller: RepairResult(succeeded=False, validated_output=None, quarantine_id)
```

---

## 3. Database Schema (ER Diagram)

Managed via SQLAlchemy 2.0 ORM (`backend/app/db/models.py`) and Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`). Works transparently on SQLite (default local/single-container) and PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`).

```mermaid
erDiagram
    VALIDATION_RUNS ||--o{ VALIDATOR_OUTCOMES : records
    VALIDATION_RUNS ||--o{ TRACE_EVENTS : emits

    VALIDATION_RUNS {
        string run_id PK
        string correlation_id
        string status
        string source_mode
        boolean egress_allowed
        string failing_rule_id
        text safe_reason
        string error_category
        string quarantine_id
        text validated_output_json
        text egress_receipt_json
        float total_duration_ms
        datetime created_at
    }

    VALIDATOR_OUTCOMES {
        int id PK
        string run_id FK
        string rule_id
        string stage
        string status
        boolean ok
        text safe_reason
        float duration_ms
    }

    QUARANTINE_RECORDS {
        string quarantine_id PK
        string run_id
        string correlation_id
        string failing_rule_id
        text safe_reason
        text redacted_payload_json
        string quarantine_file
        datetime created_at
        datetime expires_at
    }

    TRACE_EVENTS {
        int id PK
        string correlation_id
        string run_id FK
        string stage
        string provider_label
        int attempt
        float duration_ms
        string outcome
        string error_category
        text details_json
        datetime created_at
    }

    METRIC_SNAPSHOTS {
        int id PK
        string dataset_label
        text snapshot_json
        datetime created_at
    }
```

---

## 4. REST API Contract

| Method | Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Runs `SELECT 1` DB check; returns `status` (`ok`/`degraded`), `database`, `provider_mode` |
| `POST` | `/api/validations` | Public | Runs Topic 10 8-stage ordered validation chain on `candidate` or provider `prompt` |
| `GET` | `/api/validations/{run_id}` | Public | Returns persisted run decision, validator outcomes, and redacted trace events |
| `GET` | `/api/quarantine` | Optional `X-Quarantine-Token` | Lists redacted quarantined failures (filterable by `failing_rule_id`, `limit`, `offset`) |
| `GET` | `/api/quarantine/{quarantine_id}` | Optional `X-Quarantine-Token` | Returns single redacted quarantine record |
| `GET` | `/api/metrics` | Public | Returns live persisted run metrics and latest 100-run deterministic benchmark snapshot |
| `POST` | `/api/metrics/run` | Public | Executes 100-run Topic 10 benchmark and exports `artifacts/metrics_100_runs.json` |
| `GET` | `/api/structured/schema` | Public | Returns Topic 9 `response_format` (`json_schema`, `strict: true`) derived from `StrictIncidentReport` |
| `POST` | `/api/structured/validate` | Public | Topic 9 strict validator: enforces budget, rejects silent coercions, runs secret filter, quarantines failures |
| `GET` | `/{full_path:path}` | Public | Serves built React SPA when `STATIC_DIR` is configured (returns `404` for unknown `/api/*` paths) |

---

## 5. Security & Deployment Design

- **Single-origin container architecture:** Multi-stage `Dockerfile` builds the Vite SPA (`VITE_API_BASE_URL=""`) and serves it directly from FastAPI on a single port, removing cross-origin friction in production.
- **Least-privilege runtime:** Container runs as non-root `appuser` with writable volumes strictly scoped to `/app/data`, `/app/quarantine`, and `/app/artifacts`.
- **Safe error handling:** Global exception handler returns sanitized JSON with `correlation_id` — never stack traces or secrets.
- **Path-traversal protection:** Static SPA handler resolves every requested path and verifies `candidate.is_relative_to(static_root)`.
- **Secret hygiene:** `PROVIDER_API_KEY` and `QUARANTINE_ACCESS_TOKEN` are loaded exclusively from environment variables; all traces, quarantine files, and repair feedback messages pass through `redact_value()`.
- **Production notes:** Regex PII/secret filters provide fast first-line defense rather than full enterprise DLP. Place `/api/quarantine` behind OAuth2/OIDC RBAC and back up PostgreSQL daily.
