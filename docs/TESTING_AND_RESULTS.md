# Testing Strategy, Verification & Benchmark Results

## 1. Overall Quality Gate Summary

| Check | Command | Result |
| :--- | :--- | :--- |
| Python Lint | `ruff check app tests scripts` | **Passed** (`All checks passed!`) |
| Python Static Typing | `mypy --explicit-package-bases --ignore-missing-imports app` | **Passed** (`0` issues across `28` source files) |
| Database Migration | `python -m alembic upgrade head` / `current` | **Passed** (`0001_initial_schema (head)`) |
| Automated Test Suite | `python -m pytest -v tests/` | **Passed** (**`36 passed`**, `1` upstream Starlette/AnyIO deprecation warning, `5.97s`) |
| Topic 9 CLI Scripts (6) | `run_topic9_*.py` | **Passed** (exit code `0`) |
| Frontend Typecheck & Build | `npm run typecheck && npm run build` | **Passed** (`840ms`; CSS `14.25 kB`, JS `158.44 kB`) |
| Live Full-Stack Probe | `http://localhost:8085` | **Passed** (`/` `200`, `/api/health` `200 ok`, `/api/structured/schema` `200 strict=True`, CSS/JS `200`) |
| GitHub Actions CI/CD | `.github/workflows/ci-cd.yml` (`52590251363`) | **Passed (5 / 5 jobs)** — backend, frontend, Docker build/smoke/Trivy/GHCR, `deploy-staging`, `deploy-production` |
| Secret Hygiene Audit | Regex scan across `backend/app`, `backend/scripts`, `frontend/src` | **Clean** (`0` real API keys; only synthetic `FAKE`/`DEMO`/`AKIAIOSFODNN7EXAMPLE` test fixtures) |
| Local `docker build` | GitHub Actions Buildx (`ubuntu-latest`) | **Passed in CI** (live container smoke test + Trivy `v0.36.0` + GHCR publish); local Docker Engine pipe restricted in sandbox |

---

## 2. Automated Test Inventory (36 Tests)

### 2.1 Topic 9 Suite (`backend/tests/test_topic9_structured.py` — 15 Tests)

| # | Test Function | Coverage | Result |
| :--- | :--- | :--- | :--- |
| 1 | `test_task1_schema_first_derives_strict_json_schema` | Pydantic → JSON Schema (`additionalProperties: false`, all fields required, `severity` `1..5`) | PASS |
| 2 | `test_task1_schema_rejects_extra_fields_missing_fields_and_bounds` | Rejects extra keys, missing required fields, `severity` `0`/`6`/`-1`, blank strings; accepts `1` & `5` | PASS |
| 3 | `test_task2_structured_output_response_format_strict_true` | Verifies `response_format.type == "json_schema"`, `strict: true`, `temperature: 0` | PASS |
| 4 | `test_task2_openai_provider_requires_api_key` | Raises `ValueError` when `PROVIDER_API_KEY` is missing | PASS |
| 5 | `test_task3_repair_loop_feeds_error_back_and_recovers` | Feeds malformed JSON & coercion errors back across attempts 1→2→3 and recovers | PASS |
| 6 | `test_task3_repair_loop_exhausts_3_attempts_and_quarantines` | Stops at `3` attempts, returns `validated_output=None`, writes quarantine file, logs `step_limit_guard` | PASS |
| 7 | `test_task4_rejects_and_logs_silent_type_coercions` | Rejects & emits structured logs for `"5"`, `3.0`, `True`, `False`, int `id`, `null` title | PASS |
| 8 | `test_task4_rejects_non_finite_json_constants_and_malformed_inputs` | Rejects `""`, `"   "`, `"[]"`, `"42"`, `"null"`, `NaN`, `Infinity` | PASS |
| 9 | `test_task4_redacts_secret_inside_coerced_integer_field` | Verifies secret stuffed into coerced string `severity` is redacted in `err_summary` and traces | PASS |
| 10 | `test_task5_fuzz_100_improves_rate_and_never_returns_unvalidated` | 100 noisy inputs; `after > before`, `0` unvalidated returned, `15` quarantined | PASS |
| 11 | `test_guardrails_budget_rejection_in_extract_with_repair` | Refuses `20,000`-byte input before any model call (`budget_exceeded`) | PASS |
| 12 | `test_guardrails_timeout_and_retry_backoff_in_extract_with_repair` | Verifies transient retry backoff recovery and wall-clock timeout handling | PASS |
| 13 | `test_guardrails_secret_leak_is_blocked_and_redacted_in_quarantine` | Blocks fake `sk-APIFAKE...` key, returns `None`, redacts inside quarantine file | PASS |
| 14 | `test_stretch_structured_agent_loop_trace_shows_behavior_change` | Confirms `behavior_changed=True` after coercion feedback on attempt 1 | PASS |
| 15 | `test_api_structured_schema_and_validate_endpoints` | E2E checks `GET /api/structured/schema` and `POST /api/structured/validate` (valid, coercion, budget) | PASS |

