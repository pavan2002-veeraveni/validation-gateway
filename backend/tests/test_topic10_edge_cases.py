"""Additional Senior QA tests for Topic 10 — edge cases, success/failure pairs & retention."""
from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.services.metrics_service import compute_metrics_from_runs
from app.validation.business_rules import (
    rule_assignee_exists,
    rule_reporter_email_valid,
    rule_severity_range,
    rule_status_policy,
)
from app.validation.chain import ValidationChain, run_validation_chain
from app.validation.egress_gate import EgressBlockedError, EgressServiceBoundary, egress_policy_gate
from app.validation.quarantine_fs import purge_expired_quarantine_files, write_quarantine_file
from app.validation.safety_filter import safety_no_pii_egress, safety_no_secrets

VALID_INCIDENT: dict[str, Any] = {
    "id": "INC-QA-1001",
    "title": "Database replica lag",
    "description": "Replica lag crossed threshold in us-east-1.",
    "severity": 3,
    "status": "investigating",
    "reporter_email": "oncall@acme.example",
    "assignee_id": "usr-101",
}


def test_task1_custom_composable_chain_order_is_respected() -> None:
    calls: list[str] = []

    def check_a(payload: Any) -> tuple[bool, str]:
        calls.append("a")
        return True, ""

    def check_b(payload: Any) -> tuple[bool, str]:
        calls.append("b")
        return False, "stopped at b"

    def check_c(payload: Any) -> tuple[bool, str]:
        calls.append("c")
        return True, ""

    from app.validation.types import ValidatorSpec

    chain = ValidationChain(
        (
            ValidatorSpec("a", "s1", check_a),
            ValidatorSpec("b", "s2", check_b),
            ValidatorSpec("c", "s3", check_c),
        )
    )
    res = chain.run(VALID_INCIDENT)
    assert res.passed is False
    assert res.failing_rule_id == "b"
    assert calls == ["a", "b"]  # c never executed
    assert [o.status for o in res.outcomes] == ["pass", "fail", "skipped"]


def test_task2_business_rules_edge_cases_and_unhashable_assignee() -> None:
    # Unhashable assignee_id must return (False, reason), never raise TypeError
    for bad_assignee in (["usr-101"], {"id": "usr-101"}, 101):
        ok, reason = rule_assignee_exists({**VALID_INCIDENT, "assignee_id": bad_assignee})
        assert ok is False and reason != ""

    # Severity boundaries
    assert rule_severity_range({**VALID_INCIDENT, "severity": 1}) == (True, "")
    assert rule_severity_range({**VALID_INCIDENT, "severity": 5}) == (True, "")
    assert rule_severity_range({**VALID_INCIDENT, "severity": 0})[0] is False
    assert rule_severity_range({**VALID_INCIDENT, "severity": "3"})[0] is False
    assert rule_severity_range({**VALID_INCIDENT, "severity": True})[0] is False

    # Status normalization & unknown/forbidden rejection
    assert rule_status_policy({**VALID_INCIDENT, "status": "  OPEN "}) == (True, "")
    assert rule_status_policy({**VALID_INCIDENT, "status": "deleted"})[0] is False
    assert rule_status_policy({**VALID_INCIDENT, "status": "unknown_state"})[0] is False

    # Reporter email success & malformed format failure
    assert rule_reporter_email_valid(VALID_INCIDENT) == (True, "")
    assert rule_reporter_email_valid({**VALID_INCIDENT, "reporter_email": "not-an-email"})[0] is False
    assert rule_reporter_email_valid({**VALID_INCIDENT, "reporter_email": "a@disposable.test"})[0] is False


def test_task3_safety_filter_pass_cases_and_case_insensitive_egress_block() -> None:
    # Explicit success cases for both safety checks
    assert safety_no_secrets(VALID_INCIDENT) == (True, "")
    assert safety_no_pii_egress(VALID_INCIDENT) == (True, "")

    # Free-text email & private key detection
    assert safety_no_pii_egress({**VALID_INCIDENT, "description": "Contact alice@personal.org"})[0] is False
    assert safety_no_secrets({**VALID_INCIDENT, "description": "-----BEGIN RSA PRIVATE KEY-----"})[0] is False

    # Case/whitespace bypass attempt against severity-5 auto-closed egress rule
    bypass = {**VALID_INCIDENT, "severity": 5, "status": "  CLOSED "}
    ok, reason = egress_policy_gate(bypass)
    assert ok is False and "severity-5" in reason
    assert run_validation_chain(bypass).failing_rule_id == "egress_policy_gate"

    # EgressServiceBoundary blocks even if caller wrongly sets validated=True
    boundary = EgressServiceBoundary()
    try:
        boundary.dispatch(validated=True, egress_allowed=True, payload=bypass)
        raise AssertionError("Expected EgressBlockedError for severity-5 closed payload")
    except EgressBlockedError:
        assert len(boundary.dispatched_records) == 0


def test_task4_quarantine_retention_purge_removes_only_expired() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        q_dir = Path(tmp) / "quarantine"
        write_quarantine_file(
            quarantine_dir=q_dir,
            quarantine_id="q-expired",
            run_id="r-1",
            correlation_id="c-1",
            failing_rule_id="safety_no_secrets",
            safe_reason="secret detected",
            raw_payload={"description": "sk-PURGEFAKE0000000000000001"},
            retention_days=0,
        )
        write_quarantine_file(
            quarantine_dir=q_dir,
            quarantine_id="q-active",
            run_id="r-2",
            correlation_id="c-2",
            failing_rule_id="rule_severity_range",
            safe_reason="range error",
            raw_payload={"severity": 99},
            retention_days=14,
        )
        future = datetime.now(timezone.utc) + timedelta(days=1)
        removed = purge_expired_quarantine_files(q_dir, now=future)
        assert removed == 1
        remaining = [p.name for p in q_dir.glob("*.json")]
        assert len(remaining) == 1 and "q-active" in remaining[0]


def test_task5_metrics_handles_empty_runs_and_skipped_denominator_correctly() -> None:
    empty = compute_metrics_from_runs([], dataset_label="empty_edge_case")
    assert empty["summary"]["total_runs"] == 0
    assert empty["summary"]["overall_acceptance_rate"] == 0.0
    assert all(v["pass_rate_of_attempted"] == 0.0 for v in empty["per_validator"])
