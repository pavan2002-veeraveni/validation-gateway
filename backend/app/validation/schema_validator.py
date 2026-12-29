from __future__ import annotations

import json
from typing import Any

from app.validation.types import CheckResult

REQUIRED_FIELDS: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "title": (str,),
    "description": (str,),
    "severity": (int,),
    "status": (str,),
    "reporter_email": (str,),
}
ALLOWED_FIELDS = set(REQUIRED_FIELDS.keys()) | {"assignee_id"}


def parse_candidate(raw: Any) -> tuple[dict[str, Any] | None, str]:
    """Parse raw string or dict into a JSON object without raising uncaught errors."""
    if isinstance(raw, dict):
        return raw, ""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None, "Malformed JSON payload"
        if not isinstance(parsed, dict):
            return None, "Payload root must be a JSON object"
        return parsed, ""
    return None, "Payload must be a JSON object or JSON string"


def validate_schema_and_types(payload: Any) -> CheckResult:
    """Stage 1: Validate JSON object structure, required fields, and field types."""
    data, parse_err = parse_candidate(payload)
    if data is None:
        return False, parse_err

    unknown_fields = sorted(set(data.keys()) - ALLOWED_FIELDS)
    if unknown_fields:
        return False, f"Unexpected fields present: {', '.join(unknown_fields)}"

    missing = [field for field in REQUIRED_FIELDS if field not in data or data[field] is None]
    if missing:
        return False, f"Missing required fields: {', '.join(missing)}"

    for field_name, expected_types in REQUIRED_FIELDS.items():
        val = data[field_name]
        # In Python bool is a subclass of int; reject booleans for integer fields.
        if field_name == "severity" and isinstance(val, bool):
            return False, "Field 'severity' must be an integer, not boolean"
        if not isinstance(val, expected_types):
            expected_names = "/".join(t.__name__ for t in expected_types)
            return False, f"Field '{field_name}' must be of type {expected_names}"
        if isinstance(val, str) and not val.strip():
            return False, f"Field '{field_name}' must not be blank"

    assignee = data.get("assignee_id")
    if assignee is not None and (not isinstance(assignee, str) or not assignee.strip()):
        return False, "Field 'assignee_id' must be a non-empty string when provided"

    return True, ""
