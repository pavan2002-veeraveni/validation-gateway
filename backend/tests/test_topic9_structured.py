"""Comprehensive Senior QA test suite for Topic 9 — Create and Validate JSON Outputs.

Covers:
- Task 1: Schema first (Pydantic single source of truth -> strict JSON Schema)
- Task 2: Structured output (response_format json_schema with strict: true)
- Task 3: Repair loop (error feedback, max 3 retries, quarantine on exhaustion)
- Task 4: Strict type coercion rejection & structured logging ("5" vs 5, 3.0 vs 3, True vs 1, etc.)
- Task 5: 100-input fuzz benchmark (before vs after repair rate, 0 unvalidated outputs returned)
- Guardrails: step limit, timeout, exponential backoff retry, token budget, quarantine, secret hygiene
- Stretch Task: Agent loop wired into structured outputs showing behavior change
- Edge cases & API integration (/api/structured/schema, /api/structured/validate)
"""
from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.openai_compat import OpenAICompatProvider
from app.structured.coercion import validate_strict_no_coercion
from app.structured.fuzz import build_fuzz_100_dataset, run_fuzz_benchmark_100
from app.structured.repair import extract_with_repair, run_structured_agent_loop
from app.structured.schemas import (
    StrictIncidentReport,
    build_response_format,
    build_strict_json_schema,
)
from app.validation.guardrails import TransientProviderError

VALID_DICT: dict[str, Any] = {
    "id": "INC-T9-001",
    "title": "API latency spike",
    "description": "Elevated p95 latency observed on checkout service.",
    "severity": 3,
    "status": "investigating",
    "reporter_email": "oncall@acme.example",
    "assignee_id": "usr-101",
}


class _ScriptedCaller:
    label = "test_scripted_fixture"
    is_fixture = True

    def __init__(
        self,
        responses: list[str | dict[str, Any]],
        *,
        fail_first_n_transient: int = 0,
        sleep_seconds: float = 0.0,
    ) -> None:
        self.responses = responses
        self.fail_first_n_transient = fail_first_n_transient
        self.sleep_seconds = sleep_seconds
        self.seen_messages: list[list[dict[str, str]]] = []
        self.seen_formats: list[dict[str, Any]] = []
        self._transport_calls = 0

    def call(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
        *,
        attempt: int = 1,
    ) -> str | dict[str, Any]:
        self._transport_calls += 1
        self.seen_messages.append([dict(m) for m in messages])
        self.seen_formats.append(response_format)
        if self.sleep_seconds > 0:
            time.sleep(self.sleep_seconds)
        if self._transport_calls <= self.fail_first_n_transient:
            raise TransientProviderError(f"Simulated 503 transient failure #{self._transport_calls}")
        idx = min(attempt - 1, len(self.responses) - 1)
        return self.responses[idx]


# ---------------------------------------------------------------------------
# Task 1: Schema first (success + failure)
# ---------------------------------------------------------------------------
def test_task1_schema_first_derives_strict_json_schema() -> None:
    schema = build_strict_json_schema(StrictIncidentReport)
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(StrictIncidentReport.model_fields.keys())
    assert schema["properties"]["severity"]["minimum"] == 1
    assert schema["properties"]["severity"]["maximum"] == 5

    # Valid payload passes single-source-of-truth Pydantic strict validation
    model, coercions, err, _ = validate_strict_no_coercion(VALID_DICT, StrictIncidentReport, emit_logs=False)
    assert model is not None
    assert coercions == []
    assert err == ""


