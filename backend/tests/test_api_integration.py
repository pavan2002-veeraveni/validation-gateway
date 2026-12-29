"""FastAPI end-to-end API integration tests using an isolated temporary SQLite database."""
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_gateway.db"
    q_dir = tmp_path / "quarantine"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        quarantine_dir=q_dir,
        quarantine_access_token="local-test-token",
    )
    app = create_app(settings=settings)
    return TestClient(app)


def test_api_health_and_validation_pass_and_fail_flow() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with _make_client(Path(tmp)) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            # 1. Passing candidate
            good_resp = client.post(
                "/api/validations",
                json={
                    "candidate": {
                        "id": "INC-API-1",
                        "title": "Latency alert",
                        "description": "API p99 latency increased in us-east.",
                        "severity": 2,
                        "status": "open",
                        "reporter_email": "sre@acme.example",
                        "assignee_id": "usr-101",
                    }
                },
            )
            assert good_resp.status_code == 200
            good_body = good_resp.json()
            assert good_body["status"] == "accepted"
            assert good_body["egress_allowed"] is True
            assert good_body["validated_output"]["id"] == "INC-API-1"

            # Fetch trace detail
            detail = client.get(f"/api/validations/{good_body['run_id']}")
            assert detail.status_code == 200
            assert len(detail.json()["traces"]) >= 3

            # 2. Failing candidate with secret -> quarantined, never returned
            bad_resp = client.post(
                "/api/validations",
                json={
                    "candidate": {
                        "id": "INC-API-2",
                        "title": "Key leak",
                        "description": "Token sk-APIFAKE000000000000000001 leaked",
                        "severity": 4,
                        "status": "open",
                        "reporter_email": "sec@acme.example",
                    }
                },
            )
            assert bad_resp.status_code == 200
            bad_body = bad_resp.json()
            assert bad_body["status"] == "rejected"
            assert bad_body["validated_output"] is None
            assert bad_body["failing_rule_id"] == "safety_no_secrets"
            assert bad_body["quarantine_id"] is not None

            # Quarantine requires local header token when configured
            denied = client.get("/api/quarantine")
            assert denied.status_code == 403

            allowed = client.get("/api/quarantine", headers={"X-Quarantine-Token": "local-test-token"})
            assert allowed.status_code == 200
            items = allowed.json()["items"]
            assert len(items) == 1
            assert "sk-APIFAKE" not in str(items[0]["redacted_payload"])

            # 3. 100-run benchmark endpoint
            bench = client.post("/api/metrics/run")
            assert bench.status_code == 200
            assert bench.json()["metrics"]["summary"]["total_runs"] == 100
