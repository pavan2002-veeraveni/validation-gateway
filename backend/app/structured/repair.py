"""Task 2, Task 3 & Stretch Task: Structured output repair loop and bounded agent integration."""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from pydantic import BaseModel

from app.logging_utils import emit_trace_event
from app.structured.coercion import CoercionViolation, validate_strict_no_coercion
from app.structured.schemas import StrictIncidentReport, build_response_format
from app.validation.guardrails import (
    BudgetExceededError,
    GuardrailError,
    StepLimiter,
    StepLimitExceededError,
    check_input_budget,
    execute_with_retry,
)
from app.validation.quarantine_fs import write_quarantine_file
from app.validation.safety_filter import redact_value, safety_no_secrets

_NULL_LOGGER = logging.getLogger("validation_gateway.repair.null")
if not _NULL_LOGGER.handlers:
    _NULL_LOGGER.addHandler(logging.NullHandler())
    _NULL_LOGGER.propagate = False


class StructuredModelCaller(Protocol):
    label: str
    is_fixture: bool

    def call(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
        *,
        attempt: int = 1,
    ) -> str | dict[str, Any]:
        ...


@dataclass(frozen=True)
class RepairAttemptRecord:
    attempt: int
    outcome: str
    error_category: str | None
    error_summary: str
    coercion_violations: list[dict[str, Any]]
    duration_ms: float
    response_format_type: str
    strict: bool


@dataclass
class RepairResult:
    correlation_id: str
    succeeded: bool
    attempts_used: int
    max_attempts: int
    validated_output: dict[str, Any] | None = None
    error_category: str | None = None
    safe_reason: str = ""
    quarantine_id: str | None = None
    quarantine_file: str | None = None
    response_format: dict[str, Any] = field(default_factory=dict)
    attempts: list[RepairAttemptRecord] = field(default_factory=list)
    coercion_violations: list[dict[str, Any]] = field(default_factory=list)
    traces: list[dict[str, Any]] = field(default_factory=list)
    total_duration_ms: float = 0.0