def test_task1_schema_rejects_extra_fields_missing_fields_and_bounds() -> None:
    # Unexpected property (additionalProperties: false)
    extra = {**VALID_DICT, "unexpected_key": "nope"}
    model, _, err, _ = validate_strict_no_coercion(extra, StrictIncidentReport, emit_logs=False)
    assert model is None and "extra" in err.lower()

    # Missing required field
    missing = {k: v for k, v in VALID_DICT.items() if k != "title"}
    model, _, err, _ = validate_strict_no_coercion(missing, StrictIncidentReport, emit_logs=False)
    assert model is None and "title" in err.lower()

    # Severity boundary failures (0 and 6) + valid boundaries (1 and 5)
    for bad_sev in (0, 6, -1):
        model, _, _, _ = validate_strict_no_coercion({**VALID_DICT, "severity": bad_sev}, StrictIncidentReport, emit_logs=False)
        assert model is None
    for ok_sev in (1, 5):
        model, _, _, _ = validate_strict_no_coercion({**VALID_DICT, "severity": ok_sev}, StrictIncidentReport, emit_logs=False)
        assert model is not None

    # Blank required string rejected
    model, _, err, _ = validate_strict_no_coercion({**VALID_DICT, "title": "   "}, StrictIncidentReport, emit_logs=False)
    assert model is None and "blank" in err.lower()


# ---------------------------------------------------------------------------
# Task 2: Structured output response_format json_schema strict: true
# ---------------------------------------------------------------------------
def test_task2_structured_output_response_format_strict_true() -> None:
    rf = build_response_format(StrictIncidentReport, strict=True)
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["name"] == "StrictIncidentReport"
    assert rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False

    adapter = OpenAICompatProvider(
        api_base="https://api.openai.com/v1",
        api_key="test-placeholder-not-a-real-key",
        model="gpt-4o-mini",
    )
    body = adapter.build_request_body([{"role": "user", "content": "hi"}])
    assert body["temperature"] == 0
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_task2_openai_provider_requires_api_key() -> None:
    try:
        OpenAICompatProvider(api_base="https://api.openai.com/v1", api_key="", model="gpt-4o-mini")
        raise AssertionError("Expected ValueError when api_key is empty")
    except ValueError as exc:
        assert "PROVIDER_API_KEY" in str(exc)


# ---------------------------------------------------------------------------
# Task 3: Repair loop (success after feedback + exhaustion & quarantine)
# ---------------------------------------------------------------------------
def test_task3_repair_loop_feeds_error_back_and_recovers() -> None:
    caller = _ScriptedCaller(
        [
            "{not valid json",
            json.dumps({**VALID_DICT, "severity": "4"}),
            json.dumps({**VALID_DICT, "severity": 4}),
        ]
    )
    with tempfile.TemporaryDirectory() as tmp:
        res = extract_with_repair(
            "Extract latency incident.",
            caller=caller,
            max_attempts=3,
            quarantine_dir=Path(tmp),
            emit_logs=False,
        )
    assert res.succeeded is True
    assert res.attempts_used == 3
    assert res.validated_output is not None
    assert res.validated_output["severity"] == 4
    # Verify exact validation feedback was appended for attempt 2 and attempt 3
    assert "Malformed JSON" in caller.seen_messages[1][-1]["content"]
    assert "str-to-int coercion" in caller.seen_messages[2][-1]["content"]
    # Verify strict json_schema response_format was sent on EVERY attempt
    assert all(f["json_schema"]["strict"] is True for f in caller.seen_formats)


def test_task3_repair_loop_exhausts_3_attempts_and_quarantines() -> None:
    caller = _ScriptedCaller(["{bad", '{"severity": 9}', '{"id": 123}'])
    with tempfile.TemporaryDirectory() as tmp:
        res = extract_with_repair(
            "Extract broken incident.",
            caller=caller,
            max_attempts=3,
            quarantine_dir=Path(tmp),
            emit_logs=False,
        )
        assert res.succeeded is False
        assert res.attempts_used == 3
        assert res.validated_output is None  # NEVER returns unvalidated data
        assert res.quarantine_id is not None
        assert res.quarantine_file is not None
        assert Path(res.quarantine_file).is_file()
        assert any(t["stage"] == "step_limit_guard" for t in res.traces)


