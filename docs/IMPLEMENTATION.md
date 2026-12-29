# Implementation Guide

## 1. Topic 9 — Create and Validate JSON Outputs

Implemented in `backend/app/structured/` and integrated into `backend/app/providers/openai_compat.py` and `backend/app/api/routes.py`.

### 1.1 Task 1 — Schema First (`schemas.py`)
- **`StrictIncidentReport`** is the single source of truth (`ConfigDict(strict=True, extra="forbid")`):
  - `id: str` (`min_length=1`)
  - `title: str` (`min_length=1`)
  - `description: str` (`min_length=1`)
  - `severity: int` (`ge=1, le=5`)
  - `status: Literal["open", "investigating", "mitigated", "resolved", "closed"]`
  - `reporter_email: str` (`min_length=3`)
  - `assignee_id: str | None = None`
- **`build_strict_json_schema()`** derives JSON Schema dynamically via `model_cls.model_json_schema()`, then recursively sets `additionalProperties: false` and lists **every** property key in `required` (nullable fields remain `anyOf: [{"type": "string"}, {"type": "null"}]`).

### 1.2 Task 2 — Structured Output (`schemas.py`, `openai_compat.py`)
- **`build_response_format()`** emits:
  ```json
  {
    "type": "json_schema",
    "json_schema": {
      "name": "StrictIncidentReport",
      "strict": true,
      "schema": { "...derived from Pydantic..." }
    }
  }
  ```
- **`OpenAICompatProvider.build_request_body()`** enforces `temperature: 0` and defaults `response_format` to `build_response_format(StrictIncidentReport, strict=True)`.
- Credentials are read solely from `PROVIDER_API_KEY` (empty key raises `ValueError`).
- Exposed via `GET /api/structured/schema`.

### 1.3 Task 3 — Bounded Repair Loop (`repair.py`)
- **`extract_with_repair(text, caller=..., model_cls=StrictIncidentReport, max_attempts=3)`**:
  1. Checks hard byte and estimated token budget (`check_input_budget()`).
  2. Guards loop iterations with `StepLimiter(max_steps=3)`.
  3. Wraps each model call in `execute_with_retry()` (per-call timeout + capped exponential backoff + jitter).
  4. Validates raw output using `validate_strict_no_coercion()` + `safety_no_secrets()`.
  5. On validation/parse/coercion failure, appends the **redacted** previous assistant output and exact error message back to `messages`, requesting valid strict JSON only.
  6. If all attempts fail (or a secret leaks), writes a **redacted quarantine JSON file** via `write_quarantine_file()` and returns `RepairResult(succeeded=False, validated_output=None, quarantine_id=...)`. **Unvalidated output is never returned.**

### 1.4 Task 4 — Strict Type Coercion Rejection & Logging (`coercion.py`)
- **`detect_coercions()`** recursively inspects parsed JSON against the model's derived JSON Schema and catches silent coercions:
  - `str` → `int` (e.g., `"5"`)
  - `float` → `int` (e.g., `3.0`)
  - `bool` → `int` (e.g., `True` / `False`, checked before `int` because `bool` subclasses `int` in Python)
  - non-`str` → `str` (e.g., `401`)
  - non-`bool` → `bool`, non-`array` → `array`, scalar items inside typed arrays
  - `null` for non-nullable fields
- **`validate_strict_no_coercion()`** also rejects non-standard JSON constants (`NaN`, `Infinity`, `-Infinity`), non-object roots, blank strings, and emits structured JSON log lines with `stage="type_coercion_guard"` and `error_category="silent_type_coercion"`.
- Exposed via `POST /api/structured/validate` (with budget check, secret check, and quarantine persistence).

### 1.5 Task 5 — 100-Input Fuzz Test (`fuzz.py`)
- **`build_fuzz_100_dataset(seed=42)`** deterministically produces 100 noisy LLM-style payloads:
  - `20` clean valid JSON controls
  - `15` markdown-fenced (` ```json ... ``` `) or prose-wrapped JSON
  - `15` syntax noise (trailing commas, single quotes, truncated braces)
  - `20` silent type coercion traps (`"5"`, `3.0`, `true`, int `id`)
  - `15` schema violations (missing required field, extra rogue field, `severity: 0/99`)
  - `10` unrecoverable garbage payloads + `5` secret leaks (intentionally unhealable to prove quarantine)
- **`run_fuzz_benchmark_100()`** scores every input **before repair** (single-shot strict + secret check) vs. **after repair** (`extract_with_repair`, `max_attempts=3`), exporting `artifacts/topic9_fuzz_100_runs.json`.
- Offline repair adapter is explicitly labeled `local_fuzz_repair_fixture (is_fixture=True)`.

### 1.6 Stretch Task — Agent Loop Integration (`repair.py`)
- **`run_structured_agent_loop()`** wires `extract_with_repair()` into an agent decision trace showing `behavior_changed: true` when attempt 1 fails coercion (`"5"`) and attempt 2 revises to integer `5` before emitting the validated tool payload.

---

## 2. Topic 10 — Ordered Validation Gateway

Implemented in `backend/app/validation/` and orchestrated by `backend/app/services/gateway_service.py`:

