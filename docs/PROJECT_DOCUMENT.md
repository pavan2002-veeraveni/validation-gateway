# Full Stack Validation Gateway — Complete Project Document

> **Assessment Coverage:** **Topic 9 — Create and Validate JSON Outputs** and **Topic 10 — Implement Validation in Code** (Incident Report domain)  
> **Repository:** https://github.com/pavan2002-veeraveni/validation-gateway (`main`, commit `56b64e8`)  
> **Live Production Deployment (Vercel Services):** https://validation-gateway-eight.vercel.app  
> **Local Unified Server (observed):** `http://localhost:8085`  
> **CI/CD Status (observed):** 5 consecutive green runs on `main`, latest [run `52591751133`](https://github.com/pavan2002-veeraveni/validation-gateway/actions/runs/52591751133) (`success`)

---

## 1. Project Overview

### 1.1 Purpose, Users, and Main Features
The **Full Stack Validation Gateway** is an incident-report validation and structured-output platform built to sit between untrusted model outputs (or client-supplied JSON) and application egress boundaries. Its core guarantee is that **unvalidated, coerced, malformed, or unsafe data is never returned as accepted output or cleared for egress**.

- **Target users:** Technical assessors, backend/AI engineers, and SRE/operations reviewers inspecting validation outcomes, quarantined failures, structured traces, and benchmark metrics.
- **Main implemented features:**
  - **Topic 9 — Strict Structured JSON Outputs (`backend/app/structured/`):** Single-source-of-truth Pydantic v2 model (`StrictIncidentReport`, `strict=True`, `extra="forbid"`), OpenAI-compatible `response_format` (`json_schema`, `strict: true`), bounded 3-attempt validation-error repair loop, explicit detection and logging of silent type coercions (`"5"` vs `5`, `3.0` vs `3`, `true` vs `1`, etc.), 100-input fuzz benchmark comparing before-repair vs after-repair rates, and agent-loop integration.
  - **Topic 10 — Ordered Validation Gateway (`backend/app/validation/`):** Composable 8-stage validator chain returning `(ok, safe_reason)` in fixed order (stops on first failure, records remaining as `skipped`), 4 domain business rules, secret/PII safety filter with recursive redaction, final egress policy boundary, disk + database quarantine isolation, 100-run deterministic metrics exported as JSON, and bounded triage agent loop.
  - **Full-Stack Web UI (`frontend/`):** React 18 + TypeScript + Vite SPA with 5 tabs (`Submit / Validate`, `Strict JSON`, `Quarantine`, `Metrics`, `Trace Detail`), dark monospace JSON editor, live byte-budget meter, inline pass-rate progress bars, and redacted payload/trace inspection.
  - **Packaging, CI/CD & Hosting:** 3-stage non-root `Dockerfile`, 5-job GitHub Actions workflow (`.github/workflows/ci-cd.yml`), and Vercel Services deployment (`vercel.json`) hosting Vite frontend + FastAPI backend in one project.

### 1.2 Scope and Key Assumptions
- **In scope:** Both **Topic 9 (Create and Validate JSON Outputs)** and **Topic 10 (Implement Validation in Code)**, plus shared guardrails, persistence, React UI, Docker containerization, GitHub Actions CI/CD, and Vercel production deployment.
- **Explicitly out of scope (Not Implemented):** OpenAI tool/function calling (`tools`, `tool_calls`, parallel tool execution, `role: "tool"` message pairing), production OAuth2/OIDC RBAC, external DLP classifiers, and live paid LLM invocations in offline automated tests.
- **Key assumptions:**
  - Offline verification and benchmarks use explicitly labeled deterministic fixture callers (`is_fixture=True`) rather than paid external LLM API keys.
  - Local SQLite (`sqlite:///./validation_gateway.db`, or `sqlite:////tmp/validation_gateway.db` on Vercel) is the default database; PostgreSQL is supported via `DATABASE_URL`.
  - Token budgeting uses the explicitly labeled heuristic `estimated_chars_div_4` rather than a model-specific tokenizer.
  - `X-Quarantine-Token` provides local demonstration isolation only, not enterprise RBAC.

---

## 2. Requirements and Acceptance Criteria

### 2.1 Topic 9 — Create and Validate JSON Outputs

| Requirement | Implementation Location | Evidence | Status |
| :--- | :--- | :--- | :--- |
| **Task 1 — Schema first** (Pydantic single source of truth; JSON Schema derived) | `backend/app/structured/schemas.py` (`StrictIncidentReport`, `build_strict_json_schema()`) | `backend/scripts/run_topic9_task1_schema.py`; `artifacts/topic9_evidence_outputs.txt`; `test_task1_schema_first_derives_strict_json_schema`, `test_task1_schema_rejects_extra_fields_missing_fields_and_bounds` | **Implemented & verified** |
| **Task 2 — Structured output** (`response_format` `json_schema`, `strict: true`) | `backend/app/structured/schemas.py` (`build_response_format()`), `backend/app/providers/openai_compat.py` | `backend/scripts/run_topic9_task2_structured.py`; `artifacts/topic9_evidence_outputs.txt`; `GET /api/structured/schema`; `test_task2_structured_output_response_format_strict_true`, `test_task2_openai_provider_requires_api_key` | **Implemented & verified (offline payload; live API key unconfigured)** |
| **Task 3 — Repair loop** (feed error back, retry up to 3 times) | `backend/app/structured/repair.py` (`extract_with_repair()`) | `backend/scripts/run_topic9_task3_repair.py`; `artifacts/topic9_evidence_outputs.txt`; `test_task3_repair_loop_feeds_error_back_and_recovers`, `test_task3_repair_loop_exhausts_3_attempts_and_quarantines` | **Implemented & verified** |
| **Task 4 — Type coercion** (reject `"5"` vs `5`, log them) | `backend/app/structured/coercion.py` (`detect_coercions()`, `validate_strict_no_coercion()`) | `backend/scripts/run_topic9_task4_coercion.py`; `artifacts/topic9_evidence_outputs.txt`; `POST /api/structured/validate`; `test_task4_rejects_and_logs_silent_type_coercions`, `test_task4_rejects_non_finite_json_constants_and_malformed_inputs`, `test_task4_redacts_secret_inside_coerced_integer_field` | **Implemented & verified** |
| **Task 5 — Fuzz test** (100 noisy inputs; before vs after repair) | `backend/app/structured/fuzz.py` (`build_fuzz_100_dataset()`, `run_fuzz_benchmark_100()`) | `backend/scripts/run_topic9_task5_fuzz.py`; `artifacts/topic9_fuzz_100_runs.json`; `test_task5_fuzz_100_improves_rate_and_never_returns_unvalidated` | **Implemented & verified** |
| **Stretch Task** (wire into agent loop, show behavior change) | `backend/app/structured/repair.py` (`run_structured_agent_loop()`) | `backend/scripts/run_topic9_stretch_agent.py`; `artifacts/topic9_evidence_outputs.txt`; `test_stretch_structured_agent_loop_trace_shows_behavior_change` | **Implemented & verified (fixture caller)** |

### 2.2 Topic 10 — Implement Validation in Code

| Requirement | Implementation Location | Evidence | Status |
| :--- | :--- | :--- | :--- |
| **Task 1 — Validator chain** (composable `(ok, reason)`, fixed order) | `backend/app/validation/chain.py`, `backend/app/validation/schema_validator.py`, `backend/app/validation/types.py` | `backend/scripts/run_task1_chain.py`; `artifacts/evidence_outputs.txt`; `test_chain_passes_valid_incident_in_fixed_order`, `test_chain_stops_at_first_failure_and_marks_remaining_skipped`, `test_task1_custom_composable_chain_order_is_respected` | **Implemented & verified** |
| **Task 2 — Business rules** (ranges, referential, forbidden values) | `backend/app/validation/business_rules.py` (4 domain rules) | `backend/scripts/run_task2_rules.py`; `artifacts/evidence_outputs.txt`; `test_business_rule_*`, `test_task2_business_rules_edge_cases_and_unhashable_assignee` | **Implemented & verified** |
| **Task 3 — Safety filter** (PII/secret block + redacted log) | `backend/app/validation/safety_filter.py`, `backend/app/validation/egress_gate.py` | `backend/scripts/run_task3_safety.py`; `artifacts/evidence_outputs.txt`; `test_safety_*`, `test_task3_safety_filter_pass_cases_and_case_insensitive_egress_block` | **Implemented & verified** |
| **Task 4 — Quarantine** (written to `quarantine/` with failing rule, never returned) | `backend/app/validation/quarantine_fs.py`, `backend/app/services/gateway_service.py`, `backend/app/db/repository.py` | `backend/scripts/run_task4_quarantine.py`; `quarantine/q-ab52c47548f9_safety_no_secrets.json`; `test_quarantine_persists_redacted_file_and_blocks_egress`, `test_task4_quarantine_retention_purge_removes_only_expired`, `test_api_health_and_validation_pass_and_fail_flow` | **Implemented & verified** |
| **Task 5 — Metrics** (pass rate per validator over 100 runs as JSON) | `backend/app/services/metrics_service.py` | `backend/scripts/run_task5_metrics.py`; `artifacts/metrics_100_runs.json`; `test_metrics_100_runs_and_json_export`, `test_task5_metrics_handles_empty_runs_and_skipped_denominator_correctly` | **Implemented & verified** |
| **Stretch Task** (wire into agent loop, show behavior change) | `backend/app/agent/incident_agent.py` | `backend/scripts/run_stretch_agent.py`; `artifacts/evidence_outputs.txt`; `test_stretch_agent_loop_revises_after_quarantine` | **Implemented & verified (fixture caller)** |

### 2.3 Guardrails & Cross-Cutting Template Items

| Item | Implementation Location | Evidence | Status |
| :--- | :--- | :--- | :--- |
| Step limit | `backend/app/validation/guardrails.py` (`StepLimiter`) | `test_guardrail_step_limit`, `test_task3_repair_loop_exhausts_3_attempts_and_quarantines` | **Implemented & verified** |
| Timeout | `backend/app/validation/guardrails.py` (`run_with_timeout`) | `test_guardrail_timeout_fires_gracefully`, `test_guardrails_timeout_and_retry_backoff_in_extract_with_repair` | **Implemented & verified** |
| Retry / exponential backoff | `backend/app/validation/guardrails.py` (`execute_with_retry`) | `test_guardrail_retry_recovers_transient_error`, `test_guardrails_timeout_and_retry_backoff_in_extract_with_repair` | **Implemented & verified** |
| Token / byte budget | `backend/app/validation/guardrails.py` (`check_input_budget`) | `test_guardrail_budget_rejection`, `test_guardrails_budget_rejection_in_extract_with_repair`, `test_api_structured_schema_and_validate_endpoints` | **Implemented & verified** |
| Final-output validation & no unvalidated egress | `chain.py`, `egress_gate.py`, `repair.py`, `gateway_service.py` | `validated_output=None` on every failure; `unvalidated_returned_count: 0` in fuzz test | **Implemented & verified** |
| Secret hygiene | `config.py`, `safety_filter.py` (`redact_value`) | `git grep` scan (`0` real keys; only fake fixtures) | **Implemented & verified** |
| Structured traces | `backend/app/logging_utils.py`, `trace_events` DB table | `artifacts/evidence_outputs.txt`, `artifacts/topic9_evidence_outputs.txt`, UI `Trace Detail` tab | **Implemented & verified** |
| **Function calling** (`tools`, `tool_calls`, parallel tool dispatch, `role: "tool"` messages) | *None* | Not part of Topic 9 or Topic 10 briefs | **Not implemented / Out of scope** |
| Loom / YouTube demo video | External | Not found in repository | **Pending (external)** |

---

## 3. Planning and Design

### 3.1 Implementation Plan & Major Decisions
1. **Start with a decoupled validation core:** Keep `backend/app/validation/` and `backend/app/structured/` free of HTTP and database imports so CLI scripts, unit tests, FastAPI routes, and agent loops share the exact same logic.
2. **Preserve Topic 10 while fulfilling Topic 9 cleanly:** The starter repository implemented Topic 10 (`IncidentReport`, 8-stage chain, quarantine, 100-run metrics). Rather than replacing it, Topic 9 was added as a dedicated cohesive package (`backend/app/structured/`) with strict Pydantic v2 models (`StrictIncidentReport`), strict JSON Schema derivation, coercion rejection logging, bounded repair loop, 100-input fuzz harness, and dedicated `/api/structured/*` endpoints + UI tab.
3. **Fail closed & never leak secrets:** Validation errors are never retried by transport retry logic (`execute_with_retry` only retries `TransientProviderError` and `ProviderTimeoutError`). All quarantine writes, logs, and repair-loop feedback pass through `redact_value()`.
4. **Dual deployment modes:**
   - **Single-container Docker:** 3-stage build (`node:22-alpine` → `python:3.12-slim` venv → non-root runtime serving built SPA from `/app/static`).
   - **Vercel Services:** `vercel.json` splits `frontend` (Vite) and `backend` (`app.main:app`) inside one project, with `/tmp/*` writable defaults when `VERCEL` env var is present.
5. **Known constraints evidenced in the codebase:**
   - Docker Desktop / WSL relay occupied IPv6 `::1:8000` and `::1:8001` on the local dev host, so the local unified server was run on free port `8085` with same-origin API requests (`API_BASE = ""` in production Vite builds).
   - Docker Engine pipe access was denied inside the local command sandbox; Docker builds and container smoke tests were therefore executed in GitHub Actions instead.
   - Vercel serverless `/tmp` storage is ephemeral per function instance unless `DATABASE_URL` points to managed PostgreSQL.

### 3.2 System Architecture Diagram (Derived from Repository)

```mermaid
flowchart LR
    U["React + TypeScript SPA (frontend/src)"] -->|"Same-origin HTTP/HTTPS /api/*"| API["FastAPI App (backend/app/main.py)"]
    API --> MW["X-Correlation-ID & Safe Exception Handler"]
    MW --> R["API Routes (backend/app/api/routes.py)"]

    R -->|"/api/validations"| GW["ValidationGatewayService"]
    GW --> G["Guardrails: StepLimiter, Budget, Timeout, Retry"]
    G --> P["Provider Adapter (Fixture or OpenAICompat)"]
    P --> VC["8-Stage Ordered Validator Chain"]
    VC -->|"pass"| EB["EgressServiceBoundary"]
    VC -->|"first fail"| Q["Quarantine FS + DB (Redacted)"]

    R -->|"/api/structured/*"| ST["Strict Schema & Coercion Guard"]
    ST -->|"fail"| Q
    ST -->|"pass + secret OK"| OK["Validated Strict Output"]

    EB --> DB[("SQLite / PostgreSQL (SQLAlchemy 2.0 + Alembic)")]
    Q --> DB
    GW --> LOG["Structured JSON Trace Logger (logging_utils.py)"]
    LOG --> DB
```

### 3.3 Workflow Diagram (Topic 9 Repair Loop & Topic 10 Chain)

```mermaid
flowchart TD
    A["Input: JSON candidate or prompt"] --> B["check_input_budget (bytes + est. tokens)"]
    B -->|"exceeded"| X1["Reject: budget_exceeded (validated_output=null)"]
    B -->|"ok"| C{"Mode?"}
    C -->|"Topic 10 Chain"| D["Optional Provider w/ timeout + backoff retry"]
    D --> E["8 Ordered Validators (stop on first failure)"]
    E -->|"all pass"| F["EgressServiceBoundary + Persist + Return output"]
    E -->|"any fail"| G["Mark rest skipped + Redact + Quarantine DB & disk"]

    C -->|"Topic 9 Repair"| H["build_response_format (json_schema, strict: true)"]
    H --> I["StepLimiter (max 3 attempts) -> model call w/ timeout/retry"]
    I --> J["validate_strict_no_coercion + safety_no_secrets"]
    J -->|"pass"| K["Return RepairResult(succeeded=True, validated_output)"]
    J -->|"fail, attempts < 3"| L["Redact output + append error feedback to messages"]
    L --> I
    J -->|"fail, exhausted / secret"| M["Write redacted quarantine JSON (validated_output=null)"]
```

---

## 4. Application Architecture

### 4.1 Layer Responsibilities & Real Repository Paths

| Layer | Path | Responsibility |
| :--- | :--- | :--- |
| **Frontend SPA** | `frontend/src/App.tsx`, `frontend/src/pages/*.tsx`, `frontend/src/styles.css` | 5-tab UI (`Submit / Validate`, `Strict JSON`, `Quarantine`, `Metrics`, `Trace Detail`) |
| **Frontend API Client** | `frontend/src/api/client.ts`, `frontend/src/types/gateway.ts` | Typed `fetch` wrapper, 16 KB pre-submit guard, same-origin `""` base in `PROD` builds |
| **Backend Entrypoint** | `backend/app/main.py` | FastAPI factory, CORS, `X-Correlation-ID`, safe 500 handler, conditional SPA static serving (with path-traversal guard), `engine.dispose()` shutdown |
| **API Layer** | `backend/app/api/routes.py`, `backend/app/api/schemas.py` | HTTP handlers and Pydantic request/response contracts |
| **Topic 9 Structured Outputs** | `backend/app/structured/{schemas,coercion,repair,fuzz}.py` | Strict Pydantic schema, JSON Schema builder, coercion rejection/logging, 3-attempt repair loop, 100-input fuzz test, structured agent loop |
| **Topic 10 Validation Core** | `backend/app/validation/{types,schema_validator,business_rules,safety_filter,egress_gate,chain,guardrails,quarantine_fs}.py` | Decoupled 8-stage chain, business rules, secret/PII redaction, egress boundary, guardrails, disk quarantine & TTL purge |
| **Agent Integrations** | `backend/app/agent/incident_agent.py`, `backend/app/structured/repair.py` | Bounded loops proving validation feedback changes agent behavior |
| **Providers** | `backend/app/providers/{base,fixture,openai_compat}.py` | `ModelProvider` protocol, labeled local fixture, OpenAI-compatible HTTP adapter with `strict: true` `json_schema` |
| **Services** | `backend/app/services/{gateway_service,metrics_service}.py` | End-to-end orchestration, `InMemoryGatewayRepository`, 100-run benchmark & percentile latency calculation |
| **Database & Migrations** | `backend/app/db/{models,repository,session}.py`, `backend/alembic/versions/0001_initial_schema.py` | SQLAlchemy 2.0 ORM, repository CRUD, `SELECT 1` health check, Alembic schema migration |
| **Configuration & Logging** | `backend/app/config.py`, `backend/app/logging_utils.py` | Env-only frozen `Settings` (with Vercel `/tmp` defaults) and redacted JSON trace emitter |
| **Packaging & CI/CD** | `Dockerfile`, `.dockerignore`, `vercel.json`, `.vercelignore`, `.github/workflows/ci-cd.yml` | Multi-stage container, Vercel Services config, 5-job GitHub Actions pipeline |

### 4.2 End-to-End Request & Data Flow
1. User enters candidate JSON (or selects a sample preset) in `SubmitPage.tsx` or `StructuredPage.tsx`; client computes UTF-8 byte length and blocks payloads exceeding `16384` bytes.
2. Request hits FastAPI through `correlation_id_middleware` (preserves incoming `X-Correlation-ID` or generates `corr-<hex12>`) and returns the header on every response.
3. For `/api/validations`, `ValidationGatewayService.process()` runs `StepLimiter`, `check_input_budget()`, optional `execute_with_retry()` provider call, and the 8-stage `ValidationChain`. Passing payloads clear `EgressServiceBoundary` and persist to `validation_runs`, `validator_outcomes`, and `trace_events`. Failing payloads redact via `redact_value()`, write to `quarantine/` and `quarantine_records`, and return `validated_output: null`.
4. For `/api/structured/validate`, the handler runs `check_input_budget()`, `validate_strict_no_coercion()` (against `StrictIncidentReport` with `strict=True`), and `safety_no_secrets()`. Failures write redacted quarantine JSON files and return `coercion_violations` plus `quarantine_id` (`validated_output: null`).
5. Frontend updates status badge, validator/coercion tables, redacted JSON blocks, and allows one-click navigation to `Trace Detail` via `run_id`.

---

## 5. Data Model and API

### 5.1 Database Schema (`backend/app/db/models.py` & `0001_initial_schema.py`)

| Table | Primary Key | Key Columns & Relationships |
| :--- | :--- | :--- |
| `validation_runs` | `run_id` (`String(64)`) | `correlation_id`, `status`, `source_mode`, `egress_allowed`, `failing_rule_id`, `safe_reason`, `error_category`, `quarantine_id`, `validated_output_json`, `egress_receipt_json`, `total_duration_ms`, `created_at`. One-to-many with `validator_outcomes` (`cascade="all, delete-orphan"`). |
| `validator_outcomes` | `id` (`Integer`, auto) | `run_id` (`FK -> validation_runs.run_id`, `ON DELETE CASCADE`), `rule_id`, `stage`, `status` (`pass`/`fail`/`skipped`), `ok`, `safe_reason`, `duration_ms`. |
| `quarantine_records` | `quarantine_id` (`String(64)`) | `run_id`, `correlation_id`, `failing_rule_id`, `safe_reason`, `redacted_payload_json`, `quarantine_file`, `created_at`, `expires_at`. |
| `trace_events` | `id` (`Integer`, auto) | `correlation_id`, `run_id` (nullable), `stage`, `provider_label`, `attempt`, `duration_ms`, `outcome`, `error_category`, `details_json`, `created_at`. |
| `metric_snapshots` | `id` (`Integer`, auto) | `dataset_label`, `snapshot_json`, `created_at`. |

**Validation & Migrations:** Alembic revision `0001_initial_schema` creates all 5 tables. `backend/alembic/env.py` overrides `sqlalchemy.url` whenever `DATABASE_URL` is set. On startup, FastAPI's `lifespan` also executes `Base.metadata.create_all(bind=engine)` (`init_db()`), ensuring tables exist on ephemeral SQLite instances (e.g., Vercel `/tmp`).

### 5.2 Implemented HTTP Endpoints (`backend/app/api/routes.py`)

| Method | Route | Purpose | Request Shape | Response Shape | Error Responses |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | DB connectivity & provider mode check | None | `{status, database, provider_mode}` | Returns `status: "degraded"` if `SELECT 1` fails |
| `POST` | `/api/validations` | Topic 10 8-stage validation chain | `{candidate?, prompt?, use_fixture_provider?}` | `ValidationResponse` (`run_id`, `status`, `egress_allowed`, `validated_output \| null`, `outcomes[]`, `quarantine_id?`) | `400` if no candidate/provider/API key; `500` sanitized JSON |
| `GET` | `/api/validations/{run_id}` | Fetch persisted run + traces | Path param `run_id` | `ValidationDetailResponse` (adds `traces[]`) | `404` `Validation run not found` |
| `GET` | `/api/quarantine` | List redacted quarantine records | Query `limit` (`1..200`), `offset`, `failing_rule_id`; optional header `X-Quarantine-Token` | `{access_mode_notice, items[], limit, offset}` | `403` if token configured and missing/invalid |
| `GET` | `/api/quarantine/{quarantine_id}` | Fetch single redacted quarantine item | Path `quarantine_id`; optional `X-Quarantine-Token` | `QuarantineRecordResponse` | `403` invalid token; `404` not found |
| `GET` | `/api/metrics` | Live + latest 100-run benchmark metrics | None | `{live, latest_benchmark_100}` | `500` sanitized JSON |
| `POST` | `/api/metrics/run` | Execute 100-run benchmark & export JSON | None | `{artifact_path, metrics}` | `500` sanitized JSON |
| `GET` | `/api/structured/schema` | Return Pydantic-derived strict `response_format` | None | `{type: "json_schema", json_schema: {name, strict: true, schema}}` | `500` sanitized JSON |
| `POST` | `/api/structured/validate` | Topic 9 strict validator (no silent coercions) | `{candidate}` (JSON string or dict) | `{correlation_id, status, strict_schema, validated_output \| null, coercion_violations[], safe_reason, quarantine_id}` | `400` missing `candidate`; `500` sanitized JSON |
| `GET` | `/{full_path:path}` | Conditional SPA static serving (`STATIC_DIR` set) | Path | Static asset or `index.html` | `404` for unknown `/api` or `/api/*` |

---

## 6. Function Calling Implementation (Honest Scope Clarification)

**OpenAI tool/function calling is NOT implemented in this repository.** Specifically, the codebase does **not** define:
- `tools` / `tool_choice` parameters or function-tool definitions
- `tool_calls` arrays or parallel multi-tool dispatch
- `role: "assistant"` tool-call messages paired with `role: "tool"` result messages
- Unknown-tool dispatch registries or per-tool exception wrappers

This aligns with the actual assessment requirements in scope: **Topic 9 (Create and Validate JSON Outputs)** and **Topic 10 (Implement Validation in Code)**, which center on `response_format: json_schema` with `strict: true`, strict coercion rejection, schema repair loops, and ordered validation chains.

### Analogous Mechanisms Implemented Instead

| Concept | Actual Implementation in This Repo |
| :--- | :--- |
| Strict JSON Schema | `StrictIncidentReport` (`strict=True`, `extra="forbid"`) → `build_strict_json_schema()` sets `additionalProperties: false` and lists all 7 fields (`id`, `title`, `description`, `severity` `1..5`, `status` enum, `reporter_email`, `assignee_id` nullable) in `required`. |
| Conversation Feedback Loop | `extract_with_repair()` appends `{"role": "assistant", "content": str(redact_value(raw_output))[:1000]}` and `{"role": "user", "content": "Invalid: <error_summary>. Return valid JSON only..."}` up to `max_attempts=3`. |
| Ordered Dispatch | `ValidationChain` executes 8 composable `(ok, safe_reason)` callables sequentially (`DEFAULT_VALIDATOR_ORDER`), short-circuiting on the first failure and marking remaining checks `skipped`. |
| Malformed Arguments / Validation Failures | `parse_candidate()`, `validate_strict_no_coercion()`, and Pydantic `ValidationError` capture malformed JSON, `NaN`/`Infinity`, non-object roots, blank strings, extra keys, missing fields, and silent coercions without raising uncaught errors. |
| Unsafe Dispatch & Traceback Prevention | `EgressServiceBoundary.dispatch()` re-validates defense-in-depth and raises `EgressBlockedError` if unvalidated/unsafe. Global FastAPI exception handler returns sanitized JSON with `correlation_id` and never leaks stack traces. |

---

## 7. Reliability, Security, and Observability

### 7.1 Implemented Guardrails

| Control | Implementation | Defaults / Observed Behavior |
| :--- | :--- | :--- |
| **Step / loop limit** | `StepLimiter` (`guardrails.py`) | `max_workflow_steps=5`, `max_attempts=3` (repair loop), `max_agent_steps=4` (Topic 10 agent). Emits `step_limit_exceeded` trace event. |
| **Per-call timeout** | `run_with_timeout()` using `ThreadPoolExecutor` | `provider_timeout_seconds=5.0`. Raises `ProviderTimeoutError` (`error_category="provider_timeout"`). |
| **Retry / backoff** | `execute_with_retry()` | `max_provider_retries=3`, `base_delay=0.25s`, `max_delay=2.0s` + random jitter (`0–25%`). Retries **only** transient/timeout errors — never validation errors. |
| **Input budget** | `check_input_budget()` | `max_input_bytes=16384`, `max_estimated_tokens=2000` (`estimated_chars_div_4`). Enforced client-side and server-side on both `/api/validations` and `/api/structured/validate`. |
| **Output validation & quarantine** | `ValidationChain`, `EgressServiceBoundary`, `validate_strict_no_coercion()`, `write_quarantine_file()` | Returns `validated_output=None` on every failure; writes redacted JSON with `expires_at` (`14` days default). |
| **Secret handling & redaction** | Env-only `PROVIDER_API_KEY` & `QUARANTINE_ACCESS_TOKEN`; `redact_text()` / `redact_value()` | Redacts `openai_like_key`, `aws_access_key`, `github_token`, `bearer_token`, `private_key_block`, `inline_api_key`, emails, phones, SSNs. Coercion reason strings use `_safe_preview(val)`. |

### 7.2 Structured Trace Fields & Evidence Paths
Emitted by `emit_trace_event()` (`backend/app/logging_utils.py`) as single-line JSON with fields:
`timestamp`, `correlation_id`, `run_id`, `stage`, `provider_label`, `attempt`, `duration_ms`, `outcome`, `error_category`, `details` (recursively redacted).

- Sanitized Topic 10 traces & outputs: [artifacts/evidence_outputs.txt](../artifacts/evidence_outputs.txt)
- Sanitized Topic 9 traces & outputs: [artifacts/topic9_evidence_outputs.txt](../artifacts/topic9_evidence_outputs.txt)
- Sample redacted quarantine file: [quarantine/q-ab52c47548f9_safety_no_secrets.json](../quarantine/q-ab52c47548f9_safety_no_secrets.json)

### 7.3 Partially Implemented / Missing Guardrails
- **Redaction double-match quirk (observed in artifact):** In `quarantine/q-ab52c47548f9_safety_no_secrets.json`, `description` reads `"Saw [REDACTED_[REDACTED_SECRET:inline_api_key]] in CI stdout"` because `inline_api_key` matches the word `SECRET:` inserted by the earlier `aws_access_key` substitution. The secret itself is completely redacted, but placeholder nesting is imperfect.
- **No exact tokenizer:** Token budget uses `len(text) // 4` (explicitly labeled `estimated_chars_div_4`).
- **Regex-only DLP:** Novel/obfuscated secret formats or contextual PII can evade regex rules.
- **No output-side token cap:** Enforced on input only (plus strict schema constraints on output).
- **No production RBAC / rate limiting:** `/api/quarantine` uses optional `X-Quarantine-Token` only; no OAuth2/OIDC or API rate limiter.
- **No scheduled quarantine purge job:** `purge_expired_quarantine_files()` is implemented and tested but not wired to a cron/scheduler.

---

## 8. Frontend Experience

Implemented in `frontend/src/` using React 18, TypeScript 5.7, Vite 6, and a custom CSS design system (`frontend/src/styles.css` with `Inter` & `JetBrains Mono`, dark slate header, elevated white cards, dark IDE-style JSON editor/code blocks, semantic status pills/badges, responsive tables, and mobile breakpoints `<= 960px`).

| Tab | Component | User Flow & States |
| :--- | :--- | :--- |
| **Submit / Validate** | `SubmitPage.tsx` | Presets (Valid, Secret Leak, Rule Violation), dark JSON editor, live byte-budget meter (emerald → amber >75% → rose >100%), run via candidate JSON or local fixture provider, ordered 8-stage outcomes table, link to Trace Detail, empty/loading/error states. |
| **Strict JSON** | `StructuredPage.tsx` | Topic 9 validator with presets (Valid, `"5"`, `3.0`, `true`, Extra Key), coercion violations table, quarantine ID display, collapsible live `GET /api/structured/schema` JSON viewer. |
| **Quarantine** | `QuarantinePage.tsx` | Optional `X-Quarantine-Token` input, table of redacted failures with selected-row highlight, run-ID trace link, expiration timestamp, and redacted JSON inspector; empty/loading/error states. |
| **Metrics** | `MetricsPage.tsx` | One-click 100-case benchmark trigger, KPI accent cards (`Total Runs`, `Accepted`, `Rejected`, `Acceptance Rate`, `p95 Latency`), per-validator table with inline pass-rate progress bars. |
| **Trace Detail** | `TraceDetailPage.tsx` | `run_id` lookup, summary strip (`Status`, `Correlation ID`, `Source`), scrollable structured trace table with redacted JSON details. |

- **Screenshots:** No PNG/JPG UI screenshots are stored in the repository (omitted rather than fabricated).

---

## 9. Setup and Execution

### 9.1 Prerequisites
- Python `3.10+` (verified locally on `3.13.15` and in CI on `3.12`)
- Node.js `18+` (verified locally on `v24.13.0` and in CI on `22`)
- Docker (optional; used in `Dockerfile` and GitHub Actions)

### 9.2 Environment Variables (Names Only)
`APP_ENV`, `LOG_LEVEL`, `DATABASE_URL`, `PROVIDER_MODE`, `PROVIDER_API_BASE`, `PROVIDER_API_KEY`, `PROVIDER_MODEL`, `MAX_INPUT_BYTES`, `MAX_ESTIMATED_TOKENS`, `PROVIDER_TIMEOUT_SECONDS`, `MAX_PROVIDER_RETRIES`, `RETRY_BASE_DELAY_SECONDS`, `RETRY_MAX_DELAY_SECONDS`, `MAX_WORKFLOW_STEPS`, `QUARANTINE_DIR`, `QUARANTINE_RETENTION_DAYS`, `QUARANTINE_ACCESS_TOKEN`, `CORS_ORIGINS`, `STATIC_DIR`, `PORT`, `VITE_API_BASE_URL` (build-time).

### 9.3 Exact Supported Commands (from `validation-gateway/`)

```powershell
# Backend setup & migration
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1     # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head

# Frontend setup & production build
cd ..\frontend
npm install
npm run build

# Run unified full-stack server (port 8085 avoids local Docker/WSL port 8000 conflict)
cd ..\backend
$env:STATIC_DIR = "..\frontend\dist"
$env:QUARANTINE_DIR = "..\quarantine"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8085
```

- **Mocked / fixture mode (default):** Leave `PROVIDER_MODE=none` (user-supplied JSON) or set `PROVIDER_MODE=fixture` (or pass `"use_fixture_provider": true` in `POST /api/validations`).
- **Real OpenAI-compatible provider (supported, not run with live key during QA):** Set `PROVIDER_MODE=openai_compat`, `PROVIDER_API_KEY=<key>`, and optionally `PROVIDER_API_BASE` / `PROVIDER_MODEL`.
- **Docker:** `docker build -t validation-gateway:local .` and `docker run --rm -p 8000:8000 -e QUARANTINE_ACCESS_TOKEN=change-me validation-gateway:local`.
- **CLI demos (run from `backend/`):**
  - Topic 9: `run_topic9_task1_schema.py`, `run_topic9_task2_structured.py`, `run_topic9_task3_repair.py`, `run_topic9_task4_coercion.py`, `run_topic9_task5_fuzz.py`, `run_topic9_stretch_agent.py`.
  - Topic 10: `run_task1_chain.py`, `run_task2_rules.py`, `run_task3_safety.py`, `run_task4_quarantine.py`, `run_task5_metrics.py`, `run_guardrails_demo.py`, `run_stretch_agent.py`.

---

## 10. Testing and Verification

### 10.1 Automated Test Files (36 Tests Total)
- `backend/tests/test_core_validation.py` (15 tests): Topic 10 chain order & short-circuit, 4 business rules, secret/PII detection & redaction, quarantine persistence & `EgressBlockedError`, budget/step/retry/timeout guardrails, 100-run metrics export, Topic 10 agent loop.
- `backend/tests/test_topic10_edge_cases.py` (5 tests): custom composable chain order, unhashable `assignee_id` & boundary cases, safety pass cases + case/whitespace egress bypass block, quarantine TTL purge, empty-run metrics safety.
- `backend/tests/test_api_integration.py` (1 test): end-to-end FastAPI health, valid accept, trace detail, secret quarantine, `X-Quarantine-Token` `403`/`200`, benchmark endpoint.
- `backend/tests/test_topic9_structured.py` (15 tests): Pydantic strict schema & bounds, `response_format` `strict: true`, missing API key guard, repair loop recovery & 3-attempt exhaustion/quarantine, silent coercion rejection/logging, `NaN`/`Infinity` rejection, secret redaction inside coerced integer field, 100-input fuzz test, budget/timeout/retry/secret guardrails, structured agent loop trace, `/api/structured/*` API tests.

> **Coverage note:** No parallel tool-call, unknown-tool, or tool-exception tests exist because OpenAI tool/function calling is not implemented in this repository.

### 10.2 Observed Automated Commands & Results

| Command | Observed Result |
| :--- | :--- |
| `ruff check app tests scripts` | Exit `0` — `All checks passed!` |
| `mypy --explicit-package-bases --ignore-missing-imports app` | Exit `0` — `Success: no issues found in 28 source files` |
| `python -m alembic upgrade head` / `current` | Exit `0` — `0001_initial_schema (head)` |
| `python -m pytest -v tests/` | Exit `0` — **`36 passed, 1 warning in 5.97s`** (warning is upstream `starlette/testclient.py` AnyIO `BlockingPortal` deprecation) |
| `npm --prefix validation-gateway\frontend run build` | Exit `0` — `tsc --noEmit && vite build` (`dist/index.html` `0.76 kB`, CSS `14.25 kB`, JS `165.19 kB`, `1.79s`) |
| All 6 Topic 9 scripts + all 7 Topic 10 scripts | Exit `0` across all 13 scripts |
| `git grep` secret scan | `0` real keys (all matches are synthetic `FAKE`/`DEMO`/`AKIAIOSFODNN7EXAMPLE` test fixtures) |

### 10.3 Separate Manual / Live Checks
- **Local server (`http://localhost:8085`):** `GET /` `200`, `GET /api/health` `200` (`status: ok`, `database: connected`), `GET /api/structured/schema` `200` (`strict: true`), `POST /api/structured/validate` (`"severity": "5"`) `200` (`status=rejected`, `coercions=1`, `quarantine=q-struct-54593ecbea`).
- **Vercel production (`https://validation-gateway-eight.vercel.app`, `dpl_5ELfujdGUu3Ya19TYUt59FzkYuH8`):** `GET /` `200` (`761B`), `GET /api/health` `200`, `GET /api/structured/schema` `200` (`strict: true`), `POST /api/validations` `200` (`status=accepted`, `run_id=run-6e1a8c4c6fb2`), `POST /api/structured/validate` (`"severity": "5"`) `200` (`status=rejected`, `coercions=1`, `quarantine=q-struct-4310e3a64a`), `POST /api/metrics/run` `200` (`total_runs=100`, `path=/tmp/artifacts/metrics_100_runs.json`).
- **GitHub Actions CI/CD:** 5 consecutive `success` runs on `main` (latest `52591751133` on `56b64e8`). Run `52590251363` explicitly observed all 5 jobs pass: `Backend` (`32s`), `Frontend` (`10s`), `Docker Build, Smoke Test, Scan & Publish` (`1m8s`), `Deploy to Staging` (`3s`), `Deploy to Production` (`4s`).
- **Not run / skipped:** Live paid OpenAI API calls (no key configured), local `docker build` (sandbox blocked Docker Engine pipe — executed in CI instead), and live external deploy webhooks (optional `STAGING_DEPLOY_WEBHOOK` / `PRODUCTION_DEPLOY_WEBHOOK` not set).

---

## 11. Results and Evidence

### 11.1 Topic 9 — 100-Input Fuzz Test (`artifacts/topic9_fuzz_100_runs.json`)
- **Dataset:** `topic9_fuzz_100_noisy_inputs` (`seed=42`, `max_repair_attempts=3`, `local_fuzz_repair_fixture (is_fixture=True)`)
- **Before repair:** `20 / 100` (**`20.0%`**) → **After repair:** `85 / 100` (**`85.0%`**) — **`+65.0` percentage points**
- **Quarantined:** `15` (`10` unrecoverable garbage + `5` secret leaks) · **Unvalidated outputs returned:** **`0`** · **Silent coercions detected:** `20`
- **Latency:** `p50 = 2.097 ms`, `p95 = 3.493 ms`, `mean = 2.244 ms`, `total = 263.309 ms`

### 11.2 Topic 10 — 100-Run Deterministic Benchmark (`artifacts/metrics_100_runs.json`)
- **Summary:** `100` runs (`55` accepted, `45` rejected, `0` infra errors, `55.0%` acceptance)
- **Latency:** `p50 = 0.857 ms`, `p95 = 1.061 ms`, `p99 = 1.387 ms`
- **Per-validator pass rate (of attempted):** `schema_and_types` `92.00%` (100 attempted), `rule_severity_range` `92.39%` (92), `rule_status_policy` `91.76%` (85), `rule_assignee_exists` `92.31%` (78), `rule_reporter_email_valid` `93.06%` (72), `safety_no_secrets` `91.04%` (67), `safety_no_pii_egress` `93.44%` (61), `egress_policy_gate` `96.49%` (57).
- **Measurements not collected:** Live LLM token cost, real-provider network latency, and multi-user concurrency load tests were not collected.

---

## 12. Limitations and Improvements

1. **Nested redaction placeholder in `redact_text()`** (observed in `q-ab52c47548f9_safety_no_secrets.json`): fix `inline_api_key` regex or run it before substituting `[REDACTED_SECRET:...]` placeholders.
2. **Ephemeral `/tmp` storage on Vercel:** attach managed PostgreSQL (e.g., Neon Postgres) via `DATABASE_URL` and object storage for durable quarantine retention.
3. **No live LLM evaluation trace yet:** execute `OpenAICompatProvider` with a real env-supplied key to record live latency, token usage, and repair rates (separate from fixture results).
4. **Auth & DLP hardening:** replace optional `X-Quarantine-Token` with OAuth2/OIDC RBAC, add API rate limiting, and schedule `purge_expired_quarantine_files()`.
5. **Exact tokenizer & frontend tests:** swap `chars / 4` estimate for `tiktoken` (when exact billing counts matter) and add Vitest/Playwright UI tests.
6. **GitHub Actions Node 20 deprecation warnings:** upgrade `actions/checkout`, `actions/setup-*`, `actions/upload-artifact`, and Docker actions to Node 24-native major releases when ready.
7. **Deployment webhooks:** configure `STAGING_DEPLOY_WEBHOOK` / `STAGING_URL` and `PRODUCTION_DEPLOY_WEBHOOK` / `PRODUCTION_URL` (plus optional required reviewers) in GitHub Environment settings for external cloud deploys beyond Vercel Git integration.

---

## 13. Reflection

Building and auditing the Full Stack Validation Gateway reinforced a practical principle of AI engineering: reliability comes from deterministic boundaries outside the model, not from trusting prompts alone. Starting from an existing Topic 10 codebase taught me to audit requirements line by line rather than assuming parity—comparing the repository against Topic 9 quickly exposed real gaps, including the use of `json_object` instead of `json_schema` with `strict: true`, missing coercion telemetry, and the absence of a bounded validation-error repair loop and fuzz harness.

A key design decision was keeping `backend/app/validation/` and `backend/app/structured/` decoupled from FastAPI and SQLAlchemy. That single choice let the same validators, redaction logic, and guardrails power CLI evidence scripts, 36 automated tests, both REST endpoints, the React UI, Docker, and Vercel Services without drift. Equally valuable was running every check against real tooling instead of trusting syntax alone: `mypy` caught a `write_quarantine_file()` call-signature mismatch immediately, `tsc` exposed an implicit walk into parent `node_modules/@types`, GitHub Actions caught both an invalid `trivy-action` tag and an `env.*` context error inside job-level `env:`, and a strict security review caught raw `{val!r}` interpolation inside integer coercion error strings.

Testing also showed the importance of distinguishing fixture benchmarks from live model evidence. The deterministic 100-run validation suite and 100-input fuzz test prove the mechanics—especially that 15 unrecoverable or secret-leaking inputs stayed quarantined with zero unvalidated outputs returned—while remaining transparent that real LLM latency and cost were not measured. Looking ahead, the highest-value improvements are eliminating the nested placeholder match in `redact_text()`, replacing ephemeral Vercel `/tmp` SQLite with managed PostgreSQL, adding OAuth2/OIDC RBAC around quarantine endpoints, and running a small live-provider evaluation once API credentials are supplied.

---

## 14. Submission Checklist

- [x] Source code in single repository (`backend/`, `frontend/`, `Dockerfile`, `vercel.json`, `.github/workflows/ci-cd.yml`)
- [x] Pinned dependencies (`backend/requirements.txt`, `frontend/package-lock.json`)
- [x] Automated tests passing (`36 / 36` pytest, `ruff` & `mypy` clean, `tsc --noEmit && vite build` clean)
- [x] Sanitized traces & artifacts (`artifacts/evidence_outputs.txt`, `artifacts/topic9_evidence_outputs.txt`, `artifacts/metrics_100_runs.json`, `artifacts/topic9_fuzz_100_runs.json`, `quarantine/q-ab52c47548f9_safety_no_secrets.json`)
- [x] Complete documentation suite (`docs/`) and `README.md`
- [x] Public GitHub repository pushed & CI/CD green (`https://github.com/pavan2002-veeraveni/validation-gateway`, `5/5` jobs passing)
- [x] Live deployed web app verified (`https://validation-gateway-eight.vercel.app`)
- [ ] Live paid OpenAI-compatible provider run (`PROVIDER_API_KEY` not configured — optional/external)
- [ ] External Loom / YouTube demo recording (pending — not present in repo)
- [ ] Repository UI screenshots (not captured/stored in repo)

---

## Assessor-Facing Summary

- **What works:** Both **Topic 9** (strict Pydantic schema derivation, `response_format: json_schema` `strict: true`, 3-attempt repair loop, strict coercion rejection & logging, 100-input fuzz test, agent loop) and **Topic 10** (8-stage ordered validator chain, 4 hardened domain rules, secret/PII filter & redaction, disk/DB quarantine + TTL purge, 100-run metrics, agent loop), served through a polished 5-tab React SPA, Docker image, 5-job GitHub Actions pipeline, and live Vercel Services deployment.
- **What was verified:** `ruff` (`0` errors), `mypy` (`0` errors across `28` files), Alembic `0001_initial_schema (head)`, `pytest` (`36/36 passed`), all `13` CLI scripts, frontend build, live local (`localhost:8085`) and Vercel production (`validation-gateway-eight.vercel.app`) read/write smoke tests, secret scan (`0` real keys), and `5/5` green GitHub Actions CI/CD jobs.
- **What remains incomplete / out of scope:** OpenAI tool/function calling (not part of Topics 9 & 10), live paid LLM API traces, persistent cloud Postgres on Vercel, nested redaction regex cleanup, RBAC/rate-limiting, scheduled quarantine purges, UI screenshots, and an external demo video.
