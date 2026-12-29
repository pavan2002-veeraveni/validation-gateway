from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app.api.schemas import (
    HealthResponse,
    QuarantineListResponse,
    QuarantineRecordResponse,
    ValidationDetailResponse,
    ValidationRequest,
    ValidationResponse,
)
from app.config import Settings
from app.db.session import check_db_health
from app.providers.base import ModelProvider
from app.providers.fixture import LocalFixtureProvider
from app.providers.openai_compat import OpenAICompatProvider
from app.services.gateway_service import ValidationGatewayService
from app.services.metrics_service import compute_metrics_from_runs, run_benchmark_100
from app.structured.coercion import validate_strict_no_coercion
from app.structured.schemas import StrictIncidentReport, build_response_format
from app.validation.guardrails import check_input_budget
from app.validation.quarantine_fs import write_quarantine_file
from app.validation.safety_filter import safety_no_secrets

router = APIRouter(prefix="/api", tags=["validation-gateway"])


def get_gateway(request: Request) -> ValidationGatewayService:
    return request.app.state.gateway


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def verify_quarantine_access(
    settings: Settings = Depends(get_app_settings),
    x_quarantine_token: str | None = Header(default=None),
) -> None:
    """Local isolation guard: enforces X-Quarantine-Token when configured."""
    if settings.quarantine_access_token and x_quarantine_token != settings.quarantine_access_token:
        raise HTTPException(
            status_code=403,
            detail="Quarantine access denied. Provide valid X-Quarantine-Token header.",
        )


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request, settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    db_ok = check_db_health(request.app.state.engine)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database="connected" if db_ok else "unavailable",
        provider_mode=settings.provider_mode,
    )


