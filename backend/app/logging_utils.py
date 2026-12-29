from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from app.validation.safety_filter import redact_value


def get_json_logger(name: str = "validation_gateway") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def emit_trace_event(
    *,
    correlation_id: str,
    stage: str,
    outcome: str,
    duration_ms: float,
    run_id: str | None = None,
    provider_label: str | None = None,
    attempt: int | None = None,
    error_category: str | None = None,
    details: dict[str, Any] | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Build and emit a structured JSON trace event with PII and secrets redacted."""
    safe_details = redact_value(details or {})
    event: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "correlation_id": correlation_id,
        "run_id": run_id,
        "stage": stage,
        "provider_label": provider_label,
        "attempt": attempt,
        "duration_ms": round(duration_ms, 3),
        "outcome": outcome,
        "error_category": error_category,
        "details": safe_details,
    }
    log = logger or get_json_logger()
    log.info(json.dumps(event, default=str))
    return event
