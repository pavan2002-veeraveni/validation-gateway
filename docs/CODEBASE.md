# Codebase Map & Module Reference

## 1. Repository Layout

```text
validation-gateway/
├── .dockerignore                         # Excludes caches, venv, node_modules, DBs, secrets
├── .github/
│   └── workflows/
│       └── ci-cd.yml                     # Single unified CI/CD pipeline (backend, frontend, Docker)
├── Dockerfile                            # 3-stage production build (Node 22 -> Python 3.12 non-root)
├── README.md                             # Quickstart overview
├── artifacts/
│   ├── evidence_outputs.txt              # Saved terminal outputs for Topic 10
│   ├── metrics_100_runs.json             # Topic 10 100-run deterministic benchmark artifact
│   └── topic9_fuzz_100_runs.json         # Topic 9 100-input fuzz benchmark artifact
├── docs/                                 # Complete engineering documentation suite
├── quarantine/                           # Redacted JSON quarantine records (*.json)
├── backend/
│   ├── alembic.ini                       # Alembic config (overridden by DATABASE_URL env var)
│   ├── requirements.txt                  # Pinned Python runtime + lint/typecheck/test dependencies
│   ├── alembic/
│   │   ├── env.py                        # Migration runner binding Base.metadata + DATABASE_URL
│   │   └── versions/
│   │       └── 0001_initial_schema.py    # Initial schema for 5 core tables
│   ├── app/
│   │   ├── config.py                     # Frozen Settings dataclass loaded from env vars
│   │   ├── logging_utils.py              # Structured JSON trace logger with automatic redaction
│   │   ├── main.py                       # FastAPI app factory, CORS, middleware, SPA serving, shutdown
│   │   ├── api/
│   │   │   ├── routes.py                 # REST endpoints (/api/health, validations, quarantine, metrics, structured)
│   │   │   └── schemas.py                # Pydantic request/response contracts
│   │   ├── agent/
│   │   │   └── incident_agent.py         # Topic 10 bounded incident triage agent loop
│   │   ├── db/
│   │   │   ├── models.py                 # SQLAlchemy 2.0 ORM models
│   │   │   ├── repository.py             # SqlAlchemyGatewayRepository persistence layer
│   │   │   └── session.py                # Engine factory, init_db, SELECT 1 health check
│   │   ├── providers/
│   │   │   ├── base.py                   # ModelProvider Protocol & ProviderOutput dataclass
│   │   │   ├── fixture.py                # Explicitly labeled local dev/test fixture provider
│   │   │   └── openai_compat.py          # OpenAI-compatible HTTP adapter (strict json_schema)
│   │   ├── services/
│   │   │   ├── gateway_service.py        # End-to-end validation orchestration & InMemoryGatewayRepository
│   │   │   └── metrics_service.py        # Topic 10 100-run benchmark & percentile latency metrics
│   │   ├── structured/                   # Topic 9 structured JSON outputs package
│   │   │   ├── __init__.py               # Public exports
│   │   │   ├── schemas.py                # StrictIncidentReport + strict JSON Schema & response_format builders
│   │   │   ├── coercion.py               # Silent type coercion detector, logger & strict validator
│   │   │   ├── repair.py                 # Bounded 3-attempt repair loop & agent integration
│   │   │   └── fuzz.py                   # Seeded 100-input fuzz test (before vs after repair)
│   │   └── validation/                   # Topic 10 decoupled validation core
│   │       ├── __init__.py               # Public exports
│   │       ├── types.py                  # IncidentReport, CheckResult, ChainResult, ValidatorOutcome
│   │       ├── schema_validator.py       # Stage 1: JSON parse & structural/type checks
│   │       ├── business_rules.py         # Stages 2–5: severity, status, assignee, reporter email
│   │       ├── safety_filter.py          # Stages 6–7: secret/PII detection & recursive redaction
│   │       ├── egress_gate.py            # Stage 8: final egress policy & defense-in-depth boundary
│   │       ├── chain.py                  # Ordered stop-on-first-failure ValidationChain
│   │       ├── guardrails.py             # Budget, StepLimiter, run_with_timeout, execute_with_retry
│   │       └── quarantine_fs.py          # Sanitized disk quarantine writer & TTL purge helper
│   ├── scripts/
│   │   ├── run_task1_chain.py            # Topic 10 Task 1 demo
│   │   ├── run_task2_rules.py            # Topic 10 Task 2 demo
│   │   ├── run_task3_safety.py           # Topic 10 Task 3 demo
│   │   ├── run_task4_quarantine.py       # Topic 10 Task 4 demo
│   │   ├── run_task5_metrics.py          # Topic 10 Task 5 100-run benchmark
│   │   ├── run_guardrails_demo.py        # Shared guardrails demo
│   │   ├── run_stretch_agent.py          # Topic 10 stretch agent loop demo
│   │   ├── run_topic9_task1_schema.py    # Topic 9 Task 1: Pydantic -> strict JSON Schema
│   │   ├── run_topic9_task2_structured.py# Topic 9 Task 2: response_format json_schema strict=true
│   │   ├── run_topic9_task3_repair.py    # Topic 9 Task 3: 3-attempt repair & quarantine demo
│   │   ├── run_topic9_task4_coercion.py  # Topic 9 Task 4: silent coercion rejection & logs
│   │   ├── run_topic9_task5_fuzz.py      # Topic 9 Task 5: 100-input fuzz benchmark
│   │   └── run_topic9_stretch_agent.py   # Topic 9 stretch structured agent loop demo
│   └── tests/
│       ├── test_core_validation.py       # 15 unit tests (Topic 10 + guardrails + agent)
│       ├── test_topic10_edge_cases.py    # 5 Topic 10 QA/edge-case tests (boundaries, bypass, purge)
│       ├── test_api_integration.py       # 1 end-to-end FastAPI integration test (Topic 10)
│       └── test_topic9_structured.py     # 15 tests (Topic 9 Tasks 1–5 + redaction + guardrails + API)
└── frontend/
    ├── index.html                        # HTML entry with Inter & JetBrains Mono fonts
    ├── package.json                      # React 18, TypeScript 5.7, Vite 6
    ├── package-lock.json                 # Locked dependency tree
    ├── tsconfig.json                     # Strict TS config with isolated typeRoots
    ├── vite.config.ts                    # Vite build & dev server config (port 5173)
    └── src/
        ├── vite-env.d.ts                 # Vite client ImportMeta.env type declarations
        ├── main.tsx                      # React root mount
        ├── App.tsx                       # App shell, header brand, segmented tab navigation
        ├── styles.css                    # Enterprise CSS design system
        ├── api/client.ts                 # Typed fetch client (same-origin in PROD builds)
        ├── types/gateway.ts              # Shared TypeScript interfaces
        └── pages/
            ├── SubmitPage.tsx            # Candidate JSON editor, presets, byte meter, chain result
            ├── StructuredPage.tsx        # Topic 9 strict JSON validator, coercion table, schema viewer
            ├── QuarantinePage.tsx        # Token-aware quarantine list & redacted payload inspector
            ├── MetricsPage.tsx           # KPI cards, 100-case benchmark trigger, pass-rate bars
            └── TraceDetailPage.tsx       # Run ID lookup & structured JSON audit trace viewer
```