def extract_with_repair(
    text: str,
    *,
    caller: StructuredModelCaller,
    model_cls: type[BaseModel] = StrictIncidentReport,
    max_attempts: int = 3,
    timeout_seconds: float = 5.0,
    max_transient_retries: int = 2,
    retry_base_delay_seconds: float = 0.1,
    retry_max_delay_seconds: float = 1.0,
    max_input_bytes: int = 16384,
    max_estimated_tokens: int = 2000,
    quarantine_dir: Path | None = None,
    correlation_id: str | None = None,
    emit_logs: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> RepairResult:
    """Force strict json_schema output, reject silent coercions, and repair up to max_attempts.

    Guarantees:
    - response_format is always {"type": "json_schema", "json_schema": {..., "strict": True}}
    - Silent type coercions ("5" vs 5, 3.0 vs 3, True vs 1, etc.) are rejected and logged
    - On validation/parse failure, the error is fed back in messages and retried up to max_attempts
    - Budget, timeout, transient retry with backoff, and hard step cap are enforced
    - Unvalidated or secret-leaking output is NEVER returned (quarantined instead)
    """
    t_total = time.perf_counter()
    corr_id = correlation_id or f"repair-{uuid.uuid4().hex[:10]}"
    log = None if emit_logs else _NULL_LOGGER
    response_format = build_response_format(model_cls, strict=True)
    traces: list[dict[str, Any]] = []
    attempt_records: list[RepairAttemptRecord] = []
    all_coercions: list[dict[str, Any]] = []

    # 1. Input token/byte budget guardrail
    budget = check_input_budget(
        text,
        max_bytes=max_input_bytes,
        max_estimated_tokens=max_estimated_tokens,
    )
    traces.append(
        emit_trace_event(
            correlation_id=corr_id,
            stage="budget_gate",
            provider_label=caller.label,
            outcome="pass" if budget.ok else "rejected",
            duration_ms=0.0,
            error_category=None if budget.ok else BudgetExceededError.error_category,
            details={
                "byte_length": budget.byte_length,
                "estimated_tokens": budget.estimated_tokens,
                "estimation_method": budget.estimation_method,
                "reason": budget.reason,
            },
            logger=log,
        )
    )
    if not budget.ok:
        return RepairResult(
            correlation_id=corr_id,
            succeeded=False,
            attempts_used=0,
            max_attempts=max_attempts,
            validated_output=None,
            error_category=BudgetExceededError.error_category,
            safe_reason=budget.reason,
            response_format=response_format,
            traces=traces,
            total_duration_ms=round((time.perf_counter() - t_total) * 1000.0, 3),
        )

    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": (
                f"Extract a strictly typed {model_cls.__name__} JSON object matching the schema. "
                "Do not wrap in markdown, do not emit extra keys, and do not stringify numbers or booleans."
            ),
        },
        {"role": "user", "content": text},
    ]

    stepper = StepLimiter(max_steps=max_attempts)
    last_raw: Any = None
    last_error = "Schema repair failed"
    last_category = "schema_repair_failed"
    attempts_used = 0

    while True:
        try:
            attempt = stepper.next_step("structured_repair_attempt")
        except StepLimitExceededError as exc:
            traces.append(
                emit_trace_event(
                    correlation_id=corr_id,
                    stage="step_limit_guard",
                    provider_label=caller.label,
                    attempt=attempts_used,
                    outcome="limit_reached",
                    duration_ms=0.0,
                    error_category=exc.error_category,
                    details={"message": str(exc)},
                    logger=log,
                )
            )
            break

        attempts_used = attempt
        t_attempt = time.perf_counter()

        def _on_transport_attempt(
            t_attempt_num: int,
            t_outcome: str,
            t_elapsed_ms: float,
            t_err_cat: str | None,
        ) -> None:
            traces.append(
                emit_trace_event(
                    correlation_id=corr_id,
                    stage="structured_model_call",
                    provider_label=caller.label,
                    attempt=attempt,
                    outcome=t_outcome,
                    duration_ms=t_elapsed_ms,
                    error_category=t_err_cat,
                    details={
                        "transport_attempt": t_attempt_num,
                        "response_format_type": response_format["type"],
                        "strict": response_format["json_schema"]["strict"],
                        "is_fixture": caller.is_fixture,
                    },
                    logger=log,
                )
            )

        try:
            raw_output = execute_with_retry(
                lambda _retry_n: caller.call(messages, response_format, attempt=attempt),
                max_attempts=max_transient_retries,
                timeout_seconds=timeout_seconds,
                base_delay_seconds=retry_base_delay_seconds,
                max_delay_seconds=retry_max_delay_seconds,
                on_attempt=_on_transport_attempt,
                sleep_fn=sleep_fn,
            )
        except GuardrailError as exc:
            elapsed_ms = (time.perf_counter() - t_attempt) * 1000.0
            last_error = str(exc)
            last_category = exc.error_category
            attempt_records.append(
                RepairAttemptRecord(
                    attempt=attempt,
                    outcome="infrastructure_error",
                    error_category=exc.error_category,
                    error_summary=last_error,
                    coercion_violations=[],
                    duration_ms=round(elapsed_ms, 3),
                    response_format_type=response_format["type"],
                    strict=bool(response_format["json_schema"]["strict"]),
                )
            )
            break

        last_raw = raw_output

        validated_model, coercions, err_summary, coercion_traces = validate_strict_no_coercion(
            raw_output,
            model_cls,
            correlation_id=corr_id,
            emit_logs=emit_logs,
        )
        traces.extend(coercion_traces)
        coercion_dicts: list[dict[str, Any]] = [c.to_dict() for c in coercions]
        all_coercions.extend(coercion_dicts)

        if validated_model is not None:
            # Extra secret-hygiene safety gate before returning to caller
            secret_ok, secret_reason = safety_no_secrets(validated_model.model_dump())
            if not secret_ok:
                err_summary = f"Safety gate rejected output: {secret_reason}"
                validated_model = None
                last_category = "validation_safety_error"
            else:
                elapsed_ms = (time.perf_counter() - t_attempt) * 1000.0
                attempt_records.append(
                    RepairAttemptRecord(
                        attempt=attempt,
                        outcome="accepted",
                        error_category=None,
                        error_summary="",
                        coercion_violations=[],
                        duration_ms=round(elapsed_ms, 3),
                        response_format_type=response_format["type"],
                        strict=bool(response_format["json_schema"]["strict"]),
                    )
                )
                traces.append(
                    emit_trace_event(
                        correlation_id=corr_id,
                        stage="schema_repair_loop",
                        provider_label=caller.label,
                        attempt=attempt,
                        outcome="accepted",
                        duration_ms=elapsed_ms,
                        details={
                            "attempts_used": attempt,
                            "response_format_type": response_format["type"],
                            "strict": True,
                        },
                        logger=log,
                    )
                )
                return RepairResult(
                    correlation_id=corr_id,
                    succeeded=True,
                    attempts_used=attempt,
                    max_attempts=max_attempts,
                    validated_output=validated_model.model_dump(),
                    error_category=None,
                    safe_reason="",
                    response_format=response_format,
                    attempts=attempt_records,
                    coercion_violations=all_coercions,
                    traces=traces,
                    total_duration_ms=round((time.perf_counter() - t_total) * 1000.0, 3),
                )

        # Validation / coercion / secret check failed -> feed sanitized error back & retry
        elapsed_ms = (time.perf_counter() - t_attempt) * 1000.0
        cat = (
            "silent_type_coercion"
            if coercions
            else (last_category if last_category == "validation_safety_error" else "schema_validation_error")
        )
        last_error = err_summary
        last_category = cat
        attempt_records.append(
            RepairAttemptRecord(
                attempt=attempt,
                outcome="rejected",
                error_category=cat,
                error_summary=err_summary,
                coercion_violations=coercion_dicts,
                duration_ms=round(elapsed_ms, 3),
                response_format_type=response_format["type"],
                strict=bool(response_format["json_schema"]["strict"]),
            )
        )
        traces.append(
            emit_trace_event(
                correlation_id=corr_id,
                stage="schema_repair_loop",
                provider_label=caller.label,
                attempt=attempt,
                outcome="repair_retry" if attempt < max_attempts else "exhausted",
                duration_ms=elapsed_ms,
                error_category=cat,
                details={
                    "error_summary": err_summary,
                    "coercion_count": len(coercions),
                },
                logger=log,
            )
        )

        # Never feed back unredacted secrets into follow-up messages
        messages.append(
            {
                "role": "assistant",
                "content": str(redact_value(raw_output))[:1000],
            }
        )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Invalid: {err_summary}. "
                    "Return valid JSON only matching the strict schema (no stringified numbers/booleans)."
                ),
            }
        )

    # All attempts failed -> quarantine redacted output; NEVER return unvalidated data
    q_id = f"q-t9-{uuid.uuid4().hex[:10]}"
    q_file: str | None = None
    if quarantine_dir is not None:
        q_path, _ = write_quarantine_file(
            quarantine_dir=quarantine_dir,
            quarantine_id=q_id,
            run_id=corr_id,
            correlation_id=corr_id,
            failing_rule_id=last_category,
            safe_reason=last_error,
            raw_payload=last_raw,
        )
        q_file = str(q_path)

    traces.append(
        emit_trace_event(
            correlation_id=corr_id,
            stage="quarantine",
            provider_label=caller.label,
            attempt=attempts_used,
            outcome="quarantined",
            duration_ms=0.0,
            error_category=last_category,
            details={
                "quarantine_id": q_id,
                "quarantine_file": q_file,
                "safe_reason": last_error,
            },
            logger=log,
        )
    )
    return RepairResult(
        correlation_id=corr_id,
        succeeded=False,
        attempts_used=attempts_used,
        max_attempts=max_attempts,
        validated_output=None,
        error_category=last_category,
        safe_reason=last_error,
        quarantine_id=q_id,
        quarantine_file=q_file,
        response_format=response_format,
        attempts=attempt_records,
        coercion_violations=all_coercions,
        traces=traces,
        total_duration_ms=round((time.perf_counter() - t_total) * 1000.0, 3),
    )