### 2.2 Topic 10 Core, Edge-Case & Integration Suite (`test_core_validation.py` + `test_topic10_edge_cases.py` + `test_api_integration.py` — 21 Tests)

| # | Test Function | Coverage | Result |
| :--- | :--- | :--- | :--- |
| 16 | `test_chain_passes_valid_incident_in_fixed_order` | All 8 validators run in exact order and pass | PASS |
| 17 | `test_chain_stops_at_first_failure_and_marks_remaining_skipped` | First failure halts chain; remaining marked `skipped` | PASS |
| 18 | `test_business_rule_severity_range` | Valid `5`, rejects `6` (`rule_severity_range`) and `True` (`schema_and_types`) | PASS |
| 19 | `test_business_rule_status_policy_and_forbidden_values` | Valid `mitigated`, rejects forbidden `bypassed` | PASS |
| 20 | `test_business_rule_assignee_referential_check` | Valid `None`, rejects unknown user `usr-unknown` | PASS |
| 21 | `test_business_rule_reporter_email_valid` | Rejects forbidden email domain `invalid.local` | PASS |
| 22 | `test_safety_blocks_secrets_and_redacts` | Secret detection + redaction | PASS |
| 23 | `test_safety_blocks_pii_in_free_text_and_redacts` | PII detection (phone/SSN/email) + redaction | PASS |
| 24 | `test_quarantine_persists_redacted_file_and_blocks_egress` | Disk quarantine file created, redacted, egress blocked | PASS |
| 25 | `test_guardrail_budget_rejection` | Hard byte/token cap enforcement | PASS |
| 26 | `test_guardrail_retry_recovers_transient_error` | Exponential backoff retry recovers transient error | PASS |
| 27 | `test_guardrail_step_limit` | `StepLimiter` stops runaway loops | PASS |
| 28 | `test_guardrail_timeout_fires_gracefully` | Per-call timeout fires without hanging | PASS |
| 29 | `test_metrics_100_runs_and_json_export` | Topic 10 100-run benchmark JSON export | PASS |
| 30 | `test_stretch_agent_loop_revises_after_quarantine` | Topic 10 bounded triage agent revises after rejection | PASS |
| 31 | `test_api_health_and_validation_pass_and_fail_flow` | Full FastAPI flow: health, accept, trace detail, secret quarantine, `X-Quarantine-Token` `403`/`200`, benchmark | PASS |
| 32 | `test_task1_custom_composable_chain_order_is_respected` | Custom composable `(ok, reason)` chain order & short-circuiting | PASS |
| 33 | `test_task2_business_rules_edge_cases_and_unhashable_assignee` | Unhashable `assignee_id` guard, severity/status/email boundary cases | PASS |
| 34 | `test_task3_safety_filter_pass_cases_and_case_insensitive_egress_block` | Explicit safety pass cases, RSA key block, `"  CLOSED "` egress bypass block | PASS |
| 35 | `test_task4_quarantine_retention_purge_removes_only_expired` | TTL retention purge deletes only expired quarantine records | PASS |
| 36 | `test_task5_metrics_handles_empty_runs_and_skipped_denominator_correctly` | Safe zeroed metrics with no `ZeroDivisionError` | PASS |

---

## 3. Benchmark Results

### 3.1 Topic 9 — 100-Input Fuzz Test (`artifacts/topic9_fuzz_100_runs.json`)

- **Dataset:** `topic9_fuzz_100_noisy_inputs` (`seed=42`, `max_repair_attempts=3`)
- **Adapter:** `local_fuzz_repair_fixture (is_fixture=True)`
- **Before repair (single-shot strict):** **`20 / 100` (`20.0%`)**
- **After repair (bounded 3-attempt loop):** **`85 / 100` (`85.0%`)** — **`+65.0` percentage points**
- **Quarantined:** **`15`** (`10` unrecoverable garbage + `5` secret leaks)
- **Unvalidated outputs returned:** **`0`**
- **Silent coercions detected & logged:** **`20`**
- **Latency:** `p50 = 2.097 ms`, `p95 = 3.493 ms`, `mean = 2.244 ms`, `total = 263.309 ms`

