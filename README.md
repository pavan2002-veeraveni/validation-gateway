# Full Stack Validation Gateway (Incident Report Domain)

A full-stack reference implementation for **Topic 10 — Implement Validation in Code** demonstrating an ordered validator chain, domain business rules, PII/secret safety filtering with redaction, quarantine isolation, 100-run reproducible metrics, structured JSON traces, and a bounded agent loop.

## Stack

- **Backend:** Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (SQLite default for zero-friction local run; PostgreSQL supported via `DATABASE_URL`).
- **Frontend:** React 18, TypeScript, Vite.
- **Core Validation Package:** `backend/app/validation/` — decoupled from HTTP routes and UI.

## Quickstart

### 1. Environment Setup
```bash
cp .env.example .env
```
No API key is required for local operation (defaults to `PROVIDER_MODE=none` using user-supplied candidate JSON, with an explicit local fixture provider option).

### 2. Backend Setup & Run
```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup & Run (separate terminal)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Run Tests & Generate 100-Run Metrics Artifact
```bash
# Core unit tests (runs with standard library unittest OR pytest)
python -m unittest discover -s backend/tests -p "test_core_validation.py" -v

# Full pytest suite (unit + FastAPI integration tests)
cd backend && pytest -v tests/

# Generate 100-run deterministic JSON metrics artifact
python backend/scripts/run_task5_metrics.py
```

### 5. API Usage Examples (Safe Fake Data)
```bash
# Health check
curl http://localhost:8000/api/health

# Valid incident report (accepted & egress cleared)
curl -X POST http://localhost:8000/api/validations \
  -H "Content-Type: application/json" \
  -d '{
    "candidate": {
      "id": "INC-2026-0001",
      "title": "API latency spike",
      "description": "Elevated p95 latency on checkout service.",
      "severity": 3,
      "status": "investigating",
      "reporter_email": "oncall@acme.example",
      "assignee_id": "usr-101"
    }
  }'

# Run 100-case benchmark and export JSON
curl -X POST http://localhost:8000/api/metrics/run
```