1. `schema_and_types` — JSON object parsing, required fields, type checks, rejects `bool` for `severity`
2. `rule_severity_range` — integer `1..5`
3. `rule_status_policy` — allows `open`, `investigating`, `mitigated`, `resolved`, `closed`; rejects forbidden values (`deleted`, `bypassed`, `auto_closed`, `ignored`)
4. `rule_assignee_exists` — referential check against known user IDs (or `None`)
5. `rule_reporter_email_valid` — format check + forbidden domain blocking
6. `safety_no_secrets` — detects credential patterns (`sk-...`, `AKIA...`, `ghp_...`, Bearer tokens)
7. `safety_no_pii_egress` — detects phone numbers, SSNs, and personal emails in free text
8. `egress_policy_gate` — blocks severity-5 auto-closed egress as defense-in-depth

Chain stops on the **first failure** and explicitly records all subsequent validators as `status="skipped"`. Failed payloads are redacted and written to both `quarantine_records` DB table and `quarantine/*.json`.

---

## 3. Shared Guardrails (`backend/app/validation/guardrails.py`)

| Guardrail | Implementation | Default |
| :--- | :--- | :--- |
| Input byte & token budget | `check_input_budget()` (`estimated_chars_div_4`) | `16384` bytes / `2000` est. tokens |
| Step / loop limit | `StepLimiter.next_step()` | `5` workflow steps / `3` repair attempts |
| Per-call timeout | `run_with_timeout()` (`ThreadPoolExecutor` wall-clock timeout) | `5.0s` |
| Transient retry | `execute_with_retry()` (capped exponential backoff + jitter; never retries validation errors) | `3` attempts, `0.25s`–`2.0s` |
| Quarantine & no unvalidated egress | `write_quarantine_file()`, `redact_value()`, `validated_output=None` on failure | `14`-day retention (`expires_at`) |
| Secret hygiene | Env-only API keys (`config.py`), redacted logs & feedback | Verified via regex scan (`0` real keys) |

---

## 4. Frontend Design System (`frontend/src/`)

- **API client (`src/api/client.ts`)**: Uses `import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.PROD ? "" : "http://localhost:8000")`, ensuring production builds are strictly same-origin across Windows/macOS/Linux/Docker while preserving `localhost:8000` fallback in Vite dev mode. Enforces the 16 KB client-side byte limit before submission.
- **Enterprise CSS (`src/styles.css`)**: CSS custom property design system with dark navy-slate header, segmented translucent nav tabs, white elevated cards, dark monospace JSON editor/output blocks, semantic status pills/badges with indicator dots, live byte-budget meter, KPI cards with accent bars, inline pass-rate progress bars, scrollable responsive tables, and mobile breakpoints (`<= 960px`).
- **Typography (`index.html`)**: Loads `Inter` and `JetBrains Mono` with system-font fallbacks.

---

## 5. Docker & Unified CI/CD

### 5.1 Multi-Stage `Dockerfile`
1. `frontend-builder` (`node:22-alpine`): `npm ci` (fallback `npm install`) → `npm run build` (`VITE_API_BASE_URL=""`).
2. `backend-builder` (`python:3.12-slim`): installs `backend/requirements.txt` into `/opt/venv`.
3. `runtime` (`python:3.12-slim`): copies `/opt/venv`, backend code, Alembic files, scripts, and built SPA into `/app/static`; runs as non-root `appuser`; configures `/api/health` `HEALTHCHECK`; executes `python -m alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'`.

### 5.2 Unified GitHub Actions Workflow (`.github/workflows/ci-cd.yml`)
1. **`backend`**: Python `3.12`, `ruff check`, `mypy --explicit-package-bases --ignore-missing-imports app`, `alembic upgrade head`, `python -m pytest -v tests/`, Topic 10 100-run benchmark + artifact upload, Topic 9 100-input fuzz test (asserting `total_inputs == 100`, `unvalidated_returned_count == 0`, `after_repair_rate_pct > before_repair_rate_pct`) + artifact upload.
2. **`frontend`**: Node `22`, `npm ci`, `npm run typecheck`, `VITE_API_BASE_URL="" npm run build`, `frontend/dist` artifact upload.
3. **`docker-build-test-publish`**: Buildx build (`load: true`) → live container smoke tests (`/api/health`, SPA `/`, valid incident accept, secret leak reject + redaction, `403`/`200` `X-Quarantine-Token`, `/api/metrics/run`) → Trivy `v0.36.0` `HIGH,CRITICAL` scan → push immutable digest to `ghcr.io` on `main` pushes and `v*` tags.
4. **`deploy-staging`**: Deploys exact immutable image digest to GitHub Environment `staging` on `main` / `v*` / `workflow_dispatch`; triggers `STAGING_DEPLOY_WEBHOOK` and runs live health + strict-schema smoke checks when configured.
5. **`deploy-production`**: Runs automatically after `deploy-staging` on `main` / `v*` / `workflow_dispatch`, promoting the exact immutable digest to GitHub Environment `production` (supports optional required reviewers approval gate) with `PRODUCTION_DEPLOY_WEBHOOK` trigger and live health + strict-schema checks.
