"""Task 4: Detect, reject, and log silent type coercions against Pydantic-derived JSON Schema."""
from __future__ import annotations

import json
import logging
import math
from dataclasses import asdict, dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.logging_utils import emit_trace_event
from app.validation.safety_filter import redact_value

_NULL_LOGGER = logging.getLogger("validation_gateway.null")
if not _NULL_LOGGER.handlers:
    _NULL_LOGGER.addHandler(logging.NullHandler())
    _NULL_LOGGER.propagate = False


@dataclass(frozen=True)
class CoercionViolation:
    field: str
    expected_type: str
    actual_type: str
    raw_value_preview: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_preview(value: Any) -> str:
    redacted = redact_value(value)
    text = repr(redacted)
    return text[:60] + "..." if len(text) > 60 else text


def _json_type_name(value: Any) -> str:
    # Check bool before int because bool subclasses int in Python.
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return type(value).__name__


def _schema_accepts_null(schema: dict[str, Any]) -> bool:
    if schema.get("type") == "null":
        return True
    for branch in schema.get("anyOf", []):
        if isinstance(branch, dict) and branch.get("type") == "null":
            return True
    return False


def _expected_non_null_type(schema: dict[str, Any]) -> str | None:
    if isinstance(schema.get("type"), str) and schema["type"] != "null":
        return schema["type"]
    for branch in schema.get("anyOf", []):
        if isinstance(branch, dict) and isinstance(branch.get("type"), str) and branch["type"] != "null":
            return branch["type"]
    return None


def detect_coercions(
    payload: Any,
    schema: dict[str, Any],
    *,
    path: str = "",
) -> list[CoercionViolation]:
    """Recursively detect silent coercion attempts (e.g. '5' for int, True for int, 3.0 for int)."""
    violations: list[CoercionViolation] = []

    if schema.get("type") == "object" and isinstance(payload, dict):
        props = schema.get("properties", {})
        for key, prop_schema in props.items():
            if key not in payload or not isinstance(prop_schema, dict):
                continue
            child_path = f"{path}.{key}" if path else key
            val = payload[key]
            actual = _json_type_name(val)

            if val is None:
                if not _schema_accepts_null(prop_schema):
                    required_type = _expected_non_null_type(prop_schema) or "non-null"
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type=required_type,
                            actual_type="null",
                            raw_value_preview="None",
                            reason=f"Null rejected for non-nullable field '{child_path}' ({required_type})",
                        )
                    )
                continue

            expected = _expected_non_null_type(prop_schema)
            if expected == "integer":
                if isinstance(val, bool):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="integer",
                            actual_type="boolean",
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent bool-to-int coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
                elif isinstance(val, float):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="integer",
                            actual_type="number",
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent float-to-int coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
                elif isinstance(val, str):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="integer",
                            actual_type="string",
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent str-to-int coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
                elif not isinstance(val, int):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="integer",
                            actual_type=actual,
                            raw_value_preview=_safe_preview(val),
                            reason=f"Type mismatch for integer field '{child_path}': got {actual}",
                        )
                    )
            elif expected == "string":
                if not isinstance(val, str):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="string",
                            actual_type=actual,
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent {actual}-to-str coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
            elif expected == "boolean":
                if not isinstance(val, bool):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="boolean",
                            actual_type=actual,
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent {actual}-to-bool coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
            elif expected == "number":
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="number",
                            actual_type=actual,
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent {actual}-to-number coercion rejected for '{child_path}': {_safe_preview(val)}",
                        )
                    )
            elif expected == "array":
                if not isinstance(val, list):
                    violations.append(
                        CoercionViolation(
                            field=child_path,
                            expected_type="array",
                            actual_type=actual,
                            raw_value_preview=_safe_preview(val),
                            reason=f"Silent {actual}-to-array coercion rejected for '{child_path}'",
                        )
                    )
                elif isinstance(prop_schema.get("items"), dict):
                    item_schema = prop_schema["items"]
                    for idx, item in enumerate(val):
                        item_path = f"{child_path}[{idx}]"
                        item_expected = _expected_non_null_type(item_schema)
                        item_actual = _json_type_name(item)
                        if item_expected == "string" and not isinstance(item, str):
                            violations.append(
                                CoercionViolation(
                                    field=item_path,
                                    expected_type="string",
                                    actual_type=item_actual,
                                    raw_value_preview=_safe_preview(item),
                                    reason=f"Silent {item_actual}-to-str coercion rejected in '{item_path}'",
                                )
                            )
                        elif item_expected == "integer" and (isinstance(item, bool) or not isinstance(item, int)):
                            violations.append(
                                CoercionViolation(
                                    field=item_path,
                                    expected_type="integer",
                                    actual_type=item_actual,
                                    raw_value_preview=_safe_preview(item),
                                    reason=f"Silent {item_actual}-to-int coercion rejected in '{item_path}'",
                                )
                            )
            elif expected == "object":
                violations.extend(detect_coercions(val, prop_schema, path=child_path))

    return violations


def _reject_nan_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant rejected: {token}")


def validate_strict_no_coercion(
    raw_input: str | dict[str, Any],
    model_cls: type[BaseModel],
    *,
    correlation_id: str = "corr-strict",
    emit_logs: bool = True,
) -> tuple[BaseModel | None, list[CoercionViolation], str, list[dict[str, Any]]]:
    """Parse JSON strictly, reject/log silent coercions, and validate with Pydantic strict=True.

    Returns:
        (validated_model_or_none, coercion_violations, safe_error_summary, trace_events)
    """
    traces: list[dict[str, Any]] = []

    if isinstance(raw_input, dict):
        parsed: Any = raw_input
        try:
            raw_json = json.dumps(raw_input, allow_nan=False)
        except (TypeError, ValueError) as exc:
            return None, [], f"Non-JSON-serializable value rejected: {exc}", traces
    elif isinstance(raw_input, str):
        if not raw_input.strip():
            return None, [], "Empty JSON payload", traces
        try:
            parsed = json.loads(raw_input, parse_constant=_reject_nan_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            return None, [], f"Malformed JSON: {exc}", traces
        if not isinstance(parsed, dict):
            return None, [], f"Expected top-level JSON object, got {_json_type_name(parsed)}", traces
        raw_json = raw_input
    else:
        return None, [], f"Unsupported payload type: {type(raw_input).__name__}", traces

    # Check for non-finite floats even in dict inputs (e.g. float('nan'), float('inf'))
    if any(isinstance(v, float) and not math.isfinite(v) for v in parsed.values()):
        return None, [], "Non-finite numeric value (NaN/Infinity) rejected", traces

    schema = model_cls.model_json_schema()
    coercions = detect_coercions(parsed, schema)
    if coercions:
        for violation in coercions:
            event = emit_trace_event(
                correlation_id=correlation_id,
                stage="type_coercion_guard",
                outcome="rejected",
                duration_ms=0.0,
                error_category="silent_type_coercion",
                details=violation.to_dict(),
                logger=None if emit_logs else _NULL_LOGGER,
            )
            traces.append(event)
        summary = "; ".join(v.reason for v in coercions)
        return None, coercions, f"Type coercion rejected: {summary}", traces

    try:
        model = model_cls.model_validate_json(raw_json, strict=True)
    except ValidationError as exc:
        err_msgs = [
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        ]
        summary = "; ".join(err_msgs)
        return None, [], f"Schema validation failed: {summary}", traces

    # Reject whitespace-only required strings after schema validation
    for field_name, value in model.model_dump().items():
        if isinstance(value, str) and not value.strip():
            return None, [], f"Schema validation failed: {field_name}: must not be blank", traces

    return model, [], "", traces