# ---------------------------------------------------------------------------
# Task 4: Silent type coercion rejection & logging
# ---------------------------------------------------------------------------
def test_task4_rejects_and_logs_silent_type_coercions() -> None:
    coercion_cases = [
        ({**VALID_DICT, "severity": "5"}, "str-to-int"),
        ({**VALID_DICT, "severity": 3.0}, "float-to-int"),
        ({**VALID_DICT, "severity": True}, "bool-to-int"),
        ({**VALID_DICT, "severity": False}, "bool-to-int"),
        ({**VALID_DICT, "id": 9001}, "integer-to-str"),
        ({**VALID_DICT, "title": None}, "Null rejected"),
    ]
    for bad_payload, expected_marker in coercion_cases:
        model, coercions, err, traces = validate_strict_no_coercion(
            bad_payload, StrictIncidentReport, correlation_id="qa-coercion", emit_logs=False
        )
        assert model is None, f"Should have rejected coercion: {bad_payload}"
        assert len(coercions) >= 1
        assert expected_marker in err
        assert any(
            t["stage"] == "type_coercion_guard" and t["error_category"] == "silent_type_coercion"
            for t in traces
        )


def test_task4_rejects_non_finite_json_constants_and_malformed_inputs() -> None:
    for raw in ("", "   ", "[]", "42", "null", '{"severity": NaN}', '{"severity": Infinity}'):
        model, _, err, _ = validate_strict_no_coercion(raw, StrictIncidentReport, emit_logs=False)
        assert model is None and err != ""


def test_task4_redacts_secret_inside_coerced_integer_field() -> None:
    bad = {**VALID_DICT, "severity": "sk-COERCEFAKE000000000000000001"}
    model, coercions, err, traces = validate_strict_no_coercion(
        bad, StrictIncidentReport, correlation_id="qa-redact-coerce", emit_logs=False
    )
    assert model is None
    assert len(coercions) == 1
    assert "sk-COERCEFAKE" not in err
    assert "sk-COERCEFAKE" not in coercions[0].raw_value_preview
    assert "sk-COERCEFAKE" not in json.dumps(traces)


# ---------------------------------------------------------------------------
# Task 5: 100-input fuzz test (before vs after repair)
# ---------------------------------------------------------------------------
def test_task5_fuzz_100_improves_rate_and_never_returns_unvalidated() -> None:
    dataset = build_fuzz_100_dataset(seed=42)
    assert len(dataset) == 100

    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "fuzz_report.json"
        report = run_fuzz_benchmark_100(
            output_path=out_path,
            quarantine_dir=Path(tmp) / "q",
            max_attempts=3,
            seed=42,
        )
        assert out_path.is_file()

    summary = report["summary"]
    assert summary["total_inputs"] == 100
    assert summary["unvalidated_returned_count"] == 0
    assert summary["after_repair_rate_pct"] > summary["before_repair_rate_pct"]
    assert summary["coercion_violations_detected"] >= 20
    # Unrecoverable garbage (10) + secret leaks (5) must remain quarantined
    assert report["by_category"]["unrecoverable_garbage"]["after_passed"] == 0
    assert report["by_category"]["secret_leak"]["after_passed"] == 0
    assert summary["quarantined_count"] == 15


# ---------------------------------------------------------------------------
# Guardrails (budget, timeout, retry backoff, secret hygiene in repair loop)
# ---------------------------------------------------------------------------
def test_guardrails_budget_rejection_in_extract_with_repair() -> None:
    caller = _ScriptedCaller([json.dumps(VALID_DICT)])
    res = extract_with_repair(
        "x" * 20000,
        caller=caller,
        max_input_bytes=16384,
        emit_logs=False,
    )
    assert res.succeeded is False
    assert res.attempts_used == 0
    assert res.error_category == "budget_exceeded"
    assert res.validated_output is None


def test_guardrails_timeout_and_retry_backoff_in_extract_with_repair() -> None:
    # Transient retry recovery
    delays: list[float] = []
    retry_caller = _ScriptedCaller([json.dumps(VALID_DICT)], fail_first_n_transient=1)
    res_retry = extract_with_repair(
        "Extract valid incident.",
        caller=retry_caller,
        max_transient_retries=2,
        retry_base_delay_seconds=0.01,
        sleep_fn=delays.append,
        emit_logs=False,
    )
    assert res_retry.succeeded is True
    assert len(delays) == 1

    # Timeout fires cleanly
    slow_caller = _ScriptedCaller([json.dumps(VALID_DICT)], sleep_seconds=0.5)
    res_to = extract_with_repair(
        "Extract slow incident.",
        caller=slow_caller,
        timeout_seconds=0.05,
        max_transient_retries=1,
        emit_logs=False,
    )
    assert res_to.succeeded is False
    assert res_to.validated_output is None
    assert res_to.error_category == "provider_retries_exhausted"
    assert any(t["error_category"] == "provider_timeout" for t in res_to.traces)


