# Execution & Operations Runbook

All commands below assume you start in the `validation-gateway/` project root (the directory containing `backend/`, `frontend/`, `Dockerfile`, and `docs/`).

---

## 1. Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `APP_ENV` | `development` (`production` in Docker) | Environment label |
| `LOG_LEVEL` | `INFO` | Application log level |
| `DATABASE_URL` | `sqlite:///./validation_gateway.db` | SQLAlchemy DB URL (supports `postgresql+psycopg://...`) |
| `PROVIDER_MODE` | `none` | `none`, `fixture`, or `openai_compat` |
| `PROVIDER_API_BASE` | `https://api.openai.com/v1` | OpenAI-compatible API base URL |
| `PROVIDER_API_KEY` | `""` | API key (environment only — never commit to source) |
| `PROVIDER_MODEL` | `gpt-4o-mini` | Model name for `openai_compat` mode |
| `MAX_INPUT_BYTES` | `16384` | Hard request payload byte cap |
| `MAX_ESTIMATED_TOKENS` | `2000` | Estimated token budget cap (`chars / 4`) |
| `PROVIDER_TIMEOUT_SECONDS` | `5.0` | Per-call wall-clock timeout |
| `MAX_PROVIDER_RETRIES` | `3` | Capped exponential backoff retry attempts |
| `RETRY_BASE_DELAY_SECONDS` | `0.25` | Initial retry backoff delay |
| `RETRY_MAX_DELAY_SECONDS` | `2.0` | Maximum retry backoff delay |
| `MAX_WORKFLOW_STEPS` | `5` | Hard cap on workflow steps |
| `QUARANTINE_DIR` | `./quarantine` | Disk location for redacted quarantine JSON files |
| `QUARANTINE_RETENTION_DAYS` | `14` | Days until `expires_at` on quarantine records |
| `QUARANTINE_ACCESS_TOKEN` | `""` | Optional token enforced via `X-Quarantine-Token` header |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed CORS origins |
| `STATIC_DIR` | `""` (`/app/static` in Docker) | Directory containing built React SPA (`index.html`, `assets/`) |
| `PORT` | `8000` | Listening port in Docker container |

---

## 2. Local Setup

### Backend (Python Virtual Environment)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1     # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head
```

### Frontend (Node.js)
```powershell
cd frontend
npm install
npm run build
```

---

## 3. Running the Application

### Option A — Unified Full-Stack Server (Recommended; SPA + API Same-Origin)
Serving on port `8085` avoids conflicts with Docker Desktop / WSL relay if ports `8000`–`8001` are occupied:

```powershell
cd backend
$env:STATIC_DIR = "..\frontend\dist"
$env:QUARANTINE_DIR = "..\quarantine"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8085
```
Open:
- **Web UI:** http://localhost:8085
- **Health:** http://localhost:8085/api/health
- **Strict JSON Schema:** http://localhost:8085/api/structured/schema
- **Swagger Docs:** http://localhost:8085/docs

### Option B — Separate Dev Servers (Hot Reload)
Terminal 1 (backend):
```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
Terminal 2 (frontend):
```bash
cd frontend
npm run dev
```
Open http://localhost:5173 (proxies API requests to `http://localhost:8000`).

### Option C — Docker Container (Production)
```bash
docker build -t validation-gateway:local .
docker run --rm -p 8000:8000 \
  -e QUARANTINE_ACCESS_TOKEN=change-me \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/quarantine:/app/quarantine" \
  validation-gateway:local
```
To use PostgreSQL instead of SQLite:
```bash
-e DATABASE_URL="postgresql+psycopg://USER:PASS@HOST:5432/DBNAME"
```

---

## 4. Runnable CLI Scripts (Single Command Each)

Run from `backend/` using the virtualenv Python (`.\.venv\Scripts\python.exe` on Windows or `python` when activated):

### Topic 9 — Create and Validate JSON Outputs
```bash
python scripts/run_topic9_task1_schema.py       # Task 1: Pydantic -> strict JSON Schema
python scripts/run_topic9_task2_structured.py   # Task 2: response_format json_schema strict=true
python scripts/run_topic9_task3_repair.py       # Task 3: 3-attempt repair loop & quarantine
python scripts/run_topic9_task4_coercion.py     # Task 4: reject & log silent type coercions
python scripts/run_topic9_task5_fuzz.py         # Task 5: 100-input fuzz test -> artifacts/topic9_fuzz_100_runs.json
python scripts/run_topic9_stretch_agent.py      # Stretch: structured outputs inside agent loop
```

### Topic 10 — Implement Validation in Code
```bash
python scripts/run_task1_chain.py               # Task 1: 8-stage ordered chain
python scripts/run_task2_rules.py               # Task 2: domain business rules
python scripts/run_task3_safety.py              # Task 3: secret/PII safety filter
python scripts/run_task4_quarantine.py          # Task 4: redacted quarantine persistence
python scripts/run_task5_metrics.py             # Task 5: 100-run benchmark -> artifacts/metrics_100_runs.json
python scripts/run_guardrails_demo.py           # Shared guardrails (budget, timeout, retry, step limit)
python scripts/run_stretch_agent.py             # Stretch: bounded triage agent loop
```

---

## 5. Quality Checks & Test Commands

```bash
# Backend lint, typecheck, migrations & tests
cd backend
ruff check app tests scripts
mypy --explicit-package-bases --ignore-missing-imports app
python -m alembic upgrade head
python -m pytest -v tests/

# Frontend typecheck & production build
cd frontend
npm run typecheck
npm run build
```

---

## 6. Sample API Requests (`curl`)

```bash
# Health check
curl http://localhost:8085/api/health

# Topic 9: Inspect strict json_schema response_format
curl http://localhost:8085/api/structured/schema

# Topic 9: Reject silent coercion ("5" vs 5)
curl -X POST http://localhost:8085/api/structured/validate \
  -H "Content-Type: application/json" \
  -d '{"candidate":{"id":"INC-1","title":"Lag","description":"High p95","severity":"5","status":"open","reporter_email":"ops@acme.example","assignee_id":null}}'

# Topic 10: Valid incident report (accepted & egress cleared)
curl -X POST http://localhost:8085/api/validations \
  -H "Content-Type: application/json" \
  -d '{"candidate":{"id":"INC-2026-0001","title":"API latency spike","description":"Elevated p95 latency on checkout service.","severity":3,"status":"investigating","reporter_email":"oncall@acme.example","assignee_id":"usr-101"}}'
```

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `http://localhost:8000` returns `{"detail":"Not Found"}` | Docker Desktop / WSL relay (`wslrelay.exe`) already listening on IPv6 `::1:8000` | Run on a free port (e.g., `8085`) and keep production builds same-origin (`VITE_API_BASE_URL=""` / default `PROD` mode) |
| `ModuleNotFoundError: No module named 'app'` running `pytest` | Bare `pytest` omits cwd from `sys.path` | Run `python -m pytest -v tests/` from `backend/` |
| `mypy` duplicate module error | Namespace package resolution without explicit base | Run `mypy --explicit-package-bases --ignore-missing-imports app` |
| `TS6053` referencing parent `node_modules/@types` | TypeScript walks upward for `@types/*` | Keep `"typeRoots": ["./node_modules/@types"]` in `frontend/tsconfig.json` |
| `WinError 32` cleaning temp SQLite DB on Windows | Open SQLAlchemy pool handle | Handled via `engine.dispose()` in FastAPI `lifespan` shutdown |
