"""Topic 9 Task 4: Strict type coercion rejection and structured logging."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.structured.coercion import validate_strict_no_coercion
from app.structured.schemas import StrictIncidentReport

base = {
    "id": "INC-401",
    "title": "Cache miss storm",
    "description": "Redis hit rate dropped below 40%.",
    "severity": 3,
    "status": "investigating",
    "reporter_email": "oncall@acme.example",
    "assignee_id": None,
}

cases = [
    ("valid_strict_int", base),
    ("str_to_int_coercion", {**base, "severity": "5"}),
    ("float_to_int_coercion", {**base, "severity": 3.0}),
    ("bool_to_int_coercion", {**base, "severity": True}),
    ("int_to_str_coercion", {**base, "id": 401}),
]

print("=== Topic 9 Task 4: Type Coercion Rejection & Logging ===")
for name, payload in cases:
    model, coercions, err, _ = validate_strict_no_coercion(
        payload, StrictIncidentReport, correlation_id=f"t4-{name}", emit_logs=True
    )
    print(f"- {name}: accepted={model is not None}, coercions={len(coercions)}, error={err or 'none'}")
