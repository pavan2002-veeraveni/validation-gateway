"""Task 1 & Task 2: Schema-first Pydantic v2 models and strict OpenAI JSON Schema builder."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AllowedStatus = Literal["open", "investigating", "mitigated", "resolved", "closed"]


class StrictIncidentReport(BaseModel):
    """Single source of truth for Incident Report structured JSON outputs.

    Enforces:
    - strict=True: rejects silent type coercions ("5" vs 5, 3.0 vs 3, True vs 1, etc.)
    - extra="forbid": rejects unexpected properties (additionalProperties: false)
    - Field constraints: severity strictly integer 1..5
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str = Field(min_length=1, description="Unique incident identifier, e.g. INC-2026-0001")
    title: str = Field(min_length=1, description="Concise incident summary")
    description: str = Field(min_length=1, description="Detailed incident description without secrets or PII")
    severity: int = Field(ge=1, le=5, description="Strict integer severity between 1 (low) and 5 (critical)")
    status: AllowedStatus = Field(description="Allowed incident lifecycle status")
    reporter_email: str = Field(min_length=3, description="Reporter email address")
    assignee_id: str | None = Field(default=None, description="Assigned responder ID or null")


def _enforce_strict_schema(node: Any) -> Any:
    """Recursively enforce OpenAI Structured Outputs strict schema invariants.

    - Every object sets additionalProperties: false
    - Every object lists ALL property keys in required (nullable fields use anyOf [T, null])
    """
    if isinstance(node, list):
        return [_enforce_strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node

    result = {k: _enforce_strict_schema(v) for k, v in node.items()}

    if "$defs" in result and isinstance(result["$defs"], dict):
        result["$defs"] = {
            def_name: _enforce_strict_schema(def_schema)
            for def_name, def_schema in result["$defs"].items()
        }

    if result.get("type") == "object" and isinstance(result.get("properties"), dict):
        result["additionalProperties"] = False
        result["required"] = list(result["properties"].keys())

    return result


def build_strict_json_schema(model_cls: type[BaseModel] = StrictIncidentReport) -> dict[str, Any]:
    """Derive a strict JSON Schema directly from a Pydantic v2 model (single source of truth)."""
    raw_schema = deepcopy(model_cls.model_json_schema())
    return _enforce_strict_schema(raw_schema)


def build_response_format(
    model_cls: type[BaseModel] = StrictIncidentReport,
    *,
    name: str | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Build OpenAI-compatible response_format payload with json_schema and strict: true."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name or model_cls.__name__,
            "strict": strict,
            "schema": build_strict_json_schema(model_cls),
        },
    }
