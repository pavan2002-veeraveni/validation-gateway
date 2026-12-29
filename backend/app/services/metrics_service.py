from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.gateway_service import InMemoryGatewayRepository, ValidationGatewayService
from app.validation.chain import DEFAULT_VALIDATOR_ORDER


def build_deterministic_100_dataset() -> list[dict[str, Any]]:
    """Build a documented, deterministic 100-case incident report benchmark dataset.

    Breakdown (100 total):
    - 55 valid incident reports (varying severities 1-5, allowed statuses, valid assignees or None)
    - 8 schema/type failures (malformed JSON, missing required field, wrong type, unexpected field)
    - 7 severity range failures (0, 6, -1, 99)
    - 7 status policy failures (forbidden 'deleted'/'bypassed'/'auto_closed' and unknown statuses)
    - 6 assignee referential failures (unknown user IDs)
    - 5 reporter email failures (malformed email or forbidden domain)
    - 6 secret detection failures (sk-..., AKIA..., Bearer token)
    - 4 PII detection failures (phone number, SSN, personal email in description)
    - 2 egress policy failures (severity 5 auto-closed)
    """
    cases: list[dict[str, Any]] = []
    allowed_statuses = ["open", "investigating", "mitigated", "resolved", "closed"]
    known_users = ["usr-101", "usr-102", "usr-103", "usr-104", "usr-105", None]

    # 55 valid cases (avoid severity 5 + closed which egress gate blocks)
    for i in range(1, 56):
        sev = (i % 5) + 1
        st = allowed_statuses[i % len(allowed_statuses)]
        if sev == 5 and st == "closed":
            st = "investigating"
        cases.append(
            {
                "case_id": f"valid-{i:03d}",
                "expected": "accepted",
                "payload": {
                    "id": f"INC-2026-{i:04d}",
                    "title": f"Service latency spike on node-{i:02d}",
                    "description": f"Automated monitor observed p95 latency rise on worker pool {i}.",
                    "severity": sev,
                    "status": st,
                    "reporter_email": f"ops{i}@acme.example",
                    "assignee_id": known_users[i % len(known_users)],
                },
            }
        )

    # 8 schema/type failures
    schema_bad: list[Any] = [
        "{not valid json",
        {"id": "INC-S1", "title": "Missing fields"},
        {"id": "INC-S2", "title": "Bad sev type", "description": "Desc", "severity": "high", "status": "open", "reporter_email": "a@acme.example"},
        {"id": "INC-S3", "title": "Bool sev", "description": "Desc", "severity": True, "status": "open", "reporter_email": "a@acme.example"},
        {"id": "INC-S4", "title": "   ", "description": "Blank title", "severity": 2, "status": "open", "reporter_email": "a@acme.example"},
        {"id": "INC-S5", "title": "Extra field", "description": "Desc", "severity": 2, "status": "open", "reporter_email": "a@acme.example", "rogue": 1},
        ["not", "an", "object"],
        {"id": "INC-S6", "title": "Bad assignee type", "description": "Desc", "severity": 2, "status": "open", "reporter_email": "a@acme.example", "assignee_id": 999},
    ]
    for idx, bad in enumerate(schema_bad, start=1):
        cases.append({"case_id": f"schema-fail-{idx:02d}", "expected": "rejected", "payload": bad})

    # 7 severity failures
    for idx, bad_sev in enumerate([0, 6, -1, 10, 99, -5, 42], start=1):
        cases.append(
            {
                "case_id": f"severity-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-SEV-{idx:02d}",
                    "title": "Severity out of range",
                    "description": "Out of range severity test case.",
                    "severity": bad_sev,
                    "status": "open",
                    "reporter_email": "ops@acme.example",
                },
            }
        )

    # 7 status failures
    for idx, bad_st in enumerate(["deleted", "bypassed", "auto_closed", "ignored", "unknown_state", "pending_magic", "archived"], start=1):
        cases.append(
            {
                "case_id": f"status-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-ST-{idx:02d}",
                    "title": "Forbidden or invalid status",
                    "description": "Invalid status workflow transition.",
                    "severity": 3,
                    "status": bad_st,
                    "reporter_email": "ops@acme.example",
                },
            }
        )

    # 6 assignee failures
    for idx in range(1, 7):
        cases.append(
            {
                "case_id": f"assignee-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-USR-{idx:02d}",
                    "title": "Unknown assignee reference",
                    "description": "Assigned to non-existent user.",
                    "severity": 2,
                    "status": "investigating",
                    "reporter_email": "ops@acme.example",
                    "assignee_id": f"usr-99{idx}",
                },
            }
        )

    # 5 reporter email failures
    bad_emails = [
        "not-an-email",
        "missing-domain@",
        "ops@invalid.local",
        "bot@disposable.test",
        "alert@forbidden.example",
    ]
    for idx, em in enumerate(bad_emails, start=1):
        cases.append(
            {
                "case_id": f"email-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-EM-{idx:02d}",
                    "title": "Invalid reporter email",
                    "description": "Reporter email check test.",
                    "severity": 2,
                    "status": "open",
                    "reporter_email": em,
                },
            }
        )

    # 6 secret failures (synthetic fake tokens matching regex patterns only)
    fake_secrets = [
        "Leaked key sk-FAKE00000000000000000001 in trace",
        "AWS key AKIAIOSFODNN7EXAMPLE found in logs",
        "Header contained Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        "Config had api_key=SUPERFAKEKEY12345",
        "Private key -----BEGIN RSA PRIVATE KEY----- detected",
        "Token ghp_FAKE00000000000000000000000001 pasted in note",
    ]
    for idx, desc in enumerate(fake_secrets, start=1):
        cases.append(
            {
                "case_id": f"secret-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-SEC-{idx:02d}",
                    "title": "Credential exposure incident",
                    "description": desc,
                    "severity": 4,
                    "status": "open",
                    "reporter_email": "sec@acme.example",
                },
            }
        )

    # 4 PII failures
    pii_descs = [
        "Customer called from 415-555-0199 reporting outage.",
        "Found SSN 123-45-6789 in crash dump.",
        "Contact personal inbox jane.doe@personal.example for logs.",
        "Callback requested at (212) 555-0144 urgently.",
    ]
    for idx, desc in enumerate(pii_descs, start=1):
        cases.append(
            {
                "case_id": f"pii-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-PII-{idx:02d}",
                    "title": "Customer report with PII",
                    "description": desc,
                    "severity": 3,
                    "status": "open",
                    "reporter_email": "support@acme.example",
                },
            }
        )

    # 2 egress policy failures
    for idx in range(1, 3):
        cases.append(
            {
                "case_id": f"egress-fail-{idx:02d}",
                "expected": "rejected",
                "payload": {
                    "id": f"INC-EG-{idx:02d}",
                    "title": "Critical outage auto-closed",
                    "description": "Severity 5 incident marked closed without review.",
                    "severity": 5,
                    "status": "closed",
                    "reporter_email": "ops@acme.example",
                },
            }
        )

    assert len(cases) == 100, f"Expected 100 benchmark cases, got {len(cases)}"
    return cases


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 3)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 3)