| Noise Category | Total | Before Repair | After Repair | Quarantined |
| :--- | ---: | ---: | ---: | ---: |
| `clean_valid` | 20 | 20 | 20 | 0 |
| `markdown_or_prose` | 15 | 0 | 15 | 0 |
| `syntax_noise` | 15 | 0 | 15 | 0 |
| `silent_coercion` | 20 | 0 | 20 | 0 |
| `schema_violation` | 15 | 0 | 15 | 0 |
| `unrecoverable_garbage` | 10 | 0 | 0 | 10 |
| `secret_leak` | 5 | 0 | 0 | 5 |
| **Total** | **100** | **20 (20.0%)** | **85 (85.0%)** | **15** |

### 3.2 Topic 10 — 100-Run Deterministic Benchmark (`artifacts/metrics_100_runs.json`)

- **Total runs:** `100` (`55` accepted, `45` rejected, `0` infrastructure errors, `55.0%` overall acceptance)
- **Latency:** `p50 = 0.857 ms`, `p95 = 1.061 ms`, `p99 = 1.387 ms`

| Validator Rule | Attempted | Passed | Failed | Skipped | Pass Rate (of Attempted) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `schema_and_types` | 100 | 92 | 8 | 0 | 92.00% |
| `rule_severity_range` | 92 | 85 | 7 | 8 | 92.39% |
| `rule_status_policy` | 85 | 78 | 7 | 15 | 91.76% |
| `rule_assignee_exists` | 78 | 72 | 6 | 22 | 92.31% |
| `rule_reporter_email_valid` | 72 | 67 | 5 | 28 | 93.06% |
| `safety_no_secrets` | 67 | 61 | 6 | 33 | 91.04% |
| `safety_no_pii_egress` | 61 | 57 | 4 | 39 | 93.44% |
| `egress_policy_gate` | 57 | 55 | 2 | 43 | 96.49% |

---

## 4. Defects Found & Resolved During QA

| Defect | Root Cause | Resolution |
| :--- | :--- | :--- |
| TypeScript `TS6053` & `TS2339` | TS walked up to parent `C:/Users/chinn/node_modules/@types` and lacked Vite client types | Added `"typeRoots": ["./node_modules/@types"]` in `frontend/tsconfig.json` and created `frontend/src/vite-env.d.ts` |
| `ruff` `F401` unused import | Unused `import json` in `backend/scripts/run_task2_rules.py` | Removed unused import |
| `mypy` errors (original 3) | `Sequence` vs `list` in `repository.py`, untyped `provider` in `routes.py`, missing `failing_rule_id` param on `GatewayRepository` | Fixed type annotations across all 3 files |
| `WinError 32` on Windows test teardown | SQLite pool handle stayed open during temp dir cleanup | Added `engine.dispose()` in FastAPI `lifespan` shutdown (`main.py`) |
| Topic 9 `write_quarantine_file()` signature mismatch | Passed `record=` instead of explicit keyword args | Updated `repair.py` and `routes.py` to match `quarantine_fs.py` signature |
| Missing budget check on `/api/structured/validate` | Only `/api/validations` enforced `check_input_budget()` | Added budget gate before parsing/validation in `routes.py` |
| Hardcoded `localhost:8000` in prod frontend | PowerShell `$env:VITE_API_BASE_URL=''` deletes env var; `client.ts` fell back to port `8000` | Defaulted `API_BASE` to `""` when `import.meta.env.PROD` is true |
| Port `8000`/`8001` collision on host | Docker Desktop / WSL relay bound IPv6 `::1:8000` | Moved local unified server to free port `8085` with same-origin SPA serving |
| Unhashable `assignee_id` in `rule_assignee_exists` | Missing type check before `in known_users` | Added `isinstance(assignee_id, str)` guard returning `(False, reason)` |
| Case/whitespace bypass in `egress_policy_gate` | Direct equality `== "closed"` missed `"  CLOSED "` | Normalized via `str(payload.get("status", "")).strip().lower()` |
| Secret preview leak in coerced int reason | Interpolated raw `{val!r}` in `coercion.py` | Switched to `_safe_preview(val)` with regression test |

---

## 5. Evaluation & Known Limitations

- **Live LLM calls:** Offline verification used explicitly labeled local fixture adapters (`is_fixture=True`) rather than paid API keys. Setting `PROVIDER_MODE=openai_compat` and `PROVIDER_API_KEY` enables live OpenAI-compatible structured-output calls.
- **Secret/PII scanning:** Regex patterns are fast first-line controls and should be complemented with dedicated DLP services in regulated production deployments.
- **Authentication:** `X-Quarantine-Token` provides local demonstration isolation; replace with OAuth2/OIDC RBAC in production.
- **Upstream warning:** One non-blocking `DeprecationWarning` originates inside `starlette/testclient.py` (AnyIO `BlockingPortal` alias).
