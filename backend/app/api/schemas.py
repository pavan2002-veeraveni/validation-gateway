from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ValidationRequest(BaseModel):
    candidate: dict[str, Any] | str | None = Field(
        default=None,
        description="Untrusted candidate JSON object or raw JSON string.",
    )
    prompt: str | None = Field(
        default=None,
        description="Optional prompt when using configured provider_mode ('fixture' or 'openai_compat').",
    )
    use_fixture_provider: bool = Field(
        default=False,
        description="Explicitly invoke the local dev/test fixture provider (never represented as a real model).",
    )


class ValidatorOutcomeResponse(BaseModel):
    rule_id: str
    stage: str
    status: Literal["pass", "fail", "skipped"]
    ok: bool
    safe_reason: str
    duration_ms: float


class ValidationResponse(BaseModel):
    run_id: str
    correlation_id: str
    status: Literal["accepted", "rejected", "infrastructure_error"]
    source_mode: str
    timestamp: str
    egress_allowed: bool
    validated_output: dict[str, Any] | None = None
    egress_receipt: dict[str, Any] | None = None
    failing_rule_id: str | None = None
    safe_reason: str = ""
    error_category: str | None = None
    quarantine_id: str | None = None
    outcomes: list[ValidatorOutcomeResponse] = Field(default_factory=list)
    total_duration_ms: float


class TraceEventResponse(BaseModel):
    timestamp: str
    correlation_id: str
    run_id: str | None = None
    stage: str
    provider_label: str | None = None
    attempt: int | None = None
    duration_ms: float
    outcome: str
    error_category: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ValidationDetailResponse(ValidationResponse):
    traces: list[TraceEventResponse] = Field(default_factory=list)


class QuarantineRecordResponse(BaseModel):
    quarantine_id: str
    run_id: str
    correlation_id: str
    timestamp: str
    expires_at: str | None = None
    failing_rule_id: str
    safe_reason: str
    redacted_payload: Any
    quarantine_file: str | None = None


class QuarantineListResponse(BaseModel):
    access_mode_notice: str
    items: list[QuarantineRecordResponse]
    limit: int
    offset: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "unavailable"]
    provider_mode: str