---

## 2. Key Classes & Entry Points

| Symbol | File | Responsibility |
| :--- | :--- | :--- |
| `create_app()` | `backend/app/main.py` | Constructs FastAPI app, wires DB/repo/gateway, CORS, correlation ID middleware, safe error handler, optional SPA serving, and `engine.dispose()` shutdown |
| `StrictIncidentReport` | `backend/app/structured/schemas.py` | Topic 9 single-source-of-truth Pydantic v2 model (`strict=True`, `extra="forbid"`, `severity` `1..5`) |
| `build_strict_json_schema()` | `backend/app/structured/schemas.py` | Recursively derives OpenAI-strict JSON Schema (`additionalProperties: false`, all fields required) |
| `build_response_format()` | `backend/app/structured/schemas.py` | Produces `{"type": "json_schema", "json_schema": {"name": ..., "strict": true, "schema": ...}}` |
| `validate_strict_no_coercion()` | `backend/app/structured/coercion.py` | Rejects malformed JSON, `NaN`/`Infinity`, blank strings, and logs every silent coercion violation |
| `extract_with_repair()` | `backend/app/structured/repair.py` | Enforces budget/timeout/retry/step cap, feeds sanitized validation errors back up to `max_attempts=3`, quarantines on failure |
| `run_fuzz_benchmark_100()` | `backend/app/structured/fuzz.py` | Generates 100 seeded noisy inputs and compares single-shot vs repair success rates |
| `run_structured_agent_loop()` | `backend/app/structured/repair.py` | Wires Topic 9 strict repair loop into a bounded agent trace showing behavior change |
| `ValidationChain` | `backend/app/validation/chain.py` | Executes the 8 Topic 10 validators in fixed order, stopping at first failure and marking remaining `skipped` |
| `ValidationGatewayService` | `backend/app/services/gateway_service.py` | Orchestrates budget guard, provider retry/timeout, chain execution, quarantine, persistence, and tracing |
| `OpenAICompatProvider` | `backend/app/providers/openai_compat.py` | Calls OpenAI-compatible `/chat/completions` with `temperature: 0` and strict `json_schema` |
| `StepLimiter` / `execute_with_retry()` | `backend/app/validation/guardrails.py` | Hard iteration cap, per-call thread timeout, and capped exponential backoff + jitter |