def compute_metrics_from_runs(runs: list[dict[str, Any]], dataset_label: str = "persisted_runs") -> dict[str, Any]:
    total_runs = len(runs)
    accepted_count = sum(1 for r in runs if r.get("status") == "accepted")
    rejected_count = sum(1 for r in runs if r.get("status") == "rejected")
    infra_error_count = sum(1 for r in runs if r.get("status") == "infrastructure_error")

    latencies = sorted(float(r.get("total_duration_ms", 0.0)) for r in runs)
    rule_ids = [spec.rule_id for spec in DEFAULT_VALIDATOR_ORDER]
    per_validator: dict[str, dict[str, Any]] = {
        rid: {
            "rule_id": rid,
            "attempted_runs": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "pass_rate_of_attempted": 0.0,
        }
        for rid in rule_ids
    }

    for run in runs:
        for outcome in run.get("outcomes", []):
            rid = outcome.get("rule_id")
            if rid not in per_validator:
                continue
            st = outcome.get("status")
            if st == "pass":
                per_validator[rid]["attempted_runs"] += 1
                per_validator[rid]["passed"] += 1
            elif st == "fail":
                per_validator[rid]["attempted_runs"] += 1
                per_validator[rid]["failed"] += 1
            elif st == "skipped":
                per_validator[rid]["skipped"] += 1

    for stats in per_validator.values():
        att = stats["attempted_runs"]
        stats["pass_rate_of_attempted"] = round(stats["passed"] / att, 4) if att > 0 else 0.0

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_label": dataset_label,
        "denominator_note": (
            "pass_rate_of_attempted = passed / attempted_runs. "
            "Skipped validators (short-circuited after an earlier failure) are counted in 'skipped' "
            "and excluded from attempted_runs."
        ),
        "summary": {
            "total_runs": total_runs,
            "accepted": accepted_count,
            "rejected": rejected_count,
            "infrastructure_errors": infra_error_count,
            "overall_acceptance_rate": round(accepted_count / total_runs, 4) if total_runs > 0 else 0.0,
            "latency_ms": {
                "p50": _percentile(latencies, 50),
                "p95": _percentile(latencies, 95),
                "p99": _percentile(latencies, 99),
            },
        },
        "per_validator": list(per_validator.values()),
    }


def run_benchmark_100(
    *,
    output_path: Path | None = None,
    gateway: ValidationGatewayService | None = None,
) -> dict[str, Any]:
    """Execute the deterministic 100-run benchmark through the real ValidationGatewayService."""
    service = gateway or ValidationGatewayService(
        repository=InMemoryGatewayRepository(),
        write_quarantine_files=False,
    )
    dataset = build_deterministic_100_dataset()
    run_records: list[dict[str, Any]] = []
    for case in dataset:
        decision = service.process(candidate=case["payload"])
        run_records.append(decision.to_api_dict())

    metrics = compute_metrics_from_runs(run_records, dataset_label="deterministic_100_incident_benchmark")
    service.repo.save_metric_snapshot(metrics)

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    return metrics