def test_guardrails_secret_leak_is_blocked_and_redacted_in_quarantine() -> None:
    secret_payload = {
        **VALID_DICT,
        "description": "Exposed key sk-APIFAKE000000000000000099 in logs",
    }
    caller = _ScriptedCaller([json.dumps(secret_payload)])
    with tempfile.TemporaryDirectory() as tmp:
        res = extract_with_repair(
            "Extract incident.",
            caller=caller,
            max_attempts=2,
            quarantine_dir=Path(tmp),
            emit_logs=False,
        )
        assert res.succeeded is False
        assert res.validated_output is None
        assert res.error_category == "validation_safety_error"
        assert res.quarantine_file is not None
        q_text = Path(res.quarantine_file).read_text(encoding="utf-8")
        assert "sk-APIFAKE" not in q_text


# ---------------------------------------------------------------------------
# Stretch Task: Structured outputs wired into agent loop
# ---------------------------------------------------------------------------
def test_stretch_structured_agent_loop_trace_shows_behavior_change() -> None:
    caller = _ScriptedCaller(
        [
            json.dumps({**VALID_DICT, "severity": "5"}),
            json.dumps({**VALID_DICT, "severity": 5}),
        ]
    )
    with tempfile.TemporaryDirectory() as tmp:
        result = run_structured_agent_loop(
            goal="Draft validated incident report.",
            caller=caller,
            max_attempts=3,
            quarantine_dir=Path(tmp),
            emit_logs=False,
        )
    assert result["succeeded"] is True
    assert result["behavior_changed"] is True
    assert result["attempts_used"] == 2
    assert result["steps"][0]["action"] == "revise_output_from_schema_feedback"
    assert result["steps"][1]["action"] == "emit_validated_tool_payload"


# ---------------------------------------------------------------------------
# Full-stack API integration for Topic 9 endpoints
# ---------------------------------------------------------------------------
def test_api_structured_schema_and_validate_endpoints() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(
            database_url=f"sqlite:///{Path(tmp) / 'api_t9.db'}",
            quarantine_dir=Path(tmp) / "quarantine",
            quarantine_access_token="t9-token",
        )
        app = create_app(settings=settings)
        with TestClient(app) as client:
            # 1. GET /api/structured/schema returns strict json_schema
            schema_resp = client.get("/api/structured/schema")
            assert schema_resp.status_code == 200
            rf = schema_resp.json()
            assert rf["type"] == "json_schema"
            assert rf["json_schema"]["strict"] is True
            assert rf["json_schema"]["schema"]["additionalProperties"] is False

            # 2. Valid strict payload accepted
            ok_resp = client.post("/api/structured/validate", json={"candidate": VALID_DICT})
            assert ok_resp.status_code == 200
            assert ok_resp.json()["status"] == "accepted"
            assert ok_resp.json()["validated_output"]["severity"] == 3

            # 3. Silent coercion rejected & quarantined
            bad_resp = client.post(
                "/api/structured/validate",
                json={"candidate": {**VALID_DICT, "severity": "3"}},
            )
            assert bad_resp.status_code == 200
            body = bad_resp.json()
            assert body["status"] == "rejected"
            assert body["validated_output"] is None
            assert len(body["coercion_violations"]) == 1
            assert body["quarantine_id"] is not None

            # 4. Oversized payload rejected by budget guardrail
            big_resp = client.post(
                "/api/structured/validate",
                json={"candidate": "a" * 20000},
            )
            assert big_resp.status_code == 200
            assert big_resp.json()["status"] == "rejected"
            assert "budget" in big_resp.json()["safe_reason"].lower()
