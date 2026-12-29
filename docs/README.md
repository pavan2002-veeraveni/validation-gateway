# Validation Gateway — Documentation Suite

Complete engineering documentation covering **system design, codebase structure, implementation details, execution runbooks, automated testing, benchmark results, and assessment evidence** for the **Full Stack Validation Gateway** (Incident Report domain — **Topic 9: Create and Validate JSON Outputs** & **Topic 10: Implement Validation in Code**).

## Documentation Index

| Document | Contents |
| :--- | :--- |
| [PROJECT_DOCUMENT.md](PROJECT_DOCUMENT.md) | Complete end-to-end assessor-ready project document (planning, architecture, ER/API, honest scope, setup, 36 tests, results, limitations, ~300-word reflection, submission checklist) |
| [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) | Architecture overview, component & sequence diagrams, ER database schema, REST API contract, security & deployment design |
| [CODEBASE.md](CODEBASE.md) | Complete directory tree, module-by-module responsibilities, key classes & functions, config & CI/CD files |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) | Deep-dive into Topic 9 (strict schema, `strict: true` `response_format`, repair loop, coercion guard, fuzz harness), Topic 10 (8-stage chain, business rules, safety filter, quarantine), guardrails, frontend design system, Docker & CI/CD |
| [EXECUTION.md](EXECUTION.md) | Environment variables, local development, unified SPA server (`http://localhost:8085`), Docker build/run, Alembic migrations, all 13 runnable CLI scripts, `curl` examples, and troubleshooting |
| [TESTING_AND_RESULTS.md](TESTING_AND_RESULTS.md) | Test strategy, full catalog of all 30 automated pytest tests, static checks (`ruff`, `mypy`, `tsc`), exact 100-run & 100-input fuzz benchmark results, live endpoint checks, secret hygiene audit, and defects resolved |
| [EVIDENCE_INDEX.md](EVIDENCE_INDEX.md) | Traceability matrix mapping every Topic 9 & Topic 10 requirement and guardrail to source code, tests, CLI commands, and generated artifacts |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Original Topic 10 pipeline architecture reference |

## Quick Facts

- **Backend:** Python 3.12+/3.13, FastAPI, Pydantic v2 (`strict=True`), SQLAlchemy 2.0, Alembic (SQLite default; PostgreSQL supported via `DATABASE_URL`).
- **Frontend:** React 18, TypeScript 5.7, Vite 6, custom enterprise CSS design system.
- **DevOps:** Single 3-stage non-root `Dockerfile` (serving SPA + API same-origin) and single unified GitHub Actions CI/CD workflow (`.github/workflows/ci-cd.yml`).
- **Quality Gates:** `ruff` (0 errors), `mypy` (0 errors across 28 files), `pytest` (36/36 passed), `tsc --noEmit && vite build` (passed), secret scan (0 real keys), GitHub Actions CI/CD (**5/5 jobs passing** including `deploy-staging` & `deploy-production`).
- **Benchmarks:**
  - Topic 10 (100 deterministic cases): `55` accepted, `45` rejected, `p95 = 1.061 ms`.
  - Topic 9 (100 noisy fuzz inputs): `20.0%` before repair → **`85.0%`** after repair (`+65.0` pp), **`15`** quarantined, **`0`** unvalidated outputs returned.