@router.post("/validations", response_model=ValidationResponse)
def create_validation(
    body: ValidationRequest,
    request: Request,
    gateway: ValidationGatewayService = Depends(get_gateway),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    correlation_id = getattr(request.state, "correlation_id", None)
    provider: ModelProvider | None = None

    if body.use_fixture_provider:
        provider = LocalFixtureProvider()
    elif body.candidate is None and body.prompt:
        if settings.provider_mode == "openai_compat" and settings.provider_api_key:
            provider = OpenAICompatProvider(
                api_base=settings.provider_api_base,
                api_key=settings.provider_api_key,
                model=settings.provider_model,
                timeout_seconds=settings.provider_timeout_seconds,
            )
        elif settings.provider_mode == "fixture":
            provider = LocalFixtureProvider()
        else:
            raise HTTPException(
                status_code=400,
                detail="No provider API key configured. Supply 'candidate' JSON or enable local fixture mode.",
            )

    if body.candidate is None and provider is None:
        raise HTTPException(
            status_code=400,
            detail="Request must include 'candidate' JSON or 'use_fixture_provider: true'.",
        )

    decision = gateway.process(
        candidate=body.candidate,
        prompt=body.prompt,
        provider=provider,
        correlation_id=correlation_id,
    )
    return decision.to_api_dict()


@router.get("/validations/{run_id}", response_model=ValidationDetailResponse)
def get_validation(
    run_id: str,
    gateway: ValidationGatewayService = Depends(get_gateway),
) -> dict[str, Any]:
    record = gateway.repo.get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Validation run not found")
    return record


@router.get(
    "/quarantine",
    response_model=QuarantineListResponse,
    dependencies=[Depends(verify_quarantine_access)],
)
def list_quarantine(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    failing_rule_id: str | None = Query(default=None),
    gateway: ValidationGatewayService = Depends(get_gateway),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    if hasattr(gateway.repo, "list_quarantine"):
        try:
            items = gateway.repo.list_quarantine(
                limit=limit, offset=offset, failing_rule_id=failing_rule_id
            )
        except TypeError:
            items = gateway.repo.list_quarantine(limit=limit, offset=offset)
    else:
        items = []

    notice = (
        "Protected by local X-Quarantine-Token header."
        if settings.quarantine_access_token
        else "Local demonstration isolation mode (no production RBAC configured). All payloads are redacted."
    )
    return {"access_mode_notice": notice, "items": items, "limit": limit, "offset": offset}


@router.get(
    "/quarantine/{quarantine_id}",
    response_model=QuarantineRecordResponse,
    dependencies=[Depends(verify_quarantine_access)],
)
def get_quarantine_item(
    quarantine_id: str,
    gateway: ValidationGatewayService = Depends(get_gateway),
) -> dict[str, Any]:
    item = gateway.repo.get_quarantine(quarantine_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Quarantine record not found")
    return item


@router.get("/metrics")
def get_metrics(gateway: ValidationGatewayService = Depends(get_gateway)) -> dict[str, Any]:
    runs = gateway.repo.list_all_runs()
    live_metrics = compute_metrics_from_runs(runs, dataset_label="live_persisted_runs")
    latest_benchmark = gateway.repo.get_latest_metric_snapshot()
    return {
        "live": live_metrics,
        "latest_benchmark_100": latest_benchmark,
    }


@router.post("/metrics/run")
def run_metrics_benchmark(gateway: ValidationGatewayService = Depends(get_gateway)) -> dict[str, Any]:
    import os

    output_path = (
        Path("/tmp/artifacts/metrics_100_runs.json")
        if os.getenv("VERCEL")
        else Path("artifacts/metrics_100_runs.json")
    )
    metrics = run_benchmark_100(output_path=output_path, gateway=gateway)
    return {
        "artifact_path": str(output_path),
        "metrics": metrics,
    }


@router.get("/structured/schema")
def get_structured_schema() -> dict[str, Any]:
    """Return the Pydantic-derived strict json_schema response_format (Topic 9 Task 1 & 2)."""
    return build_response_format(StrictIncidentReport, strict=True)


@router.post("/structured/validate")
def validate_structured_output(
    body: ValidationRequest,
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Validate candidate JSON strictly with zero silent type coercions (Topic 9 Task 4)."""
    import uuid

    correlation_id = getattr(request.state, "correlation_id", f"corr-{uuid.uuid4().hex[:10]}")
    if body.candidate is None:
        raise HTTPException(status_code=400, detail="Request must include 'candidate' JSON string or object.")

    budget = check_input_budget(
        body.candidate,
        max_bytes=settings.max_input_bytes,
        max_estimated_tokens=settings.max_estimated_tokens,
    )
    if not budget.ok:
        return {
            "correlation_id": correlation_id,
            "status": "rejected",
            "strict_schema": True,
            "validated_output": None,
            "coercion_violations": [],
            "safe_reason": budget.reason,
            "quarantine_id": None,
        }

    model, coercions, err_summary, _ = validate_strict_no_coercion(
        body.candidate,
        StrictIncidentReport,
        correlation_id=correlation_id,
        emit_logs=True,
    )
    if model is not None:
        secret_ok, secret_reason = safety_no_secrets(model.model_dump())
        if secret_ok:
            return {
                "correlation_id": correlation_id,
                "status": "accepted",
                "strict_schema": True,
                "validated_output": model.model_dump(),
                "coercion_violations": [],
                "safe_reason": "",
                "quarantine_id": None,
            }
        err_summary = f"Safety gate rejected output: {secret_reason}"

    q_id = f"q-struct-{uuid.uuid4().hex[:10]}"
    write_quarantine_file(
        quarantine_dir=settings.quarantine_dir,
        quarantine_id=q_id,
        run_id=correlation_id,
        correlation_id=correlation_id,
        failing_rule_id="silent_type_coercion" if coercions else "strict_schema_validation",
        safe_reason=err_summary,
        raw_payload=body.candidate,
        retention_days=settings.quarantine_retention_days,
    )
    return {
        "correlation_id": correlation_id,
        "status": "rejected",
        "strict_schema": True,
        "validated_output": None,
        "coercion_violations": [c.to_dict() for c in coercions],
        "safe_reason": err_summary,
        "quarantine_id": q_id,
    }