def run_structured_agent_loop(
    *,
    goal: str,
    caller: StructuredModelCaller,
    model_cls: type[BaseModel] = StrictIncidentReport,
    max_attempts: int = 3,
    quarantine_dir: Path | None = None,
    emit_logs: bool = True,
) -> dict[str, Any]:
    """Stretch Task: Wire Topic 9 strict JSON outputs + repair loop into an agent loop.

    Returns a structured trace proving validation feedback changed the agent's next action.
    """
    result = extract_with_repair(
        goal,
        caller=caller,
        model_cls=model_cls,
        max_attempts=max_attempts,
        quarantine_dir=quarantine_dir,
        emit_logs=emit_logs,
    )
    steps: list[dict[str, Any]] = []
    for rec in result.attempts:
        action = (
            "emit_validated_tool_payload"
            if rec.outcome == "accepted"
            else "revise_output_from_schema_feedback"
        )
        steps.append(
            {
                "step": rec.attempt,
                "action": action,
                "outcome": rec.outcome,
                "error_category": rec.error_category,
                "feedback": rec.error_summary or "Schema & strict types verified; safe for downstream tool call.",
                "coercion_violations": rec.coercion_violations,
            }
        )
    return {
        "goal": goal,
        "correlation_id": result.correlation_id,
        "succeeded": result.succeeded,
        "attempts_used": result.attempts_used,
        "quarantine_id": result.quarantine_id,
        "behavior_changed": result.attempts_used > 1 and result.succeeded,
        "final_output": result.validated_output,
        "steps": steps,
    }


def make_coercion_summary(violations: list[CoercionViolation]) -> list[str]:
    return [v.reason for v in violations]
